from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from app.domain.shared.errors import Error
from app.domain.shared.result import Result

if TYPE_CHECKING:
    from app.application.auth.session import Principal


@dataclass(frozen=True, slots=True)
class AccessToken:
    token: str
    expires_in_seconds: int


@runtime_checkable
class TokenService(Protocol):
    def issue(self, principal: Principal) -> AccessToken: ...

    def verify(self, token: str) -> Result[Principal, Error]: ...
