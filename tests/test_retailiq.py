"""Unit tests for RetailIQ Food Analytics, Forecasting, and ML Recommendations (Kaggle Datasets)."""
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
            seed_all()

    def test_overview_kpis_and_categories(self):
        kpis = get_overview_kpis()
        self.assertGreater(kpis["total_revenue"], 0)
        self.assertGreater(kpis["total_orders"], 10000)
        self.assertEqual(kpis["total_products"], 167)
        self.assertIsNotNone(kpis["best_seller"])

        cats = get_category_breakdown()
        self.assertGreaterEqual(len(cats), 6)
        self.assertAlmostEqual(sum(c["revenue_share_pct"] for c in cats), 100.0, delta=0.8)

        top = get_best_selling_products(limit=5)
        self.assertEqual(len(top), 5)

    def test_market_basket_kaggle_groceries(self):
        # KG-165 is Whole Milk in Kaggle Groceries_dataset.csv
        res = get_market_basket_recommendations(["KG-165"], top_n=5)
        self.assertGreater(len(res["recommendations"]), 0)
        self.assertGreater(res["matching_baskets"], 1000)

    def test_top_association_rules(self):
        rules = get_top_association_rules(limit=10)
        self.assertGreater(len(rules), 5)
        self.assertGreater(rules[0]["lift"], 1.05)

    def test_collaborative_content_and_hybrid_recommendations(self):
        for method in ("collaborative", "content", "hybrid"):
            res = get_customer_recommendations("MEM-1000", method=method, top_n=5)
            self.assertEqual(res["method"], method)
            self.assertEqual(len(res["recommendations"]), 5)
            self.assertGreater(len(res["purchase_history"]), 0)

    def test_content_similar_products(self):
        res = get_similar_products_content("KG-165", top_n=4)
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
