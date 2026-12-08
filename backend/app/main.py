from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.router import router
from app.core.config import settings
from app.core.exceptions import AgentError
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.core.security import verify_api_token
from app.db.session import init_db
from app.middleware.logging import LoggingMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.repository.knowledge_repository import knowledge_repository
from app.services.llm_service import llm_service

configure_logging()


class NoCacheUIMiddleware(BaseHTTPMiddleware):
    """Prevent browsers from caching stale HTML/CSS/JS during local development."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/static"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        return response


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    knowledge_repository.ensure_seeded()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI Agent & Search Backend powered by FastAPI and LangChain.",
    lifespan=lifespan,
)


@app.exception_handler(AgentError)
async def agent_error_handler(_request: Request, exc: AgentError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


app.add_middleware(LoggingMiddleware)
app.add_middleware(NoCacheUIMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestIDMiddleware)
app.include_router(
    router,
    prefix=settings.api_prefix,
    dependencies=[Depends(verify_api_token)],
)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "llm_mode": "live" if llm_service.is_live_configured() else "fallback",
    }


@app.get("/", include_in_schema=False)
async def root():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return JSONResponse({"status": "ok", "docs": "/docs", "interface": f"{settings.api_prefix}/agent/interface"})
