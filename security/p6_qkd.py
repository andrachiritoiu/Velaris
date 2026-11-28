"""P5's emulated, one-time paired keys for the fictional P6 laboratory."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from hashlib import sha256
from threading import RLock
from time import monotonic

from lab.engine import QkdExchangeUnavailable
from lab.models import Route
from security.encryption import Traffic, context_bytes
from security.key_manager import KeyManager
from security.key_provider import KeyManagementError, KeySource
from security.policies import SecurityPolicy
from security.qkd_emulator import QKDLinkConfig


class P5LabQkd:
    """Run a separate P5 emulated link and key pool for each lab QKD provider."""

    def __init__(
        self,
        gateway_providers: Mapping[str, str],
        enabled_provider_ids: Iterable[str],
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._gateway_providers = dict(gateway_providers)
        enabled = set(enabled_provider_ids)
        self._providers = set(self._gateway_providers.values()) | enabled
        self._manager = KeyManager(clock=clock)
        self._lock = RLock()
        self._sessions: dict[str, str] = {}

        # These paired endpoints represent only the emulated key source. Each
        # delivery's separate traffic context binds the actual lab route peers.
        for provider in sorted(self._providers):
            config = QKDLinkConfig(
                link_id=provider,
                endpoint_a=f"p6-qkd:{provider}:sender",
                endpoint_b=f"p6-qkd:{provider}:receiver",
            )
            self._manager.register_link(config)
            self._manager.link(provider).online = provider in enabled
            self._sessions[provider] = self._manager.open_session(provider, config.endpoint_a, SecurityPolicy.QKD_ONLY)
        self._manager.tick(rounds=2)

    def _ready(self, provider: str | None) -> bool:
        return (
            provider is not None
            and provider in self._providers
            and self._manager.link(provider).online
            and self._manager.qkd_available(provider)
        )

    def is_available(self, route: Route) -> bool:
        with self._lock:
            return self._ready(self._gateway_providers.get(route.gateway_id))

    def available_keys(self, provider_id: str) -> int:
        with self._lock:
            return self._manager.pool_stats(provider_id).available if provider_id in self._providers else 0

    def online(self, provider_id: str) -> bool:
        with self._lock:
            return provider_id in self._providers and self._manager.link(provider_id).online

    def disable(self, provider_id: str) -> None:
        """Disable and drain only the named provider's emulated link."""
        with self._lock:
            if provider_id in self._providers:
                link = self._manager.link(provider_id)
                link.online = False
                self._manager.drain_reserve(provider_id)

    def establish(self, route: Route, context: bytes) -> tuple[Traffic, float | None]:
        with self._lock:
            provider = self._gateway_providers.get(route.gateway_id)
            if provider is None or not self._ready(provider):
                raise QkdExchangeUnavailable("The route's emulated QKD provider has no usable key")

            config = self._manager.link(provider).config
            try:
                sender, _ = self._manager.request_key(self._sessions[provider], config.endpoint_a)
                receiver = self._manager.peer_key(provider, sender.key_id, config.endpoint_b, KeySource.QKD)
            except KeyManagementError:
                raise QkdExchangeUnavailable("The route's emulated QKD key pair is unavailable") from None

            transcript = context_bytes("p5-emulated-qkd", provider, sender.key_id, sha256(context).hexdigest())
            traffic = Traffic.from_secrets(sender.key, receiver.key, transcript)
            expiry = min((t for t in (sender.expires_at, receiver.expires_at) if t is not None), default=None)
            return traffic, expiry
