"""Validate the public layout JSON and translate it to EasyEDA Pro arguments.

The public format is independent of the EDA implementation. All public lengths
are millimetres; the internal render plan uses the API's mil coordinates.
"""

from __future__ import annotations

from copy import deepcopy
from importlib.resources import files
import json
import math
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

MM_PER_INCH = 25.4
MIL_PER_MM = 1000.0 / MM_PER_INCH
LAYER_IDS = {
    "top": 1,
    "bottom": 2,
    "top_silkscreen": 3,
    "bottom_silkscreen": 4,
    "outline": 11,
}
GEOMETRY_TOLERANCE_MM = 1e-9

Point = tuple[float, float]


class LayoutValidationError(ValueError):
    """A layout failed schema or geometric validation."""


_SCHEMA_FILES = {1: "layout.schema.json", 2: "layout-v2.schema.json"}


def _validator(version: int) -> Draft202012Validator:
    schema = json.loads(
        files("lc_filter.eda").joinpath(_SCHEMA_FILES[version]).read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _cross(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: Point, b: Point, p: Point) -> bool:
    return (
        abs(_cross(a, b, p)) <= GEOMETRY_TOLERANCE_MM
        and min(a[0], b[0]) - GEOMETRY_TOLERANCE_MM <= p[0] <= max(a[0], b[0]) + GEOMETRY_TOLERANCE_MM
        and min(a[1], b[1]) - GEOMETRY_TOLERANCE_MM <= p[1] <= max(a[1], b[1]) + GEOMETRY_TOLERANCE_MM
    )


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    ab_c, ab_d = _cross(a, b, c), _cross(a, b, d)
    cd_a, cd_b = _cross(c, d, a), _cross(c, d, b)
    if ((ab_c > 0 and ab_d < 0) or (ab_c < 0 and ab_d > 0)) and (
        (cd_a > 0 and cd_b < 0) or (cd_a < 0 and cd_b > 0)
    ):
        return True
    return (
        (abs(ab_c) <= GEOMETRY_TOLERANCE_MM and _on_segment(a, b, c))
        or (abs(ab_d) <= GEOMETRY_TOLERANCE_MM and _on_segment(a, b, d))
        or (abs(cd_a) <= GEOMETRY_TOLERANCE_MM and _on_segment(c, d, a))
        or (abs(cd_b) <= GEOMETRY_TOLERANCE_MM and _on_segment(c, d, b))
    )


def _polygon_area(points: list[Point]) -> float:
    return 0.5 * sum(
        points[i][0] * points[(i + 1) % len(points)][1]
        - points[(i + 1) % len(points)][0] * points[i][1]
        for i in range(len(points))
    )


def _validate_polygon(points: list[list[float]], label: str) -> None:
    pts = [(float(x), float(y)) for x, y in points]
    if len(set(pts)) != len(pts):
        raise LayoutValidationError(f"{label}: duplicate polygon vertices")
    if abs(_polygon_area(pts)) <= GEOMETRY_TOLERANCE_MM:
        raise LayoutValidationError(f"{label}: polygon has zero area")
    count = len(pts)
    for i in range(count):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % count]
        if (
            abs(_cross(a, b, c)) <= GEOMETRY_TOLERANCE_MM
            and (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0
        ):
            raise LayoutValidationError(f"{label}: adjacent polygon edges overlap")
    for i in range(count):
        a, b = pts[i], pts[(i + 1) % count]
        for j in range(i + 1, count):
            # Adjacent edges share an endpoint by definition.
            if j == i + 1 or (i == 0 and j == count - 1):
                continue
            if _segments_intersect(a, b, pts[j], pts[(j + 1) % count]):
                raise LayoutValidationError(f"{label}: polygon self-intersects or touches itself")


def _point_inside(point: Point, polygon: list[Point]) -> bool:
    """Boundary-inclusive point-in-simple-polygon test."""
    inside = False
    for i, a in enumerate(polygon):
        b = polygon[(i + 1) % len(polygon)]
        if _on_segment(a, b, point):
            return True
        if (a[1] > point[1]) != (b[1] > point[1]):
            x = a[0] + (point[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if point[0] < x:
                inside = not inside
    return inside


def _validate_geometry(layout: dict[str, Any]) -> None:
    _validate_polygon(layout["board"]["outline_mm"], "board.outline_mm")
    for index, copper in enumerate(layout["copper"]):
        _validate_polygon(copper["polygon_mm"], f"copper[{index}].polygon_mm")
    outline = [tuple(point) for point in layout["board"]["outline_mm"]]
    for index, via in enumerate(layout["vias"]):
        if via["hole_diameter_mm"] >= via["diameter_mm"]:
            raise LayoutValidationError(
                f"vias[{index}]: hole_diameter_mm must be smaller than diameter_mm"
            )
        if not _point_inside((via["x_mm"], via["y_mm"]), outline):
            raise LayoutValidationError(f"vias[{index}]: via centre is outside the board outline")
    pad_numbers: set[str] = set()
    for index, pad in enumerate(layout.get("pads", [])):
        if not _point_inside((pad["x_mm"], pad["y_mm"]), outline):
            raise LayoutValidationError(f"pads[{index}]: pad centre is outside the board outline")
        if pad["pad_number"] in pad_numbers:
            raise LayoutValidationError(
                f"pads[{index}]: duplicate pad_number {pad['pad_number']!r}"
            )
        pad_numbers.add(pad["pad_number"])


def _ensure_finite(value: Any, path: str = "<root>") -> None:
    # JSON Schema treats NaN as a number on some Python versions; reject it
    # explicitly because non-finite coordinates must never reach the EDA API.
    if isinstance(value, float) and not math.isfinite(value):
        raise LayoutValidationError(f"{path}: number must be finite")
    if isinstance(value, dict):
        for key, item in value.items():
            _ensure_finite(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _ensure_finite(item, f"{path}[{index}]")


def validate_layout(layout: Any) -> dict[str, Any]:
    """Return a validated deep copy, raising LayoutValidationError with useful paths."""
    if not isinstance(layout, dict):
        raise LayoutValidationError("layout must be a JSON object")
    _ensure_finite(layout)
    version = layout.get("schema_version")
    if type(version) is not int or version not in _SCHEMA_FILES:
        raise LayoutValidationError(
            f"schema_version: unsupported value {version!r}; expected 1 or 2"
        )
    errors = sorted(_validator(version).iter_errors(layout), key=lambda e: list(e.absolute_path))
    if errors:
        messages = []
        for error in errors:
            path = ".".join(str(part) for part in error.absolute_path) or "<root>"
            messages.append(f"{path}: {error.message}")
        raise LayoutValidationError("Invalid layout:\n" + "\n".join(messages))
    result = deepcopy(layout)
    vertex_count = len(result["board"]["outline_mm"]) + sum(
        len(item["polygon_mm"]) for item in result["copper"]
    )
    if vertex_count > 10000:
        raise LayoutValidationError("layout: total polygon vertices exceed the 10000 vertex budget")
    _validate_geometry(result)
    nets = set(result["nets"])
    for section in ("copper", "vias", "pads"):
        for index, item in enumerate(result.get(section, [])):
            if item["net"] not in nets:
                raise LayoutValidationError(f"{section}[{index}].net: unknown net {item['net']!r}")
    return result


def load_layout(path: str | Path) -> dict[str, Any]:
    """Read and validate a UTF-8 layout JSON file."""
    try:
        if Path(path).stat().st_size > 5 * 1024 * 1024:
            raise LayoutValidationError(f"{path}: input exceeds the 5 MiB size limit")
        layout = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise LayoutValidationError(f"{path}: invalid UTF-8 JSON: {exc}") from exc
    return validate_layout(layout)


def _source(points: list[list[float]]) -> list[float | str]:
    return [
        points[0][0], points[0][1], "L",
        *(value for point in points[1:] for value in point),
    ]


def _to_mil(source: list[float | str]) -> list[float | str]:
    return [value if isinstance(value, str) else round(value * MIL_PER_MM, 9) for value in source]


def _validate_plan_geometry(plan: dict[str, Any]) -> None:
    """Reject geometry that collapses or violates constraints after mil rounding."""
    sources = [("board", plan["board"]["outline_source"])] + [
        (f"copper[{index}]", item["source"]) for index, item in enumerate(plan["copper"])
    ]
    for label, source in sources:
        points = []
        index = 0
        while index < len(source):
            if isinstance(source[index], str):
                index += 1
                continue
            points.append((float(source[index]), float(source[index + 1])))
            index += 2
        if len(set(points)) != len(points):
            raise LayoutValidationError(f"{label}: vertices collapse after conversion to mil")
        twice_area = sum(
            points[i][0] * points[(i + 1) % len(points)][1]
            - points[(i + 1) % len(points)][0] * points[i][1]
            for i in range(len(points))
        )
        if abs(twice_area) <= 1e-7:
            raise LayoutValidationError(f"{label}: polygon collapses after conversion to mil")
    for index, via in enumerate(plan["vias"]):
        if via["hole_diameter_mil"] <= 0 or via["diameter_mil"] <= 0:
            raise LayoutValidationError(f"vias[{index}]: diameter rounds to zero in mil")
        if via["hole_diameter_mil"] >= via["diameter_mil"]:
            raise LayoutValidationError(f"vias[{index}]: invalid diameters after conversion to mil")
    for index, pad in enumerate(plan["pads"]):
        if pad["length_mil"] <= 0 or pad["width_mil"] <= 0:
            raise LayoutValidationError(f"pads[{index}]: size rounds to zero in mil")


def translate_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Validate public mm JSON and return a deterministic EDA render plan in mil.

    The plan is an internal parameter file, not an official EasyEDA interchange
    format. It contains no file paths and can be inspected with --dry-run.
    """
    valid = validate_layout(layout)
    plan = {
        "schema_version": 1,
        "units": "mil",
        "name": valid["name"],
        "coordinate_convention": "X right, Y up; canvas display Y is downward",
        "layers": LAYER_IDS,
        "board": {
            "outline_layer": LAYER_IDS["outline"],
            "outline_width_mil": 10.0,
            "outline_source": _to_mil(_source(valid["board"]["outline_mm"])),
        },
        "nets": valid["nets"],
        "copper": [
            {
                "layer": LAYER_IDS[item["layer"]],
                "net": item["net"],
                "source": _to_mil(_source(item["polygon_mm"])),
                "fill_mode": 0,
                "line_width_mil": 10.0,
            }
            for item in valid["copper"]
        ],
        "vias": [
            {
                "x_mil": round(item["x_mm"] * MIL_PER_MM, 9),
                "y_mil": round(item["y_mm"] * MIL_PER_MM, 9),
                "hole_diameter_mil": round(item["hole_diameter_mm"] * MIL_PER_MM, 9),
                "diameter_mil": round(item["diameter_mm"] * MIL_PER_MM, 9),
                "net": item["net"],
                "type": item["type"],
            }
            for item in valid["vias"]
        ],
        "pads": [
            {
                "layer": LAYER_IDS[item["layer"]],
                "pad_number": item["pad_number"],
                "x_mil": round(item["x_mm"] * MIL_PER_MM, 9),
                "y_mil": round(item["y_mm"] * MIL_PER_MM, 9),
                "length_mil": round(item["length_mm"] * MIL_PER_MM, 9),
                "width_mil": round(item["width_mm"] * MIL_PER_MM, 9),
                "net": item["net"],
                "rotation": item.get("rotation", 0),
                "shape": item.get("shape", "ELLIPSE"),
            }
            for item in valid.get("pads", [])
        ],
        "texts": [
            {
                "layer": LAYER_IDS[item["layer"]],
                "text": item["text"],
                "x_mil": round(item["x_mm"] * MIL_PER_MM, 9),
                "y_mil": round(item["y_mm"] * MIL_PER_MM, 9),
                "font_size_mil": round(item["font_size_mm"] * MIL_PER_MM, 9),
                "line_width_mil": round(item["line_width_mm"] * MIL_PER_MM, 9),
                "rotation": item.get("rotation", 0),
            }
            for item in valid["texts"]
        ],
    }
    _validate_plan_geometry(plan)
    return plan
