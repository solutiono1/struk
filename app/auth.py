"""Google Sign-In verification and signed session cookies.

We verify the Google ID token locally against Google's published JWKS
(RS256), then issue our own HMAC-signed, httpOnly session cookie. No Google
token is stored; only the verified claims needed to create the account.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException, Request, Response

from app.store import get_account
from struk.settings import Settings, get_settings

SESSION_COOKIE = "struk_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60
_GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
_JWKS_CACHE: dict[str, Any] = {"fetched_at": 0.0, "keys": {}}


class AuthError(ValueError):
    """Raised when a Google credential or session is not valid."""


def _b64url_decode(value: str) -> bytes:
    padding_needed = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding_needed)


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _load_jwks(force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _JWKS_CACHE["keys"] and now - _JWKS_CACHE["fetched_at"] < 3600:
        return _JWKS_CACHE["keys"]
    response = httpx.get(_GOOGLE_JWKS_URL, timeout=15)
    response.raise_for_status()
    payload = response.json()
    keys = {str(key.get("kid")): key for key in payload.get("keys", []) if key.get("kid")}
    if not keys:
        raise AuthError("Google JWKS returned no keys")
    _JWKS_CACHE["keys"] = keys
    _JWKS_CACHE["fetched_at"] = now
    return keys


def _rsa_public_key(jwk: dict[str, Any]) -> rsa.RSAPublicKey:
    n = int.from_bytes(_b64url_decode(jwk["n"]), "big")
    e = int.from_bytes(_b64url_decode(jwk["e"]), "big")
    return rsa.RSAPublicNumbers(e, n).public_key()


def verify_google_credential(credential: str, client_id: str) -> dict[str, Any]:
    """Verify a Google Identity Services ID token and return its claims."""

    if not client_id:
        raise AuthError("GOOGLE_CLIENT_ID is not configured on the server")
    parts = credential.split(".")
    if len(parts) != 3:
        raise AuthError("credential is not a JWT")
    header = json.loads(_b64url_decode(parts[0]))
    claims = json.loads(_b64url_decode(parts[1]))
    if header.get("alg") != "RS256":
        raise AuthError("unsupported token algorithm")
    kid = str(header.get("kid") or "")
    keys = _load_jwks()
    jwk = keys.get(kid)
    if jwk is None:
        keys = _load_jwks(force=True)
        jwk = keys.get(kid)
    if jwk is None:
        raise AuthError("signing key not found")
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    signature = _b64url_decode(parts[2])
    try:
        _rsa_public_key(jwk).verify(
            signature, signing_input, padding.PKCS1v15(), hashes.SHA256()
        )
    except Exception as exc:  # noqa: BLE001 - normalize crypto failures
        raise AuthError("invalid token signature") from exc

    now = int(time.time())
    if str(claims.get("aud")) != client_id:
        raise AuthError("token audience does not match this app")
    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise AuthError("token issuer is not Google")
    if int(claims.get("exp", 0)) < now - 60:
        raise AuthError("token has expired")
    if int(claims.get("iat", 0)) > now + 120:
        raise AuthError("token issued in the future")
    if not claims.get("sub"):
        raise AuthError("token has no subject")
    email_verified = claims.get("email_verified")
    if email_verified in (False, "false", "False", 0, "0"):
        raise AuthError("Google account email is not verified")
    return claims


def create_session_token(account_id: str, secret: str, *, now: int | None = None) -> str:
    issued = int(time.time() if now is None else now)
    payload = {"sub": account_id, "iat": issued, "exp": issued + SESSION_TTL_SECONDS}
    body = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(signature)}"


def verify_session_token(token: str, secret: str) -> str:
    try:
        body, signature_b64 = token.split(".", 1)
    except ValueError as exc:
        raise AuthError("malformed session token") from exc
    expected = hmac.new(
        secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256
    ).digest()
    try:
        provided = _b64url_decode(signature_b64)
    except Exception as exc:  # noqa: BLE001
        raise AuthError("malformed session signature") from exc
    if not hmac.compare_digest(expected, provided):
        raise AuthError("invalid session signature")
    try:
        payload = json.loads(_b64url_decode(body))
    except Exception as exc:  # noqa: BLE001
        raise AuthError("malformed session payload") from exc
    if int(payload.get("exp", 0)) < int(time.time()):
        raise AuthError("session has expired")
    account_id = str(payload.get("sub") or "")
    if not account_id:
        raise AuthError("session has no account")
    return account_id


def set_session_cookie(response: Response, settings: Settings, account_id: str) -> None:
    token = create_session_token(account_id, settings.session_secret)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.is_secure_origin,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def require_account(request: Request) -> dict[str, Any]:
    settings = get_settings()
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        raise HTTPException(status_code=401, detail="sign in required")
    try:
        account_id = verify_session_token(token, settings.session_secret)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    account = get_account(settings.db_path, account_id)
    if account is None:
        raise HTTPException(status_code=401, detail="account not found")
    return account
