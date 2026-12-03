"""CLI for deterministic model route selection."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .router import CatalogError, load_catalog, route


def main() -> None:
    parser = argparse.ArgumentParser(prog="modelswitch", description="Route a task using a local, user-supplied model catalog.")
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("route", help="select an eligible model and explain the decision")
    run.add_argument("--catalog", required=True)
    run.add_argument("--request", required=True, help="JSON file describing capability and budget constraints")
    args = parser.parse_args()
    try:
        catalog = load_catalog(args.catalog)
        request = json.loads(Path(args.request).read_text(encoding="utf-8"))
        if not isinstance(request, dict):
            raise ValueError("request JSON must be an object")
        print(json.dumps(route(catalog, request), indent=2, ensure_ascii=False))
    except (CatalogError, OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"modelswitch: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
