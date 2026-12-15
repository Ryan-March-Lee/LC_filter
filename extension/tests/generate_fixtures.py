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

from lc_filter.synth.layout import build_stepped_layout, design_report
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


if __name__ == "__main__":
    main()
