"""Process settings loaded from environment / .env.

Secrets never live in the repository. The OpenMinion provider config points at
an environment variable for the API key; this module only reads paths and public
configuration.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(value: str, default: Path) -> Path:
    raw = (value or "").strip()
    if not raw:
        return default
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else (ROOT / candidate).resolve()


def _optional_float(name: str) -> float | None:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path
    db_path: Path
    openminion_config: Path
    openminion_home: Path
    openminion_data_root: Path
    web_dir: Path
    google_client_id: str
    session_secret: str
    origin: str
    model: str
    strong_model: str
    turn_timeout_seconds: float
    input_usd_per_mtok: float | None
    output_usd_per_mtok: float | None

    @property
    def is_secure_origin(self) -> bool:
        return self.origin.startswith("https://")


def get_settings() -> Settings:
    data_dir = _path(os.environ.get("STRUK_DATA_DIR", ""), ROOT / "data")
    om_home = _path(os.environ.get("OPENMINION_HOME", ""), ROOT / ".openminion")
    om_data = _path(os.environ.get("OPENMINION_DATA_ROOT", ""), om_home)
    session_secret = (os.environ.get("SESSION_SECRET") or "").strip()
    if not session_secret:
        # Local development only. Set SESSION_SECRET in any deployed instance so
        # sessions survive restarts and are not forgeable across processes.
        session_secret = secrets.token_urlsafe(48)
    timeout_raw = (os.environ.get("STRUK_TURN_TIMEOUT_SECONDS") or "120").strip()
    try:
        timeout = float(timeout_raw)
    except ValueError:
        timeout = 120.0
    return Settings(
        root=ROOT,
        data_dir=data_dir,
        db_path=data_dir / "struk.db",
        openminion_config=_path(
            os.environ.get("STRUK_OPENMINION_CONFIG", ""),
            ROOT / "config" / "openminion" / "agents.json",
        ),
        openminion_home=om_home,
        openminion_data_root=om_data,
        web_dir=_path(os.environ.get("STRUK_WEB_DIR", ""), ROOT / "web"),
        google_client_id=(os.environ.get("GOOGLE_CLIENT_ID") or "").strip(),
        session_secret=session_secret,
        origin=(os.environ.get("STRUK_ORIGIN") or "http://localhost:8000").rstrip("/"),
        model=(os.environ.get("STRUK_MODEL") or "gemini-3.1-flash-lite-preview").strip(),
        strong_model=(
            os.environ.get("STRUK_STRONG_MODEL")
            or os.environ.get("STRUK_MODEL")
            or "gemini-3.1-flash-lite-preview"
        ).strip(),
        turn_timeout_seconds=timeout,
        input_usd_per_mtok=_optional_float("STRUK_INPUT_USD_PER_MTOK"),
        output_usd_per_mtok=_optional_float("STRUK_OUTPUT_USD_PER_MTOK"),
    )


def ensure_local_dirs(settings: Settings) -> None:
    """Create local state dirs with restrictive permissions (#618 hygiene)."""

    for directory in (
        settings.data_dir,
        settings.openminion_home,
        settings.openminion_data_root,
    ):
        directory.mkdir(parents=True, exist_ok=True)
        try:
            directory.chmod(0o700)
        except OSError:
            pass
