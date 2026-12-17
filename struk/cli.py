"""Command-line entry point for Struk."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from struk.verify import verify_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="struk", description="Struk receipt tools")
    subparsers = parser.add_subparsers(dest="command", required=True)
    verify_parser = subparsers.add_parser(
        "verify", help="verify a receipt offline against a public key manifest"
    )
    verify_parser.add_argument("receipt", help="path to receipt JSON")
    verify_parser.add_argument(
        "--manifest", default="keys.json", help="path to public key manifest"
    )
    args = parser.parse_args(argv)
    if args.command == "verify":
        result = verify_file(Path(args.receipt), Path(args.manifest))
        print(json.dumps(result, indent=2, sort_keys=True))
        if result.get("ok"):
            return 0
        reasons = [str(reason) for reason in result.get("reasons", [])]
        if any(
            "manifest not found" in reason or "could not read receipt" in reason
            for reason in reasons
        ):
            return 2
        return 1
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
