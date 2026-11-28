"""Key manager (P5 core): QKD links + pools, policy-driven key issuing, audit log.

QKD is EMULATED (see qkd_emulator). Availability is always MEASURED by this
manager from its own pools/providers; client claims never change state.
Audit events and status objects never contain key bytes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NoReturn

from pydantic import BaseModel, ConfigDict

from security.key_pool import KeyPool, PoolStats
from security.key_provider import (
    KEY_SIZE_BYTES,
    DowngradeBlocked,
    KeyExhausted,
    KeyManagementError,
    KeyMaterial,
    KeyNotFound,
    KeyProvider,
    KeySource,
    KeyUnavailable,
    PolicyViolation,
)
from security.policies import Action, Decision, SecurityPolicy, decide, preferred_sources
from security.qkd_emulator import QKDLink, QKDLinkConfig, RoundResult

GENESIS_HASH = "0" * 64
Detail = str | int | float | bool | None
DetailItems = tuple[tuple[str, Detail], ...]
_GENERIC = "key operation failed"


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class AuditEvent(BaseModel):
    """One chained audit record (HMAC in ``hash``). Never holds key bytes."""

    model_config = ConfigDict(frozen=True)

    seq: int
    ts: float
    event: str
    link_id: str | None
    details: DetailItems
    prev_hash: str
    hash: str

    def details_dict(self) -> dict[str, Detail]:
        return dict(self.details)


class AuditLog:
    """Append-only, tamper-evident log: HMAC-SHA256 chain with a per-log secret."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._mac_key = secrets.token_bytes(32)  # never exposed or logged
        self._events: list[AuditEvent] = []

    def __repr__(self) -> str:
        return f"AuditLog(n={len(self._events)})"

    def _mac(self, ev: AuditEvent) -> str:
        body = _canonical(
            {
                "seq": ev.seq,
                "ts": ev.ts,
                "event": ev.event,
                "link_id": ev.link_id,
                "details": [list(d) for d in ev.details],
            }
        )
        return hmac.new(self._mac_key, (ev.prev_hash + body).encode(), hashlib.sha256).hexdigest()

    def append(self, event: str, link_id: str | None = None, **details: Detail) -> AuditEvent:
        with self._lock:
            prev = self._events[-1].hash if self._events else GENESIS_HASH
            draft = AuditEvent(
                seq=len(self._events), ts=self._clock(), event=event, link_id=link_id,
                details=tuple(sorted(details.items())), prev_hash=prev, hash="",
            )
            ev = draft.model_copy(update={"hash": self._mac(draft)})
            self._events.append(ev)
            return ev

    def events(self) -> list[AuditEvent]:
        with self._lock:
            return list(self._events)

    def head(self) -> str:
        """Hash of the last event (genesis hash if empty)."""
        with self._lock:
            return self._events[-1].hash if self._events else GENESIS_HASH

    def verify(self) -> bool:
        with self._lock:
            prev, last_ts = GENESIS_HASH, float("-inf")
            for i, ev in enumerate(self._events):
                if ev.seq != i or ev.prev_hash != prev or ev.ts < last_ts:
                    return False
                if not hmac.compare_digest(ev.hash, self._mac(ev.model_copy(update={"hash": ""}))):
                    return False
                prev, last_ts = ev.hash, ev.ts
            return True


class QKDKeyProvider:
    """KeyProvider (source QKD) backed by the manager's per-link pools."""

    def __init__(self, pools: dict[str, KeyPool]) -> None:
        self._pools = pools

    @property
    def source(self) -> KeySource:
        return KeySource.QKD

    def _pool(self, link_id: str) -> KeyPool:
        pool = self._pools.get(link_id)
        if pool is None:
            raise KeyUnavailable("unknown link")
        return pool

    def is_available(self, link_id: str) -> bool:
        pool = self._pools.get(link_id)
        return pool is not None and pool.available_count() > 0

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        return self._pool(link_id).take(requester_id)

    def get_key_by_id(
        self, link_id: str, key_id: str, requester_id: str, handshake: bytes | None = None
    ) -> KeyMaterial:
        return self._pool(link_id).fetch(key_id, requester_id)  # handshake unused for QKD


class LinkStatus(BaseModel):
    """Per-link view for API/UI. Counters only, no key bytes."""

    link_id: str
    endpoint_a: str
    endpoint_b: str
    online: bool
    eavesdropper_flag: bool  # emulator's eavesdropper switch (demo/lab view)
    last_qber: float | None
    last_round_id: int | None
    last_abort_reason: str | None
    rounds_total: int
    rounds_aborted: int
    keys_generated_total: int
    fallback_count: int
    blocked_count: int
    downgrade_count: int
    pool: PoolStats


class _Counters:
    def __init__(self) -> None:
        self.last_qber: float | None = None
        self.last_round_id: int | None = None
        self.last_abort_reason: str | None = None
        self.rounds_total = 0
        self.rounds_aborted = 0
        self.keys_generated_total = 0
        self.fallback_count = 0
        self.blocked_count = 0
        self.downgrade_count = 0


@dataclass
class _Session:
    link_id: str
    requester_id: str
    policy: SecurityPolicy
    source: KeySource | None = None


class KeyManager:
    """Owns QKD links/pools, decides key sources by policy, audits everything."""

    def __init__(
        self,
        pqc_provider: KeyProvider | None = None,
        clock: Callable[[], float] = time.time,
        pool_capacity: int = 256,
        key_ttl_s: float = 3600.0,
    ) -> None:
        self._pqc = pqc_provider
        self._clock = clock
        self._capacity = pool_capacity
        self._ttl = key_ttl_s
        self._lock = threading.RLock()
        self._links: dict[str, QKDLink] = {}
        self._pools: dict[str, KeyPool] = {}
        self._counters: dict[str, _Counters] = {}
        self._sessions: dict[str, _Session] = {}
        self.audit = AuditLog(clock)
        self._qkd = QKDKeyProvider(self._pools)

    # -- registry ----------------------------------------------------------
    def register_link(
        self, config: QKDLinkConfig, *, allow_insecure_estimator: bool = False
    ) -> None:
        """Register a link; the DELIBERATELY INSECURE 'naive' decoy estimator needs the lab flag."""
        insecure = config.decoy is not None and config.decoy.estimator == "naive"
        if insecure and not allow_insecure_estimator:
            raise ValueError("insecure naive estimator requires allow_insecure_estimator=True")
        if config.key_size_bytes != KEY_SIZE_BYTES:
            raise ValueError(f"key_size_bytes must be {KEY_SIZE_BYTES}")
        with self._lock:
            if config.link_id in self._links:
                raise ValueError("duplicate link id")
            self._links[config.link_id] = QKDLink(config)
            self._pools[config.link_id] = KeyPool(
                config.link_id, config.endpoint_a, config.endpoint_b,
                capacity=self._capacity, ttl_s=self._ttl, clock=self._clock,
            )
            self._counters[config.link_id] = _Counters()
            self.audit.append("link_registered", config.link_id)
            if insecure:
                self.audit.append("insecure_estimator_registered", config.link_id)

    @property
    def clock(self) -> Callable[[], float]:
        """The manager's time source (shared with pools; injectable in tests)."""
        return self._clock

    @property
    def pqc_configured(self) -> bool:
        """True if a PQC provider was injected (availability is per link)."""
        return self._pqc is not None

    def link(self, link_id: str) -> QKDLink:
        try:
            return self._links[link_id]
        except KeyError:
            raise KeyUnavailable("unknown link") from None

    def pool_stats(self, link_id: str) -> PoolStats:
        return self._pool(link_id).stats()

    def _pool(self, link_id: str) -> KeyPool:
        try:
            return self._pools[link_id]
        except KeyError:
            raise KeyUnavailable("unknown link") from None

    # -- QKD rounds --------------------------------------------------------
    def tick(self, rounds: int = 1) -> list[RoundResult]:
        """Run ``rounds`` QKD rounds on every link and pool the resulting keys."""
        results: list[RoundResult] = []
        with self._lock:
            for link_id, link in self._links.items():
                pool, c = self._pools[link_id], self._counters[link_id]
                pool.expire()
                for _ in range(rounds):
                    res = link.run_round()
                    added = 0
                    if not res.aborted:
                        added = pool.add(res.keys_a, res.keys_b)
                    c.rounds_total += 1
                    c.last_round_id = res.round_id
                    c.last_qber = res.qber_estimate
                    c.last_abort_reason = res.abort_reason
                    c.keys_generated_total += added
                    if res.aborted:
                        c.rounds_aborted += 1
                    self.audit.append(
                        "qkd_round", link_id, round_id=res.round_id, aborted=res.aborted,
                        abort_reason=res.abort_reason, qber=res.qber_estimate,
                        sifted_bits=res.sifted_bits, keys_added=added,
                    )
                    if res.abort_reason == "qber_above_threshold":
                        self.audit.append(
                            "eavesdropper_suspected", link_id,
                            round_id=res.round_id, qber=res.qber_estimate,
                            attack="intercept_resend",
                        )
                    elif res.abort_reason == "decoy_estimate_failed":
                        self.audit.append(
                            "eavesdropper_suspected", link_id,
                            round_id=res.round_id, qber=res.qber_estimate,
                            attack="pns_suspected",
                        )
                    results.append(res)
        return results

    # -- availability (measured) -------------------------------------------
    def qkd_available(self, link_id: str) -> bool:
        return self._qkd.is_available(link_id)

    def pqc_available(self, link_id: str) -> bool:
        return self._pqc is not None and self._pqc.is_available(link_id)

    # -- sessions & key issuing --------------------------------------------
    def open_session(self, link_id: str, requester_id: str, policy: SecurityPolicy) -> str:
        """Issue an unguessable session bound to (link, requester, policy)."""
        with self._lock:
            link = self.link(link_id)
            if requester_id not in (link.config.endpoint_a, link.config.endpoint_b):
                raise PolicyViolation("invalid session")
            sid = secrets.token_urlsafe(16)
            self._sessions[sid] = _Session(link_id, requester_id, policy)
            self.audit.append(
                "session_opened", link_id, session_id=sid, requester_id=requester_id,
                policy=policy.value,
            )
            return sid

    def _block(self, sess: _Session, sid: str, requester_id: str, decision: Decision) -> NoReturn:
        self._counters[sess.link_id].blocked_count += 1
        self.audit.append(
            "key_blocked", sess.link_id, session_id=sid, requester_id=requester_id,
            policy=sess.policy.value,
            current_source=sess.source.value if sess.source else None, reason=decision.reason,
        )
        if sess.source is KeySource.QKD:
            raise DowngradeBlocked(decision.reason)
        raise PolicyViolation(decision.reason)

    def _clean(self, exc: Exception, event: str, link_id: str, **ids: Detail) -> NoReturn:
        """Audit a provider failure and raise a generic error of the same class."""
        cls: type[KeyManagementError] = (
            type(exc) if isinstance(exc, KeyManagementError) else KeyUnavailable
        )
        self.audit.append(event, link_id, error=type(exc).__name__, **ids)
        msg = _GENERIC if isinstance(exc, KeyManagementError) else "pqc provider error"
        raise cls(msg) from None

    def request_key(self, session_id: str, requester_id: str) -> tuple[KeyMaterial, Decision]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None or sess.requester_id != requester_id:
                raise PolicyViolation("invalid session")
            lid, policy, current = sess.link_id, sess.policy, sess.source
            c = self._counters[lid]
            decision = decide(policy, self.qkd_available(lid), self.pqc_available(lid), current)
            key: KeyMaterial | None = None
            if decision.action is Action.USE_QKD:
                try:
                    key = self._qkd.get_key(lid, requester_id)
                except (KeyExhausted, KeyUnavailable):
                    # take() is the source of truth: re-decide once without QKD.
                    decision = decide(policy, False, self.pqc_available(lid), current)
                except Exception as exc:
                    self._clean(exc, "key_request_failed", lid,
                                session_id=session_id, requester_id=requester_id)
            if decision.action is Action.BLOCKED:
                self._block(sess, session_id, requester_id, decision)
            if key is None:
                if decision.source is None:  # unreachable: BLOCKED raised above
                    raise PolicyViolation("blocked")
                try:
                    if decision.source is KeySource.QKD:
                        key = self._qkd.get_key(lid, requester_id)
                    elif self._pqc is None:
                        raise KeyUnavailable("no pqc provider")
                    else:
                        key = self._pqc.get_key(lid, requester_id)
                except Exception as exc:
                    self._clean(exc, "key_request_failed", lid,
                                session_id=session_id, requester_id=requester_id)
            src = decision.source
            if src is None or key is None:  # unreachable: every failure path raised
                raise PolicyViolation("blocked")
            if current is not None and current != src:
                downgrade = current is KeySource.QKD and src is KeySource.PQC
                if downgrade:
                    c.downgrade_count += 1
                self.audit.append(
                    "session_source_changed", lid, session_id=session_id,
                    from_source=current.value, to_source=src.value, downgrade=downgrade,
                )
            sess.source = src
            if decision.is_fallback:
                c.fallback_count += 1
            self.audit.append(
                "key_issued", lid, key_id=key.key_id, source=src.value,
                is_fallback=decision.is_fallback,
                requires_new_session=decision.requires_new_session,
                session_id=session_id, requester_id=requester_id, reason=decision.reason,
            )
            return key, decision

    def peer_key(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        source: KeySource,
        handshake: bytes | None = None,
    ) -> KeyMaterial:
        with self._lock:
            link = self.link(link_id)
            if requester_id not in (link.config.endpoint_a, link.config.endpoint_b):
                raise KeyNotFound("key not found")
            provider = self._qkd if source is KeySource.QKD else self._pqc
            if provider is None:
                raise KeyUnavailable("no provider for source")
            try:
                key = provider.get_key_by_id(link_id, key_id, requester_id, handshake)
            except Exception as exc:
                self._clean(exc, "key_fetch_failed", link_id,
                            requester_id=requester_id, key_id=key_id)
            if key.link_id != link_id or key.source is not source:
                self.audit.append("key_fetch_failed", link_id, requester_id=requester_id,
                                  key_id=key_id, error="KeyNotFound")
                raise KeyNotFound("key not found")
            self.audit.append(
                "key_fetched", link_id, key_id=key.key_id, source=key.source.value,
                requester_id=requester_id,
            )
            return key

    def report_link_down(self, link_id: str, claimed_by: str) -> None:
        """Anti-downgrade demo: an unauthenticated claim never changes state."""
        if link_id not in self._links:
            raise KeyUnavailable("unknown link")
        self.audit.append("unverified_claim_ignored", link_id, claim="link_down", claimed_by=claimed_by)

    def drain_reserve(self, link_id: str) -> int:
        """Lab fault injection: wipe every unused key of the link."""
        with self._lock:
            n = self._pool(link_id).rotate()
            self.audit.append("reserve_drained", link_id, keys_wiped=n)
            return n

    def sessions_needing_rekey(self) -> list[str]:
        with self._lock:
            return [
                sid
                for sid, x in self._sessions.items()
                if x.source is KeySource.PQC
                and preferred_sources(x.policy)[0] is KeySource.QKD
                and self.qkd_available(x.link_id)
            ]

    # -- status ------------------------------------------------------------
    def link_status(self, link_id: str) -> LinkStatus:
        with self._lock:
            link, c = self.link(link_id), self._counters[link_id]
            return LinkStatus(
                link_id=link_id,
                endpoint_a=link.config.endpoint_a,
                endpoint_b=link.config.endpoint_b,
                online=link.online,
                eavesdropper_flag=link.eavesdropper,
                last_qber=c.last_qber,
                last_round_id=c.last_round_id,
                last_abort_reason=c.last_abort_reason,
                rounds_total=c.rounds_total,
                rounds_aborted=c.rounds_aborted,
                keys_generated_total=c.keys_generated_total,
                fallback_count=c.fallback_count,
                downgrade_count=c.downgrade_count,
                blocked_count=c.blocked_count,
                pool=self._pools[link_id].stats(),
            )

    def status(self) -> list[LinkStatus]:
        with self._lock:
            return [self.link_status(lid) for lid in self._links]
