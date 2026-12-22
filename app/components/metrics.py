"""Formatting helpers & KPI card rendering for NightIQ Executive Dashboard."""

from __future__ import annotations

from typing import Any

import streamlit as st


def fmt_inr(val: float | None, decimals: int = 2) -> str:
    if val is None:
        return "N/A"
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"


def fmt_inr_compact(val: float | None) -> str:
    if val is None:
        return "N/A"
    sign = "−" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f}Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f}L"
    return f"{sign}₹{av:,.0f}"


def _card_html(title: str, value: str, sub: str, tone: str = "neutral", tooltip: str = "") -> str:
    color_map = {"positive": "#10B981", "negative": "#EF4444", "neutral": "#E6EDF7"}
    accent = color_map.get(tone, "#E6EDF7")
    safe_tip = tooltip.replace('"', "&quot;")
    # Single-line HTML with no blank lines or 4-space indents so CommonMark never parses it as a code block
    return (
        f'<div class="niq-card" title="{safe_tip}">'
        f'<div class="niq-label">{title}</div>'
        f'<div class="niq-value" style="color:{accent};">{value}</div>'
        f'<div class="niq-sub">{sub}</div>'
        f"</div>"
    )


def render_kpi_strip(kpis: dict[str, Any]) -> None:
    """Render the 6 mandatory KPIs with canonical tooltips and tone indicators."""
    orders = kpis["delivered_orders"]
    if orders == 0:
        st.warning("No delivered orders match the selected filters. Adjust filters to view KPIs.")
        return

    cm_display_val = kpis["allocated_cm_per_order"] if kpis["fixed_cost_applicable"] else kpis["variable_cm_per_order"]
    cm_label = "CM / Order (Allocated)" if kpis["fixed_cost_applicable"] else "Var CM / Order (No Fixed Alloc)"
    cm_sub = (
        f"Var: {fmt_inr(kpis['variable_cm_per_order'])} | Total: {fmt_inr_compact(kpis['total_allocated_cm'])}"
        if kpis["fixed_cost_applicable"]
        else f"Total Var CM: {fmt_inr_compact(kpis['total_variable_cm'])}"
    )
    cm_tone = "positive" if (cm_display_val or 0) >= 0 else "negative"

    cards = [
        (
            "Delivered Orders",
            f"{orders:,}",
            f"{kpis['unique_customers']:,} unique customers",
            "neutral",
            "Distinct delivered order_id count after cleaning (deduped, QA test orders removed).",
        ),
        (
            "GMV (Delivered)",
            fmt_inr_compact(kpis["delivered_gmv"]),
            f"Net GMV: {fmt_inr_compact(kpis['net_gmv'])} (excl. {fmt_inr_compact(kpis['refunded_gmv'])} refunds)",
            "neutral",
            "Delivered merchandise value before discount. Net GMV subtracts matching refund postings separately.",
        ),
        (
            "Average Order Value",
            fmt_inr(kpis["aov"]),
            f"Avg disc: {fmt_inr(kpis['total_discount'] / orders)}",
            "neutral",
            "Delivered GMV divided by distinct delivered orders.",
        ),
        (
            cm_label,
            fmt_inr(cm_display_val),
            cm_sub,
            cm_tone,
            "Net rev (22% of GMV - discount + delivery fee) minus rider & Rs7 packaging minus applicable fixed night-store cost.",
        ),
        (
            "Repeat Rate",
            f"{kpis['repeat_rate_pct']:.2f}%" if kpis["repeat_rate_pct"] is not None else "N/A",
            f"{kpis['repeat_customers']:,} / {kpis['unique_customers']:,} users (>=2 orders)",
            "neutral",
            "Recomputed directly from distinct customers in filtered slice with >=2 delivered orders.",
        ),
        (
            "On-Time Delivery",
            f"{kpis['on_time_pct']:.2f}%" if kpis["on_time_pct"] is not None else "N/A",
            f"At 10m common SLA: {kpis['on_time_10m_pct']:.2f}%" if kpis["on_time_10m_pct"] is not None else "",
            "positive" if (kpis["on_time_pct"] or 0) >= 80 else "neutral",
            "Delivered within actual promised_minutes (15m night, 10m day). Common 10m threshold shown for fair comparison.",
        ),
    ]
    cards_html = "".join(_card_html(*card) for card in cards)
    st.markdown(f'<div class="niq-kpi-grid">{cards_html}</div>', unsafe_allow_html=True)
