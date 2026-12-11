"""Orchestrate validation, project creation, rendering, and read-back verification."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import shutil
from typing import Any

from .cli import CLIClient, CLIError, default_executable, forward
from .translator import load_layout, translate_layout

TEMPLATES = Path(__file__).resolve().parent / "templates"


def render_layout(
    layout_path: str | Path,
    output_dir: str | Path,
    *,
    cli_path: str | Path | None = None,
    timeout: float = 300.0,
) -> dict[str, Any]:
    """Generate and verify a two-layer project. Never overwrite an existing project.

    Validation and translation happen before any CLI invocation. Only sessions
    returned by this run's open commands are closed during cleanup.
    """
    layout_path = Path(layout_path).resolve()
    output_dir = Path(output_dir).resolve()
    layout = load_layout(layout_path)
    plan = translate_layout(layout)
    executable = Path(cli_path or default_executable()).resolve()
    if not executable.is_file():
        raise CLIError(f"CLI not found: {executable}; pass --cli or set LCEDA_CLI")
    project_dir = output_dir / layout["name"]
    if project_dir.exists():
        raise CLIError(f"Refusing to overwrite existing project: {project_dir}")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise CLIError(f"Output directory must be new or empty to preserve previous reports: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    client = CLIClient(executable, output_dir / "logs", timeout=timeout)
    shutil.copy2(layout_path, output_dir / "layout.json")
    (output_dir / "render-plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report: dict[str, Any] = {"ok": False, "layout": forward(layout_path), "steps": []}
    session_id: str | None = None
    project_name = ""
    workspace_project: Path | None = None
    deliverable_created = False
    workspace_roots: list[Path] = []
    try:
        doctor = client.value(["doctor"], "doctor")
        report["doctor"] = doctor
        if doctor.get("connected") is not True:
            raise CLIError("EDA client is not connected; open the desktop client first")
        version_text = client.value(["--help"], "version", text=True)
        report["client_version"] = str(version_text).splitlines()[0].strip()

        session_id = client.open(label="open-source")
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        project_name = f"lc-filter-{timestamp}"
        created = client.invoke(
            session_id, TEMPLATES / "create_project.js", {"projectName": project_name}, "create-project"
        )
        workspace_roots = [Path(path) for path in created.get("projectPaths", [])]
        candidates = [path for root in workspace_roots for path in root.rglob(f"{project_name}.eprj3")]
        if len(candidates) != 1:
            raise CLIError(f"Expected one workspace project index, found {candidates}")
        workspace_project = candidates[0].parent
        shutil.copy2(output_dir / "render-plan.json", workspace_project / "render-plan.json")
        if workspace_project.resolve() == project_dir:
            raise CLIError("Workspace project is already at output location")
        report["steps"].append("create_project")

        # The 4.1.128 client does not reliably activate a newly created project.
        client.close_owned(session_id, "close-create")
        session_id = None
        session_id = client.open(candidates[0], "open-created")
        rendered = client.invoke(
            session_id, TEMPLATES / "render_layout.js",
            {"planPath": forward(workspace_project / "render-plan.json")}, "render",
        )
        if rendered.get("saved") is not True:
            raise CLIError(f"Renderer did not confirm save: {rendered}")
        expected_counts = {
            "outline": 1, "fills": len(plan["copper"]), "vias": len(plan["vias"]),
            "pads": 0, "texts": len(plan["texts"]),
        }
        if rendered.get("counts") != expected_counts:
            raise CLIError(f"Renderer count mismatch: expected {expected_counts}, got {rendered.get('counts')}")
        report["render"] = rendered
        report["steps"].append("render_and_save")
        client.close_owned(session_id, "close-source")
        session_id = None

        # Assume cleanup responsibility before copying so a partial copy is
        # removed if the filesystem operation fails midway.
        deliverable_created = not project_dir.exists()
        shutil.copytree(workspace_project, project_dir)
        project_index = project_dir / f"{project_name}.eprj3"
        if not project_index.is_file():
            raise CLIError("Copied project index is missing")
        report["project_index"] = forward(project_index)
        report["steps"].append("copy_project")
        # Delete only the exact workspace project created by this run.
        if (
            workspace_project.parent not in workspace_roots
            or not workspace_project.name.startswith("lc-filter-")
            or not (workspace_project / f"{project_name}.eprj3").is_file()
        ):
            raise CLIError(f"Refusing to remove unexpected workspace path: {workspace_project}")
        shutil.rmtree(workspace_project)
        workspace_project = None

        session_id = client.open(project_index, "reopen")
        verified = client.invoke(
            session_id, TEMPLATES / "verify_layout.js",
            {"planPath": forward(project_dir / "render-plan.json")}, "verify",
        )
        if verified.get("verified") is not True:
            raise CLIError(f"Read-back verification did not succeed: {verified}")
        report["verification"] = verified
        report["steps"].append("reopen_and_verify")
        client.close_owned(session_id, "close-reopened")
        session_id = None
        report["ok"] = True
        report["summary"] = "Two-layer layout rendered and verified"
    except Exception as exc:
        report["summary"] = str(exc)
        # Windows may lock an open project directory; close this run's session
        # before removing a failed deliverable, without masking the root error.
        if session_id is not None:
            try:
                client.close_owned(session_id, "cleanup")
            except Exception as cleanup_exc:
                report["cleanup_error"] = str(cleanup_exc)
            session_id = None
        if deliverable_created and project_dir.is_dir():
            try:
                shutil.rmtree(project_dir)
                report["deliverable_cleanup"] = "removed unverified project"
            except OSError as cleanup_exc:
                report["cleanup_error"] = str(cleanup_exc)
        raise
    finally:
        if session_id is not None:
            try:
                client.close_owned(session_id, "cleanup")
            except Exception as exc:
                report["cleanup_error"] = str(exc)
        if workspace_project is not None and project_name.startswith("lc-filter-"):
            # Only remove the exact project index created by this run. Never
            # broaden this to a workspace root or a user-selected directory.
            try:
                if (
                    workspace_project.parent in workspace_roots
                    and workspace_project.name.startswith("lc-filter-")
                    and (workspace_project / f"{project_name}.eprj3").is_file()
                ):
                    shutil.rmtree(workspace_project)
                    report["workspace_cleanup"] = "removed failed run project"
            except OSError as exc:
                report["cleanup_error"] = str(exc)
        (output_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return report
