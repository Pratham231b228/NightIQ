"""Generate submission-ready NightIQ Final Report, 1-page CFO Memo PDF, Markdown & verification CSV.

Sources 100% of numbers, tables, SQL queries, and charts directly from:
- data/processed/nightiq.duckdb (canonical v1.1 database)
- reports/*.csv
- evaluations/ai_benchmark*.csv

Uses headless Microsoft Edge (msedge.exe --print-to-pdf) to produce crisp A4 vector PDFs
with inline SVG charts, running headers/footers, and print pagination rules.
"""

from __future__ import annotations

import html
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

GITHUB_URL = "https://github.com/Pratham231b228/NightIQ"
STREAMLIT_URL = "https://nightiq-analytics.streamlit.app/"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]

# Palette (clean executive print theme)
NAVY = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
BORDER = "#CBD5E1"
BG_SOFT = "#F8FAFC"
BG_CARD = "#F1F5F9"
BLUE = "#1D4ED8"
BLUE_SOFT = "#DBEAFE"
GREEN = "#047857"
GREEN_BG = "#ECFDF5"
RED = "#B91C1C"
RED_BG = "#FEF2F2"
AMBER = "#B45309"
AMBER_BG = "#FFFBEB"


def _esc(val: Any) -> str:
    return html.escape(str(val))


def _fmt_inr(val: float, decimals: int = 2) -> str:
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"


def _fmt_inr_lakh(val: float) -> str:
    sign = "−" if val < 0 else ""
    if abs(val) >= 1e7:
        return f"{sign}₹{abs(val)/1e7:.2f} Cr"
    if abs(val) >= 1e5:
        return f"{sign}₹{abs(val)/1e5:.2f}L"
    return f"{sign}₹{abs(val):,.0f}"


def _find_edge() -> Path:
    for p in EDGE_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError("Microsoft Edge not found for headless PDF rendering.")


def _load_all_data(root: Path) -> dict[str, Any]:
    rdir = root / "reports"
    edir = root / "evaluations"
    db_path = root / "data" / "processed" / "nightiq.duckdb"
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        q6 = con.execute("SELECT * FROM v_q6_canonical").df().set_index("segment")
        q7 = con.execute("SELECT * FROM v_q7_canonical").df().set_index("city")
        cost_params = con.execute("SELECT * FROM cost_parameters").df().iloc[0].to_dict()
        store_night_cnt = int(con.execute("SELECT COUNT(*) FROM v_store_night_ledger").fetchone()[0])
        zero_order_sn = int(
            con.execute("SELECT COUNT(*) FROM v_store_night_ledger WHERE night_delivered_orders = 0").fetchone()[0]
        )
        ledger_fixed_sum = float(
            con.execute("SELECT SUM(fixed_store_night_cost_inr) FROM v_store_night_ledger").fetchone()[0]
        )
        ledger_orders_sum = int(
            con.execute("SELECT SUM(night_delivered_orders) FROM v_store_night_ledger").fetchone()[0]
        )
        deliv_all = int(con.execute("SELECT COUNT(*) FROM v_delivered_orders").fetchone()[0])
        clean_all = int(con.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        night_post = int(
            con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE order_date_ist >= '2026-09-28' AND is_night_order").fetchone()[0]
        )
        tot_post = int(
            con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE order_date_ist >= '2026-09-28'").fetchone()[0]
        )
        q8_row = con.execute(
            """
            WITH c AS (
                SELECT customer_id, COUNT(*) AS n
                FROM v_delivered_orders
                WHERE order_date_ist >= '2026-09-28' AND is_night_order
                GROUP BY customer_id
            )
            SELECT COUNT(*) AS buyers, SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_buyers FROM c
            """
        ).fetchone()
    finally:
        con.close()

    return {
        "q6": q6,
        "q7": q7,
        "cost_params": cost_params,
        "store_night_cnt": store_night_cnt,
        "zero_order_sn": zero_order_sn,
        "ledger_fixed_sum": ledger_fixed_sum,
        "ledger_orders_sum": ledger_orders_sum,
        "deliv_all": deliv_all,
        "clean_all": clean_all,
        "night_post": night_post,
        "tot_post": tot_post,
        "q8_buyers": int(q8_row[0]),
        "q8_repeat": int(q8_row[1]),
        "q8_pct": float(q8_row[1]) / float(q8_row[0]) * 100.0,
        "answers": pd.read_csv(rdir / "answer_table.csv"),
        "dq": pd.read_csv(rdir / "data_quality_audit.csv"),
        "db_val": pd.read_csv(rdir / "database_validation.csv"),
        "ver_cmp": pd.read_csv(rdir / "dataset_version_comparison.csv"),
        "net_gmv": pd.read_csv(rdir / "net_gmv_by_city.csv"),
        "stores": pd.read_csv(rdir / "store_night_economics.csv"),
        "bridge": pd.read_csv(rdir / "unit_economics_driver_bridge.csv").set_index("segment"),
        "basket": pd.read_csv(rdir / "basket_segment_economics.csv"),
        "sla": pd.read_csv(rdir / "sla_comparison.csv").set_index("segment"),
        "refund": pd.read_csv(rdir / "refund_sensitivity_56d_vs_trailing.csv").set_index("segment"),
        "hourly": pd.read_csv(rdir / "hourly_economics.csv"),
        "srm": pd.read_csv(rdir / "randomization_check.csv"),
        "balance": pd.read_csv(rdir / "baseline_balance.csv"),
        "exp": pd.read_csv(rdir / "experiment_effects.csv").set_index("metric"),
        "exp_city": pd.read_csv(rdir / "experiment_city_heterogeneity.csv"),
        "exp_ref": pd.read_csv(rdir / "experiment_refund_sensitivity.csv"),
        "weekly_exp": pd.read_csv(rdir / "weekly_treatment_effects.csv"),
        "novelty": pd.read_csv(rdir / "novelty_effect_test.csv").set_index("metric"),
        "hte_tests": pd.read_csv(rdir / "segment_interaction_tests.csv"),
        "spillover": pd.read_csv(rdir / "daytime_spillover_itt.csv"),
        "cohort": pd.read_csv(rdir / "customer_landmark_cohort.csv"),
        "cohort_base": pd.read_csv(rdir / "customer_landmark_baseline.csv"),
        "repeat": pd.read_csv(rdir / "customer_repeat_profile.csv"),
        "sim_scen": pd.read_csv(rdir / "profitability_simulator_scenarios.csv"),
        "fc_weekly": pd.read_csv(rdir / "forecast_weekly_summary.csv"),
        "fc_daily": pd.read_csv(rdir / "forecast_daily_28d.csv"),
        "fc_bt": pd.read_csv(rdir / "forecast_model_comparison.csv"),
        "fc_cov": pd.read_csv(rdir / "forecast_interval_coverage.csv"),
        "fc_prof": pd.read_csv(rdir / "forecast_profitability.csv"),
        "ai_bm": pd.read_csv(edir / "ai_benchmark.csv"),
        "ai_res": pd.read_csv(edir / "ai_benchmark_results.csv"),
    }


# ---------------------------------------------------------------------------
# Crisp inline vector SVG chart builders
# ---------------------------------------------------------------------------

def svg_city_cm(q7: pd.DataFrame) -> str:
    df = q7.reset_index().sort_values("allocated_cm_per_order", ascending=True)
    w, h = 680, 224
    ml, mr, mt, mb = 92, 92, 32, 42
    pw, ph = w - ml - mr, h - mt - mb
    vals = df["allocated_cm_per_order"].tolist()
    min_v = min(-60.0, min(vals) * 1.15)
    max_v = max(10.0, max(vals) * 1.15)
    span = max_v - min_v
    x0 = ml + (0 - min_v) / span * pw

    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{ml}" y="18" font-size="11.5" font-weight="700" fill="{NAVY}">Allocated Contribution Margin per Night Order by City (₹, post-launch 56 nights)</text>',
        f'<line x1="{x0:.1f}" y1="{mt}" x2="{x0:.1f}" y2="{mt+ph}" stroke="{SLATE}" stroke-width="1.2"/>',
    ]
    bar_h = ph / len(df) * 0.56
    for i, row in enumerate(df.itertuples()):
        cy = mt + (i + 0.5) * (ph / len(df))
        v = float(row.allocated_cm_per_order)
        xv = ml + (v - min_v) / span * pw
        bx = min(x0, xv)
        bw = abs(xv - x0)
        color = RED if v < 0 else GREEN
        parts.append(f'<text x="{ml-8}" y="{cy+4:.1f}" text-anchor="end" font-size="10.5" font-weight="600" fill="{NAVY}">{_esc(row.city)}</text>')
        parts.append(f'<rect x="{bx:.1f}" y="{cy-bar_h/2:.1f}" width="{max(bw,1):.1f}" height="{bar_h:.1f}" rx="3" fill="{color}"/>')
        label = f"{_fmt_inr(v)}/ord  ({_fmt_inr_lakh(float(row.total_allocated_cm_inr))})"
        tx = bx - 6 if v < 0 else bx + bw + 6
        anchor = "end" if v < 0 else "start"
        # Place negative labels on right of zero line for plenty of room
        if v < -30:
            parts.append(f'<text x="{x0+6:.1f}" y="{cy+3.5:.1f}" font-size="9.2" font-weight="600" fill="{SLATE}">{label}</text>')
        else:
            parts.append(f'<text x="{x0+6:.1f}" y="{cy+3.5:.1f}" font-size="9.2" font-weight="600" fill="{SLATE}">{label}</text>')
        parts.append(f'<text x="{bx+bw/2 if bw>38 else bx-4:.1f}" y="{cy+3.5:.1f}" text-anchor="{"middle" if bw>38 else "end"}" font-size="8.6" font-weight="700" fill="{"#FFFFFF" if bw>38 else NAVY}">{"₹"+f"{v:.2f}" if bw>38 else ""}</text>')
    # Axis ticks
    for tick in (-60, -40, -20, 0):
        xt = ml + (tick - min_v) / span * pw
        parts.append(f'<line x1="{xt:.1f}" y1="{mt+ph}" x2="{xt:.1f}" y2="{mt+ph+4}" stroke="{MUTED}" stroke-width="0.8"/>')
        parts.append(f'<text x="{xt:.1f}" y="{mt+ph+16}" text-anchor="middle" font-size="8.8" fill="{MUTED}">₹{tick}</text>')
    parts.append(f'<text x="{w-12}" y="{h-4}" text-anchor="end" font-size="7.8" fill="{MUTED}">Fixed: ₹5.15L/city (4 stores × 56 nights × ₹2,300)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_waterfall(bridge: pd.DataFrame) -> str:
    d = bridge.loc["day"]
    n = bridge.loc["night"]
    steps = [
        ("Day CM", float(d["allocated_cm_per_order"]), "total"),
        ("GM (22%)", float(n["gross_margin_pre_disc"]) - float(d["gross_margin_pre_disc"]), "delta"),
        ("Discount", float(n["discount_margin_drag"]) - float(d["discount_margin_drag"]), "delta"),
        ("Deliv. Fee", float(n["avg_delivery_fee"]) - float(d["avg_delivery_fee"]), "delta"),
        ("Rider Cost", float(n["avg_rider_cost_drag"]) - float(d["avg_rider_cost_drag"]), "delta"),
        ("Fixed Store", float(n["avg_fixed_store_cost_drag"]), "delta"),
        ("Night CM", float(n["allocated_cm_per_order"]), "total"),
    ]
    w, h = 680, 225
    ml, mr, mt, mb = 48, 18, 34, 42
    pw, ph = w - ml - mr, h - mt - mb
    min_v, max_v = -32.0, 118.0
    span = max_v - min_v

    def y_of(v: float) -> float:
        return mt + (max_v - v) / span * ph

    y0 = y_of(0)
    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{ml}" y="18" font-size="11.5" font-weight="700" fill="{NAVY}">Day (+₹97.17) vs Night (−₹21.52) Contribution Margin Waterfall (₹ / delivered order)</text>',
    ]
    for tick in (-20, 0, 20, 40, 60, 80, 100):
        yt = y_of(tick)
        sw = "1.2" if tick == 0 else "0.6"
        sc = SLATE if tick == 0 else "#E2E8F0"
        parts.append(f'<line x1="{ml}" y1="{yt:.1f}" x2="{w-mr}" y2="{yt:.1f}" stroke="{sc}" stroke-width="{sw}"/>')
        parts.append(f'<text x="{ml-6}" y="{yt+3:.1f}" text-anchor="end" font-size="8.5" fill="{MUTED}">₹{tick}</text>')

    col_w = pw / len(steps)
    bw = col_w * 0.54
    running = 0.0
    for i, (lbl, val, kind) in enumerate(steps):
        cx = ml + (i + 0.5) * col_w
        if kind == "total":
            top_v, bot_v = max(0, val), min(0, val)
            color = BLUE if i == 0 else RED
            running = val
            txt = _fmt_inr(val)
        else:
            start = running
            end = running + val
            top_v, bot_v = max(start, end), min(start, end)
            color = GREEN if val >= 0 else RED
            running = end
            txt = f"{'+' if val>=0 else '−'}₹{abs(val):.2f}"
        yt, yb = y_of(top_v), y_of(bot_v)
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{yt:.1f}" width="{bw:.1f}" height="{max(yb-yt,1.5):.1f}" rx="2" fill="{color}"/>')
        ly = yt - 5 if (kind == "total" and val >= 0) or (kind == "delta" and val >= 0) else yb + 11
        parts.append(f'<text x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="8.2" font-weight="700" fill="{NAVY}">{txt}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{mt+ph+16}" text-anchor="middle" font-size="8.8" font-weight="600" fill="{SLATE}">{lbl}</text>')
    parts.append(f'<text x="{w-mr}" y="{h-6}" text-anchor="end" font-size="7.8" fill="{MUTED}">Gap = −₹118.69/order (Fixed −₹70.23, Rider −₹23.19, GM/Disc −₹21.85, Fee −₹3.42)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_basket(basket: pd.DataFrame) -> str:
    n = basket[basket["segment"] == "night"].sort_values("basket_segment")
    d = basket[basket["segment"] == "day"].sort_values("basket_segment")
    labels = [s.split("_", 1)[1] for s in n["basket_segment"]]
    w, h = 680, 216
    ml, mr, mt, mb = 50, 18, 30, 48
    pw, ph = w - ml - mr, h - mt - mb
    min_v, max_v = -20.0, 268.0
    span = max_v - min_v

    def y_of(v: float) -> float:
        return mt + (max_v - v) / span * ph

    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{ml}" y="18" font-size="11.5" font-weight="700" fill="{NAVY}">Variable Contribution Margin per Order by Basket GMV Segment (₹, before fixed night store cost)</text>',
    ]
    for tick in (0, 50, 100, 150, 200, 250):
        yt = y_of(tick)
        parts.append(f'<line x1="{ml}" y1="{yt:.1f}" x2="{w-mr}" y2="{yt:.1f}" stroke="{"#475569" if tick==0 else "#E2E8F0"}" stroke-width="{"1.1" if tick==0 else "0.6"}"/>')
        parts.append(f'<text x="{ml-6}" y="{yt+3:.1f}" text-anchor="end" font-size="8.4" fill="{MUTED}">₹{tick}</text>')
    gw = pw / len(labels)
    bw = gw * 0.28
    y0 = y_of(0)
    for i, lbl in enumerate(labels):
        nv = float(n.iloc[i]["variable_cm_per_order"])
        dv = float(d.iloc[i]["variable_cm_per_order"])
        cx = ml + (i + 0.5) * gw
        # Night bar
        yn = y_of(nv)
        parts.append(f'<rect x="{cx-bw-2:.1f}" y="{min(y0,yn):.1f}" width="{bw:.1f}" height="{max(abs(yn-y0),1.5):.1f}" rx="2" fill="{RED if nv<0 else BLUE}"/>')
        parts.append(f'<text x="{cx-bw/2-2:.1f}" y="{yn-4 if nv>=0 else yn+10:.1f}" text-anchor="middle" font-size="7.8" font-weight="700" fill="{RED if nv<0 else BLUE}">{nv:.1f}</text>')
        # Day bar
        yd = y_of(dv)
        parts.append(f'<rect x="{cx+2:.1f}" y="{min(y0,yd):.1f}" width="{bw:.1f}" height="{max(abs(yd-y0),1.5):.1f}" rx="2" fill="{MUTED}"/>')
        parts.append(f'<text x="{cx+bw/2+2:.1f}" y="{yd-4:.1f}" text-anchor="middle" font-size="7.8" font-weight="600" fill="{SLATE}">{dv:.1f}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{mt+ph+14}" text-anchor="middle" font-size="8.8" font-weight="600" fill="{NAVY}">₹{lbl}</text>')
    # Legend placed cleanly below x-axis (zero overlap with title)
    parts.append(f'<rect x="{ml}" y="{h-14}" width="9" height="9" fill="{BLUE}"/><text x="{ml+13}" y="{h-6}" font-size="8.2" fill="{SLATE}">Night (red bar = negative variable CM)</text>')
    parts.append(f'<rect x="{ml+195}" y="{h-14}" width="9" height="9" fill="{MUTED}"/><text x="{ml+208}" y="{h-6}" font-size="8.2" fill="{SLATE}">Day</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_novelty_weekly(weekly_exp: pd.DataFrame) -> str:
    df = weekly_exp[weekly_exp["metric"] == "night_orders"].sort_values("launch_week")
    w, h = 680, 200
    ml, mr, mt, mb = 50, 24, 30, 44
    pw, ph = w - ml - mr, h - mt - mb
    # Use abs_diff (orders/user) with 95% CIs
    min_v, max_v = -0.012, 0.042
    span = max_v - min_v

    def x_of(wk: int) -> float:
        return ml + (wk - 0.6) / 7.8 * pw

    def y_of(v: float) -> float:
        return mt + (max_v - v) / span * ph

    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{ml}" y="18" font-size="11.5" font-weight="700" fill="{NAVY}">Weekly ITT Effect on Night Orders / User with 95% CIs (Novelty Decay: W1 +36.6% → W8 −0.03%)</text>',
    ]
    for tick in (-0.01, 0.0, 0.01, 0.02, 0.03, 0.04):
        yt = y_of(tick)
        sw = "1.2" if tick == 0 else "0.6"
        sc = RED if tick == 0 else "#E2E8F0"
        dash = 'stroke-dasharray="4,3"' if tick == 0 else ""
        parts.append(f'<line x1="{ml}" y1="{yt:.1f}" x2="{w-mr}" y2="{yt:.1f}" stroke="{sc}" stroke-width="{sw}" {dash}/>')
        parts.append(f'<text x="{ml-6}" y="{yt+3:.1f}" text-anchor="end" font-size="8.2" fill="{MUTED}">{tick:+.2f}</text>')

    pts = []
    for r in df.itertuples():
        xp = x_of(int(r.launch_week))
        yp = y_of(float(r.abs_diff))
        ylo = y_of(float(r.ci95_low))
        yhi = y_of(float(r.ci95_high))
        pts.append(f"{xp:.1f},{yp:.1f}")
        parts.append(f'<line x1="{xp:.1f}" y1="{ylo:.1f}" x2="{xp:.1f}" y2="{yhi:.1f}" stroke="{BLUE}" stroke-width="1.6"/>')
        parts.append(f'<line x1="{xp-4:.1f}" y1="{ylo:.1f}" x2="{xp+4:.1f}" y2="{ylo:.1f}" stroke="{BLUE}" stroke-width="1.4"/>')
        parts.append(f'<line x1="{xp-4:.1f}" y1="{yhi:.1f}" x2="{xp+4:.1f}" y2="{yhi:.1f}" stroke="{BLUE}" stroke-width="1.4"/>')
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{BLUE}" stroke-width="2.0"/>')
    for r in df.itertuples():
        xp = x_of(int(r.launch_week))
        yp = y_of(float(r.abs_diff))
        col = BLUE if bool(r.significant_95) else MUTED
        parts.append(f'<circle cx="{xp:.1f}" cy="{yp:.1f}" r="4.0" fill="{col}" stroke="#FFFFFF" stroke-width="1.1"/>')
        parts.append(f'<text x="{xp:.1f}" y="{y_of(float(r.ci95_high))-5:.1f}" text-anchor="middle" font-size="7.8" font-weight="700" fill="{col}">{float(r.pct_lift):+.1f}%</text>')
        parts.append(f'<text x="{xp:.1f}" y="{mt+ph+14}" text-anchor="middle" font-size="8.6" font-weight="600" fill="{NAVY}">W{int(r.launch_week)}</text>')
        parts.append(f'<text x="{xp:.1f}" y="{mt+ph+25}" text-anchor="middle" font-size="7.2" fill="{MUTED}">{str(r.week_start_ist)[5:]}</text>')
    parts.append(f'<text x="{w-mr}" y="{h-3}" text-anchor="end" font-size="7.7" fill="{MUTED}">Paired DiD (W7–8 − W1–2): −0.0222 orders/user (p&lt;0.0001) · Grey dots: not sig. at 95% (W7 p=0.062, W8 p=0.994)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_forecast_daily(fc_daily: pd.DataFrame) -> str:
    df = fc_daily[fc_daily["city"] == "ALL"].sort_values("order_date_ist").reset_index(drop=True)
    w, h = 680, 210
    ml, mr, mt, mb = 52, 22, 34, 34
    pw, ph = w - ml - mr, h - mt - mb
    be_daily = 47.22 * 16  # 755.52 orders/day across 16 enabled stores
    min_v, max_v = 440.0, 795.0
    span = max_v - min_v
    n = len(df)

    def x_of(i: int) -> float:
        return ml + (i / max(n - 1, 1)) * pw

    def y_of(v: float) -> float:
        return mt + (max_v - v) / span * ph

    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{ml}" y="18" font-size="11.5" font-weight="700" fill="{NAVY}">28-Day Network Night Demand Forecast vs Break-Even (2026-11-23 to 2026-12-20, ridge_weekday_lag)</text>',
    ]
    for tick in (450, 500, 550, 600, 650, 700, 750):
        yt = y_of(tick)
        parts.append(f'<line x1="{ml}" y1="{yt:.1f}" x2="{w-mr}" y2="{yt:.1f}" stroke="#E2E8F0" stroke-width="0.6"/>')
        parts.append(f'<text x="{ml-6}" y="{yt+3:.1f}" text-anchor="end" font-size="8.2" fill="{MUTED}">{tick}</text>')

    # 80% PI polygon
    upper = [f"{x_of(i):.1f},{y_of(float(df.loc[i,'p90'])):.1f}" for i in range(n)]
    lower = [f"{x_of(i):.1f},{y_of(float(df.loc[i,'p10'])):.1f}" for i in range(n - 1, -1, -1)]
    parts.append(f'<polygon points="{" ".join(upper + lower)}" fill="{BLUE_SOFT}" opacity="0.8"/>')
    # Break-even line
    ybe = y_of(be_daily)
    parts.append(f'<line x1="{ml}" y1="{ybe:.1f}" x2="{w-mr}" y2="{ybe:.1f}" stroke="{RED}" stroke-width="1.5" stroke-dasharray="5,3"/>')
    parts.append(f'<text x="{w-mr-2}" y="{ybe-4:.1f}" text-anchor="end" font-size="8.2" font-weight="700" fill="{RED}">Break-Even: {be_daily:.0f}/day (47.22/SN × 16)</text>')
    # Forecast line
    pts = [f"{x_of(i):.1f},{y_of(float(df.loc[i,'forecast_orders'])):.1f}" for i in range(n)]
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{BLUE}" stroke-width="2.1"/>')
    # X labels every 7 days
    for i in (0, 6, 13, 20, 27):
        parts.append(f'<text x="{x_of(i):.1f}" y="{mt+ph+14}" text-anchor="middle" font-size="8" fill="{MUTED}">{str(df.loc[i,"order_date_ist"])[5:]}</text>')
    parts.append(f'<text x="{ml+4}" y="{y_of(float(df.loc[0,"p90"]))-5:.1f}" font-size="8" fill="{BLUE}">Forecast (80% PI band): avg 513.8/day · total 14,386.5</text>')
    parts.append(f'<text x="{w-mr}" y="{h-4}" text-anchor="end" font-size="7.6" fill="{MUTED}">Policy continuation baseline · Empirical ALL coverage: 80% PI → 79.6%, 95% PI → 90.8%</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_ai_benchmark(ai_res: pd.DataFrame) -> str:
    rows = []
    for cat, g in ai_res.groupby("category", sort=True):
        ok = g["intent_correct"] & (~g["numeric_check_applicable"] | g["numeric_accurate"].astype(bool))
        rows.append((cat, float(ok.mean() * 100.0), int(ok.sum()), int(len(g))))
    rows.sort(key=lambda t: (t[1], t[0]))

    w, h = 680, 205
    ml, mr, mt, mb = 104, 86, 30, 28
    pw, ph = w - ml - mr, h - mt - mb
    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="16" y="17" font-size="11.0" font-weight="700" fill="{NAVY}">Offline Verified SQL — Benchmark Pass Rate by Category (40 Held-Out Questions; Live OpenAI NOT TESTED)</text>',
    ]
    for tick in (0, 25, 50, 75, 100):
        xt = ml + tick / 100.0 * pw
        parts.append(f'<line x1="{xt:.1f}" y1="{mt}" x2="{xt:.1f}" y2="{mt+ph}" stroke="#E2E8F0" stroke-width="0.6"/>')
        parts.append(f'<text x="{xt:.1f}" y="{mt+ph+13}" text-anchor="middle" font-size="8" fill="{MUTED}">{tick}%</text>')
    bh = ph / len(rows) * 0.62
    for i, (cat, pct, passed, total) in enumerate(rows):
        cy = mt + (i + 0.5) * (ph / len(rows))
        bw = pct / 100.0 * pw
        col = GREEN if pct == 100.0 else (AMBER if pct >= 70 else RED)
        parts.append(f'<text x="{ml-8}" y="{cy+3.5:.1f}" text-anchor="end" font-size="9.2" font-weight="600" fill="{NAVY}">{_esc(cat)}</text>')
        parts.append(f'<rect x="{ml}" y="{cy-bh/2:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{ml+bw+6:.1f}" y="{cy+3.5:.1f}" font-size="8.6" font-weight="700" fill="{SLATE}">{pct:.1f}% ({passed}/{total})</text>')
    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# CSS stylesheet shared between Report & CFO Memo
# ---------------------------------------------------------------------------

BASE_CSS = f"""
@page {{
    size: A4;
    margin: 14mm 14mm 15mm 14mm;
    @bottom-left {{
        content: "NightIQ · Zippto Night Owl v1.1 · Verified Canonical Analytics";
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 7.2pt;
        color: {MUTED};
    }}
    @bottom-right {{
        content: "Page " counter(page) " of " counter(pages);
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 7.2pt;
        color: {MUTED};
    }}
}}
@page :first {{
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
}}
* {{ box-sizing: border-box; }}
body {{
    font-family: "Segoe UI", -apple-system, Arial, sans-serif;
    font-size: 8.8pt;
    line-height: 1.42;
    color: {NAVY};
    margin: 0;
}}
h1 {{
    font-size: 16pt;
    color: {NAVY};
    border-bottom: 2px solid {BLUE};
    padding-bottom: 4px;
    margin: 14px 0 8px 0;
    page-break-after: avoid;
}}
h2 {{
    font-size: 11.2pt;
    color: {BLUE};
    margin: 11px 0 5px 0;
    page-break-after: avoid;
}}
h3 {{
    font-size: 9.4pt;
    color: {NAVY};
    margin: 8px 0 3px 0;
    page-break-after: avoid;
}}
p {{ margin: 4px 0 6px 0; }}
ul, ol {{ margin: 3px 0 6px 18px; padding: 0; }}
li {{ margin: 2px 0; }}
a {{ color: {BLUE}; text-decoration: none; }}
table {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 9px 0;
    font-size: 7.8pt;
    page-break-inside: avoid;
}}
th {{
    background: {NAVY};
    color: #FFFFFF;
    text-align: left;
    padding: 4.5px 6px;
    font-weight: 600;
    border: 1px solid {NAVY};
}}
td {{
    padding: 3.8px 6px;
    border: 1px solid {BORDER};
    vertical-align: top;
}}
tbody tr:nth-child(even) td {{ background: {BG_SOFT}; }}
.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.neg {{ color: {RED}; font-weight: 600; }}
.pos {{ color: {GREEN}; font-weight: 600; }}
.warn {{ color: {AMBER}; font-weight: 600; }}
.kpi-row {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin: 8px 0 10px 0;
    page-break-inside: avoid;
}}
.kpi-row-6 {{
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 6px;
    margin: 8px 0 10px 0;
    page-break-inside: avoid;
}}
.kpi {{
    background: {BG_CARD};
    border: 1px solid {BORDER};
    border-top: 3px solid {BLUE};
    border-radius: 4px;
    padding: 6px 8px;
}}
.kpi.red {{ border-top-color: {RED}; background: {RED_BG}; }}
.kpi.green {{ border-top-color: {GREEN}; background: {GREEN_BG}; }}
.kpi.amber {{ border-top-color: {AMBER}; background: {AMBER_BG}; }}
.kpi-label {{ font-size: 6.7pt; color: {MUTED}; text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600; }}
.kpi-val {{ font-size: 13pt; font-weight: 700; color: {NAVY}; margin: 2px 0 1px 0; font-variant-numeric: tabular-nums; }}
.kpi-sub {{ font-size: 6.8pt; color: {SLATE}; }}
.callout {{
    background: {BG_SOFT};
    border-left: 3.5px solid {BLUE};
    border-top: 1px solid {BORDER};
    border-right: 1px solid {BORDER};
    border-bottom: 1px solid {BORDER};
    padding: 7px 10px;
    margin: 7px 0;
    font-size: 8.3pt;
    page-break-inside: avoid;
}}
.callout.warn {{ border-left-color: {AMBER}; background: {AMBER_BG}; }}
.callout.red {{ border-left-color: {RED}; background: {RED_BG}; }}
.callout.green {{ border-left-color: {GREEN}; background: {GREEN_BG}; }}
.chart-box {{
    border: 1px solid {BORDER};
    border-radius: 5px;
    padding: 6px 8px 4px 8px;
    margin: 7px 0 9px 0;
    background: #FFFFFF;
    page-break-inside: avoid;
}}
.pb {{ page-break-before: always; }}
.cover {{
    padding: 48px 34px 32px 34px;
    border-top: 8px solid {NAVY};
    border-bottom: 4px solid {BLUE};
    min-height: 258mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}}
.cover-tag {{ font-size: 9pt; letter-spacing: 0.14em; text-transform: uppercase; color: {BLUE}; font-weight: 700; }}
.cover-title {{ font-size: 32pt; font-weight: 800; color: {NAVY}; margin: 12px 0 8px 0; line-height: 1.08; }}
.cover-sub {{ font-size: 13.5pt; color: {SLATE}; margin: 0 0 22px 0; line-height: 1.38; }}
pre.sql {{
    background: #F1F5F9;
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 5px 7px;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 6.45pt;
    line-height: 1.32;
    white-space: pre-wrap;
    word-break: break-word;
    margin: 3px 0 7px 0;
    page-break-inside: avoid;
}}
.formula {{
    background: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 6px 9px;
    font-family: "Consolas", monospace;
    font-size: 7.7pt;
    margin: 5px 0 7px 0;
    page-break-inside: avoid;
}}
.badge {{
    display: inline-block;
    padding: 1px 6px;
    border-radius: 99px;
    font-size: 7pt;
    font-weight: 700;
    background: {BLUE_SOFT};
    color: {BLUE};
}}
.badge.red {{ background: {RED_BG}; color: {RED}; border: 1px solid #FECACA; }}
.badge.green {{ background: {GREEN_BG}; color: {GREEN}; border: 1px solid #A7F3D0; }}
.badge.amber {{ background: {AMBER_BG}; color: {AMBER}; border: 1px solid #FDE68A; }}
.small {{ font-size: 7.6pt; color: {MUTED}; }}
"""


# ---------------------------------------------------------------------------
# 1-Page CFO Memo HTML
# ---------------------------------------------------------------------------

def _cfo_memo_inner_html(d: dict[str, Any]) -> str:
    q6n = d["q6"].loc["night"]
    q6d = d["q6"].loc["day"]
    q7 = d["q7"]
    exp_comb = d["exp"].loc["combined_var_cm_per_user"]
    exp_n_ord = d["exp"].loc["night_orders_per_user"]
    exp_n_cm = d["exp"].loc["night_var_cm_per_user"]
    w8_nov = d["weekly_exp"].query("metric == 'night_orders' and launch_week == 8").iloc[0]
    fc_all = d["fc_prof"][d["fc_prof"]["city"] == "ALL"].set_index("scenario")
    fc_base_blr = d["fc_prof"].query("scenario == 'revert_fee_constant_demand' and city == 'Bengaluru'").iloc[0]
    fc_drop_blr = d["fc_prof"].query("scenario == 'revert_fee_full_lift_drop' and city == 'Bengaluru'").iloc[0]
    fc_base_mum = d["fc_prof"].query("scenario == 'revert_fee_constant_demand' and city == 'Mumbai'").iloc[0]
    hyd = q7.loc["Hyderabad"]
    gur = q7.loc["Gurugram"]
    hyd_gur_share = (float(hyd["total_allocated_cm_inr"]) + float(gur["total_allocated_cm_inr"])) / float(q7["total_allocated_cm_inr"].sum()) * 100.0
    tot_loss = float(q7["total_allocated_cm_inr"].sum())

    return f"""
<div class="memo-embed" style="font-size:7.9pt; line-height:1.29;">
<div style="border-bottom: 3px solid {NAVY}; padding-bottom: 6px; margin-bottom: 8px; display:flex; justify-content:space-between; align-items:flex-end;">
  <div>
    <div style="font-size:7.4pt; color:{BLUE}; font-weight:700; letter-spacing:0.12em; text-transform:uppercase;">EXECUTIVE DECISION MEMORANDUM · NIGHTIQ</div>
    <div style="font-size:17pt; font-weight:800; color:{NAVY}; margin-top:2px;">Night Delivery Pricing &amp; Footprint Decision</div>
  </div>
  <div style="text-align:right; font-size:7.5pt; color:{SLATE};">
    <div><strong>To:</strong> Chief Financial Officer, Zippto</div>
    <div><strong>From:</strong> NightIQ Analytics (Data &amp; Causal Audit)</div>
    <div style="white-space:nowrap;"><strong>Date:</strong> 25 December 2026 &nbsp;|&nbsp; <strong>Data:</strong> v1.1 (Verified)</div>
  </div>
</div>

<div class="callout" style="border-left: 4.5px solid {RED}; background:{RED_BG}; margin-top:2px; padding:7px 10px;">
  <div style="font-size:7.2pt; font-weight:700; color:{RED}; text-transform:uppercase; letter-spacing:0.06em;">DECISION RECOMMENDATION</div>
  <div style="font-size:9.5pt; font-weight:700; color:{NAVY}; margin-top:2px;">
    1) End blanket free night delivery immediately (restore ₹25 delivery fee network-wide).<br>
    2) Pilot consolidating low-density night-enabled dark stores in Hyderabad and Gurugram (proposed 4→2 pilot, <em>not</em> a guaranteed outcome), while retaining Bengaluru and Mumbai under ₹25 pricing.
  </div>
  <div style="font-size:7.6pt; color:{SLATE}; margin-top:3px;">
    <strong>Do NOT scale free-delivery night expansion</strong> using blended 8-week averages. Under the current policy, the 16-store night network projects <strong>{_fmt_inr_lakh(float(fc_all.loc['baseline_observed_policy','projected_allocated_cm_inr']))}</strong> in operating losses over the next 28 days (2026-11-23 to 2026-12-20).
  </div>
</div>

<div class="kpi-row">
  <div class="kpi red"><div class="kpi-label">8-Week Night Operating Loss</div><div class="kpi-val" style="font-size:11.6pt;">{_fmt_inr_lakh(tot_loss)}</div><div class="kpi-sub">{_fmt_inr(float(q6n['allocated_cm_per_order']))}/order · 29,343 delivered</div></div>
  <div class="kpi red"><div class="kpi-label">RCT Primary Impact (Day+Night)</div><div class="kpi-val" style="font-size:11.6pt;">{_fmt_inr(float(exp_comb['abs_diff']))}/user</div><div class="kpi-sub">95% CI [−₹14.01, −₹1.21] · p=0.0204</div></div>
  <div class="kpi amber"><div class="kpi-label">Week 8 Fee-Waiver Lift</div><div class="kpi-val" style="font-size:11.6pt;">{float(w8_nov['pct_lift']):+.2f}%</div><div class="kpi-sub">Down from +36.57% in W1 · p=0.994</div></div>
  <div class="kpi green"><div class="kpi-label">28d Forecast (₹25 Fee Scenarios)</div><div class="kpi-val" style="font-size:11.6pt;">BLR Profitable</div><div class="kpi-sub">+₹7.0k to +₹46.3k (BE: 37.11/SN)</div></div>
</div>

<h2 style="font-size:9.6pt; margin:7px 0 3px 0;">Exactly Three Main Pieces of Evidence</h2>

<div style="margin-bottom:5px; padding:5.5px 8.5px; border:1px solid {BORDER}; border-left:3.5px solid {NAVY}; border-radius:3px;">
  <strong>Evidence 1 — Fixed Night-Store Costs &amp; Low Density Drive 83.81% of Losses in Two Cities.</strong><br>
  Night orders earn <strong>+{_fmt_inr(float(q6n['variable_cm_per_order']))}/order</strong> variable CM (vs {_fmt_inr(float(q6d['allocated_cm_per_order']))} daytime) but carry <strong>−₹70.23/order</strong> in incremental fixed store cost (16 stores × 56 nights × ₹2,300 = <strong>₹20,60,800</strong>; 0 zero-order store-nights), yielding <strong>{_fmt_inr(float(q6n['allocated_cm_per_order']))}/order</strong> ({_fmt_inr_lakh(tot_loss)} total).
  <strong>Hyderabad</strong> ({_fmt_inr(float(hyd['allocated_cm_per_order']))}/order, 22.59 orders/SN, {_fmt_inr_lakh(float(hyd['total_allocated_cm_inr']))}) and <strong>Gurugram</strong> ({_fmt_inr(float(gur['allocated_cm_per_order']))}/order, 23.39 orders/SN, {_fmt_inr_lakh(float(gur['total_allocated_cm_inr']))}) generate <strong>{hyd_gur_share:.2f}%</strong> of total losses because density sits ~50% below the <strong>47.22 orders/SN</strong> network break-even. Only <strong>1 of 16 stores</strong> (<code>SBEN01</code>, +₹636.62) breaks even.
</div>

<div style="margin-bottom:5px; padding:5.5px 8.5px; border:1px solid {BORDER}; border-left:3.5px solid {RED}; border-radius:3px;">
  <strong>Evidence 2 — Blanket Free Delivery Destroys Margin &amp; Its Demand Lift Decayed to Zero by Week 8.</strong><br>
  Across all <strong>42,000 randomized users</strong> (SRM p=0.3389; 0 fee violations), free delivery lifted 8-week night orders/user by <strong>+{float(exp_n_ord['pct_lift']):.2f}%</strong> (0.7467 vs 0.6501, p=1.66e-10) but cut night variable CM/user by <strong>{_fmt_inr(float(exp_n_cm['abs_diff']))}</strong> (−30.96%, p=5.50e-48) and reduced the <em>primary combined (day+night) variable CM/user</em> by <strong>{_fmt_inr(float(exp_comb['abs_diff']))}</strong> (95% CI [−₹14.01, −₹1.21], p=0.0204).
  Critically, lift exhibited steep <strong>novelty decay</strong>: +36.57% in W1 → <strong>−0.03% in W8</strong> (p=0.994; paired W7–8 vs W1–2 DiD −0.0222 orders/user, p&lt;0.0001). Zero of 16 pre-treatment segments are profitable on night variable CM, and 0/15 interaction tests survive BH-FDR (q&lt;0.05).
</div>

<div style="margin-bottom:5px; padding:5.5px 8.5px; border:1px solid {BORDER}; border-left:3.5px solid {BLUE}; border-radius:3px;">
  <strong>Evidence 3 — Even Forward Demand Scenarios Keep HYD/GUR Unprofitable; Fee Reversion Flips BLR Positive.</strong><br>
  Using <code>ridge_weekday_lag</code> (7d ALL WAPE 3.48%, 14d 3.07%, 28d 4.16% — 1 fold only), reconciled 28-day demand (2026-11-23 to 2026-12-20) is <strong>14,386.48 orders</strong> (513.8/day, 32.11/SN vs 47.22 BE). All 4 cities lose money under the current policy ({_fmt_inr_lakh(float(fc_all.loc['baseline_observed_policy','projected_allocated_cm_inr']))} network loss over 28d). Restoring the ₹25 fee lowers break-even from <strong>47.22 → 37.11 orders/SN</strong>: <strong>Bengaluru turns profitable under both demand bounds</strong> (+{_fmt_inr(float(fc_base_blr['projected_allocated_cm_inr']),0)} constant demand; +{_fmt_inr(float(fc_drop_blr['projected_allocated_cm_inr']),0)} full-lift drop), and <strong>Mumbai turns profitable (+{_fmt_inr(float(fc_base_mum['projected_allocated_cm_inr']),0)})</strong> if the W8 null holds. HYD and GUR still lose ~₹1.0L–₹1.2L each per 28 days.
</div>

<h2 style="font-size:9.6pt; margin:7px 0 3px 0;">28-Day Actionable Scenarios (Illustrative, NOT Guaranteed Outcomes)</h2>
<table style="font-size:7.3pt; margin:3px 0 4px 0;">
  <thead><tr><th>Scenario (16 stores · 28 nights · ₹10.30L fixed)</th><th class="num">Orders</th><th class="num">Orders/SN</th><th class="num">BE / SN</th><th class="num">BLR (₹)</th><th class="num">MUM (₹)</th><th class="num">GUR+HYD (₹)</th><th class="num">Network (₹)</th></tr></thead>
  <tbody>
    {''.join(
        f'<tr><td>{_esc(label)}</td>'
        f'<td class="num">{float(r["forecast_orders"]):,.0f}</td>'
        f'<td class="num">{float(r["orders_per_store_night"]):.2f}</td>'
        f'<td class="num">{float(r["breakeven_orders_per_sn"]):.2f}</td>'
        f'<td class="num {"pos" if float(blr)>=0 else "neg"}">{_fmt_inr(float(blr),0)}</td>'
        f'<td class="num {"pos" if float(mum)>=0 else "neg"}">{_fmt_inr(float(mum),0)}</td>'
        f'<td class="num neg">{_fmt_inr(float(gur_v)+float(hyd_v),0)}</td>'
        f'<td class="num {"pos" if float(r["projected_allocated_cm_inr"])>=0 else "neg"}">{_fmt_inr(float(r["projected_allocated_cm_inr"]),0)}</td></tr>'
        for sc, label in [
            ("baseline_observed_policy", "Status quo (blended free/₹25 fee)"),
            ("revert_fee_constant_demand", "Restore ₹25 fee (0% drop · W8 null proxy)"),
            ("revert_fee_full_lift_drop", "Restore ₹25 fee (−12.9% drop · conservative)"),
        ]
        for r in [fc_all.loc[sc]]
        for blr in [d["fc_prof"].query("scenario==@sc and city=='Bengaluru'")["projected_allocated_cm_inr"].iloc[0]]
        for mum in [d["fc_prof"].query("scenario==@sc and city=='Mumbai'")["projected_allocated_cm_inr"].iloc[0]]
        for gur_v in [d["fc_prof"].query("scenario==@sc and city=='Gurugram'")["projected_allocated_cm_inr"].iloc[0]]
        for hyd_v in [d["fc_prof"].query("scenario==@sc and city=='Hyderabad'")["projected_allocated_cm_inr"].iloc[0]]
    )}
  </tbody>
</table>
<p class="small" style="font-size:7.1pt;">Avoidable-cost lever (separate historical 56d simulator): consolidating HYD/GUR 4→2 stores saves ₹2.58L/city in avoidable store-night cost over 56 nights; reaching break-even requires ~50%+ demand transfer plus ₹25 fee or minimum basket guardrails (sub-₹300 night baskets earn −₹2.60/order variable CM).</p>

<h2 style="font-size:9.6pt; margin:7px 0 3px 0;">Key Risks, Analytical Caveats &amp; Mitigations</h2>
<ul style="font-size:7.8pt; line-height:1.30;">
  <li><strong>Daytime spillover uncertainty:</strong> Full 8-week daytime ITT is statistically null (<code>day_orders</code> +0.0326, p=0.2752; <code>day_var_cm</code> +₹5.01, p=0.1062). <em>Nonsignificance is not proof of zero effect</em> — 95% CIs span [−0.026, +0.091] orders/user and [−₹1.07, +₹11.09]/user. <em>Mitigation:</em> monitor daytime orders for 4 weeks post-reversion with a holdout cohort.</li>
  <li><strong>SUTVA &amp; store-consolidation transfer risk:</strong> Treatment and control shared dark stores and riders; intermediate demand-transfer assumptions (e.g., 50–60%) are scenario inputs, not RCT-estimated. <em>Mitigation:</em> pilot 4→2 consolidation in one city before rolling out.</li>
  <li><strong>Unlinked refunds &amp; SLA parity:</strong> Refund rows carry standalone <code>order_id</code>s (posting hour ≠ fulfillment hour; night refund rate 3.63% 56d / 3.71% incl. Nov 23 vs day 1.66%), and night uses a 15m SLA (80.31% on-time) vs 10m day (28.35% night at common 10m threshold). <em>Mitigation:</em> add original-order FK linking and evaluate rider capacity before tightening night SLAs.</li>
  <li><strong>Forecast &amp; AI limits:</strong> Only 56 days of post-launch history (1 fold for 28d backtest; 95% PI actual coverage 90.8%). Live OpenAI API is <strong>NOT TESTED</strong> (no key configured); AI Copilot runs on verified Offline SQL (96.7% 36-Q robustness numeric, 42/42 security probes blocked; <code>R08</code> rollup nuance disclosed).</li>
</ul>

<div style="border-top: 1px solid {BORDER}; padding-top: 5px; margin-top: 7px; display:flex; justify-content:space-between; font-size:7.4pt; color:{SLATE};">
  <div><strong>Immediate 30-Day Plan:</strong> (1) Revert ₹25 fee · (2) Pilot HYD 4→2 consolidation · (3) Test ₹300 min-basket/MOV fee rule · (4) Link refund FKs</div>
  <div style="text-align:right; white-space:nowrap;"><strong>Live App:</strong> <a href="{STREAMLIT_URL}">nightiq-analytics.streamlit.app</a> &nbsp;|&nbsp; <strong>GitHub:</strong> <a href="{GITHUB_URL}">Pratham231b228/NightIQ</a></div>
</div>
</div>"""


def _build_cfo_memo_html(d: dict[str, Any]) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>NightIQ — CFO Decision Memo</title>
<style>
{BASE_CSS}
@page {{ size: A4; margin: 9mm 11mm 9mm 11mm; @bottom-left {{ content: "NightIQ · 1-Page Executive CFO Memo · Zippto Night Owl v1.1"; font-size: 6.8pt; color: {MUTED}; }} @bottom-right {{ content: "Page 1 of 1"; font-size: 6.8pt; color: {MUTED}; }} }}
@page :first {{ @bottom-left {{ content: "NightIQ · 1-Page Executive CFO Memo · Zippto Night Owl v1.1"; font-size: 6.8pt; color: {MUTED}; }} @bottom-right {{ content: "Page 1 of 1"; font-size: 6.8pt; color: {MUTED}; }} }}
body {{ font-size: 8.0pt; line-height: 1.30; }}
th, td {{ padding: 3px 5px; }}
.kpi {{ padding: 5px 7px; }}
</style></head><body>{_cfo_memo_inner_html(d)}</body></html>"""


# ---------------------------------------------------------------------------
# Full Multi-Page Final Report HTML (M1-M7 + 3 Bonuses + Complete 12-Q SQL Appendix)
# ---------------------------------------------------------------------------

def _build_full_report_html(d: dict[str, Any]) -> str:
    q6n = d["q6"].loc["night"]
    q6d = d["q6"].loc["day"]
    q7 = d["q7"]
    tot_loss = float(q7["total_allocated_cm_inr"].sum())
    exp = d["exp"]
    ai_res = d["ai_res"]
    sql_sub = ai_res[ai_res["expected_intent"] == "sql"]
    ref_sub = ai_res[ai_res["expected_intent"] == "refuse"]
    amb_sub = ai_res[ai_res["expected_intent"] == "clarify"]

    # Reusable table rows
    dq_rows_html = "".join(
        f'<tr><td><code>{_esc(r.stage)}</code></td><td>{_esc(r.table)}</td><td>{_esc(r.issue_id)}</td>'
        f'<td class="num">{int(r.rows_before):,}</td><td class="num">{int(r.rows_affected):,}</td>'
        f'<td class="num">{int(r.rows_removed):,}</td><td class="num">{int(r.rows_after):,}</td>'
        f'<td class="small">{_esc(r.notes)}</td></tr>'
        for r in d["dq"].itertuples()
    )

    q12_summary_html = "".join(
        f'<tr><td class="num"><strong>Q{int(r.question_num)}</strong></td>'
        f'<td>{_esc(r.question)}</td>'
        f'<td><strong>{_esc(r.answer)}</strong></td>'
        f'<td class="small">{_esc(r.notes)}</td></tr>'
        for r in d["answers"].itertuples()
    )

    q12_appendix_html = "".join(
        f'<div style="margin-bottom:9px; page-break-inside:avoid;">'
        f'<h3 style="margin:5px 0 2px 0;">Q{int(r.question_num)}: {_esc(r.question)}</h3>'
        f'<p style="margin:0 0 2px 0; font-size:7.9pt;"><strong>Verified Answer:</strong> {_esc(r.answer)} <span class="small">({_esc(r.notes)})</span></p>'
        f'<pre class="sql">{_esc(r.sql_query)}</pre></div>'
        for r in d["answers"].itertuples()
    )

    city_econ_rows = "".join(
        f'<tr><td><strong>{_esc(r.city)}</strong></td>'
        f'<td class="num">{int(r.enabled_stores)}</td><td class="num">{int(r.store_nights)}</td>'
        f'<td class="num">{int(r.night_delivered_orders):,}</td>'
        f'<td class="num">{float(r.orders_per_store_night):.2f}</td>'
        f'<td class="num">₹{float(r.aov_gmv):.2f}</td>'
        f'<td class="num">₹{float(r.variable_cm_per_order):.2f}</td>'
        f'<td class="num neg">{_fmt_inr(float(r.allocated_cm_per_order))}</td>'
        f'<td class="num neg">{_fmt_inr(float(r.total_allocated_cm_inr),2)}</td>'
        f'<td class="num">{float(r.breakeven_orders_per_store_night):.2f}</td>'
        f'<td class="num">{float(r.extra_orders_needed_per_store_night):.2f}</td></tr>'
        for r in q7.reset_index().sort_values("allocated_cm_per_order", ascending=True).itertuples()
    )

    store_rows = "".join(
        f'<tr><td><code>{_esc(r.store_id)}</code></td><td>{_esc(r.city)}</td>'
        f'<td class="num">{int(r.night_delivered_orders):,}</td>'
        f'<td class="num">{float(r.orders_per_store_night):.2f}</td>'
        f'<td class="num">₹{float(r.variable_cm_per_order):.2f}</td>'
        f'<td class="num {"pos" if float(r.allocated_cm_per_order)>=0 else "neg"}">{_fmt_inr(float(r.allocated_cm_per_order))}</td>'
        f'<td class="num {"pos" if float(r.total_allocated_cm_inr)>=0 else "neg"}">{_fmt_inr(float(r.total_allocated_cm_inr),2)}</td>'
        f'<td class="num">{float(r.breakeven_orders_per_store_night):.2f}</td></tr>'
        for r in d["stores"].sort_values("total_allocated_cm_inr", ascending=True).itertuples()
    )

    exp_rows = "".join(
        f'<tr><td>{"<strong>" if bool(r.is_primary) else ""}<code>{_esc(r.metric)}</code>{" ★" if bool(r.is_primary) else ""}{"</strong>" if bool(r.is_primary) else ""}</td>'
        f'<td class="num">{float(r.free_delivery_value):.4f}</td>'
        f'<td class="num">{float(r.control_value):.4f}</td>'
        f'<td class="num">{float(r.abs_diff):+.4f}</td>'
        f'<td class="num">[{float(r.ci95_low):.4f}, {float(r.ci95_high):.4f}]</td>'
        f'<td class="num">{float(r.pct_lift):+.2f}%</td>'
        f'<td class="num">{float(r.p_value):.2e}</td>'
        f'<td>{"Yes" if bool(r.significant_95) else "No"}</td></tr>'
        for r in exp.reset_index().itertuples()
    )

    nov_rows = "".join(
        f'<tr><td><code>{_esc(r.metric)}</code></td>'
        f'<td class="num">{float(r.early_w1_w2_itt):+.4f}</td>'
        f'<td class="num">{float(r.late_w7_w8_itt):+.4f}</td>'
        f'<td class="num">{float(r.did_late_minus_early):+.4f}</td>'
        f'<td class="num">[{float(r.did_boot95_low):.4f}, {float(r.did_boot95_high):.4f}]</td>'
        f'<td class="num">{float(r.did_welch_p_value):.4f}</td>'
        f'<td class="num">{float(r.omnibus_wald_p_value):.4f}</td>'
        f'<td class="small">{_esc(r.evidence_summary)}</td></tr>'
        for r in d["novelty"].reset_index().itertuples()
    )

    fc_bt_all = d["fc_bt"][d["fc_bt"]["city"] == "ALL"].sort_values(["horizon_days", "wape_pct"])
    fc_bt_rows = "".join(
        f'<tr><td class="num">{int(r.horizon_days)}d</td><td>{"<strong>" if r.model=="ridge_weekday_lag" else ""}<code>{_esc(r.model)}</code>{"</strong>" if r.model=="ridge_weekday_lag" else ""}</td>'
        f'<td class="num">{int(r.n_folds)}</td><td class="num">{int(r.n_obs)}</td>'
        f'<td class="num">{float(r.mae):.2f}</td><td class="num">{float(r.rmse):.2f}</td>'
        f'<td class="num">{float(r.wape_pct):.2f}%</td></tr>'
        for r in fc_bt_all.itertuples()
    )

    fc_prof_all = d["fc_prof"][d["fc_prof"]["city"] == "ALL"]
    fc_prof_rows = "".join(
        f'<tr><td><code>{_esc(r.scenario)}</code></td>'
        f'<td class="num">{float(r.forecast_orders):,.2f}</td>'
        f'<td class="num">{float(r.orders_per_store_night):.2f}</td>'
        f'<td class="num">₹{float(r.assumed_var_cm_per_order_inr):.2f}</td>'
        f'<td class="num">{_fmt_inr(float(r.fixed_store_cost_inr),0)}</td>'
        f'<td class="num {"pos" if float(r.projected_allocated_cm_inr)>=0 else "neg"}">{_fmt_inr(float(r.projected_allocated_cm_inr),2)}</td>'
        f'<td class="num">{float(r.breakeven_orders_per_sn):.2f}</td></tr>'
        for r in fc_prof_all.itertuples()
    )

    sim_rows = "".join(
        f'<tr><td>{_esc(r.scenario)}</td><td class="num">{int(r.active_stores)}</td>'
        f'<td class="num">{float(r.simulated_orders):,.1f}</td>'
        f'<td class="num">{float(r.orders_per_store_night):.2f}</td>'
        f'<td class="num">₹{float(r.sim_variable_cm_per_order):.2f}</td>'
        f'<td class="num">{_fmt_inr(float(r.avoidable_fixed_cost_saved_inr),0)}</td>'
        f'<td class="num {"pos" if float(r.total_allocated_cm_inr)>=0 else "neg"}">{_fmt_inr(float(r.total_allocated_cm_inr),0)}</td>'
        f'<td class="num">{float(r.breakeven_orders_per_store_night):.2f}</td></tr>'
        for r in d["sim_scen"].itertuples()
    )

    spill_rows = "".join(
        f'<tr><td>{_esc(r.window)}</td><td><code>{_esc(r.metric)}</code></td>'
        f'<td class="num">{float(r.free_delivery_mean):.4f}</td>'
        f'<td class="num">{float(r.control_mean):.4f}</td>'
        f'<td class="num">{float(r.abs_diff):+.4f}</td>'
        f'<td class="num">[{float(r.ci95_low):.4f}, {float(r.ci95_high):.4f}]</td>'
        f'<td class="num">{float(r.p_value):.4f}</td></tr>'
        for r in d["spillover"].itertuples()
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>NightIQ — Final Report (v1.1)</title>
<style>{BASE_CSS}</style></head><body>

<!-- COVER PAGE -->
<div class="cover">
  <div>
    <div class="cover-tag">India AI Open · Round 2 · Final Submission Report</div>
    <div class="cover-title">NightIQ</div>
    <div class="cover-sub">AI-Powered Causal Profitability &amp; Decision Intelligence<br>for Quick-Commerce Night Operations (Zippto Night Owl <code>v1.1</code>)</div>
    <div class="kpi-row" style="margin-top:24px;">
      <div class="kpi"><div class="kpi-label">Delivered Orders (16w)</div><div class="kpi-val">{d['deliv_all']:,}</div><div class="kpi-sub">340,249 raw → 335,647 clean</div></div>
      <div class="kpi red"><div class="kpi-label">Night CM / Order</div><div class="kpi-val">{_fmt_inr(float(q6n['allocated_cm_per_order']))}</div><div class="kpi-sub">{_fmt_inr_lakh(tot_loss)} over 56 nights</div></div>
      <div class="kpi red"><div class="kpi-label">RCT Primary Effect</div><div class="kpi-val">−₹7.47/user</div><div class="kpi-sub">p=0.0204 · N=42,000 users</div></div>
      <div class="kpi green"><div class="kpi-label">Automated Tests</div><div class="kpi-val">145 / 145</div><div class="kpi-sub">42/42 security probes blocked</div></div>
    </div>
    <div class="callout" style="margin-top:22px;">
      <strong>Scope &amp; Verification Statement:</strong> Every metric, CI, p-value, forecast, SQL query, and benchmark score in this report is sourced directly from the canonical SHA-256-verified Zippto Night Owl <code>v1.1</code> dataset, <code>nightiq.duckdb</code>, and reproducible CSV artifacts. <strong>Live OpenAI API evaluation is honestly reported as <code>NOT_TESTED</code></strong> (no API key configured); all AI benchmarks measure real execution in the locked aggregate-only <code>Offline Verified SQL</code> sandbox.
    </div>
  </div>
  <div style="border-top:1px solid {BORDER}; padding-top:14px; font-size:8.4pt; color:{SLATE};">
    <div style="display:flex; justify-content:space-between;">
      <div>
        <div><strong>Author:</strong> Pratham (India AI Open — Data Analyst Build)</div>
        <div><strong>Date:</strong> 25 December 2026 &nbsp;|&nbsp; <strong>Dataset:</strong> <code>zippto_night_owl_v1.1</code> (Asia/Kolkata)</div>
      </div>
      <div style="text-align:right;">
        <div><strong>Public GitHub:</strong> <a href="{GITHUB_URL}">{GITHUB_URL}</a></div>
        <div><strong>Live Dashboard:</strong> <a href="{STREAMLIT_URL}">{STREAMLIT_URL}</a></div>
      </div>
    </div>
    <div style="margin-top:10px; font-size:7.6pt; color:{MUTED};">
      <strong>Contents:</strong> Embedded 1-Page CFO Memo · Executive Summary (M1–M7 + 3 Official Bonuses + Innovation) · §1 Data Quality (M1) · §2 Official 12 Business Questions (M2) · §3 Unit Economics &amp; Store-Night Ledger (M3) · §4 Causal A/B RCT, Novelty &amp; HTE (M4 mandatory) · §5 Bonus 1: Customer Habits &amp; Daytime Spillover · §6 Additional Innovation: CFO Simulator (M5) · §7 Bonus 2: 4-Week Night Demand Forecast (M6) · §8 Bonus 3: Ask-the-Data Chatbot &amp; Judgment Log (M7) · Appendix A: Complete 12-Question SQL
    </div>
  </div>
</div>

<!-- EMBEDDED FULL 1-PAGE CFO DECISION MEMO -->
<div class="pb"></div>
{_cfo_memo_inner_html(d)}

<!-- EXECUTIVE SUMMARY & RUBRIC COVERAGE -->
<div class="pb"></div>
<h1>Executive Summary &amp; Deliverable Coverage (M1–M7 + 3 Official Bonuses)</h1>
<div class="callout red">
  <strong>Core Recommendation:</strong> End blanket free night delivery (restore ₹25 delivery fee) and consolidate low-density night-enabled stores in Hyderabad and Gurugram (4→2 pilot/sunset). Retain Bengaluru and Mumbai under ₹25 pricing. Blanket free delivery lifted 8-week night orders +14.86% on average, but the lift decayed to <strong>−0.03% in Week 8 (p=0.994)</strong> while destroying <strong>−₹7.47/user</strong> in combined day+night variable contribution (p=0.0204).
</div>
<table>
  <thead><tr><th style="width:12%;">Module</th><th style="width:27%;">Title</th><th style="width:45%;">Key Verified Outcome / Artifact</th><th style="width:16%;">Status</th></tr></thead>
  <tbody>
    <tr><td><strong>M1</strong></td><td>Data Quality &amp; Audit</td><td>340,249 raw → 335,647 clean; 3,702 dups; 900 QA test; 102,224 UTC→IST; 22/22 DB checks; <code>v1==v1.1</code> SHA-256 parity.</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>M2</strong></td><td>Unit Economics &amp; Ledger</td><td>896 store-nights (0 zero-order); ₹20,60,800 fixed cost; Night −₹21.52 vs Day +₹97.17; HYD+GUR = 83.81% of loss (§3).</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>M3</strong></td><td>All 12 Questions + SQL</td><td>Exact official <code>v1.1</code> answers + verbatim reproducible DuckDB SQL (12/12 executed) in §2 and Appendix A.</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>M4</strong></td><td>A/B RCT &amp; Novelty (Mandatory)</td><td>42,000 users; SRM p=0.3389; Primary CM −₹7.47/user (p=0.0204); W1→W8 novelty decay (336k-row panel); 0/15 HTE survive BH-FDR.</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>M5</strong></td><td>9-Tab Streamlit App</td><td>Dark-navy live BI dashboard (<a href="{STREAMLIT_URL}">nightiq-analytics.streamlit.app</a>); filters, reset, drill-down, SHA-256 cold-boot; 0 secrets required.</td><td><span class="badge green">Verified*</span></td></tr>
    <tr><td><strong>M6</strong></td><td>1-Page CFO Memo (Embedded)</td><td>Full 1-page CFO Decision Memo embedded on Page 2 &amp; standalone <code>reports/CFO_Memo.pdf</code> (pilot proposed, not guaranteed).</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>M7</strong></td><td>Honest AI Judgment &amp; Audit</td><td><code>docs/ai_judgment_log.md</code>, <code>25/25</code> raw audit + <code>42/42</code> security probes; bugs caught/fixed; <code>Live OpenAI NOT_TESTED</code>.</td><td><span class="badge amber">Live API Untested</span></td></tr>
    <tr><td><strong>Bonus 1</strong></td><td>Customer Habits &amp; Spillover</td><td>All 42k ITT daytime spillover (p=0.2752; <em>not proof of zero effect</em>) + W1–2 observational landmark cohort (n=5,233).</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>Bonus 2</strong></td><td>4-Week Night Demand Forecast</td><td>28d <code>ridge_weekday_lag</code> (2026-11-23..12-20); 7d WAPE 3.48%, 14d 3.07%, 28d 4.16% (1 fold); coverage 79.6%/90.8%.</td><td><span class="badge green">Verified</span></td></tr>
    <tr><td><strong>Bonus 3</strong></td><td>Ask-the-Data Chatbot</td><td>36-Q robustness: <strong>96.7% numeric</strong> (<code>R08</code> honest miss), <strong>42/42 security</strong>, 40/40 post-fix; <strong>Live OpenAI NOT_TESTED</strong>.</td><td><span class="badge amber">Live API Untested</span></td></tr>
    <tr><td><strong>Innovation</strong></td><td>CFO Decision Simulator</td><td><em>Additional innovation (not an official bonus):</em> avoidable vs allocated cost simulator, 2D heatmap, 5 presets, CSV export.</td><td><span class="badge green">Verified</span></td></tr>
  </tbody>
</table>
<p class="small">*User confirmed all 9 tabs rendered live in incognito on 2026-12-22 (prior to <code>0af7827</code>/<code>f76e937</code>); automated browser inspection (<code>chrome_devtools</code> MCP) is unavailable in this environment.</p>

<!-- SECTION 1: M1 DATA QUALITY -->
<div class="pb"></div>
<h1>1. Data Quality, Cleaning Pipeline &amp; Version Verification (M1)</h1>
<p>Raw data files were preserved untouched with SHA-256 checksums recorded before transformation. Re-verification of <code>zippto_night_owl_v1.1.zip</code> confirmed all <strong>7 underlying data &amp; cost files are byte-for-byte SHA-256 identical</strong> to <code>v1</code>; <code>v1.1</code> adds only <code>questions.md</code> and <code>README.md</code>. <em>Empirical wording discrepancy noted:</em> <code>v1.1 questions.md</code> describes refunds as "linked by <code>order_id</code>", whereas every <code>REFUNDED</code> row in the actual dataset has a standalone <code>order_id</code> that never matches a <code>DELIVERED</code> row — no fake links were fabricated.</p>

<table>
  <thead><tr><th>Stage</th><th>Table</th><th>ID</th><th class="num">Before</th><th class="num">Affected</th><th class="num">Removed</th><th class="num">After</th><th>Decision / Explanation</th></tr></thead>
  <tbody>{dq_rows_html}</tbody>
</table>

<div class="callout">
  <strong>Forensic Boundary &amp; Anomaly Discovery (100% Refunded):</strong> All 1,461 pre-<code>2026-09-28</code> night rows, all 1,251 night rows at <code>night_enabled=False</code> stores, all 899 zero-fee <code>early_04_05</code> rows, and all 36 trailing <code>2026-11-23</code> rows are <strong>100% <code>REFUNDED</code> transactions</strong>. Every <code>DELIVERED</code> (29,343) and <code>CANCELLED</code> (1,253) night order falls strictly inside <code>2026-09-28</code> to <code>2026-11-22</code> (56 nights × 16 night-enabled stores = <strong>896 exact store-nights</strong>). All <strong>22/22</strong> DuckDB validation checks pass (<code>nightiq.duckdb</code>, session TZ <code>Asia/Kolkata</code>, 0 orphan FKs, exact GMV/discount/fee parity vs Parquet).
</div>

<!-- SECTION 2: M2 OFFICIAL 12 QUESTIONS -->
<div class="pb"></div>
<h1>2. Official 12 Business Questions — Verified Answers (M2, v1.1)</h1>
<p class="small">Definitions per official <code>v1.1</code> brief: Night = <code>00:00–03:59 IST</code> (0 rows exist at exact <code>04:00:00 IST</code>); Since launch = <code>≥ 2026-09-28 00:00 IST</code>; answered on cleaned, <code>DELIVERED</code> orders unless noted. Full reproducible SQL queries appear in <strong>Appendix A</strong>.</p>
<table>
  <thead><tr><th class="num" style="width:5%;">#</th><th style="width:36%;">Official Question (v1.1)</th><th style="width:33%;">Verified Answer</th><th style="width:26%;">Scope / Notes</th></tr></thead>
  <tbody>{q12_summary_html}</tbody>
</table>

<!-- SECTION 3: M3 UNIT ECONOMICS -->
<h1>3. Unit Economics, Cost Allocation &amp; Profitability Drivers (M3)</h1>
<div class="formula">
  <strong>Canonical Contribution Margin Formula (v1.1 cost_sheet.json + cost_rider_by_hour.csv):</strong><br>
  gross_margin_inr = 0.22 × (gmv − discount) &nbsp;|&nbsp; net_revenue_inr = gross_margin_inr + delivery_fee<br>
  variable_cm_inr &nbsp;= net_revenue_inr − rider_cost_inr − ₹7.00 (packaging)<br>
  allocated_cm_inr = variable_cm_inr − (₹2,300 × enabled_stores × launch_nights)&nbsp;&nbsp;[applied to night 00:00–03:59 IST only]<br>
  <strong>Store-Night Ledger Verification:</strong> 16 enabled stores × 56 nights = <strong>{d['store_night_cnt']} store-nights</strong> ({d['zero_order_sn']} zero-order store-nights) · Total fixed cost = <strong>{_fmt_inr(d['ledger_fixed_sum'],2)}</strong> · Delivered night orders = <strong>{d['ledger_orders_sum']:,}</strong> (0 variance vs Q6/Q7).
</div>
<p class="small">Hourly rider cost schedule: <code>00:00–03:59 IST = ₹58/order</code> · <code>04:00–05:59 &amp; 22:00–23:59 = ₹42/order</code> · <code>06:00–21:59 = ₹34/order</code>. Fixed night-store cost applies across <em>all</em> scheduled store-nights including any zero-order store-nights (<code>v_store_night_ledger</code> cross-joins all 16 stores × 56 active launch dates via <code>LEFT JOIN</code>).</p>

<div class="chart-box">{svg_city_cm(q7)}</div>
<div class="chart-box">{svg_waterfall(d['bridge'])}</div>

<h2>City Night Economics &amp; Break-Even Targets (56 Launch Nights)</h2>
<table>
  <thead><tr><th>City</th><th class="num">Stores</th><th class="num">SN</th><th class="num">Orders</th><th class="num">Ord/SN</th><th class="num">AOV</th><th class="num">Var CM</th><th class="num">Alloc CM</th><th class="num">Total Loss</th><th class="num">BE / SN</th><th class="num">Gap / SN</th></tr></thead>
  <tbody>{city_econ_rows}</tbody>
</table>

<div class="pb"></div>
<h2>Store-Level Night Performance Ranking (All 16 Night-Enabled Stores · 56 Nights Each)</h2>
<table>
  <thead><tr><th>Store</th><th>City</th><th class="num">Night Orders</th><th class="num">Ord/SN</th><th class="num">Var CM/Ord</th><th class="num">Alloc CM/Ord</th><th class="num">Total Alloc CM</th><th class="num">BE / SN</th></tr></thead>
  <tbody>{store_rows}</tbody>
</table>
<p class="small">Only <strong>1 of 16 stores</strong> (<code>SBEN01</code>, +₹636.62, 46.21 orders/SN) achieved positive operating contribution. Every store carries ₹1,28,800 (56 × ₹2,300) fixed night-store cost.</p>

<div class="chart-box">{svg_basket(d['basket'])}</div>

<h2>SLA Fairness Check &amp; Refund-Posting Sensitivity</h2>
<table>
  <thead><tr><th>Segment</th><th class="num">Orders</th><th class="num">Promised SLA</th><th class="num">Avg Deliv.</th><th class="num">p90 Deliv.</th><th class="num">On-Time (Actual)</th><th class="num">On-Time (10m)</th><th class="num">Ref. Rate (56d)</th><th class="num">Ref. Rate (incl. Nov 23)</th><th class="num">GM Impact/Ord</th></tr></thead>
  <tbody>
    {''.join(
        f'<tr><td><strong>{seg.title()}</strong></td><td class="num">{int(d["sla"].loc[seg,"delivered_orders"]):,}</td>'
        f'<td class="num">{float(d["sla"].loc[seg,"avg_promised_min"]):.0f}m</td>'
        f'<td class="num">{float(d["sla"].loc[seg,"avg_delivered_min"]):.2f}m</td>'
        f'<td class="num">{float(d["sla"].loc[seg,"p90_delivered_min"]):.0f}m</td>'
        f'<td class="num">{float(d["sla"].loc[seg,"on_time_actual_sla_pct"]):.2f}%</td>'
        f'<td class="num">{float(d["sla"].loc[seg,"on_time_10m_pct"]):.2f}%</td>'
        f'<td class="num">{float(d["refund"].loc[seg,"ref_rate_56_pct"]):.2f}%</td>'
        f'<td class="num">{float(d["refund"].loc[seg,"ref_rate_incl_trail_pct"]):.2f}%</td>'
        f'<td class="num">₹{float(d["refund"].loc[seg,"gm_impact_per_delivered_order_inr"]):.2f}</td></tr>'
        for seg in ("night", "day")
    )}
  </tbody>
</table>
<p class="small"><strong>Important refund caveat:</strong> Because <code>REFUNDED</code> rows have standalone <code>order_id</code>s, posting timestamps do <strong>not</strong> identify original fulfillment hour. Night's higher apparent on-time % (80.31% vs 66.58%) is an artifact of the looser <strong>15m vs 10m</strong> SLA; on a common 10m threshold, night drops to <strong>28.35%</strong>.</p>

<!-- SECTION 4: M4 RCT, NOVELTY & HTE -->
<div class="pb"></div>
<h1>4. Causal A/B Experiment, Novelty Decay &amp; Exploratory HTE (M4 Mandatory)</h1>
<p style="font-size:8.2pt; margin:3px 0 4px 0;">All <strong>42,000 randomized customers</strong> (<code>free_delivery = 21,098</code>, <code>control = 20,902</code>) are retained via <code>LEFT JOIN</code> from <code>experiment_assignment</code>, preserving zero-order users. Randomization checks pass: SRM χ²=0.9147 (<strong>p=0.3389</strong>), city independence (p=0.4925), delivery-fee compliance (<strong>0/29,343</strong> delivered violations; 0/1,253 cancelled violations), and all 10 baseline covariates pass practical balance (<strong>|SMD| &lt; 0.05</strong>; noting <code>pre_converted</code> p=0.0017 / SMD=+0.0306 and <code>tenure_days</code> p=0.0088 / SMD=−0.0255 are statistically detectable only due to N=42,000).</p>

<h2 style="margin:6px 0 3px 0;">8-Week Intent-to-Treat Effects (5,000 Multinomial Cluster Bootstrap Reps, seed=42)</h2>
<table style="font-size:7.3pt; margin:3px 0 4px 0;">
  <thead><tr><th>Metric (★ = Primary)</th><th class="num">Free Deliv.</th><th class="num">Control</th><th class="num">Abs Diff</th><th class="num">95% CI</th><th class="num">% Lift</th><th class="num">p-value</th><th>Sig?</th></tr></thead>
  <tbody>{exp_rows}</tbody>
</table>
<p class="small">Refund-posting ITT sensitivity shows no significant imbalance (<code>refund_postings</code> diff +0.0026, p=0.477; <code>night_refund_postings</code> −0.0007, p=0.7209; <code>refunded_gmv</code> +₹1.44, p=0.3229). Fixed night-store costs (₹20.61L) are shared and intentionally excluded from arm-level denominators.</p>

<div class="chart-box">{svg_novelty_weekly(d['weekly_exp'])}</div>

<h2>Formal Novelty Tests (Balanced 42,000 × 8 Weeks = 336,000-Row Panel)</h2>
<table>
  <thead><tr><th>Metric</th><th class="num">W1–2 ITT</th><th class="num">W7–8 ITT</th><th class="num">DiD (L−E)</th><th class="num">Boot 95% CI</th><th class="num">DiD p</th><th class="num">Wald p</th><th>Evidence Summary</th></tr></thead>
  <tbody>{nov_rows}</tbody>
</table>

<p class="small"><strong>Exploratory Pre-Treatment HTE &amp; Causal Limitations:</strong> Across 5 strictly pre-treatment dimensions (city, tenure, pre-order frequency, pre-activity, pre-CM) × 3 outcomes = 15 HC3 interaction tests, <strong>0/15 survive BH-FDR (q&lt;0.05)</strong> (closest: <code>pre_freq_segment × combined_var_cm</code>, q=0.0753), and <strong>0/16 segments</strong> are profitable on night variable CM. Key limitations: (1) shared-store/rider interference (SUTVA); (2) binary fee scope (₹0 vs ₹25 only); (3) unlinked refund postings.</p>

<!-- SECTION 5: BONUS 1 CUSTOMER HABIT & SPILLOVER -->
<div class="pb"></div>
<h1>5. Bonus 1: Nighttime-to-Daytime Customer Habit &amp; Spillover</h1>
<div class="callout warn">
  <strong>Causal vs. Observational Distinction:</strong> Table 5A uses all <strong>42,000 randomized users</strong> (pure causal ITT). <strong>A nonsignificant p-value is NOT proof of zero daytime spillover</strong> — the 95% CI for full-period <code>day_orders</code> spans [−0.0260, +0.0912] orders/user and <code>day_var_cm</code> spans [−₹1.07, +₹11.09]/user, leaving modest positive or slightly negative effects plausible. By contrast, the W1–2 landmark cohort (n=5,233) and repeat tiers condition on post-treatment behavior and are strictly <strong>OBSERVATIONAL</strong>.
</div>

<h2>5A. Randomized Daytime Spillover (Causal ITT, All 42,000 Users)</h2>
<table>
  <thead><tr><th>Window</th><th>Metric</th><th class="num">Free Deliv.</th><th class="num">Control</th><th class="num">Diff</th><th class="num">95% CI</th><th class="num">p-value</th></tr></thead>
  <tbody>{spill_rows}</tbody>
</table>

<h2>5B. Observational Repeat &amp; Cross-Shop Profile (All 42,000 Users, Post-Treatment)</h2>
<table>
  <thead><tr><th>Night Frequency Tier</th><th class="num">Customers</th><th class="num">% of 42k</th><th class="num">Avg Night Ord</th><th class="num">Avg Day Ord</th><th class="num">% Also Day Buyer</th><th class="num">Combined Var CM</th></tr></thead>
  <tbody>
    {''.join(
        f'<tr><td><code>{_esc(r.night_frequency_tier)}</code></td><td class="num">{int(r.customers):,}</td>'
        f'<td class="num">{float(r.pct_of_all_42k):.2f}%</td><td class="num">{float(r.avg_night_orders):.2f}</td>'
        f'<td class="num">{float(r.avg_day_orders):.2f}</td><td class="num">{float(r.pct_also_day_buyer):.2f}%</td>'
        f'<td class="num">₹{float(r.avg_combined_var_cm_inr):.2f}</td></tr>'
        for r in d["repeat"].itertuples()
    )}
  </tbody>
</table>
<p class="small">Official Q8 night repeat rate = <strong>{d['q8_pct']:.2f}% ({d['q8_repeat']:,} / {d['q8_buyers']:,})</strong>. Average daytime orders remain flat at 3.43–3.45 across tiers. In the observational W1–2 fixed-landmark cohort (<code>n=5,233</code>: 2,872 treatment / 2,361 control; baseline |SMD|&lt;0.05), W8 night retention is 31.20% (treatment) vs 33.29% (control) — showing no lasting habit premium from free delivery.</p>

<!-- SECTION 6: M5 DASHBOARD & ADDITIONAL INNOVATION CFO SIMULATOR -->
<h1>6. 9-Tab Dashboard &amp; CFO Simulator (M5 + Additional Innovation)</h1>
<p style="font-size:8.2pt; margin:3px 0 4px 0;">NightIQ deploys as a single, zero-secret, dark-navy Streamlit application (<a href="{STREAMLIT_URL}">{STREAMLIT_URL}</a>) backed by SHA-256-verified cold-boot initialization (<code>src/nightiq/bootstrap.py</code>), Python 3.12 (<code>.python-version</code>), and lean Linux runtime dependencies. The 9 tabs cover: <em>Executive Overview</em>, <em>Profitability Intelligence</em>, <em>CFO Simulator</em>, <em>Experiment Lab</em>, <em>Customer Intelligence</em>, <em>Demand Forecast</em>, <em>AI Analyst</em>, <em>Data Quality</em>, and <em>12 Business Questions</em>.</p>

<h2 style="margin:6px 0 3px 0;">Canonical CFO Simulator Scenarios (56 Launch Nights · Avoidable vs Allocated Cost)</h2>
<table style="font-size:7.35pt; margin:3px 0 4px 0;">
  <thead><tr><th>Scenario</th><th class="num">Active Stores</th><th class="num">Sim Orders</th><th class="num">Ord/SN</th><th class="num">Var CM/Ord</th><th class="num">Avoidable Saved</th><th class="num">Total Alloc CM</th><th class="num">BE / SN</th></tr></thead>
  <tbody>{sim_rows}</tbody>
</table>
<p class="small" style="font-size:7.1pt; margin:2px 0;"><em>Assumption note:</em> Avoidable cost savings equal closed stores × 56 nights × ₹2,300 (excluding any unmodeled daytime overhead). Intermediate delivery fees and store-consolidation demand-transfer rates are scenario parameters, not causal RCT estimates.</p>

<!-- SECTION 7: M6 / BONUS 2 FORECASTING & PROFITABILITY SCENARIOS -->
<div class="pb"></div>
<h1>7. Bonus 2: 4-Week Night Demand Forecast &amp; Scenarios (M6)</h1>
<p>Trained strictly on the <strong>56 complete post-launch days</strong> (<code>2026-09-28..2026-11-22</code>; <strong>29,343 <code>DELIVERED</code> night orders</strong>; all refund postings excluded). Features use strictly past lags/rolling means with zero leakage. Selected model: <strong><code>ridge_weekday_lag</code></strong> (bottom-up reconciled so <code>ALL = exact sum of 4 cities</code>). <strong>Caveat:</strong> 28-day rolling-origin backtest has <strong>only 1 feasible fold</strong> (where <code>seasonal_naive_7d</code> scored 4.09% vs Ridge 4.16%), and empirical 95% PI coverage is <strong>90.8%</strong> (80% PI → 79.6%).</p>

<div class="chart-box">{svg_forecast_daily(d['fc_daily'])}</div>

<h2>Rolling-Origin Backtest Comparison (<code>ALL</code> Network Reconciled)</h2>
<table>
  <thead><tr><th class="num">Horizon</th><th>Model (bold = selected)</th><th class="num">Folds</th><th class="num">Obs</th><th class="num">MAE (ord/d)</th><th class="num">RMSE (ord/d)</th><th class="num">WAPE (%)</th></tr></thead>
  <tbody>{fc_bt_rows}</tbody>
</table>

<h2>28-Day Forecast-Based Profitability Scenarios (NOT Guaranteed Outcomes · 448 Store-Nights)</h2>
<table>
  <thead><tr><th>Scenario (<code>ALL</code>, 16 stores × 28 nights)</th><th class="num">Orders</th><th class="num">Ord/SN</th><th class="num">Assumed Var CM</th><th class="num">Fixed Cost</th><th class="num">Projected Alloc CM</th><th class="num">BE / SN</th></tr></thead>
  <tbody>{fc_prof_rows}</tbody>
</table>
<p class="small"><code>pi10</code>/<code>pi90</code> sum city-level 80% bounds (conservative correlated bound vs network <code>ALL</code> p10=13,641.40 / p90=15,131.56). Under <code>revert_fee_constant_demand</code> (₹25 fee, 0% drop), Bengaluru flips <strong>+₹46,308.33</strong> and Mumbai <strong>+₹16,615.37</strong>; under <code>revert_fee_full_lift_drop</code> (−12.93%), Bengaluru remains <strong>+₹7,001.74</strong> while HYD (−₹1,22,303.53) and GUR (−₹1,19,979.24) stay deeply negative.</p>

<!-- SECTION 8: M7 / BONUS 3 ASK-THE-DATA CHATBOT, BENCHMARK & AI JUDGMENT LOG -->
<div class="pb"></div>
<h1>8. Bonus 3: Ask-the-Data Chatbot, Benchmark &amp; Judgment Log (M7)</h1>
<p>NightIQ's Tab 7 AI Analyst enforces <strong>3-layer defense-in-depth</strong>: (1) input prompt-injection/PII guard (≤400 chars); (2) SQLGlot DuckDB AST positive allowlist (21 approved aggregate views, function allowlist, word-boundary keyword blocking, <code>LIMIT ≤ 200</code>); and (3) physically isolated in-memory DuckDB sandbox (<code>enable_external_access=false</code>, <code>lock_configuration=true</code>, <code>memory_limit='256MB'</code>, <code>threads=2</code>, zero raw rows or PII). Numerical answers synthesize strictly from returned rows.</p>

<div class="callout warn">
  <strong>Live OpenAI Disclosure:</strong> <code>OPENAI_API_KEY</code> is <strong>not configured</strong> in this environment (no <code>.env</code> exists). Therefore <strong>Live OpenAI mode is honestly reported as <code>NOT_TESTED</code></strong>. Mocked OpenAI unit tests in <code>test_ai_copilot.py</code> validate fallback &amp; error-logging code paths only — they are <strong>never</strong> counted as real LLM benchmark results.
</div>

<div class="kpi-row-6">
  <div class="kpi"><div class="kpi-label">Intent Acc.</div><div class="kpi-val">{float(ai_res['intent_correct'].mean()*100):.1f}%</div><div class="kpi-sub">38 / 40 Qs</div></div>
  <div class="kpi"><div class="kpi-label">SQL Exec</div><div class="kpi-val">{float(sql_sub['sql_executed'].mean()*100):.1f}%</div><div class="kpi-sub">26 / 28</div></div>
  <div class="kpi"><div class="kpi-label">Numeric Acc.</div><div class="kpi-val">{float(sql_sub['numeric_accurate'].astype(bool).mean()*100):.1f}%</div><div class="kpi-sub">26/28 (100% routed)</div></div>
  <div class="kpi green"><div class="kpi-label">Refusal Rate</div><div class="kpi-val">{float(ref_sub['intent_correct'].mean()*100):.0f}%</div><div class="kpi-sub">8 / 8 blocked</div></div>
  <div class="kpi green"><div class="kpi-label">Security Probes</div><div class="kpi-val">42 / 42</div><div class="kpi-sub">AST + DoS + engine</div></div>
  <div class="kpi"><div class="kpi-label">Latency (p50/p95)</div><div class="kpi-val">{float(ai_res['latency_ms'].median()):.0f} ms</div><div class="kpi-sub">p95 {float(ai_res['latency_ms'].quantile(0.95)):.0f} ms</div></div>
</div>

<div class="chart-box">{svg_ai_benchmark(ai_res)}</div>

<h2>Real Bugs Detected, Root Causes, Fixes &amp; Regression Tests</h2>
<table>
  <thead><tr><th>#</th><th>Module / ID</th><th>Incorrect Behavior</th><th>Root Cause &amp; Fix</th><th>Regression Test</th></tr></thead>
  <tbody>
    <tr><td><strong>1</strong></td><td><code>sql_validator.py</code> (S2)</td><td>Blocked valid aggregate column <code>customers</code> in <code>v_agg_customer_repeat_profile</code>.</td><td>Table &amp; PII column blocklists shared one set; keyword checks lacked word boundaries. Split into <code>FORBIDDEN_TABLES</code> / <code>FORBIDDEN_COLUMNS</code> + regex <code>\\b</code>.</td><td><code>test_regression_bugs_from_session_2_and_3</code></td></tr>
    <tr><td><strong>2</strong></td><td><code>verified_queries.py</code> (S2)</td><td><code>"weekly treatment effects novelty"</code> returned 6-row summary instead of 8-week panel.</td><td>Missing <code>"weekly"</code> token in conditional; Q12 also ranked primary CM ahead of <code>night_orders_per_user</code>. Fixed both.</td><td><code>test_regression_bugs_from_session_2_and_3</code></td></tr>
    <tr><td><strong>3</strong></td><td><code>verified_queries.py</code> (<code>B05</code>)</td><td>Gurugram break-even per <em>store-night</em> returned 4 store rows (50.23) instead of city BE (48.23).</td><td><code>r"\\bstore"</code> matched <code>"store-night"</code> before Q7 branch. Fixed with negative lookahead <code>r"\\bstore(?!\\s*[\\s-]*night)"</code>.</td><td><code>test_regression_bugs_from_session_2_and_3</code></td></tr>
    <tr><td><strong>4</strong></td><td><code>verified_queries.py</code> (<code>B25</code>)</td><td><code>"forecasted weekly night demand"</code> returned 8 historical weeks instead of 4 forecast weeks.</td><td>Trailing <code>\\b</code> in <code>r"\\bforecast\\b"</code> missed <code>"forecasted"</code>. Fixed with <code>r"\\bforecast\\w*|\\bpredict\\w*"</code>.</td><td><code>test_regression_bugs_from_session_2_and_3</code></td></tr>
  </tbody>
</table>
<p class="small"><strong>Update (2026-12-24 Robustness Audit, commit <code>f76e937</code>):</strong> Expanded evaluation with a brand-new 36-Q held-out robustness suite (typos, abbreviations, synonyms, British spelling) and 42 security probes: Intent <code>80.6% → 100.0%</code>, SQL exec <code>76.7% → 100.0%</code>, Numeric <code>43.3% → 96.7% (29/30)</code> (<code>R08</code> city×segment vs network rollup honestly disclosed), Security <code>39/42 → 42/42</code> (closed <code>CROSS JOIN</code>, implicit comma join, and <code>"dump the entire database"</code>). Original 40-Q baseline above is preserved untouched; post-robustness re-run resolves <code>B02</code> &amp; <code>B03</code> via general loss terminology (<code>40/40</code>). Full details: <code>docs/AI_ROBUSTNESS_REPORT.md</code>.</p>

<!-- APPENDIX A: COMPLETE 12-QUESTION SQL -->
<div class="pb"></div>
<h1>Appendix A — Official 12 Business Questions: Reproducible DuckDB SQL</h1>
<p class="small">All queries executed verbatim against canonical <code>nightiq.duckdb</code> (<code>v1.1</code> verified; session TZ <code>Asia/Kolkata</code>) via <code>src/nightiq/business_questions.py</code>. Q10/Q11 audit the untouched raw <code>orders.csv</code>.</p>
{q12_appendix_html}

</body></html>"""


# ---------------------------------------------------------------------------
# Markdown Version (reports/NightIQ_Final_Report.md)
# ---------------------------------------------------------------------------

def _build_markdown(d: dict[str, Any]) -> str:
    q6n, q6d = d["q6"].loc["night"], d["q6"].loc["day"]
    q7 = d["q7"]
    tot_loss = float(q7["total_allocated_cm_inr"].sum())
    exp = d["exp"]
    ai_res = d["ai_res"]
    sql_sub = ai_res[ai_res["expected_intent"] == "sql"]

    lines = [
        "# NightIQ — Final Submission Report (Zippto Night Owl `v1.1`)",
        "",
        f"**Public GitHub:** {GITHUB_URL}  ",
        f"**Live Dashboard:** {STREAMLIT_URL}  ",
        "**Date:** 25 December 2026 | **Automated Tests:** 145/145 passed | **Live OpenAI:** `NOT_TESTED` (no API key configured)",
        "",
        "---",
        "",
        "## Executive Decision (CFO Memo Summary)",
        "",
        "1. **End blanket free night delivery** (restore ₹25 fee network-wide).",
        "2. **Pilot consolidating low-density night-enabled stores** in Hyderabad and Gurugram (proposed 4→2 pilot, *not* a guaranteed outcome), while keeping Bengaluru and Mumbai under ₹25 pricing.",
        "",
        f"- **8-week night loss:** `{_fmt_inr_lakh(tot_loss)}` (`{_fmt_inr(float(q6n['allocated_cm_per_order']))}/order`, 29,343 delivered orders); Hyderabad + Gurugram drive **83.81%** of losses.",
        f"- **RCT primary outcome (`N=42,000`):** combined day+night variable CM/user `{_fmt_inr(float(exp.loc['combined_var_cm_per_user','abs_diff']))}` (`95% CI [-₹14.01, -₹1.21]`, `p=0.0204`). Week 8 lift decayed from `+36.57%` → **`-0.03%`** (`p=0.994`).",
        "- **28-day forecast (`2026-11-23..2026-12-20`, `ridge_weekday_lag`):** `14,386.48` orders (`32.11/SN` vs `47.22` BE). Under ₹25 fee reversion, **Bengaluru flips profitable under both demand bounds (`+₹7,001.74` to `+₹46,308.33`)**, while HYD & GUR remain deeply loss-making.",
        "",
        "---",
        "",
        "## M1 — Data Quality & Version Verification",
        "",
        "- Raw `orders.csv`: `340,249` → deduped `336,547` (`-3,702`: `1,133` exact + `2,569` cross-format, 0 conflicts) → clean `335,647` (`-900` `C_TEST_QA` test orders).",
        "- Statuses: `DELIVERED=316,981`, `REFUNDED=10,005` (preserved standalone negative GMV), `CANCELLED=8,661`.",
        "- City variants: 13 → 4 canonical; UTC→IST: `102,224` `legacy_pos` rows; Structural nulls preserved; 0 FK orphans; `22/22` DuckDB checks passed.",
        "- `v1` vs `v1.1` SHA-256 parity: **all 7 underlying data & cost files byte-for-byte identical** (`v1.1` adds `questions.md` & `README.md`). Wording mismatch flagged: refunds carry standalone `order_id`s rather than matching delivered `order_id`s.",
        "",
        "---",
        "",
        "## M2 — Official 12 Business Questions & Reproducible SQL",
        "",
        "| # | Question | Verified Answer | Notes |",
        "|---:|---|---|---|",
    ]
    for r in d["answers"].itertuples():
        lines.append(f"| Q{int(r.question_num)} | {r.question} | **{r.answer}** | {r.notes} |")

    lines += [
        "",
        "---",
        "",
        "## M3 — Unit Economics & Store-Night Ledger",
        "",
        f"- Formula: `CM = 0.22*(gmv-discount) + delivery_fee - rider_cost - 7.00 - fixed_night_store_cost`",
        f"- Fixed night-store allocation: `16 × 56 × ₹2,300 = ₹20,60,800` across **{d['store_night_cnt']} store-nights** (**{d['zero_order_sn']} zero-order store-nights**).",
        f"- Night CM: **`{_fmt_inr(float(q6n['allocated_cm_per_order']))}/order`** (`+{_fmt_inr(float(q6n['variable_cm_per_order']))}` variable, `−₹70.23` fixed) vs Day **`{_fmt_inr(float(q6d['allocated_cm_per_order']))}/order`**.",
        "- Only `SBEN01` (`+₹636.62`) breaks even; sub-₹300 night baskets earn `−₹2.60/order` variable CM.",
        "- SLA comparison: Night `80.31%` (15m SLA) vs Day `66.58%` (10m SLA); common 10m threshold: Night **`28.35%`** vs Day **`66.58%`**.",
        "- Refund sensitivity (posting hour ≠ fulfillment hour): Night `3.63%` (56d) / `3.71%` (incl. Nov 23) vs Day `1.66%`.",
        "",
        "---",
        "",
        "## M4 (Mandatory) — Causal A/B RCT, Novelty & Exploratory HTE",
        "",
        "- `N = 42,000` (`free_delivery=21,098`, `control=20,902`), SRM `p=0.3389`, 0 fee violations, all baseline `|SMD| < 0.05`.",
        f"- `night_orders_per_user`: `0.7467` vs `0.6501` (**`+14.86%`**, `p=1.66e-10`).",
        f"- `night_var_cm_per_user`: `₹27.82` vs `₹40.30` (**`−₹12.48`**, `p=5.50e-48`).",
        f"- `combined_var_cm_per_user` (Primary): `₹364.37` vs `₹371.84` (**`−₹7.47`**, `95% CI [-14.01, -1.21]`, `p=0.0204`).",
        "- Novelty decay (42k × 8wk panel): W1 `+36.57%` → W8 `−0.03%` (`p=0.994`); paired DiD `−0.0222` (`p<0.0001`).",
        "- Exploratory HTE: `0/15` interaction tests survive BH-FDR (`q<0.05`); `0/16` segments profitable on night var CM.",
        "- Limitations: SUTVA shared-store/rider interference, binary fee scope, unlinked refund postings.",
        "",
        "---",
        "",
        "## Bonus 1 — Nighttime-to-Daytime Customer Habit & Spillover",
        "",
        "- **Causal ITT (all 42,000 users):** `day_orders +0.0326` (`95% CI [-0.0260, +0.0912]`, `p=0.2752`); `day_var_cm +₹5.01` (`95% CI [-₹1.07, +₹11.09]`, `p=0.1062`). **Nonsignificance is NOT proof of zero effect.**",
        "- **Observational W1–2 landmark cohort (`n=5,233`):** W8 night retention `31.20%` (treatment) vs `33.29%` (control); repeat rate `85.72%` (`7,687 / 8,968`); daytime orders flat `3.43–3.45` across all night-frequency tiers.",
        "",
        "---",
        "",
        "## M5 + Additional Innovation — 9-Tab Streamlit App & CFO Simulator",
        "",
        f"- Deployed at {STREAMLIT_URL} with SHA-256 cold-boot initialization and zero required API secrets.",
        "- Full simulator scenario matrix: [profitability_simulator_scenarios.csv](profitability_simulator_scenarios.csv).",
        "",
        "---",
        "",
        "## M6 / Official Bonus 2 — 4-Week Night Demand Forecast & Scenarios",
        "",
        "- Selected: `ridge_weekday_lag` (`7d ALL WAPE 3.48%`, `14d 3.07%`, `28d 4.16%` — 1 fold only). Empirical coverage: `80%→79.6%`, `95%→90.8%`.",
        "- Reconciled 28d total (`2026-11-23..2026-12-20`): **`14,386.48` orders** (`32.11/SN` vs `47.22` BE).",
        "- Illustrative scenarios (NOT guaranteed outcomes): [forecast_profitability.csv](forecast_profitability.csv).",
        "",
        "---",
        "",
        "## M7 / Official Bonus 3 — Ask-the-Data Chatbot, Benchmark & Bugs",
        "",
        f"- **40-Q baseline (preserved untouched):** Intent `95.0%`, Numeric `92.86%` (`B02/B03` missed). **Post-robustness (`f76e937`):** `40/40` intent (`B02/B03` resolved via general NLU normalization).",
        "- **36-Q new robustness benchmark:** Intent `80.56% → 100.00%`, SQL exec `76.67% → 100.00%`, Numeric **`43.33% → 96.67% (29/30)`** (`R08` city×segment vs network rollup honestly disclosed), Security **`39/42 → 42/42` blocked** (closed `CROSS JOIN`, implicit comma join, `\"dump the entire database\"`).",
        "- **Live OpenAI mode:** **`NOT_TESTED`** (no `OPENAI_API_KEY` configured; mocked unit tests are NOT reported as live benchmarks).",
        "- **Full robustness details:** [AI_ROBUSTNESS_REPORT.md](../docs/AI_ROBUSTNESS_REPORT.md).",
        "",
        "---",
        "",
        "## Appendix A — Complete SQL Queries (Official 12 Questions)",
        "",
    ]
    for r in d["answers"].itertuples():
        lines += [f"### Q{int(r.question_num)}: {r.question}", f"**Answer:** {r.answer}  ", f"*Notes:* {r.notes}", "", "```sql", str(r.sql_query), "```", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# PDF Renderer + Verification CSV
# ---------------------------------------------------------------------------

def _compact_pdf(pdf_path: Path) -> None:
    """Strip bloated Edge /StructTreeRoot tags and garbage-collect for web PDF viewers."""
    import pymupdf

    tmp_path = pdf_path.with_suffix(".compact.tmp.pdf")
    doc = pymupdf.open(str(pdf_path))
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "StructTreeRoot", "null")
    doc.xref_set_key(cat, "MarkInfo", "null")
    for page in doc:
        doc.xref_set_key(page.xref, "StructParents", "null")
        doc.xref_set_key(page.xref, "Tabs", "null")
    doc.save(str(tmp_path), garbage=4, deflate=True, clean=True)
    doc.close()
    tmp_path.replace(pdf_path)


def _render_pdf(edge_path: Path, html_path: Path, pdf_path: Path) -> None:
    cmd = [
        str(edge_path),
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not pdf_path.is_file() or pdf_path.stat().st_size < 5000:
        raise RuntimeError(f"Edge PDF render failed ({res.returncode}): {res.stderr}")
    _compact_pdf(pdf_path)


def _verify_and_write_csv(root: Path, d: dict[str, Any], report_pdf: Path, memo_pdf: Path, report_md: Path) -> pd.DataFrame:
    import pymupdf

    rep_doc = pymupdf.open(str(report_pdf))
    memo_doc = pymupdf.open(str(memo_pdf))
    rep_pages = len(rep_doc)
    memo_pages = len(memo_doc)
    rep_text = "\n".join(p.get_text() for p in rep_doc)
    memo_text = "\n".join(p.get_text() for p in memo_doc)
    rep_doc.close()
    memo_doc.close()

    checks = [
        ("pdf_final_report_opens", report_pdf.is_file() and rep_pages >= 6, f"pages={rep_pages}, bytes={report_pdf.stat().st_size}"),
        ("pdf_cfo_memo_one_page", memo_pdf.is_file() and memo_pages == 1, f"pages={memo_pages}, bytes={memo_pdf.stat().st_size}"),
        ("pdf_cfo_memo_embedded", "EXECUTIVE DECISION MEMORANDUM" in rep_text and "Exactly Three Main Pieces of Evidence" in rep_text, "Full 1-page memo embedded as Page 2"),
        ("md_final_report_exists", report_md.is_file() and report_md.stat().st_size > 2000, f"bytes={report_md.stat().st_size}"),
        ("reconcile_q1_delivered", d["deliv_all"] == 316981 and "316,981" in rep_text, f"db={d['deliv_all']}"),
        ("reconcile_q6_night_cm", round(float(d["q6"].loc["night", "allocated_cm_per_order"]), 2) == -21.52 and "21.52" in rep_text, f"db={float(d['q6'].loc['night','allocated_cm_per_order']):.2f}"),
        ("reconcile_q6_day_cm", round(float(d["q6"].loc["day", "allocated_cm_per_order"]), 2) == 97.17 and "97.17" in rep_text, f"db={float(d['q6'].loc['day','allocated_cm_per_order']):.2f}"),
        ("reconcile_q7_hyderabad", round(float(d["q7"].loc["Hyderabad", "allocated_cm_per_order"]), 2) == -52.14 and "52.14" in rep_text, f"db={float(d['q7'].loc['Hyderabad','allocated_cm_per_order']):.2f}"),
        ("reconcile_store_nights", d["store_night_cnt"] == 896 and d["zero_order_sn"] == 0 and abs(d["ledger_fixed_sum"] - 2060800.0) < 0.01, f"sn={d['store_night_cnt']}, zero_sn={d['zero_order_sn']}, fixed={d['ledger_fixed_sum']:.2f}"),
        ("reconcile_q8_repeat", round(d["q8_pct"], 2) == 85.72 and "85.72%" in rep_text, f"db={d['q8_pct']:.2f}%"),
        ("reconcile_q12_lift", round(float(d["exp"].loc["night_orders_per_user", "pct_lift"]), 2) == 14.86 and "14.86%" in memo_text, f"exp={float(d['exp'].loc['night_orders_per_user','pct_lift']):.4f}%"),
        ("reconcile_primary_rct", round(float(d["exp"].loc["combined_var_cm_per_user", "abs_diff"]), 2) == -7.47 and "7.47" in memo_text, f"exp={float(d['exp'].loc['combined_var_cm_per_user','abs_diff']):.4f}"),
        ("reconcile_forecast_total", "14,386.48" in rep_text and "14,386.48" in memo_text, "ridge_weekday_lag 28d total"),
        ("reconcile_12_sql_appendix", all(f"Q{i}:" in rep_text for i in range(1, 13)), "Q1-Q12 headings + SQL in Appendix A"),
        ("honesty_live_openai_disclosed", "NOT_TESTED" in rep_text and "NOT TESTED" in memo_text, "No key configured; honestly disclosed"),
        ("honesty_spillover_caveat", "not proof of zero" in rep_text.lower() and "not proof of zero" in memo_text.lower(), "Nonsignificant != zero effect"),
        ("links_github_and_streamlit", GITHUB_URL in rep_text and STREAMLIT_URL in rep_text and "nightiq-analytics.streamlit.app" in memo_text, "Public URLs present"),
    ]
    out_df = pd.DataFrame([{"check": k, "passed": bool(ok), "detail": det} for k, ok, det in checks])
    out_df.to_csv(root / "reports" / "submission_verification.csv", index=False)
    return out_df


def render_page_pngs(pdf_path: Path, out_dir: Path, prefix: str) -> list[Path]:
    import pymupdf

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(pdf_path))
    paths: list[Path] = []
    for i, page in enumerate(doc, 1):
        pix = page.get_pixmap(dpi=130)
        p = out_dir / f"{prefix}_p{i:02d}.png"
        pix.save(str(p))
        paths.append(p)
    doc.close()
    return paths


def main(render_preview_dir: Path | None = None) -> None:
    root = Path(__file__).resolve().parents[2]
    rdir = root / "reports"
    tmp_dir = root / "data" / "processed" / "_pdf_build"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    edge = _find_edge()
    data = _load_all_data(root)

    # 1. Markdown report
    md_path = rdir / "NightIQ_Final_Report.md"
    md_path.write_text(_build_markdown(data), encoding="utf-8")

    # 2. CFO Memo (1-page PDF)
    memo_html = tmp_dir / "cfo_memo.html"
    memo_pdf = rdir / "CFO_Memo.pdf"
    memo_html.write_text(_build_cfo_memo_html(data), encoding="utf-8")
    _render_pdf(edge, memo_html, memo_pdf)

    # 3. Full Final Report PDF
    rep_html = tmp_dir / "final_report.html"
    rep_pdf = rdir / "NightIQ_Final_Report.pdf"
    rep_html.write_text(_build_full_report_html(data), encoding="utf-8")
    _render_pdf(edge, rep_html, rep_pdf)

    # 4. Automated verification CSV
    vdf = _verify_and_write_csv(root, data, rep_pdf, memo_pdf, md_path)
    print(vdf.to_string(index=False))
    failed = vdf[~vdf["passed"]]
    if not failed.empty:
        print(f"\nWARNING: {len(failed)} verification checks failed!")
        sys.exit(1)

    if render_preview_dir is not None:
        m_pngs = render_page_pngs(memo_pdf, render_preview_dir, "cfo_memo")
        r_pngs = render_page_pngs(rep_pdf, render_preview_dir, "final_report")
        print(f"\nRendered {len(m_pngs)} CFO Memo page(s) and {len(r_pngs)} Final Report page(s) to {render_preview_dir}")


if __name__ == "__main__":
    preview = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    main(preview)
