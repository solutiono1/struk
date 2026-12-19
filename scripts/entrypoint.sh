#!/usr/bin/env bash
set -euo pipefail

# Derive the public origin on Railway when it is not set explicitly.
if [ -z "${STRUK_ORIGIN:-}" ] && [ -n "${RAILWAY_PUBLIC_DOMAIN:-}" ]; then
  export STRUK_ORIGIN="https://${RAILWAY_PUBLIC_DOMAIN}"
fi

# Generate signing keys on first boot (persisted on the mounted volume).
MANIFEST="${STRUK_KEY_MANIFEST:-/app/keys.json}"
if [ ! -f "$MANIFEST" ]; then
  echo "struk: generating receipt signing keys at $MANIFEST"
  python -m struk.signing --init
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
