"""Tests for the parallel-coupled band-pass layout generator."""

from __future__ import annotations

import json

import pytest

from lc_filter.eda.translator import load_layout, validate_layout
from lc_filter.synth.bandpass import synthesize_parallel_coupled_bandpass
from lc_filter.synth.layout import bandpass_report, build_bandpass_layout


def _default():
    design = synthesize_parallel_coupled_bandpass(
        center_hz=2.4e9,
        bandwidth_fraction=0.10,
        er=4.4,
        height_mm=0.8,
        order=3,
        ripple_db=0.1,
    )
    return design, build_bandpass_layout(design)


def _bbox(polygon: list[list[float]]) -> tuple[float, float, float, float]:
    xs = [point[0] for point in polygon]
    ys = [point[1] for point in polygon]
    return min(xs), max(xs), min(ys), max(ys)


def _span_at_x(polygon: list[list[float]], x: float) -> tuple[float, float]:
    ys: list[float] = []
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if abs(y1 - y2) <= 1e-9 and min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9:
            ys.append(y1)
    if len(ys) < 2:
        raise AssertionError(f"no horizontal edge crosses x={x}")
    return min(ys), max(ys)


def test_generated_layout_passes_the_public_schema() -> None:
    _, layout = _default()

    validated = validate_layout(layout)

    assert validated["schema_version"] == 2
    assert validated["nets"] == ["RF", "GND"]
    assert len(validated["pads"]) == 3


def test_top_has_one_polygon_per_component_plus_ground() -> None:
    design, layout = _default()
    top = [item for item in layout["copper"] if item["layer"] == "top"]

    assert len(top) == len(design.sections) + 1
    assert all(item["net"] == "RF" for item in top)
    assert layout["copper"][-1]["layer"] == "bottom"
    assert layout["copper"][-1]["net"] == "GND"


def test_adjacent_components_are_separated_by_the_designed_gap() -> None:
    design, layout = _default()

    for index in range(len(design.sections)):
        upper = layout["copper"][index]["polygon_mm"]
        lower = layout["copper"][index + 1]["polygon_mm"]
        ax0, ax1, _, _ = _bbox(upper)
        bx0, bx1, _, _ = _bbox(lower)
        overlap_left = max(ax0, bx0)
        overlap_right = min(ax1, bx1)
        assert overlap_left < overlap_right

        x_mid = 0.5 * (overlap_left + overlap_right)
        upper_bottom, _ = _span_at_x(upper, x_mid)
        _, lower_top = _span_at_x(lower, x_mid)
        assert upper_bottom - lower_top == pytest.approx(
            design.sections[index].spacing_mm, abs=1e-5
        )


def test_all_vertices_stay_inside_the_board() -> None:
    _, layout = _default()
    outline = layout["board"]["outline_mm"]
    xs = [point[0] for point in outline]
    ys = [point[1] for point in outline]

    for copper in layout["copper"]:
        for x, y in copper["polygon_mm"]:
            assert min(xs) <= x <= max(xs)
            assert min(ys) <= y <= max(ys)


def test_board_is_wide_enough_for_feeds_and_margins() -> None:
    design, layout = _default()
    width = max(point[0] for point in layout["board"]["outline_mm"])
    height = max(point[1] for point in layout["board"]["outline_mm"])

    assert width >= design.total_length_mm + 2.0 * design.feed_length_mm
    assert height > design.total_staircase_height_mm


def test_bandpass_report_is_json_serialisable() -> None:
    design, _ = _default()

    text = json.dumps(bandpass_report(design), ensure_ascii=False)

    assert "parallel_coupled_bandpass" in text
    assert "spacing_mm" in text


def test_port_pads_sit_at_the_feed_ends() -> None:
    _, layout = _default()
    width = max(point[0] for point in layout["board"]["outline_mm"])
    pads = {pad["pad_number"]: pad for pad in layout["pads"]}

    assert pads["P1"]["net"] == pads["P2"]["net"] == "RF"
    assert pads["P1"]["x_mm"] == pytest.approx(2.0)
    assert pads["P2"]["x_mm"] == pytest.approx(width - 2.0)
    assert pads["P1"]["y_mm"] > pads["P2"]["y_mm"]
    assert pads["GND1"]["layer"] == "bottom"
    assert pads["GND1"]["net"] == "GND"


def test_synthesis_cli_writes_a_valid_bandpass_layout(tmp_path) -> None:
    from lc_filter.synth.__main__ import main as synth_main

    output = tmp_path / "bpf.json"
    report = tmp_path / "bpf-report.json"
    exit_code = synth_main(
        [
            "bandpass",
            "--center-hz",
            "2.4e9",
            "--fbw",
            "0.1",
            "--er",
            "4.4",
            "--height-mm",
            "0.8",
            "--order",
            "3",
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
