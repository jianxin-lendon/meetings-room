"""Application configuration loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Meeting Room Management System"
    app_version: str = "1.0.0"
    api_prefix: str = "/api"
    debug: bool = False

    # database
    database_url: str = "mysql+pymysql://root:root@127.0.0.1:3306/meeting_room?charset=utf8mb4"
    allow_sqlite_fallback: bool = True
    sqlite_fallback_url: str = "sqlite:///./var/meeting_room_dev.db"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # security
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720

    # bootstrap
    auto_create_tables: bool = True
    seed_demo_data: bool = True

    # reminders
    reminder_worker_enabled: bool = True
    reminder_poll_seconds: int = 30
    default_reminder_minutes: int = 15

    # notifications
    email_provider: str = "console"
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_ssl: bool = True
    smtp_from: str = "meeting-room@example.com"
    sms_provider: str = "console"
    sms_http_endpoint: str = ""
    sms_http_token: str = ""
    sms_sign_name: str = "MeetingRoom"
    outbox_dir: str = "var/outbox"

    # misc
    cors_origins: str = "*"
    timezone: str = "Asia/Shanghai"
    frontend_dir: str = str(PROJECT_ROOT / "frontend")
    sql_dir: str = str(PROJECT_ROOT / "sql")

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def outbox_path(self) -> Path:
        path = Path(self.outbox_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path

    @property
    def sqlite_active(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
