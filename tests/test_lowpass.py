"""Tests for stepped-impedance low-pass synthesis."""

from __future__ import annotations

import pytest

from lc_filter.synth.lowpass import synthesize_stepped_lowpass
from lc_filter.synth.microstrip import synthesize_width


def _default_design():
    return synthesize_stepped_lowpass(cutoff_hz=2e9, er=4.4, height_mm=0.8)


def test_third_order_has_feed_series_shunt_series_feed() -> None:
    design = _default_design()

    assert [section.kind for section in design.sections] == [
        "feed",
        "series",
        "shunt",
        "series",
        "feed",
    ]


def test_section_impedances_follow_the_requested_rails() -> None:
    design = _default_design()

    assert design.sections[1].z0_ohm == 100.0
    assert design.sections[2].z0_ohm == 25.0
    assert design.sections[3].z0_ohm == 100.0
    assert design.sections[0].z0_ohm == design.sections[4].z0_ohm == 50.0


def test_widths_match_standalone_synthesis() -> None:
    design = _default_design()

    for section in design.sections:
        expected = synthesize_width(
            section.z0_ohm,
            design.height_mm,
            design.er,
            thickness_mm=design.thickness_mm,
            frequency_hz=design.cutoff_hz,
        )
        assert section.width_mm == pytest.approx(expected, rel=1e-9)


def test_all_sections_have_positive_length() -> None:
    design = _default_design()

    assert all(section.length_mm > 0.0 for section in design.sections)
    assert design.total_length_mm > 0.0


def test_default_section_angles_stay_small() -> None:
    design = _default_design()

    assert 0.0 < design.max_section_angle_deg < 40.0


def test_fifth_order_has_seven_sections() -> None:
    design = synthesize_stepped_lowpass(cutoff_hz=2e9, er=4.4, height_mm=0.8, order=5)

    assert len(design.sections) == 7
    assert [section.kind for section in design.sections] == [
        "feed",
        "series",
        "shunt",
        "series",
        "shunt",
        "series",
        "feed",
    ]


def test_impedance_ordering_is_enforced() -> None:
    with pytest.raises(ValueError, match="z_low_ohm < z0_ohm < z_high_ohm"):
        synthesize_stepped_lowpass(
            cutoff_hz=2e9, er=4.4, height_mm=0.8, z_high_ohm=40.0
        )


def test_large_section_angle_is_rejected() -> None:
    with pytest.raises(ValueError, match="above 20"):
        synthesize_stepped_lowpass(
            cutoff_hz=2e9, er=4.4, height_mm=0.8, max_angle_deg=20.0
        )


def test_unrealisable_width_is_rejected() -> None:
    with pytest.raises(ValueError, match="outside"):
        synthesize_stepped_lowpass(
            cutoff_hz=2e9, er=4.4, height_mm=0.8, min_width_mm=0.5
        )


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_non_positive_inputs_are_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        synthesize_stepped_lowpass(cutoff_hz=value, er=4.4, height_mm=0.8)


def test_thickness_is_threaded_through_the_lowpass() -> None:
    plain = synthesize_stepped_lowpass(cutoff_hz=2e9, er=4.4, height_mm=0.8)
    thick = synthesize_stepped_lowpass(
        cutoff_hz=2e9, er=4.4, height_mm=0.8, thickness_mm=0.035
    )

    assert thick.thickness_mm == 0.035
    # A finite copper thickness widens the effective line, so the required
    # width for the same impedance is smaller. The length barely moves: the
    # narrower physical line lowers its permittivity, offsetting the thickness.
    assert thick.sections[1].width_mm < plain.sections[1].width_mm
    assert thick.sections[1].length_mm == pytest.approx(
        plain.sections[1].length_mm, rel=0.01
    )
