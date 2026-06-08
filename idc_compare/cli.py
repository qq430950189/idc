"""Command-line interface for the initial IDC compare tool."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .runtime import run_crawl, run_fixture, summarize
from .template import TemplateValidationError, load_template


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="idc-compare")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate a template")
    validate.add_argument("template")

    fixture = sub.add_parser("fixture", help="run a template against local fixture files")
    fixture.add_argument("template")
    fixture.add_argument("--list-html", required=True)
    fixture.add_argument("--detail-html")

    crawl = sub.add_parser("crawl", help="run HTTP crawl from template entrypoints")
    crawl.add_argument("template")
    crawl.add_argument("--output", default="data")

    args = parser.parse_args(argv)
    try:
        template = load_template(args.template)
        if args.command == "validate":
            print(json.dumps({"ok": True, "template_id": template.id, "version": template.version}, ensure_ascii=False, indent=2))
            return 0
        if args.command == "fixture":
            list_body = Path(args.list_html).read_text(encoding="utf-8")
            detail_body = Path(args.detail_html).read_text(encoding="utf-8") if args.detail_html else None
            print(json.dumps(summarize(run_fixture(template, list_body, detail_body)), ensure_ascii=False, indent=2))
            return 0
        if args.command == "crawl":
            print(json.dumps(summarize(run_crawl(template, args.output)), ensure_ascii=False, indent=2))
            return 0
    except (TemplateValidationError, Exception) as exc:  # keep CLI errors readable for first iteration
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
