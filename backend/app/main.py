"""FastAPI application entry point."""
from __future__ import annotations

import contextlib
import datetime as dt
import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from . import models  # noqa: F401 - ensures all tables are registered on Base
from .config import get_settings
from .database import Base, active_database_url, get_engine, is_sqlite, SessionLocal
from .errors import BusinessError
from .routers import auth, bookings, notifications, rooms, stats
from .services.reminders import ReminderWorker

logger = logging.getLogger("mrms")

DESCRIPTION = """
会议室管理系统后端 API。

* 会议室预订与实时状态（冲突检测、时段可用性）
* 会议室信息与设备管理
* 角色权限（管理员 / 员工 / 访客）
* 使用统计与资源利用率分析
* 邮件 / 短信 / 站内通知与会前提醒
"""


def bootstrap_database() -> dict:
    """Create tables (optional) and seed demo data (optional)."""
    settings = get_settings()
    result = {"created_tables": False, "seeded": {}}
    engine = get_engine()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
        result["created_tables"] = True
    if settings.seed_demo_data:
        from .seed_data import seed

        with SessionLocal() as db:
            result["seeded"] = seed(db)
    return result


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    worker = ReminderWorker()

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        info = bootstrap_database()
        logger.info("database ready (%s) tables=%s seed=%s", active_database_url(), info["created_tables"], info["seeded"])
        await worker.start()
        try:
            yield
        finally:
            await worker.stop()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=DESCRIPTION,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_process_time(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = str(round((time.perf_counter() - started) * 1000, 2))
        return response

    @app.exception_handler(BusinessError)
    async def business_error_handler(_request: Request, exc: BusinessError):
        payload = {"detail": exc.message, "code": exc.code}
        if exc.detail:
            payload["extra"] = exc.detail
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = first.get("msg", "请求参数不合法")
        return JSONResponse(
            status_code=422,
            content={"detail": (location + ": " if location else "") + message, "code": "validation_error", "errors": exc.errors()[:5]},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_request: Request, exc: Exception):  # pragma: no cover - safety net
        logger.exception("unhandled error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "服务器内部错误", "code": "internal_error"})

    api = settings.api_prefix
    app.include_router(auth.router, prefix=api)
    app.include_router(rooms.router, prefix=api)
    app.include_router(bookings.router, prefix=api)
    app.include_router(notifications.router, prefix=api)
    app.include_router(stats.router, prefix=api)

    @app.get(api + "/health", tags=["系统"], summary="健康检查")
    def health():
        from .services import reminders as reminder_service

        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "database": active_database_url().split("@")[-1],
            "sqlite_fallback": is_sqlite(),
            "time": dt.datetime.now().isoformat(timespec="seconds"),
        }

    @app.get(api + "/config", tags=["系统"], summary="前端初始化配置")
    def public_config():
        from .permissions import PERMISSION_CATALOG

        return {
            "app_name": settings.app_name,
            "version": settings.app_version,
            "timezone": settings.timezone,
            "default_reminder_minutes": settings.default_reminder_minutes,
            "permissions": PERMISSION_CATALOG,
            "demo_accounts": [
                {"username": "admin", "password": "admin123", "role": "admin"},
                {"username": "zhangsan", "password": "user123", "role": "employee"},
                {"username": "visitor", "password": "visitor123", "role": "visitor"},
            ],
        }

    frontend = Path(settings.frontend_dir)
    if frontend.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend), html=True), name="frontend")
    return app


app = create_app()
