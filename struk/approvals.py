"""Approval binding and execution.

OpenMinion's approval callback gives us the exact tool name, arguments and SDK
approval id. We bind those to a SHA-256 invocation hash, deny the in-loop call,
and only the approval endpoint can execute the stored invocation after a human
decision. The execution is idempotent by that hash.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from struk.tools.retail import RefundError, issue_refund_impl
from struk.settings import Settings


class ApprovalError(ValueError):
    """Raised when an approval cannot be executed."""


def invocation_hash(tool_name: str, args: dict[str, Any]) -> str:
    body = json.dumps(
        {"tool": tool_name, "args": args},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def execute_approved(settings: Settings, *, account_id: str, approval: dict[str, Any]) -> dict[str, Any]:
    tool_name = str(approval.get("tool_name") or "")
    if tool_name != "issue_refund":
        raise ApprovalError(f"tool {tool_name!r} is not executable through approvals")
    try:
        args = json.loads(approval.get("args_json") or "{}")
    except json.JSONDecodeError as exc:
        raise ApprovalError("stored approval arguments are not valid JSON") from exc
    if not isinstance(args, dict):
        raise ApprovalError("stored approval arguments are not an object")
    try:
        return issue_refund_impl(
            db_path=settings.db_path,
            account_id=account_id,
            tenant=str(approval.get("tenant") or "retail"),
            approval_id=str(approval.get("id") or ""),
            order_id=str(args.get("order_id") or ""),
            amount=float(args.get("amount") or 0),
            reason=str(args.get("reason") or ""),
            idempotency_key=str(approval.get("invocation_hash") or ""),
        )
    except RefundError as exc:
        raise ApprovalError(str(exc)) from exc
