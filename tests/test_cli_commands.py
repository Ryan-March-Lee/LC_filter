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


def test_validate_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["lc-filter.eda", "validate", str(ROOT / "examples" / "layout.json")])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

