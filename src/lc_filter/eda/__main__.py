"""Command-line interface for the two-layer EDA adapter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .cli import CLIError, default_executable
from .renderer import render_layout
from .translator import LayoutValidationError, load_layout, translate_layout


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and render two-layer layout JSON")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "render"):
        command = subparsers.add_parser(name)
        command.add_argument("layout", type=Path)
        if name == "render":
            command.add_argument("--output", type=Path, default=Path("build/stage2"))
            command.add_argument("--cli", type=Path, default=default_executable())
            command.add_argument("--timeout", type=float, default=300.0)
            command.add_argument("--dry-run", action="store_true", help="Validate and translate without EDA")
            command.add_argument("--preview-plan", type=Path, help="Write the internal mil plan to this path")
    options = parser.parse_args()
    try:
        layout = load_layout(options.layout)
        if options.command == "validate":
            print(json.dumps({"ok": True, "message": "Layout is valid"}, ensure_ascii=False))
            return 0
        plan = translate_layout(layout)
        if options.preview_plan:
            options.preview_plan.parent.mkdir(parents=True, exist_ok=True)
            options.preview_plan.write_text(
                json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        if options.dry_run:
            print(json.dumps({"ok": True, "dry_run": True,
                              "plan": str(options.preview_plan) if options.preview_plan else plan},
                             ensure_ascii=False, indent=2))
            return 0
        report = render_layout(
            options.layout, options.output, cli_path=options.cli, timeout=options.timeout
        )
        print(json.dumps({"ok": report["ok"], "summary": report["summary"],
                          "project": report["project_index"],
                          "report": str(options.output.resolve() / "report.json")},
                         ensure_ascii=False, indent=2))
        return 0
    except (LayoutValidationError, CLIError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
