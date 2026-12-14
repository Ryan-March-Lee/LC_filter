"""Tests for low-pass prototype element values."""

from __future__ import annotations

import pytest

from lc_filter.synth.prototype import butterworth_g_values, chebyshev_g_values


def test_chebyshev_n3_01db_matches_table() -> None:
    assert chebyshev_g_values(3, 0.1) == pytest.approx(
        [1.0, 1.0316, 1.1474, 1.0316, 1.0], abs=1e-3
    )


def test_chebyshev_n3_05db_matches_table() -> None:
    assert chebyshev_g_values(3, 0.5) == pytest.approx(
        [1.0, 1.5963, 1.0967, 1.5963, 1.0], abs=1e-3
    )


def test_chebyshev_n5_01db_matches_table() -> None:
    assert chebyshev_g_values(5, 0.1) == pytest.approx(
        [1.0, 1.1468, 1.3712, 1.9750, 1.3712, 1.1468, 1.0], abs=1e-3
    )


def test_butterworth_n3_is_maximally_flat() -> None:
    assert butterworth_g_values(3) == pytest.approx([1.0, 1.0, 2.0, 1.0, 1.0])


@pytest.mark.parametrize("order", [0, -1])
def test_invalid_chebyshev_order_is_rejected(order: int) -> None:
    with pytest.raises(ValueError):
        chebyshev_g_values(order, 0.1)


@pytest.mark.parametrize("ripple_db", [0.0, -0.1])
def test_invalid_ripple_is_rejected(ripple_db: float) -> None:
    with pytest.raises(ValueError):
        chebyshev_g_values(3, ripple_db)


def test_invalid_butterworth_order_is_rejected() -> None:
    with pytest.raises(ValueError):
        butterworth_g_values(0)
