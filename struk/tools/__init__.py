"""Tenant tool registries."""

from __future__ import annotations

from struk.tools.cortensor import check_network_status, lookup_model_catalog
from struk.tools.retail import (
    RefundError,
    get_return_policy,
    issue_refund,
    issue_refund_impl,
    lookup_order,
)

RETAIL_TOOLS = [lookup_order, get_return_policy, issue_refund]
CORTENSOR_TOOLS = [check_network_status, lookup_model_catalog]

TENANT_TOOLS = {
    "retail": RETAIL_TOOLS,
    "cortensor": CORTENSOR_TOOLS,
}

__all__ = [
    "CORTENSOR_TOOLS",
    "RETAIL_TOOLS",
    "RefundError",
    "TENANT_TOOLS",
    "issue_refund_impl",
]
