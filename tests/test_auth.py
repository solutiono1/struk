from __future__ import annotations

import base64
import json
import time

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app import auth
from app.auth import (
    AuthError,
    create_session_token,
    verify_google_credential,
    verify_session_token,
)

SECRET = "test-secret-not-for-production"


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _google_token(key: rsa.RSAPrivateKey, *, audience: str = "client-123") -> str:
    header = {"alg": "RS256", "kid": "test-kid", "typ": "JWT"}
    claims = {
        "iss": "https://accounts.google.com",
        "aud": audience,
        "sub": "google-sub-1",
        "email": "person@example.com",
        "email_verified": True,
        "name": "Person",
        "picture": "https://example.com/p.png",
        "iat": int(time.time()) - 10,
        "exp": int(time.time()) + 600,
    }
    head = _b64(json.dumps(header, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{head}.{body}".encode("ascii")
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{head}.{body}.{_b64(signature)}"


@pytest.fixture()
def google_key_and_jwks(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()

    def _int_bytes(value: int) -> bytes:
        length = (value.bit_length() + 7) // 8
        return value.to_bytes(length, "big")

    jwks = {
        "test-kid": {
            "kty": "RSA",
            "alg": "RS256",
            "kid": "test-kid",
            "n": _b64(_int_bytes(numbers.n)),
            "e": _b64(_int_bytes(numbers.e)),
        }
    }
    monkeypatch.setattr(auth, "_load_jwks", lambda force=False: jwks)
    return key


def test_google_credential_verifies(google_key_and_jwks) -> None:
    token = _google_token(google_key_and_jwks)
    claims = verify_google_credential(token, "client-123")
    assert claims["sub"] == "google-sub-1"
    assert claims["email"] == "person@example.com"


def test_google_credential_rejects_wrong_audience(google_key_and_jwks) -> None:
    token = _google_token(google_key_and_jwks, audience="someone-else")
    with pytest.raises(AuthError):
        verify_google_credential(token, "client-123")


def test_google_credential_rejects_tampered_payload(google_key_and_jwks) -> None:
    token = _google_token(google_key_and_jwks)
    head, body, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    claims["email"] = "attacker@example.com"
    forged_body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    with pytest.raises(AuthError):
        verify_google_credential(f"{head}.{forged_body}.{signature}", "client-123")


def test_session_round_trip() -> None:
    token = create_session_token("acct_123", SECRET)
    assert verify_session_token(token, SECRET) == "acct_123"


def test_session_rejects_tampering() -> None:
    token = create_session_token("acct_123", SECRET)
    body, signature = token.split(".", 1)
    tampered = body[:-1] + ("A" if body[-1] != "A" else "B") + "." + signature
    with pytest.raises(AuthError):
        verify_session_token(tampered, SECRET)


def test_session_rejects_wrong_secret() -> None:
    token = create_session_token("acct_123", SECRET)
    with pytest.raises(AuthError):
        verify_session_token(token, "other-secret")


def test_session_rejects_expired() -> None:
    token = create_session_token("acct_123", SECRET, now=1_000_000)
    with pytest.raises(AuthError):
        verify_session_token(token, SECRET)
