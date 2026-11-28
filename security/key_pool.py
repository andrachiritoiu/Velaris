"""Emulated QKD key pool (one per link). NOT real QKD hardware.

Each endpoint holds its own copy of every key (``store_a``/``store_b``) to
emulate that both ends physically hold the key. Keys are one-time use and the
bytes are dereferenced from both stores once consumed, expired or revoked
(Python cannot zeroize ``bytes``; dropping the reference is the best we can do).
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel

from security.key_provider import (
    KEY_SIZE_BYTES,
    KeyExhausted,
    KeyMaterial,
    KeyNotFound,
    KeySource,
    KeyUnavailable,
)

_NOT_FOUND = "key not found"
_MAX_HISTORY = 1024


class KeyState(str, Enum):
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    CONSUMED = "CONSUMED"
    EXPIRED = "EXPIRED"


class PoolStats(BaseModel):
    """Counters only; never key bytes."""

    link_id: str
    endpoint_a: str
    endpoint_b: str
    capacity: int
    available: int
    reserved: int
    consumed: int
    expired: int
    added_total: int


@dataclass
class _Entry:
    key_id: str
    state: KeyState
    created_at: float
    expires_at: float
    bound_to: str | None = None  # peer that may fetch (set at take)


class KeyPool:
    """Thread-safe pool of one-time QKD keys for a single link."""

    def __init__(
        self,
        link_id: str,
        endpoint_a: str,
        endpoint_b: str,
        capacity: int = 256,
        ttl_s: float = 3600.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if endpoint_a == endpoint_b:
            raise ValueError("endpoints must differ")
        if not math.isfinite(ttl_s) or ttl_s <= 0:
            raise ValueError("ttl_s must be finite and > 0")
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.link_id = link_id
        self.endpoint_a = endpoint_a
        self.endpoint_b = endpoint_b
        self.capacity = capacity
        self.ttl_s = ttl_s
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[str, _Entry] = {}  # insertion order == age order
        self._store_a: dict[str, bytes] = {}
        self._store_b: dict[str, bytes] = {}
        self._added_total = 0
        self._live = 0  # AVAILABLE + RESERVED
        self._n_consumed = 0
        self._n_expired = 0
        self._seen: set[str] = set()  # every id ever added (no re-adding)
        self._done: list[str] = []  # finished ids, oldest first

    def __repr__(self) -> str:
        return f"KeyPool(link_id={self.link_id!r})"

    # -- internals (lock held) -------------------------------------------
    def _wipe(self, e: _Entry, state: KeyState) -> None:
        """Move a live entry to a final state and dereference both copies."""
        e.state = state
        self._store_a.pop(e.key_id, None)
        self._store_b.pop(e.key_id, None)
        self._live -= 1
        if state is KeyState.CONSUMED:
            self._n_consumed += 1
        else:
            self._n_expired += 1
        self._done.append(e.key_id)
        while len(self._done) > _MAX_HISTORY:
            self._entries.pop(self._done.pop(0), None)

    def _count(self, *states: KeyState) -> int:
        return sum(1 for e in self._entries.values() if e.state in states)

    def _expire_locked(self) -> int:
        now = self._clock()
        n = 0
        for e in list(self._entries.values()):
            if e.state in (KeyState.AVAILABLE, KeyState.RESERVED) and now >= e.expires_at:
                self._wipe(e, KeyState.EXPIRED)
                n += 1
        return n

    # -- public API ------------------------------------------------------
    def add(
        self,
        keys_a: Sequence[tuple[str, bytes]],
        keys_b: Sequence[tuple[str, bytes]],
    ) -> int:
        """Add paired keys (same ids/order on both ends). Returns number added."""
        if [k for k, _ in keys_a] != [k for k, _ in keys_b]:
            raise ValueError("key id lists of both endpoints must match")
        for _, kb in (*keys_a, *keys_b):
            if type(kb) is not bytes or len(kb) != KEY_SIZE_BYTES:
                raise ValueError(f"keys must be {KEY_SIZE_BYTES} bytes")
        with self._lock:
            added = 0
            now = self._clock()
            for (kid, ka), (_, kb) in zip(keys_a, keys_b):
                if kid in self._seen:
                    continue
                if self._live >= self.capacity:
                    break
                self._seen.add(kid)
                self._live += 1
                self._entries[kid] = _Entry(kid, KeyState.AVAILABLE, now, now + self.ttl_s)
                self._store_a[kid] = ka
                self._store_b[kid] = kb
                added += 1
            self._added_total += added
            return added

    def take(self, requester_id: str) -> KeyMaterial:
        """Initiator: reserve the oldest available key, return requester's copy."""
        with self._lock:
            if requester_id == self.endpoint_a:
                peer, store = self.endpoint_b, self._store_a
            elif requester_id == self.endpoint_b:
                peer, store = self.endpoint_a, self._store_b
            else:
                raise KeyUnavailable("unknown endpoint")
            self._expire_locked()
            for e in self._entries.values():
                if e.state is KeyState.AVAILABLE:
                    mat = self._material(e, store[e.key_id])  # may raise: no state change yet
                    del store[e.key_id]  # initiator's copy is handed out now
                    e.state = KeyState.RESERVED
                    e.bound_to = peer
                    return mat
            raise KeyExhausted("no key available")

    def fetch(self, key_id: str, requester_id: str) -> KeyMaterial:
        """Peer: retrieve the reserved key once; any mismatch -> KeyNotFound."""
        with self._lock:
            self._expire_locked()
            e = self._entries.get(key_id)
            if e is None or e.state is not KeyState.RESERVED or e.bound_to != requester_id:
                raise KeyNotFound(_NOT_FOUND)
            store = self._store_a if requester_id == self.endpoint_a else self._store_b
            mat = self._material(e, store[key_id])
            self._wipe(e, KeyState.CONSUMED)
            return mat

    def revoke(self, key_id: str) -> bool:
        """Expire an unused key. Only the key manager may call this.

        Returns False (quietly) for unknown, used or expired ids.
        """
        with self._lock:
            e = self._entries.get(key_id)
            if e is None or e.state not in (KeyState.AVAILABLE, KeyState.RESERVED):
                return False
            self._wipe(e, KeyState.EXPIRED)
            return True

    def expire(self) -> int:
        with self._lock:
            return self._expire_locked()

    def rotate(self) -> int:
        """Forced rekey: expire and wipe every unused key."""
        with self._lock:
            n = 0
            for e in list(self._entries.values()):
                if e.state in (KeyState.AVAILABLE, KeyState.RESERVED):
                    self._wipe(e, KeyState.EXPIRED)
                    n += 1
            return n

    def available_count(self) -> int:
        with self._lock:
            self._expire_locked()
            return self._count(KeyState.AVAILABLE)

    def stats(self) -> PoolStats:
        with self._lock:
            self._expire_locked()
            return PoolStats(
                link_id=self.link_id,
                endpoint_a=self.endpoint_a,
                endpoint_b=self.endpoint_b,
                capacity=self.capacity,
                available=self._count(KeyState.AVAILABLE),
                reserved=self._count(KeyState.RESERVED),
                consumed=self._n_consumed,
                expired=self._n_expired,
                added_total=self._added_total,
            )

    def _material(self, e: _Entry, key: bytes) -> KeyMaterial:
        return KeyMaterial(
            key_id=e.key_id,
            source=KeySource.QKD,
            link_id=self.link_id,
            created_at=e.created_at,
            expires_at=e.expires_at,
            key=key,
        )
