"""
RetailIQ Food Sales Forecasting Service (Machine Learning).
Trains and compares 5 Scikit-learn regression models on monthly food sales
(by category, specific product, or entire store) and predicts future months
with uncertainty bounds.
"""
import datetime
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Lasso, LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.tree import DecisionTreeRegressor

from backend.database.database import get_connection

MODEL_REGISTRY = {
    "ridge": {
        "display_name": "Ridge Regression (L2)",
        "description": "Regularized linear model handling trend and seasonality smoothly.",
    },
    "linear": {
        "display_name": "Multiple Linear Regression",
        "description": "Ordinary Least Squares on time trend, cyclical month encoding, and lag-1 sales.",
    },
    "lasso": {
        "display_name": "Lasso Regression (L1)",
        "description": "L1-regularized linear model with automatic feature shrinkage.",
    },
    "random_forest": {
        "display_name": "Random Forest Regressor",
        "description": "Ensemble of decision trees capturing non-linear seasonal demand spikes.",
    },
    "decision_tree": {
        "display_name": "Decision Tree Regressor",
        "description": "Interpretable tree model learning seasonal and lag thresholds.",
    },
}


def _build_model(model_key: str):
    if model_key == "linear":
        return LinearRegression()
    if model_key == "ridge":
        return Ridge(alpha=1.5)
    if model_key == "lasso":
        return Lasso(alpha=1.0, max_iter=10000)
    if model_key == "random_forest":
        return RandomForestRegressor(n_estimators=60, max_depth=5, random_state=42)
    if model_key == "decision_tree":
        return DecisionTreeRegressor(max_depth=4, random_state=42)
    raise ValueError(f"Unknown model key: {model_key}")


def _load_monthly_series(product_id: Optional[str] = None, category: Optional[str] = None) -> pd.DataFrame:
    conn = get_connection()
    where = ["1=1"]
    params = []
    if product_id:
        where.append("oi.product_id = ?")
        params.append(product_id)
    elif category and category != "ALL":
        where.append("p.category = ?")
        params.append(category)

    df = pd.read_sql_query(
        f"""
        SELECT o.year, o.month,
               SUM(oi.quantity) AS units_sold,
               ROUND(SUM(oi.line_total), 2) AS revenue
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE {' AND '.join(where)}
        GROUP BY o.year, o.month
        ORDER BY o.year ASC, o.month ASC;
        """,
        conn,
        params=params,
    )
    conn.close()
    if df.empty:
        return df

    df["period"] = df.apply(lambda r: f"{int(r['year'])}-{int(r['month']):02d}", axis=1)
    df["t"] = np.arange(len(df), dtype=float)
    df["sin_m"] = np.sin(2 * np.pi * df["month"] / 12.0)
    df["cos_m"] = np.cos(2 * np.pi * df["month"] / 12.0)
    df["is_festive"] = df["month"].isin([10, 11, 12]).astype(float)
    df["lag_1"] = df["revenue"].shift(1).bfill()
    df["rolling_3"] = df["revenue"].rolling(3, min_periods=1).mean()
    return df


FEATURE_COLS = ["t", "sin_m", "cos_m", "is_festive", "lag_1", "rolling_3"]


def forecast_sales(
    model_key: str = "ridge",
    horizon_months: int = 6,
    product_id: Optional[str] = None,
    category: Optional[str] = None,
) -> dict:
    """
    Train selected ML model on monthly revenue, evaluate all 5 models on a
    time-ordered holdout split, and forecast the next `horizon_months` months.
    """
    if model_key not in MODEL_REGISTRY:
        model_key = "ridge"
    horizon_months = max(1, min(int(horizon_months), 12))

    df = _load_monthly_series(product_id=product_id, category=category)
    if len(df) < 8:
        return {"error": "Not enough historical monthly data to train forecasting model."}

    X = df[FEATURE_COLS].values
    y = df["revenue"].values
    avg_unit_price = float(df["revenue"].sum() / max(df["units_sold"].sum(), 1))

    # Time-ordered 75/25 train/test split for honest evaluation
    split_idx = max(6, int(len(df) * 0.75))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    evaluations = []
    for mk, meta in MODEL_REGISTRY.items():
        m = _build_model(mk)
        m.fit(X_train, y_train)
        preds = np.maximum(0.0, m.predict(X_test))
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        r2 = float(r2_score(y_test, preds)) if len(y_test) > 1 else 0.0
        evaluations.append({
            "model_key": mk,
            "display_name": meta["display_name"],
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "r2_score": round(r2, 3),
        })

    evaluations.sort(key=lambda e: e["rmse"])
    selected_eval = next(e for e in evaluations if e["model_key"] == model_key)

    # Fit chosen model on full historical series for best forward forecast
    model = _build_model(model_key)
    model.fit(X, y)
    fitted = np.maximum(0.0, model.predict(X))
    residual_std = float(np.std(y - fitted)) if len(y) > 2 else float(np.mean(y) * 0.08)

    last_year = int(df["year"].iloc[-1])
    last_month = int(df["month"].iloc[-1])
    last_t = float(df["t"].iloc[-1])
    recent_revs = list(y[-3:])

    forecast_rows = []
    cur_yr, cur_mo = last_year, last_month
    for step in range(1, horizon_months + 1):
        cur_mo += 1
        if cur_mo > 12:
            cur_mo = 1
            cur_yr += 1
        t_val = last_t + step
        sin_m = float(np.sin(2 * np.pi * cur_mo / 12.0))
        cos_m = float(np.cos(2 * np.pi * cur_mo / 12.0))
        festive = 1.0 if cur_mo in (10, 11, 12) else 0.0
        lag_1 = float(recent_revs[-1])
        roll_3 = float(np.mean(recent_revs[-3:]))

        x_next = np.array([[t_val, sin_m, cos_m, festive, lag_1, roll_3]])
        pred_rev = max(0.0, float(model.predict(x_next)[0]))
        band = residual_std * (1.0 + 0.12 * step)
        pred_units = max(1, int(round(pred_rev / avg_unit_price)))

        recent_revs.append(pred_rev)
        forecast_rows.append({
            "period": f"{cur_yr}-{cur_mo:02d}",
            "year": cur_yr,
            "month": cur_mo,
            "predicted_revenue": round(pred_rev, 2),
            "lower_bound": round(max(0.0, pred_rev - band), 2),
            "upper_bound": round(pred_rev + band, 2),
            "predicted_units": pred_units,
        })

    # Log first forecasted period in predictions table
    target_type = "product" if product_id else ("category" if category and category != "ALL" else "store")
    target_id = product_id or (category if category and category != "ALL" else "ALL_FOOD")
    try:
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO predictions (
                target_type, target_id, model_name, forecast_period,
                predicted_revenue, predicted_units, mae, rmse, r2_score, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                target_type,
                target_id,
                MODEL_REGISTRY[model_key]["display_name"],
                forecast_rows[0]["period"],
                forecast_rows[0]["predicted_revenue"],
                forecast_rows[0]["predicted_units"],
                selected_eval["mae"],
                selected_eval["rmse"],
                selected_eval["r2_score"],
                datetime.datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass

    historical = [
        {
            "period": row["period"],
            "actual_revenue": round(float(row["revenue"]), 2),
            "fitted_revenue": round(float(fitted[i]), 2),
            "units_sold": int(row["units_sold"]),
        }
        for i, (_, row) in enumerate(df.iterrows())
    ]

    return {
        "target_type": target_type,
        "target_id": target_id,
        "model_key": model_key,
        "model_name": MODEL_REGISTRY[model_key]["display_name"],
        "horizon_months": horizon_months,
        "metrics": selected_eval,
        "model_comparison": evaluations,
        "historical": historical,
        "forecast": forecast_rows,
        "projected_total_revenue": round(sum(r["predicted_revenue"] for r in forecast_rows), 2),
    }
