"""Tests for parallel-coupled band-pass synthesis."""

from __future__ import annotations

import json
import math

import pytest

from lc_filter.synth.bandpass import (
    j_inverters,
    synthesize_parallel_coupled_bandpass,
)
from lc_filter.synth.microstrip import C_MM_PER_S, open_end_extension_mm


def test_third_order_inverters_match_cohn_equations() -> None:
    # Third-order 0.5 dB Chebyshev, 10 % bandwidth.
    g = [1.0, 1.5963, 1.0967, 1.5963, 1.0]

    values = j_inverters(g, 0.10)

    assert values == pytest.approx([0.3137, 0.1187, 0.1187, 0.3137], abs=1e-4)


def test_fifth_order_inverters_match_cohn_equations() -> None:
    # Fifth-order 0.1 dB Chebyshev, 8 % bandwidth.
    g = [1.0, 1.1468, 1.3712, 1.9750, 1.3712, 1.1468, 1.0]

    values = j_inverters(g, 0.08)

    assert values == pytest.approx(
        [0.3310, 0.1002, 0.0764, 0.0764, 0.1002, 0.3310], abs=1e-4
    )


def _design():
    return synthesize_parallel_coupled_bandpass(
        center_hz=2.4e9,
        bandwidth_fraction=0.10,
        er=4.4,
        height_mm=0.8,
        order=3,
        ripple_db=0.1,
    )


def test_section_count_is_order_plus_one() -> None:
    design = _design()

    assert len(design.sections) == design.order + 1


def test_even_odd_impedances_follow_the_inverter() -> None:
    design = _design()

    for section in design.sections:
        j = section.j_over_z0
        assert section.z0e_ohm == pytest.approx(50.0 * (1.0 + j + j * j))
        assert section.z0o_ohm == pytest.approx(50.0 * (1.0 - j + j * j))
        assert section.z0e_ohm > section.z0o_ohm


def test_end_gaps_are_the_tightest() -> None:
    design = _design()

    assert design.sections[0].spacing_mm < design.sections[1].spacing_mm
    assert design.sections[-1].spacing_mm < design.sections[-2].spacing_mm


def test_section_length_is_the_coupled_quarter_wave() -> None:
    design = _design()

    for section in design.sections:
        assert section.electrical_length_deg == 90.0
        quarter_even = C_MM_PER_S / (
            4.0 * design.center_hz * math.sqrt(section.eps_eff_even)
        )
        quarter_odd = C_MM_PER_S / (
            4.0 * design.center_hz * math.sqrt(section.eps_eff_odd)
        )
        uncorrected = math.sqrt(quarter_even * quarter_odd)
        open_end = open_end_extension_mm(
            section.width_mm,
            design.height_mm,
            design.er,
            thickness_mm=design.thickness_mm,
        )
        assert section.length_mm == pytest.approx(uncorrected - open_end, rel=1e-9)
        assert section.length_mm < uncorrected


def test_even_mode_permittivity_exceeds_the_odd_mode() -> None:
    design = _design()

    for section in design.sections:
        assert section.eps_eff_even > section.eps_eff_odd


def test_all_geometry_is_positive() -> None:
    design = _design()

    for section in design.sections:
        assert section.width_mm > 0.0
        assert section.spacing_mm > 0.0
        assert section.length_mm > 0.0
    assert design.total_length_mm > 0.0


def test_minimum_gap_violation_is_reported() -> None:
    with pytest.raises(ValueError, match="below the minimum"):
        synthesize_parallel_coupled_bandpass(
            center_hz=2.4e9,
            bandwidth_fraction=0.10,
            er=4.4,
            height_mm=0.8,
            order=3,
            ripple_db=0.1,
            min_spacing_mm=0.5,
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"center_hz": 0.0},
        {"bandwidth_fraction": 0.0},
        {"height_mm": -0.8},
        {"order": 0},
    ],
)
def test_invalid_inputs_are_rejected(kwargs: dict) -> None:
    base = dict(
        center_hz=2.4e9,
        bandwidth_fraction=0.10,
        er=4.4,
        height_mm=0.8,
        order=3,
        ripple_db=0.1,
    )
    base.update(kwargs)

    with pytest.raises(ValueError):
        synthesize_parallel_coupled_bandpass(**base)


def test_design_report_is_json_serialisable() -> None:
    from lc_filter.synth.layout import bandpass_report

    report = bandpass_report(_design())
    text = json.dumps(report, ensure_ascii=False)

    assert "parallel_coupled_bandpass" in text
    assert len(report["sections"]) == 4
    assert report["totals"]["min_spacing_mm"] > 0.0
    assert "eps_eff_even" in report["sections"][0]
    assert report["sections"][0]["eps_eff_even"] > report["sections"][0]["eps_eff_odd"]


def test_thickness_is_threaded_through_the_bandpass() -> None:
    plain = _design()
    thick = synthesize_parallel_coupled_bandpass(
        center_hz=2.4e9,
        bandwidth_fraction=0.10,
        er=4.4,
        height_mm=0.8,
        order=3,
        ripple_db=0.1,
        thickness_mm=0.035,
    )

    assert thick.thickness_mm == 0.035
    # Thicker copper reduces the coupling, so the gap must grow to keep the
    # same even/odd impedances, and the section length shifts slightly.
    assert thick.sections[0].spacing_mm > plain.sections[0].spacing_mm
    assert thick.sections[0].length_mm < plain.sections[0].length_mm
    from lc_filter.synth.bandpass import feed_width_mm

    assert feed_width_mm(thick) < feed_width_mm(plain)
