# RetailIQ — Intelligent Food Retail Analytics & ML Recommendation System

RetailIQ is a Data Science & Machine Learning web application for **food and grocery retail**. It analyzes customer shopping baskets, identifies best-selling food items, forecasts future sales, and generates ML-powered product recommendations through an interactive dashboard.

## Key Features
1. **Executive Sales & Food Analytics**
   - KPI tracking (Total Revenue, Gross Margin, Orders, Avg Basket Value, Best-Selling Food Item)
   - Monthly revenue & order volume trends, category revenue share, and top 10 best sellers
2. **ML Product Recommendation Engine**
   - **Market Basket Analysis ("Frequently Bought Together"):** Association rule mining (Support, Confidence, Lift) for single items or multi-item shopping carts (e.g., *Whole Wheat Bread → Salted Table Butter / Mixed Fruit Jam / Farm Fresh Eggs*)
   - **Collaborative Filtering:** User-User & Item-Item Cosine Similarity over customer purchase history
   - **Content-Based Filtering:** TF-IDF Cosine Similarity on category, subcategory, dietary tags, meal occasion, brand, and price tier
   - **Hybrid Recommender:** Combines Collaborative, Content-Based, and Market Basket signals for personalized customer recommendations
3. **ML Sales Forecasting**
   - Compares 5 Scikit-learn regressors (**Ridge, Multiple Linear, Lasso, Random Forest, Decision Tree**) on monthly food sales with MAE, RMSE, and R² evaluation plus 3–12 month forecasts and uncertainty bounds
4. **Customer Behavior Analytics**
   - Segment breakdown (*Regular Families, Health Conscious, Quick Snackers, Weekend Bulk Buyers*), day-of-week shopping peaks, basket size distribution, and top loyal customers

## Quick Start

1. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

2. **Generate the food retail database & CSV datasets:**
   ```powershell
   python -m backend.database.seed_data
   ```

3. **Run unit tests:**
   ```powershell
   python -m unittest discover -s tests -v
   ```

4. **Start the RetailIQ Food server:**
   ```powershell
   python -m backend.server
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.
