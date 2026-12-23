"""Dark-navy themed Plotly chart builders for NightIQ Executive Dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

BG = "#121C2E"
PAPER = "#0B1220"
GRID = "#1F2E47"
TEXT = "#E6EDF7"
GREEN = "#10B981"
RED = "#EF4444"
BLUE = "#3B82F6"
SLATE = "#94A3B8"


def _apply_theme(fig: go.Figure, title: str, height: int = 380) -> go.Figure:
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(color=TEXT, size=14),
            x=0.0,
            xanchor="left",
            y=0.96,
            yanchor="top",
            pad=dict(b=12),
        ),
        paper_bgcolor=PAPER,
        plot_bgcolor=BG,
        font=dict(color=TEXT, size=11),
        height=height,
        margin=dict(l=52, r=24, t=64, b=82),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            orientation="h",
            yanchor="top",
            y=-0.24,
            xanchor="center",
            x=0.5,
            font=dict(size=10),
        ),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, automargin=True)
    return fig


def chart_weekly_trends(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return _apply_theme(go.Figure(), "Weekly Delivered Orders Trend — No Data")
    fig = px.line(
        df,
        x="order_iso_week",
        y="delivered_orders",
        color="segment",
        markers=True,
        color_discrete_map={"Night": BLUE, "Day": SLATE},
        labels={"order_iso_week": "ISO Week", "delivered_orders": "Delivered Orders", "segment": "Segment"},
    )
    return _apply_theme(fig, "Weekly Delivered Orders Trend (IST)")


def chart_city_profitability(df: pd.DataFrame, fixed_applicable: bool) -> go.Figure:
    if df.empty:
        return _apply_theme(go.Figure(), "City Profitability — No Data")
    metric_col = "allocated_cm_per_order" if fixed_applicable else "variable_cm_per_order"
    label = "Allocated CM / Order (₹)" if fixed_applicable else "Variable CM / Order (₹)"
    colors = [GREEN if v >= 0 else RED for v in df[metric_col]]
    fig = go.Figure(
        go.Bar(
            x=df["city"],
            y=df[metric_col],
            marker_color=colors,
            text=[f"−₹{abs(v):,.2f}" if v < 0 else f"₹{v:,.2f}" for v in df[metric_col]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}<br>" + label + ": ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color=SLATE)
    fig.update_yaxes(title_text=label)
    fig.update_xaxes(title_text="City")
    return _apply_theme(fig, f"Profitability by City — {label}")


def chart_hourly_heatmap(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return _apply_theme(go.Figure(), "Hourly Variable CM Heatmap — No Data")
    piv = df.pivot(index="city", columns="order_hour_ist", values="variable_cm_per_order")
    fig = go.Figure(
        go.Heatmap(
            z=piv.values,
            x=[f"{h:02d}" for h in piv.columns],
            y=piv.index.tolist(),
            colorscale=[[0.0, RED], [0.5, "#1E293B"], [1.0, GREEN]],
            zmid=0,
            colorbar=dict(title="₹/order"),
            hovertemplate="City: %{y}<br>Hour: %{x}:00 IST<br>Var CM: ₹%{z:.2f}<extra></extra>",
        )
    )
    fig.update_xaxes(title_text="Hour of Day (IST)")
    fig.update_yaxes(title_text="City")
    return _apply_theme(fig, "Hourly Variable CM / Order Heatmap (₹, IST)", height=340)


def chart_day_night_waterfall(df: pd.DataFrame) -> go.Figure:
    if df.empty or set(df["segment"]) != {"day", "night"}:
        return _apply_theme(go.Figure(), "Day vs Night CM Waterfall (requires both Day & Night orders)")
    d = df.set_index("segment").loc["day"]
    n = df.set_index("segment").loc["night"]
    steps_x = [
        "Day CM",
        "AOV GM (22%)",
        "Discount",
        "Delivery Fee",
        "Rider Cost",
        "Fixed Store Cost",
        "Night CM",
    ]
    steps_y = [
        round(float(d["final_cm_per_order"]), 2),
        round(float(n["gm_pre_disc"] - d["gm_pre_disc"]), 2),
        round(float(n["disc_drag"] - d["disc_drag"]), 2),
        round(float(n["delivery_fee"] - d["delivery_fee"]), 2),
        round(float(n["rider_drag"] - d["rider_drag"]), 2),
        round(float(n["fixed_cost_drag"] - d["fixed_cost_drag"]), 2),
        round(float(n["final_cm_per_order"]), 2),
    ]
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
            x=steps_x,
            y=steps_y,
            text=[
                (f"−₹{abs(v):.2f}" if v < 0 else f"+₹{v:.2f}")
                if 0 < i < 6
                else (f"−₹{abs(v):.2f}" if v < 0 else f"₹{v:.2f}")
                for i, v in enumerate(steps_y)
            ],
            textposition="outside",
            cliponaxis=False,
            increasing=dict(marker=dict(color=GREEN)),
            decreasing=dict(marker=dict(color=RED)),
            totals=dict(marker=dict(color=BLUE)),
        )
    )
    fig.update_yaxes(title_text="₹ / Delivered Order")
    return _apply_theme(fig, "Day vs Night CM / Order Waterfall Bridge (₹)", height=380)


def chart_breakeven_vs_demand(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return _apply_theme(go.Figure(), "Night Demand vs Break-Even — N/A for current filter slice")
    s = df.sort_values("orders_per_store_night", ascending=True)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Actual Orders / Store-Night",
            x=s["store_id"],
            y=s["orders_per_store_night"],
            marker_color=[GREEN if v >= 0 else RED for v in s["total_allocated_cm"]],
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Break-Even Target",
            x=s["store_id"],
            y=s["breakeven_orders_per_sn"],
            mode="markers+lines",
            marker=dict(color=TEXT, size=7, symbol="diamond"),
            line=dict(color=SLATE, dash="dash"),
        )
    )
    fig.update_yaxes(title_text="Orders / Store-Night")
    fig.update_xaxes(title_text="Store ID")
    return _apply_theme(fig, "Nighttime Demand vs Store-Specific Break-Even", height=380)
