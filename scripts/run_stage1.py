"""Run the stage-1 real-client smoke test (not the phase-2 adapter).

Usage:
    uv run python scripts/run_stage1.py
    uv run python scripts/run_stage1.py --output D:/Python_project/LC_filter/build/stage1

Requires the EasyEDA Pro client to be running. Existing editor sessions are never closed.
The final project is copied to the output directory only after the source session is closed.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CLI = Path(r"D:\LC_EDA\lceda-pro\lceda-pro.exe")


def forward(path: Path) -> str:
    return path.resolve().as_posix()


def run(cli: Path, arguments: list[str], log_dir: Path, label: str, *, text: bool = False) -> dict | str:
    completed = subprocess.run(
        [str(cli), *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300,
    )
    raw = completed.stdout.strip()
    if text:
        if completed.returncode != 0:
            raise RuntimeError(f"{label}: {completed.stderr}")
        (log_dir / f"{label}.txt").write_text(raw + "\n", encoding="utf-8")
        return raw
    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"{label}: CLI did not return JSON (exit {completed.returncode}): "
            f"{raw or completed.stderr}"
        ) from exc
    (log_dir / f"{label}.json").write_text(
        json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if completed.returncode != 0 or envelope.get("ok") is not True:
        raise RuntimeError(f"{label}: {json.dumps(envelope, ensure_ascii=False)}")
    return envelope


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, default=Path(os.environ.get("LCEDA_CLI", DEFAULT_CLI)))
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "stage1")
    parser.add_argument("--layout", type=Path, default=ROOT / "examples" / "layout.json")
    parser.add_argument("--export", action=argparse.BooleanOptionalAction, default=True)
    options = parser.parse_args()
    cli = options.cli.resolve()
    if not cli.is_file():
        parser.error(f"CLI not found: {cli}; pass --cli or set LCEDA_CLI")
    layout = options.layout.resolve()
    output = options.output.resolve()
    project_dir = output / "lc-stage1-minimal"
    if project_dir.exists():
        parser.error(f"Refusing to overwrite existing project: {project_dir}")
    output.mkdir(parents=True, exist_ok=True)
    log_dir = output / "logs"
    log_dir.mkdir(exist_ok=True)
    layout_copy = output / "layout.json"
    shutil.copy2(layout, layout_copy)

    doctor = run(cli, ["doctor"], log_dir, "00-doctor")
    version_text = run(cli, ["--help"], log_dir, "01-version", text=True)
    version = version_text.splitlines()[0].strip()
    if doctor["value"].get("connected") is not True:
        raise RuntimeError("EDA client is not connected; open the desktop client first")

    session_id: str | None = None
    report: dict = {
        "client_version": version,
        "doctor": doctor["value"],
        "layout": forward(layout_copy),
        "project": forward(project_dir),
        "steps": [],
    }
    try:
        opened = run(cli, ["open"], log_dir, "02-open-source")
        session_id = opened["value"]["sessionId"]
        report["source_session"] = session_id
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        project_name = f"lc-stage1-minimal-{timestamp}"
        created = run(cli, ["invoke", "--session", session_id, "--code-file",
            forward(ROOT / "scripts" / "create_project.js"), "--args",
            json.dumps({"projectName": project_name}), "--timeout", "180000"],
            log_dir, "03-create-project")["value"]
        report["workspace_project"] = created
        report["steps"].append("create_project")

        roots = [Path(p) for p in created.get("projectPaths", [])]
        candidates = [p for root in roots for p in root.rglob(f"{project_name}.eprj3")]
        if len(candidates) != 1:
            raise RuntimeError(f"Expected one workspace project index, found: {roots}; {candidates}")
        source_project = candidates[0].parent
        source_index = candidates[0]
        if source_project.resolve() == project_dir:
            raise RuntimeError("Workspace project is already at output location")

        # createProject does not reliably activate a new project in 4.1.128.
        # Close the bare window and open the created index explicitly instead.
        run(cli, ["session", "close", "--session", session_id, "--destroy", "true"],
            log_dir, "03b-close-create")
        session_id = None
        source_opened = run(cli, ["open", "--path", forward(source_index)],
                            log_dir, "03c-open-created")["value"]
        session_id = source_opened["sessionId"]
        setup = run(cli, ["invoke", "--session", session_id, "--code-file",
            forward(ROOT / "scripts" / "setup_pcb.js"), "--timeout", "180000"],
            log_dir, "03d-setup-pcb")["value"]
        report["setup"] = setup
        report["steps"].append("setup_pcb")

        # Use the source session's absolute project path for local file IO.
        json_path = source_project / "layout.json"
        shutil.copy2(layout_copy, json_path)
        rendered = run(cli, ["invoke", "--session", session_id, "--code-file",
            forward(ROOT / "scripts" / "render_layout.js"), "--args",
            json.dumps({"jsonPath": forward(json_path)}), "--timeout", "180000"],
            log_dir, "04-render")["value"]
        if not rendered.get("saved"):
            raise RuntimeError(f"Renderer did not confirm save: {json.dumps(rendered, ensure_ascii=False)}")
        report["render"] = rendered
        report["steps"].append("render_and_save")

        run(cli, ["session", "close", "--session", session_id, "--destroy", "true"],
            log_dir, "05-close-source")
        session_id = None
        report["steps"].append("close_source")

        shutil.copytree(source_project, project_dir)
        if not (project_dir / f"{project_name}.eprj3").is_file():
            raise RuntimeError("Copied project index is missing")
        project_index = project_dir / f"{project_name}.eprj3"
        report["project_index"] = forward(project_index)
        # The source session is closed and the deliverable is safely copied.
        if source_project.parent not in roots or not source_project.name.startswith("lc-stage1-minimal-"):
            raise RuntimeError(f"Refusing to remove unexpected workspace path: {source_project}")
        shutil.rmtree(source_project)

        reopened = run(cli, ["open", "--path", forward(project_index)], log_dir, "06-reopen")["value"]
        session_id = reopened["sessionId"]
        verified = run(cli, ["invoke", "--session", session_id, "--code-file",
            forward(ROOT / "scripts" / "verify_layout.js"), "--args",
            json.dumps({"jsonPath": forward(project_dir / "layout.json")}), "--timeout", "180000"],
            log_dir, "07-verify")["value"]
        report["reopen"] = reopened
        report["verification"] = verified
        report["steps"].append("reopen_and_verify")

        if options.export:
            exported = run(cli, ["invoke", "--session", session_id, "--code-file",
                forward(ROOT / "scripts" / "export_layout.js"), "--args",
                json.dumps({"pngPath": forward(output / "preview.png"),
                            "gerberPath": forward(output / "gerber.zip")}),
                "--timeout", "300000"], log_dir, "08-export")["value"]
            for name, byte_count in (("preview.png", exported["pngBytes"]),
                                     ("gerber.zip", exported["gerberBytes"])):
                artifact = output / name
                if not artifact.is_file() or artifact.stat().st_size == 0:
                    raise RuntimeError(f"Missing or empty artifact: {artifact}")
                if artifact.stat().st_size != byte_count:
                    raise RuntimeError(f"Artifact size mismatch: {artifact}")
            report["export"] = exported
            report["steps"].append("export_png_gerber")

        run(cli, ["session", "close", "--session", session_id, "--destroy", "true"],
            log_dir, "09-close-reopened")
        session_id = None
        report["steps"].append("close_reopened")
        report["ok"] = True
        report["summary"] = "Stage 1 smoke test passed"
    except Exception as exc:
        report["ok"] = False
        report["summary"] = str(exc)
        raise
    finally:
        if session_id is not None:
            try:
                run(cli, ["session", "close", "--session", session_id, "--destroy", "true"],
                    log_dir, "99-cleanup")
            except Exception as exc:
                report["cleanup_error"] = str(exc)
        (output / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps({"ok": report["ok"], "summary": report["summary"],
                      "project": report.get("project_index"), "report": forward(output / "report.json")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
