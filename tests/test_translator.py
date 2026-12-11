from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from lc_filter.eda.translator import (
    LAYER_IDS,
    MIL_PER_MM,
    LayoutValidationError,
    load_layout,
    translate_layout,
    validate_layout,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def layout() -> dict:
    return load_layout(ROOT / "examples" / "layout.json")


def test_example_translates_layers_units_and_independent_vias(layout):
    plan = translate_layout(layout)
    assert plan["units"] == "mil"
    assert plan["layers"] == LAYER_IDS
    assert plan["board"]["outline_layer"] == 11
    outline = plan["board"]["outline_source"]
    assert outline[2] == "L"
    assert outline[:2] + outline[3:] == pytest.approx(
        [0, 0, 30 * MIL_PER_MM, 0, 30 * MIL_PER_MM, 20 * MIL_PER_MM, 0, 20 * MIL_PER_MM]
    )
    assert [item["layer"] for item in plan["copper"]] == [1, 2, 1]
    assert plan["vias"][0]["hole_diameter_mil"] == pytest.approx(0.4 * MIL_PER_MM)
    assert plan["vias"][0]["diameter_mil"] == pytest.approx(0.8 * MIL_PER_MM)
    assert plan["texts"][1]["layer"] == 4
    assert "ports" not in plan and "pads" not in plan


def test_translation_is_deterministic_and_does_not_mutate_input(layout):
    original = deepcopy(layout)
    assert translate_layout(layout) == translate_layout(layout)
    assert layout == original


@pytest.mark.parametrize("path,value", [
    (("schema_version",), 2),
    (("units",), "inch"),
    (("board", "outline_mm"), [[0, 0], [1, 0], [1, 1]]),
    (("copper", 0, "layer"), "inner"),
    (("vias", 0, "type"), "blind"),
    (("texts", 0, "layer"), "top"),
])
def test_schema_rejects_unsupported_values(layout, path, value):
    target = layout
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(LayoutValidationError):
        validate_layout(layout)


def test_unknown_fields_are_rejected(layout):
    layout["ports"] = []
    with pytest.raises(LayoutValidationError, match="Additional properties"):
        validate_layout(layout)


def test_missing_fields_rejected(layout):
    del layout["vias"]
    with pytest.raises(LayoutValidationError, match="required property"):
        validate_layout(layout)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_numbers_rejected(layout, bad):
    layout["copper"][0]["polygon_mm"][0][0] = bad
    with pytest.raises(LayoutValidationError):
        validate_layout(layout)


@pytest.mark.parametrize("polygon", [
    [[0, 0], [2, 0], [1, 0], [0, 2]],  # zero area/collinear
    [[0, 0], [2, 2], [0, 2], [2, 0]],  # self intersection
    [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]],  # repeated closing point
    [[0, 0], [2, 0], [2, 2], [1, 0], [0, 2]],  # non-adjacent touch
])
def test_invalid_polygons_rejected_before_translation(layout, polygon):
    layout["copper"][0]["polygon_mm"] = polygon
    with pytest.raises(LayoutValidationError, match="polygon"):
        translate_layout(layout)


@pytest.mark.parametrize("hole,diameter", [(0.8, 0.8), (1.0, 0.8), (0, 0.8)])
def test_via_dimensions_validated(layout, hole, diameter):
    layout["vias"][0]["hole_diameter_mm"] = hole
    layout["vias"][0]["diameter_mm"] = diameter
    with pytest.raises(LayoutValidationError):
        validate_layout(layout)


def test_via_outside_outline_rejected(layout):
    layout["vias"][0]["x_mm"] = 40
    with pytest.raises(LayoutValidationError, match="outside"):
        validate_layout(layout)


def test_unknown_net_rejected(layout):
    layout["copper"][0]["net"] = "MISSING"
    with pytest.raises(LayoutValidationError, match="unknown net"):
        validate_layout(layout)


def test_duplicate_nets_rejected(layout):
    layout["nets"].append("GND")
    with pytest.raises(LayoutValidationError, match="non-unique"):
        validate_layout(layout)


def test_concave_polygon_is_supported(layout):
    layout["copper"][0]["polygon_mm"] = [[2, 8], [15, 8], [15, 9], [8, 9], [8, 12], [2, 12]]
    assert len(translate_layout(layout)["copper"][0]["source"]) == 13


def test_invalid_json_file(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(LayoutValidationError, match="invalid UTF-8 JSON"):
        load_layout(path)


def test_non_utf8_file_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(LayoutValidationError, match="UTF-8"):
        load_layout(path)


def test_geometry_collapsing_after_mil_rounding_rejected(layout):
    layout["copper"][0]["polygon_mm"] = [[0, 0], [10000, 0], [10000, 1e-11], [0, 1e-11]]
    with pytest.raises(LayoutValidationError, match="collapse"):
        translate_layout(layout)


def test_tiny_via_rejected(layout):
    layout["vias"][0]["hole_diameter_mm"] = 1e-12
    layout["vias"][0]["diameter_mm"] = 2e-12
    with pytest.raises(LayoutValidationError):
        translate_layout(layout)


def test_total_vertex_budget_enforced(layout):
    polygon = [[i, 0] for i in range(100)] + [[i, 1] for i in reversed(range(1, 100))]
    layout["copper"] = [{"layer": "top", "net": "RF_IN", "polygon_mm": polygon} for _ in range(100)]
    layout["board"]["outline_mm"] = [[-1, -1], [100, -1], [100, 2], [-1, 2]]
    layout["vias"] = []
    with pytest.raises(LayoutValidationError, match="vertex budget"):
        validate_layout(layout)


def test_non_object_rejected():
    with pytest.raises(LayoutValidationError, match="JSON object"):
        validate_layout([])


@pytest.mark.parametrize("name", ["../escape", "a/b", "", " project"])
def test_unsafe_project_names_rejected(layout, name):
    layout["name"] = name
    with pytest.raises(LayoutValidationError):
        validate_layout(layout)


def test_adjacent_backtracking_edges_rejected(layout):
    layout["copper"][0]["polygon_mm"] = [[0, 0], [2, 0], [1, 0], [1, 1]]
    with pytest.raises(LayoutValidationError, match="overlap|self-intersects"):
        validate_layout(layout)


def test_boolean_is_not_a_number(layout):
    layout["vias"][0]["x_mm"] = True
    with pytest.raises(LayoutValidationError):
        validate_layout(layout)


def test_rotated_text_defaults_to_zero(layout):
    layout["texts"][0].pop("rotation", None)
    assert translate_layout(layout)["texts"][0]["rotation"] == 0


def test_empty_optional_collections_supported(layout):
    layout["vias"] = []
    layout["texts"] = []
    plan = translate_layout(layout)
    assert plan["vias"] == [] and plan["texts"] == []


def test_example_is_valid_utf8_json():
    json.loads((ROOT / "examples" / "layout.json").read_text(encoding="utf-8"))
