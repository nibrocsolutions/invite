from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.database import Base, engine
from app.routes import router

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATE_DIR = BASE_DIR / "templates"

templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


class FreshStaticFiles(StaticFiles):
    """Ask browsers to recheck assets after a rebuild."""

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = "no-cache"
        return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
_public = (settings.public_base_url or "").lower()
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="invite_session",
    same_site="lax",
    https_only=_public.startswith("https://"),
)
app.mount("/static", FreshStaticFiles(directory=STATIC_DIR), name="static")
app.include_router(router)


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "app": settings.app_name})


@app.exception_handler(404)
async def not_found(request: Request, _exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "title": "Page not found",
            "message": "That trail of gumdrops leads nowhere.",
            "status_code": 404,
            "app_name": settings.app_name,
            "event_title": settings.event_title,
            "event_date_label": settings.event_date_label,
            "event_time_label": settings.event_time_label,
            "event_address": settings.event_address,
        },
        status_code=404,
    )
