"""
RetailIQ Food Analytics Service.
Provides sales KPIs, monthly/category performance, best-selling products,
product catalog queries, and customer shopping behavior analytics.
"""
from typing import Optional
import pandas as pd

from backend.database.database import get_connection


def get_overview_kpis(year: Optional[int] = None, category: Optional[str] = None) -> dict:
    """Return high-level sales, order, customer, and best-seller KPIs."""
    conn = get_connection()
    where = ["1=1"]
    params = []
    if year:
        where.append("o.year = ?")
        params.append(year)
    if category:
        where.append("p.category = ?")
        params.append(category)
    clause = " AND ".join(where)

    summary = conn.execute(
        f"""
        SELECT
            COALESCE(SUM(oi.line_total), 0) AS total_revenue,
            COALESCE(SUM(oi.quantity), 0) AS total_units,
            COUNT(DISTINCT o.order_id) AS total_orders,
            COUNT(DISTINCT o.customer_id) AS active_customers,
            COALESCE(SUM(oi.quantity * (oi.unit_price - p.cost_price)), 0) AS gross_profit
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE {clause};
        """,
        params,
    ).fetchone()

    top_product = conn.execute(
        f"""
        SELECT p.product_id, p.product_name, p.category,
               SUM(oi.quantity) AS units_sold,
               ROUND(SUM(oi.line_total), 2) AS revenue
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE {clause}
        GROUP BY p.product_id
        ORDER BY revenue DESC
        LIMIT 1;
        """,
        params,
    ).fetchone()

    total_products = conn.execute("SELECT COUNT(*) FROM products;").fetchone()[0]
    conn.close()

    total_rev = float(summary["total_revenue"] or 0)
    total_orders = int(summary["total_orders"] or 0)
    total_units = int(summary["total_units"] or 0)
    gross_profit = float(summary["gross_profit"] or 0)

    return {
        "total_revenue": round(total_rev, 2),
        "gross_profit": round(gross_profit, 2),
        "profit_margin_pct": round((gross_profit / total_rev * 100.0), 1) if total_rev else 0.0,
        "total_orders": total_orders,
        "total_units": total_units,
        "active_customers": int(summary["active_customers"] or 0),
        "total_products": int(total_products),
        "avg_basket_value": round(total_rev / total_orders, 2) if total_orders else 0.0,
        "avg_items_per_order": round(total_units / total_orders, 2) if total_orders else 0.0,
        "best_seller": dict(top_product) if top_product else None,
    }


def get_monthly_sales(year: Optional[int] = None, category: Optional[str] = None) -> list:
    """Return monthly revenue, units sold, order count, and MoM growth."""
    conn = get_connection()
    where = ["1=1"]
    params = []
    if year:
        where.append("o.year = ?")
        params.append(year)
    if category:
        where.append("p.category = ?")
        params.append(category)

    rows = conn.execute(
        f"""
        SELECT o.year, o.month,
               ROUND(SUM(oi.line_total), 2) AS revenue,
               SUM(oi.quantity) AS units_sold,
               COUNT(DISTINCT o.order_id) AS orders
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE {' AND '.join(where)}
        GROUP BY o.year, o.month
        ORDER BY o.year ASC, o.month ASC;
        """,
        params,
    ).fetchall()
    conn.close()

    result = []
    prev_rev = None
    for r in rows:
        rev = float(r["revenue"])
        mom = round(((rev - prev_rev) / prev_rev) * 100.0, 1) if prev_rev else 0.0
        prev_rev = rev
        result.append({
            "period": f"{r['year']}-{int(r['month']):02d}",
            "year": int(r["year"]),
            "month": int(r["month"]),
            "revenue": rev,
            "units_sold": int(r["units_sold"]),
            "orders": int(r["orders"]),
            "mom_growth_pct": mom,
        })
    return result


def get_category_breakdown(year: Optional[int] = None) -> list:
    """Return sales, units, profit, and revenue share per food category."""
    conn = get_connection()
    where = "WHERE o.year = ?" if year else ""
    params = [year] if year else []

    rows = conn.execute(
        f"""
        SELECT p.category,
               COUNT(DISTINCT p.product_id) AS product_count,
               SUM(oi.quantity) AS units_sold,
               ROUND(SUM(oi.line_total), 2) AS revenue,
               ROUND(SUM(oi.quantity * (oi.unit_price - p.cost_price)), 2) AS profit,
               COUNT(DISTINCT o.order_id) AS orders
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        {where}
        GROUP BY p.category
        ORDER BY revenue DESC;
        """,
        params,
    ).fetchall()
    conn.close()

    total_rev = sum(float(r["revenue"]) for r in rows) or 1.0
    return [
        {
            "category": r["category"],
            "product_count": int(r["product_count"]),
            "units_sold": int(r["units_sold"]),
            "revenue": float(r["revenue"]),
            "profit": float(r["profit"]),
            "orders": int(r["orders"]),
            "revenue_share_pct": round(float(r["revenue"]) / total_rev * 100.0, 1),
        }
        for r in rows
    ]


def get_best_selling_products(
    limit: int = 10,
    year: Optional[int] = None,
    category: Optional[str] = None,
    sort_by: str = "revenue",
) -> list:
    """Return top-performing food products ranked by revenue or units sold."""
    conn = get_connection()
    where = ["1=1"]
    params = []
    if year:
        where.append("o.year = ?")
        params.append(year)
    if category:
        where.append("p.category = ?")
        params.append(category)

    order_col = "units_sold DESC" if sort_by == "units" else "revenue DESC"
    rows = conn.execute(
        f"""
        SELECT p.product_id, p.product_name, p.category, p.subcategory, p.brand,
               p.price, p.dietary_tags,
               SUM(oi.quantity) AS units_sold,
               ROUND(SUM(oi.line_total), 2) AS revenue,
               COUNT(DISTINCT oi.order_id) AS basket_appearances
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE {' AND '.join(where)}
        GROUP BY p.product_id
        ORDER BY {order_col}
        LIMIT ?;
        """,
        params + [limit],
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_customer_behavior() -> dict:
    """Analyze shopping habits by customer segment, day of week, and basket size."""
    conn = get_connection()

    segments = conn.execute(
        """
        SELECT c.segment,
               COUNT(DISTINCT c.customer_id) AS customer_count,
               COUNT(DISTINCT o.order_id) AS total_orders,
               ROUND(SUM(o.total_amount), 2) AS total_revenue,
               ROUND(AVG(o.total_amount), 2) AS avg_basket_value,
               ROUND(AVG(o.item_count), 2) AS avg_items_per_basket
        FROM customers c
        LEFT JOIN orders o ON c.customer_id = o.customer_id
        GROUP BY c.segment
        ORDER BY total_revenue DESC;
        """
    ).fetchall()

    dow_rows = conn.execute(
        """
        SELECT day_of_week,
               COUNT(*) AS orders,
               ROUND(SUM(total_amount), 2) AS revenue,
               ROUND(AVG(total_amount), 2) AS avg_basket_value
        FROM orders
        GROUP BY day_of_week;
        """
    ).fetchall()

    basket_sizes = conn.execute(
        """
        SELECT
            CASE
                WHEN item_count <= 3 THEN '1-3 items'
                WHEN item_count <= 6 THEN '4-6 items'
                WHEN item_count <= 9 THEN '7-9 items'
                ELSE '10+ items'
            END AS basket_bucket,
            COUNT(*) AS order_count,
            ROUND(AVG(total_amount), 2) AS avg_spend
        FROM orders
        GROUP BY basket_bucket;
        """
    ).fetchall()

    top_customers = conn.execute(
        """
        SELECT c.customer_id, c.customer_name, c.segment, c.city, c.loyalty_tier,
               COUNT(o.order_id) AS orders,
               ROUND(SUM(o.total_amount), 2) AS lifetime_spend,
               ROUND(AVG(o.total_amount), 2) AS avg_order_value
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        GROUP BY c.customer_id
        ORDER BY lifetime_spend DESC
        LIMIT 12;
        """
    ).fetchall()
    conn.close()

    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow_map = {r["day_of_week"]: dict(r) for r in dow_rows}
    ordered_dow = [
        dow_map.get(d, {"day_of_week": d, "orders": 0, "revenue": 0.0, "avg_basket_value": 0.0})
        for d in day_order
    ]

    bucket_order = ["1-3 items", "4-6 items", "7-9 items", "10+ items"]
    bucket_map = {r["basket_bucket"]: dict(r) for r in basket_sizes}
    ordered_buckets = [
        bucket_map.get(b, {"basket_bucket": b, "order_count": 0, "avg_spend": 0.0})
        for b in bucket_order
    ]

    seg_list = []
    for s in segments:
        d = dict(s)
        c_cnt = d["customer_count"] or 1
        d["orders_per_customer"] = round((d["total_orders"] or 0) / c_cnt, 1)
        seg_list.append(d)

    return {
        "segments": seg_list,
        "day_of_week": ordered_dow,
        "basket_distribution": ordered_buckets,
        "top_customers": [dict(c) for c in top_customers],
    }


def get_products_catalog(
    category: Optional[str] = None,
    dietary: Optional[str] = None,
    search: Optional[str] = None,
) -> list:
    """Return food products with aggregated sales stats and optional filtering."""
    conn = get_connection()
    where = ["1=1"]
    params = []
    if category:
        where.append("p.category = ?")
        params.append(category)
    if dietary:
        where.append("LOWER(p.dietary_tags) LIKE ?")
        params.append(f"%{dietary.lower()}%")
    if search:
        where.append("(LOWER(p.product_name) LIKE ? OR LOWER(p.brand) LIKE ? OR LOWER(p.subcategory) LIKE ?)")
        q = f"%{search.lower()}%"
        params.extend([q, q, q])

    rows = conn.execute(
        f"""
        SELECT p.*,
               COALESCE(SUM(oi.quantity), 0) AS total_units_sold,
               ROUND(COALESCE(SUM(oi.line_total), 0), 2) AS total_revenue
        FROM products p
        LEFT JOIN order_items oi ON p.product_id = oi.product_id
        WHERE {' AND '.join(where)}
        GROUP BY p.product_id
        ORDER BY total_revenue DESC;
        """,
        params,
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_customers_list(limit: int = 80) -> list:
    """Return customer list with order count & spend for selector dropdowns."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT c.customer_id, c.customer_name, c.segment, c.city, c.loyalty_tier,
               COUNT(o.order_id) AS total_orders,
               ROUND(COALESCE(SUM(o.total_amount), 0), 2) AS total_spend
        FROM customers c
        LEFT JOIN orders o ON c.customer_id = o.customer_id
        GROUP BY c.customer_id
        ORDER BY total_orders DESC, c.customer_id ASC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
