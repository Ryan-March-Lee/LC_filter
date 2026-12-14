"""Closed-form microstrip line analysis and synthesis.

The quasi-static model is the Hammerstad-Jensen formulation (1980). Finite
copper thickness uses Hammerstad's normalised-width correction, and the
frequency dependence uses the Kirschning-Jansen (1984) dispersion equations.
The coupled-line spacing model in ``coupled.py`` still assumes zero thickness.

All lengths are millimetres; frequencies are hertz. Keeping every length in
the same unit makes the ratio-based formulas unit-agnostic and matches the
public ``layout.json`` format.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

#: Impedance of free space in ohms.
ETA0 = 376.730313668
#: Speed of light in millimetres per second.
C_MM_PER_S = 299_792_458_000.0


@dataclass(frozen=True)
class MicrostripAnalysis:
    """Quasi-static and frequency-dependent properties of a cross-section."""

    width_mm: float
    height_mm: float
    relative_permittivity: float
    z0_ohm: float
    effective_permittivity: float
    thickness_mm: float = 0.0
    frequency_hz: float = 0.0
    z0_static_ohm: float | None = None
    eps_eff_static: float | None = None


def _require_positive(name: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number, got {value!r}")


def _validate_thickness(thickness_mm: float, height_mm: float) -> None:
    if not math.isfinite(thickness_mm) or thickness_mm < 0:
        raise ValueError(f"thickness_mm must be a finite non-negative number, got {thickness_mm!r}")
    if thickness_mm >= height_mm:
        raise ValueError("thickness_mm must be smaller than height_mm")


def _effective_width_ratio(
    width_mm: float, height_mm: float, er: float, thickness_mm: float
) -> float:
    """Return W/h widened by Hammerstad's finite-thickness correction."""

    u = width_mm / height_mm
    if thickness_mm <= 0.0:
        return u
    t_h = thickness_mm / height_mm
    delta_u_1 = (t_h / math.pi) * math.log(
        1.0 + 4.0 * math.e * math.tanh(math.sqrt(6.517 * u)) ** 2 / t_h
    )
    delta_u_r = 0.5 * delta_u_1 * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0)))
    return u + delta_u_r


def _static_parameters(
    width_mm: float, height_mm: float, er: float, thickness_mm: float
) -> tuple[float, float]:
    """Return ``(Z0, eps_eff)`` before dispersion."""

    u = _effective_width_ratio(width_mm, height_mm, er, thickness_mm)
    if u <= 1.0:
        narrow = (1.0 + 12.0 / u) ** -0.5 + 0.04 * (1.0 - u) ** 2
        eps_eff = (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * narrow
    else:
        eps_eff = (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 12.0 / u) ** -0.5

    shape = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    z0 = (ETA0 / (2.0 * math.pi)) * math.log(
        shape / u + math.sqrt(1.0 + (2.0 / u) ** 2)
    )
    return z0 / math.sqrt(eps_eff), eps_eff


def _dispersion(
    width_mm: float,
    height_mm: float,
    er: float,
    frequency_hz: float,
    z0_0: float,
    eps_0: float,
) -> tuple[float, float]:
    """Return ``(Z0(f), eps_eff(f))`` from the Kirschning-Jansen equations."""

    u = width_mm / height_mm
    f_n = frequency_hz * height_mm / 1e9  # GHz * mm

    p_1 = (
        0.27488
        + u * (0.6315 + 0.525 / (1.0 + 0.0157 * f_n) ** 20.0)
        - 0.065683 * math.exp(-8.7513 * u)
    )
    p_2 = 0.33622 * (1.0 - math.exp(-0.03442 * er))
    p_3 = 0.0363 * math.exp(-4.6 * u) * (1.0 - math.exp(-((f_n / 38.7) ** 4.97)))
    p_4 = 1.0 + 2.751 * (1.0 - math.exp(-((er / 15.916) ** 8.0)))
    p = p_1 * p_2 * ((p_3 * p_4 + 0.1844) * f_n) ** 1.5763
    eps_f = er - (er - eps_0) / (1.0 + p)

    r_1 = 0.03891 * er**1.4
    r_2 = 0.267 * u**7.0
    r_3 = 4.766 * math.exp(-3.228 * u**0.641)
    r_4 = 0.016 + (0.0514 * er) ** 4.524
    r_5 = (f_n / 28.843) ** 12.0
    r_6 = 22.2 * u**1.92
    r_7 = 1.206 - 0.3144 * math.exp(-r_1) * (1.0 - math.exp(-r_2))
    r_8 = 1.0 + 1.275 * (
        1.0 - math.exp(-0.004625 * r_3 * er**1.674 * (f_n / 18.365) ** 2.745)
    )
    r_9 = (
        5.086
        * r_4
        * (r_5 / (0.3838 + 0.386 * r_4))
        * (math.exp(-r_6) / (1.0 + 1.2992 * r_5))
        * ((er - 1.0) ** 6.0 / (1.0 + 10.0 * (er - 1.0) ** 6.0))
    )
    r_10 = 0.00044 * er**2.136 + 0.0184
    r_11 = (f_n / 19.47) ** 6.0 / (1.0 + 0.0962 * (f_n / 19.47) ** 6.0)
    r_12 = 1.0 / (1.0 + 0.00245 * u * u)
    r_13 = 0.9408 * eps_f**r_8 - 0.9603
    r_14 = (0.9408 - r_9) * eps_0**r_8 - 0.9603
    r_15 = 0.707 * r_10 * (f_n / 12.3) ** 1.097
    r_16 = 1.0 + 0.0503 * er * er * r_11 * (1.0 - math.exp(-((u / 15.0) ** 6.0)))
    r_17 = r_7 * (
        1.0 - 1.1241 * (r_12 / r_16) * math.exp(-0.026 * f_n**1.15656 - r_15)
    )
    if r_14 <= 0.0 or r_13 <= 0.0:
        return z0_0, eps_f
    return z0_0 * (r_13 / r_14) ** r_17, eps_f


def effective_permittivity(
    width_mm: float, height_mm: float, er: float, *, thickness_mm: float = 0.0
) -> float:
    """Return the quasi-static effective permittivity of a microstrip."""

    _require_positive("width_mm", width_mm)
    _require_positive("height_mm", height_mm)
    _require_positive("er", er)
    _validate_thickness(thickness_mm, height_mm)
    return _static_parameters(width_mm, height_mm, er, thickness_mm)[1]


def characteristic_impedance(
    width_mm: float, height_mm: float, er: float, *, thickness_mm: float = 0.0
) -> float:
    """Return the quasi-static characteristic impedance in ohms."""

    _require_positive("width_mm", width_mm)
    _require_positive("height_mm", height_mm)
    _require_positive("er", er)
    _validate_thickness(thickness_mm, height_mm)
    return _static_parameters(width_mm, height_mm, er, thickness_mm)[0]


def analyze(
    width_mm: float,
    height_mm: float,
    er: float,
    *,
    thickness_mm: float = 0.0,
    frequency_hz: float = 0.0,
) -> MicrostripAnalysis:
    """Return impedance and effective permittivity at the requested frequency.

    A zero frequency returns the quasi-static result; a positive frequency
    applies the Kirschning-Jansen dispersion correction.
    """

    _require_positive("width_mm", width_mm)
    _require_positive("height_mm", height_mm)
    _require_positive("er", er)
    _validate_thickness(thickness_mm, height_mm)
    if not math.isfinite(frequency_hz) or frequency_hz < 0.0:
        raise ValueError(f"frequency_hz must be a finite non-negative number, got {frequency_hz!r}")

    z0_0, eps_0 = _static_parameters(width_mm, height_mm, er, thickness_mm)
    if frequency_hz > 0.0:
        z0, eps = _dispersion(width_mm, height_mm, er, frequency_hz, z0_0, eps_0)
    else:
        z0, eps = z0_0, eps_0

    return MicrostripAnalysis(
        width_mm=width_mm,
        height_mm=height_mm,
        relative_permittivity=er,
        z0_ohm=z0,
        effective_permittivity=eps,
        thickness_mm=thickness_mm,
        frequency_hz=frequency_hz,
        z0_static_ohm=z0_0,
        eps_eff_static=eps_0,
    )


def synthesize_width(
    z0_ohm: float,
    height_mm: float,
    er: float,
    *,
    thickness_mm: float = 0.0,
    frequency_hz: float = 0.0,
    relative_tolerance: float = 1e-9,
    max_iterations: int = 300,
) -> float:
    """Return the width in millimetres that yields ``z0_ohm``.

    A positive ``frequency_hz`` solves against the dispersive impedance; zero
    solves against the quasi-static value. The impedance decreases monotonically
    with width, so a bracketed bisection is used and analysis and synthesis
    always agree.
    """

    _require_positive("z0_ohm", z0_ohm)
    _require_positive("height_mm", height_mm)
    _require_positive("er", er)
    _validate_thickness(thickness_mm, height_mm)
    if not math.isfinite(frequency_hz) or frequency_hz < 0.0:
        raise ValueError(f"frequency_hz must be a finite non-negative number, got {frequency_hz!r}")
    if not 0.0 < relative_tolerance < 1.0:
        raise ValueError("relative_tolerance must be between 0 and 1")

    def impedance(width_mm: float) -> float:
        return analyze(
            width_mm,
            height_mm,
            er,
            thickness_mm=thickness_mm,
            frequency_hz=frequency_hz,
        ).z0_ohm

    lo = height_mm * 1e-6
    hi = height_mm
    while impedance(hi) > z0_ohm:
        hi *= 2.0
        if hi > height_mm * 1e12:
            raise ValueError(f"could not bracket z0_ohm={z0_ohm!r}: impedance too low")
    while impedance(lo) < z0_ohm:
        lo *= 0.5
        if lo < height_mm * 1e-12:
            raise ValueError(f"could not bracket z0_ohm={z0_ohm!r}: impedance too high")

    target = relative_tolerance * z0_ohm
    for _ in range(max_iterations):
        mid = 0.5 * (lo + hi)
        if abs(impedance(mid) - z0_ohm) <= target:
            return mid
        if impedance(mid) > z0_ohm:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-12 * height_mm:
            break
    return 0.5 * (lo + hi)


def guided_wavelength_mm(frequency_hz: float, eps_eff: float) -> float:
    """Return the guided wavelength in millimetres."""

    _require_positive("frequency_hz", frequency_hz)
    _require_positive("eps_eff", eps_eff)
    return C_MM_PER_S / (frequency_hz * math.sqrt(eps_eff))


def _phase_constant_rad_per_mm(frequency_hz: float, eps_eff: float) -> float:
    _require_positive("frequency_hz", frequency_hz)
    _require_positive("eps_eff", eps_eff)
    return 2.0 * math.pi * frequency_hz * math.sqrt(eps_eff) / C_MM_PER_S


def electrical_length_deg_to_mm(
    length_deg: float, frequency_hz: float, eps_eff: float
) -> float:
    """Convert an electrical length in degrees to a physical length in mm."""

    beta = _phase_constant_rad_per_mm(frequency_hz, eps_eff)
    return math.radians(length_deg) / beta


def physical_length_mm_to_deg(
    length_mm: float, frequency_hz: float, eps_eff: float
) -> float:
    """Convert a physical length in mm to an electrical length in degrees."""

    beta = _phase_constant_rad_per_mm(frequency_hz, eps_eff)
    return math.degrees(beta * length_mm)


def open_end_extension_mm(
    width_mm: float, height_mm: float, er: float, *, thickness_mm: float = 0.0
) -> float:
    """Return the open-end length extension (Hammerstad) in millimetres.

    An open-circuited microstrip behaves as a slightly longer line; subtract
    this extension from the physical length when laying out a stub or a
    resonator, or leave it as a deliberate tuning margin.
    """

    _require_positive("width_mm", width_mm)
    _require_positive("height_mm", height_mm)
    _require_positive("er", er)
    _validate_thickness(thickness_mm, height_mm)

    eps_eff = effective_permittivity(width_mm, height_mm, er, thickness_mm=thickness_mm)
    u = _effective_width_ratio(width_mm, height_mm, er, thickness_mm)
    extension_over_height = (
        0.412
        * (eps_eff + 0.3)
        * (u + 0.264)
        / ((eps_eff - 0.258) * (u + 0.8))
    )
    return extension_over_height * height_mm
