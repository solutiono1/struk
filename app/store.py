"""Small SQLite store for accounts, chats, ledger rows, receipts and approvals.

Deliberately separate from OpenMinion's own state DB. Every read and write is
scoped by account id; the API never queries another account's rows.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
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
    decided_at TEXT,
    sdk_approval_id TEXT,
    expires_at TEXT,
    result_receipt_id TEXT,
    result_json TEXT
);
CREATE TABLE IF NOT EXISTS refunds (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    approval_id TEXT,
    order_id TEXT NOT NULL,
    amount TEXT NOT NULL,
    reason TEXT,
    idempotency_key TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(account_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_messages_account ON messages(account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_receipts_account ON receipts(account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_approvals_account ON approvals(account_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_refunds_account ON refunds(account_id, created_at);
"""

_COLUMN_MIGRATIONS = {
    "approvals": {
        "sdk_approval_id": "TEXT",
        "expires_at": "TEXT",
        "result_receipt_id": "TEXT",
        "result_json": "TEXT",
    },
}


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


def _ensure_columns(conn: sqlite3.Connection) -> None:
    for table, columns in _COLUMN_MIGRATIONS.items():
        existing = {
            str(row["name"])
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for name, kind in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def _migrate_refunds_idempotency(conn: sqlite3.Connection) -> None:
    """Scope refund idempotency per account.

    Early databases had a global UNIQUE(idempotency_key), so a second account
    approving the same refund arguments hit UNIQUE constraint failed. Rebuild
    the table with UNIQUE(account_id, idempotency_key) when needed.
    """

    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'refunds'"
    ).fetchone()
    if row is None:
        return
    sql = str(row["sql"] or "")
    if "UNIQUE(account_id, idempotency_key)" in sql.replace(" ", " "):
        return
    if "UNIQUE (account_id, idempotency_key)" in sql:
        return
    conn.executescript(
        """
        ALTER TABLE refunds RENAME TO refunds_old;
        CREATE TABLE refunds (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            tenant TEXT NOT NULL,
            approval_id TEXT,
            order_id TEXT NOT NULL,
            amount TEXT NOT NULL,
            reason TEXT,
            idempotency_key TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(account_id, idempotency_key)
        );
        INSERT INTO refunds
            (id, account_id, tenant, approval_id, order_id, amount, reason,
             idempotency_key, result_json, created_at)
            SELECT id, account_id, tenant, approval_id, order_id, amount, reason,
                   idempotency_key, result_json, created_at
            FROM refunds_old;
        DROP TABLE refunds_old;
        CREATE INDEX IF NOT EXISTS idx_refunds_account ON refunds(account_id, created_at);
        """
    )


def init_db(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        _ensure_columns(conn)
        _migrate_refunds_idempotency(conn)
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


def get_account_by_google_sub(db_path: Path, google_sub: str) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM accounts WHERE google_sub = ? AND deleted_at IS NULL",
            (google_sub,),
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
                      COALESCE(SUM(CASE WHEN status IN ('ROUTED','ESCALATED') THEN 1 ELSE 0 END), 0) AS success_count,
                      COALESCE(SUM(CASE WHEN status IN ('HELD','APPROVAL_REQUIRED') THEN 1 ELSE 0 END), 0) AS held_count,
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


def normalize_question(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def question_hash(text: str) -> str:
    return hashlib.sha256(normalize_question(text).encode("utf-8")).hexdigest()


def get_cache_entry(
    db_path: Path, *, account_id: str, tenant: str, question: str
) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            """SELECT * FROM cache
               WHERE account_id = ? AND tenant = ? AND question_hash = ?""",
            (account_id, tenant, question_hash(question)),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def put_cache_entry(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    question: str,
    reply: str,
    status: str,
    model: str | None,
    original_receipt_id: str,
) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT OR REPLACE INTO cache
               (account_id, tenant, question_hash, reply, status, model, original_receipt_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                account_id,
                tenant,
                question_hash(question),
                reply,
                status,
                model,
                original_receipt_id,
                now_iso(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def add_approval(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    run_id: str | None,
    tool_name: str,
    invocation_hash: str,
    args: dict[str, Any],
    sdk_approval_id: str | None,
    ttl_seconds: int,
) -> dict[str, Any]:
    approval_id = "apr_" + uuid.uuid4().hex
    created = datetime.now(UTC)
    expires = created + timedelta(seconds=ttl_seconds)
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO approvals
               (id, account_id, tenant, run_id, tool_name, invocation_hash, args_json, status,
                created_at, decided_at, sdk_approval_id, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, NULL, ?, ?)""",
            (
                approval_id,
                account_id,
                tenant,
                run_id,
                tool_name,
                invocation_hash,
                json.dumps(args, sort_keys=True),
                created.isoformat(),
                sdk_approval_id,
                expires.isoformat(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_approval(
    db_path: Path, *, account_id: str, approval_id: str
) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM approvals WHERE id = ? AND account_id = ?",
            (approval_id, account_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_pending_approvals(db_path: Path, account_id: str) -> list[dict[str, Any]]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """SELECT * FROM approvals
               WHERE account_id = ? AND status = 'pending'
               ORDER BY created_at DESC""",
            (account_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def decide_approval(
    db_path: Path, *, account_id: str, approval_id: str, decision: str
) -> dict[str, Any] | None:
    """Atomically move one approval from pending to approved/denied.

    Repeating the same decision returns the stored row (idempotent). An expired
    pending approval becomes ``expired`` and cannot be executed.
    """

    if decision not in {"approved", "denied"}:
        raise ValueError("decision must be 'approved' or 'denied'")
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM approvals WHERE id = ? AND account_id = ?",
            (approval_id, account_id),
        ).fetchone()
        if row is None:
            conn.rollback()
            return None
        current = str(row["status"])
        if current == decision:
            conn.commit()
            return dict(row)
        if current != "pending":
            conn.commit()
            return dict(row)
        expires_at = row["expires_at"]
        if expires_at:
            try:
                expires = datetime.fromisoformat(str(expires_at))
            except ValueError:
                expires = None
            if expires is not None and expires <= datetime.now(UTC):
                conn.execute(
                    "UPDATE approvals SET status = 'expired', decided_at = ? WHERE id = ?",
                    (now_iso(), approval_id),
                )
                conn.commit()
                updated = conn.execute(
                    "SELECT * FROM approvals WHERE id = ?", (approval_id,)
                ).fetchone()
                return dict(updated)
        conn.execute(
            "UPDATE approvals SET status = ?, decided_at = ? WHERE id = ?",
            (decision, now_iso(), approval_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)
        ).fetchone()
        return dict(updated)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_approval_result(
    db_path: Path,
    *,
    account_id: str,
    approval_id: str,
    result_receipt_id: str | None,
    result: dict[str, Any],
) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            """UPDATE approvals SET result_receipt_id = ?, result_json = ?
               WHERE id = ? AND account_id = ?""",
            (
                result_receipt_id,
                json.dumps(result, sort_keys=True),
                approval_id,
                account_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def set_approval_status(
    db_path: Path, *, account_id: str, approval_id: str, status: str
) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            "UPDATE approvals SET status = ?, decided_at = COALESCE(decided_at, ?) WHERE id = ? AND account_id = ?",
            (status, now_iso(), approval_id, account_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_refund_by_key(db_path: Path, *, account_id: str, key: str) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM refunds WHERE account_id = ? AND idempotency_key = ?",
            (account_id, key),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def add_refund(
    db_path: Path,
    *,
    account_id: str,
    tenant: str,
    approval_id: str,
    order_id: str,
    amount: str,
    reason: str,
    idempotency_key: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    refund_id = "rf_" + uuid.uuid4().hex
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO refunds
               (id, account_id, tenant, approval_id, order_id, amount, reason,
                idempotency_key, result_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(account_id, idempotency_key) DO NOTHING""",
            (
                refund_id,
                account_id,
                tenant,
                approval_id,
                order_id,
                amount,
                reason,
                idempotency_key,
                json.dumps(result, sort_keys=True),
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM refunds WHERE account_id = ? AND idempotency_key = ?",
            (account_id, idempotency_key),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def delete_account_data(db_path: Path, account_id: str) -> None:
    conn = connect(db_path)
    try:
        for table in ("messages", "ledger", "receipts", "cache", "approvals", "refunds"):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account_id,))
        conn.execute(
            """UPDATE accounts
               SET deleted_at = ?, google_sub = ?, email = 'deleted',
                   name = NULL, picture = NULL
               WHERE id = ?""",
            (now_iso(), f"deleted:{account_id}", account_id),
        )
        conn.commit()
    finally:
        conn.close()
