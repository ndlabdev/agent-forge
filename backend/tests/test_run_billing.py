"""What a run is charged for its model use (core/run_billing.py) — the rules."""

import pytest

from app.core import run_billing


def test_never_less_than_the_models_credits():
    assert run_billing.credits_for(3, 0.0) == 3
    assert run_billing.credits_for(3, 0.029) == 3


def test_more_when_the_model_use_cost_more_rounded_up():
    assert run_billing.credits_for(1, 0.03) == 3  # not 4: 0.03 / 0.01 in floats is 2.9999…
    assert run_billing.credits_for(1, 0.0301) == 4
    assert run_billing.credits_for(5, 0.44) == 44


def test_nothing_with_your_own_key():
    assert run_billing.credits_for(0, 5.0) == 0


def test_images_are_left_out_of_the_model_use():
    steps = [{"tool_calls": [{"image_generation": {"cost": 0.04}}, {"name": "web_search"}]}, {}]
    assert run_billing.model_cost(0.05, steps) == pytest.approx(0.01)
    assert run_billing.model_cost(0.03, steps) == pytest.approx(0.0, abs=1e-9)  # never below 0
    assert run_billing.model_cost(None, None) == 0


def test_what_the_credits_cover():
    assert run_billing.affordable_usd(balance=6, reserved=1) == pytest.approx(0.07)
    assert run_billing.affordable_usd(balance=-2, reserved=1) == 0


def test_a_credit_pays_for_less_than_it_sells_for_on_every_plan():
    # Every way to buy credits brings in more per credit than one credit's
    # model use costs — so no run costs more than it brings in.
    import json
    from pathlib import Path
    limits = json.loads((Path(__file__).parents[2] / "frontend/app/utils/plan-limits.json").read_text())
    value = run_billing.credit_value()
    for tier in ("pro", "business"):
        assert limits[tier]["price"] / limits[tier]["credits"] > value, tier
    for pack in limits["creditPacks"]:
        assert pack["priceCents"] / 100 / pack["credits"] > value, pack


def test_the_messages_name_the_limit():
    assert str(run_billing.BudgetExceeded(0.5)).startswith("Budget limit exceeded for this run ($0.50)")
    assert str(run_billing.BudgetExceeded(0.03, by_credits=True)).startswith("Not enough credits to go on")
