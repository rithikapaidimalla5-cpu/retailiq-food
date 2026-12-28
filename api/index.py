"""
Vercel Python Serverless Function entry point for RetailIQ Food API.
Exposes RetailIQFoodHandler as `handler` for all /api/* routes.
"""
import os
import sys
from pathlib import Path

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Ensure serverless /tmp DB path is always active when invoked via Vercel
os.environ.setdefault("VERCEL", "1")

from backend.server import RetailIQFoodHandler


class handler(RetailIQFoodHandler):
    """Vercel serverless HTTP handler inheriting all RetailIQ API routes."""
    pass
