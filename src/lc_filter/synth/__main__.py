"""Command-line entry point for filter synthesis (no EDA client required)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .bandpass import synthesize_parallel_coupled_bandpass
from .layout import bandpass_report, build_bandpass_layout, build_stepped_layout, design_report
from .lowpass import synthesize_stepped_lowpass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m lc_filter.synth",
        description="Synthesise a filter and write layout.json",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    lowpass = subparsers.add_parser("lowpass", help="Stepped-impedance low-pass filter")
    lowpass.add_argument("--cutoff-hz", type=float, required=True)
    lowpass.add_argument("--er", type=float, required=True)
    lowpass.add_argument("--height-mm", type=float, required=True)
    lowpass.add_argument("--order", type=int, default=3)
    lowpass.add_argument("--ripple-db", type=float, default=0.1)
    lowpass.add_argument("--z0", type=float, default=50.0)
    lowpass.add_argument("--z-high", type=float, default=100.0)
    lowpass.add_argument("--z-low", type=float, default=25.0)
    lowpass.add_argument("--feed-mm", type=float, default=5.0)
    lowpass.add_argument("--margin-mm", type=float, default=2.0)
    lowpass.add_argument(
        "--thickness-mm", type=float, default=0.035,
        help="copper thickness; 1 oz is about 0.035 mm (0 disables)",
    )
    lowpass.add_argument("--name", default="lc-stepped-lowpass")
    lowpass.add_argument("--output", type=Path, required=True)
    lowpass.add_argument("--report", type=Path)

    bandpass = subparsers.add_parser(
        "bandpass", help="Parallel-coupled half-wave band-pass filter"
    )
    bandpass.add_argument("--center-hz", type=float, required=True)
    bandpass.add_argument(
        "--fbw", type=float, default=0.1,
        help="fractional bandwidth, e.g. 0.1 for 10 percent",
    )
    bandpass.add_argument("--er", type=float, required=True)
    bandpass.add_argument("--height-mm", type=float, required=True)
    bandpass.add_argument("--order", type=int, default=3)
    bandpass.add_argument("--ripple-db", type=float, default=0.1)
    bandpass.add_argument("--z0", type=float, default=50.0)
    bandpass.add_argument("--feed-mm", type=float, default=5.0)
    bandpass.add_argument("--margin-mm", type=float, default=2.0)
    bandpass.add_argument(
        "--thickness-mm", type=float, default=0.035,
        help="copper thickness; 1 oz is about 0.035 mm (0 disables)",
    )
    bandpass.add_argument("--min-gap-mm", type=float, default=0.1)
    bandpass.add_argument("--max-gap-mm", type=float, default=5.0)
    bandpass.add_argument("--name", default="lc-parallel-coupled-bandpass")
    bandpass.add_argument("--output", type=Path, required=True)
    bandpass.add_argument("--report", type=Path)
    return parser


def _write_layout(layout: dict, output: Path, report: dict, report_path: Path | None) -> None:
    # Validate with the same contract the EDA layer uses. Importing it here
    # keeps the synthesis core independent while still failing fast.
    from lc_filter.eda.translator import validate_layout

    validate_layout(layout)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def _run_lowpass(options: argparse.Namespace) -> int:
    design = synthesize_stepped_lowpass(
        cutoff_hz=options.cutoff_hz,
        er=options.er,
        height_mm=options.height_mm,
        order=options.order,
        ripple_db=options.ripple_db,
        z0_ohm=options.z0,
        z_high_ohm=options.z_high,
        z_low_ohm=options.z_low,
        feed_length_mm=options.feed_mm,
        thickness_mm=options.thickness_mm,
    )
    layout = build_stepped_layout(
        design, name=options.name, board_margin_mm=options.margin_mm
    )
    _write_layout(layout, options.output, design_report(design), options.report)
    print(json.dumps({
        "ok": True,
        "topology": "stepped_lowpass",
        "layout": str(options.output),
        "report": str(options.report) if options.report else None,
        "order": design.order,
        "cutoff_hz": design.cutoff_hz,
        "thickness_mm": options.thickness_mm,
        "total_length_mm": round(design.total_length_mm, 4),
        "max_width_mm": round(design.max_width_mm, 4),
        "max_section_angle_deg": round(design.max_section_angle_deg, 2),
    }, ensure_ascii=False))
    return 0


def _run_bandpass(options: argparse.Namespace) -> int:
    design = synthesize_parallel_coupled_bandpass(
        center_hz=options.center_hz,
        bandwidth_fraction=options.fbw,
        er=options.er,
        height_mm=options.height_mm,
        order=options.order,
        ripple_db=options.ripple_db,
        z0_ohm=options.z0,
        feed_length_mm=options.feed_mm,
        thickness_mm=options.thickness_mm,
        min_spacing_mm=options.min_gap_mm,
        max_spacing_mm=options.max_gap_mm,
    )
    layout = build_bandpass_layout(
        design, name=options.name, board_margin_mm=options.margin_mm
    )
    _write_layout(layout, options.output, bandpass_report(design), options.report)
    print(json.dumps({
        "ok": True,
        "topology": "parallel_coupled_bandpass",
        "layout": str(options.output),
        "report": str(options.report) if options.report else None,
        "order": design.order,
        "center_hz": design.center_hz,
        "bandwidth_fraction": design.bandwidth_fraction,
        "thickness_mm": options.thickness_mm,
        "sections": len(design.sections),
        "total_length_mm": round(design.total_length_mm, 4),
        "max_width_mm": round(design.max_width_mm, 4),
        "min_spacing_mm": round(design.min_spacing_mm, 4),
        "max_spacing_mm": round(design.max_spacing_mm, 4),
    }, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    options = _parser().parse_args(argv)
    if options.command == "lowpass":
        return _run_lowpass(options)
    if options.command == "bandpass":
        return _run_bandpass(options)
    raise AssertionError(f"unhandled command {options.command!r}")


if __name__ == "__main__":
    sys.exit(main())
