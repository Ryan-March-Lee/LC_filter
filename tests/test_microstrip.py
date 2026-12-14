"""Tests for the closed-form microstrip analysis and synthesis module."""

from __future__ import annotations

import math

import pytest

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


def test_fr4_three_mm_line_is_near_fifty_ohm() -> None:
    # 3.0 mm on 1.6 mm FR4 (er=4.4) is a common ~50 ohm line.
    result = analyze(width_mm=3.0, height_mm=1.6, er=4.4)

    assert 49.0 < result.z0_ohm < 52.0
    assert 3.2 < result.effective_permittivity < 3.45


def test_alumina_square_line_is_near_fifty_ohm() -> None:
    # er=9.6 with w/h=1 sits close to 50 ohm.
    z0 = characteristic_impedance(width_mm=1.0, height_mm=1.0, er=9.6)

    assert 47.0 < z0 < 52.0


def test_impedance_falls_as_width_grows() -> None:
    widths = [0.1, 0.25, 0.5, 1.0, 2.0, 4.0]
    impedances = [characteristic_impedance(w, 0.8, 4.2) for w in widths]

    assert impedances == sorted(impedances, reverse=True)


@pytest.mark.parametrize("height_mm", [0.25, 0.5, 1.6])
@pytest.mark.parametrize("er", [2.2, 4.4, 10.2])
@pytest.mark.parametrize("z0_ohm", [20.0, 35.0, 50.0, 75.0, 100.0, 150.0])
def test_synthesis_round_trips_through_analysis(
    z0_ohm: float, er: float, height_mm: float
) -> None:
    width_mm = synthesize_width(z0_ohm, height_mm, er)
    recovered = characteristic_impedance(width_mm, height_mm, er)

    assert math.isclose(recovered, z0_ohm, rel_tol=1e-7)


def test_synthesize_fr4_fifty_ohm_width() -> None:
    width_mm = synthesize_width(50.0, 1.6, 4.4)

    assert math.isclose(width_mm, 3.0, abs_tol=0.15)


def test_quarter_wave_length_at_one_ghz() -> None:
    # eps_eff=4 gives lambda_g/4 = c / (4 f sqrt(4)) = 37.474 mm.
    length_mm = electrical_length_deg_to_mm(90.0, 1e9, 4.0)

    assert math.isclose(length_mm, C_MM_PER_S / (4e9 * 2.0), rel_tol=1e-12)
    assert math.isclose(length_mm, 37.47405725, abs_tol=1e-6)


def test_electrical_length_round_trips() -> None:
    length_mm = 12.5
    degrees = physical_length_mm_to_deg(length_mm, 2.4e9, 3.3)
    recovered = electrical_length_deg_to_mm(degrees, 2.4e9, 3.3)

    assert math.isclose(recovered, length_mm, rel_tol=1e-12)


def test_guided_wavelength_matches_quarter_wave() -> None:
    wavelength = guided_wavelength_mm(1e9, 4.0)
    quarter = electrical_length_deg_to_mm(90.0, 1e9, 4.0)

    assert math.isclose(quarter, wavelength / 4.0, rel_tol=1e-12)


def test_open_end_extension_is_a_small_fraction_of_height() -> None:
    extension = open_end_extension_mm(width_mm=3.0, height_mm=1.6, er=4.4)

    assert 0.2 * 1.6 < extension < 0.6 * 1.6


@pytest.mark.parametrize("value", [0.0, -1.0, math.inf, math.nan])
def test_non_positive_geometry_is_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        characteristic_impedance(value, 1.6, 4.4)


def test_invalid_permittivity_is_rejected() -> None:
    with pytest.raises(ValueError):
        effective_permittivity(3.0, 1.6, 0.0)


def test_thickness_lowers_impedance_and_narrows_the_line() -> None:
    plain = analyze(3.0, 1.6, 4.4)
    thick = analyze(3.0, 1.6, 4.4, thickness_mm=0.035)

    assert thick.z0_ohm < plain.z0_ohm
    assert 0.003 < (plain.z0_ohm - thick.z0_ohm) / plain.z0_ohm < 0.02
    assert synthesize_width(50.0, 1.6, 4.4, thickness_mm=0.035) < synthesize_width(50.0, 1.6, 4.4)


def test_thickness_synthesis_round_trips() -> None:
    width = synthesize_width(50.0, 1.6, 4.4, thickness_mm=0.035)
    recovered = analyze(width, 1.6, 4.4, thickness_mm=0.035)

    assert recovered.z0_ohm == pytest.approx(50.0, rel=1e-7)
    assert recovered.thickness_mm == 0.035


def test_dispersion_raises_effective_permittivity() -> None:
    static = analyze(3.0, 1.6, 4.4, thickness_mm=0.035)
    high = analyze(3.0, 1.6, 4.4, thickness_mm=0.035, frequency_hz=10e9)

    assert high.effective_permittivity > static.effective_permittivity
    assert high.effective_permittivity < 4.4
    assert high.eps_eff_static == pytest.approx(static.effective_permittivity)


def test_dispersion_matches_reference_at_ten_ghz() -> None:
    # scikit-rf (Hammerstad-Jensen + Kirschning-Jansen, t=35 um) gives
    # Z0 about 52.89 ohm and eps_eff about 3.61 for this cross-section.
    result = analyze(3.0, 1.6, 4.4, thickness_mm=0.035, frequency_hz=10e9)

    assert 52.0 < result.z0_ohm < 54.0
    assert 3.55 < result.effective_permittivity < 3.70


def test_synthesis_at_frequency_round_trips() -> None:
    width = synthesize_width(50.0, 1.6, 4.4, thickness_mm=0.035, frequency_hz=10e9)
    recovered = analyze(width, 1.6, 4.4, thickness_mm=0.035, frequency_hz=10e9)

    assert recovered.z0_ohm == pytest.approx(50.0, rel=1e-7)


def test_zero_frequency_is_static() -> None:
    result = analyze(3.0, 1.6, 4.4, thickness_mm=0.035, frequency_hz=0.0)

    assert result.z0_ohm == pytest.approx(result.z0_static_ohm)
    assert result.effective_permittivity == pytest.approx(result.eps_eff_static)


def test_thickness_must_be_smaller_than_the_substrate() -> None:
    with pytest.raises(ValueError, match="smaller than height_mm"):
        analyze(3.0, 1.6, 4.4, thickness_mm=1.6)


@pytest.mark.parametrize("value", [-1.0, math.nan])
def test_negative_or_nan_thickness_is_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        analyze(3.0, 1.6, 4.4, thickness_mm=value)
