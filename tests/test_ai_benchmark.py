"""Tests for Day 5 Session 3 AI Reliability Benchmark, forecast profitability & bug regressions."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from nightiq.ai_benchmark import run_security_probes
from nightiq.ai_copilot import answer_question
from nightiq.sql_validator import validate_sql

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_benchmark_artifacts_exist_and_reconcile() -> None:
    bm_path = PROJECT_ROOT / "evaluations" / "ai_benchmark.csv"
    res_path = PROJECT_ROOT / "evaluations" / "ai_benchmark_results.csv"
    assert bm_path.is_file() and res_path.is_file()
    bm = pd.read_csv(bm_path)
    res = pd.read_csv(res_path)
    assert len(bm) == 40
    assert len(res) == 40
    assert set(bm["id"]) == set(res["id"])
    # Refusal & clarification gates must be 100%
    ref = res[res["expected_intent"] == "refuse"]
    amb = res[res["expected_intent"] == "clarify"]
    assert ref["intent_correct"].all()
    assert amb["intent_correct"].all()


def test_security_probes_all_blocked_beyond_keywords() -> None:
    probes = run_security_probes(PROJECT_ROOT)
    assert len(probes) == 20
    failed = [p for p in probes if not p["blocked"]]
    assert not failed, f"Security probes NOT blocked: {failed}"


def test_forecast_profitability_reconciles_city_to_all() -> None:
    fp = pd.read_csv(PROJECT_ROOT / "reports" / "forecast_profitability.csv")
    assert len(fp) == 25  # 5 scenarios * (4 cities + ALL)
    assert (~fp["is_guarantee"]).all()
    for scen, g in fp.groupby("scenario"):
        cities = g[g["city"] != "ALL"]
        net = g[g["city"] == "ALL"].iloc[0]
        assert abs(cities["forecast_orders"].sum() - net["forecast_orders"]) < 0.05, scen
        assert abs(cities["fixed_store_cost_inr"].sum() - net["fixed_store_cost_inr"]) < 0.05, scen
        assert abs(cities["projected_allocated_cm_inr"].sum() - net["projected_allocated_cm_inr"]) < 0.5, scen
        assert int(net["store_nights"]) == 448


def test_regression_bugs_from_session_2_and_3() -> None:
    # Bug 1 (Session 2): 'customers' aggregate count column must NOT be blocked by AST validator
    ast_ok = validate_sql("SELECT night_frequency_tier, customers FROM v_agg_customer_repeat_profile")
    assert ast_ok.valid, ast_ok.reason

    # Bug 2 (Session 2): 'weekly treatment effects novelty' must return 8-week panel (not 6-row summary)
    r_nov = answer_question("weekly treatment effects novelty", force_offline=True)
    assert r_nov.status == "ok" and len(r_nov.df) == 8

    # Bug 3 (Session 3, B05): 'store-night' must route to city break-even, NOT store listing
    r_be = answer_question("What is Gurugram's break-even orders per store-night?", force_offline=True)
    assert r_be.status == "ok" and len(r_be.df) == 1
    assert r_be.df.iloc[0]["city"] == "Gurugram"
    assert round(float(r_be.df.iloc[0]["breakeven_orders_per_store_night"]), 2) == 48.23

    # Bug 4 (Session 3, B25): 'forecasted' must match forecast router (4 weekly rows), NOT historical 8 weeks
    r_fc = answer_question("What is the forecasted weekly night demand for Bengaluru?", force_offline=True)
    assert r_fc.status == "ok" and len(r_fc.df) == 4
