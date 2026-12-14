"""Turn synthesised filters into ``layout.json`` version 1 objects.

The top conductor is a single stepped polygon so adjacent sections share an
exact edge and the translator sees one simple fill instead of overlapping
rectangles.
"""

from __future__ import annotations

import math
from typing import Any

from .bandpass import ParallelCoupledBandpassDesign, feed_width_mm
from .lowpass import LowpassSection, SteppedLowpassDesign
from .microstrip import synthesize_width


def _r(value: float) -> float:
    return round(float(value), 6)


def _dedupe(points: list[tuple[float, float]]) -> list[list[float]]:
    result: list[list[float]] = []
    for x, y in points:
        point = [_r(x), _r(y)]
        if not result or result[-1] != point:
            result.append(point)
    if len(result) > 1 and result[0] == result[-1]:
        result.pop()
    return result


def _port_pads(
    *,
    x_in_mm: float,
    y_in_mm: float,
    x_out_mm: float,
    y_out_mm: float,
    diameter_mm: float,
    ground_x_mm: float,
    ground_y_mm: float,
    ground_diameter_mm: float = 1.5,
) -> list[dict[str, Any]]:
    """Return the two RF port pads and one bottom-side ground pad."""

    return [
        {
            "layer": "top",
            "pad_number": "P1",
            "x_mm": _r(x_in_mm),
            "y_mm": _r(y_in_mm),
            "length_mm": _r(diameter_mm),
            "width_mm": _r(diameter_mm),
            "net": "RF",
            "shape": "ELLIPSE",
        },
        {
            "layer": "top",
            "pad_number": "P2",
            "x_mm": _r(x_out_mm),
            "y_mm": _r(y_out_mm),
            "length_mm": _r(diameter_mm),
            "width_mm": _r(diameter_mm),
            "net": "RF",
            "shape": "ELLIPSE",
        },
        {
            "layer": "bottom",
            "pad_number": "GND1",
            "x_mm": _r(ground_x_mm),
            "y_mm": _r(ground_y_mm),
            "length_mm": _r(ground_diameter_mm),
            "width_mm": _r(ground_diameter_mm),
            "net": "GND",
            "shape": "ELLIPSE",
        },
    ]


def _segments_polygon(
    segments: list[tuple[float, float]],
    *,
    x_offset_mm: float,
    y_center_mm: float,
) -> list[list[float]]:
    """Return a stepped strip outline from ``(length_mm, width_mm)`` segments."""

    boundaries = [float(x_offset_mm)]
    for length_mm, _ in segments:
        boundaries.append(boundaries[-1] + float(length_mm))
    widths = [float(width_mm) for _, width_mm in segments]

    top: list[tuple[float, float]] = []
    for index, width in enumerate(widths):
        top.append((boundaries[index], y_center_mm + width / 2.0))
        top.append((boundaries[index + 1], y_center_mm + width / 2.0))

    bottom: list[tuple[float, float]] = []
    for index in range(len(widths) - 1, -1, -1):
        bottom.append((boundaries[index + 1], y_center_mm - widths[index] / 2.0))
        bottom.append((boundaries[index], y_center_mm - widths[index] / 2.0))

    return _dedupe(top + bottom)


def stepped_strip_polygon(
    sections: list[LowpassSection] | tuple[LowpassSection, ...],
    *,
    x_offset_mm: float,
    y_center_mm: float,
) -> list[list[float]]:
    """Return the top-conductor outline of a cascaded stepped line."""

    return _segments_polygon(
        [(section.length_mm, section.width_mm) for section in sections],
        x_offset_mm=x_offset_mm,
        y_center_mm=y_center_mm,
    )


def build_stepped_layout(
    design: SteppedLowpassDesign,
    *,
    name: str = "lc-stepped-lowpass",
    board_margin_mm: float = 2.0,
    ground_margin_mm: float = 0.5,
    text: str | None = None,
) -> dict[str, Any]:
    """Return a validated-shape ``layout.json`` dictionary for ``design``."""

    if not math.isfinite(board_margin_mm) or board_margin_mm <= 0.0:
        raise ValueError("board_margin_mm must be a finite positive number")
    if not math.isfinite(ground_margin_mm) or ground_margin_mm <= 0.0:
        raise ValueError("ground_margin_mm must be a finite positive number")

    strip_length_mm = design.total_length_mm
    board_width_mm = strip_length_mm + 2.0 * board_margin_mm
    board_height_mm = design.max_width_mm + 2.0 * board_margin_mm
    y_center_mm = board_height_mm / 2.0

    outline = [
        [_r(0.0), _r(0.0)],
        [_r(board_width_mm), _r(0.0)],
        [_r(board_width_mm), _r(board_height_mm)],
        [_r(0.0), _r(board_height_mm)],
    ]
    ground = [
        [_r(ground_margin_mm), _r(ground_margin_mm)],
        [_r(board_width_mm - ground_margin_mm), _r(ground_margin_mm)],
        [_r(board_width_mm - ground_margin_mm), _r(board_height_mm - ground_margin_mm)],
        [_r(ground_margin_mm), _r(board_height_mm - ground_margin_mm)],
    ]
    strip = stepped_strip_polygon(
        design.sections, x_offset_mm=board_margin_mm, y_center_mm=y_center_mm
    )

    label = text or (
        f"LPF n={design.order} fc={design.cutoff_hz / 1e9:.2f}GHz "
        f"Z0={design.z0_ohm:.0f}"
    )
    silk_y = board_height_mm - board_margin_mm / 2.0

    feed_width = synthesize_width(
        design.z0_ohm,
        design.height_mm,
        design.er,
        thickness_mm=design.thickness_mm,
        frequency_hz=design.cutoff_hz,
    )
    pads = _port_pads(
        x_in_mm=board_margin_mm,
        y_in_mm=y_center_mm,
        x_out_mm=board_width_mm - board_margin_mm,
        y_out_mm=y_center_mm,
        diameter_mm=max(feed_width + 0.4, 1.5),
        ground_x_mm=board_margin_mm,
        ground_y_mm=board_margin_mm,
    )

    return {
        "schema_version": 2,
        "units": "mm",
        "name": name,
        "board": {"outline_mm": outline},
        "copper": [
            {"layer": "top", "net": "RF", "polygon_mm": strip},
            {"layer": "bottom", "net": "GND", "polygon_mm": ground},
        ],
        "vias": [],
        "pads": pads,
        "texts": [
            {
                "layer": "top_silkscreen",
                "text": label,
                "x_mm": _r(board_margin_mm),
                "y_mm": _r(silk_y),
                "font_size_mm": 1.2,
                "line_width_mm": 0.15,
            }
        ],
        "nets": ["RF", "GND"],
    }


def design_report(design: SteppedLowpassDesign) -> dict[str, Any]:
    """Return a JSON-serialisable design summary for logs and reports."""

    return {
        "filter": {
            "type": "stepped_impedance_lowpass",
            "order": design.order,
            "ripple_db": design.ripple_db,
            "cutoff_hz": design.cutoff_hz,
            "z0_ohm": design.z0_ohm,
            "er": design.er,
            "height_mm": design.height_mm,
            "thickness_mm": _r(design.thickness_mm),
            "z_high_ohm": design.z_high_ohm,
            "z_low_ohm": design.z_low_ohm,
        },
        "prototype_g_values": [_r(value) for value in design.g_values],
        "sections": [
            {
                "index": index,
                "kind": section.kind,
                "z0_ohm": _r(section.z0_ohm),
                "width_mm": _r(section.width_mm),
                "length_mm": _r(section.length_mm),
                "electrical_length_deg": _r(section.electrical_length_deg),
                "element_value": section.element_value,
            }
            for index, section in enumerate(design.sections)
        ],
        "totals": {
            "total_length_mm": _r(design.total_length_mm),
            "max_width_mm": _r(design.max_width_mm),
            "max_section_angle_deg": _r(design.max_section_angle_deg),
        },
    }


def build_bandpass_layout(
    design: ParallelCoupledBandpassDesign,
    *,
    name: str = "lc-parallel-coupled-bandpass",
    board_margin_mm: float = 2.0,
    ground_margin_mm: float = 0.5,
    text: str | None = None,
) -> dict[str, Any]:
    """Return a diagonal staircase layout for a parallel-coupled band-pass.

    Component ``0`` is the input feed plus the upper line of section 0; every
    inner component joins the lower line of one section to the upper line of
    the next (they form the half-wave resonators); the last component joins the
    final lower line to the output feed. Adjacent components are separated by
    the designed gap.
    """

    if not math.isfinite(board_margin_mm) or board_margin_mm <= 0.0:
        raise ValueError("board_margin_mm must be a finite positive number")
    if not math.isfinite(ground_margin_mm) or ground_margin_mm <= 0.0:
        raise ValueError("ground_margin_mm must be a finite positive number")

    sections = design.sections
    feed_width = feed_width_mm(design)

    y_upper: list[float] = []
    level = 0.0
    for section in sections:
        y_upper.append(level)
        level -= section.width_mm + section.spacing_mm
    y_lower = [
        y_upper[index] - (section.width_mm + section.spacing_mm)
        for index, section in enumerate(sections)
    ]

    x_start = [0.0]
    for section in sections:
        x_start.append(x_start[-1] + section.length_mm)

    components: list[tuple[float, list[tuple[float, float]], float]] = [
        (
            -design.feed_length_mm,
            [
                (design.feed_length_mm, feed_width),
                (sections[0].length_mm, sections[0].width_mm),
            ],
            y_upper[0],
        )
    ]
    for index in range(1, len(sections)):
        components.append(
            (
                x_start[index - 1],
                [
                    (sections[index - 1].length_mm, sections[index - 1].width_mm),
                    (sections[index].length_mm, sections[index].width_mm),
                ],
                y_upper[index],
            )
        )
    components.append(
        (
            x_start[-2],
            [
                (sections[-1].length_mm, sections[-1].width_mm),
                (design.feed_length_mm, feed_width),
            ],
            y_lower[-1],
        )
    )

    polygons: list[list[list[float]]] = []
    min_x = math.inf
    max_x = -math.inf
    min_y = math.inf
    max_y = -math.inf
    for x_offset, segments, y_center in components:
        polygon = _segments_polygon(
            segments, x_offset_mm=x_offset, y_center_mm=y_center
        )
        polygons.append(polygon)
        for x, y in polygon:
            min_x = min(min_x, x)
            max_x = max(max_x, x)
            min_y = min(min_y, y)
            max_y = max(max_y, y)

    dx = board_margin_mm - min_x
    dy = board_margin_mm - min_y
    board_width_mm = (max_x - min_x) + 2.0 * board_margin_mm
    board_height_mm = (max_y - min_y) + 2.0 * board_margin_mm

    translated = [
        [[_r(x + dx), _r(y + dy)] for x, y in polygon] for polygon in polygons
    ]

    outline = [
        [_r(0.0), _r(0.0)],
        [_r(board_width_mm), _r(0.0)],
        [_r(board_width_mm), _r(board_height_mm)],
        [_r(0.0), _r(board_height_mm)],
    ]
    ground = [
        [_r(ground_margin_mm), _r(ground_margin_mm)],
        [_r(board_width_mm - ground_margin_mm), _r(ground_margin_mm)],
        [_r(board_width_mm - ground_margin_mm), _r(board_height_mm - ground_margin_mm)],
        [_r(ground_margin_mm), _r(board_height_mm - ground_margin_mm)],
    ]

    label = text or (
        f"BPF n={design.order} f0={design.center_hz / 1e9:.2f}GHz "
        f"FBW={design.bandwidth_fraction * 100:.0f}%"
    )
    silk_y = board_height_mm - board_margin_mm / 2.0

    copper: list[dict[str, Any]] = [
        {"layer": "top", "net": "RF", "polygon_mm": polygon}
        for polygon in translated
    ]
    copper.append({"layer": "bottom", "net": "GND", "polygon_mm": ground})

    pads = _port_pads(
        x_in_mm=board_margin_mm,
        y_in_mm=dy,
        x_out_mm=board_width_mm - board_margin_mm,
        y_out_mm=dy + y_lower[-1],
        diameter_mm=max(feed_width + 0.4, 1.5),
        ground_x_mm=board_margin_mm,
        ground_y_mm=board_margin_mm,
    )

    return {
        "schema_version": 2,
        "units": "mm",
        "name": name,
        "board": {"outline_mm": outline},
        "copper": copper,
        "vias": [],
        "pads": pads,
        "texts": [
            {
                "layer": "top_silkscreen",
                "text": label,
                "x_mm": _r(board_margin_mm),
                "y_mm": _r(silk_y),
                "font_size_mm": 1.2,
                "line_width_mm": 0.15,
            }
        ],
        "nets": ["RF", "GND"],
    }


def bandpass_report(design: ParallelCoupledBandpassDesign) -> dict[str, Any]:
    """Return a JSON-serialisable band-pass design summary."""

    return {
        "filter": {
            "type": "parallel_coupled_bandpass",
            "order": design.order,
            "ripple_db": design.ripple_db,
            "center_hz": design.center_hz,
            "bandwidth_fraction": design.bandwidth_fraction,
            "z0_ohm": design.z0_ohm,
            "er": design.er,
            "height_mm": design.height_mm,
            "thickness_mm": _r(design.thickness_mm),
            "feed_length_mm": design.feed_length_mm,
        },
        "prototype_g_values": [_r(value) for value in design.g_values],
        "sections": [
            {
                "index": section.index,
                "j_over_z0": _r(section.j_over_z0),
                "z0e_ohm": _r(section.z0e_ohm),
                "z0o_ohm": _r(section.z0o_ohm),
                "width_mm": _r(section.width_mm),
                "spacing_mm": _r(section.spacing_mm),
                "length_mm": _r(section.length_mm),
                "electrical_length_deg": _r(section.electrical_length_deg),
                "eps_eff_even": _r(section.eps_eff_even),
                "eps_eff_odd": _r(section.eps_eff_odd),
            }
            for section in design.sections
        ],
        "totals": {
            "total_length_mm": _r(design.total_length_mm),
            "max_width_mm": _r(design.max_width_mm),
            "min_spacing_mm": _r(design.min_spacing_mm),
            "max_spacing_mm": _r(design.max_spacing_mm),
            "total_staircase_height_mm": _r(design.total_staircase_height_mm),
        },
    }
