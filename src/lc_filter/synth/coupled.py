"""Coupled microstrip analysis and synthesis.

The quasi-static even/odd-mode model is the Hammerstad-Jensen (1980) coupled
microstrip formulation. Finite copper thickness uses Jansen's (1978) coupled
strip-width correction, and frequency dependence uses the Kirschning-Jansen
(1984) dispersion equations for the even and odd modes. Synthesis inverts the
forward model with a damped two-variable Newton iteration, so a synthesised
geometry always analyses back to the requested impedances.

All lengths are millimetres and frequencies are hertz. The single-line
reference values are re-used from :mod:`lc_filter.synth.microstrip`; the
auxiliary single line in the coupled equations is deliberately zero-thickness,
matching the derivation of the published equations.

References
----------
E. Hammerstad and O. Jensen, "Accurate Models for Microstrip Computer-Aided
Design", IEEE MTT-S Int. Microwave Symp. Dig., 1980.

R. H. Jansen, "High-Speed Computation of Single and Coupled Microstrip
Parameters Including Dispersion, High-Order Modes, Loss and Finite Strip
Thickness", IEEE Trans. MTT, vol. 26, no. 2, pp. 75-82, Feb. 1978.

M. Kirschning and R. H. Jansen, "Accurate Wide-Range Design Equations for the
Frequency-Dependent Characteristic of Parallel Coupled Microstrip Lines",
IEEE Trans. MTT, vol. 32, no. 1, pp. 83-90, Jan. 1984.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from .microstrip import ETA0, analyze


@dataclass(frozen=True)
class CoupledAnalysis:
    """Even/odd-mode properties of a symmetric edge-coupled pair."""

    width_mm: float
    spacing_mm: float
    height_mm: float
    er: float
    thickness_mm: float
    frequency_hz: float
    z0e_ohm: float
    z0o_ohm: float
    eps_eff_even: float
    eps_eff_odd: float
    z0e_static_ohm: float
    z0o_static_ohm: float
    eps_eff_even_static: float
    eps_eff_odd_static: float


@dataclass(frozen=True)
class CoupledGeometry:
    """A symmetric edge-coupled pair, as returned by synthesis."""

    z0e_ohm: float
    z0o_ohm: float
    width_mm: float
    spacing_mm: float
    height_mm: float
    er: float
    thickness_mm: float = 0.0
    frequency_hz: float = 0.0
    eps_eff_even: float = 0.0
    eps_eff_odd: float = 0.0
    z0e_static_ohm: float = 0.0
    z0o_static_ohm: float = 0.0


def _positive(name: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be a finite positive number, got {value!r}")


def _wheeler_width_ratio(z0_ohm: float, er: float) -> float:
    """Return W/h for a single microstrip line (Wheeler synthesis)."""

    a = math.exp(z0_ohm * math.sqrt(er + 1.0) / 42.4) - 1.0
    return (
        8.0
        * math.sqrt(a * ((7.0 + 4.0 / er) / 11.0) + ((1.0 + 1.0 / er) / 0.81))
        / a
    )


def _delta_u_thickness_coupled(u: float, t_h: float) -> float:
    """Return Jansen's normalised thickness widening of one strip.

    This is the single-line widening used by the coupled model, kept separate
    from Hammerstad's form in :mod:`microstrip` so the coupled equations stay
    self-consistent with their source.
    """

    if t_h <= 0.0:
        return 0.0
    inner = 2.0 + (4.0 * math.pi * u - 2.0) / (
        1.0 + math.exp(-100.0 * (u - 1.0 / (2.0 * math.pi)))
    )
    return (1.25 * t_h / math.pi) * (1.0 + math.log(inner / t_h))


def _filling_factor_even(u: float, g: float, er: float) -> float:
    v = u * (20.0 + g * g) / (10.0 + g * g) + g * math.exp(-g)
    v2 = v * v
    v3 = v2 * v
    v4 = v2 * v2
    a_e = (
        1.0
        + math.log((v4 + v2 / 2704.0) / (v4 + 0.432)) / 49.0
        + math.log(1.0 + v3 / 5929.741) / 18.7
    )
    b_e = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    return (1.0 + 10.0 / v) ** (-a_e * b_e)


def _filling_factor_odd(u: float, g: float, er: float) -> float:
    b_odd = 0.747 * er / (0.15 + er)
    c_odd = b_odd - (b_odd - 0.207) * math.exp(-0.414 * u)
    d_odd = 0.593 + 0.694 * math.exp(-0.562 * u)
    return math.exp(-c_odd * g**d_odd)


def _delta_q_thickness(u: float, t_h: float) -> float:
    """Return the Hammerstad-Jensen filling-factor thickness correction."""

    if t_h <= 0.0:
        return 0.0
    return (2.0 * math.log(2.0) / math.pi) * (t_h / math.sqrt(u))


def _static_coupled(
    width_mm: float, spacing_mm: float, height_mm: float, er: float, thickness_mm: float
) -> tuple[float, float, float, float, float, float]:
    """Return ``(z0e0, z0o0, eps_e0, eps_o0, z0_single, eps_single)``."""

    u = width_mm / height_mm
    g = spacing_mm / height_mm
    t_h = thickness_mm / height_mm

    # Zero-thickness single line of the same width: the coupled equations are
    # derived relative to this reference.
    single = analyze(width_mm, height_mm, er, thickness_mm=0.0)
    z0_single = single.z0_ohm
    eps_single = single.effective_permittivity

    if t_h > 0.0:
        delta_u = _delta_u_thickness_coupled(u, t_h)
        delta_t = t_h / (g * er)
        delta_u_e = delta_u * (1.0 - 0.5 * math.exp(-0.69 * delta_u / delta_t))
        delta_u_o = delta_u_e + delta_t
    else:
        delta_u_e = delta_u_o = 0.0

    u_e = u + delta_u_e
    u_o = u + delta_u_o

    q_inf_e = _filling_factor_even(u_e, g, er)
    q_inf_o = _filling_factor_odd(u_o, g, er)
    q_e = q_inf_e - _delta_q_thickness(u_e, t_h)
    q_o = q_inf_o - _delta_q_thickness(u_o, t_h)

    eps_e0 = 0.5 * (er + 1.0) + 0.5 * (er - 1.0) * q_e

    a_o = 0.7287 * (eps_single - 0.5 * (er + 1.0)) * (1.0 - math.exp(-0.179 * u_o))
    eps_o0 = (0.5 * (er + 1.0) + a_o - eps_single) * q_o + eps_single

    if eps_e0 <= 0.0 or eps_o0 <= 0.0:
        raise ValueError("coupled-line effective permittivity is not physical")

    q_1 = 0.8695 * u_e**0.194
    q_2 = 1.0 + 0.7519 * g + 0.189 * g**2.31
    q_3 = (
        0.1975
        + (16.6 + (8.4 / g) ** 6.0) ** -0.387
        + math.log(g**10.0 / (1.0 + (g / 3.4) ** 10.0)) / 241.0
    )
    q_4 = 2.0 * q_1 / (
        q_2 * (math.exp(-g) * u_e**q_3 + (2.0 - math.exp(-g)) * u_e**-q_3)
    )

    denominator_e = 1.0 - math.sqrt(eps_single) * q_4 * z0_single / ETA0
    if denominator_e <= 0.0:
        raise ValueError("even-mode impedance is not physical for this geometry")
    z0e0 = z0_single * math.sqrt(eps_single / eps_e0) / denominator_e

    q_5 = 1.794 + 1.14 * math.log(1.0 + 0.638 / (g + 0.517 * g**2.43))
    q_6 = (
        0.2305
        + math.log(g**10.0 / (1.0 + (g / 5.8) ** 10.0)) / 281.3
        + math.log(1.0 + 0.598 * g**1.154) / 5.1
    )
    q_7 = (10.0 + 190.0 * g * g) / (1.0 + 82.3 * g**3.0)
    q_8 = math.exp(-6.5 - 0.95 * math.log(g) - (g / 0.15) ** 5.0)
    q_9 = math.log(q_7) * (q_8 + 1.0 / 16.5)
    q_10 = (q_2 * q_4 - q_5 * math.exp(math.log(u_o) * q_6 * u_o**-q_9)) / q_2

    denominator_o = 1.0 - math.sqrt(eps_single) * q_10 * z0_single / ETA0
    if denominator_o <= 0.0:
        raise ValueError("odd-mode impedance is not physical for this geometry")
    z0o0 = z0_single * math.sqrt(eps_single / eps_o0) / denominator_o

    return z0e0, z0o0, eps_e0, eps_o0, z0_single, eps_single


def _dispersion(
    u: float,
    g: float,
    er: float,
    f_n: float,
    eps_e0: float,
    eps_o0: float,
    z0e0: float,
    z0o0: float,
    z0_single_f: float,
    eps_single_f: float,
    eps_single_0: float,
) -> tuple[float, float, float, float]:
    """Return ``(z0e, z0o, eps_e, eps_o)`` at normalised frequency ``f_n``."""

    p_1 = (
        0.27488
        + u * (0.6315 + 0.525 / (1.0 + 0.0157 * f_n) ** 20.0)
        - 0.065683 * math.exp(-8.7513 * u)
    )
    p_2 = 0.33622 * (1.0 - math.exp(-0.03442 * er))
    p_3 = 0.0363 * math.exp(-4.6 * u) * (1.0 - math.exp(-((f_n / 38.7) ** 4.97)))
    p_4 = 1.0 + 2.751 * (1.0 - math.exp(-((er / 15.916) ** 8.0)))

    # Even-mode effective permittivity.
    p_5 = 0.334 * math.exp(-3.3 * (er / 15.0) ** 3.0) + 0.746
    p_6 = p_5 * math.exp(-((f_n / 18.0) ** 0.368))
    p_7 = 1.0 + 4.069 * p_6 * g**0.479 * math.exp(
        -1.347 * g**0.595 - 0.17 * g**2.5
    )
    f_e = p_1 * p_2 * ((p_3 * p_4 + 0.1844 * p_7) * f_n) ** 1.5763
    eps_e = er - (er - eps_e0) / (1.0 + f_e)

    # Odd-mode effective permittivity.
    p_8 = 0.7168 * (1.0 + 1.076 / (1.0 + 0.0576 * (er - 1.0)))
    p_9 = p_8 - 0.7913 * (1.0 - math.exp(-((f_n / 20.0) ** 1.424))) * math.atan(
        2.481 * (er / 8.0) ** 0.946
    )
    p_10 = 0.242 * (er - 1.0) ** 0.55
    p_11 = 0.6366 * (math.exp(-0.3401 * f_n) - 1.0) * math.atan(
        1.263 * (u / 3.0) ** 1.629
    )
    p_12 = p_9 + (1.0 - p_9) / (1.0 + 1.183 * u**1.376)
    p_13 = 1.695 * p_10 / (0.414 + 1.605 * p_10)
    p_14 = 0.8928 + 0.1072 * (1.0 - math.exp(-0.42 * (f_n / 20.0) ** 3.215))
    p_15 = abs(
        1.0
        - 0.8928
        * (1.0 + p_11)
        * p_12
        * math.exp(-p_13 * g**1.092)
        / p_14
    )
    f_o = p_1 * p_2 * ((p_3 * p_4 + 0.1844) * f_n * p_15) ** 1.5763
    eps_o = er - (er - eps_o0) / (1.0 + f_o)

    # Even-mode impedance dispersion.
    q_11 = 0.893 * (1.0 - 0.3 / (1.0 + 0.7 * (er - 1.0)))
    q_12 = (
        2.121
        * ((f_n / 20.0) ** 4.91 / (1.0 + q_11 * (f_n / 20.0) ** 4.91))
        * math.exp(-2.87 * g)
        * g**0.902
    )
    q_13 = 1.0 + 0.038 * (er / 8.0) ** 5.1
    q_14 = 1.0 + 1.203 * (er / 15.0) ** 4.0 / (1.0 + (er / 15.0) ** 4.0)
    q_15 = (
        1.887
        * math.exp(-1.5 * g**0.84)
        * g**q_14
        / (
            1.0
            + 0.41
            * (f_n / 15.0) ** 3.0
            * u ** (2.0 / q_13)
            / (0.125 + u ** (1.626 / q_13))
        )
    )
    q_16 = (1.0 + 9.0 / (1.0 + 0.403 * (er - 1.0) ** 2.0)) * q_15
    q_17 = (
        0.394
        * (1.0 - math.exp(-1.47 * (u / 7.0) ** 0.672))
        * (1.0 - math.exp(-4.25 * (f_n / 20.0) ** 1.87))
    )
    q_18 = 0.61 * (1.0 - math.exp(-2.13 * (u / 8.0) ** 1.593)) / (
        1.0 + 6.544 * g**4.17
    )
    q_19 = (
        0.21
        * g**4.0
        / (
            (1.0 + 0.18 * g**4.9)
            * (1.0 + 0.1 * u * u)
            * (1.0 + (f_n / 24.0) ** 3.0)
        )
    )
    q_20 = (0.09 + 1.0 / (1.0 + 0.1 * (er - 1.0) ** 2.7)) * q_19
    q_21 = abs(
        1.0
        - 42.54
        * g**0.133
        * math.exp(-0.812 * g)
        * u**2.5
        / (1.0 + 0.033 * u**2.5)
    )

    r_e = (f_n / 28.843) ** 12.0
    q_e = 0.016 + (0.0514 * er * q_21) ** 4.524
    p_e = 4.766 * math.exp(-3.228 * u**0.641)
    d_e = (
        5.086
        * q_e
        * (r_e / (0.3838 + 0.386 * q_e))
        * (math.exp(-22.2 * u**1.92) / (1.0 + 1.2992 * r_e))
        * ((er - 1.0) ** 6.0 / (1.0 + 10.0 * (er - 1.0) ** 6.0))
    )
    c_e = (
        1.0
        + 1.275
        * (1.0 - math.exp(-0.004625 * p_e * er**1.674 * (f_n / 18.365) ** 2.745))
        - q_12
        + q_16
        - q_17
        + q_18
        + q_20
    )

    r_1 = 0.03891 * er**1.4
    r_2 = 0.267 * u**7.0
    r_7 = 1.206 - 0.3144 * math.exp(-r_1) * (1.0 - math.exp(-r_2))
    r_10 = 0.00044 * er**2.136 + 0.0184
    tmp = (f_n / 19.47) ** 6.0
    r_11 = tmp / (1.0 + 0.0962 * tmp)
    r_12 = 1.0 / (1.0 + 0.00245 * u * u)
    r_15 = 0.707 * r_10 * (f_n / 12.3) ** 1.097
    r_16 = 1.0 + 0.0503 * er * er * r_11 * (1.0 - math.exp(-((u / 15.0) ** 6.0)))
    q_0 = r_7 * (
        1.0 - 1.1241 * (r_12 / r_16) * math.exp(-0.026 * f_n**1.15656 - r_15)
    )

    numerator = 0.9408 * eps_single_f**c_e - 0.9603
    denominator = (0.9408 - d_e) * eps_single_0**c_e - 0.9603
    if numerator <= 0.0 or denominator <= 0.0:
        # Outside the fitted range the ratio loses meaning; keep the static
        # impedance rather than returning a complex or negative value.
        z0e = z0e0
    else:
        z0e = z0e0 * (numerator / denominator) ** q_0

    # Odd-mode impedance dispersion.
    q_29 = 15.16 / (1.0 + 0.196 * (er - 1.0) ** 2.0)
    tmp = (er - 1.0) ** 3.0
    q_28 = 0.149 * tmp / (94.5 + 0.038 * tmp)
    tmp = (er - 1.0) ** 1.5
    q_27 = 0.4 * g**0.84 * (1.0 + 2.5 * tmp / (5.0 + tmp))
    tmp = ((er - 1.0) / 13.0) ** 12.0
    q_26 = 30.0 - 22.2 * (tmp / (1.0 + 3.0 * tmp)) - q_29
    tmp = (er - 1.0) * (er - 1.0)
    q_25 = (0.3 * f_n * f_n / (10.0 + f_n * f_n)) * (
        1.0 + 2.333 * tmp / (5.0 + tmp)
    )
    q_24 = (
        2.506
        * q_28
        * u**0.894
        * ((1.0 + 1.3 * u) * f_n / 99.25) ** 4.29
        / (3.575 + u**0.894)
    )
    q_23 = 1.0 + 0.005 * f_n * q_27 / (
        (1.0 + 0.812 * (f_n / 15.0) ** 1.9) * (1.0 + 0.025 * u * u)
    )
    q_22 = 0.925 * (f_n / q_26) ** 1.536 / (1.0 + 0.3 * (f_n / 30.0) ** 1.536)

    if q_26 <= 0.0:
        z0o = z0o0
    else:
        z0o = z0_single_f + (
            z0o0 * (eps_o / eps_o0) ** q_22 - z0_single_f * q_23
        ) / (1.0 + q_24 + (0.46 * g) ** 2.2 * q_25)

    return z0e, z0o, eps_e, eps_o


def analyze_coupled(
    width_mm: float,
    spacing_mm: float,
    height_mm: float,
    er: float,
    *,
    thickness_mm: float = 0.0,
    frequency_hz: float = 0.0,
) -> CoupledAnalysis:
    """Return even/odd-mode impedances and effective permittivities.

    A zero frequency returns the quasi-static result; a positive frequency
    applies the Kirschning-Jansen dispersion correction. ``thickness_mm``
    defaults to zero so the model reduces to the published zero-thickness
    equations.
    """

    _positive("width_mm", width_mm)
    _positive("spacing_mm", spacing_mm)
    _positive("height_mm", height_mm)
    _positive("er", er)
    if not math.isfinite(thickness_mm) or thickness_mm < 0.0:
        raise ValueError(
            f"thickness_mm must be a finite non-negative number, got {thickness_mm!r}"
        )
    if thickness_mm >= height_mm:
        raise ValueError("thickness_mm must be smaller than height_mm")
    if not math.isfinite(frequency_hz) or frequency_hz < 0.0:
        raise ValueError(
            f"frequency_hz must be a finite non-negative number, got {frequency_hz!r}"
        )

    u = width_mm / height_mm
    g = spacing_mm / height_mm

    z0e0, z0o0, eps_e0, eps_o0, z0_single, eps_single = _static_coupled(
        width_mm, spacing_mm, height_mm, er, thickness_mm
    )

    if frequency_hz > 0.0:
        single = analyze(
            width_mm,
            height_mm,
            er,
            thickness_mm=0.0,
            frequency_hz=frequency_hz,
        )
        f_n = frequency_hz * height_mm / 1e9
        z0e, z0o, eps_e, eps_o = _dispersion(
            u,
            g,
            er,
            f_n,
            eps_e0,
            eps_o0,
            z0e0,
            z0o0,
            single.z0_ohm,
            single.effective_permittivity,
            eps_single,
        )
    else:
        z0e, z0o, eps_e, eps_o = z0e0, z0o0, eps_e0, eps_o0

    return CoupledAnalysis(
        width_mm=width_mm,
        spacing_mm=spacing_mm,
        height_mm=height_mm,
        er=er,
        thickness_mm=thickness_mm,
        frequency_hz=frequency_hz,
        z0e_ohm=z0e,
        z0o_ohm=z0o,
        eps_eff_even=eps_e,
        eps_eff_odd=eps_o,
        z0e_static_ohm=z0e0,
        z0o_static_ohm=z0o0,
        eps_eff_even_static=eps_e0,
        eps_eff_odd_static=eps_o0,
    )


def synthesize_coupled(
    z0e_ohm: float,
    z0o_ohm: float,
    height_mm: float,
    er: float,
    *,
    thickness_mm: float = 0.0,
    frequency_hz: float = 0.0,
    min_spacing_mm: float | None = None,
    max_spacing_mm: float | None = None,
    min_width_mm: float | None = None,
    max_width_mm: float | None = None,
    tolerance: float = 1e-7,
    max_iterations: int = 200,
) -> CoupledGeometry:
    """Return the width and edge-to-edge gap for ``z0e_ohm`` and ``z0o_ohm``.

    ``frequency_hz`` targets the dispersive impedances, so the result is the
    pair that presents the requested even/odd impedances at that frequency.
    ``thickness_mm`` applies Jansen's finite-copper-width correction.
    """

    _positive("z0e_ohm", z0e_ohm)
    _positive("z0o_ohm", z0o_ohm)
    _positive("height_mm", height_mm)
    _positive("er", er)
    if z0e_ohm <= z0o_ohm:
        raise ValueError("z0e_ohm must be greater than z0o_ohm")
    if not math.isfinite(thickness_mm) or thickness_mm < 0.0:
        raise ValueError(
            f"thickness_mm must be a finite non-negative number, got {thickness_mm!r}"
        )
    if thickness_mm >= height_mm:
        raise ValueError("thickness_mm must be smaller than height_mm")
    if not math.isfinite(frequency_hz) or frequency_hz < 0.0:
        raise ValueError(
            f"frequency_hz must be a finite non-negative number, got {frequency_hz!r}"
        )
    if not 0.0 < tolerance < 1.0:
        raise ValueError("tolerance must be between 0 and 1")

    # Wheeler initial guess on the half-impedances, as in the classic
    # Akhtarzad-Rowbotham-Jones synthesis.
    w_h_se = _wheeler_width_ratio(z0e_ohm / 2.0, er)
    w_h_so = _wheeler_width_ratio(z0o_ohm / 2.0, er)

    ce = math.cosh(0.5 * math.pi * w_h_se)
    co = math.cosh(0.5 * math.pi * w_h_so)
    denominator = co - ce
    if denominator <= 0.0:
        raise ValueError("could not form an initial coupled-line guess")

    s_h = (2.0 / math.pi) * math.acosh((ce + co - 2.0) / denominator)
    w_h = math.acosh((ce * co - 1.0) / denominator) / math.pi - s_h / 2.0
    if s_h <= 0.0 or w_h <= 0.0:
        raise ValueError("initial coupled-line guess is not physical")

    def residual(s_norm: float, w_norm: float) -> tuple[float, float]:
        result = analyze_coupled(
            w_norm * height_mm,
            s_norm * height_mm,
            height_mm,
            er,
            thickness_mm=thickness_mm,
            frequency_hz=frequency_hz,
        )
        return result.z0e_ohm - z0e_ohm, result.z0o_ohm - z0o_ohm

    converged = False
    for _ in range(max_iterations):
        f1, f2 = residual(s_h, w_h)
        norm = math.hypot(f1, f2)
        if norm <= tolerance:
            converged = True
            break

        step = 1e-6
        ft1, ft2 = residual(s_h + step, w_h)
        j11, j21 = (ft1 - f1) / step, (ft2 - f2) / step
        ft1, ft2 = residual(s_h, w_h + step)
        j12, j22 = (ft1 - f1) / step, (ft2 - f2) / step

        determinant = j11 * j22 - j21 * j12
        if abs(determinant) < 1e-15:
            raise ValueError("coupled-line Newton iteration is singular")

        delta_s = (-f1 * j22 + f2 * j12) / determinant
        delta_w = (-f2 * j11 + f1 * j21) / determinant

        damping = 1.0
        accepted = False
        for _ in range(40):
            next_s = s_h + damping * delta_s
            next_w = w_h + damping * delta_w
            if next_s > 0.0 and next_w > 0.0:
                nf1, nf2 = residual(next_s, next_w)
                if math.hypot(nf1, nf2) < norm:
                    s_h, w_h = next_s, next_w
                    accepted = True
                    break
            damping *= 0.5
        if not accepted:
            break

    if not converged:
        f1, f2 = residual(s_h, w_h)
        if math.hypot(f1, f2) > 1e-5:
            raise ValueError("coupled-line synthesis did not converge")

    width_mm = w_h * height_mm
    spacing_mm = s_h * height_mm

    for name, value, lower, upper in (
        ("spacing_mm", spacing_mm, min_spacing_mm, max_spacing_mm),
        ("width_mm", width_mm, min_width_mm, max_width_mm),
    ):
        if lower is not None and value < lower:
            raise ValueError(f"{name}={value:.4f} mm is below the minimum {lower} mm")
        if upper is not None and value > upper:
            raise ValueError(f"{name}={value:.4f} mm is above the maximum {upper} mm")

    geometry = analyze_coupled(
        width_mm,
        spacing_mm,
        height_mm,
        er,
        thickness_mm=thickness_mm,
        frequency_hz=frequency_hz,
    )

    return CoupledGeometry(
        z0e_ohm=z0e_ohm,
        z0o_ohm=z0o_ohm,
        width_mm=width_mm,
        spacing_mm=spacing_mm,
        height_mm=height_mm,
        er=er,
        thickness_mm=thickness_mm,
        frequency_hz=frequency_hz,
        eps_eff_even=geometry.eps_eff_even,
        eps_eff_odd=geometry.eps_eff_odd,
        z0e_static_ohm=geometry.z0e_static_ohm,
        z0o_static_ohm=geometry.z0o_static_ohm,
    )
