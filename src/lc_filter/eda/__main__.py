"""Command-line interface for the two-layer EDA adapter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .acceptance import AcceptanceError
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
            command.add_argument("--output", type=Path, default=Path("build/stage3"))
            command.add_argument("--cli", type=Path, default=default_executable())
            command.add_argument("--timeout", type=float, default=300.0)
            command.add_argument("--headless", action="store_true",
                                 help="Reopen in a hidden editor window (opt-in)")
            command.add_argument("--require-drc", action="store_true",
                                 help="Fail acceptance if PCB DRC reports violations")
            command.add_argument("--dry-run", action="store_true", help="Validate and translate without EDA")
            command.add_argument("--preview-plan", type=Path, help="Write the internal mil plan to this path")
    options = parser.parse_args()
    output_was_empty = True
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
        output_was_empty = not options.output.exists() or not any(options.output.iterdir())
        report = render_layout(
            options.layout, options.output, cli_path=options.cli, timeout=options.timeout,
            headless=options.headless, require_drc=options.require_drc,
        )
        print(json.dumps({"ok": report["ok"], "summary": report["summary"],
                          "project": report["project_index"],
                          "report": str(options.output.resolve() / "report.json"),
                          "artifacts": report.get("artifact_paths"),
                          "drc": {"passed": report["drc"]["passed"],
                                  "violations": report["drc"]["totalCount"]}},
                         ensure_ascii=False, indent=2))
        return 0
    except (LayoutValidationError, CLIError, AcceptanceError, OSError) as exc:
        stage = "validation" if isinstance(exc, LayoutValidationError) else "preflight"
        report_path = options.output.resolve() / "report.json"
        if output_was_empty and report_path.is_file():
            try:
                previous = json.loads(report_path.read_text(encoding="utf-8"))
                stage = previous.get("failure", {}).get("stage", stage)
            except (OSError, json.JSONDecodeError):
                pass
        print(json.dumps({"ok": False, "stage": stage, "error": str(exc),
                          "report": str(report_path)},
                         ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
