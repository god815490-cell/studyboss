FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDYBOSS_DB_PATH=/app/data/studyboss.db \
    STUDYBOSS_MAX_EXTRACT_PAGES=2000 \
    MAX_UPLOAD_MB=15

WORKDIR /app

# Cài đặt thư viện trước khi copy mã nguồn để tối ưu Docker layer cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy toàn bộ mã nguồn và tài nguyên tĩnh offline (Tailwind + KaTeX + Fonts)
COPY . .

# Tạo thư mục dữ liệu cho SQLite WAL (-wal/-shm) và chuyển sang non-root user
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid appuser --shell /bin/sh --create-home appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, sys, urllib.request; port = os.environ.get('PORT', '8000'); r = urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=4); sys.exit(0 if r.status == 200 else 1)"

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
