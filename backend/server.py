"""
RetailIQ Food Analytics & Recommendation System — REST API & Static Server.
Built with Python's standard library ThreadingHTTPServer (no external web framework required).
"""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from backend.database.database import DB_PATH
from backend.database.seed_data import seed_all
from backend.services.analytics_service import (
    get_best_selling_products,
    get_category_breakdown,
    get_customer_behavior,
    get_customers_list,
    get_monthly_sales,
    get_overview_kpis,
    get_products_catalog,
)
from backend.services.forecasting_service import MODEL_REGISTRY, forecast_sales
from backend.services.recommendation_service import (
    get_customer_recommendations,
    get_market_basket_recommendations,
    get_similar_products_content,
    get_top_association_rules,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def _first(qs: dict, key: str, default=None):
    vals = qs.get(key)
    return vals[0] if vals else default


def _to_int(val, default=None):
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


class RetailIQFoodHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[RetailIQ Food] {self.address_string()} - {format % args}")

    def _send_json(self, payload, status: int = 200):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _extract_route(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        path = unquote(parsed.path).rstrip("/") or "/"
        if "__route" in qs and qs["__route"]:
            path = unquote(qs["__route"][0]).rstrip("/") or "/"
        return path, qs

    def do_GET(self):
        path, qs = self._extract_route()
        try:
            if path.startswith("/api/"):
                return self._handle_api_get(path, qs)
            return self._serve_static(path)
        except Exception as exc:
            return self._send_json({"error": str(exc)}, status=500)

    def do_POST(self):
        path, _ = self._extract_route()
        try:
            body = self._read_json_body()
            return self._handle_api_post(path, body)
        except json.JSONDecodeError:
            return self._send_json({"error": "Invalid JSON body."}, status=400)
        except Exception as exc:
            return self._send_json({"error": str(exc)}, status=500)

    def _handle_api_get(self, path: str, qs: dict):
        if path == "/api/health":
            return self._send_json({"status": "ok", "app": "RetailIQ Food Analytics & Recommendation System"})

        # --- Analytics ---
        if path == "/api/analytics/overview":
            year = _to_int(_first(qs, "year"))
            category = _first(qs, "category")
            if category == "ALL":
                category = None
            return self._send_json({
                "kpis": get_overview_kpis(year=year, category=category),
                "monthly": get_monthly_sales(year=year, category=category),
                "categories": get_category_breakdown(year=year),
                "best_sellers": get_best_selling_products(limit=10, year=year, category=category),
            })

        if path == "/api/analytics/customers":
            return self._send_json(get_customer_behavior())

        # --- Catalog & Customers ---
        if path == "/api/products":
            category = _first(qs, "category")
            if category == "ALL":
                category = None
            dietary = _first(qs, "dietary")
            search = _first(qs, "search")
            items = get_products_catalog(category=category, dietary=dietary, search=search)
            return self._send_json({"count": len(items), "products": items})

        if path == "/api/customers":
            limit = _to_int(_first(qs, "limit"), 80)
            customers = get_customers_list(limit=limit)
            return self._send_json({"count": len(customers), "customers": customers})

        # --- Recommendations ---
        if path == "/api/recommendations/rules":
            limit = _to_int(_first(qs, "limit"), 20)
            return self._send_json({"rules": get_top_association_rules(limit=limit)})

        if path.startswith("/api/recommendations/similar/"):
            pid = path[len("/api/recommendations/similar/"):].strip("/")
            top_n = _to_int(_first(qs, "top_n"), 6)
            res = get_similar_products_content(pid, top_n=top_n)
            return self._send_json(res, 404 if "error" in res else 200)

        if path.startswith("/api/recommendations/customer/"):
            cid = path[len("/api/recommendations/customer/"):].strip("/")
            method = _first(qs, "method", "hybrid")
            top_n = _to_int(_first(qs, "top_n"), 6)
            exclude = _first(qs, "exclude_purchased", "true").lower() != "false"
            res = get_customer_recommendations(cid, method=method, top_n=top_n, exclude_purchased=exclude)
            return self._send_json(res, 404 if "error" in res else 200)

        # --- Forecasting ---
        if path == "/api/forecast/models":
            return self._send_json({"models": [{"key": k, **v} for k, v in MODEL_REGISTRY.items()]})

        return self._send_json({"error": f"Unknown endpoint: {path}"}, status=404)

    def _handle_api_post(self, path: str, body: dict):
        if path == "/api/recommendations/basket":
            product_ids = body.get("product_ids", [])
            top_n = _to_int(body.get("top_n", 6), 6)
            if isinstance(product_ids, str):
                product_ids = [product_ids]
            res = get_market_basket_recommendations(product_ids, top_n=top_n)
            return self._send_json(res, 400 if "error" in res else 200)

        if path == "/api/forecast/predict":
            model_key = body.get("model_key", "ridge")
            horizon = _to_int(body.get("horizon_months", 6), 6)
            product_id = body.get("product_id") or None
            category = body.get("category") or None
            res = forecast_sales(
                model_key=model_key,
                horizon_months=horizon,
                product_id=product_id,
                category=category,
            )
            return self._send_json(res, 400 if "error" in res else 200)

        return self._send_json({"error": f"Unknown POST endpoint: {path}"}, status=404)

    def _serve_static(self, path: str):
        target = FRONTEND_DIR / ("index.html" if path in ("/", "") else path.lstrip("/"))
        target = target.resolve()
        if not str(target).startswith(str(FRONTEND_DIR.resolve())):
            self.send_error(403, "Forbidden")
            return
        if not target.exists() or not target.is_file():
            self.send_error(404, f"Not found: {path}")
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def run_server(host: str = "127.0.0.1", port: int = 8000):
    if not DB_PATH.exists():
        print("Database not found — generating initial Food RetailIQ dataset...")
        seed_all()
    server = ThreadingHTTPServer((host, port), RetailIQFoodHandler)
    print(f"RetailIQ Food server running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down RetailIQ Food server...")
        server.server_close()


if __name__ == "__main__":
    run_server()
