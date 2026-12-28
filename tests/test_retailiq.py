"""Unit tests for RetailIQ Food Analytics, Forecasting, and ML Recommendations."""
import unittest

from backend.database.database import DB_PATH
from backend.database.seed_data import seed_all
from backend.services.analytics_service import (
    get_best_selling_products,
    get_category_breakdown,
    get_customer_behavior,
    get_overview_kpis,
)
from backend.services.forecasting_service import forecast_sales
from backend.services.recommendation_service import (
    get_customer_recommendations,
    get_market_basket_recommendations,
    get_similar_products_content,
    get_top_association_rules,
)


class TestRetailIQFood(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DB_PATH.exists():
            seed_all(export_csv=True)

    def test_overview_kpis_and_categories(self):
        kpis = get_overview_kpis()
        self.assertGreater(kpis["total_revenue"], 0)
        self.assertGreater(kpis["total_orders"], 1000)
        self.assertEqual(kpis["total_products"], 40)
        self.assertIsNotNone(kpis["best_seller"])

        cats = get_category_breakdown()
        self.assertEqual(len(cats), 6)
        self.assertAlmostEqual(sum(c["revenue_share_pct"] for c in cats), 100.0, delta=0.5)

        top = get_best_selling_products(limit=5)
        self.assertEqual(len(top), 5)

    def test_market_basket_bread_recommends_butter_or_jam(self):
        res = get_market_basket_recommendations(["FD-BAK-01"], top_n=5)
        rec_ids = [r["product_id"] for r in res["recommendations"]]
        self.assertGreater(len(rec_ids), 0)
        # Whole Wheat Bread (FD-BAK-01) should strongly pair with Butter (FD-DAI-01) or Jam (FD-PAN-01)
        self.assertTrue("FD-DAI-01" in rec_ids or "FD-PAN-01" in rec_ids)
        self.assertGreater(res["recommendations"][0]["lift"], 1.2)

    def test_top_association_rules(self):
        rules = get_top_association_rules(limit=10)
        self.assertGreater(len(rules), 5)
        self.assertGreater(rules[0]["lift"], 1.5)

    def test_collaborative_content_and_hybrid_recommendations(self):
        for method in ("collaborative", "content", "hybrid"):
            res = get_customer_recommendations("CUST-0001", method=method, top_n=5)
            self.assertEqual(res["method"], method)
            self.assertEqual(len(res["recommendations"]), 5)
            self.assertGreater(len(res["purchase_history"]), 0)

    def test_content_similar_products(self):
        res = get_similar_products_content("FD-BAK-01", top_n=4)
        self.assertEqual(len(res["recommendations"]), 4)
        self.assertGreater(res["recommendations"][0]["similarity_pct"], 20.0)

    def test_ml_sales_forecasting(self):
        res = forecast_sales(model_key="ridge", horizon_months=6)
        self.assertEqual(len(res["forecast"]), 6)
        self.assertEqual(len(res["model_comparison"]), 5)
        self.assertGreater(res["projected_total_revenue"], 0)

    def test_customer_behavior(self):
        beh = get_customer_behavior()
        self.assertEqual(len(beh["segments"]), 4)
        self.assertEqual(len(beh["day_of_week"]), 7)
        self.assertGreater(len(beh["top_customers"]), 0)


if __name__ == "__main__":
    unittest.main()
