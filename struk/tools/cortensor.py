"""Cortensor tenant tools.

Both tools are read-only. Live public endpoints are tried first with a short
timeout; if either call fails, the response is assembled from a bundled
snapshot and labelled with its capture time. The assistant must never present a
snapshot as live data.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from openminion import tool

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SNAPSHOT_PATH = ROOT / "tenants" / "fixtures" / "cortensor_snapshot.json"


def _snapshot_path() -> Path:
    raw = (os.environ.get("STRUK_FIXTURES_DIR") or "").strip()
    if not raw:
        return DEFAULT_SNAPSHOT_PATH
    base = Path(raw).expanduser()
    if not base.is_absolute():
        base = (ROOT / base).resolve()
    candidate = base / "cortensor_snapshot.json"
    return candidate if candidate.exists() else DEFAULT_SNAPSHOT_PATH


def observed_now() -> str:
    return datetime.now(UTC).isoformat()


def _snapshot() -> dict[str, Any]:
    return json.loads(_snapshot_path().read_text(encoding="utf-8"))


def _timeout() -> float:
    try:
        return float(os.environ.get("CORTENSOR_TIMEOUT_SECONDS", "8"))
    except ValueError:
        return 8.0


def _health_url() -> str:
    return os.environ.get("CORTENSOR_HEALTH_URL", "https://api.cortensor.app/health")


def _stats_url() -> str:
    return os.environ.get(
        "CORTENSOR_STATS_URL", "https://api.cortensor.app/public/stats/summary"
    )


def _normalize_health(raw: dict[str, Any]) -> dict[str, Any]:
    capacity = raw.get("router_capacity") or {}
    models = []
    for item in raw.get("models") or []:
        if isinstance(item, dict):
            models.append(
                {
                    "alias": item.get("alias"),
                    "session_count": item.get("session_count"),
                    "capacity_state": item.get("capacity_state"),
                }
            )
    return {
        "service": raw.get("service"),
        "environment": raw.get("environment"),
        "status": raw.get("status"),
        "maintenance_mode": raw.get("maintenance_mode"),
        "tracked_session_count": capacity.get("tracked_session_count"),
        "router_pools": raw.get("router_pools") or [],
        "models": models,
        "upstream_timeout_seconds": raw.get("upstream_timeout_seconds"),
    }


def _normalize_stats(raw: dict[str, Any]) -> dict[str, Any]:
    summary = raw.get("summary") or {}
    status = raw.get("status") or {}
    window = raw.get("window") or {}
    success = summary.get("success_rate")
    try:
        success_pct = round(float(success) * 100, 2) if success is not None else None
    except (TypeError, ValueError):
        success_pct = None
    try:
        p50 = round(float(summary.get("p50_latency_ms")) / 1000, 3)
    except (TypeError, ValueError):
        p50 = None
    try:
        p95 = round(float(summary.get("p95_latency_ms")) / 1000, 3)
    except (TypeError, ValueError):
        p95 = None
    return {
        "window_hours": 24,
        "window_label": window.get("label"),
        "requests_total": summary.get("requests_total"),
        "requests_completed": summary.get("requests_completed"),
        "requests_failed": summary.get("requests_failed"),
        "success_rate_pct": success_pct,
        "p50_latency_s": p50,
        "p95_latency_s": p95,
        "state": status.get("state"),
        "headline": status.get("headline"),
        "generated_at": raw.get("generated_at"),
    }


def _fetch_json(url: str) -> dict[str, Any]:
    response = httpx.get(url, timeout=_timeout(), follow_redirects=True)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("endpoint did not return a JSON object")
    return payload


def _network_status() -> dict[str, Any]:
    snapshot = _snapshot()
    errors: list[str] = []
    health: dict[str, Any] | None = None
    stats: dict[str, Any] | None = None
    health_source = "bundled_snapshot"
    stats_source = "bundled_snapshot"
    try:
        health = _normalize_health(_fetch_json(_health_url()))
        health_source = "live"
    except Exception as exc:  # noqa: BLE001 - recorded, then fallback
        errors.append(f"health: {type(exc).__name__}: {exc}"[:240])
    try:
        stats = _normalize_stats(_fetch_json(_stats_url()))
        stats_source = "live"
    except Exception as exc:  # noqa: BLE001 - recorded, then fallback
        errors.append(f"stats: {type(exc).__name__}: {exc}"[:240])
    if health is None:
        health = snapshot["health"]
    if stats is None:
        stats = snapshot["stats"]
    if health_source == "live" and stats_source == "live":
        source = "live"
    elif health_source == "live" or stats_source == "live":
        source = "live_partial"
    else:
        source = "bundled_snapshot"
    return {
        "source": source,
        "health_source": health_source,
        "stats_source": stats_source,
        "observed_at": observed_now(),
        "captured_at": snapshot.get("captured_at"),
        "health": health,
        "stats": stats,
        "errors": errors,
    }


@tool(min_scope="READ_ONLY", idempotent=True)
def check_network_status() -> dict[str, Any]:
    """Read the public Cortensor gateway health and 24h success/latency stats."""

    return _network_status()


@tool(min_scope="READ_ONLY", idempotent=True)
def lookup_model_catalog() -> dict[str, Any]:
    """List Cortensor model pools, session counts and capacity state."""

    status = _network_status()
    models = status["health"].get("models") or []
    return {
        "source": status["source"],
        "observed_at": status["observed_at"],
        "captured_at": status["captured_at"],
        "models": models,
        "router_pools": status["health"].get("router_pools") or [],
        "errors": status["errors"],
    }
