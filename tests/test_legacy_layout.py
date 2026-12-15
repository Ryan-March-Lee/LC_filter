"""A stage-4 parallel-coupled bandpass layout stays valid generic EDA input.

Stage 5 removed bandpass synthesis on purpose, but decision D5 keeps the
``layout.json`` protocol generic: an old bandpass layout must still validate,
translate and pass the CLI dry-run.  The fixture is the authentic v2 layout
rendered at ``build/stage4/bpf-kj-render`` before the modules were deleted.
"""

from __future__ import annotations

import json
from pathlib import Path

from lc_filter.eda.__main__ import main
from lc_filter.eda.translator import load_layout, translate_layout, validate_layout

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "tests" / "fixtures" / "legacy-bandpass-v2.json"


def test_legacy_v2_bandpass_layout_validates_and_translates() -> None:
    layout = load_layout(LEGACY)
    validated = validate_layout(layout)
    plan = translate_layout(layout)

    assert validated["schema_version"] == 2
    assert len(plan["copper"]) == 6
    assert len(plan["pads"]) == 3
    assert plan["pads"][0]["pad_number"] == "P1"


def test_legacy_v2_bandpass_layout_passes_the_cli_dry_run(tmp_path, monkeypatch, capsys) -> None:
    plan_path = tmp_path / "legacy-plan.json"
    monkeypatch.setattr("sys.argv", [
        "lc-filter.eda", "render", str(LEGACY),
        "--dry-run", "--preview-plan", str(plan_path),
    ])

    assert main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["dry_run"] is True
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["units"] == "mil"
    assert len(plan["copper"]) == 6
