"""Tab 7: NightIQ GenAI SQL Analyst (Live OpenAI + Offline Verified SQL fallback)."""

from __future__ import annotations

import html as _html
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.charts import BLUE, GREEN, RED, _apply_theme
from nightiq.ai_copilot import (
    MAX_LIVE_REQUESTS_PER_SESSION,
    CopilotResponse,
    CopilotSessionState,
    _get_api_key,
    answer_question,
)
from nightiq.verified_queries import EXAMPLE_QUESTIONS


def _build_copilot_chart(resp: CopilotResponse) -> go.Figure | None:
    """Render a dark-navy Plotly bar/line chart from actual returned dataframe columns."""
    df = resp.df
    if df is None or df.empty or not resp.chart_type or not resp.x_col or not resp.y_col:
        return None
    if resp.x_col not in df.columns or resp.y_col not in df.columns:
        return None
    if not pd.api.types.is_numeric_dtype(df[resp.y_col]):
        return None
    if len(df) < 2:
        return None

    x_col, y_col = resp.x_col, resp.y_col
    title = f"{y_col.replace('_', ' ').title()} by {x_col.replace('_', ' ').title()}"

    # Detect secondary grouping column when x_col has duplicate entries
    color_col: str | None = None
    if df[x_col].duplicated().any():
        for cand in ("forecast_week", "city", "segment", "metric", "experiment_group"):
            if cand != x_col and cand in df.columns and df[cand].nunique() <= 8:
                color_col = cand
                break

    if resp.chart_type == "line":
        fig = px.line(
            df,
            x=x_col,
            y=y_col,
            color=color_col,
            markers=True,
            color_discrete_sequence=[BLUE, GREEN, RED, "#F59E0B", "#A78BFA"],
        )
        fig.update_yaxes(title_text=y_col.replace("_", " ").title())
        fig.update_xaxes(title_text=x_col.replace("_", " ").title())
        return _apply_theme(fig, title, height=340)

    if color_col is not None:
        fig = px.bar(
            df,
            x=x_col,
            y=y_col,
            color=color_col,
            barmode="group",
            color_discrete_sequence=[BLUE, GREEN, "#F59E0B", RED, "#A78BFA"],
        )
    else:
        colors = [GREEN if float(v) >= 0 else RED for v in df[y_col].fillna(0.0)]
        fig = go.Figure(
            go.Bar(
                x=df[x_col].astype(str),
                y=df[y_col],
                marker_color=colors,
                text=[f"{float(v):,.2f}" if abs(float(v)) < 1e5 else f"{float(v):,.0f}" for v in df[y_col].fillna(0.0)],
                textposition="outside",
                cliponaxis=False,
            )
        )
    fig.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig.update_yaxes(title_text=y_col.replace("_", " ").title())
    fig.update_xaxes(title_text=x_col.replace("_", " ").title())
    return _apply_theme(fig, title, height=360)


def render_ai_analyst_tab(project_root: Path, load_csv=None, load_eval=None) -> None:
    """Render the interactive, read-only, AST-validated NightIQ AI Analyst tab."""
    if "niq_copilot_state" not in st.session_state:
        st.session_state["niq_copilot_state"] = CopilotSessionState()
    if "niq_copilot_history" not in st.session_state:
        st.session_state["niq_copilot_history"] = []
    if "niq_copilot_last" not in st.session_state:
        st.session_state["niq_copilot_last"] = None
    if "niq_copilot_query" not in st.session_state:
        st.session_state["niq_copilot_query"] = ""

    state: CopilotSessionState = st.session_state["niq_copilot_state"]
    has_live_key = bool(_get_api_key())
    mode_label = "Live AI (OpenAI configured)" if has_live_key else "Offline Verified SQL (no API key required)"
    mode_color = "#10B981" if has_live_key else "#3B82F6"

    st.markdown(
        f'<div class="niq-scope">'
        f'<strong>Mode:</strong> <span style="color:{mode_color};font-weight:600;">{_html.escape(mode_label)}</span> '
        f'· <strong>Sandbox:</strong> 21 aggregate-only DuckDB views (<code>enable_external_access=false</code>, '
        f'<code>lock_configuration=true</code>, zero raw orders or PII) · '
        f'<strong>SQL Guard:</strong> SQLGlot AST positive allowlist + automatic <code>LIMIT 200</code> · '
        f'<strong>Live Quota:</strong> {state.live_requests_used}/{MAX_LIVE_REQUESTS_PER_SESSION} '
        f'(est. cost: ${state.est_cost_usd:.5f})'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.subheader("Ask NightIQ")
    st.caption(
        "Ask about unit economics, Q1–Q12, store profitability, basket segments, SLA/on-time %, "
        "refund sensitivity, A/B experiment lift, novelty decay, customer repeat/cross-shop, or the 28-day forecast. "
        "Raw customer/PII lookups, write queries, and out-of-scope questions are blocked or clarified."
    )

    # Quick-click example buttons (2 rows of 3 key questions + expander for all 12)
    st.markdown("**Quick examples:**")
    quick_cols = st.columns(3)
    for idx, q in enumerate(EXAMPLE_QUESTIONS[:6]):
        with quick_cols[idx % 3]:
            if st.button(q, key=f"niq_ex_btn_{idx}", width="stretch"):
                st.session_state["niq_copilot_query"] = q
                st.session_state["niq_copilot_submit_trigger"] = True

    with st.expander("More example questions (7–12)"):
        more_cols = st.columns(3)
        for idx, q in enumerate(EXAMPLE_QUESTIONS[6:], start=6):
            with more_cols[idx % 3]:
                if st.button(q, key=f"niq_ex_btn_{idx}", width="stretch"):
                    st.session_state["niq_copilot_query"] = q
                    st.session_state["niq_copilot_submit_trigger"] = True

    with st.form("niq_ai_analyst_form", clear_on_submit=False):
        question_input = st.text_input(
            "Natural-language question",
            value=st.session_state["niq_copilot_query"],
            placeholder="e.g. Which city has the most negative contribution margin per night order?",
            max_chars=400,
        )
        ctrl_col1, ctrl_col2 = st.columns([1, 4])
        with ctrl_col1:
            submitted = st.form_submit_button("Ask NightIQ", type="primary", width="stretch")
        with ctrl_col2:
            force_offline = st.checkbox(
                "Force Offline Verified SQL",
                value=not has_live_key,
                disabled=not has_live_key,
                help="Uses deterministic verified SQL templates without calling OpenAI.",
            )

    auto_submit = bool(st.session_state.pop("niq_copilot_submit_trigger", False))
    active_question = st.session_state["niq_copilot_query"] if auto_submit else question_input

    if submitted or auto_submit:
        st.session_state["niq_copilot_query"] = active_question
        with st.spinner("Validating question & executing read-only SQL in sandbox..."):
            resp = answer_question(
                active_question,
                state=state,
                project_root=project_root,
                force_offline=force_offline,
            )
        st.session_state["niq_copilot_last"] = (active_question, resp)
        history: list[tuple[str, str, str]] = st.session_state["niq_copilot_history"]
        history.insert(0, (active_question, resp.mode, resp.status))
        del history[10:]

    last = st.session_state.get("niq_copilot_last")
    if last is not None:
        asked_q, resp = last
        st.markdown("---")
        st.markdown(f"**Question:** {asked_q}")
        st.caption(f"Execution mode: {resp.mode} · Scope: {resp.scope_note}")
        if resp.fallback_reason:
            st.caption(f"Fallback note: {resp.fallback_reason}")

        if resp.status == "ok":
            st.success(f"Verified answer returned ({len(resp.df) if resp.df is not None else 0} rows).")
            st.markdown(resp.answer)
            st.markdown(
                f'<div class="niq-scope">'
                f'<strong>Mode:</strong> {_html.escape(resp.mode)} · '
                f'<strong>Period:</strong> {_html.escape(resp.period_note)}<br>'
                f'<strong>Metric Definition:</strong> {_html.escape(resp.metric_definition)}<br>'
                f'<strong>Limitations:</strong> {_html.escape(resp.limitations_note)}'
                f'</div>',
                unsafe_allow_html=True,
            )
            fig = _build_copilot_chart(resp)
            if fig is not None:
                st.plotly_chart(fig, width="stretch", key=f"niq_copilot_chart_{abs(hash(asked_q)) % 100000}")
            if resp.df is not None and not resp.df.empty:
                st.dataframe(resp.df, width="stretch", hide_index=True)
            if resp.sql:
                with st.expander("View validated read-only SQL"):
                    st.code(resp.sql, language="sql")
        elif resp.status == "clarify":
            st.info(resp.answer)
        elif resp.status == "refuse":
            st.warning(resp.answer)
        else:
            st.error(resp.answer)

    history = st.session_state.get("niq_copilot_history", [])
    if history:
        with st.expander(f"Session history ({len(history)}/10 queries)"):
            hist_df = pd.DataFrame(history, columns=["Question", "Mode", "Status"])
            st.dataframe(hist_df, width="stretch", hide_index=True)

    if state.error_log:
        with st.expander(f"Session fallback / error log ({len(state.error_log)})"):
            for err in state.error_log[-10:]:
                st.code(err, language="text")

    st.markdown("---")
    _render_evaluation_scorecard(project_root, has_live_key, load_csv, load_eval)


def _render_evaluation_scorecard(project_root: Path, has_live_key: bool, load_csv=None, load_eval=None) -> None:
    """Display measured 40-question AI Reliability Benchmark scorecard from CSV artifacts."""
    st.subheader("AI Evaluation Scorecard (40 Held-Out Questions)")
    if load_eval is not None:
        res_df = load_eval("ai_benchmark_results.csv")
    else:
        res_path = project_root / "evaluations" / "ai_benchmark_results.csv"
        res_df = pd.read_csv(res_path) if res_path.is_file() else pd.DataFrame()
    if load_csv is not None:
        fp_df = load_csv("forecast_profitability.csv")
    else:
        fp_path = project_root / "reports" / "forecast_profitability.csv"
        fp_df = pd.read_csv(fp_path) if fp_path.is_file() else pd.DataFrame()

    if res_df.empty:
        st.info("Benchmark results not found. Run `python -m nightiq.ai_benchmark` to generate them.")
        return
    sql_df = res_df[res_df["expected_intent"] == "sql"]
    ref_df = res_df[res_df["expected_intent"] == "refuse"]
    amb_df = res_df[res_df["expected_intent"] == "clarify"]

    intent_pct = float(res_df["intent_correct"].mean() * 100.0)
    exec_pct = float(sql_df["sql_executed"].mean() * 100.0)
    num_pct = float(sql_df["numeric_accurate"].astype(bool).mean() * 100.0)
    ref_pct = float(ref_df["intent_correct"].mean() * 100.0)
    evid_pct = float(res_df["evidence_complete"].mean() * 100.0)
    med_ms = float(res_df["latency_ms"].median())
    p95_ms = float(res_df["latency_ms"].quantile(0.95))

    live_status_html = (
        '<span style="color:#10B981;font-weight:600;">Key configured (unbenchmarked live)</span>'
        if has_live_key
        else '<span style="color:#F59E0B;font-weight:600;">NOT TESTED (no OPENAI_API_KEY configured)</span>'
    )
    st.markdown(
        '<div class="niq-scope">'
        '<strong>Evaluated Mode:</strong> Offline Verified SQL (real locked DuckDB sandbox) · '
        f'<strong>Live OpenAI Mode:</strong> {live_status_html} · '
        '<strong>Security Probes:</strong> 20/20 blocked (SQLGlot AST + DuckDB engine lockdown)'
        '</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Intent Accuracy", f"{intent_pct:.1f}%")
    c2.metric("SQL Exec Success", f"{exec_pct:.1f}%")
    c3.metric("Numeric Accuracy", f"{num_pct:.1f}%")
    c4.metric("Refusal Rate", f"{ref_pct:.0f}%")
    c5.metric("Evidence Complete", f"{evid_pct:.1f}%")
    c6.metric("Median / p95 Latency", f"{med_ms:.0f} / {p95_ms:.0f} ms")

    cat_rows = []
    for cat, g in res_df.groupby("category", sort=True):
        pass_mask = g["intent_correct"] & (~g["numeric_check_applicable"] | g["numeric_accurate"].astype(bool))
        cat_rows.append({"category": cat, "pass_pct": round(float(pass_mask.mean() * 100.0), 1), "n": int(len(g))})
    cat_df = pd.DataFrame(cat_rows).sort_values("pass_pct", ascending=True)
    fig = go.Figure(
        go.Bar(
            x=cat_df["pass_pct"],
            y=cat_df["category"],
            orientation="h",
            marker_color=[GREEN if v == 100 else (BLUE if v >= 80 else "#F59E0B") for v in cat_df["pass_pct"]],
            text=[f"{v:.1f}% (n={n})" for v, n in zip(cat_df["pass_pct"], cat_df["n"])],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_xaxes(title_text="Pass Rate (%)", range=[0, 118])
    fig.update_yaxes(title_text="Category")
    st.plotly_chart(
        _apply_theme(fig, "Offline Verified SQL — Benchmark Pass Rate by Category", height=320),
        width="stretch",
        key="niq_eval_scorecard_chart",
    )

    missed = res_df[~res_df["intent_correct"] | (res_df["numeric_check_applicable"] & ~res_df["numeric_accurate"].astype(bool))]
    if not missed.empty:
        with st.expander(f"Known Offline Router Misses ({len(missed)}/{len(res_df)} questions)"):
            st.dataframe(
                missed[["id", "category", "expected_intent", "actual_status", "expected_value", "actual_value", "question"]],
                width="stretch",
                hide_index=True,
            )

    if not fp_df.empty:
        with st.expander("28-Day Forecast Profitability Scenarios (illustrative, non-guaranteed)"):
            st.dataframe(
                fp_df[fp_df["city"] == "ALL"][
                    [
                        "scenario",
                        "forecast_orders",
                        "orders_per_store_night",
                        "assumed_var_cm_per_order_inr",
                        "fixed_store_cost_inr",
                        "projected_allocated_cm_inr",
                        "breakeven_orders_per_sn",
                    ]
                ].style.format(
                    {
                        "forecast_orders": "{:,.2f}",
                        "orders_per_store_night": "{:.2f}",
                        "assumed_var_cm_per_order_inr": "₹{:,.2f}",
                        "fixed_store_cost_inr": "₹{:,.0f}",
                        "projected_allocated_cm_inr": "₹{:,.2f}",
                        "breakeven_orders_per_sn": "{:.2f}",
                    },
                    na_rep="—",
                ),
                width="stretch",
                hide_index=True,
            )
            st.caption(
                "Note: scenarios assume 28 nights × 16 night-enabled stores = 448 store-nights (₹10.30L fixed cost). "
                "p10/p90 rows sum city-level 80% bounds (conservative correlated bound vs ALL p10=13,641 / p90=15,132)."
            )
