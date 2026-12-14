"""Regenerate JavaScript reference fixtures using the Python core itself.

Run from the repository root:
    .venv/Scripts/python extension/tests/generate_fixtures.py
No Node build or helper process is involved. The committed JSON files are the
regression oracle used by `node --test extension/tests`.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path

from lc_filter.synth.bandpass import feed_width_mm, j_inverters, synthesize_parallel_coupled_bandpass
from lc_filter.synth.coupled import analyze_coupled, synthesize_coupled
from lc_filter.synth.layout import bandpass_report, build_bandpass_layout, build_stepped_layout, design_report
from lc_filter.synth.lowpass import synthesize_stepped_lowpass
from lc_filter.synth.microstrip import (
    C_MM_PER_S,
    analyze,
    characteristic_impedance,
    effective_permittivity,
    electrical_length_deg_to_mm,
    guided_wavelength_mm,
    open_end_extension_mm,
    physical_length_mm_to_deg,
    synthesize_width,
)
from lc_filter.synth.prototype import butterworth_g_values, chebyshev_g_values

OUT = Path(__file__).parent / "fixtures"


def write(name: str, value: object) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def microstrip_points() -> list[dict]:
    # Static, finite-thickness and dispersive points, plus synthesis round trips.
    points = [
        (3.0, 1.6, 4.4, 0.0, 0.0),
        (3.0, 1.6, 4.4, 0.035, 0.0),
        (3.0, 1.6, 4.4, 0.035, 10e9),
        (0.1, 0.8, 4.2, 0.0, 2.4e9),
        (1.0, 0.8, 9.6, 0.035, 2.4e9),
        (4.0, 0.5, 2.2, 0.017, 5.8e9),
    ]
    result = []
    for width, height, er, thickness, frequency in points:
        analysis = analyze(width, height, er, thickness_mm=thickness, frequency_hz=frequency)
        row = asdict(analysis)
        row.update({
            "characteristic_impedance_static": characteristic_impedance(width, height, er, thickness_mm=thickness),
            "effective_permittivity_static": effective_permittivity(width, height, er, thickness_mm=thickness),
            "open_end_extension_mm": open_end_extension_mm(width, height, er, thickness_mm=thickness),
            "synthesized_width_mm": synthesize_width(analysis.z0_ohm, height, er, thickness_mm=thickness, frequency_hz=frequency),
        })
        result.append(row)
    return result


def coupled_points() -> list[dict]:
    points = [
        (0.5, 0.25, 0.5, 10.0, 0.0, 0.0),
        (1.0, 0.3, 0.8, 4.4, 0.0, 0.0),
        (1.0, 0.3, 0.8, 4.4, 0.035, 0.0),
        (1.0, 0.3, 0.8, 4.4, 0.035, 10e9),
        (2.0, 0.6, 1.6, 4.4, 0.035, 2.4e9),
    ]
    return [asdict(analyze_coupled(*point[:4], thickness_mm=point[4], frequency_hz=point[5])) for point in points]


def main() -> None:
    write("formulas.json", {
        "constants": {"ETA0": 376.730313668, "C_MM_PER_S": C_MM_PER_S},
        "microstrip": microstrip_points(),
        "microstrip_synthesis": [
            {"target_ohm": z0,
             "width_mm": synthesize_width(z0, 0.8, 4.4, thickness_mm=0.035, frequency_hz=2.4e9)}
            for z0 in [20.0, 50.0, 100.0, 150.0]
        ],
        "length_utilities": [
            {"frequency_hz": 1e9, "eps_eff": 4.0, "length_deg": 90.0, "length_mm": 12.5,
             "guided_wavelength_mm": guided_wavelength_mm(1e9, 4.0),
             "electrical_length_deg_to_mm": electrical_length_deg_to_mm(90.0, 1e9, 4.0),
             "physical_length_mm_to_deg": physical_length_mm_to_deg(12.5, 1e9, 4.0)}
        ],
        "prototype": [
            {"order": order, "ripple_db": 0.1, "chebyshev": chebyshev_g_values(order, 0.1)}
            for order in range(1, 7)
        ] + [{"order": order, "butterworth": butterworth_g_values(order)} for order in range(1, 6)],
        "inverters": [
            {"order": order, "fbw": fbw, "values": j_inverters(chebyshev_g_values(order, 0.1), fbw)}
            for order, fbw in [(3, 0.1), (5, 0.08), (4, 0.2)]
        ],
        "coupled_analysis": coupled_points(),
        "coupled_synthesis": [
            asdict(synthesize_coupled(z0e, z0o, height, er, thickness_mm=thickness, frequency_hz=frequency))
            for z0e, z0o, height, er, thickness, frequency in [
                (70.6, 39.2, 0.508, 3.55, 0.0, 0.0),
                (58.3, 43.8, 0.8, 4.4, 0.035, 2.4e9),
                (77.1, 38.1, 0.8, 4.4, 0.035, 2.4e9),
                (51.0, 49.0, 0.8, 4.4, 0.0, 0.0),
            ]
        ],
    })

    lp_params = {
        "topology": "lowpass", "cutoff_hz": 2e9, "er": 4.4, "height_mm": 0.8,
        "order": 3, "ripple_db": 0.1, "z0_ohm": 50.0, "z_high_ohm": 100.0,
        "z_low_ohm": 25.0, "feed_length_mm": 5.0, "board_margin_mm": 2.0,
        "thickness_mm": 0.035, "origin_x_mm": 0.0, "origin_y_mm": 0.0,
    }
    lp = synthesize_stepped_lowpass(
        cutoff_hz=lp_params["cutoff_hz"], er=lp_params["er"], height_mm=lp_params["height_mm"],
        order=lp_params["order"], ripple_db=lp_params["ripple_db"], z0_ohm=lp_params["z0_ohm"],
        z_high_ohm=lp_params["z_high_ohm"], z_low_ohm=lp_params["z_low_ohm"],
        feed_length_mm=lp_params["feed_length_mm"], thickness_mm=lp_params["thickness_mm"],
    )
    lp_report = design_report(lp)
    write("lowpass.json", {
        "params": lp_params,
        "design": asdict(lp),
        "layout": build_stepped_layout(lp, board_margin_mm=lp_params["board_margin_mm"]),
        "report": lp_report,
        "summary": {
            "ok": True, "topology": "stepped_lowpass", "layout": "layout.json", "report": "report.json",
            "order": lp.order, "cutoff_hz": lp.cutoff_hz, "thickness_mm": lp.thickness_mm,
            "total_length_mm": round(lp.total_length_mm, 4), "max_width_mm": round(lp.max_width_mm, 4),
            "max_section_angle_deg": round(lp.max_section_angle_deg, 2),
        },
    })

    bp_params = {
        "topology": "bandpass", "center_hz": 2.4e9, "fbw": 0.1, "er": 4.4,
        "height_mm": 0.8, "order": 3, "ripple_db": 0.1, "z0_ohm": 50.0,
        "feed_length_mm": 5.0, "board_margin_mm": 2.0, "thickness_mm": 0.035,
        "min_gap_mm": 0.1, "max_gap_mm": 5.0, "origin_x_mm": 0.0, "origin_y_mm": 0.0,
    }
    bp = synthesize_parallel_coupled_bandpass(
        center_hz=bp_params["center_hz"], bandwidth_fraction=bp_params["fbw"], er=bp_params["er"],
        height_mm=bp_params["height_mm"], order=bp_params["order"], ripple_db=bp_params["ripple_db"],
        z0_ohm=bp_params["z0_ohm"], feed_length_mm=bp_params["feed_length_mm"],
        thickness_mm=bp_params["thickness_mm"], min_spacing_mm=bp_params["min_gap_mm"],
        max_spacing_mm=bp_params["max_gap_mm"],
    )
    write("bandpass.json", {
        "params": bp_params,
        "design": asdict(bp) | {"feed_width_mm": feed_width_mm(bp)},
        "layout": build_bandpass_layout(bp, board_margin_mm=bp_params["board_margin_mm"]),
        "report": bandpass_report(bp),
        "summary": {
            "ok": True, "topology": "parallel_coupled_bandpass", "layout": "layout.json", "report": "report.json",
            "order": bp.order, "center_hz": bp.center_hz, "bandwidth_fraction": bp.bandwidth_fraction,
            "thickness_mm": bp.thickness_mm, "sections": len(bp.sections),
            "total_length_mm": round(bp.total_length_mm, 4), "max_width_mm": round(bp.max_width_mm, 4),
            "min_spacing_mm": round(bp.min_spacing_mm, 4), "max_spacing_mm": round(bp.max_spacing_mm, 4),
        },
    })


if __name__ == "__main__":
    main()
