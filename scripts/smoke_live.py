#!/usr/bin/env python
"""Live smoke run through the real FastAPI routes and OpenMinion runtime.

This is an operator script, not an auth bypass: it requires SESSION_SECRET and
mints a cookie for a local smoke account exactly as the server would after a
Google sign-in. The app's HTTP surface still has no bypass flag.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

import app.main as main
from app.auth import SESSION_COOKIE, create_session_token
from app.store import init_db, upsert_account


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "message", nargs="?", default="Reply in one short sentence: what is this ledger for?"
    )
    parser.add_argument("--tenant", default="retail", choices=["retail", "cortensor"])
    args = parser.parse_args()

    secret = (os.environ.get("SESSION_SECRET") or "").strip()
    if not secret:
        print("SESSION_SECRET is required (same value the app would use).", file=sys.stderr)
        return 2
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        print("GEMINI_API_KEY is required.", file=sys.stderr)
        return 2

    init_db(main.settings.db_path)
    account = upsert_account(
        main.settings.db_path,
        google_sub="local-smoke",
        email="smoke@struk.local",
        name="Smoke",
        picture=None,
        consent=True,
        age_confirmed=True,
    )
    token = create_session_token(account["id"], secret)
    client = TestClient(main.app)
    client.cookies.set(SESSION_COOKIE, token)
    response = client.post(
        "/api/chat", json={"message": args.message, "tenant": args.tenant}, timeout=180
    )
    print("HTTP", response.status_code)
    try:
        payload = response.json()
    except Exception:
        print(response.text)
        return 1
    print(json.dumps(payload, indent=2)[:8000])
    return 0 if response.status_code == 200 and payload.get("status") == "ROUTED" else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
