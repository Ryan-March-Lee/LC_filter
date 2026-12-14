"""Tests for coupled microstrip analysis and synthesis."""

from __future__ import annotations

import pytest

from lc_filter.synth.coupled import (
    analyze_coupled,
    synthesize_coupled,
)


def test_static_analysis_matches_textbook_example() -> None:
    # Alumina, h = 500 um, er = 10, w = 500 um, s = 250 um. Steer, "Microwave
    # and RF Design II", section 5.6, example 5.6.1 reads from the plots
    # Z0e about 59 ohm, Z0o about 37 ohm, eps_ee about 7.28, eps_eo about 5.82.
    result = analyze_coupled(0.5, 0.25, 0.5, 10.0)

    assert result.z0e_ohm == pytest.approx(59.0, rel=0.02)
    assert result.z0o_ohm == pytest.approx(37.0, rel=0.02)
    assert result.eps_eff_even == pytest.approx(7.28, rel=0.01)
    assert result.eps_eff_odd == pytest.approx(5.82, rel=0.01)


@pytest.mark.parametrize(
    ("z0e", "z0o", "expected_w", "expected_s"),
    [
        # Third-order 0.5 dB, 10 % on 0.508 mm RO4003C (reference table).
        (70.6, 39.2, 0.902, 0.119),
        (56.6, 44.8, 1.097, 0.539),
        # Fifth-order 0.1 dB, 8 % on the same substrate.
        (72.0, 38.9, 0.881, 0.108),
        (55.5, 45.5, 1.102, 0.677),
        (54.1, 46.5, 1.106, 0.927),
    ],
)
def test_synthesis_matches_reference_geometry(
    z0e: float, z0o: float, expected_w: float, expected_s: float
) -> None:
    geometry = synthesize_coupled(z0e, z0o, 0.508, 3.55)

    assert geometry.width_mm == pytest.approx(expected_w, rel=0.03)
    assert geometry.spacing_mm == pytest.approx(expected_s, rel=0.15)


def test_synthesis_round_trips_at_the_centre_frequency() -> None:
    geometry = synthesize_coupled(
        58.3,
        43.8,
        0.8,
        4.4,
        thickness_mm=0.035,
        frequency_hz=2.4e9,
    )

    result = analyze_coupled(
        geometry.width_mm,
        geometry.spacing_mm,
        0.8,
        4.4,
        thickness_mm=0.035,
        frequency_hz=2.4e9,
    )

    assert result.z0e_ohm == pytest.approx(58.3, rel=1e-6)
    assert result.z0o_ohm == pytest.approx(43.8, rel=1e-6)
    assert geometry.eps_eff_even == pytest.approx(result.eps_eff_even)
    assert geometry.eps_eff_odd == pytest.approx(result.eps_eff_odd)


def test_dispersion_raises_effective_permittivity() -> None:
    static = analyze_coupled(1.0, 0.3, 0.8, 4.4, thickness_mm=0.035)
    high = analyze_coupled(
        1.0, 0.3, 0.8, 4.4, thickness_mm=0.035, frequency_hz=10e9
    )

    assert high.eps_eff_even > static.eps_eff_even
    assert high.eps_eff_odd > static.eps_eff_odd
    assert high.eps_eff_even < 4.4
    assert high.eps_eff_odd < 4.4
    assert static.z0e_static_ohm == pytest.approx(static.z0e_ohm)
    assert static.z0o_static_ohm == pytest.approx(static.z0o_ohm)


def test_dispersion_shifts_the_mode_impedances() -> None:
    static = analyze_coupled(1.0, 0.3, 0.8, 4.4, thickness_mm=0.035)
    high = analyze_coupled(
        1.0, 0.3, 0.8, 4.4, thickness_mm=0.035, frequency_hz=10e9
    )

    # The even mode sees more dielectric dispersion, so its impedance rises;
    # the odd mode falls slightly over the same range.
    assert high.z0e_ohm > static.z0e_ohm
    assert high.z0o_ohm < static.z0o_ohm
    assert abs(high.z0e_ohm - static.z0e_ohm) < 3.0


def test_ten_ghz_dispersion_matches_the_golden_values() -> None:
    # Regression lock for the Kirschning-Jansen chain: W/h = 1.25, S/h = 0.375,
    # er = 4.4, h = 0.8 mm, t = 0.035 mm at 10 GHz.
    result = analyze_coupled(
        1.0, 0.3, 0.8, 4.4, thickness_mm=0.035, frequency_hz=10e9
    )

    assert result.z0e_ohm == pytest.approx(79.5116, rel=1e-4)
    assert result.z0o_ohm == pytest.approx(44.5941, rel=1e-4)
    assert result.eps_eff_even == pytest.approx(3.60035, rel=1e-4)
    assert result.eps_eff_odd == pytest.approx(2.88196, rel=1e-4)


def test_thickness_weakens_coupling_and_widens_the_gap() -> None:
    plain = synthesize_coupled(77.1, 38.1, 0.8, 4.4)
    thick = synthesize_coupled(77.1, 38.1, 0.8, 4.4, thickness_mm=0.035)

    # Finite copper thickness acts like a wider strip and lowers the coupling,
    # so the same even/odd impedances need a larger gap.
    assert thick.spacing_mm > plain.spacing_mm
    assert thick.thickness_mm == 0.035


def test_spacing_grows_as_coupling_weakens() -> None:
    tight = synthesize_coupled(60.0, 40.0, 0.8, 4.4)
    medium = synthesize_coupled(55.0, 45.0, 0.8, 4.4)
    weak = synthesize_coupled(51.0, 49.0, 0.8, 4.4)

    assert tight.spacing_mm < medium.spacing_mm < weak.spacing_mm


def test_width_shrinks_as_impedance_rises() -> None:
    low = synthesize_coupled(55.0, 45.0, 0.8, 4.4)
    high = synthesize_coupled(70.0, 30.0, 0.8, 4.4)

    assert low.width_mm > high.width_mm


def test_minimum_spacing_is_enforced() -> None:
    with pytest.raises(ValueError, match="below the minimum"):
        synthesize_coupled(70.6, 39.2, 0.508, 3.55, min_spacing_mm=0.5)


def test_even_impedance_must_exceed_odd() -> None:
    with pytest.raises(ValueError, match="z0e_ohm must be greater"):
        synthesize_coupled(40.0, 60.0, 0.8, 4.4)


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_non_positive_inputs_are_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        synthesize_coupled(value, 40.0, 0.8, 4.4)


def test_thickness_must_be_smaller_than_the_substrate() -> None:
    with pytest.raises(ValueError, match="smaller than height_mm"):
        analyze_coupled(1.0, 0.3, 0.8, 4.4, thickness_mm=0.8)


@pytest.mark.parametrize("value", [-1.0, float("nan")])
def test_negative_or_nan_thickness_is_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        analyze_coupled(1.0, 0.3, 0.8, 4.4, thickness_mm=value)


@pytest.mark.parametrize("value", [-1.0, float("nan")])
def test_negative_or_nan_frequency_is_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        analyze_coupled(1.0, 0.3, 0.8, 4.4, frequency_hz=value)
