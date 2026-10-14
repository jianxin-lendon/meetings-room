# tzdata 来源：复用已拉取的 mysql 镜像（本网络 Debian 源不可达，无法 apt-get）
FROM mysql:8.0 AS tzdata

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/backend \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1

# 拷贝 IANA 时区库（TZif 文件与平台无关）并设置本地时区；
# 容器默认 UTC，而本项目存的是“本地朴素时间”，时区必须正确
COPY --from=tzdata /usr/share/zoneinfo /usr/share/zoneinfo
RUN ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime

WORKDIR /app

# 先装依赖单独一层，改业务代码不会触发重装
COPY requirements.txt ./
RUN pip install --no-cache-dir --retries 5 --timeout 60 -r requirements.txt

COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY sql/ ./sql/
COPY scripts/ ./scripts/

# 非 root 运行；/app/var 用命名卷时会继承这里的属主，容器内可直接写
RUN useradd -m -u 10001 appuser \
 && mkdir -p /app/var/outbox \
 && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
