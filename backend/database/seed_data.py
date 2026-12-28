"""
RetailIQ Food Retail Dataset Generator & Seeder.
Generates a realistic 24-month supermarket/grocery shopping dataset with:
- 40 food products across 6 categories
- 220 customers across 4 behavioral segments
- ~2,600 multi-item shopping baskets with realistic co-purchase patterns
  (e.g., Bread -> Butter/Jam/Eggs, Pasta -> Pasta Sauce/Parmesan,
   Coffee -> Milk/Cookies, Chips -> Soda/Salsa, Oats -> Almond Milk/Honey/Bananas)
Also exports CSV copies to data/ for transparency and external inspection.
"""
import datetime
import random
from pathlib import Path

import numpy as np
import pandas as pd

from backend.database.database import DATA_DIR, DB_PATH, get_connection, init_db

PRODUCTS = [
    # Bakery
    ("FD-BAK-01", "Whole Wheat Bread", "Bakery", "Bread", "HarvestBake", "400g", 55.0, 34.0, "Vegetarian,High-Fiber", "Breakfast", 1),
    ("FD-BAK-02", "Sourdough Loaf", "Bakery", "Bread", "ArtisanOven", "450g", 140.0, 82.0, "Vegetarian,Artisan", "Breakfast", 1),
    ("FD-BAK-03", "Butter Croissants (4pk)", "Bakery", "Pastries", "ArtisanOven", "240g", 180.0, 105.0, "Vegetarian", "Breakfast", 1),
    ("FD-BAK-04", "Burger Buns (6pk)", "Bakery", "Buns", "HarvestBake", "300g", 65.0, 38.0, "Vegetarian", "Dinner", 1),
    ("FD-BAK-05", "Chocolate Chip Cookies", "Bakery", "Cookies", "SweetCrumb", "200g", 110.0, 62.0, "Vegetarian", "Snack", 0),
    ("FD-BAK-06", "Multigrain Bagels (4pk)", "Bakery", "Bread", "HarvestBake", "360g", 150.0, 88.0, "Vegetarian,High-Fiber", "Breakfast", 1),

    # Dairy & Eggs
    ("FD-DAI-01", "Salted Table Butter", "Dairy & Eggs", "Butter", "CreamValley", "200g", 120.0, 80.0, "Vegetarian,Gluten-Free", "Breakfast", 1),
    ("FD-DAI-02", "Fresh Toned Milk", "Dairy & Eggs", "Milk", "CreamValley", "1L", 68.0, 48.0, "Vegetarian,Gluten-Free", "Breakfast", 1),
    ("FD-DAI-03", "Unsweetened Almond Milk", "Dairy & Eggs", "Plant Milk", "NutriSip", "1L", 210.0, 138.0, "Vegan,Gluten-Free,Organic", "Breakfast", 1),
    ("FD-DAI-04", "Farm Fresh Eggs (12pk)", "Dairy & Eggs", "Eggs", "GreenPasture", "12 pcs", 115.0, 76.0, "High-Protein,Gluten-Free", "Breakfast", 1),
    ("FD-DAI-05", "Greek Yogurt Plain", "Dairy & Eggs", "Yogurt", "CreamValley", "400g", 160.0, 98.0, "Vegetarian,High-Protein,Gluten-Free", "Breakfast", 1),
    ("FD-DAI-06", "Aged Cheddar Cheese", "Dairy & Eggs", "Cheese", "AlpineDairy", "200g", 240.0, 155.0, "Vegetarian,Gluten-Free", "Dinner", 1),
    ("FD-DAI-07", "Grated Parmesan Cheese", "Dairy & Eggs", "Cheese", "AlpineDairy", "150g", 270.0, 172.0, "Vegetarian,Gluten-Free", "Dinner", 1),

    # Fresh Produce
    ("FD-PRO-01", "Organic Bananas", "Fresh Produce", "Fruits", "FreshFields", "1kg", 75.0, 46.0, "Vegan,Organic,Gluten-Free", "Breakfast", 1),
    ("FD-PRO-02", "Honeycrisp Apples", "Fresh Produce", "Fruits", "OrchardGold", "1kg", 220.0, 145.0, "Vegan,Gluten-Free", "Snack", 1),
    ("FD-PRO-03", "Ripe Avocados (2pk)", "Fresh Produce", "Fruits", "FreshFields", "400g", 260.0, 170.0, "Vegan,Organic,Gluten-Free", "Breakfast", 1),
    ("FD-PRO-04", "Baby Spinach Pack", "Fresh Produce", "Vegetables", "FreshFields", "250g", 85.0, 50.0, "Vegan,Organic,Gluten-Free", "Lunch", 1),
    ("FD-PRO-05", "Vine Tomatoes", "Fresh Produce", "Vegetables", "FreshFields", "1kg", 65.0, 38.0, "Vegan,Gluten-Free", "Dinner", 1),
    ("FD-PRO-06", "Fresh Blueberries", "Fresh Produce", "Fruits", "BerryBest", "125g", 245.0, 160.0, "Vegan,Organic,Gluten-Free", "Breakfast", 1),
    ("FD-PRO-07", "Red Onions", "Fresh Produce", "Vegetables", "FreshFields", "1kg", 55.0, 32.0, "Vegan,Gluten-Free", "Dinner", 1),

    # Beverages
    ("FD-BEV-01", "Arabica Ground Coffee", "Beverages", "Coffee", "RoastCraft", "250g", 340.0, 205.0, "Vegan,Gluten-Free", "Breakfast", 0),
    ("FD-BEV-02", "Assam Black Tea", "Beverages", "Tea", "LeafGold", "250g", 195.0, 118.0, "Vegan,Gluten-Free", "Breakfast", 0),
    ("FD-BEV-03", "Matcha Green Tea", "Beverages", "Tea", "ZenLeaf", "100g", 320.0, 190.0, "Vegan,Organic,Gluten-Free", "Snack", 0),
    ("FD-BEV-04", "Fresh Orange Juice", "Beverages", "Juice", "CitrusPure", "1L", 165.0, 102.0, "Vegan,Gluten-Free", "Breakfast", 1),
    ("FD-BEV-05", "Sparkling Lemon Soda (6pk)", "Beverages", "Soda", "FizzUp", "1.5L", 190.0, 110.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-BEV-06", "Classic Cola (6pk)", "Beverages", "Soda", "FizzUp", "1.8L", 210.0, 122.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-BEV-07", "Cold Brew Coffee Bottle", "Beverages", "Coffee", "RoastCraft", "300ml", 130.0, 74.0, "Vegan,Gluten-Free", "Snack", 1),

    # Snacks
    ("FD-SNK-01", "Sea Salt Potato Chips", "Snacks", "Chips", "CrunchCo", "150g", 70.0, 38.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-SNK-02", "Tortilla Corn Chips", "Snacks", "Chips", "CrunchCo", "200g", 115.0, 64.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-SNK-03", "Chunky Tomato Salsa", "Snacks", "Dips", "MesaFresh", "300g", 165.0, 96.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-SNK-04", "Roasted Almonds", "Snacks", "Nuts", "NutriSip", "250g", 295.0, 190.0, "Vegan,High-Protein,Gluten-Free", "Snack", 0),
    ("FD-SNK-05", "Dark Chocolate 70%", "Snacks", "Chocolate", "CocoaCraft", "100g", 175.0, 98.0, "Vegan,Gluten-Free", "Snack", 0),
    ("FD-SNK-06", "Classic Hummus Dip", "Snacks", "Dips", "MesaFresh", "200g", 155.0, 90.0, "Vegan,High-Protein,Gluten-Free", "Snack", 1),

    # Pantry Staples
    ("FD-PAN-01", "Mixed Fruit Jam", "Pantry Staples", "Spreads", "OrchardGold", "350g", 145.0, 84.0, "Vegan,Gluten-Free", "Breakfast", 0),
    ("FD-PAN-02", "Creamy Peanut Butter", "Pantry Staples", "Spreads", "NutriSip", "350g", 195.0, 118.0, "Vegan,High-Protein,Gluten-Free", "Breakfast", 0),
    ("FD-PAN-03", "Rolled Oats", "Pantry Staples", "Grains", "HarvestBake", "1kg", 185.0, 108.0, "Vegan,High-Fiber,Organic", "Breakfast", 0),
    ("FD-PAN-04", "Wildflower Raw Honey", "Pantry Staples", "Sweeteners", "GreenPasture", "300g", 250.0, 152.0, "Vegetarian,Organic,Gluten-Free", "Breakfast", 0),
    ("FD-PAN-05", "Durum Wheat Penne Pasta", "Pantry Staples", "Pasta", "BellaTavola", "500g", 135.0, 76.0, "Vegan", "Dinner", 0),
    ("FD-PAN-06", "Basil Marinara Pasta Sauce", "Pantry Staples", "Sauces", "BellaTavola", "400g", 190.0, 112.0, "Vegan,Gluten-Free", "Dinner", 0),
    ("FD-PAN-07", "Extra Virgin Olive Oil", "Pantry Staples", "Oils", "BellaTavola", "500ml", 540.0, 350.0, "Vegan,Organic,Gluten-Free", "Dinner", 0),
]

# Strong domain-realistic meal & snack bundles to drive Market Basket Analysis
BASKET_TEMPLATES = {
    "classic_breakfast": (
        ["FD-BAK-01", "FD-DAI-01", "FD-PAN-01"],
        ["FD-DAI-04", "FD-DAI-02", "FD-BEV-04", "FD-PAN-02"],
    ),
    "coffee_bakery": (
        ["FD-BEV-01", "FD-DAI-02"],
        ["FD-BAK-03", "FD-BAK-05", "FD-SNK-05", "FD-BAK-06"],
    ),
    "healthy_bowl": (
        ["FD-PAN-03", "FD-DAI-03", "FD-PRO-01"],
        ["FD-PAN-04", "FD-PRO-06", "FD-DAI-05", "FD-SNK-04"],
    ),
    "pasta_night": (
        ["FD-PAN-05", "FD-PAN-06", "FD-DAI-07"],
        ["FD-PAN-07", "FD-PRO-05", "FD-PRO-07", "FD-DAI-06"],
    ),
    "movie_snacks": (
        ["FD-SNK-01", "FD-BEV-06"],
        ["FD-SNK-02", "FD-SNK-03", "FD-BEV-05", "FD-BAK-05"],
    ),
    "nacho_party": (
        ["FD-SNK-02", "FD-SNK-03"],
        ["FD-DAI-06", "FD-PRO-03", "FD-BEV-05", "FD-SNK-06"],
    ),
    "avocado_toast": (
        ["FD-BAK-02", "FD-PRO-03", "FD-DAI-04"],
        ["FD-PRO-04", "FD-PRO-05", "FD-BEV-01", "FD-PAN-07"],
    ),
    "tea_time": (
        ["FD-BEV-02", "FD-DAI-02", "FD-BAK-05"],
        ["FD-BAK-01", "FD-DAI-01", "FD-SNK-04", "FD-SNK-05"],
    ),
    "burger_night": (
        ["FD-BAK-04", "FD-DAI-06", "FD-PRO-05"],
        ["FD-PRO-07", "FD-SNK-01", "FD-BEV-06"],
    ),
    "wellness_snack": (
        ["FD-DAI-05", "FD-PRO-06", "FD-PAN-04"],
        ["FD-PRO-02", "FD-SNK-04", "FD-BEV-03", "FD-SNK-06"],
    ),
}

SEGMENT_PREFERENCES = {
    "Regular Families": {
        "templates": ["classic_breakfast", "pasta_night", "tea_time", "burger_night", "coffee_bakery"],
        "avg_orders": 16,
        "loyalty": ["Gold", "Silver", "Platinum"],
    },
    "Health Conscious": {
        "templates": ["healthy_bowl", "avocado_toast", "wellness_snack", "pasta_night"],
        "avg_orders": 13,
        "loyalty": ["Gold", "Platinum", "Silver"],
    },
    "Quick Snackers": {
        "templates": ["movie_snacks", "nacho_party", "coffee_bakery", "tea_time"],
        "avg_orders": 11,
        "loyalty": ["Silver", "Bronze", "Gold"],
    },
    "Weekend Bulk Buyers": {
        "templates": ["classic_breakfast", "pasta_night", "nacho_party", "movie_snacks", "healthy_bowl"],
        "avg_orders": 9,
        "loyalty": ["Platinum", "Gold"],
    },
}

FIRST_NAMES = [
    "Aarav", "Diya", "Rohan", "Ananya", "Vivaan", "Meera", "Kabir", "Priya",
    "Arjun", "Kavya", "Siddharth", "Neha", "Aditya", "Riya", "Dev", "Sneha",
    "Ishaan", "Pooja", "Nikhil", "Tanvi", "Karan", "Shreya", "Vikram", "Aisha",
    "Rahul", "Nisha", "Varun", "Divya", "Manish", "Ritika",
]
LAST_NAMES = [
    "Sharma", "Patel", "Reddy", "Nair", "Mehta", "Iyer", "Verma", "Kapoor",
    "Gupta", "Joshi", "Rao", "Singh", "Kulkarni", "Das", "Menon", "Bhat",
]
CITIES = ["Hyderabad", "Bengaluru", "Mumbai", "Pune", "Chennai", "Delhi"]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def seed_all(db_path: Path = None, export_csv: bool = True) -> dict:
    """Populate SQLite database with realistic food retail data and export CSVs."""
    rng = random.Random(42)
    np_rng = np.random.default_rng(42)

    target_db = Path(db_path) if db_path else DB_PATH
    if target_db.exists():
        target_db.unlink()
    init_db(target_db)

    conn = get_connection(target_db)
    cur = conn.cursor()

    # 1. Insert products
    cur.executemany(
        """
        INSERT INTO products (
            product_id, product_name, category, subcategory, brand,
            unit_size, price, cost_price, dietary_tags, meal_occasion, is_perishable
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        PRODUCTS,
    )
    price_map = {p[0]: p[6] for p in PRODUCTS}
    all_product_ids = [p[0] for p in PRODUCTS]

    # 2. Generate 220 customers across 4 segments
    segments = list(SEGMENT_PREFERENCES.keys())
    segment_weights = [0.35, 0.25, 0.22, 0.18]
    customers = []
    start_join = datetime.date(2023, 6, 1)

    for idx in range(1, 221):
        cid = f"CUST-{idx:04d}"
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        seg = rng.choices(segments, weights=segment_weights, k=1)[0]
        city = rng.choice(CITIES)
        join_dt = start_join + datetime.timedelta(days=rng.randint(0, 360))
        tier = rng.choice(SEGMENT_PREFERENCES[seg]["loyalty"])
        customers.append((cid, name, seg, city, join_dt.isoformat(), tier))

    cur.executemany(
        """
        INSERT INTO customers (customer_id, customer_name, segment, city, join_date, loyalty_tier)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        customers,
    )

    # 3. Generate 24 months of realistic orders (Jan 2025 -> Dec 2026)
    orders_rows = []
    items_rows = []
    order_counter = 1

    # Mild upward growth + seasonal wave (higher in festive Oct-Dec & summer Apr-May)
    month_dates = []
    for yr in (2025, 2026):
        for mo in range(1, 13):
            month_dates.append((yr, mo))

    month_weights = []
    for i, (yr, mo) in enumerate(month_dates):
        trend = 1.0 + 0.018 * i
        seasonal = 1.0 + 0.16 * np.sin(2 * np.pi * (mo - 2) / 12.0)
        festive = 1.20 if mo in (10, 11, 12) else 1.0
        month_weights.append(trend * seasonal * festive)

    for cid, _, seg, _, _, _ in customers:
        pref = SEGMENT_PREFERENCES[seg]
        n_orders = max(3, int(np_rng.poisson(pref["avg_orders"])))
        chosen_months = rng.choices(month_dates, weights=month_weights, k=n_orders)

        for yr, mo in chosen_months:
            # Pick day of month, biasing slightly toward Fri-Sun
            max_day = 28 if mo == 2 else (30 if mo in (4, 6, 9, 11) else 31)
            for _ in range(3):
                day = rng.randint(1, max_day)
                dt = datetime.date(yr, mo, day)
                if dt.weekday() >= 4 or rng.random() < 0.55:
                    break

            order_id = f"ORD-{order_counter:05d}"
            order_counter += 1

            # Choose 1 primary basket template + optional secondary template for bulk buyers
            tpl_name = rng.choice(pref["templates"])
            core_items, addon_items = BASKET_TEMPLATES[tpl_name]
            basket = set(core_items)

            # Drop at most 1 core item occasionally so patterns are realistic (not 100% rigid)
            if len(basket) >= 3 and rng.random() < 0.18:
                basket.remove(rng.choice(list(basket)))

            # Add 1-3 complementary items from same template
            n_addons = rng.randint(1, min(3, len(addon_items)))
            basket.update(rng.sample(addon_items, k=n_addons))

            # Weekend Bulk Buyers often combine a second bundle
            if seg == "Weekend Bulk Buyers" and rng.random() < 0.65:
                tpl2 = rng.choice(pref["templates"])
                c2, a2 = BASKET_TEMPLATES[tpl2]
                basket.update(rng.sample(c2, k=min(2, len(c2))))
                basket.add(rng.choice(a2))

            # Small chance of an impulse item from anywhere in store
            if rng.random() < 0.28:
                basket.add(rng.choice(all_product_ids))

            order_total = 0.0
            item_count = 0
            for pid in sorted(basket):
                qty = rng.choices([1, 2, 3], weights=[0.70, 0.23, 0.07], k=1)[0]
                if seg == "Weekend Bulk Buyers" and rng.random() < 0.35:
                    qty += 1
                unit_price = price_map[pid]
                line_total = round(qty * unit_price, 2)
                order_total += line_total
                item_count += qty
                items_rows.append((order_id, pid, qty, unit_price, line_total))

            orders_rows.append((
                order_id,
                cid,
                dt.isoformat(),
                yr,
                mo,
                DAY_NAMES[dt.weekday()],
                round(order_total, 2),
                item_count,
            ))

    cur.executemany(
        """
        INSERT INTO orders (order_id, customer_id, order_date, year, month, day_of_week, total_amount, item_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        orders_rows,
    )
    cur.executemany(
        """
        INSERT INTO order_items (order_id, product_id, quantity, unit_price, line_total)
        VALUES (?, ?, ?, ?, ?);
        """,
        items_rows,
    )

    conn.commit()

    if export_csv:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        pd.read_sql_query("SELECT * FROM products;", conn).to_csv(DATA_DIR / "products.csv", index=False)
        pd.read_sql_query("SELECT * FROM customers;", conn).to_csv(DATA_DIR / "customers.csv", index=False)
        pd.read_sql_query(
            """
            SELECT o.order_id, o.customer_id, c.segment, o.order_date, o.year, o.month,
                   o.day_of_week, oi.product_id, p.product_name, p.category,
                   oi.quantity, oi.unit_price, oi.line_total
            FROM order_items oi
            JOIN orders o ON oi.order_id = o.order_id
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN products p ON oi.product_id = p.product_id
            ORDER BY o.order_date ASC, o.order_id ASC;
            """,
            conn,
        ).to_csv(DATA_DIR / "transactions.csv", index=False)

    conn.close()
    return {
        "products": len(PRODUCTS),
        "customers": len(customers),
        "orders": len(orders_rows),
        "order_items": len(items_rows),
        "db_path": str(target_db),
    }


if __name__ == "__main__":
    stats = seed_all()
    print(
        f"Seeded RetailIQ Food DB: {stats['products']} products, "
        f"{stats['customers']} customers, {stats['orders']} orders, "
        f"{stats['order_items']} order items -> {stats['db_path']}"
    )
