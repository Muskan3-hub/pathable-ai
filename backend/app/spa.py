"""Serve the built React single-page app from the same origin as the API.

The production image sets ``FRONTEND_DIST_DIR`` to the Vite build output.
Local development does not set it: Vite serves the frontend on its own port.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# Paths owned by the API. The SPA fallback must never answer them.
_RESERVED_PREFIXES = ("api/", "docs", "redoc", "openapi.json")
_RESERVED_EXACT = {"health", "ready"}


def mount_spa(app: FastAPI, dist_dir: str | None) -> None:
    if not dist_dir:
        return
    dist = Path(dist_dir).resolve()
    index_file = dist / "index.html"
    if not index_file.is_file():
        return

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        if (
            full_path.startswith(_RESERVED_PREFIXES)
            or full_path in _RESERVED_EXACT
        ):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (dist / full_path).resolve()
        if candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        return FileResponse(index_file)
