"""Translate a bearer credential into a Principal."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.auth.session import Principal, TokenInput
from app.application.ports.token_service import TokenService
from app.domain.shared.errors import Error
from app.domain.shared.result import Result


@dataclass(frozen=True, slots=True)
class AuthenticateToken:
    token_service: TokenService

    def execute(self, data: TokenInput) -> Result[Principal, Error]:
        return self.token_service.verify(data.token)
