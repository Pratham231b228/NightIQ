"""AppTest coverage for all 9 NightIQ dashboard tabs, filters, scope isolation & empty states."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_FILE = str(PROJECT_ROOT / "app.py")


def test_all_six_tabs_render_without_exception() -> None:
    at = AppTest.from_file(APP_FILE, default_timeout=45)
    at.run()
    assert not at.exception, f"AppTest exceptions: {[e.value for e in at.exception]}"
    labels = [t.label for t in at.tabs]
    assert labels == [
        "Executive Overview",
        "Profitability Intelligence",
        "CFO Simulator",
        "Experiment Lab",
        "Customer Intelligence",
        "Demand Forecast",
        "AI Analyst",
        "Data Quality",
        "12 Business Questions",
    ]
    # Fixed Experiment Lab metrics stay at 42,000 users & official Q12 lift
    metric_map = {m.label: m.value for m in at.metric}
    assert metric_map.get("Assigned Users (SRM Check)") == "42,000"
    assert metric_map.get("Night Orders / User Lift (Q12)") == "+14.86%"
    # CFO Simulator baseline matches canonical total CM & break-even
    assert metric_map.get("Simulated Total CM") == "−₹6.32L"
    assert metric_map.get("Break-Even Orders / SN") == "47.2"


def test_sidebar_filter_preserves_experiment_denominator_and_handles_empty_state() -> None:
    at = AppTest.from_file(APP_FILE, default_timeout=45)
    at.run()

    # Select Pre-launch while Night hour band is selected -> 0 delivered orders (empty state!)
    period_box = at.sidebar.selectbox[0]
    period_box.set_value("Pre-launch (Aug 3–Sep 27)").run()
    assert not at.exception, f"Empty-state exception: {[e.value for e in at.exception]}"
    assert any("No delivered orders match" in w.value for w in at.warning)

    # Experiment Lab denominator MUST still show all 42,000 users despite order-only filter
    metric_map = {m.label: m.value for m in at.metric}
    assert metric_map.get("Assigned Users (SRM Check)") == "42,000"
    assert metric_map.get("Clean Orders in DuckDB") == "335,647"


def test_city_filter_updates_executive_view_without_exception() -> None:
    at = AppTest.from_file(APP_FILE, default_timeout=45)
    at.run()
    city_ms = at.sidebar.multiselect[0]
    city_ms.set_value(["Hyderabad"]).run()
    assert not at.exception, f"City-filter exception: {[e.value for e in at.exception]}"
    # Confirm Hyderabad KPI & recommendation reflect filtered data, with NO raw markdown in HTML callout
    all_md = " ".join(m.value for m in at.markdown)
    assert "5,061" in all_md
    assert "−₹52.14" in all_md
    callout_blocks = [m.value for m in at.markdown if 'class="niq-callout"' in m.value]
    assert len(callout_blocks) == 1
    assert "**" not in callout_blocks[0], "Raw markdown ** found inside HTML callout!"
    assert "`" not in callout_blocks[0], "Raw markdown backticks found inside HTML callout!"
    assert "<strong>" in callout_blocks[0]

    # Ensure KPI grid HTML has no blank lines or 4-space indented lines (CommonMark code-block bug)
    kpi_blocks = [m.value for m in at.markdown if 'class="niq-kpi-grid"' in m.value]
    assert len(kpi_blocks) == 1
    assert "\n\n" not in kpi_blocks[0], "Blank line inside KPI HTML triggers CommonMark code block!"
    assert "\n    <" not in kpi_blocks[0], "4-space indented HTML triggers CommonMark code block!"
    assert kpi_blocks[0].count('class="niq-card"') == 6
