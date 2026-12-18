"""Read-only guard around broker SDK clients.

The broker API keys CAN place trades. This wrapper makes it impossible for
this codebase to call anything except an explicit allow-list of read methods:
any other attribute (submit_order, place_order, cancel_order, ...) raises
immediately, before any network call. Tests assert this.
"""
from __future__ import annotations

from typing import Any, Iterable


class ReadOnlyViolation(PermissionError):
    pass


class ReadOnly:
    __slots__ = ("_client", "_allowed", "_label")

    def __init__(self, client: Any, allowed: Iterable[str], label: str) -> None:
        object.__setattr__(self, "_client", client)
        object.__setattr__(self, "_allowed", frozenset(allowed))
        object.__setattr__(self, "_label", label)

    def __getattr__(self, name: str) -> Any:
        if name not in self._allowed:
            raise ReadOnlyViolation(
                f"{self._label}: '{name}' is blocked. This portal is read-only; "
                "place trades in the broker's own app."
            )
        return getattr(self._client, name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise ReadOnlyViolation(f"{self._label}: client is immutable")

    def __repr__(self) -> str:  # never expose the inner client (holds credentials)
        return f"<ReadOnly {self._label}>"
