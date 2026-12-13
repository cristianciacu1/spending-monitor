from decimal import Decimal

import pytest

from app.errors import ApiError
from app.services.budget import (
    compute_month_budget_summary,
    compute_month_cashflow_summary,
    compute_share_percentage,
    quantize_money,
    validate_iso_month,
)


def test_compute_month_budget_summary_on_track_matches_contract_examples() -> None:
    dec = compute_month_budget_summary(Decimal("1420.00"), Decimal("1500.00"))
    assert dec.model_dump(by_alias=True) == {
        "spent": 1420.0,
        "target": 1500.0,
        "remaining": 80.0,
        "overBy": 0.0,
        "spentPercentage": 94.7,
        "progressBarPercentage": 94.7,
        "status": "on_track",
    }

    nov = compute_month_budget_summary(Decimal("1310.50"), Decimal("1500.00"))
    assert nov.model_dump(by_alias=True) == {
        "spent": 1310.5,
        "target": 1500.0,
        "remaining": 189.5,
        "overBy": 0.0,
        "spentPercentage": 87.4,
        "progressBarPercentage": 87.4,
        "status": "on_track",
    }

    # Half-up rounding check: 1420 / 1600 * 100 = 88.75 -> 88.8
    updated = compute_month_budget_summary(Decimal("1420.00"), Decimal("1600.00"))
    assert updated.spent_percentage == 88.8
    assert updated.progress_bar_percentage == 88.8
    assert updated.remaining == 180.0


def test_compute_month_budget_summary_over_budget_clamps_progress_bar() -> None:
    oct_summary = compute_month_budget_summary(Decimal("1548.00"), Decimal("1500.00"))
    assert oct_summary.model_dump(by_alias=True) == {
        "spent": 1548.0,
        "target": 1500.0,
        "remaining": 0.0,
        "overBy": 48.0,
        "spentPercentage": 103.2,
        "progressBarPercentage": 100.0,
        "status": "over_budget",
    }


def test_compute_month_budget_summary_exact_boundary_is_on_track() -> None:
    exact = compute_month_budget_summary(Decimal("1500.00"), Decimal("1500.00"))
    assert exact.status == "on_track"
    assert exact.remaining == 0.0
    assert exact.over_by == 0.0
    assert exact.spent_percentage == 100.0
    assert exact.progress_bar_percentage == 100.0


def test_compute_month_budget_summary_no_budget() -> None:
    no_budget = compute_month_budget_summary(Decimal("420.55"), None)
    assert no_budget.model_dump(by_alias=True) == {
        "spent": 420.55,
        "target": None,
        "remaining": None,
        "overBy": None,
        "spentPercentage": None,
        "progressBarPercentage": 0.0,
        "status": "no_budget",
    }


def test_compute_month_budget_summary_zero_spent() -> None:
    zero_spent = compute_month_budget_summary(Decimal("0.00"), Decimal("1500.00"))
    assert zero_spent.status == "on_track"
    assert zero_spent.spent == 0.0
    assert zero_spent.remaining == 1500.0
    assert zero_spent.over_by == 0.0
    assert zero_spent.spent_percentage == 0.0
    assert zero_spent.progress_bar_percentage == 0.0


def test_compute_share_percentage_handles_zero_total_and_rounding() -> None:
    assert compute_share_percentage(Decimal("0.00"), Decimal("0.00")) == 0.0
    assert compute_share_percentage(Decimal("520.00"), Decimal("1420.00")) == 36.6
    assert compute_share_percentage(Decimal("280.40"), Decimal("1420.00")) == 19.7
    # 1 / 200 * 100 = 0.5, 3 / 800 * 100 = 0.375 -> 0.4
    assert compute_share_percentage(Decimal("3.00"), Decimal("800.00")) == 0.4


def test_compute_month_cashflow_summary_positive_matches_design_example() -> None:
    dec = compute_month_cashflow_summary(Decimal("3450.00"), Decimal("1420.00"))
    assert dec.model_dump(by_alias=True) == {
        "income": 3450.0,
        "saved": 2030.0,
        "savingsRatePercentage": 58.8,
        "status": "positive",
    }

    zero_spend = compute_month_cashflow_summary(Decimal("3450.00"), Decimal("0.00"))
    assert zero_spend.model_dump(by_alias=True) == {
        "income": 3450.0,
        "saved": 3450.0,
        "savingsRatePercentage": 100.0,
        "status": "positive",
    }


def test_compute_month_cashflow_summary_break_even_deficit_and_no_income() -> None:
    break_even = compute_month_cashflow_summary(Decimal("2000.00"), Decimal("2000.00"))
    assert break_even.model_dump(by_alias=True) == {
        "income": 2000.0,
        "saved": 0.0,
        "savingsRatePercentage": 0.0,
        "status": "break_even",
    }

    deficit = compute_month_cashflow_summary(Decimal("3000.00"), Decimal("3450.00"))
    assert deficit.model_dump(by_alias=True) == {
        "income": 3000.0,
        "saved": -450.0,
        "savingsRatePercentage": -15.0,
        "status": "deficit",
    }

    # Tiny deficit rounds rate to 0.0 (never -0.0)
    tiny_deficit = compute_month_cashflow_summary(Decimal("100000.00"), Decimal("100000.01"))
    assert tiny_deficit.status == "deficit"
    assert tiny_deficit.saved == -0.01
    assert tiny_deficit.savings_rate_percentage == 0.0
    assert str(tiny_deficit.savings_rate_percentage) == "0.0"

    no_income = compute_month_cashflow_summary(Decimal("0.00"), Decimal("1420.00"))
    assert no_income.model_dump(by_alias=True) == {
        "income": 0.0,
        "saved": None,
        "savingsRatePercentage": None,
        "status": "no_income",
    }


def test_quantize_money_uses_round_half_up() -> None:
    assert quantize_money(Decimal("1.005")) == Decimal("1.01")
    assert quantize_money(Decimal("1.015")) == Decimal("1.02")
    assert quantize_money(Decimal("2.555")) == Decimal("2.56")


@pytest.mark.parametrize("bad_month", ["2026-00", "2026-13", "2026-1", "26-12", "invalid"])
def test_validate_iso_month_rejects_invalid_values(bad_month: str) -> None:
    with pytest.raises(ApiError) as exc_info:
        validate_iso_month(bad_month)
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "INVALID_MONTH"
