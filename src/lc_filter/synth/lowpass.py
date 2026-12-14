"""Synthesise a stepped-impedance low-pass filter from a prototype.

The flow is the classic textbook one:

1. Compute the low-pass prototype element values ``g``.
2. Turn each series inductor into a high-impedance line whose reactance at the
   cutoff equals ``omega_c * L``; turn each shunt capacitor into a low-impedance
   line whose susceptance equals ``omega_c * C``.
3. Convert the electrical length of every section into a physical length with
   the section's own effective permittivity.

Only the first-order (small-angle) equivalence is used, so the transition
band and the exact cutoff should be confirmed by an EM simulation before
fabrication.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from .microstrip import (
    C_MM_PER_S,
    analyze,
    electrical_length_deg_to_mm,
    synthesize_width,
)
from .prototype import chebyshev_g_values


@dataclass(frozen=True)
class LowpassSection:
    """One transverse-uniform section of the stepped line."""

    kind: str  # "feed", "series" or "shunt"
    z0_ohm: float
    width_mm: float
    length_mm: float
    electrical_length_deg: float
    element_value: float  # henries for series, farads for shunt, 0 for feed


@dataclass(frozen=True)
class SteppedLowpassDesign:
    """A synthesised stepped-impedance low-pass filter."""

    cutoff_hz: float
    order: int
    ripple_db: float
    z0_ohm: float
    er: float
    height_mm: float
    z_high_ohm: float
    z_low_ohm: float
    thickness_mm: float
    g_values: tuple[float, ...]
    sections: tuple[LowpassSection, ...]

    @property
    def total_length_mm(self) -> float:
        return sum(section.length_mm for section in self.sections)

    @property
    def max_width_mm(self) -> float:
        return max(section.width_mm for section in self.sections)

    @property
    def max_section_angle_deg(self) -> float:
        return max(
            section.electrical_length_deg
            for section in self.sections
            if section.kind != "feed"
        )


def _feed_section(z0_ohm: float, height_mm: float, er: float, thickness_mm: float,
                  length_mm: float, cutoff_hz: float) -> LowpassSection:
    width_mm = synthesize_width(
        z0_ohm, height_mm, er, thickness_mm=thickness_mm, frequency_hz=cutoff_hz
    )
    eps_eff = analyze(
        width_mm, height_mm, er, thickness_mm=thickness_mm, frequency_hz=cutoff_hz
    ).effective_permittivity
    angle_deg = _length_to_degrees(length_mm, cutoff_hz, eps_eff)
    return LowpassSection("feed", z0_ohm, width_mm, length_mm, angle_deg, 0.0)


def _length_to_degrees(length_mm: float, frequency_hz: float, eps_eff: float) -> float:
    beta = 2.0 * math.pi * frequency_hz * math.sqrt(eps_eff) / C_MM_PER_S
    return math.degrees(beta * length_mm)


def synthesize_stepped_lowpass(
    *,
    cutoff_hz: float,
    er: float,
    height_mm: float,
    order: int = 3,
    ripple_db: float = 0.1,
    z0_ohm: float = 50.0,
    z_high_ohm: float = 100.0,
    z_low_ohm: float = 25.0,
    feed_length_mm: float = 5.0,
    thickness_mm: float = 0.0,
    min_width_mm: float = 0.1,
    max_width_mm: float = 10.0,
    max_angle_deg: float = 60.0,
) -> SteppedLowpassDesign:
    """Return a stepped-impedance low-pass design.

    ``z_high_ohm`` realises the series inductors and ``z_low_ohm`` the shunt
    capacitors. Wider spacing between the two impedances makes the lines
    shorter, but pushes the widths toward the process limits.
    """

    for name, value in (
        ("cutoff_hz", cutoff_hz),
        ("er", er),
        ("height_mm", height_mm),
        ("z0_ohm", z0_ohm),
        ("z_high_ohm", z_high_ohm),
        ("z_low_ohm", z_low_ohm),
        ("feed_length_mm", feed_length_mm),
        ("min_width_mm", min_width_mm),
        ("max_width_mm", max_width_mm),
        ("max_angle_deg", max_angle_deg),
    ):
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"{name} must be a finite positive number, got {value!r}")
    if not math.isfinite(thickness_mm) or thickness_mm < 0.0:
        raise ValueError(f"thickness_mm must be a finite non-negative number, got {thickness_mm!r}")
    if thickness_mm >= height_mm:
        raise ValueError("thickness_mm must be smaller than height_mm")
    if not z_low_ohm < z0_ohm < z_high_ohm:
        raise ValueError("impedances must satisfy z_low_ohm < z0_ohm < z_high_ohm")

    g = chebyshev_g_values(order, ripple_db)
    omega = 2.0 * math.pi * cutoff_hz

    sections: list[LowpassSection] = [
        _feed_section(z0_ohm, height_mm, er, thickness_mm, feed_length_mm, cutoff_hz)
    ]

    for k in range(1, order + 1):
        if k % 2 == 1:
            # Series inductor L = g_k * Z0 / omega_c, approximated by a high-Z line.
            element = g[k] * z0_ohm / omega
            reactance = omega * element
            angle = math.atan(reactance / z_high_ohm)
            z_section = z_high_ohm
            kind = "series"
        else:
            # Shunt capacitor C = g_k / (Z0 * omega_c), approximated by a low-Z line.
            element = g[k] / (z0_ohm * omega)
            susceptance = omega * element
            angle = math.atan(susceptance * z_low_ohm)
            z_section = z_low_ohm
            kind = "shunt"

        width_mm = synthesize_width(
            z_section, height_mm, er, thickness_mm=thickness_mm, frequency_hz=cutoff_hz
        )
        eps_eff = analyze(
            width_mm, height_mm, er, thickness_mm=thickness_mm, frequency_hz=cutoff_hz
        ).effective_permittivity
        length_mm = electrical_length_deg_to_mm(math.degrees(angle), cutoff_hz, eps_eff)

        if not min_width_mm <= width_mm <= max_width_mm:
            raise ValueError(
                f"section {k} needs width {width_mm:.4f} mm, outside "
                f"[{min_width_mm}, {max_width_mm}] mm; adjust z_high_ohm/z_low_ohm"
            )
        if math.degrees(angle) > max_angle_deg:
            raise ValueError(
                f"section {k} needs {math.degrees(angle):.1f} deg, above "
                f"{max_angle_deg} deg; widen the impedance ratio or lower the order"
            )

        sections.append(
            LowpassSection(kind, z_section, width_mm, length_mm,
                           math.degrees(angle), element)
        )

    sections.append(_feed_section(z0_ohm, height_mm, er, thickness_mm, feed_length_mm, cutoff_hz))

    return SteppedLowpassDesign(
        cutoff_hz=cutoff_hz,
        order=order,
        ripple_db=ripple_db,
        z0_ohm=z0_ohm,
        er=er,
        height_mm=height_mm,
        z_high_ohm=z_high_ohm,
        z_low_ohm=z_low_ohm,
        thickness_mm=thickness_mm,
        g_values=tuple(g),
        sections=tuple(sections),
    )
