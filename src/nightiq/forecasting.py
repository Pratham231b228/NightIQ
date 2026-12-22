"""Official 4-week night demand forecasting & rolling-origin backtest pipeline (Day 5, Session 1).

Uses strictly DELIVERED orders placed 00:00-03:59 IST across the 56 complete
post-launch days (2026-09-28 through 2026-11-22), excluding all refund postings
and trailing 2026-11-23. Forecasts 28 days: 2026-11-23 through 2026-12-20
(bottom-up reconciled: ALL = exact sum of 4 cities).

Models compared on chronological rolling-origin splits (7d, 14d, 28d):
1. seasonal_naive_7d       — repeats last observed 7-day cycle (no trend extrapolation)
2. ets_simple_level        — Simple Exponential Smoothing (level only, no unbounded trend)
3. ets_additive_weekly     — Holt-Winters additive weekly seasonality (trend=None)
4. ridge_weekday_lag       — Ridge regression on weekday dummies + lag_1, lag_7, roll7_mean
                             (recursive step-by-step prediction, strictly zero future leakage)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from sklearn.linear_model import Ridge
from statsmodels.tsa.holtwinters import ExponentialSmoothing, SimpleExpSmoothing
from statsmodels.tsa.stattools import adfuller

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import LAUNCH_END, LAUNCH_START

FORECAST_START = "2026-11-23"
FORECAST_END = "2026-12-20"
FORECAST_HORIZON = 28

MODEL_NAMES: tuple[str, ...] = (
    "seasonal_naive_7d",
    "ets_simple_level",
    "ets_additive_weekly",
    "ridge_weekday_lag",
)

# Feasible chronological rolling origins within 56-day series (train_end_idx = exclusive end index)
BACKTEST_ORIGINS: dict[int, tuple[int, ...]] = {
    7: (28, 35, 42, 49),   # 4 folds x 7 days
    14: (28, 35, 42),      # 3 folds x 14 days
    28: (28,),             # 1 fold x 28 days (explicitly limited validation)
}


def load_daily_night_series(project_root: Path | None = None) -> pd.DataFrame:
    """Load complete 56-day x 4-city daily DELIVERED night orders (zero refund postings)."""
    paths = PipelinePaths.from_root(project_root)
    con = duckdb.connect(str(paths.processed_dir / DB_FILENAME), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)
        raw = con.execute(
            f"""
            SELECT
                order_date_ist,
                city,
                COUNT(DISTINCT order_id) AS delivered_orders
            FROM v_delivered_orders
            WHERE is_night_order = TRUE
              AND order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}'
            GROUP BY order_date_ist, city
            ORDER BY order_date_ist, city;
            """
        ).df()
        cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM stores WHERE night_enabled ORDER BY city;").fetchall()]
    finally:
        con.close()

    dates = pd.date_range(LAUNCH_START, LAUNCH_END, freq="D").strftime("%Y-%m-%d").tolist()
    spine = pd.MultiIndex.from_product([dates, cities], names=["order_date_ist", "city"]).to_frame(index=False)
    df = spine.merge(raw, on=["order_date_ist", "city"], how="left")
    df["delivered_orders"] = df["delivered_orders"].fillna(0).astype(float)
    df["date"] = pd.to_datetime(df["order_date_ist"])
    df["day_of_week"] = df["date"].dt.day_of_week.astype(int)
    return df.sort_values(["city", "date"]).reset_index(drop=True)


def _forecast_seasonal_naive(y_train: np.ndarray, horizon: int) -> np.ndarray:
    last_week = y_train[-7:]
    preds = np.array([last_week[i % 7] for i in range(horizon)], dtype=np.float64)
    return np.clip(preds, 0.0, None)


def _forecast_ets_level(y_train: np.ndarray, horizon: int) -> np.ndarray:
    try:
        fit = SimpleExpSmoothing(y_train, initialization_method="estimated").fit(optimized=True)
        preds = np.asarray(fit.forecast(horizon), dtype=np.float64)
    except Exception:
        preds = np.full(horizon, float(np.mean(y_train[-14:])), dtype=np.float64)
    return np.clip(preds, 0.0, None)


def _forecast_ets_weekly(y_train: np.ndarray, horizon: int) -> np.ndarray:
    if len(y_train) < 14:
        return _forecast_ets_level(y_train, horizon)
    try:
        fit = ExponentialSmoothing(
            y_train,
            trend=None,
            seasonal="add",
            seasonal_periods=7,
            initialization_method="estimated",
        ).fit(optimized=True)
        preds = np.asarray(fit.forecast(horizon), dtype=np.float64)
    except Exception:
        preds = _forecast_seasonal_naive(y_train, horizon)
    return np.clip(preds, 0.0, None)


def _build_lag_features_row(history: list[float], dow: int) -> np.ndarray:
    # Strictly uses past observations (up to t-1) — zero future leakage
    lag1 = history[-1]
    lag7 = history[-7] if len(history) >= 7 else float(np.mean(history))
    roll7 = float(np.mean(history[-7:])) if len(history) >= 7 else float(np.mean(history))
    dow_ohe = [1.0 if d == dow else 0.0 for d in range(6)]  # drop 1 reference day
    return np.array([lag1, lag7, roll7, *dow_ohe], dtype=np.float64)


def _forecast_ridge_lag(y_train: np.ndarray, dow_train: np.ndarray, horizon: int) -> np.ndarray:
    if len(y_train) < 14:
        return _forecast_ets_level(y_train, horizon)
    X_rows, y_rows = [], []
    for t in range(7, len(y_train)):
        hist = y_train[:t].tolist()
        X_rows.append(_build_lag_features_row(hist, int(dow_train[t])))
        y_rows.append(float(y_train[t]))
    X_mat = np.vstack(X_rows)
    y_vec = np.array(y_rows, dtype=np.float64)

    model = Ridge(alpha=5.0, random_state=42)
    model.fit(X_mat, y_vec)

    # Recursive multi-step forecast (strictly appends each predicted value, never touches future actuals)
    hist_ext = y_train.tolist()
    last_dow = int(dow_train[-1])
    preds = []
    for h in range(1, horizon + 1):
        dow_h = (last_dow + h) % 7
        x_h = _build_lag_features_row(hist_ext, dow_h).reshape(1, -1)
        p_h = max(0.0, float(model.predict(x_h)[0]))
        preds.append(p_h)
        hist_ext.append(p_h)
    return np.array(preds, dtype=np.float64)


def _predict_model(model_name: str, y_train: np.ndarray, dow_train: np.ndarray, horizon: int) -> np.ndarray:
    if model_name == "seasonal_naive_7d":
        return _forecast_seasonal_naive(y_train, horizon)
    if model_name == "ets_simple_level":
        return _forecast_ets_level(y_train, horizon)
    if model_name == "ets_additive_weekly":
        return _forecast_ets_weekly(y_train, horizon)
    if model_name == "ridge_weekday_lag":
        return _forecast_ridge_lag(y_train, dow_train, horizon)
    raise ValueError(f"Unknown model_name: {model_name}")


def _metrics(actual: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    err = actual - pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(math.sqrt(np.mean(err ** 2)))
    denom = float(np.sum(np.abs(actual)))
    wape = float(np.sum(np.abs(err)) / denom * 100.0) if denom > 0 else float("nan")
    return {"mae": mae, "rmse": rmse, "wape_pct": wape}


def run_backtests(daily_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Chronological rolling-origin backtests at 7, 14, and 28-day horizons."""
    cities = sorted(daily_df["city"].unique())
    detail_rows: list[dict[str, Any]] = []

    for horizon, origins in BACKTEST_ORIGINS.items():
        for origin in origins:
            for model_name in MODEL_NAMES:
                for city in cities:
                    cdf = daily_df.loc[daily_df["city"] == city].sort_values("date").reset_index(drop=True)
                    y_tr = cdf["delivered_orders"].to_numpy(dtype=np.float64)[:origin]
                    dow_tr = cdf["day_of_week"].to_numpy(dtype=int)[:origin]
                    y_te = cdf["delivered_orders"].to_numpy(dtype=np.float64)[origin : origin + horizon]
                    te_dates = cdf["order_date_ist"].iloc[origin : origin + horizon].tolist()
                    preds = _predict_model(model_name, y_tr, dow_tr, horizon)
                    for step_idx, (dt_str, act, pr) in enumerate(zip(te_dates, y_te, preds), start=1):
                        detail_rows.append(
                            {
                                "horizon_days": horizon,
                                "train_end_idx": origin,
                                "step": step_idx,
                                "order_date_ist": dt_str,
                                "model": model_name,
                                "city": city,
                                "actual": float(act),
                                "predicted": float(pr),
                                "residual": float(act - pr),
                            }
                        )

    detail_df = pd.DataFrame(detail_rows)

    # Bottom-up network reconciliation inside backtest for ALL series
    net_df = (
        detail_df.groupby(["horizon_days", "train_end_idx", "step", "order_date_ist", "model"], as_index=False)
        .agg(actual=("actual", "sum"), predicted=("predicted", "sum"))
    )
    net_df["city"] = "ALL"
    net_df["residual"] = net_df["actual"] - net_df["predicted"]
    full_detail = pd.concat([detail_df, net_df[detail_df.columns]], ignore_index=True)

    summary_rows: list[dict[str, Any]] = []
    for (horizon, model_name, city), grp in full_detail.groupby(["horizon_days", "model", "city"]):
        m = _metrics(grp["actual"].to_numpy(), grp["predicted"].to_numpy())
        summary_rows.append(
            {
                "horizon_days": int(horizon),
                "model": str(model_name),
                "city": str(city),
                "n_folds": int(len(BACKTEST_ORIGINS[int(horizon)])),
                "n_obs": int(len(grp)),
                "mae": round(m["mae"], 2),
                "rmse": round(m["rmse"], 2),
                "wape_pct": round(m["wape_pct"], 2),
            }
        )
    summary_df = pd.DataFrame(summary_rows).sort_values(["horizon_days", "city", "wape_pct"]).reset_index(drop=True)
    return full_detail, summary_df


def run_diagnostics(daily_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for city in sorted(daily_df["city"].unique()):
        y = daily_df.loc[daily_df["city"] == city, "delivered_orders"].to_numpy(dtype=np.float64)
        adf_stat, adf_p, *_ = adfuller(y, autolag="AIC")
        dow_means = daily_df.loc[daily_df["city"] == city].groupby("day_of_week")["delivered_orders"].mean()
        rows.append(
            {
                "city": city,
                "n_days": len(y),
                "mean_daily_orders": round(float(np.mean(y)), 2),
                "std_daily_orders": round(float(np.std(y, ddof=1)), 2),
                "last_28d_mean": round(float(np.mean(y[-28:])), 2),
                "adf_statistic": round(float(adf_stat), 4),
                "adf_p_value": round(float(adf_p), 4),
                "stationary_5pct": bool(adf_p < 0.05),
                "dow_range_orders": round(float(dow_means.max() - dow_means.min()), 2),
            }
        )
    return pd.DataFrame(rows)


def _select_best_model(summary_df: pd.DataFrame) -> str:
    # Select model with lowest average WAPE across ALL-city 7d, 14d, 28d backtests (tie-break by city-avg WAPE)
    all_net = summary_df.loc[summary_df["city"] == "ALL"].groupby("model", as_index=False).agg(
        avg_all_wape=("wape_pct", "mean"), avg_all_rmse=("rmse", "mean")
    )
    city_avg = summary_df.loc[summary_df["city"] != "ALL"].groupby("model", as_index=False).agg(
        avg_city_wape=("wape_pct", "mean")
    )
    rank = all_net.merge(city_avg, on="model").sort_values(["avg_city_wape", "avg_all_wape", "avg_all_rmse"])
    return str(rank.iloc[0]["model"])


def run_forecasting_pipeline(project_root: Path | None = None) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    daily_df = load_daily_night_series(paths.project_root)
    diag_df = run_diagnostics(daily_df)
    bt_detail_df, bt_summary_df = run_backtests(daily_df)
    best_model = _select_best_model(bt_summary_df)

    # Load canonical Q7 break-even thresholds (orders/store-night, 4 enabled stores/city)
    q7_df = pd.read_csv(paths.reports_dir / "q7_canonical_city_night.csv")
    be_map = dict(zip(q7_df["city"], q7_df["breakeven_orders_per_store_night"]))
    total_orders_q7 = float(q7_df["night_delivered_orders"].sum())
    overall_be = float(2300.0 / (q7_df["total_variable_cm_inr"].sum() / total_orders_q7))
    be_map["ALL"] = round(overall_be, 2)

    # Residual SD per city from selected model's backtest (use 14d + 7d + 28d residuals; fallback global SD)
    sel_bt = bt_detail_df.loc[bt_detail_df["model"] == best_model]
    cov_rows: list[dict[str, Any]] = []
    sigma_map: dict[str, float] = {}
    for city in sorted(daily_df["city"].unique()):
        c_res = sel_bt.loc[sel_bt["city"] == city, "residual"].to_numpy(dtype=np.float64)
        sigma = float(np.std(c_res, ddof=1))
        sigma_map[city] = sigma
        # Empirical backtest coverage check for 80% (z=1.2816) and 95% (z=1.96) bands
        cov80 = float(np.mean(np.abs(c_res) <= 1.2816 * sigma) * 100.0)
        cov95 = float(np.mean(np.abs(c_res) <= 1.96 * sigma) * 100.0)
        cov_rows.append(
            {
                "city": city,
                "model": best_model,
                "n_backtest_residuals": int(len(c_res)),
                "residual_sd_orders": round(sigma, 2),
                "empirical_cov_80_pct": round(cov80, 1),
                "empirical_cov_95_pct": round(cov95, 1),
            }
        )
    # Network ALL residual SD check
    all_res = sel_bt.loc[sel_bt["city"] == "ALL", "residual"].to_numpy(dtype=np.float64)
    all_sigma_emp = float(np.std(all_res, ddof=1))
    all_sigma_indep = math.sqrt(sum(v ** 2 for v in sigma_map.values()))
    cov_rows.append(
        {
            "city": "ALL",
            "model": best_model,
            "n_backtest_residuals": int(len(all_res)),
            "residual_sd_orders": round(all_sigma_emp, 2),
            "empirical_cov_80_pct": round(float(np.mean(np.abs(all_res) <= 1.2816 * all_sigma_emp) * 100.0), 1),
            "empirical_cov_95_pct": round(float(np.mean(np.abs(all_res) <= 1.96 * all_sigma_emp) * 100.0), 1),
        }
    )
    coverage_df = pd.DataFrame(cov_rows)

    # Generate official 28-day forecast: 2026-11-23 through 2026-12-20
    fc_dates = pd.date_range(FORECAST_START, FORECAST_END, freq="D")
    assert len(fc_dates) == FORECAST_HORIZON
    city_fc_rows: list[dict[str, Any]] = []
    for city in sorted(daily_df["city"].unique()):
        cdf = daily_df.loc[daily_df["city"] == city].sort_values("date").reset_index(drop=True)
        y_all = cdf["delivered_orders"].to_numpy(dtype=np.float64)
        dow_all = cdf["day_of_week"].to_numpy(dtype=int)
        preds = _predict_model(best_model, y_all, dow_all, FORECAST_HORIZON)
        sig = sigma_map[city]
        be = float(be_map[city])
        for h_idx, (dt, yhat) in enumerate(zip(fc_dates, preds), start=1):
            week_num = (h_idx - 1) // 7 + 1
            p025 = max(0.0, yhat - 1.96 * sig)
            p10 = max(0.0, yhat - 1.2816 * sig)
            p90 = yhat + 1.2816 * sig
            p975 = yhat + 1.96 * sig
            opsn = yhat / 4.0
            city_fc_rows.append(
                {
                    "order_date_ist": dt.strftime("%Y-%m-%d"),
                    "forecast_week": f"F-W{week_num}",
                    "horizon_day": h_idx,
                    "city": city,
                    "model": best_model,
                    "forecast_orders": round(float(yhat), 2),
                    "p025": round(float(p025), 2),
                    "p10": round(float(p10), 2),
                    "p90": round(float(p90), 2),
                    "p975": round(float(p975), 2),
                    "enabled_stores": 4,
                    "orders_per_store_night": round(float(opsn), 2),
                    "breakeven_orders_per_sn": round(be, 2),
                    "gap_to_breakeven_per_sn": round(float(opsn - be), 2),
                }
            )

    city_fc_df = pd.DataFrame(city_fc_rows)

    # Bottom-up reconciled network ALL rows (exact sum of 4 cities!)
    net_fc_rows: list[dict[str, Any]] = []
    for (dt_str, fw, hd), grp in city_fc_df.groupby(["order_date_ist", "forecast_week", "horizon_day"]):
        yhat_all = float(grp["forecast_orders"].sum())
        p025 = max(0.0, yhat_all - 1.96 * all_sigma_emp)
        p10 = max(0.0, yhat_all - 1.2816 * all_sigma_emp)
        p90 = yhat_all + 1.2816 * all_sigma_emp
        p975 = yhat_all + 1.96 * all_sigma_emp
        opsn_all = yhat_all / 16.0
        be_all = float(be_map["ALL"])
        net_fc_rows.append(
            {
                "order_date_ist": str(dt_str),
                "forecast_week": str(fw),
                "horizon_day": int(hd),
                "city": "ALL",
                "model": best_model,
                "forecast_orders": round(yhat_all, 2),
                "p025": round(p025, 2),
                "p10": round(p10, 2),
                "p90": round(p90, 2),
                "p975": round(p975, 2),
                "enabled_stores": 16,
                "orders_per_store_night": round(opsn_all, 2),
                "breakeven_orders_per_sn": round(be_all, 2),
                "gap_to_breakeven_per_sn": round(opsn_all - be_all, 2),
            }
        )
    forecast_daily_df = pd.concat([city_fc_df, pd.DataFrame(net_fc_rows)], ignore_index=True).sort_values(
        ["city", "order_date_ist"]
    ).reset_index(drop=True)

    # Weekly forecast summary (reconciled sum of daily forecasts!)
    weekly_fc_df = (
        forecast_daily_df.groupby(["forecast_week", "city"], as_index=False)
        .agg(
            start_date=("order_date_ist", "min"),
            end_date=("order_date_ist", "max"),
            days=("order_date_ist", "count"),
            forecast_orders=("forecast_orders", "sum"),
            avg_daily_orders=("forecast_orders", "mean"),
            avg_orders_per_store_night=("orders_per_store_night", "mean"),
            breakeven_orders_per_sn=("breakeven_orders_per_sn", "first"),
        )
    )
    weekly_fc_df["forecast_orders"] = weekly_fc_df["forecast_orders"].round(2)
    weekly_fc_df["avg_daily_orders"] = weekly_fc_df["avg_daily_orders"].round(2)
    weekly_fc_df["avg_orders_per_store_night"] = weekly_fc_df["avg_orders_per_store_night"].round(2)
    weekly_fc_df["gap_to_breakeven_per_sn"] = (
        weekly_fc_df["avg_orders_per_store_night"] - weekly_fc_df["breakeven_orders_per_sn"]
    ).round(2)

    # Export safe aggregate CSVs
    bt_summary_df.to_csv(paths.reports_dir / "forecast_model_comparison.csv", index=False)
    forecast_daily_df.to_csv(paths.reports_dir / "forecast_daily_28d.csv", index=False)
    weekly_fc_df.to_csv(paths.reports_dir / "forecast_weekly_summary.csv", index=False)
    diag_df.to_csv(paths.reports_dir / "forecast_diagnostics.csv", index=False)
    coverage_df.to_csv(paths.reports_dir / "forecast_interval_coverage.csv", index=False)

    # Build interactive Plotly chart (56d history + 28d forecast + 80%/95% PI bands + BE line)
    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
        vertical_spacing=0.14,
        horizontal_spacing=0.07,
    )
    for idx, city in enumerate(["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]):
        r = idx // 2 + 1
        c = idx % 2 + 1
        hist = daily_df.loc[daily_df["city"] == city].sort_values("order_date_ist")
        fc = forecast_daily_df.loc[forecast_daily_df["city"] == city].sort_values("order_date_ist")
        be_total = float(be_map[city]) * 4.0

        fig.add_trace(
            go.Scatter(
                x=hist["order_date_ist"],
                y=hist["delivered_orders"],
                name="Actual (56d)",
                mode="lines",
                line=dict(color="#94A3B8", width=1.8),
                showlegend=(idx == 0),
            ),
            row=r,
            col=c,
        )
        # 95% PI band
        fig.add_trace(
            go.Scatter(
                x=fc["order_date_ist"].tolist() + fc["order_date_ist"].tolist()[::-1],
                y=fc["p975"].tolist() + fc["p025"].tolist()[::-1],
                fill="toself",
                fillcolor="rgba(59,130,246,0.16)",
                line=dict(color="rgba(0,0,0,0)"),
                name="95% PI",
                showlegend=(idx == 0),
            ),
            row=r,
            col=c,
        )
        # 80% PI band
        fig.add_trace(
            go.Scatter(
                x=fc["order_date_ist"].tolist() + fc["order_date_ist"].tolist()[::-1],
                y=fc["p90"].tolist() + fc["p10"].tolist()[::-1],
                fill="toself",
                fillcolor="rgba(59,130,246,0.30)",
                line=dict(color="rgba(0,0,0,0)"),
                name="80% PI",
                showlegend=(idx == 0),
            ),
            row=r,
            col=c,
        )
        fig.add_trace(
            go.Scatter(
                x=fc["order_date_ist"],
                y=fc["forecast_orders"],
                name=f"Forecast ({best_model})",
                mode="lines",
                line=dict(color="#3B82F6", width=2.2),
                showlegend=(idx == 0),
            ),
            row=r,
            col=c,
        )
        fig.add_hline(
            y=be_total,
            line_dash="dash",
            line_color="#EF4444",
            annotation_text=f"BE: {be_total:.0f}/d",
            row=r,
            col=c,
        )
    fig.update_layout(
        title=f"NightIQ 28-Day Night Demand Forecast (2026-11-23 to 2026-12-20 · Model: {best_model})",
        height=700,
        margin=dict(l=48, r=24, t=72, b=64),
        legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"),
    )
    fig_path = paths.reports_dir / "figures" / "night_demand_forecast_28d.html"
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(fig_path, include_plotlyjs="cdn")

    return {
        "daily_df": daily_df,
        "diag_df": diag_df,
        "bt_detail_df": bt_detail_df,
        "bt_summary_df": bt_summary_df,
        "coverage_df": coverage_df,
        "forecast_daily_df": forecast_daily_df,
        "weekly_fc_df": weekly_fc_df,
        "best_model": best_model,
        "all_sigma_emp": round(all_sigma_emp, 2),
        "all_sigma_indep": round(all_sigma_indep, 2),
    }


if __name__ == "__main__":
    out = run_forecasting_pipeline()
    print("Selected best model:", out["best_model"])
    print("\n=== DIAGNOSTICS (56-DAY HISTORY) ===")
    print(out["diag_df"].to_string(index=False))
    print("\n=== BACKTEST MODEL COMPARISON (ALL NETWORK) ===")
    print(out["bt_summary_df"].loc[out["bt_summary_df"]["city"] == "ALL"].to_string(index=False))
    print("\n=== INTERVAL COVERAGE CHECK ===")
    print(out["coverage_df"].to_string(index=False))
    print("\n=== 28-DAY FORECAST SUMMARY BY CITY (2026-11-23..2026-12-20) ===")
    tot = out["forecast_daily_df"].groupby("city", as_index=False).agg(
        total_28d_orders=("forecast_orders", "sum"),
        avg_daily=("forecast_orders", "mean"),
        avg_opsn=("orders_per_store_night", "mean"),
        be_opsn=("breakeven_orders_per_sn", "first"),
        gap_opsn=("gap_to_breakeven_per_sn", "mean"),
    )
    print(tot.round(2).to_string(index=False))
