"""Tests for the emulated QKD key pool."""

from __future__ import annotations

import math
import threading

import pytest

from security.key_pool import KeyPool, KeyState
from security.key_provider import KeyExhausted, KeyNotFound, KeyUnavailable


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def mk(n: int, **kw: object) -> tuple[KeyPool, Clock, list[str]]:
    clk = Clock()
    pool = KeyPool("L1", "A", "B", clock=clk, **kw)  # type: ignore[arg-type]
    ids = [f"k{i}" for i in range(n)]
    keys = [(i, bytes([n_ + 1]) * 32) for n_, i in enumerate(ids)]
    assert pool.add(keys, keys) == n
    for kid, kb in keys:  # distinguishable B copies (test-only patch)
        pool._store_b[kid] = bytes(b ^ 0xFF for b in kb)  # type: ignore[reportPrivateUsage]
    return pool, clk, ids


def test_copies_equal_and_both_can_initiate() -> None:
    pool, _, _ = mk(2)
    ka = pool.take("A")
    kb = pool.fetch(ka.key_id, "B")
    assert ka.key_id == kb.key_id
    assert ka.key == bytes([1]) * 32  # A's own copy
    assert kb.key == bytes([0xFE]) * 32  # B's own copy
    kb2 = pool.take("B")
    ka2 = pool.fetch(kb2.key_id, "A")
    assert kb2.key == bytes([0xFD]) * 32 and ka2.key == bytes([2]) * 32


def test_copies_are_separate_stores() -> None:
    pool, _, _ = mk(1)
    assert pool._store_a is not pool._store_b  # type: ignore[reportPrivateUsage]


def test_fifo_and_one_time() -> None:
    pool, _, ids = mk(3)
    got = [pool.take("A").key_id for _ in range(3)]
    assert got == ids
    pool.fetch(ids[0], "B")
    with pytest.raises(KeyNotFound):
        pool.fetch(ids[0], "B")


def test_not_found_messages_identical() -> None:
    pool, clk, ids = mk(3, ttl_s=10.0)
    k = pool.take("A")
    msgs: set[str] = set()
    cases = [
        (k.key_id, "A"),  # wrong requester (initiator)
        (k.key_id, "X"),  # unknown requester
        ("nope", "B"),  # wrong id
        (ids[2], "B"),  # unreserved
    ]
    for kid, who in cases:
        with pytest.raises(KeyNotFound) as ei:
            pool.fetch(kid, who)
        msgs.add(str(ei.value))
    clk.t += 11
    with pytest.raises(KeyNotFound) as ei:
        pool.fetch(k.key_id, "B")
    msgs.add(str(ei.value))
    assert len(msgs) == 1


def test_unknown_endpoint_and_exhaustion() -> None:
    pool, _, _ = mk(1)
    with pytest.raises(KeyUnavailable):
        pool.take("Z")
    pool.take("A")
    with pytest.raises(KeyExhausted):
        pool.take("A")


def test_ttl_expiry_including_reserved() -> None:
    pool, clk, _ = mk(2, ttl_s=10.0)
    pool.take("A")
    clk.t += 10
    assert pool.expire() == 2
    s = pool.stats()
    assert s.expired == 2 and s.available == 0 and s.reserved == 0
    assert pool._store_a == {} and pool._store_b == {}  # type: ignore[reportPrivateUsage]
    with pytest.raises(KeyExhausted):
        pool.take("A")


def test_rotate_and_revoke() -> None:
    pool, _, ids = mk(4)
    pool.take("A")
    pool.revoke(ids[3])
    assert pool.rotate() == 3
    assert pool.stats().expired == 4
    assert pool.revoke("missing") is False
    assert pool.revoke(ids[0]) is False
    with pytest.raises(KeyNotFound):
        pool.fetch(ids[0], "B")


def test_capacity_drop_and_duplicates() -> None:
    pool, _, ids = mk(3, capacity=3)
    extra = [("x", b"\x09" * 32)]
    assert pool.add(extra, extra) == 0
    dup = [(ids[0], b"\x09" * 32)]
    assert pool.add(dup, dup) == 0
    pool.take("A")  # reserved still counts toward capacity
    assert pool.add(extra, extra) == 0
    assert pool.stats().added_total == 3


def test_add_validation() -> None:
    pool = KeyPool("L", "A", "B")
    k = b"\x01" * 32
    with pytest.raises(ValueError):
        pool.add([("a", k)], [("b", k)])
    with pytest.raises(ValueError):
        pool.add([("a", k), ("b", k)], [("b", k), ("a", k)])
    with pytest.raises(ValueError):
        pool.add([("a", b"short")], [("a", b"short")])


def test_stats_and_no_leak() -> None:
    pool, _, ids = mk(4)
    ka = pool.take("A")
    pool.take("A")
    pool.fetch(ka.key_id, "B")
    s = pool.stats()
    assert (s.available, s.reserved, s.consumed, s.expired, s.added_total) == (2, 1, 1, 0, 4)
    assert pool.available_count() == 2
    blob = repr(pool) + repr(s) + s.model_dump_json()
    assert "\\x01" not in blob and str(bytes([1]) * 32) not in blob


def test_bytes_wiped_after_consume() -> None:
    pool, _, ids = mk(1)
    k = pool.take("A")
    pool.fetch(k.key_id, "B")
    assert pool._entries[ids[0]].state is KeyState.CONSUMED  # type: ignore[reportPrivateUsage]
    assert ids[0] not in pool._store_a and ids[0] not in pool._store_b  # type: ignore[reportPrivateUsage]


def test_concurrent_take_unique() -> None:
    pool, _, _ = mk(64)
    out: list[str] = []
    lock = threading.Lock()

    def work() -> None:
        for _ in range(8):
            k = pool.take("A")
            with lock:
                out.append(k.key_id)

    ts = [threading.Thread(target=work) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(out) == 64 and len(set(out)) == 64


def test_constructor_validation() -> None:
    with pytest.raises(ValueError):
        KeyPool("L", "A", "A")
    for ttl in (math.nan, math.inf, 0.0, -1.0):
        with pytest.raises(ValueError):
            KeyPool("L", "A", "B", ttl_s=ttl)
    with pytest.raises(ValueError):
        KeyPool("L", "A", "B", capacity=0)


def test_initiator_copy_dereferenced_at_take() -> None:
    pool, _, ids = mk(1)
    pool.take("A")
    assert ids[0] not in pool._store_a and ids[0] in pool._store_b  # type: ignore[reportPrivateUsage]


def test_expired_fetch_dereferences_and_stats() -> None:
    pool, clk, ids = mk(1, ttl_s=5.0)
    k = pool.take("A")
    clk.t += 5
    with pytest.raises(KeyNotFound):
        pool.fetch(k.key_id, "B")
    assert pool._store_b == {}  # type: ignore[reportPrivateUsage]
    assert pool.stats().expired == 1 and pool.available_count() == 0


def test_history_pruned_but_ids_not_readdable() -> None:
    pool = KeyPool("L", "A", "B", capacity=2000)
    ks = [(f"h{i}", b"\x01" * 32) for i in range(1100)]
    pool.add(ks, ks)
    assert pool.rotate() == 1100
    assert len(pool._entries) <= 1024  # type: ignore[reportPrivateUsage]
    assert pool.add(ks[:5], ks[:5]) == 0
    assert pool.stats().expired == 1100


def test_concurrent_mixed_no_duplicate_delivery() -> None:
    pool, clk, _ = mk(200, capacity=200, ttl_s=1e9)
    taken: list[str] = []
    fetched: list[str] = []
    lock = threading.Lock()

    def worker(me: str, peer: str) -> None:
        for _ in range(25):
            try:
                k = pool.take(me)
            except KeyExhausted:
                return
            with lock:
                taken.append(k.key_id)
            pool.expire()
            try:
                f = pool.fetch(k.key_id, peer)
            except KeyNotFound:
                continue
            with lock:
                fetched.append(f.key_id)

    ts = [threading.Thread(target=worker, args=("A", "B") if i % 2 else ("B", "A")) for i in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(set(taken)) == len(taken) == 200
    assert len(set(fetched)) == len(fetched)
