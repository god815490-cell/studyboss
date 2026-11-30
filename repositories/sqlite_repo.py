"""SQLite implementation của DataRepository với index tối ưu và truy vấn gọn nhẹ."""

import collections
import datetime
import json
import logging
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.interfaces import DataRepository
from core.progression import calculate_level_progress, current_iso_week_key, total_xp_from_level
from core.security import hash_password

logger = logging.getLogger("studyboss.sqlite_repo")

DEFAULT_DB_FILE = Path(__file__).resolve().parent.parent / "studyboss.db"
SCHEMA_VERSION = "3.1_thesis_final"
DEMO_DEFAULT_PASSWORD = os.environ.get("DEMO_SEED_PASSWORD", "studyboss123")

STARTER_REALMS = [
    {
        "id": "giai-tich-1",
        "name": "Giải tích 1",
        "symbol": r"$\int$",
        "pages": 214,
        "analyzed_pages": 214,
        "was_truncated": 0,
        "summary": r"Tích phân là phép ngược của đạo hàm: $\int f'(x)\,dx = f(x) + C$. Trọng tâm: đổi biến số, tích phân từng phần $\int u\,dv = uv - \int v\,du$, và định lý cơ bản Newton – Leibniz.",
        "ai_source": "AI Đã Tóm Tắt & Tạo Quiz",
        "ai_warning": "",
        "nodes": [
            {"num": 1, "name": "Rừng Giới Hạn", "area": "ẢI 1 · RỪNG GIỚI HẠN", "boss_id": "slime", "boss_name": "Slime Giới Hạn", "status": "done", "quiz_count": 18, "fc_count": 18, "accuracy": 92, "quote": r"Nơi khởi nguồn của các hàm số liên tục và giới hạn cơ bản $\lim_{x\to 0} \frac{\sin x}{x} = 1$."},
            {"num": 2, "name": "Slime Giới Hạn", "area": "HANG Ổ BOSS CHƯƠNG 1", "boss_id": "slime", "boss_name": "Slime Giới Hạn", "status": "boss_done", "quiz_count": 10, "fc_count": 12, "accuracy": 92, "quote": r"Slime Giới Hạn đã bị khuất phục! Bạn đã làm chủ quy tắc L'Hôpital $\lim \frac{f(x)}{g(x)} = \lim \frac{f'(x)}{g'(x)}$."},
            {"num": 3, "name": "Sa mạc Đạo Hàm", "area": "ẢI 2 · SA MẠC ĐẠO HÀM", "boss_id": "dragon", "boss_name": "Rồng Đạo Hàm", "status": "done", "quiz_count": 20, "fc_count": 20, "accuracy": 78, "quote": r"Vùng đất nắng cháy của tiếp tuyến, cực trị và quy tắc đạo hàm hàm hợp $[f(g(x))]' = f'(g(x))\cdot g'(x)$."},
            {"num": 4, "name": "Đầm lầy Tích Phân", "area": "ẢI 3 · ĐẦM LẦY TÍCH PHÂN", "boss_id": "hydra", "boss_name": "Hydra Tích Phân", "status": "current", "quiz_count": 24, "fc_count": 12, "accuracy": 0, "quote": r"Mỗi lần ngươi đổi biến sai trong $\int f(u)\,du$, ta mọc thêm một cái đầu..."},
            {"num": 5, "name": "Ải 4: Ứng Dụng", "area": "ẢI 4 · THUNG LŨNG THỂ TÍCH", "boss_id": "golem", "boss_name": "Golem Thể Tích", "status": "locked", "quiz_count": 20, "fc_count": 15, "accuracy": 0, "quote": r"Tính diện tích phẳng và thể tích khối tròn xoay $V = \pi \int_a^b [f(x)]^2\,dx$."},
            {"num": 6, "name": "Lâu đài Chuỗi Số", "area": "ẢI CUỐI · LÂU ĐÀI CHUỖI SỐ", "boss_id": "titan", "boss_name": "Titan Ôn Thi Cuối Kỳ", "status": "boss_locked", "quiz_count": 30, "fc_count": 25, "accuracy": 0, "quote": r"Pháo đài cuối cùng của chuỗi hội tụ $\sum_{n=1}^{\infty} \frac{1}{n^p}$."},
        ],
        "quiz_bank": [
            {
                "q_num": 1, "chapter": "CH.2 · ĐẠO HÀM · QUY TẮC CHUỖI",
                "question": r"Đạo hàm của hàm số $f(x) = \sin(x^2)$ là?",
                "options": [r"$\cos(x^2)$", r"$2x \cdot \cos(x^2)$", r"$2x \cdot \sin(x^2)$", r"$-2x \cdot \cos(x^2)$"],
                "correct": 1,
                "explanation": r"Áp dụng quy tắc chuỗi: $(\sin u)' = u' \cdot \cos u$ với $u = x^2 \Rightarrow u' = 2x$, ta được $2x \cdot \cos(x^2)$.",
            },
            {
                "q_num": 2, "chapter": "CH.2 · ĐẠO HÀM · HÀM MŨ",
                "question": r"Đạo hàm của hàm số $y = e^{3x}$ là?",
                "options": [r"$e^{3x}$", r"$3 \cdot e^{3x}$", r"$3x \cdot e^{3x-1}$", r"$\frac{e^{3x}}{3}$"],
                "correct": 1,
                "explanation": r"Áp dụng $(e^u)' = u' \cdot e^u$ với $u = 3x \Rightarrow u' = 3$, suy ra $y' = 3 \cdot e^{3x}$.",
            },
            {
                "q_num": 3, "chapter": "CH.3 · TÍCH PHÂN · ĐỔI BIẾN SỐ",
                "question": r"Nguyên hàm $\int 2x \cdot \cos(x^2)\,dx$ bằng?",
                "options": [r"$\sin(x^2) + C$", r"$-\sin(x^2) + C$", r"$\cos(x^2) + C$", r"$x^2 \sin(x^2) + C$"],
                "correct": 0,
                "explanation": r"Đặt $u = x^2 \Rightarrow du = 2x\,dx$. Khi đó $\int \cos(u)\,du = \sin(u) + C = \sin(x^2) + C$.",
            },
            {
                "q_num": 4, "chapter": "CH.3 · TÍCH PHÂN TỪNG PHẦN",
                "question": r"Giá trị của tích phân xác định $I = \int_0^\pi x \cdot \sin(x)\,dx$ là?",
                "options": [r"$0$", r"$\pi$", r"$2\pi$", r"$-\pi$"],
                "correct": 1,
                "explanation": r"Đặt $u = x, dv = \sin(x)\,dx \Rightarrow I = \left[-x\cos(x)\right]_0^\pi + \int_0^\pi \cos(x)\,dx = \pi + 0 = \pi$.",
            },
            {
                "q_num": 5, "chapter": "CH.2 · ĐẠO HÀM · LOGARIT",
                "question": r"Đạo hàm của hàm số $f(x) = \ln(x^2 + 1)$ là?",
                "options": [r"$\frac{1}{x^2 + 1}$", r"$\frac{2x}{x^2 + 1}$", r"$\frac{2}{x^2 + 1}$", r"$\frac{x}{x^2 + 1}$"],
                "correct": 1,
                "explanation": r"Ta có $(\ln u)' = \frac{u'}{u} = \frac{(x^2 + 1)'}{x^2 + 1} = \frac{2x}{x^2 + 1}$.",
            },
            {
                "q_num": 6, "chapter": "CH.1 · GIỚI HẠN CƠ BẢN",
                "question": r"Tính giới hạn $L = \lim_{x \to 0} \frac{\sin(5x)}{x}$ bằng?",
                "options": [r"$1$", r"$5$", r"$0$", r"$\frac{1}{5}$"],
                "correct": 1,
                "explanation": r"Ta biến đổi $\lim_{x \to 0} 5 \cdot \frac{\sin(5x)}{5x} = 5 \cdot 1 = 5$.",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "KHÁI NIỆM CHÍNH", "front": "Tích phân từng phần", "prompt": r"Công thức tổng quát và thứ tự ưu tiên chọn $u$ là gì?", "back": r"$$\int u\,dv = u \cdot v - \int v\,du$$ (Ưu tiên chọn $u$: Nhất Lô $\ln x$ – Nhì Đa $x^n$ – Tam Lượng $\sin x$ – Tứ Mũ $e^x$)"},
            {"fc_num": 2, "tag": "QUY TẮC CHUỖI", "front": r"Đạo hàm hàm hợp $f(g(x))$", "prompt": "Quy tắc mở từng lớp búp bê Nga?", "back": r"$$\frac{d}{dx}[f(g(x))] = f'(g(x)) \cdot g'(x)$$ Đạo hàm lớp ngoài nhân với đạo hàm lớp trong."},
            {"fc_num": 3, "tag": "ĐỊNH LÝ CƠ BẢN", "front": "Công thức Newton – Leibniz", "prompt": r"Liên hệ giữa nguyên hàm $F(x)$ và tích phân xác định?", "back": r"$$\int_a^b f(x)\,dx = \left. F(x) \right|_a^b = F(b) - F(a)$$ với $F'(x) = f(x)$."},
            {"fc_num": 4, "tag": "TỪ HẦM NGỤC", "front": r"Đạo hàm hàm mũ hợp $e^{u(x)}$", "prompt": r"Cẩn thận lỗi quên nhân $u'(x)$!", "back": r"$$\left(e^{u(x)}\right)' = u'(x) \cdot e^{u(x)}$$ Ví dụ: $\left(e^{\sin 2x}\right)' = 2\cos(2x) \cdot e^{\sin 2x}$."},
        ],
    },
    {
        "id": "xac-suat",
        "name": "Xác suất thống kê",
        "symbol": r"$\sum$",
        "pages": 168,
        "analyzed_pages": 168,
        "was_truncated": 0,
        "summary": r"Xác suất có điều kiện Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$, biến ngẫu nhiên, kỳ vọng $E(X)$ và phương sai $\text{Var}(X) = E(X^2) - [E(X)]^2$.",
        "ai_source": "AI Đã Tóm Tắt & Tạo Quiz",
        "ai_warning": "",
        "nodes": [
            {"num": 1, "name": "Tháp Xúc Xắc", "area": "ẢI 1 · THÁP XÚC XẮC", "boss_id": "slime", "boss_name": "Slime Tổ Hợp", "status": "done", "quiz_count": 15, "fc_count": 10, "accuracy": 88, "quote": r"Công thức Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$."},
            {"num": 2, "name": "Đấu Trường Biến Số", "area": "ẢI 2 · ĐẤU TRƯỜNG BIẾN SỐ", "boss_id": "golem", "boss_name": "Golem Phân Phối", "status": "current", "quiz_count": 20, "fc_count": 14, "accuracy": 0, "quote": r"Kỳ vọng $E(X)$ và phương sai $\text{Var}(X) = E(X^2) - [E(X)]^2$."},
            {"num": 3, "name": "Đỉnh Chuông Gauss", "area": "ẢI 3 · ĐỈNH CHUÔNG GAUSS", "boss_id": "dragon", "boss_name": "Rồng Phân Phối Chuẩn", "status": "locked", "quiz_count": 18, "fc_count": 12, "accuracy": 0, "quote": r"Hàm mật độ chuẩn $f(x) = \frac{1}{\sigma\sqrt{2\pi}} e^{-\frac{(x-\mu)^2}{2\sigma^2}}$."},
            {"num": 4, "name": "Đền Kiểm Định", "area": "ẢI 4 · ĐỀN KIỂM ĐỊNH GIẢ THUYẾT", "boss_id": "titan", "boss_name": "Titan P-Value", "status": "boss_locked", "quiz_count": 25, "fc_count": 18, "accuracy": 0, "quote": r"Kiểm định giả thuyết $H_0$ với mức ý nghĩa $\alpha = 0.05$."},
        ],
        "quiz_bank": [
            {
                "q_num": 1, "chapter": "CH.1 · XÁC SUẤT CÓ ĐIỀU KIỆN",
                "question": r"Theo định lý Bayes, xác suất có điều kiện $P(A|B)$ (với $P(B) > 0$) bằng?",
                "options": [r"$\frac{P(B|A)P(A)}{P(B)}$", r"$P(A) + P(B)$", r"$\frac{P(A)}{P(B)}$", r"$P(A) \cdot P(B)$"],
                "correct": 0,
                "explanation": r"Công thức Bayes phát biểu $P(A|B) = \frac{P(A \cap B)}{P(B)} = \frac{P(B|A)P(A)}{P(B)}$.",
            },
            {
                "q_num": 2, "chapter": "CH.2 · BIẾN NGẪU NHIÊN",
                "question": r"Công thức tính phương sai $\text{Var}(X)$ của biến ngẫu nhiên $X$ là?",
                "options": [r"$E(X^2) + [E(X)]^2$", r"$E(X^2) - [E(X)]^2$", r"$[E(X)]^2$", r"$\sqrt{E(X)}$"],
                "correct": 1,
                "explanation": r"Phương sai được định nghĩa là $\text{Var}(X) = E[(X - E(X))^2] = E(X^2) - [E(X)]^2$.",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "ĐỊNH LÝ BAYES", "front": "Công thức Bayes", "prompt": r"Tính $P(A|B)$ khi biết $P(B|A)$?", "back": r"$$P(A|B) = \frac{P(B|A)P(A)}{P(B)}$$"},
            {"fc_num": 2, "tag": "PHƯƠNG SAI", "front": r"Phương sai $\text{Var}(X)$", "prompt": "Liên hệ giữa phương sai và kỳ vọng?", "back": r"$$\text{Var}(X) = E(X^2) - [E(X)]^2$$"},
        ],
    },
    {
        "id": "vat-ly",
        "name": "Vật lý đại cương",
        "symbol": r"$\Omega$",
        "pages": 190,
        "analyzed_pages": 190,
        "was_truncated": 0,
        "summary": r"Tổng hợp Cơ học Newton $\vec{F} = m\vec{a}$, Nhiệt động lực học $\Delta S \ge \int \frac{\delta Q}{T}$ và Phương trình điện từ trường Maxwell.",
        "ai_source": "AI Đã Tóm Tắt & Tạo Quiz",
        "ai_warning": "",
        "nodes": [
            {"num": 1, "name": "Thung Lũng Cơ Học", "area": "ẢI 1 · ĐỊNH LUẬT NEWTON", "boss_id": "golem", "boss_name": "Golem Quán Tính", "status": "done", "quiz_count": 16, "fc_count": 12, "accuracy": 85, "quote": r"Phương trình động lực học $\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$."},
            {"num": 2, "name": "Lò Luyện Nhiệt", "area": "ẢI 2 · NHIỆT ĐỘNG LỰC HỌC", "boss_id": "dragon", "boss_name": "Rồng Entropy", "status": "current", "quiz_count": 22, "fc_count": 16, "accuracy": 0, "quote": r"Nguyên lý II Nhiệt động lực học $\Delta S \ge \int \frac{\delta Q}{T}$."},
            {"num": 3, "name": "Trường Điện Từ", "area": "ẢI 3 · PHƯƠNG TRÌNH MAXWELL", "boss_id": "hydra", "boss_name": "Hydra Từ Thông", "status": "locked", "quiz_count": 20, "fc_count": 15, "accuracy": 0, "quote": r"Cảm ứng điện từ $\mathcal{E}_c = -\frac{d\Phi_B}{dt}$."},
            {"num": 4, "name": "Cổng Lượng Tử", "area": "ẢI 4 · QUANG HỌC & LƯỢNG TỬ", "boss_id": "titan", "boss_name": "Titan Photon", "status": "boss_locked", "quiz_count": 24, "fc_count": 20, "accuracy": 0, "quote": r"Năng lượng photon $\varepsilon = h\nu = \frac{hc}{\lambda}$."},
        ],
        "quiz_bank": [
            {
                "q_num": 1, "chapter": "CH.1 · CƠ HỌC NEWTON",
                "question": r"Theo Định luật II Newton, biểu thức liên hệ giữa lực $\vec{F}$ và động lượng $\vec{p}$ là?",
                "options": [r"$\vec{F} = \frac{d\vec{p}}{dt}$", r"$\vec{F} = \vec{p} \cdot t$", r"$\vec{F} = m\vec{v}$", r"$\vec{F} = \frac{1}{2}mv^2$"],
                "correct": 0,
                "explanation": r"Định luật II Newton tổng quát: $\vec{F} = \frac{d\vec{p}}{dt} = m\vec{a}$ khi khối lượng $m$ không đổi.",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "CƠ HỌC", "front": "Định luật II Newton", "prompt": "Phương trình cơ bản động lực học?", "back": r"$$\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$$"},
        ],
    },
]

STARTER_BOSSES = [
    ("slime", "Slime Giới Hạn", "Boss Chương 1 · Rừng Giới Hạn", "giai-tich-1", 400, 600, r"Định lý kẹp & giới hạn $\lim_{x\to 0} \frac{\sin x}{x} = 1$", r"Ta sẽ nuốt chửng mọi hàm số không liên tục tại $x \to 0$!", "slime", "#34d399", 180, 90, 1),
    ("dragon", "Rồng Đạo Hàm", "Boss Chương 2 · Sa Mạc Đạo Hàm", "giai-tich-1", 560, 1000, r"Quy tắc chuỗi $[f(g(x))]' = f'(g(x))\cdot g'(x)$ (x2 sát thương)", r"Ngươi quên nhân đạo hàm hàm trong ư? Hãy nhận lấy ngọn lửa $\frac{\partial}{\partial x}$!", "dragon", "#ff4d6d", 250, 120, 0),
    ("hydra", "Hydra Tích Phân", "Boss Chương 3 · Đầm Lầy Tích Phân", "giai-tich-1", 900, 1200, r"Đổi biến số & tích phân từng phần $\int u\,dv = uv - \int v\,du$", r"Mỗi lần ngươi đổi biến sai, ta lại mọc thêm một cái đầu!", "hydra", "#f5c542", 320, 160, 0),
    ("golem", "Golem Phân Phối", "Boss Xác Suất · Pháo Đài Ngẫu Nhiên", "xac-suat", 850, 1100, r"Kỳ vọng $E(X) = \sum x_i P(X=x_i)$ & Phân phối chuẩn Gauss", r"Xác suất ngươi vượt qua lớp giáp đá $\sum$ của ta chỉ là $0.01\%$!", "golem", "#60a5fa", 280, 140, 0),
    ("titan", "Titan Ôn Thi Cuối Kỳ", "Raid Boss Tổng Hợp · Lâu Đài Chuỗi Số", "giai-tich-1", 1400, 2000, r"Tổng hợp 8 chương Giải tích & Chuỗi lũy thừa $\sum_{n=0}^{\infty} a_n x^n$", r"Ta là sự hội tụ của mọi kỳ thi cuối kỳ! Cả tổ đội của ngươi đã sẵn sàng chưa?", "titan", "#8b5cf6", 800, 350, 0),
]


class SqliteDataRepository(DataRepository):
    """Triển khai DataRepository trên SQLite (hỗ trợ cả file DB lẫn ':memory:' cho Unit Test)."""

    def __init__(self, db_path: Optional[Path | str] = None):
        self.db_path = str(db_path if db_path is not None else DEFAULT_DB_FILE)
        self._is_memory = self.db_path == ":memory:"
        self._lock = threading.RLock()
        self._mem_conn: Optional[sqlite3.Connection] = None
        self._cached_session_secret: Optional[str] = None

    def get_conn(self) -> sqlite3.Connection:
        if self._is_memory:
            if self._mem_conn is None:
                conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys=ON;")
                self._mem_conn = conn
            return self._mem_conn

        conn = sqlite3.connect(
            self.db_path,
            timeout=30.0,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _close_conn(self, conn: sqlite3.Connection) -> None:
        if not self._is_memory:
            conn.close()

    @contextmanager
    def atomic_transaction(self):
        """Khóa RLock + BEGIN IMMEDIATE đảm bảo không bao giờ Lost Update hoặc race condition."""
        with self._lock:
            conn = self.get_conn()
            cur = conn.cursor()
            try:
                cur.execute("BEGIN IMMEDIATE")
                yield conn, cur
                cur.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    cur.execute("ROLLBACK")
                raise
            finally:
                self._close_conn(conn)

    def get_session_secret(self) -> str:
        env_sec = os.environ.get("SESSION_SECRET", "").strip()
        if env_sec:
            return env_sec
        if self._cached_session_secret:
            return self._cached_session_secret
        conn = self.get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key = 'session_secret'").fetchone()
            if row and row["value"]:
                self._cached_session_secret = row["value"]
                return self._cached_session_secret
        finally:
            self._close_conn(conn)
        self._cached_session_secret = secrets.token_hex(32)
        return self._cached_session_secret

    def seed_account_world(self, cur: sqlite3.Cursor, acc_id: str, user_name: str, is_starter_hero: bool = False) -> None:
        now_dt = datetime.datetime.now()
        today = datetime.date.today()

        for idx, r in enumerate(STARTER_REALMS):
            ts = (now_dt - datetime.timedelta(minutes=idx)).isoformat()
            cur.execute("""
            INSERT OR IGNORE INTO realms
            (account_id, id, name, symbol, pages, analyzed_pages, was_truncated, summary, ai_source, ai_warning, raw_excerpt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                acc_id, r["id"], r["name"], r["symbol"], r["pages"], r["analyzed_pages"],
                r["was_truncated"], r["summary"], r["ai_source"], r["ai_warning"], r["summary"], ts,
            ))
            for n in r["nodes"]:
                cur.execute("""
                INSERT OR IGNORE INTO realm_nodes
                (account_id, realm_id, num, name, area, boss_id, boss_name, status, quiz_count, fc_count, accuracy, quote)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    acc_id, r["id"], n["num"], n["name"], n["area"], n["boss_id"], n["boss_name"],
                    n["status"], n["quiz_count"], n["fc_count"], n["accuracy"], n["quote"],
                ))
            for q in r["quiz_bank"]:
                cur.execute("""
                INSERT OR IGNORE INTO questions
                (account_id, realm_id, q_num, chapter, question, options_json, correct, explanation, solved, wrong_attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """, (
                    acc_id, r["id"], q["q_num"], q["chapter"], q["question"],
                    json.dumps(q["options"], ensure_ascii=False), q["correct"], q["explanation"],
                ))
            for fc in r["flashcards"]:
                cur.execute("""
                INSERT OR IGNORE INTO flashcards
                (account_id, realm_id, fc_num, tag, front, prompt, back, next_review_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, '')
                """, (acc_id, r["id"], fc["fc_num"], fc["tag"], fc["front"], fc["prompt"], fc["back"]))

        for b in STARTER_BOSSES:
            cur.execute("""
            INSERT OR IGNORE INTO boss_progress
            (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote, svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]')
            """, (acc_id, *b))

        today_wd = today.weekday()
        if is_starter_hero:
            sched_seed = [
                ("ev1", 0, "19:00", "Quiz Ch.2", "15 phút", "quiz", 0, 0),
                ("ev2", 0, "20:00", "Flashcard", "✓ xong", "flashcard", 1, 1),
                ("ev3", 1, "20:30", "Boss Ch.2", "✓ Đã hạ", "boss", 1, 1),
                ("ev4", 2, "Cả ngày", "❄️ Đóng băng chuỗi", "Ngày bận", "freeze", 1, 1),
                ("ev5", 3, "19:30", "Hầm ngục", "5 câu đến hạn", "dungeon", 0, 0),
                ("ev6", 3, "20:30", "Quiz Ch.3", "✓ 80%", "quiz", 1, 1),
                ("ev7", today_wd, "20:00", "Hầm ngục", "5 câu · 8 phút", "dungeon", 0, 0),
                ("ev8", today_wd, "20:30", "Quiz Ch.3", "12 câu", "quiz", 0, 0),
                ("ev9", today_wd, "Gợi ý AI", "✦ Gợi ý AI", "Ôn quy tắc chuỗi 10 phút", "ai", 0, 0),
                ("ev10", 5, "21:00", "Raid nhóm lớp", "Hydra Tích Phân", "boss", 0, 0),
                ("ev11", 6, "20:00", "Tổng kết tuần", "Nhận rương tuần", "ai", 0, 0),
            ]
        else:
            sched_seed = [
                (f"ev_{acc_id}_1", 0, "19:00", "Quiz Giải tích Ch.1", "15 phút", "quiz", 0, 0),
                (f"ev_{acc_id}_2", today_wd, "20:00", "Ôn tập trọng tâm", "15 phút", "quiz", 0, 0),
                (f"ev_{acc_id}_3", today_wd, "20:30", "Thử thách Rồng Đạo Hàm", "10 phút", "boss", 0, 0),
            ]
        for ev in sched_seed:
            cur.execute("""
            INSERT OR IGNORE INTO schedule_events
            (account_id, id, day_index, time_str, title, sub, ev_type, done, rewarded)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (acc_id, *ev))

        if is_starter_hero:
            quests_seed = [
                ("q1", "Trả lời đúng 10 câu Quiz", "", 120, "gold", 10, 10, 1, 0),
                ("q2", "Hạ 1 Boss chương học", "Kỷ lục: 2:51", 150, "gold", 1, 1, 1, 0),
                ("q3", "Giải cứu 3 câu làm sai (Hầm ngục)", "", 80, "xp", 1, 3, 0, 0),
                ("q4", "Ôn 15 lượt Flashcard", "", 100, "gold", 11, 15, 0, 0),
            ]
        else:
            quests_seed = [
                ("q1", "Trả lời đúng 10 câu Quiz", "", 120, "gold", 0, 10, 0, 0),
                ("q2", "Hạ 1 Boss chương học", "Chưa có kỷ lục", 150, "gold", 0, 1, 0, 0),
                ("q3", "Giải cứu 3 câu làm sai (Hầm ngục)", "", 80, "xp", 0, 3, 0, 0),
                ("q4", "Ôn 15 lượt Flashcard", "", 100, "gold", 0, 15, 0, 0),
            ]
        for q in quests_seed:
            cur.execute("""
            INSERT OR IGNORE INTO account_quests
            (account_id, quest_id, title, sub, reward, reward_type, progress, target, done, claimed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (acc_id, *q))

        if is_starter_hero:
            cur.execute(
                "INSERT OR IGNORE INTO account_adaptive VALUES (?, 4, 5, 0, ?)",
                (acc_id, json.dumps([False, True, False, True, True, True, True, True, True])),
            )
        else:
            cur.execute(
                "INSERT OR IGNORE INTO account_adaptive VALUES (?, 3, 0, 0, ?)",
                (acc_id, json.dumps([True, True, False, True, True])),
            )

        now_iso = now_dt.isoformat()
        if is_starter_hero:
            cur.execute(
                "INSERT INTO chat_messages (account_id, role, text, formula_json, created_at) VALUES (?, 'user', ?, '[]', ?)",
                (acc_id, r"Sao đạo hàm của $\sin(x^2)$ lại có thêm $2x$ vậy?", now_iso),
            )
            cur.execute(
                "INSERT INTO chat_messages (account_id, role, text, formula_json, created_at) VALUES (?, 'assistant', ?, ?, ?)",
                (
                    acc_id,
                    r"Lần trước bạn cũng quên phần này, nên mình giải thích kiểu khác nhé. Hãy hình dung **búp bê Nga**: hàm ngoài là $\sin(u)$, hàm trong là $u = x^2$. Khi lấy đạo hàm, bạn mở từng lớp và nhân kết quả của mỗi lớp lại:",
                    json.dumps([
                        r"$$\text{Lớp ngoài: } (\sin u)' = \cos(u) = \cos(x^2)$$",
                        r"$$\text{Lớp trong: } (x^2)' = 2x$$",
                        r"$$\Rightarrow \text{Nhân lại: } \frac{d}{dx}[\sin(x^2)] = 2x \cdot \cos(x^2)$$",
                    ], ensure_ascii=False),
                    now_iso,
                ),
            )
        else:
            cur.execute(
                "INSERT INTO chat_messages (account_id, role, text, formula_json, created_at) VALUES (?, 'assistant', ?, ?, ?)",
                (
                    acc_id,
                    f"Chào **{user_name}**! Mình là **Hiền triết Gauss** — gia sư AI riêng của bạn. Bạn có thể bấm thử 3 câu luyện nhanh bên dưới hoặc hỏi bất kỳ công thức nào trong giáo trình:",
                    json.dumps([
                        r"$$\frac{d}{dx}[f(g(x))] = f'(g(x)) \cdot g'(x)$$",
                        r"$$\int u\,dv = u \cdot v - \int v\,du$$",
                    ], ensure_ascii=False),
                    now_iso,
                ),
            )

        starter_logs = [
            (4, "quiz", 90, 60, 1), (4, "quiz", 90, 60, 1), (4, "quiz", 0, 0, 0),
            (3, "boss", 250, 120, 1), (3, "quiz", 60, 40, 1),
            (2, "flashcard", 30, 20, 1),
            (1, "quiz", 120, 80, 1), (1, "quiz", 60, 40, 1),
            (0, "quiz", 90, 60, 1), (0, "boss", 180, 90, 1),
        ]
        for days_ago, ev_t, xp_e, gold_e, is_c in starter_logs:
            d_str = (today - datetime.timedelta(days=days_ago)).isoformat()
            cur.execute("""
            INSERT INTO activity_logs (account_id, log_date, event_type, xp_earned, gold_earned, is_correct, meta_text)
            VALUES (?, ?, ?, ?, ?, ?, '')
            """, (acc_id, d_str, ev_t, xp_e, gold_e, is_c))

    def init_schema(self, force_reset: bool = False) -> None:
        with self._lock:
            if force_reset:
                if self._is_memory and self._mem_conn is not None:
                    self._mem_conn.close()
                    self._mem_conn = None
                elif not self._is_memory:
                    db_p = Path(self.db_path)
                    if db_p.exists():
                        db_p.unlink()
                    for suffix in ("-wal", "-shm"):
                        aux = Path(self.db_path + suffix)
                        if aux.exists():
                            aux.unlink()
                self._cached_session_secret = None

            conn = self.get_conn()
            if not self._is_memory:
                conn.execute("PRAGMA journal_mode=WAL;")
            cur = conn.cursor()

            needs_rebuild = False
            try:
                row = cur.execute("SELECT value FROM app_meta WHERE key = 'schema_version'").fetchone()
                if not row or row["value"] != SCHEMA_VERSION:
                    needs_rebuild = True
            except Exception:
                needs_rebuild = True

            if needs_rebuild:
                logger.info("Khởi tạo cơ sở dữ liệu StudyBoss chuẩn hóa phiên bản %s...", SCHEMA_VERSION)
                cur.executescript("""
                PRAGMA foreign_keys=OFF;
                DROP TABLE IF EXISTS activity_logs;
                DROP TABLE IF EXISTS chat_messages;
                DROP TABLE IF EXISTS account_adaptive;
                DROP TABLE IF EXISTS account_quests;
                DROP TABLE IF EXISTS schedule_events;
                DROP TABLE IF EXISTS boss_progress;
                DROP TABLE IF EXISTS flashcards;
                DROP TABLE IF EXISTS questions;
                DROP TABLE IF EXISTS realm_nodes;
                DROP TABLE IF EXISTS realms;
                DROP TABLE IF EXISTS raid_state;
                DROP TABLE IF EXISTS shop_catalog;
                DROP TABLE IF EXISTS account_states;
                DROP TABLE IF EXISTS app_state;
                DROP TABLE IF EXISTS boss_models;
                DROP TABLE IF EXISTS accounts;
                DROP TABLE IF EXISTS app_meta;
                PRAGMA foreign_keys=ON;

                CREATE TABLE app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE TABLE accounts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    title TEXT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_admin INTEGER DEFAULT 0,
                    avatar_icon TEXT,
                    theme_id TEXT DEFAULT 'night',
                    frame_id TEXT DEFAULT 'frame_gold',
                    level INTEGER DEFAULT 1,
                    xp INTEGER DEFAULT 0,
                    xp_next INTEGER DEFAULT 250,
                    total_xp INTEGER DEFAULT 0,
                    streak INTEGER DEFAULT 1,
                    gold INTEGER DEFAULT 1000,
                    freeze_count INTEGER DEFAULT 1,
                    hearts INTEGER DEFAULT 5,
                    max_hearts INTEGER DEFAULT 5,
                    goal TEXT DEFAULT 'high_score',
                    daily_minutes INTEGER DEFAULT 15,
                    reminder_time TEXT DEFAULT '20:30',
                    rpg_class TEXT DEFAULT 'Chiến binh',
                    last_claimed_week TEXT DEFAULT '',
                    raid_damage INTEGER DEFAULT 0,
                    last_quest_reset_date TEXT DEFAULT '',
                    active_mine_id INTEGER DEFAULT 0,
                    inventory_json TEXT
                );

                CREATE TABLE shop_catalog (
                    id TEXT PRIMARY KEY,
                    category TEXT,
                    name TEXT,
                    description TEXT,
                    icon TEXT,
                    price INTEGER,
                    max_stack INTEGER,
                    meta_value TEXT
                );

                CREATE TABLE realms (
                    account_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    symbol TEXT,
                    pages INTEGER DEFAULT 1,
                    analyzed_pages INTEGER DEFAULT 1,
                    was_truncated INTEGER DEFAULT 0,
                    summary TEXT,
                    ai_source TEXT,
                    ai_warning TEXT DEFAULT '',
                    raw_excerpt TEXT DEFAULT '',
                    created_at TEXT,
                    PRIMARY KEY (account_id, id),
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE realm_nodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    realm_id TEXT NOT NULL,
                    num INTEGER NOT NULL,
                    name TEXT,
                    area TEXT,
                    boss_id TEXT,
                    boss_name TEXT,
                    status TEXT DEFAULT 'locked',
                    quiz_count INTEGER DEFAULT 10,
                    fc_count INTEGER DEFAULT 8,
                    accuracy INTEGER DEFAULT 0,
                    quote TEXT,
                    UNIQUE (account_id, realm_id, num),
                    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
                );

                CREATE TABLE questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    realm_id TEXT NOT NULL,
                    q_num INTEGER NOT NULL,
                    chapter TEXT,
                    question TEXT NOT NULL,
                    options_json TEXT NOT NULL,
                    correct INTEGER NOT NULL,
                    explanation TEXT,
                    solved INTEGER DEFAULT 0,
                    wrong_attempts INTEGER DEFAULT 0,
                    UNIQUE (account_id, realm_id, q_num),
                    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
                );

                CREATE TABLE flashcards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    realm_id TEXT NOT NULL,
                    fc_num INTEGER NOT NULL,
                    tag TEXT,
                    front TEXT NOT NULL,
                    prompt TEXT,
                    back TEXT NOT NULL,
                    next_review_date TEXT DEFAULT '',
                    UNIQUE (account_id, realm_id, fc_num),
                    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
                );

                CREATE TABLE boss_progress (
                    account_id TEXT NOT NULL,
                    boss_id TEXT NOT NULL,
                    name TEXT,
                    chapter_label TEXT,
                    realm_id TEXT,
                    hp INTEGER,
                    max_hp INTEGER,
                    weakness TEXT,
                    quote TEXT,
                    svg_type TEXT,
                    accent_color TEXT,
                    reward_xp INTEGER,
                    reward_gold INTEGER,
                    defeated INTEGER DEFAULT 0,
                    phase2_matched_json TEXT DEFAULT '[]',
                    PRIMARY KEY (account_id, boss_id),
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE schedule_events (
                    account_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    day_index INTEGER NOT NULL,
                    time_str TEXT,
                    title TEXT NOT NULL,
                    sub TEXT,
                    ev_type TEXT DEFAULT 'quiz',
                    done INTEGER DEFAULT 0,
                    rewarded INTEGER DEFAULT 0,
                    PRIMARY KEY (account_id, id),
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE account_quests (
                    account_id TEXT NOT NULL,
                    quest_id TEXT NOT NULL,
                    title TEXT,
                    sub TEXT DEFAULT '',
                    reward INTEGER,
                    reward_type TEXT,
                    progress INTEGER DEFAULT 0,
                    target INTEGER DEFAULT 1,
                    done INTEGER DEFAULT 0,
                    claimed INTEGER DEFAULT 0,
                    PRIMARY KEY (account_id, quest_id),
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE account_adaptive (
                    account_id TEXT PRIMARY KEY,
                    difficulty INTEGER DEFAULT 3,
                    streak_correct INTEGER DEFAULT 0,
                    streak_wrong INTEGER DEFAULT 0,
                    history_json TEXT DEFAULT '[]',
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    formula_json TEXT DEFAULT '[]',
                    created_at TEXT,
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    log_date TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    xp_earned INTEGER DEFAULT 0,
                    gold_earned INTEGER DEFAULT 0,
                    is_correct INTEGER,
                    meta_text TEXT DEFAULT '',
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );

                CREATE TABLE raid_state (
                    id TEXT PRIMARY KEY,
                    hp INTEGER,
                    max_hp INTEGER,
                    round_id TEXT NOT NULL DEFAULT 'round-1',
                    logs_json TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_accounts_total_xp ON accounts(total_xp DESC);
                CREATE INDEX IF NOT EXISTS idx_activity_acc_date ON activity_logs(account_id, log_date);
                """)

                session_sec = os.environ.get("SESSION_SECRET", "").strip() or secrets.token_hex(32)
                self._cached_session_secret = session_sec
                cur.execute("INSERT INTO app_meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
                cur.execute("INSERT INTO app_meta VALUES ('session_secret', ?)", (session_sec,))

                demo_hash = hash_password(DEMO_DEFAULT_PASSWORD)
                inv_guest = json.dumps({"owned": {"heal": 3, "fifty": 4, "skip": 2, "freeze": 1, "av_knight": 1, "th_night": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})
                inv_peter = json.dumps({"owned": {"heal": 3, "fifty": 5, "skip": 2, "freeze": 2, "av_knight": 1, "th_night": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})
                inv_linh = json.dumps({"owned": {"heal": 4, "fifty": 4, "skip": 1, "freeze": 1, "av_knight": 1, "av_mage": 1, "th_night": 1, "fr_gold": 1, "fr_ice": 1}, "equipped": {"avatar": "av_mage", "theme": "th_night", "frame": "fr_ice"}})
                inv_minh = json.dumps({"owned": {"heal": 5, "fifty": 6, "skip": 3, "freeze": 2, "av_knight": 1, "av_dragon": 1, "th_night": 1, "fr_gold": 1, "fr_fire": 1}, "equipped": {"avatar": "av_dragon", "theme": "th_night", "frame": "fr_fire"}})
                inv_an = json.dumps({"owned": {"heal": 2, "fifty": 3, "skip": 1, "freeze": 1, "av_knight": 1, "th_night": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})

                seed_accounts = [
                    ("guest", "Học viên", "Học viên Trải nghiệm", "Tân Binh Học Thuật", "guest@studyboss.vn", demo_hash, 0, "🎓", "night", "frame_gold", 5, 450, 3, 950, 1, 5, 5, "high_score", 15, "20:30", "Chiến binh", "", 3200, inv_guest),
                    ("peter", "Peter", "Peter Mai", "Quản trị · Hiệp sĩ Giải tích", "peter@studyboss.vn", demo_hash, 1, "P", "night", "frame_gold", 12, 2840, 12, 1850, 2, 4, 5, "high_score", 15, "20:30", "Chiến binh", "", 12400, inv_peter),
                    ("linh", "Linh", "Linh Nguyễn", "Đại Pháp Sư Đạo Hàm", "linh@studyboss.vn", demo_hash, 0, "🔮", "night", "frame_ice", 11, 2610, 8, 1520, 1, 5, 5, "deep_understand", 30, "20:00", "Pháp sư", "", 10800, inv_linh),
                    ("minh", "Minh", "Hoàng Mai Minh", "Kỵ Sĩ Rồng Đạo Hàm", "minh@studyboss.vn", demo_hash, 0, "🐉", "night", "frame_fire", 10, 2205, 5, 2100, 2, 5, 5, "high_score", 30, "21:00", "Chiến binh", "", 8300, inv_minh),
                    ("an", "An", "An Trần", "Hộ Vệ Chuỗi Số", "an@studyboss.vn", demo_hash, 0, "A", "night", "frame_gold", 9, 1980, 3, 1150, 1, 4, 5, "quick_review", 15, "19:30", "Hộ vệ", "", 6500, inv_an),
                ]
                for row in seed_accounts:
                    (aid, name, fname, title, email, pwh, is_adm, av, th, fr,
                     lvl, cur_xp, streak, gold, freeze, hearts, max_h,
                     goal, mins, rem, cls, claimed_wk, raid_dmg, inv_j) = row
                    prog = calculate_level_progress(total_xp_from_level(lvl, cur_xp))
                    cur.execute("""
                    INSERT INTO accounts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'',0,?)
                    """, (
                        aid, name, fname, title, email, pwh, is_adm, av, th, fr,
                        prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
                        streak, gold, freeze, hearts, max_h, goal, mins, rem, cls, claimed_wk, raid_dmg, inv_j,
                    ))

                shop_seed = [
                    ("heal", "consumable", "Bình máu", "Hồi 1 tim ngay trong trận Boss", "❤️", 120, 99, "heal"),
                    ("fifty", "consumable", "Gợi ý 50/50", "Loại bỏ 2 đáp án sai trong câu hỏi", "½", 80, 99, "fifty"),
                    ("skip", "consumable", "Bỏ qua câu", "Qua câu hỏi hiện tại mà không mất tim", "»", 150, 99, "skip"),
                    ("freeze", "consumable", "Đóng băng chuỗi", "Giữ chuỗi ngày học khi bận 1 ngày", "❄️", 200, 3, "freeze"),
                    ("av_knight", "avatar", "Hiệp sĩ Giải tích", "Trang bị danh hiệu Hiệp sĩ Giải tích", "🛡️", 0, 1, "Hiệp sĩ Giải tích"),
                    ("av_mage", "avatar", "Đại Pháp sư Đạo hàm", "Trang bị hiệu ứng Pháp sư phép thuật", "🧙", 500, 1, "Đại Pháp Sư Đạo Hàm"),
                    ("av_dragon", "avatar", "Kỵ sĩ Rồng Lửa", "Huy hiệu Kỵ sĩ Rồng tối thượng", "🐉", 800, 1, "Kỵ Sĩ Rồng Đạo Hàm"),
                    ("th_night", "theme", "Nền Đêm Học Thuật", "Giao diện Đêm sâu chuẩn bảo vệ mắt", "🌌", 0, 1, "night"),
                    ("th_sunset", "theme", "Nền Hoàng Hôn Đỏ", "Giao diện Hoàng hôn chiến đấu rực lửa", "🌅", 350, 1, "sunset"),
                    ("th_emerald", "theme", "Nền Rừng Ngọc Bích", "Giao diện Ngọc bích thư thái", "🌲", 350, 1, "emerald"),
                    ("fr_gold", "frame", "Khung Vàng Hoàng Gia", "Khung viền vàng mặc định của Học viên", "🟨", 0, 1, "frame_gold"),
                    ("fr_ice", "frame", "Khung Băng Tinh Khiết", "Khung viền xanh băng huyền ảo", "💎", 400, 1, "frame_ice"),
                    ("fr_fire", "frame", "Khung Rồng Lửa", "Khung viền rực cháy của Kỵ sĩ", "🔥", 600, 1, "frame_fire"),
                ]
                cur.executemany("INSERT INTO shop_catalog VALUES (?,?,?,?,?,?,?,?)", shop_seed)

                raid_logs = [
                    {"actor": "Linh", "action": "hạ 1 câu sét đánh", "dmg": "-420"},
                    {"actor": "Peter", "action": "combo ×8", "dmg": "-960"},
                    {"actor": "Minh", "action": "giải cứu 3 câu hầm ngục", "dmg": "-300"},
                    {"actor": "An", "action": "dùng bình máu cho cả nhóm", "dmg": "+1 ❤️"},
                    {"actor": "Titan", "action": "vào giai đoạn 2 lúc 50% HP", "dmg": "🔥"},
                ]
                cur.execute("INSERT INTO raid_state VALUES ('main', 34000, 100000, 'round-1', ?)", (json.dumps(raid_logs, ensure_ascii=False),))

                self.seed_account_world(cur, "guest", "Học viên", is_starter_hero=True)
                self.seed_account_world(cur, "peter", "Peter", is_starter_hero=True)
                self.seed_account_world(cur, "linh", "Linh", is_starter_hero=False)
                self.seed_account_world(cur, "minh", "Minh", is_starter_hero=False)
                self.seed_account_world(cur, "an", "An", is_starter_hero=False)
                conn.commit()
            else:
                # Bổ sung index an toàn trên DB đã tồn tại mà không xóa cột cũ
                cur.execute("CREATE INDEX IF NOT EXISTS idx_accounts_total_xp ON accounts(total_xp DESC)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_activity_acc_date ON activity_logs(account_id, log_date)")
                conn.commit()

            self._close_conn(conn)

    def account_exists(self, acc_id: str) -> bool:
        conn = self.get_conn()
        try:
            return bool(conn.execute("SELECT 1 FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        finally:
            self._close_conn(conn)

    @staticmethod
    def _build_user_dto(raw_row: dict, rank: int) -> dict:
        user = dict(raw_row)
        user.pop("password_hash", None)
        user["rank"] = rank
        user.update(calculate_level_progress(user.get("total_xp", 0)))
        user["weekly_chest_claimed"] = user.get("last_claimed_week") == current_iso_week_key()
        user["is_guest"] = user["id"] == "guest"

        inv_data = json.loads(user.get("inventory_json") or "{}")
        owned_map = inv_data.get("owned", {})
        user["inventory"] = {
            "heal": owned_map.get("heal", 0),
            "fifty": owned_map.get("fifty", 0),
            "skip": owned_map.get("skip", 0),
            "freeze": owned_map.get("freeze", 0),
            **owned_map,
        }
        user["theme"] = user["theme_id"]
        user["avatar"] = user["avatar_icon"]
        return user

    @staticmethod
    def _public_leaderboard_dto(acc: dict, rank: int) -> dict:
        prog = calculate_level_progress(acc.get("total_xp", 0))
        return {
            "id": acc["id"],
            "name": acc["name"],
            "full_name": acc["full_name"],
            "title": acc.get("title") or "",
            "avatar_icon": acc.get("avatar_icon") or "🎓",
            "frame_id": acc.get("frame_id") or "frame_gold",
            "level": prog["level"],
            "current_level_xp": prog["current_level_xp"],
            "xp_next": prog["xp_next"],
            "total_xp": prog["total_xp"],
            "streak": int(acc.get("streak") or 0),
            "gold": int(acc.get("gold") or 0),
            "raid_damage": int(acc.get("raid_damage") or 0),
            "daily_minutes": int(acc.get("daily_minutes") or 15),
            "rank": rank,
        }

    def get_user_summary(self, acc_id: str) -> Optional[Dict[str, Any]]:
        """Truy vấn nhẹ thông tin 1 user + rank qua SQL COUNT(*) thay vì load toàn bộ state."""
        conn = self.get_conn()
        try:
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            if not row:
                return None
            raw = dict(row)
            rank_row = conn.execute(
                "SELECT COUNT(*) + 1 AS rnk FROM accounts WHERE total_xp > ?",
                (int(raw.get("total_xp") or 0),),
            ).fetchone()
            rank = int(rank_row["rnk"]) if rank_row else 1
            return self._build_user_dto(raw, rank)
        finally:
            self._close_conn(conn)

    def get_schedule_only(self, acc_id: str) -> Dict[str, Any]:
        """Chỉ truy vấn schedule_events của user, không load realms/quiz/leaderboard."""
        conn = self.get_conn()
        try:
            today = datetime.date.today()
            monday = today - datetime.timedelta(days=today.weekday())
            iso_week = today.isocalendar()[1]
            vn_weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
            day_labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

            ev_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM schedule_events WHERE account_id = ? ORDER BY day_index ASC, time_str ASC",
                    (acc_id,),
                ).fetchall()
            ]
            events_by_day: Dict[int, List[dict]] = {i: [] for i in range(7)}
            for ev in ev_rows:
                di = int(ev["day_index"]) if 0 <= int(ev["day_index"]) <= 6 else today.weekday()
                events_by_day[di].append({
                    "id": ev["id"],
                    "time": ev["time_str"],
                    "title": ev["title"],
                    "sub": ev["sub"],
                    "type": ev["ev_type"],
                    "done": bool(ev["done"]),
                    "rewarded": bool(ev["rewarded"]),
                })

            schedule = []
            for i in range(7):
                d = monday + datetime.timedelta(days=i)
                is_today = d == today
                schedule.append({
                    "day": "HÔM NAY" if is_today else day_labels[i],
                    "date": d.day,
                    "iso_date": d.isoformat(),
                    "is_today": is_today,
                    "events": events_by_day[i],
                })
            return {
                "schedule": schedule,
                "calendar_meta": {
                    "month_label": f"Tháng {today.month}, {today.year}",
                    "today_full": f"{vn_weekdays[today.weekday()]}, {today.day} tháng {today.month}, {today.year}",
                    "week_number": iso_week,
                    "week_key": current_iso_week_key(),
                },
            }
        finally:
            self._close_conn(conn)

    @staticmethod
    def _compute_dynamic_calendar_and_stats(cur: sqlite3.Cursor, acc_id: str, bosses: list) -> dict:
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        iso_week = today.isocalendar()[1]
        vn_weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Bảy", "Chủ Nhật"]
        vn_weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
        day_labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

        ev_rows = [
            dict(r)
            for r in cur.execute(
                "SELECT * FROM schedule_events WHERE account_id = ? ORDER BY day_index ASC, time_str ASC",
                (acc_id,),
            ).fetchall()
        ]
        events_by_day: Dict[int, List[dict]] = {i: [] for i in range(7)}
        for ev in ev_rows:
            di = int(ev["day_index"]) if 0 <= int(ev["day_index"]) <= 6 else today.weekday()
            events_by_day[di].append({
                "id": ev["id"],
                "time": ev["time_str"],
                "title": ev["title"],
                "sub": ev["sub"],
                "type": ev["ev_type"],
                "done": bool(ev["done"]),
                "rewarded": bool(ev["rewarded"]),
            })

        schedule = []
        for i in range(7):
            d = monday + datetime.timedelta(days=i)
            is_today = d == today
            schedule.append({
                "day": "HÔM NAY" if is_today else day_labels[i],
                "date": d.day,
                "iso_date": d.isoformat(),
                "is_today": is_today,
                "events": events_by_day[i],
            })

        # Tổng hợp trực tiếp bằng SQL GROUP BY thay vì load toàn bộ raw log về Python
        week_start_str = monday.isoformat()
        agg_rows = cur.execute(
            """
            SELECT log_date,
                   COALESCE(SUM(xp_earned), 0) AS sum_xp,
                   COUNT(CASE WHEN is_correct IS NOT NULL THEN 1 END) AS cnt_answered,
                   COUNT(CASE WHEN is_correct = 1 THEN 1 END) AS cnt_correct
            FROM activity_logs
            WHERE account_id = ? AND log_date >= ?
            GROUP BY log_date
            """,
            (acc_id, week_start_str),
        ).fetchall()

        xp_by_day = {i: 0 for i in range(7)}
        total_answered = 0
        total_correct = 0
        for r in agg_rows:
            try:
                d_obj = datetime.date.fromisoformat(r["log_date"])
                idx = (d_obj - monday).days
                if 0 <= idx <= 6:
                    xp_by_day[idx] += int(r["sum_xp"] or 0)
            except Exception:
                pass
            total_answered += int(r["cnt_answered"] or 0)
            total_correct += int(r["cnt_correct"] or 0)

        max_day_xp = max(100, max(xp_by_day.values()))
        daily_xp_bars = []
        for i in range(7):
            d = monday + datetime.timedelta(days=i)
            xp_v = xp_by_day[i]
            daily_xp_bars.append({
                "label": "Hôm nay" if d == today else day_labels[i],
                "xp": xp_v,
                "height_pct": min(100, max(6, int((xp_v / max_day_xp) * 100))) if xp_v > 0 else 4,
                "is_today": d == today,
            })

        accuracy_pct = int((total_correct / total_answered) * 100) if total_answered > 0 else 0
        bosses_defeated = sum(1 for b in bosses if b.get("defeated"))

        return {
            "schedule": schedule,
            "calendar_meta": {
                "month_label": f"Tháng {today.month}, {today.year}",
                "today_full": f"{vn_weekdays[today.weekday()]}, {today.day} tháng {today.month}, {today.year}",
                "week_number": iso_week,
                "week_key": current_iso_week_key(),
            },
            "stats_summary": {
                "total_answered": total_answered,
                "accuracy_pct": accuracy_pct,
                "bosses_defeated": bosses_defeated,
                "daily_xp_bars": daily_xp_bars,
                "weekly_xp_total": sum(xp_by_day.values()),
            },
        }

    def get_full_state(self, acc_id: str = "guest", include_answers: bool = False) -> dict:
        conn = self.get_conn()
        try:
            cur = conn.cursor()
            raw_accounts = [dict(r) for r in cur.execute("SELECT * FROM accounts ORDER BY total_xp DESC").fetchall()]

            public_leaderboard = []
            active_raw = None
            active_rank = 1
            for idx, a in enumerate(raw_accounts):
                rank = idx + 1
                public_leaderboard.append(self._public_leaderboard_dto(a, rank))
                if a["id"] == acc_id:
                    active_raw = a
                    active_rank = rank

            if active_raw is None:
                active_raw = next((a for a in raw_accounts if a["id"] == "guest"), raw_accounts[0])
                active_rank = next((p["rank"] for p in public_leaderboard if p["id"] == active_raw["id"]), 1)

            actual_id = active_raw["id"]
            active_user = self._build_user_dto(active_raw, active_rank)
            inv_data = json.loads(active_raw.get("inventory_json") or "{}")
            owned_map = inv_data.get("owned", {})
            equipped_map = inv_data.get("equipped", {})

            catalog_rows = [dict(r) for r in cur.execute("SELECT * FROM shop_catalog").fetchall()]
            shop_items = []
            for item in catalog_rows:
                cid = item["id"]
                cat = item["category"]
                owned_cnt = owned_map.get(cid, 1 if item["price"] == 0 else 0)
                is_eq = equipped_map.get(cat) == cid
                shop_items.append({**item, "owned_count": owned_cnt, "equipped": 1 if is_eq else 0})

            boss_rows = [
                dict(r)
                for r in cur.execute("SELECT * FROM boss_progress WHERE account_id = ?", (actual_id,)).fetchall()
            ]
            for b in boss_rows:
                b["id"] = b["boss_id"]
                b["phase2_matched"] = json.loads(b.get("phase2_matched_json") or "[]")
            bosses_dict = {b["boss_id"]: b for b in boss_rows}

            realm_rows = [
                dict(r)
                for r in cur.execute(
                    "SELECT * FROM realms WHERE account_id = ? ORDER BY created_at DESC", (actual_id,)
                ).fetchall()
            ]

            nodes_by_realm = collections.defaultdict(list)
            for n in cur.execute("SELECT * FROM realm_nodes WHERE account_id = ? ORDER BY num ASC", (actual_id,)).fetchall():
                nd = dict(n)
                nodes_by_realm[nd["realm_id"]].append(nd)

            today_str = datetime.date.today().isoformat()
            questions_by_realm = collections.defaultdict(list)
            for q in cur.execute("SELECT * FROM questions WHERE account_id = ? ORDER BY q_num ASC", (actual_id,)).fetchall():
                qd = dict(q)
                item = {
                    "id": qd["id"],
                    "q_num": qd["q_num"],
                    "realm_id": qd["realm_id"],
                    "chapter": qd["chapter"],
                    "question": qd["question"],
                    "options": json.loads(qd["options_json"]),
                    "solved": bool(qd["solved"]),
                    "in_dungeon": int(qd.get("wrong_attempts") or 0) > 0,
                }
                if include_answers:
                    item["correct"] = int(qd["correct"])
                    item["explanation"] = qd["explanation"]
                questions_by_realm[qd["realm_id"]].append(item)

            fc_by_realm = collections.defaultdict(list)
            for f in cur.execute("SELECT * FROM flashcards WHERE account_id = ? ORDER BY fc_num ASC", (actual_id,)).fetchall():
                fd = dict(f)
                nxt = fd.get("next_review_date") or ""
                is_due = (not nxt) or (nxt <= today_str)
                fc_by_realm[fd["realm_id"]].append({
                    "id": fd["id"],
                    "fc_num": fd["fc_num"],
                    "realm_id": fd["realm_id"],
                    "tag": fd["tag"],
                    "front": fd["front"],
                    "prompt": fd["prompt"],
                    "back": fd["back"],
                    "next_review_date": nxt,
                    "is_due": is_due,
                })

            realms = []
            for r in realm_rows:
                rid = r["id"]
                nodes = nodes_by_realm[rid]
                quiz_bank = questions_by_realm[rid]
                flashcards = fc_by_realm[rid]
                done_cnt = sum(1 for n in nodes if "done" in (n.get("status") or ""))
                total_cnt = max(1, len(nodes))
                progress_pct = min(100, int((done_cnt / total_cnt) * 100)) if done_cnt > 0 else 15
                next_boss_node = next((n for n in nodes if n.get("status") == "current"), nodes[0] if nodes else {"boss_name": "Rồng Học Thuật"})
                realms.append({
                    "id": rid,
                    "name": r["name"],
                    "symbol": r["symbol"],
                    "pages": r["pages"],
                    "analyzed_pages": r["analyzed_pages"],
                    "was_truncated": bool(r["was_truncated"]),
                    "chapters_done": done_cnt,
                    "chapters_total": len(nodes),
                    "next_boss": next_boss_node.get("boss_name", "Rồng Học Thuật"),
                    "progress": progress_pct,
                    "summary": r["summary"],
                    "ai_source": r["ai_source"],
                    "ai_warning": r["ai_warning"] or "",
                    "raw_excerpt": r["raw_excerpt"] or "",
                    "nodes": nodes,
                    "quiz_bank": quiz_bank,
                    "flashcards": flashcards,
                })

            q_rows = [
                dict(r)
                for r in cur.execute("SELECT * FROM account_quests WHERE account_id = ? ORDER BY quest_id ASC", (actual_id,)).fetchall()
            ]
            quests = [
                {
                    "id": r["quest_id"], "title": r["title"], "sub": r["sub"],
                    "reward": r["reward"], "reward_type": r["reward_type"],
                    "progress": r["progress"], "target": r["target"],
                    "done": bool(r["done"]), "claimed": bool(r["claimed"]),
                }
                for r in q_rows
            ]

            ad_row = cur.execute("SELECT * FROM account_adaptive WHERE account_id = ?", (actual_id,)).fetchone()
            adaptive = {
                "difficulty": ad_row["difficulty"],
                "streak_correct": ad_row["streak_correct"],
                "streak_wrong": ad_row["streak_wrong"],
                "history": json.loads(ad_row["history_json"] or "[]"),
            } if ad_row else {"difficulty": 3, "streak_correct": 0, "streak_wrong": 0, "history": []}

            chat_rows = [
                dict(r)
                for r in cur.execute(
                    "SELECT * FROM (SELECT * FROM chat_messages WHERE account_id = ? ORDER BY id DESC LIMIT 50) ORDER BY id ASC",
                    (actual_id,),
                ).fetchall()
            ]
            gauss_chat = [
                {"role": r["role"], "text": r["text"], "formula": json.loads(r["formula_json"] or "[]")}
                for r in chat_rows
            ]

            raid_row = cur.execute("SELECT * FROM raid_state WHERE id = 'main'").fetchone()
            raid_boss = {
                "hp": raid_row["hp"],
                "max_hp": raid_row["max_hp"],
                "round_id": raid_row["round_id"],
                "logs": json.loads(raid_row["logs_json"] or "[]"),
            } if raid_row else {"hp": 34000, "max_hp": 100000, "round_id": "round-1", "logs": []}

            dyn = self._compute_dynamic_calendar_and_stats(cur, actual_id, boss_rows)
            default_quiz = realms[0]["quiz_bank"] if realms else []
            default_fc = realms[0]["flashcards"] if realms else []

            return {
                "user": active_user,
                "accounts": public_leaderboard,
                "leaderboard": public_leaderboard,
                "shop_items": shop_items,
                "bosses": bosses_dict,
                "boss_list": boss_rows,
                "boss": bosses_dict.get("dragon", boss_rows[0] if boss_rows else {}),
                "realms": realms,
                "quiz_bank": default_quiz,
                "flashcards": default_fc,
                "quests": quests,
                "adaptive": adaptive,
                "gauss_chat": gauss_chat,
                "raid_boss": raid_boss,
                "has_gemini_key": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
                "dev_mode": os.environ.get("DEV_MODE", "0") == "1",
                **dyn,
            }
        finally:
            self._close_conn(conn)

    # ==================== DOMAIN HELPERS DÙNG TRONG TRANSACTION ====================

    @staticmethod
    def reward_account_sql(cur: sqlite3.Cursor, acc_id: str, xp_add: int = 0, gold_add: int = 0, raid_dmg_add: int = 0) -> None:
        row = cur.execute("SELECT total_xp, gold, raid_damage FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if not row:
            return
        new_total_xp = max(0, int(row["total_xp"]) + int(xp_add))
        prog = calculate_level_progress(new_total_xp)
        cur.execute(
            """
            UPDATE accounts
            SET level = ?, xp = ?, xp_next = ?, total_xp = ?, gold = ?, raid_damage = ?
            WHERE id = ?
            """,
            (
                prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
                int(row["gold"]) + int(gold_add),
                int(row["raid_damage"]) + int(raid_dmg_add),
                acc_id,
            ),
        )

    @staticmethod
    def log_activity(
        cur: sqlite3.Cursor,
        acc_id: str,
        event_type: str,
        xp_earned: int = 0,
        gold_earned: int = 0,
        is_correct: Optional[int] = None,
        meta_text: str = "",
    ) -> None:
        today_str = datetime.date.today().isoformat()
        cur.execute(
            """
            INSERT INTO activity_logs (account_id, log_date, event_type, xp_earned, gold_earned, is_correct, meta_text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (acc_id, today_str, event_type, int(xp_earned), int(gold_earned), is_correct, meta_text),
        )

    @staticmethod
    def verify_question_sql(
        cur: sqlite3.Cursor, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""
    ) -> Optional[dict]:
        if realm_id:
            row = cur.execute(
                "SELECT * FROM questions WHERE account_id = ? AND realm_id = ? AND id = ?",
                (acc_id, realm_id, question_id),
            ).fetchone()
        else:
            row = cur.execute(
                "SELECT * FROM questions WHERE account_id = ? AND id = ?",
                (acc_id, question_id),
            ).fetchone()
        if not row:
            return None
        row = dict(row)
        return {
            "db_id": row["id"],
            "question_id": row["id"],
            "realm_id": row["realm_id"],
            "correct": int(selected_index) == int(row["correct"]),
            "correct_idx": int(row["correct"]),
            "explanation": row["explanation"] or "",
            "already_solved": bool(row["solved"]),
            "wrong_attempts": int(row.get("wrong_attempts") or 0),
        }
