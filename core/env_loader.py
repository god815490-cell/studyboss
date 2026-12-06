"""Tiện ích nạp biến môi trường từ file `.env` thuần Python (không ghi đè biến đã set sẵn)."""

import os
import re
from pathlib import Path
from typing import Optional

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def load_dotenv_file(dotenv_path: Optional[Path | str] = None, *, override: bool = False) -> int:
    """
    Đọc file `.env` ở thư mục gốc dự án nếu tồn tại và nạp vào `os.environ`.
    - Mặc định `override=False`: KHÔNG ghi đè biến môi trường đã được thiết lập sẵn.
    - Hỗ trợ comment `#`, tiền tố `export `, dấu ngoặc đơn/kép và BOM UTF-8 trên Windows.
    - Trả về số biến đã được nạp mới (hoặc ghi đè).
    """
    if dotenv_path is None:
        path = Path(__file__).resolve().parent.parent / ".env"
    else:
        path = Path(dotenv_path)

    if not path.is_file():
        return 0

    loaded = 0
    try:
        raw_text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return 0

    parsed_entries: dict[str, str] = {}
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        key, raw_val = line.split("=", 1)
        key = key.strip()
        if not _ENV_KEY_RE.match(key):
            continue

        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            quote = val[0]
            val = val[1:-1]
            if quote == '"':
                val = val.replace(r"\n", "\n").replace(r"\r", "\r").replace(r"\t", "\t").replace(r'\"', '"').replace(r"\\", "\\")
        else:
            # Cắt inline comment nếu có khoảng trắng trước dấu #
            comment_match = re.search(r"\s+#.*$", val)
            if comment_match:
                val = val[: comment_match.start()].rstrip()

        parsed_entries[key] = val

    for key, val in parsed_entries.items():
        if override:
            os.environ[key] = val
            loaded += 1
        elif key not in os.environ:
            os.environ.setdefault(key, val)
            loaded += 1

    return loaded
