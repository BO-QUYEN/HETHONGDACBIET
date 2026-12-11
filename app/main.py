import logging
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg import Error
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.application.account import AccountService
from app.application.audit import EVENTS, MODULES, RESULTS, SEVERITIES, AuditLogService, local_time
from app.application.auth import AuthService
from app.application.dashboard import DashboardService
from app.application.maxtool import MULTIPART_PATHS, WEB_UPLOAD_LIMIT, WEB_UPLOAD_LIMIT_MB
from app.application.permissions import EOFFICE, MAXTOOL_UPLOAD
from app.application.remote_browser import VIEWER_ORIGIN
from app.data_access.repository import Repository
from app.presentation.controllers import render, require, router
from app.settings import Settings

ROOT = Path(__file__).parent / "presentation"
log = logging.getLogger("uvicorn.error")


def create_app(settings=None, repository=None):
    settings = settings or Settings.from_env()
    repository = repository or Repository(settings.database_url)
    audit = AuditLogService(repository)

    @asynccontextmanager
    async def lifespan(app):
        repository.pool.open()
        try:
            if settings.environment == "development" and not await run_in_threadpool(repository.admin_initialized):
                from app.bootstrap import initialize
                await run_in_threadpool(initialize, settings)
            yield
        finally:
            repository.pool.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.repository = repository
    app.state.audit = audit
    app.state.auth = AuthService(repository, audit, settings.environment == "production")
    app.state.accounts = AccountService(repository, audit)
    app.state.dashboard = DashboardService(repository)
    templates = app.state.templates = Jinja2Templates(directory=ROOT / "templates")
    templates.env.filters["local_time"] = local_time
    templates.env.globals.update(events=EVENTS, modules=MODULES, results=RESULTS, severities=SEVERITIES)
    templates.env.globals["foundation_css_version"] = sha256(
        (ROOT / "static" / "foundation.css").read_bytes()
    ).hexdigest()[:16]
    templates.env.globals["app_version"] = "1.0.0"
    templates.env.globals.update(maxtool_upload_limit=WEB_UPLOAD_LIMIT, maxtool_upload_limit_mb=WEB_UPLOAD_LIMIT_MB)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    app.include_router(router)
    require_tool_upload = require(MAXTOOL_UPLOAD)

    @app.middleware("http")
    async def protection(request: Request, call_next):
        request.state.request_id = uuid4()
        try:
            upload = request.url.path in MULTIPART_PATHS
            expected_type = "multipart/form-data" if upload else "application/x-www-form-urlencoded"
            body_limit = WEB_UPLOAD_LIMIT + 8192 if upload else 8192
            if request.method == "POST" and request.headers.get("content-type", "").split(";")[0] != expected_type:
                response = render(request, "error.html", 415, message="Định dạng biểu mẫu không hợp lệ.")
            elif request.method == "POST" and (
                not request.headers.get("content-length", "").isdigit()
                or int(request.headers["content-length"]) > body_limit
            ):
                message = (f"Tải qua Max tool tối đa {WEB_UPLOAD_LIMIT_MB} MB mỗi tệp."
                           if upload else "Dữ liệu biểu mẫu vượt giới hạn.")
                response = render(request, "error.html", 413, message=message, maxtool_upload_guide=upload)
            else:
                if upload and request.method == "POST":
                    try:
                        request.state.maxtool_uploader = await run_in_threadpool(require_tool_upload, request)
                    except HTTPException as error:
                        response = await http_error(request, error)
                    else:
                        response = await call_next(request)
                else:
                    response = await call_next(request)
        except (Error, PoolTimeout):
            audit.fallback(request.state.request_id, "system", "database_error", "failure")
            response = render(request, "error.html", 503, message="Không thể kết nối cơ sở dữ liệu. Vui lòng thử lại.")
        except Exception as error:
            log.error("system_error request_id=%s type=%s", request.state.request_id, type(error).__name__)
            await run_in_threadpool(audit.record, request.state.request_id, "system", "system_error",
                                    result="failure", severity="error")
            response = render(request, "error.html", 500, message="Hệ thống gặp lỗi. Vui lòng thử lại.")
        response.headers["X-Request-ID"] = str(request.state.request_id)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        if request.url.path == EOFFICE.path and request.method == "POST" and response.status_code == 200:
            response.headers["Content-Security-Policy"] += f"; frame-src {VIEWER_ORIGIN}"
            response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        if settings.secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        if exc.status_code == 303:
            return RedirectResponse(exc.headers["Location"], status_code=303)
        message = "Không tìm thấy trang." if exc.status_code == 404 else str(exc.detail)
        return render(request, "error.html", exc.status_code, message=message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return render(request, "error.html", 400, message="Dữ liệu gửi lên không hợp lệ.")

    return app
