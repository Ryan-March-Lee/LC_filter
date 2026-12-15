"""Tests for the v2 layout schema and SMD port pads."""

from __future__ import annotations

from copy import deepcopy

import pytest

from lc_filter.eda.translator import (
    MIL_PER_MM,
    LayoutValidationError,
    translate_layout,
    validate_layout,
)


def _v2_layout() -> dict:
    return {
        "schema_version": 2,
        "units": "mm",
        "name": "test-v2",
        "board": {"outline_mm": [[0, 0], [10, 0], [10, 10], [0, 10]]},
        "copper": [
            {"layer": "top", "net": "RF", "polygon_mm": [[1, 4], [9, 4], [9, 6], [1, 6]]}
        ],
        "vias": [],
        "pads": [
            {
                "layer": "top",
                "pad_number": "P1",
                "x_mm": 1.0,
                "y_mm": 5.0,
                "length_mm": 1.5,
                "width_mm": 1.5,
                "net": "RF",
                "shape": "ELLIPSE",
            },
            {
                "layer": "bottom",
                "pad_number": "GND1",
                "x_mm": 2.0,
                "y_mm": 2.0,
                "length_mm": 1.5,
                "width_mm": 1.5,
                "net": "GND",
            },
        ],
        "texts": [],
        "nets": ["RF", "GND"],
    }


def test_v2_layout_validates_and_translates_pads() -> None:
    layout = _v2_layout()
    layout["copper"].append(
        {"layer": "top", "net": "RF", "polygon_mm": [[1, 1], [3, 1], [3, 2], [1, 2]]}
    )

    validated = validate_layout(layout)
    plan = translate_layout(layout)

    assert validated["schema_version"] == 2
    assert len(plan["copper"]) == 2
    assert len(plan["pads"]) == 2
    first = plan["pads"][0]
    assert first["layer"] == 1
    assert first["pad_number"] == "P1"
    assert first["x_mil"] == pytest.approx(1.0 * MIL_PER_MM)
    assert first["y_mil"] == pytest.approx(5.0 * MIL_PER_MM)
    assert first["length_mil"] == pytest.approx(1.5 * MIL_PER_MM)
    assert first["width_mil"] == pytest.approx(1.5 * MIL_PER_MM)
    assert first["shape"] == "ELLIPSE"
    assert first["rotation"] == 0
    assert plan["pads"][1]["layer"] == 2
    assert plan["pads"][1]["shape"] == "ELLIPSE"


def test_v1_layout_still_has_an_empty_pad_plan() -> None:
    from pathlib import Path

    from lc_filter.eda.translator import load_layout

    root = Path(__file__).resolve().parents[1]
    layout = load_layout(root / "examples" / "layout.json")

    plan = translate_layout(layout)

    assert layout["schema_version"] == 1
    assert plan["pads"] == []


def test_v2_requires_a_pads_array() -> None:
    layout = _v2_layout()
    del layout["pads"]

    with pytest.raises(LayoutValidationError, match="pads"):
        validate_layout(layout)


def test_duplicate_pad_numbers_are_rejected() -> None:
    layout = _v2_layout()
    layout["pads"].append(deepcopy(layout["pads"][0]))
    layout["pads"][-1]["x_mm"] = 8.0

    with pytest.raises(LayoutValidationError, match="duplicate pad_number"):
        validate_layout(layout)


def test_pad_centre_must_stay_inside_the_board() -> None:
    layout = _v2_layout()
    layout["pads"][0]["x_mm"] = 20.0

    with pytest.raises(LayoutValidationError, match="outside the board outline"):
        validate_layout(layout)


def test_pad_net_must_be_declared() -> None:
    layout = _v2_layout()
    layout["pads"][0]["net"] = "NOPE"

    with pytest.raises(LayoutValidationError, match="unknown net"):
        validate_layout(layout)


def test_pad_extra_fields_are_rejected() -> None:
    layout = _v2_layout()
    layout["pads"][0]["hole_mm"] = 0.5

    with pytest.raises(LayoutValidationError, match="hole_mm"):
        validate_layout(layout)


def test_non_elliptical_pad_shape_is_rejected() -> None:
    layout = _v2_layout()
    layout["pads"][0]["shape"] = "RECTANGLE"

    with pytest.raises(LayoutValidationError, match="ELLIPSE"):
        validate_layout(layout)


@pytest.mark.parametrize("field", ["length_mm", "width_mm"])
def test_pad_size_must_be_positive(field: str) -> None:
    layout = _v2_layout()
    layout["pads"][0][field] = 0.0

    with pytest.raises(LayoutValidationError):
        validate_layout(layout)
