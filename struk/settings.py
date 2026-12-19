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


def _float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


# Published list prices (USD per 1M tokens) for the models we ship with. These
# are estimates for the ledger, not billing data: the provider invoice is the
# source of truth. Env vars override them. Source checked 2026-12-18:
# https://models.litellm.ai/models/gemini-3.1-flash-lite-preview
DEFAULT_MODEL_PRICES: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite-preview": (0.25, 1.50),
}


def _model_prices(model: str) -> tuple[float | None, float | None]:
    return DEFAULT_MODEL_PRICES.get(model, (None, None))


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
    base_url: str
    triage_enabled: bool
    triage_model: str
    triage_timeout_seconds: float
    triage_min_confidence: float
    approval_ttl_seconds: int
    cortensor_health_url: str
    cortensor_stats_url: str
    cortensor_timeout_seconds: float
    receipt_keys_dir: Path
    receipt_manifest: Path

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
    model = (os.environ.get("STRUK_MODEL") or "gemini-3.1-flash-lite-preview").strip()
    default_input_price, default_output_price = _model_prices(model)
    input_price = _optional_float("STRUK_INPUT_USD_PER_MTOK")
    output_price = _optional_float("STRUK_OUTPUT_USD_PER_MTOK")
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
        model=model,
        strong_model=(
            os.environ.get("STRUK_STRONG_MODEL")
            or os.environ.get("STRUK_MODEL")
            or "gemini-3.1-flash-lite-preview"
        ).strip(),
        turn_timeout_seconds=_float("STRUK_TURN_TIMEOUT_SECONDS", 180.0),
        input_usd_per_mtok=input_price if input_price is not None else default_input_price,
        output_usd_per_mtok=output_price if output_price is not None else default_output_price,
        base_url=(
            os.environ.get("OPENAI_BASE_URL")
            or "https://generativelanguage.googleapis.com/v1beta/openai"
        ).rstrip("/"),
        triage_enabled=_bool("STRUK_TRIAGE_ENABLED", True),
        triage_model=(
            os.environ.get("STRUK_TRIAGE_MODEL")
            or os.environ.get("STRUK_MODEL")
            or "gemini-3.1-flash-lite-preview"
        ).strip(),
        triage_timeout_seconds=_float("STRUK_TRIAGE_TIMEOUT_SECONDS", 15.0),
        triage_min_confidence=_float("STRUK_TRIAGE_MIN_CONFIDENCE", 0.55),
        approval_ttl_seconds=int(_float("STRUK_APPROVAL_TTL_SECONDS", 3600.0)),
        cortensor_health_url=(
            os.environ.get("CORTENSOR_HEALTH_URL") or "https://api.cortensor.app/health"
        ).strip(),
        cortensor_stats_url=(
            os.environ.get("CORTENSOR_STATS_URL")
            or "https://api.cortensor.app/public/stats/summary"
        ).strip(),
        cortensor_timeout_seconds=_float("CORTENSOR_TIMEOUT_SECONDS", 8.0),
        receipt_keys_dir=_path(os.environ.get("STRUK_KEYS_DIR", ""), data_dir / "keys"),
        receipt_manifest=_path(os.environ.get("STRUK_KEY_MANIFEST", ""), ROOT / "keys.json"),
    )


def ensure_local_dirs(settings: Settings) -> None:
    """Create local state dirs with restrictive permissions (#618 hygiene)."""

    for directory in (
        settings.data_dir,
        settings.openminion_home,
        settings.openminion_data_root,
        settings.receipt_keys_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
        try:
            directory.chmod(0o700)
        except OSError:
            pass
