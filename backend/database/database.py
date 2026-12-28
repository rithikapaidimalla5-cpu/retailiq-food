"""
RetailIQ Food Retail SQLite Database Layer.
Manages schema creation and database connections for products, customers,
orders, order_items, and ML predictions.
"""
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "retailiq_food.db"


_DB_INITIALIZED = False


def _resolve_db_path(db_path: Path = None) -> Path:
    """Use temp directory copy on read-only serverless environments (e.g. Vercel), auto-seeding if missing."""
    global _DB_INITIALIZED
    target = Path(db_path) if db_path else DB_PATH
    if os.environ.get("VERCEL") and db_path is None:
        tmp_db = Path(tempfile.gettempdir()) / "retailiq_food.db"
        if not _DB_INITIALIZED:
            if not tmp_db.exists() or tmp_db.stat().st_size == 0:
                if target.exists() and target.stat().st_size > 0:
                    shutil.copy2(target, tmp_db)
                else:
                    from backend.database.seed_data import seed_all
                    seed_all(db_path=tmp_db, export_csv=False)
            _DB_INITIALIZED = True
        return tmp_db
    return target


def get_connection(db_path: Path = None) -> sqlite3.Connection:
    """Return a SQLite connection with Row factory and foreign keys enabled."""
    target = _resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = None) -> None:
    """Initialize all RetailIQ Food database tables and indexes."""
    conn = get_connection(db_path)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        product_id TEXT PRIMARY KEY,
        product_name TEXT NOT NULL,
        category TEXT NOT NULL,
        subcategory TEXT NOT NULL,
        brand TEXT NOT NULL,
        unit_size TEXT NOT NULL,
        price REAL NOT NULL,
        cost_price REAL NOT NULL,
        dietary_tags TEXT DEFAULT '',
        meal_occasion TEXT DEFAULT 'Everyday',
        is_perishable INTEGER DEFAULT 1
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        customer_id TEXT PRIMARY KEY,
        customer_name TEXT NOT NULL,
        segment TEXT NOT NULL,
        city TEXT NOT NULL,
        join_date TEXT NOT NULL,
        loyalty_tier TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        order_date TEXT NOT NULL,
        year INTEGER NOT NULL,
        month INTEGER NOT NULL,
        day_of_week TEXT NOT NULL,
        total_amount REAL NOT NULL,
        item_count INTEGER NOT NULL,
        FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT NOT NULL,
        product_id TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        line_total REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS predictions (
        prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        target_type TEXT NOT NULL,
        target_id TEXT NOT NULL,
        model_name TEXT NOT NULL,
        forecast_period TEXT NOT NULL,
        predicted_revenue REAL NOT NULL,
        predicted_units REAL NOT NULL,
        mae REAL,
        rmse REAL,
        r2_score REAL,
        created_at TEXT NOT NULL
    );
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(year, month);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_items_product ON order_items(product_id);")

    conn.commit()
    conn.close()
