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


def render_ai_analyst_tab(project_root: Path) -> None:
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
