#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "============================================================"
echo "  StudyBoss 3.1 - Khởi động nhanh trên macOS / Linux"
echo "============================================================"

if command -v python3 >/dev/null 2>&1; then
    PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PY_CMD="python"
else
    echo "[LỖI] Không tìm thấy Python 3.10+. Vui lòng cài Python 3 hoặc chạy bằng Docker."
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "[1/3] Đang tạo môi trường ảo .venv..."
    "$PY_CMD" -m venv .venv
fi

echo "[2/3] Đang kiểm tra và cài đặt thư viện từ requirements.txt..."
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt

echo "[3/3] Đang khởi chạy server tại http://127.0.0.1:8000 ..."
echo "      Nhấn Ctrl+C để dừng server."
exec .venv/bin/python main.py
