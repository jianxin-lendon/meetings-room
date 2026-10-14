"""单实例提醒服务。

为什么要单独跑：
    提醒 worker 原本在 FastAPI 的 lifespan 里启动，uvicorn 开 N 个 worker 就会
    启动 N 份，同一条会议会收到 N 条提醒。生产做法是 web 侧设
    REMINDER_WORKER_ENABLED=false（可放心多副本），提醒交给这一个进程。

用法（容器内）：
    python scripts/worker.py
"""
from __future__ import annotations

import logging
import os
import time

from app.services.reminders import tick

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [worker] %(message)s",
)
interval = int(os.environ.get("REMINDER_POLL_SECONDS", "30"))
logging.info("reminder worker loop started (interval=%ss)", interval)

while True:
    try:
        logging.info("tick -> %s", tick())
    except Exception:
        logging.exception("reminder tick failed")
    time.sleep(interval)
