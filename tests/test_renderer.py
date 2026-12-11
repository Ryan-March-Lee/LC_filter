from __future__ import annotations

import json
from pathlib import Path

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

    def __init__(self, executable, log_dir, timeout=300):
        self.log_dir = Path(log_dir)
        self.closed = []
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

    def open(self, path=None, label="open"):
        return f"session-{label}"

    def close_owned(self, session_id, label="close"):
        self.closed.append(session_id)

    def invoke(self, session_id, script, args, label):
        if script.name == "create_project.js":
            name = args["projectName"]
            index = self.project / f"{name}.eprj3"
            index.write_text("fake", encoding="utf-8")
            return {"projectPaths": [str(self.workspace)]}
        plan_path = Path(args["planPath"])
        if script.name == "render_layout.js":
            if self.fail_render:
                return {"saved": False}
            assert plan_path.is_file()
            return {"saved": True, "counts": {"outline": 1, "fills": 3, "vias": 2, "pads": 0, "texts": 2}}
        assert script.name == "verify_layout.js"
        assert plan_path.is_file()
        if self.fail_verify:
            return {"verified": False}
        return {"verified": True, "reopened": True}


@pytest.fixture
def fake_client(monkeypatch):
    FakeClient.instances = []
    FakeClient.fail_render = False
    FakeClient.fail_verify = False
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
