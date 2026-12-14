"""Parallel-coupled half-wave band-pass filter synthesis (Cohn's equations).

A filter of order ``n`` uses ``n + 1`` coupled sections, each one quarter of a
guided wavelength long at the centre frequency. Two adjacent quarter-wave
sections join into one half-wave resonator, which is why the physical layout is
a diagonal staircase.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from .coupled import CoupledGeometry, synthesize_coupled
from .microstrip import (
    C_MM_PER_S,
    open_end_extension_mm,
    synthesize_width,
)
from .prototype import chebyshev_g_values


@dataclass(frozen=True)
class CoupledSection:
    """One coupled-line inverter section."""

    index: int
    j_over_z0: float
    z0e_ohm: float
    z0o_ohm: float
    width_mm: float
    spacing_mm: float
    length_mm: float
    electrical_length_deg: float
    eps_eff_even: float
    eps_eff_odd: float


@dataclass(frozen=True)
class ParallelCoupledBandpassDesign:
    """A synthesised parallel-coupled band-pass filter."""

    center_hz: float
    bandwidth_fraction: float
    order: int
    ripple_db: float
    z0_ohm: float
    er: float
    height_mm: float
    thickness_mm: float
    feed_length_mm: float
    g_values: tuple[float, ...]
    sections: tuple[CoupledSection, ...]

    @property
    def total_length_mm(self) -> float:
        return sum(section.length_mm for section in self.sections)

    @property
    def max_width_mm(self) -> float:
        return max(section.width_mm for section in self.sections)

    @property
    def min_spacing_mm(self) -> float:
        return min(section.spacing_mm for section in self.sections)

    @property
    def max_spacing_mm(self) -> float:
        return max(section.spacing_mm for section in self.sections)

    @property
    def total_staircase_height_mm(self) -> float:
        return sum(section.width_mm + section.spacing_mm for section in self.sections)


def j_inverters(g_values: list[float], bandwidth_fraction: float) -> list[float]:
    """Return ``J/Z0`` for each of the ``n + 1`` coupled sections."""

    if bandwidth_fraction <= 0.0:
        raise ValueError("bandwidth_fraction must be positive")
    order = len(g_values) - 2
    if order < 1:
        raise ValueError("the prototype must contain at least one section")

    values = [math.sqrt(math.pi * bandwidth_fraction / (2.0 * g_values[0] * g_values[1]))]
    for k in range(1, order):
        values.append(
            (math.pi * bandwidth_fraction / 2.0)
            / math.sqrt(g_values[k] * g_values[k + 1])
        )
    values.append(
        math.sqrt(math.pi * bandwidth_fraction / (2.0 * g_values[order] * g_values[order + 1]))
    )
    return values


def synthesize_parallel_coupled_bandpass(
    *,
    center_hz: float,
    bandwidth_fraction: float,
    er: float,
    height_mm: float,
    order: int = 3,
    ripple_db: float = 0.1,
    z0_ohm: float = 50.0,
    feed_length_mm: float = 5.0,
    thickness_mm: float = 0.0,
    min_spacing_mm: float | None = 0.1,
    max_spacing_mm: float | None = 5.0,
    min_width_mm: float | None = 0.1,
    max_width_mm: float | None = 10.0,
    open_end_correction: bool = True,
) -> ParallelCoupledBandpassDesign:
    """Return a parallel-coupled band-pass design.

    ``bandwidth_fraction`` is the ripple bandwidth divided by the centre
    frequency (for example ``0.1`` for 10 %).

    Both the coupled-line impedances and the section lengths use the full
    Hammerstad-Jensen plus Kirschning-Jansen model: the widths and gaps are
    solved against the dispersive even/odd impedances at ``center_hz``, and
    each quarter-wave section is the geometric mean of its even- and odd-mode
    lengths. Copper thickness enters through Jansen's coupled width correction.
    """

    for name, value in (
        ("center_hz", center_hz),
        ("bandwidth_fraction", bandwidth_fraction),
        ("er", er),
        ("height_mm", height_mm),
        ("z0_ohm", z0_ohm),
        ("feed_length_mm", feed_length_mm),
    ):
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"{name} must be a finite positive number, got {value!r}")
    if not math.isfinite(thickness_mm) or thickness_mm < 0.0:
        raise ValueError(f"thickness_mm must be a finite non-negative number, got {thickness_mm!r}")
    if thickness_mm >= height_mm:
        raise ValueError("thickness_mm must be smaller than height_mm")

    g = chebyshev_g_values(order, ripple_db)
    inverter_values = j_inverters(g, bandwidth_fraction)

    sections: list[CoupledSection] = []
    for index, j_over_z0 in enumerate(inverter_values):
        z0e = z0_ohm * (1.0 + j_over_z0 + j_over_z0**2)
        z0o = z0_ohm * (1.0 - j_over_z0 + j_over_z0**2)

        geometry: CoupledGeometry = synthesize_coupled(
            z0e,
            z0o,
            height_mm,
            er,
            thickness_mm=thickness_mm,
            frequency_hz=center_hz,
            min_spacing_mm=min_spacing_mm,
            max_spacing_mm=max_spacing_mm,
            min_width_mm=min_width_mm,
            max_width_mm=max_width_mm,
        )

        # A quarter-wave section propagates with both modes at once; the
        # geometric mean of the even- and odd-mode lengths is the usual
        # single physical length for a parallel-coupled resonator.
        quarter_even_mm = C_MM_PER_S / (
            4.0 * center_hz * math.sqrt(geometry.eps_eff_even)
        )
        quarter_odd_mm = C_MM_PER_S / (
            4.0 * center_hz * math.sqrt(geometry.eps_eff_odd)
        )
        length_mm = math.sqrt(quarter_even_mm * quarter_odd_mm)
        if open_end_correction:
            length_mm -= open_end_extension_mm(
                geometry.width_mm, height_mm, er, thickness_mm=thickness_mm
            )
        if length_mm <= 0.0:
            raise ValueError("the open-end correction exceeds the quarter-wave length")

        sections.append(
            CoupledSection(
                index=index,
                j_over_z0=j_over_z0,
                z0e_ohm=z0e,
                z0o_ohm=z0o,
                width_mm=geometry.width_mm,
                spacing_mm=geometry.spacing_mm,
                length_mm=length_mm,
                electrical_length_deg=90.0,
                eps_eff_even=geometry.eps_eff_even,
                eps_eff_odd=geometry.eps_eff_odd,
            )
        )

    return ParallelCoupledBandpassDesign(
        center_hz=center_hz,
        bandwidth_fraction=bandwidth_fraction,
        order=order,
        ripple_db=ripple_db,
        z0_ohm=z0_ohm,
        er=er,
        height_mm=height_mm,
        thickness_mm=thickness_mm,
        feed_length_mm=feed_length_mm,
        g_values=tuple(g),
        sections=tuple(sections),
    )


def feed_width_mm(design: ParallelCoupledBandpassDesign) -> float:
    """Return the 50-ohm feed-line width for the design substrate."""

    return synthesize_width(
        design.z0_ohm,
        design.height_mm,
        design.er,
        thickness_mm=design.thickness_mm,
        frequency_hz=design.center_hz,
    )
