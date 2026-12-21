"""Global sidebar filters for NightIQ Executive Dashboard."""

from __future__ import annotations

from typing import Any

import streamlit as st

from nightiq.dashboard_queries import (
    HOUR_BAND_LABELS,
    PERIOD_OPTIONS,
    DashboardFilters,
)


def render_sidebar_filters(options: dict[str, Any]) -> tuple[DashboardFilters, str]:
    """Render sidebar filters and return validated DashboardFilters + period label."""
    st.sidebar.markdown("## NightIQ Filters")
    st.sidebar.caption("All KPIs & charts recompute from canonical DuckDB numerators and denominators.")

    period_label = st.sidebar.selectbox(
        "Date Period (IST)",
        options=list(PERIOD_OPTIONS.keys()),
        index=0,
        help="Since launch covers the 56 active delivery nights (2026-09-28 to 2026-11-22).",
    )
    date_start, date_end = PERIOD_OPTIONS[period_label]

    selected_cities = st.sidebar.multiselect(
        "City",
        options=options["cities"],
        default=[],
        placeholder="All cities",
    )

    hour_band_display = {HOUR_BAND_LABELS[k]: k for k in options["hour_bands"]}
    selected_band_labels = st.sidebar.multiselect(
        "Hour Band (IST)",
        options=list(hour_band_display.keys()),
        default=[HOUR_BAND_LABELS["night_00_03"]],
        placeholder="All hour bands",
        help="Default focuses on Night (00:00–03:59 IST) to match executive profitability brief.",
    )
    selected_bands = tuple(hour_band_display[lbl] for lbl in selected_band_labels)

    selected_weeks = st.sidebar.multiselect(
        "ISO Week",
        options=options["weeks"],
        default=[],
        placeholder="All weeks",
    )

    selected_groups = st.sidebar.multiselect(
        "Experiment Group",
        options=options["experiment_groups"],
        default=[],
        placeholder="All groups",
        help="When selecting a single arm, shared fixed night-store costs are not arbitrarily assigned.",
    )

    stores_df = options["stores_df"]
    if selected_cities:
        stores_df = stores_df.loc[stores_df["city"].isin(selected_cities)]
    store_ids = stores_df["store_id"].tolist()

    selected_stores = st.sidebar.multiselect(
        "Store Drill-Down",
        options=store_ids,
        default=[],
        placeholder="All stores",
    )

    filters = DashboardFilters(
        cities=tuple(selected_cities),
        hour_bands=selected_bands,
        weeks=tuple(selected_weeks),
        experiment_groups=tuple(selected_groups),
        stores=tuple(selected_stores),
        date_start=date_start,
        date_end=date_end,
    )
    return filters, period_label
