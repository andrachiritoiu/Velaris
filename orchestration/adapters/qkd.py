"""Project P5 KeyManager status into the P1 key status contract."""

from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from models.topology import KeyProvider, KeySource, ResourceStatus


class PoolStatus(Protocol):
    @property
    def available(self) -> int: ...


class LinkStatus(Protocol):
    @property
    def link_id(self) -> str: ...

    @property
    def online(self) -> bool: ...

    @property
    def pool(self) -> PoolStatus: ...


def qkd_key_status(
    read_links: Callable[[], Sequence[LinkStatus]],
) -> Callable[[], Awaitable[list[KeyProvider]]]:
    async def read_providers() -> list[KeyProvider]:
        return [
            KeyProvider(
                id=link.link_id,
                source=KeySource.QKD_EMULATED,
                status=ResourceStatus.AVAILABLE if link.online and link.pool.available > 0
                else ResourceStatus.UNAVAILABLE,
            )
            for link in read_links()
        ]

    return read_providers
