"""PQC bridge: routing and generic errors (fakes), plus real liboqs round trips."""

from __future__ import annotations

import hmac
import time

import pytest

from security.key_manager import KeyManager
from security.key_provider import (
    KeyMaterial,
    KeyNotFound,
    KeyProvider,
    KeySource,
    KeyUnavailable,
)
from security.pqc_bridge import (
    EndpointRoutedPQCProvider,
    InMemoryHandshakeRouter,
    build_lab_pqc,
    pqc_available,
)
from security.policies import SecurityPolicy
from security.qkd_emulator import QKDLinkConfig

SECRET = bytes(range(32))


class FakeProvider:
    """Per-endpoint fake: records calls, returns a fixed key."""

    def __init__(self, name: str, links: set[str], up: bool = True) -> None:
        self.name, self.links, self.up = name, links, up
        self.calls: list[tuple[str, ...]] = []

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return self.up and link_id in self.links

    def _mat(self, link_id: str, kid: str) -> KeyMaterial:
        return KeyMaterial(key_id=kid, source=KeySource.PQC, link_id=link_id,
                           created_at=0.0, key=SECRET)

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        self.calls.append(("get", link_id, requester_id))
        return self._mat(link_id, f"k-{self.name}")

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        self.calls.append(("by_id", link_id, key_id, requester_id))
        return self._mat(link_id, key_id)


def _routed(up_b: bool = True) -> tuple[EndpointRoutedPQCProvider, FakeProvider, FakeProvider]:
    a, b = FakeProvider("a", {"L"}), FakeProvider("b", {"L"}, up=up_b)
    return EndpointRoutedPQCProvider({"a": a, "b": b}, {"L": ("a", "b")}), a, b


def test_routes_by_requester() -> None:
    prov, a, b = _routed()
    assert isinstance(prov, KeyProvider) and prov.source is KeySource.PQC
    prov.get_key("L", "a")
    prov.get_key_by_id("L", "k-a", "b")
    assert a.calls == [("get", "L", "a")]
    assert b.calls == [("by_id", "L", "k-a", "b")]


def test_unknown_requester_generic_errors() -> None:
    prov, _, _ = _routed()
    with pytest.raises(KeyUnavailable, match="unknown endpoint"):
        prov.get_key("L", "zzz")
    with pytest.raises(KeyNotFound, match="key not found"):
        prov.get_key_by_id("L", "k", "zzz")


def test_is_available_needs_both_ends() -> None:
    prov, _, _ = _routed()
    assert prov.is_available("L")
    assert not prov.is_available("nope")
    down, _, _ = _routed(up_b=False)
    assert not down.is_available("L")
    missing = EndpointRoutedPQCProvider({"a": FakeProvider("a", {"L"})}, {"L": ("a", "b")})
    assert not missing.is_available("L")


def test_repr_has_no_key_bytes() -> None:
    prov, _, _ = _routed()
    prov.get_key("L", "a")
    text = repr(prov)
    assert "a" in text and SECRET.hex() not in text and str(SECRET) not in text
    assert "EndpointRoutedPQCProvider(endpoints=['a', 'b'])" == text


def test_router_unknown_peer_raises() -> None:
    router = InMemoryHandshakeRouter()
    with pytest.raises(KeyUnavailable):
        router.request_handshake("ghost", object())
    with pytest.raises(KeyUnavailable):
        router.deliver_confirmation("ghost", object())


def test_close_is_idempotent() -> None:
    n: list[int] = []
    prov = EndpointRoutedPQCProvider({}, {}, [lambda: n.append(1)])
    prov.close()
    prov.close()
    assert n == [1]


def test_duplicate_endpoint_pair_rejected_before_p4_import() -> None:
    with pytest.raises(ValueError):
        build_lab_pqc({"L1": ("A", "B"), "L2": ("B", "A")})


def test_closed_provider_refuses() -> None:
    prov, _, _ = _routed()
    prov.close()
    assert not prov.is_available("L")
    with pytest.raises(KeyUnavailable):
        prov.get_key("L", "a")
    with pytest.raises(KeyUnavailable):
        prov.get_key_by_id("L", "k", "b")


# -- real liboqs -------------------------------------------------------------
needs_pqc = pytest.mark.skipif(not pqc_available(), reason="P4 PQC / liboqs not available")
LINKS = {"L-AB": ("A", "B"), "L-BC": ("B", "C")}


@needs_pqc
def test_trust_store_limited_to_linked_peers() -> None:
    with build_lab_pqc(LINKS) as prov:
        # A and C share no link: A has no provider link to C, nor trusts it.
        with pytest.raises(KeyUnavailable):
            prov.get_key("L-BC", "A")
        assert not prov.is_available("L-XY")
        # Linked pair works.
        key = prov.get_key("L-AB", "A")
        assert len(key.key) == 32


@needs_pqc
def test_unlinked_endpoints_cannot_establish_session() -> None:
    from app.security.pqc_provider import PQCKeyProvider  # type: ignore[import-not-found]

    with build_lab_pqc(LINKS) as prov:
        a_prov = prov._providers["A"]  # pyright: ignore[reportPrivateUsage]
        assert isinstance(a_prov, PQCKeyProvider)
        manager = getattr(a_prov, "_manager")
        with pytest.raises(Exception):
            manager.establish("C")


@needs_pqc
def test_round_trip_via_key_manager_and_one_time_peer_fetch() -> None:
    cfg = QKDLinkConfig(link_id="L-AB", endpoint_a="A", endpoint_b="B", seed=1)
    with build_lab_pqc({"L-AB": ("A", "B")}) as prov:
        km = KeyManager(prov)
        km.register_link(cfg)
        km.link("L-AB").online = False
        sid = km.open_session("L-AB", "A", SecurityPolicy.PQC_ALLOWED)
        key, _ = km.request_key(sid, "A")
        assert key.source is KeySource.PQC
        peer = km.peer_key("L-AB", key.key_id, "B", key.source, key.handshake)
        assert len(key.key) == 32 and hmac.compare_digest(key.key, peer.key)
        with pytest.raises(KeyNotFound):
            km.peer_key("L-AB", key.key_id, "B", key.source, key.handshake)


@needs_pqc
def test_single_link_ok_and_default_clock_is_wall_time() -> None:
    with build_lab_pqc({"L-AB": ("A", "B")}) as prov:
        key = prov.get_key("L-AB", "A")
        assert abs(key.created_at - time.time()) < 5.0


@needs_pqc
def test_close_then_peer_fetch_unavailable() -> None:
    prov = build_lab_pqc({"L-AB": ("A", "B")})
    key = prov.get_key("L-AB", "A")
    prov.close()
    assert prov.close_failures == 0
    with pytest.raises(KeyUnavailable):
        prov.get_key_by_id("L-AB", key.key_id, "B", key.handshake)
