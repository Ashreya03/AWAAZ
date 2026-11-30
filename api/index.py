"""Vercel entry point for the AWAAZ FastAPI app.

The rewrite in vercel.json carries the visitor's original path in __awaaz_path
so FastAPI routes on /api/v1/... instead of the function path /api/index.
"""
import sys
from pathlib import Path
from urllib.parse import urlencode

BACKEND_DIR = Path(__file__).resolve().parents[1] / "awaaz" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import Request  # noqa: E402

from app.main import app  # noqa: E402

PATH_PARAM = "__awaaz_path"


@app.middleware("http")
async def restore_original_path(request: Request, call_next):
    original = request.query_params.get(PATH_PARAM)
    if original and original.startswith("/"):
        request.scope["path"] = original
        request.scope["raw_path"] = original.encode("utf-8")
        request.scope["root_path"] = ""
        request.scope["query_string"] = urlencode(
            [(key, value) for key, value in request.query_params.multi_items() if key != PATH_PARAM]
        ).encode("utf-8")
    return await call_next(request)
