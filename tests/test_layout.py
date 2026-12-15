"""Tests for turning a synthesised filter into valid layout JSON."""

from __future__ import annotations

import json

import pytest

from lc_filter.eda.translator import load_layout, validate_layout
from lc_filter.synth.layout import build_stepped_layout, design_report, stepped_strip_polygon
from lc_filter.synth.lowpass import synthesize_stepped_lowpass


def _default():
    design = synthesize_stepped_lowpass(cutoff_hz=2e9, er=4.4, height_mm=0.8)
    return design, build_stepped_layout(design)


def test_generated_layout_passes_the_public_schema() -> None:
    _, layout = _default()

    validated = validate_layout(layout)

    assert validated["schema_version"] == 2
    assert validated["units"] == "mm"
    assert validated["nets"] == ["RF", "GND"]
    assert len(validated["pads"]) == 3


def test_top_is_one_stepped_polygon_and_bottom_is_ground() -> None:
    _, layout = _default()

    assert len(layout["copper"]) == 2
    assert layout["copper"][0]["layer"] == "top"
    assert layout["copper"][0]["net"] == "RF"
    assert layout["copper"][1]["layer"] == "bottom"
    assert layout["copper"][1]["net"] == "GND"


def test_copper_vertices_stay_inside_the_board() -> None:
    _, layout = _default()
    outline = layout["board"]["outline_mm"]
    xs = [point[0] for point in outline]
    ys = [point[1] for point in outline]

    for copper in layout["copper"]:
        for x, y in copper["polygon_mm"]:
            assert min(xs) <= x <= max(xs)
            assert min(ys) <= y <= max(ys)


def test_board_size_wraps_the_filter_with_the_requested_margin() -> None:
    design = synthesize_stepped_lowpass(cutoff_hz=2e9, er=4.4, height_mm=0.8)
    layout = build_stepped_layout(design, board_margin_mm=3.0)
    outline = layout["board"]["outline_mm"]
    width = max(point[0] for point in outline)
    height = max(point[1] for point in outline)

    assert width == pytest.approx(design.total_length_mm + 6.0, abs=1e-5)
    assert height == pytest.approx(design.max_width_mm + 6.0, abs=1e-5)


def test_strip_vertical_extent_matches_the_widest_section() -> None:
    design, layout = _default()
    ys = [point[1] for point in layout["copper"][0]["polygon_mm"]]

    assert max(ys) - min(ys) == pytest.approx(design.max_width_mm, abs=1e-5)


def test_stepped_polygon_has_no_repeated_vertex() -> None:
    design, _ = _default()
    polygon = stepped_strip_polygon(
        design.sections, x_offset_mm=2.0, y_center_mm=5.0
    )

    assert len({tuple(point) for point in polygon}) == len(polygon)


def test_design_report_is_json_serialisable() -> None:
    design, _ = _default()
    report = design_report(design)

    text = json.dumps(report, ensure_ascii=False)

    assert "stepped_impedance_lowpass" in text
    assert len(report["sections"]) == len(design.sections)
    assert report["totals"]["max_section_angle_deg"] > 0.0


def test_port_pads_sit_at_the_strip_ends() -> None:
    _, layout = _default()
    outline = layout["board"]["outline_mm"]
    width = max(point[0] for point in outline)
    height = max(point[1] for point in outline)
    pads = {pad["pad_number"]: pad for pad in layout["pads"]}

    assert pads["P1"]["layer"] == pads["P2"]["layer"] == "top"
    assert pads["P1"]["net"] == pads["P2"]["net"] == "RF"
    assert pads["P1"]["x_mm"] == pytest.approx(2.0)
    assert pads["P2"]["x_mm"] == pytest.approx(width - 2.0)
    assert pads["P1"]["y_mm"] == pytest.approx(height / 2.0)
    assert pads["P2"]["y_mm"] == pytest.approx(height / 2.0)
    assert pads["GND1"]["layer"] == "bottom"
    assert pads["GND1"]["net"] == "GND"


def test_synthesis_cli_supports_only_lowpass(tmp_path, capsys) -> None:
    from lc_filter.synth.__main__ import main as synth_main

    output = tmp_path / "layout.json"
    report = tmp_path / "report.json"
    exit_code = synth_main(
        [
            "lowpass",
            "--cutoff-hz",
            "2e9",
            "--er",
            "4.4",
            "--height-mm",
            "0.8",
            "--output",
            str(output),
            "--report",
            str(report),
        ]
    )

    assert exit_code == 0
    assert load_layout(output)["schema_version"] == 2
    report_data = json.loads(report.read_text(encoding="utf-8"))
    assert report_data["filter"]["order"] == 3
    assert report_data["filter"]["thickness_mm"] == 0.035

    capsys.readouterr()
    with pytest.raises(SystemExit) as help_exit:
        synth_main(["--help"])
    assert help_exit.value.code == 0
    help_text = capsys.readouterr().out
    assert "lowpass" in help_text
    assert "bandpass" not in help_text

    with pytest.raises(SystemExit) as rejected:
        synth_main(["bandpass"])
    assert rejected.value.code == 2
    assert "invalid choice" in capsys.readouterr().err
