"""
RetailIQ Food Product Recommendation Engine (Machine Learning).

Implements three complementary ML recommendation strategies:
1. Market Basket Analysis ("Frequently Bought Together")
   - Association rule mining computing Support, Confidence, and Lift
   - Supports single product or multi-item shopping cart recommendations
2. Collaborative Filtering (Item-Item & User-User Cosine Similarity)
   - Learns latent co-purchase affinity from the Customer x Product matrix
3. Content-Based Filtering (TF-IDF + Cosine Similarity)
   - Matches food products by category, subcategory, dietary tags,
     meal occasion, brand, and price tier
4. Hybrid Recommender
   - Blends Collaborative Filtering, Content-Based profile matching,
     and Market Basket affinity for personalized customer recommendations.
"""
from collections import Counter, defaultdict
from typing import List, Optional

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.database.database import get_connection


def _load_products_map() -> dict:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM products;").fetchall()
    conn.close()
    return {r["product_id"]: dict(r) for r in rows}


def _load_baskets() -> List[set]:
    """Return list of unique product_id sets, one per order."""
    conn = get_connection()
    rows = conn.execute("SELECT order_id, product_id FROM order_items;").fetchall()
    conn.close()
    baskets_by_order = defaultdict(set)
    for r in rows:
        baskets_by_order[r["order_id"]].add(r["product_id"])
    return list(baskets_by_order.values())


# ---------------------------------------------------------------------------
# 1. MARKET BASKET ANALYSIS ("Frequently Bought Together")
# ---------------------------------------------------------------------------
def get_market_basket_recommendations(product_ids: List[str], top_n: int = 6) -> dict:
    """
    Given 1 or more food product_ids in a cart, find the strongest
    "Frequently Bought Together" recommendations using Support, Confidence, and Lift.
    """
    products_map = _load_products_map()
    valid_ids = [pid for pid in product_ids if pid in products_map]
    if not valid_ids:
        return {"error": "No valid product_ids provided.", "recommendations": []}

    baskets = _load_baskets()
    total_baskets = len(baskets) or 1
    cart_set = set(valid_ids)

    item_counts = Counter()
    for b in baskets:
        for pid in b:
            item_counts[pid] += 1

    # Match baskets containing ALL cart items; if cart is large and exact match is sparse,
    # fall back to baskets containing ANY cart item weighted by overlap.
    exact_baskets = [b for b in baskets if cart_set.issubset(b)]
    match_mode = "exact_cart"
    if len(exact_baskets) >= 5:
        matching = exact_baskets
        base_count = len(matching)
        co_counts = Counter()
        for b in matching:
            for pid in b - cart_set:
                co_counts[pid] += 1
    else:
        match_mode = "partial_overlap"
        matching = [b for b in baskets if b & cart_set]
        base_count = len(matching) or 1
        co_counts = Counter()
        for b in matching:
            overlap = len(b & cart_set)
            for pid in b - cart_set:
                co_counts[pid] += overlap

    recs = []
    cart_names = [products_map[pid]["product_name"] for pid in valid_ids]
    cart_label = " + ".join(cart_names)

    for cand_id, co_val in co_counts.items():
        if match_mode == "exact_cart":
            support = co_val / total_baskets
            confidence = co_val / base_count
        else:
            # Normalize weighted overlap back to probability scale
            co_baskets = sum(1 for b in matching if cand_id in b)
            support = co_baskets / total_baskets
            confidence = co_baskets / base_count

        cand_prob = item_counts[cand_id] / total_baskets
        lift = confidence / cand_prob if cand_prob > 0 else 0.0
        # Rank by Lift * sqrt(Confidence) so both strength and reliability matter
        score = lift * (confidence ** 0.5)

        prod = products_map[cand_id]
        recs.append({
            "product_id": cand_id,
            "product_name": prod["product_name"],
            "category": prod["category"],
            "price": prod["price"],
            "dietary_tags": prod["dietary_tags"],
            "support_pct": round(support * 100.0, 2),
            "confidence_pct": round(confidence * 100.0, 1),
            "lift": round(lift, 2),
            "score": round(score, 3),
            "co_occurrence_orders": int(sum(1 for b in matching if cand_id in b)),
            "reason": f"Bought in {round(confidence * 100.0, 1)}% of baskets with {cart_label} ({round(lift, 2)}x lift)",
        })

    recs.sort(key=lambda x: (x["score"], x["confidence_pct"]), reverse=True)
    return {
        "cart": [
            {"product_id": pid, "product_name": products_map[pid]["product_name"], "category": products_map[pid]["category"], "price": products_map[pid]["price"]}
            for pid in valid_ids
        ],
        "matching_baskets": len(matching),
        "total_baskets": total_baskets,
        "match_mode": match_mode,
        "recommendations": recs[:top_n],
    }


def get_top_association_rules(min_support: float = 0.001, min_confidence: float = 0.05, limit: int = 20) -> list:
    """Mine top 1-to-1 food association rules across all orders."""
    products_map = _load_products_map()
    baskets = _load_baskets()
    total_baskets = len(baskets) or 1

    item_counts = Counter()
    pair_counts = Counter()
    for b in baskets:
        sorted_b = sorted(b)
        for pid in sorted_b:
            item_counts[pid] += 1
        for i in range(len(sorted_b)):
            for j in range(i + 1, len(sorted_b)):
                pair_counts[(sorted_b[i], sorted_b[j])] += 1

    rules = []
    for (a, b), pair_cnt in pair_counts.items():
        support = pair_cnt / total_baskets
        if support < min_support:
            continue
        for ant, cons in ((a, b), (b, a)):
            conf = pair_cnt / item_counts[ant]
            if conf < min_confidence:
                continue
            cons_support = item_counts[cons] / total_baskets
            lift = conf / cons_support if cons_support > 0 else 0.0
            if lift <= 1.05:
                continue
            rules.append({
                "antecedent_id": ant,
                "antecedent_name": products_map[ant]["product_name"],
                "antecedent_category": products_map[ant]["category"],
                "consequent_id": cons,
                "consequent_name": products_map[cons]["product_name"],
                "consequent_category": products_map[cons]["category"],
                "support_pct": round(support * 100.0, 2),
                "confidence_pct": round(conf * 100.0, 1),
                "lift": round(lift, 2),
                "pair_orders": int(pair_cnt),
            })

    rules.sort(key=lambda r: (r["lift"], r["confidence_pct"]), reverse=True)
    return rules[:limit]


# ---------------------------------------------------------------------------
# 2. CONTENT-BASED FILTERING (TF-IDF + Cosine Similarity)
# ---------------------------------------------------------------------------
def _build_content_similarity(products_map: dict):
    """Build TF-IDF feature matrix and item-item content similarity matrix."""
    pids = sorted(products_map.keys())
    docs = []
    for pid in pids:
        p = products_map[pid]
        price_tier = "budget" if p["price"] < 100 else ("mid" if p["price"] < 220 else "premium")
        tags = p["dietary_tags"].replace(",", " ")
        doc = (
            f"{p['category']} {p['category']} {p['subcategory']} {p['subcategory']} "
            f"{p['meal_occasion']} {p['meal_occasion']} {tags} {p['brand']} {price_tier}"
        )
        docs.append(doc)

    vec = TfidfVectorizer(lowercase=True)
    tfidf = vec.fit_transform(docs)
    sim = cosine_similarity(tfidf)
    return pids, sim


def get_similar_products_content(product_id: str, top_n: int = 6) -> dict:
    """Recommend similar food products based on category, tags, occasion, and price tier."""
    products_map = _load_products_map()
    if product_id not in products_map:
        return {"error": f"Product {product_id} not found.", "recommendations": []}

    pids, sim = _build_content_similarity(products_map)
    idx = pids.index(product_id)
    scores = sim[idx]
    order = np.argsort(scores)[::-1]

    recs = []
    source = products_map[product_id]
    for j in order:
        cand_id = pids[j]
        if cand_id == product_id:
            continue
        prod = products_map[cand_id]
        shared_tags = set(source["dietary_tags"].split(",")) & set(prod["dietary_tags"].split(","))
        shared_tags.discard("")
        reasons = []
        if prod["category"] == source["category"]:
            reasons.append(f"Same category ({prod['category']})")
        if prod["meal_occasion"] == source["meal_occasion"]:
            reasons.append(f"Same occasion ({prod['meal_occasion']})")
        if shared_tags:
            reasons.append("Shared tags: " + ", ".join(sorted(shared_tags)))
        recs.append({
            "product_id": cand_id,
            "product_name": prod["product_name"],
            "category": prod["category"],
            "price": prod["price"],
            "dietary_tags": prod["dietary_tags"],
            "similarity_pct": round(float(scores[j]) * 100.0, 1),
            "reason": " • ".join(reasons) if reasons else "Similar food profile",
        })
        if len(recs) >= top_n:
            break

    return {
        "source_product": source,
        "recommendations": recs,
    }


# ---------------------------------------------------------------------------
# 3. COLLABORATIVE & HYBRID PERSONALIZED CUSTOMER RECOMMENDATIONS
# ---------------------------------------------------------------------------
def get_customer_recommendations(
    customer_id: str,
    method: str = "hybrid",
    top_n: int = 6,
    exclude_purchased: bool = True,
) -> dict:
    """
    Generate personalized food recommendations for a customer using:
    - 'collaborative': User-User + Item-Item Collaborative Filtering (cosine similarity)
    - 'content': Content-Based TF-IDF profile similarity
    - 'hybrid': Weighted blend of Collaborative (50%) + Content-Based (25%) + Market Basket (25%)
    """
    conn = get_connection()
    cust = conn.execute("SELECT * FROM customers WHERE customer_id = ?;", (customer_id,)).fetchone()
    if not cust:
        conn.close()
        return {"error": f"Customer {customer_id} not found."}

    df = pd.read_sql_query(
        """
        SELECT o.customer_id, oi.product_id, SUM(oi.quantity) AS total_qty
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        GROUP BY o.customer_id, oi.product_id;
        """,
        conn,
    )
    conn.close()

    products_map = _load_products_map()
    pids = sorted(products_map.keys())
    pivot = df.pivot_table(index="customer_id", columns="product_id", values="total_qty", fill_value=0.0)
    for pid in pids:
        if pid not in pivot.columns:
            pivot[pid] = 0.0
    pivot = pivot[pids]

    if customer_id not in pivot.index:
        return {"customer": dict(cust), "purchase_history": [], "recommendations": []}

    # Log-transform quantities to smooth bulk purchases
    mat = np.log1p(pivot.values)
    cust_idx = list(pivot.index).index(customer_id)
    cust_vec = mat[cust_idx]
    purchased_mask = pivot.iloc[cust_idx].values > 0

    # Top past purchases for UI context
    raw_counts = pivot.iloc[cust_idx]
    history = [
        {
            "product_id": pid,
            "product_name": products_map[pid]["product_name"],
            "category": products_map[pid]["category"],
            "units_bought": int(raw_counts[pid]),
            "price": products_map[pid]["price"],
        }
        for pid in raw_counts[raw_counts > 0].sort_values(ascending=False).index[:8]
    ]

    # --- Collaborative Filtering score (User-User + Item-Item) ---
    user_sim = cosine_similarity(cust_vec.reshape(1, -1), mat)[0]
    user_sim[cust_idx] = 0.0
    top_k_users = np.argsort(user_sim)[::-1][:20]
    weights = user_sim[top_k_users]
    collab_user = (weights @ mat[top_k_users]) / (weights.sum() + 1e-9)

    item_sim = cosine_similarity(mat.T)
    np.fill_diagonal(item_sim, 0.0)
    collab_item = (cust_vec @ item_sim) / (cust_vec.sum() + 1e-9)

    collab_score = 0.55 * _minmax(collab_user) + 0.45 * _minmax(collab_item)

    # --- Content-Based score ---
    _, content_sim = _build_content_similarity(products_map)
    np.fill_diagonal(content_sim, 0.0)
    content_raw = (cust_vec @ content_sim) / (cust_vec.sum() + 1e-9)
    content_score = _minmax(content_raw)

    # --- Market Basket affinity to customer's top 3 favorite products ---
    fav_ids = [h["product_id"] for h in history[:3]]
    mb_scores = np.zeros(len(pids))
    if fav_ids:
        mb_res = get_market_basket_recommendations(fav_ids, top_n=len(pids))
        for r in mb_res.get("recommendations", []):
            if r["product_id"] in pids:
                mb_scores[pids.index(r["product_id"])] = r["score"]
    mb_score = _minmax(mb_scores)

    if method == "collaborative":
        final_scores = collab_score
    elif method == "content":
        final_scores = content_score
    else:
        method = "hybrid"
        final_scores = 0.50 * collab_score + 0.25 * content_score + 0.25 * mb_score

    recs = []
    for idx in np.argsort(final_scores)[::-1]:
        if exclude_purchased and purchased_mask[idx]:
            continue
        pid = pids[idx]
        prod = products_map[pid]
        c_s = float(collab_score[idx])
        cb_s = float(content_score[idx])
        m_s = float(mb_score[idx])

        # Generate clear explanation of why this food item is recommended
        if method == "collaborative":
            reason = f"Popular among shoppers with similar baskets to {cust['customer_name']}"
        elif method == "content":
            reason = f"Matches preferred categories & dietary profile ({prod['category']}, {prod['meal_occasion']})"
        else:
            top_driver = max(
                [("similar shoppers", c_s), ("dietary & meal match", cb_s), ("frequently bought with favorites", m_s)],
                key=lambda x: x[1],
            )[0]
            reason = f"Hybrid match driven by {top_driver}"

        recs.append({
            "product_id": pid,
            "product_name": prod["product_name"],
            "category": prod["category"],
            "price": prod["price"],
            "dietary_tags": prod["dietary_tags"],
            "match_score_pct": round(float(final_scores[idx]) * 100.0, 1),
            "collaborative_pct": round(c_s * 100.0, 1),
            "content_pct": round(cb_s * 100.0, 1),
            "basket_affinity_pct": round(m_s * 100.0, 1),
            "already_purchased": bool(purchased_mask[idx]),
            "reason": reason,
        })
        if len(recs) >= top_n:
            break

    return {
        "customer": dict(cust),
        "method": method,
        "purchase_history": history,
        "recommendations": recs,
    }


def _minmax(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr, dtype=float)
    mn, mx = arr.min(), arr.max()
    if mx - mn < 1e-9:
        return np.zeros_like(arr)
    return (arr - mn) / (mx - mn)
