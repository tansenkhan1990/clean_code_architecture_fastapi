from __future__ import annotations

from app.application.auth.session import Principal
from app.domain.shared.result import Err, Ok
from app.infrastructure.auth.jwt_service import JwtTokenService

from tests.support.fakes import TEST_JWT_SECRET

SERVICE = JwtTokenService(
    secret=TEST_JWT_SECRET,
    issuer="test-issuer",
    audience="test-audience",
    ttl_seconds=900,
)
PRINCIPAL = Principal(customer_id="cus_1", role="customer", email="alice@example.com")


def test_issue_and_verify_roundtrip() -> None:
    token = SERVICE.issue(PRINCIPAL)

    result = SERVICE.verify(token.token)

    assert isinstance(result, Ok)
    assert result.value == PRINCIPAL
    assert token.expires_in_seconds == 900


def test_tampered_token_is_rejected() -> None:
    token = SERVICE.issue(PRINCIPAL).token
    head, payload, signature = token.split(".")
    tampered = ".".join([head, payload, signature[:-2] + "aa"])

    result = SERVICE.verify(tampered)

    assert isinstance(result, Err)
    assert result.error.type == "unauthorized"


def test_wrong_audience_or_issuer_is_rejected() -> None:
    other = JwtTokenService(
        secret=TEST_JWT_SECRET,
        issuer="someone-else",
        audience="other-api",
        ttl_seconds=900,
    )

    result = SERVICE.verify(other.issue(PRINCIPAL).token)

    assert isinstance(result, Err)


def test_garbage_token_is_rejected() -> None:
    assert isinstance(SERVICE.verify("not-a-token"), Err)
