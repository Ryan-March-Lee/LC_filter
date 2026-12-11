from __future__ import annotations

import json
from pathlib import Path
import sys

from lc_filter.eda.__main__ import main
from lc_filter.eda import renderer

ROOT = Path(__file__).resolve().parents[1]


def test_dry_run_writes_plan_without_eda(tmp_path, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("dry-run must not call the EDA renderer")
    monkeypatch.setattr(renderer, "render_layout", forbidden)
    plan = tmp_path / "plan.json"
    monkeypatch.setattr(sys, "argv", [
        "lc-filter.eda", "render", str(ROOT / "examples" / "layout.json"),
        "--dry-run", "--preview-plan", str(plan),
    ])
    assert main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["dry_run"] is True
    assert json.loads(plan.read_text(encoding="utf-8"))["units"] == "mil"


def test_invalid_input_returns_nonzero_without_eda(tmp_path, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid input must not call the EDA renderer")
    monkeypatch.setattr(renderer, "render_layout", forbidden)
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["lc-filter.eda", "render", str(bad)])
    assert main() == 1
    result = json.loads(capsys.readouterr().err)
    assert result["ok"] is False


def test_render_forwards_stage3_options(tmp_path, monkeypatch, capsys):
    captured = {}

    def fake_render(layout, output, **kwargs):
        captured.update(kwargs)
        return {"ok": True, "summary": "done", "project_index": "project.eprj3",
                "artifact_paths": {"preview_png": "preview.png"},
                "drc": {"passed": False, "totalCount": 2}}

    monkeypatch.setattr("lc_filter.eda.__main__.render_layout", fake_render)
    monkeypatch.setattr(sys, "argv", [
        "lc-filter.eda", "render", str(ROOT / "examples" / "layout.json"),
        "--output", str(tmp_path / "out"), "--headless", "--require-drc",
    ])
    assert main() == 0
    assert captured["headless"] is True and captured["require_drc"] is True
    assert json.loads(capsys.readouterr().out)["drc"]["violations"] == 2


def test_render_failure_uses_current_report_stage(tmp_path, monkeypatch, capsys):
    output = tmp_path / "out"
    output.mkdir()
    (output / "report.json").write_text(json.dumps({
        "ok": False, "failure": {"stage": "export", "reason": "bad zip"}
    }), encoding="utf-8")

    def fail(*args, **kwargs):
        raise renderer.AcceptanceError("bad zip")

    monkeypatch.setattr("lc_filter.eda.__main__.render_layout", fail)
    # Make the directory look new to main, as it was when this run started.
    monkeypatch.setattr(sys, "argv", [
        "lc-filter.eda", "render", str(ROOT / "examples" / "layout.json"),
        "--output", str(output),
    ])
    original_iterdir = type(output).iterdir
    monkeypatch.setattr(type(output), "iterdir", lambda self: iter(()))
    try:
        assert main() == 1
        result = json.loads(capsys.readouterr().err)
        assert result["stage"] == "export"
    finally:
        monkeypatch.setattr(type(output), "iterdir", original_iterdir)


def test_validate_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["lc-filter.eda", "validate", str(ROOT / "examples" / "layout.json")])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

