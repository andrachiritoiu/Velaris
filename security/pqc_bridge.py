"""Bridge from P5's central KeyManager to P4's endpoint-local PQC provider.

P4's ``PQCKeyProvider`` is endpoint-local (one per endpoint, each with its own
``SessionManager``), while P5's ``KeyManager`` takes ONE ``KeyProvider``.
``EndpointRoutedPQCProvider`` dispatches on ``requester_id`` to the right
endpoint-local provider. ``build_lab_pqc`` wires a whole lab with real
ML-KEM-768 + ML-DSA-65 and an in-process transport (``InMemoryHandshakeRouter``).

Lab only: everything runs in one process, there is no network. Key bytes are
never held, logged or shown here.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace, TracebackType
from typing import Any, Callable, Mapping

from security.key_provider import (
    KeyMaterial,
    KeyNotFound,
    KeyProvider,
    KeySource,
    KeyUnavailable,
)

_BACKEND = Path(__file__).resolve().parent.parent / "backend"
_GENERIC = "key not found"


class InMemoryHandshakeRouter:
    """P5's lab ``SessionTransport``: in-process, no network.

    Dispatches ``request_handshake`` / ``deliver_confirmation`` to the
    ``SessionManager`` registered under the peer's ``local_identity``.
    """

    def __init__(self) -> None:
        self._managers: dict[str, Any] = {}

    def register(self, manager: Any) -> None:
        self._managers[manager.local_identity] = manager

    def _peer(self, peer_id: str) -> Any:
        manager = self._managers.get(peer_id)
        if manager is None:
            raise KeyUnavailable("unknown handshake peer")
        return manager

    def request_handshake(self, peer_id: str, offer: Any) -> Any:
        return self._peer(peer_id).accept_offer(offer)

    def deliver_confirmation(self, peer_id: str, confirmation: Any) -> None:
        self._peer(peer_id).receive_confirmation(confirmation)

    def __repr__(self) -> str:
        return f"InMemoryHandshakeRouter(endpoints={sorted(self._managers)})"


class EndpointRoutedPQCProvider:
    """``KeyProvider`` (source PQC) routing to per-endpoint P4 providers."""

    def __init__(
        self,
        providers: Mapping[str, KeyProvider],
        links: Mapping[str, tuple[str, str]] | None = None,
        closers: list[Callable[[], None]] | None = None,
    ) -> None:
        self._providers: dict[str, KeyProvider] = dict(providers)
        self._links: dict[str, tuple[str, str]] = dict(links or {})
        self._closers: list[Callable[[], None]] = list(closers or [])
        self._closed = False
        self.close_failures = 0

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        """True only if both endpoints of the link have a provider saying yes."""
        ends = self._links.get(link_id)
        if self._closed or ends is None:
            return False
        for end in ends:
            prov = self._providers.get(end)
            if prov is None or not prov.is_available(link_id):
                return False
        return True

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        if self._closed:
            raise KeyUnavailable("provider closed")
        prov = self._providers.get(requester_id)
        if prov is None:
            raise KeyUnavailable("unknown endpoint")
        return prov.get_key(link_id, requester_id)

    def get_key_by_id(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        handshake: bytes | None = None,
    ) -> KeyMaterial:
        if self._closed:
            raise KeyUnavailable("provider closed")
        prov = self._providers.get(requester_id)
        if prov is None:
            raise KeyNotFound(_GENERIC)
        return prov.get_key_by_id(link_id, key_id, requester_id, handshake)

    def close(self) -> None:
        """Close sessions, endpoints and ML-DSA keys. Idempotent.

        Each step is isolated so one failure cannot skip the rest; failures are
        swallowed and only counted in ``close_failures``.
        """
        self._closed = True
        closers, self._closers = self._closers, []
        for fn in closers:
            try:
                fn()
            except Exception:
                self.close_failures += 1

    def __enter__(self) -> EndpointRoutedPQCProvider:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"EndpointRoutedPQCProvider(endpoints={sorted(self._providers)})"


def _import_p4() -> Any:
    """Import P4's modules (backend/ on sys.path); raises on failure."""
    backend = str(_BACKEND)
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.security import (  # type: ignore[import-not-found]
        authentication,
        handshake,
        pqc_provider,
        session,
    )

    origin = Path(getattr(pqc_provider, "__file__", "") or "").resolve()
    if (_BACKEND / "app" / "security").resolve() not in origin.parents:
        raise ImportError("app.security is not this repo's P4 package")
    return SimpleNamespace(auth=authentication, hs=handshake, prov=pqc_provider, sess=session)


def build_lab_pqc(
    links: Mapping[str, tuple[str, str]],
    *,
    ttl_seconds: float = 300.0,
    clock: Callable[[], float] | None = None,
) -> EndpointRoutedPQCProvider:
    """Build real P4 PQC for ``links`` (link_id -> (endpoint_a, endpoint_b)).

    One ML-DSA identity per distinct endpoint; each endpoint trusts ONLY the
    public keys of its peers on the given links. Raises ``ValueError`` if an
    unordered endpoint pair appears on more than one link, and ``KeyUnavailable``
    if P4 or liboqs is unavailable.

    ``clock`` (default ``time.time``) stamps PQC key ``created_at``/``expires_at``;
    those are only meaningful against that same clock, so pass the clock you give
    ``KeyManager``.
    """
    seen: set[frozenset[str]] = set()
    for lid, (a, b) in links.items():
        pair = frozenset((a, b))
        if pair in seen:
            raise ValueError(
                "an endpoint pair may appear on only one link (P4 sessions are not bound to link_id)"
            )
        seen.add(pair)
    try:
        p4 = _import_p4()
    except Exception:
        raise KeyUnavailable("PQC provider unavailable") from None

    keys: dict[str, Any] = {}
    endpoints: list[Any] = []
    managers: list[Any] = []
    closers: list[Callable[[], None]] = []

    def cleanup() -> None:
        failed = 0

        def attempt(fn: Callable[[], None]) -> None:
            nonlocal failed
            try:
                fn()
            except Exception:
                failed += 1

        for mgr in managers:
            try:
                ids = [m.session_id for m in mgr.list_sessions()]
            except Exception:
                failed += 1
                ids = []
            for sid in ids:
                attempt(lambda m=mgr, i=sid: m.close(i))
        for ep in endpoints:
            attempt(ep.close)
        for k in keys.values():
            attempt(k.close)
        if failed:
            raise RuntimeError("cleanup failures")

    try:
        peers: dict[str, set[str]] = {}
        plinks: dict[str, list[Any]] = {}
        for lid, (a, b) in links.items():
            link = p4.prov.PQCLink(lid, a, b)
            for me, other in ((a, b), (b, a)):
                peers.setdefault(me, set()).add(other)
                plinks.setdefault(me, []).append(link)
        for name in peers:
            keys[name] = p4.auth.MLDSASigningKey.generate()
        router = InMemoryHandshakeRouter()
        clk = clock if clock is not None else time.time
        providers: dict[str, KeyProvider] = {}
        for name, others in peers.items():
            trust = p4.auth.TrustStore({o: keys[o].public_key for o in others})
            ep = p4.hs.HandshakeEndpoint(name, keys[name], trust)
            endpoints.append(ep)
            mgr = p4.sess.SessionManager(ep, router, ttl_seconds=ttl_seconds, clock=clk)
            managers.append(mgr)
            router.register(mgr)
            providers[name] = p4.prov.PQCKeyProvider(name, mgr, plinks[name])
    except Exception:
        try:
            cleanup()
        except Exception:
            pass
        raise KeyUnavailable("PQC provider unavailable") from None
    closers.append(cleanup)
    return EndpointRoutedPQCProvider(providers, links, closers)


def pqc_available() -> bool:
    """True if ``build_lab_pqc`` can work (P4 importable, liboqs loads)."""
    try:
        with build_lab_pqc({"probe": ("probe-a", "probe-b")}):
            return True
    except Exception:
        return False
