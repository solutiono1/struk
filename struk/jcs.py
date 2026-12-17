"""RFC 8785 JSON Canonicalization Scheme (JCS) for receipt payloads.

Only JSON values are accepted. Object keys are sorted by UTF-16 code units,
strings use JSON escapes without ASCII-escaping non-ASCII text, and numbers use
ECMAScript-compatible shortest formatting. Receipt payloads use mostly strings
and integers, which keeps the canonical form easy to inspect.
"""

from __future__ import annotations

import json
import math
from typing import Any


class CanonicalizationError(ValueError):
    pass


def _utf16_key(value: str) -> list[int]:
    encoded = value.encode("utf-16-be", errors="surrogatepass")
    return [int.from_bytes(encoded[i : i + 2], "big") for i in range(0, len(encoded), 2)]


def _format_number(value: int | float) -> str:
    if isinstance(value, bool):
        raise CanonicalizationError("booleans are not numbers")
    if isinstance(value, int):
        return str(value)
    if math.isnan(value) or math.isinf(value):
        raise CanonicalizationError("NaN and Infinity are not valid JSON numbers")
    if value == 0:
        return "0"
    if value.is_integer() and abs(value) < 1e21:
        return str(int(value))
    text = repr(value)
    if "e" in text:
        mantissa, exponent = text.split("e", 1)
        sign = exponent[0]
        digits = exponent[1:].lstrip("0") or "0"
        return f"{mantissa}e{sign}{digits}"
    return text


def canonicalize(value: Any) -> bytes:
    """Return the RFC 8785 canonical UTF-8 bytes for a JSON value."""

    return _encode(value).encode("utf-8")


def canonicalize_str(value: Any) -> str:
    return _encode(value)


def _encode(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        # ensure_ascii=False keeps non-ASCII text; Python emits the RFC 8785
        # short escapes for \b \t \n \f \r and \u00xx for other controls.
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return _format_number(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_encode(item) for item in value) + "]"
    if isinstance(value, dict):
        items = sorted(value.items(), key=lambda item: _utf16_key(str(item[0])))
        return (
            "{"
            + ",".join(
                f"{json.dumps(str(key), ensure_ascii=False)}:{_encode(item)}"
                for key, item in items
            )
            + "}"
        )
    raise CanonicalizationError(f"unsupported JSON value type: {type(value).__name__}")
