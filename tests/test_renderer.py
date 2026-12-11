from __future__ import annotations

import json
from pathlib import Path
import struct
import zipfile

import pytest

from lc_filter.eda import cli, renderer
from lc_filter.eda.cli import CLIError
from lc_filter.eda.translator import LayoutValidationError

ROOT = Path(__file__).resolve().parents[1]


def test_validation_happens_before_cli(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("CLI should not be called")
    monkeypatch.setattr(cli.CLIClient, "run", forbidden)
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(LayoutValidationError):
        renderer.render_layout(bad, tmp_path / "out")


def test_existing_project_is_not_overwritten(tmp_path):
    layout = ROOT / "examples" / "layout.json"
    project = tmp_path / "lc-stage2-two-layer"
    project.mkdir()
    marker = project / "user-work.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(CLIError, match="Refusing to overwrite"):
        renderer.render_layout(layout, tmp_path, cli_path=ROOT / "examples" / "layout.json")
    assert marker.read_text(encoding="utf-8") == "keep"


class FakeClient:
    """Exercise orchestration without a running EDA client."""
    instances = []
    fail_render = False
    fail_verify = False
    fail_export = False
    drc_passed = True

    def __init__(self, executable, log_dir, timeout=300):
        self.log_dir = Path(log_dir)
        self.closed = []
        self.headless_opens = []
        self.workspace = self.log_dir.parent / "fake-workspace"
        self.workspace.mkdir(parents=True)
        self.project = self.workspace / "lc-filter-test"
        self.project.mkdir()
        (self.project / "lc-filter-test.eprj3").write_text("fake", encoding="utf-8")
        (self.project / "PCB1.epcb2").write_text("fake", encoding="utf-8")
        self.__class__.instances.append(self)

    def value(self, arguments, label, text=False):
        if label == "doctor":
            return {"connected": True}
        if label == "version":
            return "JLCEDA Pro test"
        raise AssertionError(label)

    def open(self, path=None, label="open", *, headless=False):
        self.headless_opens.append((label, headless))
        return f"session-{label}"

    def close_owned(self, session_id, label="close"):
        self.closed.append(session_id)

    def invoke(self, session_id, script, args, label):
        if script.name == "create_project.js":
            name = args["projectName"]
            index = self.project / f"{name}.eprj3"
            index.write_text("fake", encoding="utf-8")
            return {"projectPaths": [str(self.workspace)]}
        plan_path = Path(args["planPath"]) if "planPath" in args else None
        if plan_path is not None:
            assert plan_path.is_file()
        if script.name == "render_layout.js":
            if self.fail_render:
                return {"saved": False}
            return {"saved": True, "counts": {"outline": 1, "fills": 3, "vias": 2, "pads": 0, "texts": 2}}
        if script.name == "verify_layout.js":
            if self.fail_verify:
                return {"verified": False}
            return {"verified": True, "reopened": True}
        if script.name == "run_drc.js":
            if self.fail_export:
                return {"state": "incomplete"}
            violations = [] if self.drc_passed else [{"rule": "test-rule"}]
            return {"state": "passed" if self.drc_passed else "failed",
                    "totalCount": len(violations), "failedItems": 0,
                    "violations": violations, "checkedAt": 123}
        assert script.name == "export_layout.js"
        if self.fail_export:
            return {"ok": False, "stageError": "export failed"}
        png = Path(args["pngPath"])
        png.write_bytes(
            b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
            + struct.pack(">II", 32, 16) + b"\x08\x02\x00\x00\x00" + b"\x00\x00\x00\x00"
            + b"\x00\x00\x00\x00IEND" + b"\x00\x00\x00\x00"
        )
        with zipfile.ZipFile(args["gerberPath"], "w") as archive:
            for suffix in (".gtl", ".gbl", ".gko", ".gto", ".gbo", ".drl"):
                name = f"Drill_Through{suffix}" if suffix == ".drl" else f"board{suffix}"
                archive.writestr(name, "G04 test*\nM02*\n")
        return {"pngBytes": png.stat().st_size,
                "gerberBytes": Path(args["gerberPath"]).stat().st_size}


@pytest.fixture
def fake_client(monkeypatch):
    FakeClient.instances = []
    FakeClient.fail_render = False
    FakeClient.fail_verify = False
    FakeClient.fail_export = False
    FakeClient.drc_passed = True
    monkeypatch.setattr(renderer, "CLIClient", FakeClient)
    return FakeClient


def test_success_copies_project_cleans_workspace_and_closes_sessions(tmp_path, fake_client):
    report = renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    assert report["ok"] is True
    project = tmp_path / "out" / "lc-stage2-two-layer"
    assert (project / "lc-filter-test.eprj3").is_file()
    assert (project / "render-plan.json").is_file()
    assert not (tmp_path / "out" / "fake-workspace" / "lc-filter-test").exists()
    instance = fake_client.instances[0]
    assert instance.closed == ["session-open-source", "session-open-created", "session-reopen"]
    assert report["verification"]["verified"] is True
    assert report["drc"]["passed"] is True
    assert (tmp_path / "out" / "preview.png").is_file()
    assert (tmp_path / "out" / "gerber.zip").is_file()
    assert (tmp_path / "out" / "drc.json").is_file()
    assert report["artifacts"]["png"]["width"] == 32
    assert report["steps"][-3:] == ["drc", "export_png_gerber", "close_reopened"]


def test_drc_violations_are_reported_but_do_not_block_by_default(tmp_path, fake_client):
    fake_client.drc_passed = False
    report = renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    assert report["ok"] is True
    assert report["drc"]["passed"] is False
    assert report["drc"]["totalCount"] == 1
    assert "DRC reported 1 violation" in report["summary"]
    assert (tmp_path / "out" / "lc-stage2-two-layer").is_dir()


def test_require_drc_fails_after_retaining_evidence(tmp_path, fake_client):
    fake_client.drc_passed = False
    with pytest.raises(CLIError, match="DRC gate failed"):
        renderer.render_layout(
            ROOT / "examples" / "layout.json", tmp_path / "out", require_drc=True
        )
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["failure"]["stage"] == "acceptance"
    assert not (tmp_path / "out" / "lc-stage2-two-layer").exists()
    assert (tmp_path / "out" / "drc.json").is_file()
    assert (tmp_path / "out" / "preview.png").is_file()
    assert (tmp_path / "out" / "gerber.zip").is_file()


def test_incomplete_drc_has_stage_and_cleans_project(tmp_path, fake_client):
    fake_client.fail_export = True
    with pytest.raises(renderer.AcceptanceError, match="DRC did not produce"):
        renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["failure"]["stage"] == "drc"
    assert report["deliverable_cleanup"] == "removed unverified project"
    assert fake_client.instances[0].closed[-1] == "session-reopen"


def test_headless_is_opt_in_and_forwarded_only_to_reopen(tmp_path, fake_client):
    renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out", headless=True)
    assert fake_client.instances[0].headless_opens == [
        ("open-source", False), ("open-created", False), ("reopen", True)
    ]


def test_nonempty_output_directory_is_rejected(tmp_path, fake_client):
    previous = tmp_path / "report.json"
    previous.write_text("previous success", encoding="utf-8")
    with pytest.raises(CLIError, match="must be new or empty"):
        renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path)
    assert previous.read_text(encoding="utf-8") == "previous success"
    assert fake_client.instances == []


def test_partial_copy_failure_removes_incomplete_deliverable(tmp_path, fake_client, monkeypatch):
    def partial_copy(source, destination):
        Path(destination).mkdir()
        (Path(destination) / "partial.epcb2").write_text("partial", encoding="utf-8")
        raise OSError("disk full")
    monkeypatch.setattr(renderer.shutil, "copytree", partial_copy)
    with pytest.raises(OSError, match="disk full"):
        renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    assert not (tmp_path / "out" / "lc-stage2-two-layer").exists()
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["deliverable_cleanup"] == "removed unverified project"


def test_verification_failure_removes_unverified_deliverable(tmp_path, fake_client):
    fake_client.fail_verify = True
    with pytest.raises(CLIError, match="Read-back verification"):
        renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    assert not (tmp_path / "out" / "lc-stage2-two-layer").exists()
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["deliverable_cleanup"] == "removed unverified project"
    assert fake_client.instances[0].closed[-1] == "session-reopen"


def test_render_failure_closes_active_session_and_reports_failure(tmp_path, fake_client):
    fake_client.fail_render = True
    with pytest.raises(CLIError, match="did not confirm save"):
        renderer.render_layout(ROOT / "examples" / "layout.json", tmp_path / "out")
    instance = fake_client.instances[0]
    assert instance.closed == ["session-open-source", "session-open-created"]
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert "did not confirm save" in report["summary"]
    assert report["workspace_cleanup"] == "removed failed run project"
    assert not (tmp_path / "out" / "fake-workspace" / "lc-filter-test").exists()
