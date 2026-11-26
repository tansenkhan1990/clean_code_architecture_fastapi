"""HS256 access tokens with pinned algorithm, issuer, audience and expiry."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt

from app.application.auth.session import Principal, create_principal
from app.application.ports.token_service import AccessToken
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err

ALGORITHM = "HS256"
REQUIRED_CLAIMS = ["exp", "iat", "sub", "iss", "aud"]


class JwtTokenService:
    def __init__(
        self,
        *,
        secret: str,
        issuer: str,
        audience: str,
        ttl_seconds: int,
    ) -> None:
        self._secret = secret
        self._issuer = issuer
        self._audience = audience
        self._ttl_seconds = ttl_seconds

    def issue(self, principal: Principal) -> AccessToken:
        now = datetime.now(UTC)
        payload = {
            **principal.to_claims(),
            "iss": self._issuer,
            "aud": self._audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self._ttl_seconds)).timestamp()),
            "jti": uuid4().hex,
        }
        token = jwt.encode(payload, self._secret, algorithm=ALGORITHM)

        return AccessToken(token=token, expires_in_seconds=self._ttl_seconds)

    def verify(self, token: str) -> Result[Principal, Error]:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.PyJWTError:
            return err(
                Error(
                    type="unauthorized",
                    message="Invalid or expired access token",
                )
            )

        return create_principal(
            customer_id=claims.get("sub"),
            role=claims.get("role"),
            email=claims.get("email", ""),
        )
