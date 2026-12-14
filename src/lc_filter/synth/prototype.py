"""Low-pass prototype element values for ladder filters."""

from __future__ import annotations

import math


def chebyshev_g_values(order: int, ripple_db: float) -> list[float]:
    """Return Chebyshev prototype values ``g0 .. g(n+1)``.

    ``ripple_db`` is the passband ripple in dB. Indices follow the usual
    convention: ``g[1] .. g[n]`` are the reactive elements and ``g[0]`` and
    ``g[n+1]`` are the source and load terminations.
    """

    if order < 1:
        raise ValueError("order must be at least 1")
    if not math.isfinite(ripple_db) or ripple_db <= 0.0:
        raise ValueError("ripple_db must be a finite positive number")

    beta = math.log(1.0 / math.tanh(ripple_db / 17.37))
    gamma = math.sinh(beta / (2.0 * order))

    a = [math.sin((2 * k - 1) * math.pi / (2 * order)) for k in range(1, order + 1)]
    b = [gamma**2 + math.sin(k * math.pi / order) ** 2 for k in range(1, order + 1)]

    g = [1.0, 2.0 * a[0] / gamma]
    for k in range(2, order + 1):
        g.append(4.0 * a[k - 2] * a[k - 1] / (b[k - 2] * g[k - 1]))

    if order % 2 == 1:
        g.append(1.0)
    else:
        g.append(1.0 / math.tanh(beta / 4.0) ** 2)
    return g


def butterworth_g_values(order: int) -> list[float]:
    """Return maximally flat prototype values ``g0 .. g(n+1)``."""

    if order < 1:
        raise ValueError("order must be at least 1")

    g = [1.0]
    g.extend(2.0 * math.sin((2 * k - 1) * math.pi / (2 * order)) for k in range(1, order + 1))
    g.append(1.0)
    return g
