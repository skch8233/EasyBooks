"""Entry point for the offline Windows build: runs the EASYTALLY BOOKS API + web UI on 127.0.0.1."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(getattr(sys, "_MEIPASS", HERE))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

os.environ["OFFLINE_MODE"] = "1"
for k in ("MONGO_URL", "DB_NAME", "JWT_SECRET", "LICENCE_PUBLIC_KEY", "EB_DATA_DIR", "FRONTEND_DIR"):
    if not os.environ.get(k):
        sys.exit(f"Missing environment variable {k}")
os.environ.setdefault("CORS_ORIGINS", "*")
os.environ.setdefault("ADMIN_EMAIL", "offline@localhost")
os.environ.setdefault("ADMIN_PASSWORD", "unused")

import logging  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from logging.handlers import RotatingFileHandler  # noqa: E402

LOGS = Path(os.environ["EB_DATA_DIR"]) / "logs"
LOGS.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                    handlers=[RotatingFileHandler(LOGS / "server-app.log", maxBytes=5_000_000, backupCount=2, encoding="utf-8")])

try:
    import uvicorn  # noqa: E402
    from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
    from fastapi.staticfiles import StaticFiles  # noqa: E402

    from server import LOAD_ERRORS, app  # noqa: E402
except BaseException:
    # the Windows app shows this file's path when the server cannot start
    with open(LOGS / "server-startup.log", "a", encoding="utf-8") as fh:
        fh.write(f"\n===== {datetime.now().isoformat()} server could not start =====\n{traceback.format_exc()}")
    traceback.print_exc()
    sys.exit(3)
if LOAD_ERRORS:
    with open(LOGS / "server-startup.log", "a", encoding="utf-8") as fh:
        fh.write(f"\n===== {datetime.now().isoformat()} started without: {LOAD_ERRORS} =====\n")

FRONT = Path(os.environ["FRONTEND_DIR"])
app.mount("/static", StaticFiles(directory=FRONT / "static"), name="static")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    f = (FRONT / path).resolve()
    if path and f.is_file() and FRONT.resolve() in f.parents:
        return FileResponse(f)
    return FileResponse(FRONT / "index.html")


if __name__ == "__main__":
    try:
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("EB_PORT", "8765")), log_level="warning")
    except BaseException:
        with open(LOGS / "server-startup.log", "a", encoding="utf-8") as fh:
            fh.write(f"\n===== {datetime.now().isoformat()} server stopped =====\n{traceback.format_exc()}")
        raise
