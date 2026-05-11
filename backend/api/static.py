from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

_FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend"


def mount_frontend(app: FastAPI) -> None:
    if _FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")

        @app.get("/")
        async def serve_frontend():
            return FileResponse(str(_FRONTEND_DIR / "index.html"))
