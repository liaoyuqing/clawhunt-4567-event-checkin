"""FastAPI application: JSON API under /api/v1 and the React SPA for every other path."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import routes_checkin, routes_events, routes_public
from .config import settings
from .errors import DomainError, PermissionDenied

app = FastAPI(
    title="EVT-05 报名审核与分流签到",
    version="1.0.0",
    description="Participation review, dispatch check-in desks, mobile verification and offline back-fill.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Export-Id", "X-Row-Count", "Content-Disposition"],
)

app.include_router(routes_events.router)
app.include_router(routes_checkin.router)
app.include_router(routes_public.router)


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content=exc.payload())


@app.exception_handler(PermissionDenied)
async def permission_error_handler(request: Request, exc: PermissionDenied):
    return JSONResponse(
        status_code=403,
        content={
            "code": "permission_denied",
            "message": exc.reason or "当前角色无权执行该操作",
            "action": exc.action,
            "role": exc.role,
        },
    )


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if settings.serve_static and (DIST / "index.html").is_file():
    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
