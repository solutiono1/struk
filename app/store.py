"""Small SQLite store for accounts, chats, ledger rows and receipts.

Deliberately separate from OpenMinion's own state DB. Every write is scoped by
account id; the API never queries another account's rows.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    google_sub TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    name TEXT,
    picture TEXT,
    created_at TEXT NOT NULL,
    consent_at TEXT,
    age_confirmed_at TEXT,
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    status TEXT,
    receipt_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ledger (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    run_id TEXT,
    receipt_id TEXT,
    status TEXT NOT NULL,
    model TEXT,
    cost REAL,
    cost_json TEXT,
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    run_id TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache (
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    question_hash TEXT NOT NULL,
    reply TEXT NOT NULL,
    status TEXT NOT NULL,
    model TEXT,
    original_receipt_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (account_id, tenant, question_hash)
);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    run_id TEXT,
    tool_name TEXT NOT NULL,
    invocation_hash TEXT NOT NULL,
    args_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_account ON messages(account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_receipts_account ON receipts(account_id, created_at);
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        db_path.parent.chmod(0o700)
    except OSError:
        pass
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
    try:
        os.chmod(db_path, 0o600)
    except OSError:
        pass


def upsert_account(
    db_path: Path,
    *,
    google_sub: str,
    email: str,
    name: str | None,
    picture: str | None,
    consent: bool = False,
    age_confirmed: bool = False,
) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM accounts WHERE google_sub = ? AND deleted_at IS NULL",
            (google_sub,),
        ).fetchone()
        if row is None:
            account_id = uuid.uuid4().hex
            created = now_iso()
            conn.execute(
                """INSERT INTO accounts
                   (id, google_sub, email, name, picture, created_at, consent_at, age_confirmed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    account_id,
                    google_sub,
                    email,
                    name,
                    picture,
                    created,
                    created if consent else None,
                    created if age_confirmed else None,
                ),
            )
            conn.commit()
        else:
            account_id = row["id"]
            updates: list[str] = ["email = ?", "name = ?", "picture = ?"]
            values: list[Any] = [email, name, picture]
            if consent and not row["consent_at"]:
                updates.append("consent_at = ?")
                values.append(now_iso())
            if age_confirmed and not row["age_confirmed_at"]:
                updates.append("age_confirmed_at = ?")
                values.append(now_iso())
            values.append(account_id)
            conn.execute(f"UPDATE accounts SET {', '.join(updates)} WHERE id = ?", values)
            conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_account(db_path: Path, account_id: str) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM accounts WHERE id = ? AND deleted_at IS NULL", (account_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def add_message(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    role: str,
    content: str,
    status: str | None = None,
    receipt_id: str | None = None,
) -> str:
    message_id = uuid.uuid4().hex
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO messages (id, account_id, tenant, role, content, status, receipt_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (message_id, account_id, tenant, role, content, status, receipt_id, now_iso()),
        )
        conn.commit()
        return message_id
    finally:
        conn.close()


def add_ledger(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    run_id: str | None,
    receipt_id: str | None,
    status: str,
    model: str | None,
    cost: float | None,
    cost_json: dict[str, Any],
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> str:
    ledger_id = uuid.uuid4().hex
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO ledger
               (id, account_id, tenant, run_id, receipt_id, status, model, cost, cost_json,
                input_tokens, output_tokens, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ledger_id,
                account_id,
                tenant,
                run_id,
                receipt_id,
                status,
                model,
                cost,
                json.dumps(cost_json, sort_keys=True),
                input_tokens,
                output_tokens,
                now_iso(),
            ),
        )
        conn.commit()
        return ledger_id
    finally:
        conn.close()


def add_receipt(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    run_id: str | None,
    receipt_id: str,
    payload: dict[str, Any],
) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT OR REPLACE INTO receipts (id, account_id, tenant, run_id, payload, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                receipt_id,
                account_id,
                tenant,
                run_id,
                json.dumps(payload, sort_keys=True),
                now_iso(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_receipt(db_path: Path, *, account_id: str, receipt_id: str) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT payload FROM receipts WHERE id = ? AND account_id = ?",
            (receipt_id, account_id),
        ).fetchone()
        return json.loads(row["payload"]) if row else None
    finally:
        conn.close()


def usage_for_account(db_path: Path, account_id: str) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS request_count,
                      COALESCE(SUM(cost), 0) AS total_cost,
                      COALESCE(SUM(input_tokens), 0) AS input_tokens,
                      COALESCE(SUM(output_tokens), 0) AS output_tokens,
                      COALESCE(SUM(CASE WHEN status LIKE 'CACHE_HIT%' THEN 1 ELSE 0 END), 0) AS cache_hits
               FROM ledger WHERE account_id = ?""",
            (account_id,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def delete_account_data(db_path: Path, account_id: str) -> None:
    conn = connect(db_path)
    try:
        for table in ("messages", "ledger", "receipts", "cache", "approvals"):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account_id,))
        conn.execute("UPDATE accounts SET deleted_at = ? WHERE id = ?", (now_iso(), account_id))
        conn.commit()
    finally:
        conn.close()
