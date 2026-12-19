from __future__ import annotations

from pathlib import Path

from app import store


def test_accounts_are_isolated(tmp_path: Path) -> None:
    db = tmp_path / "struk.db"
    store.init_db(db)
    a = store.upsert_account(
        db, google_sub="google-a", email="a@example.com", name="A", picture=None
    )
    b = store.upsert_account(
        db, google_sub="google-b", email="b@example.com", name="B", picture=None
    )
    assert a["id"] != b["id"]
    assert store.get_account(db, a["id"])["email"] == "a@example.com"

    store.add_message(db, account_id=a["id"], tenant="retail", role="user", content="hello A")
    store.add_message(db, account_id=b["id"], tenant="retail", role="user", content="hello B")
    conn = store.connect(db)
    try:
        a_rows = conn.execute(
            "SELECT content FROM messages WHERE account_id = ?", (a["id"],)
        ).fetchall()
        b_rows = conn.execute(
            "SELECT content FROM messages WHERE account_id = ?", (b["id"],)
        ).fetchall()
    finally:
        conn.close()
    assert [row["content"] for row in a_rows] == ["hello A"]
    assert [row["content"] for row in b_rows] == ["hello B"]


def test_upsert_account_is_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "struk.db"
    store.init_db(db)
    first = store.upsert_account(
        db, google_sub="google-a", email="a@example.com", name="A", picture=None
    )
    second = store.upsert_account(
        db,
        google_sub="google-a",
        email="a@example.com",
        name="A2",
        picture="pic",
        consent=True,
        age_confirmed=True,
    )
    assert first["id"] == second["id"]
    assert second["name"] == "A2"
    assert second["consent_at"]
    assert second["age_confirmed_at"]


def test_usage_only_counts_own_account(tmp_path: Path) -> None:
    db = tmp_path / "struk.db"
    store.init_db(db)
    a = store.upsert_account(
        db, google_sub="google-a", email="a@example.com", name="A", picture=None
    )
    b = store.upsert_account(
        db, google_sub="google-b", email="b@example.com", name="B", picture=None
    )
    store.add_ledger(
        db,
        account_id=a["id"],
        tenant="retail",
        run_id="r1",
        receipt_id="rcpt1",
        status="ROUTED",
        model="m",
        cost=0.5,
        cost_json={},
        input_tokens=10,
        output_tokens=2,
    )
    store.add_ledger(
        db,
        account_id=b["id"],
        tenant="retail",
        run_id="r2",
        receipt_id="rcpt2",
        status="CACHE_HIT",
        model="cache",
        cost=0.0,
        cost_json={},
    )
    usage = store.usage_for_account(db, a["id"])
    assert usage["request_count"] == 1
    assert usage["total_cost"] == 0.5
    assert usage["cache_hits"] == 0
