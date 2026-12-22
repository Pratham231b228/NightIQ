"""Tests verifying CFO Decision Simulator tab reactivity & edge cases (Day 4, Session 3)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_FILE = str(PROJECT_ROOT / "app.py")


def test_cfo_simulator_scope_and_preset_change() -> None:
    at = AppTest.from_file(APP_FILE, default_timeout=45)
    at.run()
    assert not at.exception

    # Switch simulator market scope to Hyderabad
    scope_box = next(s for s in at.selectbox if s.key == "sim_scope")
    scope_box.set_value("Hyderabad").run()
    assert not at.exception
    metric_map = {m.label: m.value for m in at.metric}
    assert metric_map["Simulated Total CM"] == "−₹2.64L"

    # Load Turnaround Combo preset
    preset_box = next(s for s in at.selectbox if s.key == "sim_preset")
    preset_box.set_value("Turnaround Combo (₹25 fee + 75% stores, 50% transfer, −6.5% demand)").run()
    assert not at.exception
    metric_map2 = {m.label: m.value for m in at.metric}
    assert metric_map2["Avoidable Cost Saved"] == "₹1.29L"  # 1 of 4 stores closed x 56 x 2300
