"""Dữ liệu khởi tạo mặc định (Starter Realms, Bosses, Shop, Raid) và hàm seed theo tài khoản."""

import datetime
import json
import sqlite3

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
        "confidence_band": "high",
        "source_excerpt": r"Tích phân là phép ngược của đạo hàm: $\int f'(x)\,dx = f(x) + C$.",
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
                "q_num": 1, "node_num": 3, "difficulty": 3, "bloom_level": "apply",
                "chapter": "CH.2 · ĐẠO HÀM · QUY TẮC CHUỖI",
                "question": r"Đạo hàm của hàm số $f(x) = \sin(x^2)$ là?",
                "options": [r"$\cos(x^2)$", r"$2x \cdot \cos(x^2)$", r"$2x \cdot \sin(x^2)$", r"$-2x \cdot \cos(x^2)$"],
                "correct": 1,
                "explanation": r"Áp dụng quy tắc chuỗi: $(\sin u)' = u' \cdot \cos u$ với $u = x^2 \Rightarrow u' = 2x$, ta được $2x \cdot \cos(x^2)$. Đáp án $\cos(x^2)$ sai vì quên nhân đạo hàm hàm trong $u'(x)=2x$.",
                "source_excerpt": r"Quy tắc đạo hàm hàm hợp $[f(g(x))]' = f'(g(x))\cdot g'(x)$.",
                "source_page": 42, "confidence_score": 0.95, "confidence_level": "high",
            },
            {
                "q_num": 2, "node_num": 3, "difficulty": 2, "bloom_level": "understand",
                "chapter": "CH.2 · ĐẠO HÀM · HÀM MŨ",
                "question": r"Đạo hàm của hàm số $y = e^{3x}$ là?",
                "options": [r"$e^{3x}$", r"$3 \cdot e^{3x}$", r"$3x \cdot e^{3x-1}$", r"$\frac{e^{3x}}{3}$"],
                "correct": 1,
                "explanation": r"Áp dụng $(e^u)' = u' \cdot e^u$ với $u = 3x \Rightarrow u' = 3$, suy ra $y' = 3 \cdot e^{3x}$. Tránh nhầm với công thức lũy thừa $x^n$ (sinh ra đáp án sai $3x\cdot e^{3x-1}$).",
                "source_excerpt": r"Đạo hàm hàm mũ hợp: $(e^{u(x)})' = u'(x) \cdot e^{u(x)}$.",
                "source_page": 48, "confidence_score": 0.95, "confidence_level": "high",
            },
            {
                "q_num": 3, "node_num": 4, "difficulty": 4, "bloom_level": "apply",
                "chapter": "CH.3 · TÍCH PHÂN · ĐỔI BIẾN SỐ",
                "question": r"Nguyên hàm $\int 2x \cdot \cos(x^2)\,dx$ bằng?",
                "options": [r"$\sin(x^2) + C$", r"$-\sin(x^2) + C$", r"$\cos(x^2) + C$", r"$x^2 \sin(x^2) + C$"],
                "correct": 0,
                "explanation": r"Đặt $u = x^2 \Rightarrow du = 2x\,dx$. Khi đó $\int \cos(u)\,du = \sin(u) + C = \sin(x^2) + C$. Tránh nhầm dấu với đạo hàm $(\cos u)' = -\sin u$.",
                "source_excerpt": r"Đổi biến số trong tích phân $\int f(g(x))g'(x)\,dx = \int f(u)\,du$.",
                "source_page": 86, "confidence_score": 0.94, "confidence_level": "high",
            },
            {
                "q_num": 4, "node_num": 4, "difficulty": 5, "bloom_level": "analyze_trap",
                "chapter": "CH.3 · TÍCH PHÂN TỪNG PHẦN",
                "question": r"Giá trị của tích phân xác định $I = \int_0^\pi x \cdot \sin(x)\,dx$ là?",
                "options": [r"$0$", r"$\pi$", r"$2\pi$", r"$-\pi$"],
                "correct": 1,
                "explanation": r"Đặt $u = x, dv = \sin(x)\,dx \Rightarrow I = \left[-x\cos(x)\right]_0^\pi + \int_0^\pi \cos(x)\,dx = \pi + 0 = \pi$. Lỗi phổ biến là quên dấu trừ ở nguyên hàm $\int \sin x\,dx = -\cos x$.",
                "source_excerpt": r"Tích phân từng phần $\int u\,dv = uv - \int v\,du$.",
                "source_page": 94, "confidence_score": 0.96, "confidence_level": "high",
            },
            {
                "q_num": 5, "node_num": 3, "difficulty": 4, "bloom_level": "analyze_trap",
                "chapter": "CH.2 · ĐẠO HÀM · LOGARIT",
                "question": r"Đạo hàm của hàm số $f(x) = \ln(x^2 + 1)$ là?",
                "options": [r"$\frac{1}{x^2 + 1}$", r"$\frac{2x}{x^2 + 1}$", r"$\frac{2}{x^2 + 1}$", r"$\frac{x}{x^2 + 1}$"],
                "correct": 1,
                "explanation": r"Ta có $(\ln u)' = \frac{u'}{u} = \frac{(x^2 + 1)'}{x^2 + 1} = \frac{2x}{x^2 + 1}$. Đáp án $\frac{1}{x^2+1}$ sai vì bỏ sót tử số $u'(x) = 2x$.",
                "source_excerpt": r"Đạo hàm logarit hợp $(\ln u)' = \frac{u'}{u}$.",
                "source_page": 52, "confidence_score": 0.95, "confidence_level": "high",
            },
            {
                "q_num": 6, "node_num": 1, "difficulty": 1, "bloom_level": "remember",
                "chapter": "CH.1 · GIỚI HẠN CƠ BẢN",
                "question": r"Tính giới hạn $L = \lim_{x \to 0} \frac{\sin(5x)}{x}$ bằng?",
                "options": [r"$1$", r"$5$", r"$0$", r"$\frac{1}{5}$"],
                "correct": 1,
                "explanation": r"Ta biến đổi $\lim_{x \to 0} 5 \cdot \frac{\sin(5x)}{5x} = 5 \cdot 1 = 5$. Không nhầm thành $1$ (bỏ quên hệ số $5$) hay $\frac{1}{5}$ (chia ngược hệ số).",
                "source_excerpt": r"Giới hạn cơ bản $\lim_{x\to 0} \frac{\sin x}{x} = 1$.",
                "source_page": 18, "confidence_score": 0.95, "confidence_level": "high",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "KHÁI NIỆM CHÍNH", "front": "Tích phân từng phần", "prompt": r"Công thức tổng quát và thứ tự ưu tiên chọn $u$ là gì?", "back": r"$$\int u\,dv = u \cdot v - \int v\,du$$ (Ưu tiên chọn $u$: Nhất Lô $\ln x$ – Nhì Đa $x^n$ – Tam Lượng $\sin x$ – Tứ Mũ $e^x$)", "source_excerpt": r"Tích phân từng phần $\int u\,dv = uv - \int v\,du$."},
            {"fc_num": 2, "tag": "QUY TẮC CHUỖI", "front": r"Đạo hàm hàm hợp $f(g(x))$", "prompt": "Quy tắc mở từng lớp búp bê Nga?", "back": r"$$\frac{d}{dx}[f(g(x))] = f'(g(x)) \cdot g'(x)$$ Đạo hàm lớp ngoài nhân với đạo hàm lớp trong.", "source_excerpt": r"Quy tắc đạo hàm hàm hợp $[f(g(x))]' = f'(g(x))\cdot g'(x)$."},
            {"fc_num": 3, "tag": "ĐỊNH LÝ CƠ BẢN", "front": "Công thức Newton – Leibniz", "prompt": r"Liên hệ giữa nguyên hàm $F(x)$ và tích phân xác định?", "back": r"$$\int_a^b f(x)\,dx = \left. F(x) \right|_a^b = F(b) - F(a)$$ với $F'(x) = f(x)$.", "source_excerpt": r"Định lý cơ bản Newton – Leibniz."},
            {"fc_num": 4, "tag": "TỪ HẦM NGỤC", "front": r"Đạo hàm hàm mũ hợp $e^{u(x)}$", "prompt": r"Cẩn thận lỗi quên nhân $u'(x)$!", "back": r"$$\left(e^{u(x)}\right)' = u'(x) \cdot e^{u(x)}$$ Ví dụ: $\left(e^{\sin 2x}\right)' = 2\cos(2x) \cdot e^{\sin 2x}$.", "source_excerpt": r"Đạo hàm hàm mũ hợp: $(e^{u(x)})' = u'(x) \cdot e^{u(x)}$."},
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
        "confidence_band": "high",
        "source_excerpt": r"Xác suất có điều kiện Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$.",
        "nodes": [
            {"num": 1, "name": "Tháp Xúc Xắc", "area": "ẢI 1 · THÁP XÚC XẮC", "boss_id": "slime", "boss_name": "Slime Tổ Hợp", "status": "done", "quiz_count": 15, "fc_count": 10, "accuracy": 88, "quote": r"Công thức Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$."},
            {"num": 2, "name": "Đấu Trường Biến Số", "area": "ẢI 2 · ĐẤU TRƯỜNG BIẾN SỐ", "boss_id": "golem", "boss_name": "Golem Phân Phối", "status": "current", "quiz_count": 20, "fc_count": 14, "accuracy": 0, "quote": r"Kỳ vọng $E(X)$ và phương sai $\text{Var}(X) = E(X^2) - [E(X)]^2$."},
            {"num": 3, "name": "Đỉnh Chuông Gauss", "area": "ẢI 3 · ĐỈNH CHUÔNG GAUSS", "boss_id": "dragon", "boss_name": "Rồng Phân Phối Chuẩn", "status": "locked", "quiz_count": 18, "fc_count": 12, "accuracy": 0, "quote": r"Hàm mật độ chuẩn $f(x) = \frac{1}{\sigma\sqrt{2\pi}} e^{-\frac{(x-\mu)^2}{2\sigma^2}}$."},
            {"num": 4, "name": "Đền Kiểm Định", "area": "ẢI 4 · ĐỀN KIỂM ĐỊNH GIẢ THUYẾT", "boss_id": "titan", "boss_name": "Titan P-Value", "status": "boss_locked", "quiz_count": 25, "fc_count": 18, "accuracy": 0, "quote": r"Kiểm định giả thuyết $H_0$ với mức ý nghĩa $\alpha = 0.05$."},
        ],
        "quiz_bank": [
            {
                "q_num": 1, "node_num": 1, "difficulty": 2, "bloom_level": "understand",
                "chapter": "CH.1 · XÁC SUẤT CÓ ĐIỀU KIỆN",
                "question": r"Theo định lý Bayes, xác suất có điều kiện $P(A|B)$ (với $P(B) > 0$) bằng?",
                "options": [r"$\frac{P(B|A)P(A)}{P(B)}$", r"$P(A) + P(B)$", r"$\frac{P(A)}{P(B)}$", r"$P(A) \cdot P(B)$"],
                "correct": 0,
                "explanation": r"Công thức Bayes phát biểu $P(A|B) = \frac{P(A \cap B)}{P(B)} = \frac{P(B|A)P(A)}{P(B)}$.",
                "source_excerpt": r"Xác suất có điều kiện Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$.",
                "source_page": 24, "confidence_score": 0.95, "confidence_level": "high",
            },
            {
                "q_num": 2, "node_num": 2, "difficulty": 3, "bloom_level": "apply",
                "chapter": "CH.2 · BIẾN NGẪU NHIÊN",
                "question": r"Công thức tính phương sai $\text{Var}(X)$ của biến ngẫu nhiên $X$ là?",
                "options": [r"$E(X^2) + [E(X)]^2$", r"$E(X^2) - [E(X)]^2$", r"$[E(X)]^2$", r"$\sqrt{E(X)}$"],
                "correct": 1,
                "explanation": r"Phương sai được định nghĩa là $\text{Var}(X) = E[(X - E(X))^2] = E(X^2) - [E(X)]^2$.",
                "source_excerpt": r"Phương sai $\text{Var}(X) = E(X^2) - [E(X)]^2$.",
                "source_page": 61, "confidence_score": 0.95, "confidence_level": "high",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "ĐỊNH LÝ BAYES", "front": "Công thức Bayes", "prompt": r"Tính $P(A|B)$ khi biết $P(B|A)$?", "back": r"$$P(A|B) = \frac{P(B|A)P(A)}{P(B)}$$", "source_excerpt": r"Công thức Bayes $P(A|B) = \frac{P(B|A)P(A)}{P(B)}$."},
            {"fc_num": 2, "tag": "PHƯƠNG SAI", "front": r"Phương sai $\text{Var}(X)$", "prompt": "Liên hệ giữa phương sai và kỳ vọng?", "back": r"$$\text{Var}(X) = E(X^2) - [E(X)]^2$$", "source_excerpt": r"Phương sai $\text{Var}(X) = E(X^2) - [E(X)]^2$."},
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
        "confidence_band": "high",
        "source_excerpt": r"Phương trình động lực học $\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$.",
        "nodes": [
            {"num": 1, "name": "Thung Lũng Cơ Học", "area": "ẢI 1 · ĐỊNH LUẬT NEWTON", "boss_id": "golem", "boss_name": "Golem Quán Tính", "status": "done", "quiz_count": 16, "fc_count": 12, "accuracy": 85, "quote": r"Phương trình động lực học $\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$."},
            {"num": 2, "name": "Lò Luyện Nhiệt", "area": "ẢI 2 · NHIỆT ĐỘNG LỰC HỌC", "boss_id": "dragon", "boss_name": "Rồng Entropy", "status": "current", "quiz_count": 22, "fc_count": 16, "accuracy": 0, "quote": r"Nguyên lý II Nhiệt động lực học $\Delta S \ge \int \frac{\delta Q}{T}$."},
            {"num": 3, "name": "Trường Điện Từ", "area": "ẢI 3 · PHƯƠNG TRÌNH MAXWELL", "boss_id": "hydra", "boss_name": "Hydra Từ Thông", "status": "locked", "quiz_count": 20, "fc_count": 15, "accuracy": 0, "quote": r"Cảm ứng điện từ $\mathcal{E}_c = -\frac{d\Phi_B}{dt}$."},
            {"num": 4, "name": "Cổng Lượng Tử", "area": "ẢI 4 · QUANG HỌC & LƯỢNG TỬ", "boss_id": "titan", "boss_name": "Titan Photon", "status": "boss_locked", "quiz_count": 24, "fc_count": 20, "accuracy": 0, "quote": r"Năng lượng photon $\varepsilon = h\nu = \frac{hc}{\lambda}$."},
        ],
        "quiz_bank": [
            {
                "q_num": 1, "node_num": 1, "difficulty": 2, "bloom_level": "understand",
                "chapter": "CH.1 · CƠ HỌC NEWTON",
                "question": r"Theo Định luật II Newton, biểu thức liên hệ giữa lực $\vec{F}$ và động lượng $\vec{p}$ là?",
                "options": [r"$\vec{F} = \frac{d\vec{p}}{dt}$", r"$\vec{F} = \vec{p} \cdot t$", r"$\vec{F} = m\vec{v}$", r"$\vec{F} = \frac{1}{2}mv^2$"],
                "correct": 0,
                "explanation": r"Định luật II Newton tổng quát: $\vec{F} = \frac{d\vec{p}}{dt} = m\vec{a}$ khi khối lượng $m$ không đổi.",
                "source_excerpt": r"Phương trình động lực học $\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$.",
                "source_page": 14, "confidence_score": 0.95, "confidence_level": "high",
            },
        ],
        "flashcards": [
            {"fc_num": 1, "tag": "CƠ HỌC", "front": "Định luật II Newton", "prompt": "Phương trình cơ bản động lực học?", "back": r"$$\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$$", "source_excerpt": r"Phương trình động lực học $\vec{F} = m\vec{a} = \frac{d\vec{p}}{dt}$."},
        ],
    },
]

BOSS_RARITY_META = {
    "common": {"label": "Thường", "color": "#2b9348", "bg": "#e9f7ec", "basic": (0.35, 0.70), "great": (0.70, 0.95), "order": 1},
    "rare": {"label": "Hiếm", "color": "#2563eb", "bg": "#e8f0fe", "basic": (0.20, 0.50), "great": (0.50, 0.85), "order": 2},
    "epic": {"label": "Sử Thi", "color": "#7c3aed", "bg": "#f3e8ff", "basic": (0.10, 0.35), "great": (0.35, 0.70), "order": 3},
    "legendary": {"label": "Huyền Thoại", "color": "#d97706", "bg": "#fef3c7", "basic": (0.03, 0.15), "great": (0.15, 0.40), "order": 4},
}

BOSS_RARITY_MAP = {
    "slime": "common",
    "voltchu": "common",
    "aquafin": "common",
    "starwing": "common",
    "cyber_owl": "common",
    "crystal_beetle": "common",
    "pyrokit": "rare",
    "lunacat": "rare",
    "dragon": "rare",
    "golem": "rare",
    "phoenix": "rare",
    "frost_wolf": "rare",
    "sphinx": "rare",
    "dracrystal": "epic",
    "hydra": "epic",
    "kraken": "epic",
    "thunder_griffin": "epic",
    "shadow_knight": "epic",
    "magma_tortoise": "epic",
    "titan": "legendary",
    "void_serpent": "legendary",
    "rayquaza": "legendary",
}


def get_boss_rarity(boss_id: str, max_hp: int = 1000) -> str:
    bid = str(boss_id or "").lower()
    if bid in BOSS_RARITY_MAP:
        return BOSS_RARITY_MAP[bid]
    for prefix in ("slime", "cyber_owl", "crystal_beetle"):
        if prefix in bid:
            return "common"
    for prefix in ("titan", "void_serpent", "legend"):
        if prefix in bid:
            return "legendary"
    for prefix in ("hydra", "kraken", "shadow_knight", "magma_tortoise", "thunder_griffin"):
        if prefix in bid:
            return "epic"
    if max_hp >= 1400:
        return "legendary"
    if max_hp >= 1150:
        return "epic"
    if max_hp >= 900:
        return "rare"
    return "common"


STARTER_BOSSES = [
    ("slime", "Slime Giới Hạn", "Boss Chương 1 · Rừng Giới Hạn", "giai-tich-1", 400, 600, r"Định lý kẹp & giới hạn $\lim_{x\to 0} \frac{\sin x}{x} = 1$", r"Ta sẽ nuốt chửng mọi hàm số không liên tục tại $x \to 0$!", "slime", "#34d399", 180, 90, 1),
    ("dragon", "Rồng Đạo Hàm", "Boss Chương 2 · Sa Mạc Đạo Hàm", "giai-tich-1", 560, 1000, r"Quy tắc chuỗi $[f(g(x))]' = f'(g(x))\cdot g'(x)$ (x2 sát thương)", r"Ngươi quên nhân đạo hàm hàm trong ư? Hãy nhận lấy ngọn lửa $\frac{\partial}{\partial x}$!", "dragon", "#ff4d6d", 250, 120, 0),
    ("hydra", "Hydra Tích Phân", "Boss Chương 3 · Đầm Lầy Tích Phân", "giai-tich-1", 900, 1200, r"Đổi biến số & tích phân từng phần $\int u\,dv = uv - \int v\,du$", r"Mỗi lần ngươi đổi biến sai, ta lại mọc thêm một cái đầu!", "hydra", "#f5c542", 320, 160, 0),
    ("golem", "Golem Phân Phối", "Boss Xác Suất · Pháo Đài Ngẫu Nhiên", "xac-suat", 850, 1100, r"Kỳ vọng $E(X) = \sum x_i P(X=x_i)$ & Phân phối chuẩn Gauss", r"Xác suất ngươi vượt qua lớp giáp đá $\sum$ của ta chỉ là $0.01\%$!", "golem", "#60a5fa", 280, 140, 0),
    ("titan", "Titan Ôn Thi Cuối Kỳ", "Raid Boss Tổng Hợp · Lâu Đài Chuỗi Số", "giai-tich-1", 1400, 2000, r"Tổng hợp 8 chương Giải tích & Chuỗi lũy thừa $\sum_{n=0}^{\infty} a_n x^n$", r"Ta là sự hội tụ của mọi kỳ thi cuối kỳ! Cả tổ đội của ngươi đã sẵn sàng chưa?", "titan", "#8b5cf6", 800, 350, 0),
    ("phoenix", "Phượng Hoàng Chuỗi Số", "Boss Hỏa Diệm · Tháp Chuỗi Hội Tụ", "giai-tich-1", 950, 950, r"Tiêu chuẩn D'Alembert & Cauchy cho chuỗi dương", r"Từ tro tàn của chuỗi phân kỳ, ta lại tái sinh rực cháy!", "phoenix", "#f97316", 290, 145, 0),
    ("kraken", "Kraken Ma Trận", "Boss Biển Sâu · Vực Thẳm Định Thức", "giai-tich-1", 1100, 1100, r"Tính định thức $\det(A)$ & ma trận nghịch đảo", r"8 xúc tu ma trận của ta sẽ siết chặt mọi phép biến đổi sơ cấp!", "kraken", "#0ea5e9", 310, 155, 0),
    ("sphinx", "Nhân Sư Logic", "Boss Kim Tự Tháp · Mê Cung Mệnh Đề", "xac-suat", 1050, 1050, r"Công thức Bayes & Xác suất có điều kiện $P(A|B)$", r"Giải được câu đố xác suất của ta, ngươi mới xứng đáng bước qua!", "sphinx", "#eab308", 300, 150, 0),
    ("cyber_owl", "Cú Mèo Thuật Toán", "Boss Bóng Đêm · Tháp Đệ Quy", "xac-suat", 900, 900, r"Độ phức tạp $O(n\log n)$ & tổ hợp chỉnh hợp", r"Đôi mắt số học của ta nhìn thấu mọi lỗi sai trong tư duy của ngươi!", "cyber_owl", "#06b6d4", 260, 130, 0),
    ("frost_wolf", "Sói Băng Nhiệt Động", "Boss Tuyết Sơn · Đỉnh Entropy", "vat-ly", 1000, 1000, r"Nguyên lý I & II Nhiệt động lực học $\Delta U = Q + A$", r"Hơi thở băng giá của ta sẽ đưa nhiệt độ của ngươi về 0 Kelvin!", "frost_wolf", "#38bdf8", 275, 135, 0),
    ("thunder_griffin", "Điểu Sư Điện Từ", "Boss Bão Tố · Đỉnh Maxwell", "vat-ly", 1150, 1150, r"Định luật Faraday & Lực Lorentz $\vec{F} = q(\vec{v}\times\vec{B})$", r"Sấm sét cảm ứng điện từ sẽ đánh tan mọi công thức thuộc vẹt!", "thunder_griffin", "#facc15", 330, 165, 0),
    ("shadow_knight", "Kỵ Sĩ Bóng Đêm", "Boss Pháo Đài · Đấu Trường Cực Trị", "giai-tich-1", 1250, 1250, r"Tìm cực đại, cực tiểu & điểm uốn $f''(x) = 0$", r"Thanh kiếm cực trị của ta chưa từng nương tay với ai quên xét dấu!", "shadow_knight", "#6366f1", 360, 180, 0),
    ("crystal_beetle", "Bọ Pha Lê Quang Học", "Boss Hang Pha Lê · Lăng Kính Giao Thoa", "vat-ly", 980, 980, r"Giao thoa ánh sáng & định luật khúc xạ Snell", r"Lớp giáp pha lê của ta sẽ tán sắc mọi đòn tấn công thiếu chính xác!", "crystal_beetle", "#ec4899", 285, 140, 0),
    ("magma_tortoise", "Rùa Dung Nham Cơ Học", "Boss Núi Lửa · Lò Bảo Toàn", "vat-ly", 1300, 1300, r"Bảo toàn động lượng & cơ năng $W = W_đ + W_t$", r"Mai đá dung nham của ta nặng hàng tấn — hãy dùng định luật Newton mà đẩy!", "magma_tortoise", "#ef4444", 350, 175, 0),
    ("void_serpent", "Xà Vương Không Gian", "Boss Huyền Thoại · Khe Nứt Vector", "xac-suat", 1450, 1450, r"Phân phối chuẩn nhiều chiều & tích phân đường", r"Ta uốn cong cả không gian đa chiều — ngươi đủ bản lĩnh thu phục ta không?", "void_serpent", "#a855f7", 450, 220, 0),
    ("voltchu", "Chuột Điện Voltchu", "StudyMon Thường · Thảo Nguyên Điện Từ", "vat-ly", 620, 620, r"Định luật Ohm & dòng điện cơ bản", r"Pika-Volt! Hãy chứng minh kiến thức điện học của cậu đi!", "voltchu", "#facc15", 170, 85, 0),
    ("pyrokit", "Cáo Lửa Pyrokit", "StudyMon Hiếm · Đồi Nhiệt Lượng", "vat-ly", 880, 880, r"Nhiệt dung riêng & truyền nhiệt", r"Đuôi lửa của tớ sẽ thử thách khả năng tính nhiệt động của cậu!", "pyrokit", "#f97316", 240, 120, 0),
    ("aquafin", "Rùa Sóng Aquafin", "StudyMon Thường · Hồ Giải Tích", "giai-tich-1", 600, 600, r"Giới hạn hàm số & tính liên tục", r"Bong bóng giới hạn sẽ giúp cậu ôn lại nền tảng Giải tích!", "aquafin", "#38bdf8", 175, 85, 0),
    ("dracrystal", "Rồng Pha Lê Dracrystal", "StudyMon Sử Thi · Hang Tích Phân", "giai-tich-1", 1120, 1120, r"Tích phân xác định & diện tích hình phẳng", r"Vảy pha lê của tớ chỉ tan chảy trước lời giải tích phân chuẩn xác!", "dracrystal", "#06b6d4", 320, 160, 0),
    ("starwing", "Bướm Sao Starwing", "StudyMon Thường · Vườn Tổ Hợp", "xac-suat", 610, 610, r"Quy tắc cộng, quy tắc nhân & tổ hợp", r"Cánh sao lấp lánh mang đến những câu hỏi xác suất khởi động!", "starwing", "#f472b6", 175, 85, 0),
    ("lunacat", "Mèo Trăng Lunacat", "StudyMon Hiếm · Đêm Xác Suất", "xac-suat", 900, 900, r"Biến cố độc lập & công thức xác suất đầy đủ", r"Ánh trăng sẽ kiểm tra trực giác xác suất của cậu đấy!", "lunacat", "#a855f7", 250, 125, 0),
    ("rayquaza", "Thần Long Rayquaza", "Boss Huyền Thoại · Đỉnh Bầu Trời Vật Lý", "vat-ly", 1800, 1800, r"Tổng hợp Cơ học, Điện từ trường & Quang lượng tử", r"Ta ngự trị tầng khí quyển — chỉ bậc thầy Vật lý mới xứng đáng thu phục ta!", "rayquaza", "#10b981", 650, 320, 0),
]

# Bộ câu hỏi mở rộng chuẩn thang Bloom (Độ khó 1..5) cho cả 3 môn để mỗi bậc độ hiếm Boss có bộ đề riêng biệt
BLOOM_EXTRA_QUESTIONS = [
    # --- GIẢI TÍCH 1 (thêm câu đủ 4 bậc Bloom: 1-2, 3, 4, 5) ---
    ("giai-tich-1", 7, 1, "CH.1 · GIỚI HẠN CƠ BẢN", 1, "remember", r"Giới hạn cơ bản $\lim_{x \to 0} \frac{\sin x}{x}$ có giá trị bằng bao nhiêu?", [r"$0$", r"$1$", r"$\infty$", r"$-1$"], 1, r"Đây là giới hạn lượng giác cơ bản: $\lim_{x\to 0}\frac{\sin x}{x} = 1$."),
    ("giai-tich-1", 8, 2, "CH.2 · ĐẠO HÀM CƠ BẢN", 2, "understand", r"Đạo hàm của hàm số $f(x) = e^{3x}$ là?", [r"$e^{3x}$", r"$3e^{3x}$", r"$3xe^{3x-1}$", r"$\frac{1}{3}e^{3x}$"], 1, r"Theo quy tắc chuỗi: $(e^{u})' = u' e^u \Rightarrow (e^{3x})' = 3e^{3x}$."),
    ("giai-tich-1", 9, 2, "CH.2 · ĐẠO HÀM & TIẾP TUYẾN", 3, "apply", r"Hệ số góc tiếp tuyến của đồ thị $y = x^3 - 3x + 1$ tại điểm có hoành độ $x = 2$ là?", [r"$6$", r"$9$", r"$12$", r"$3$"], 1, r"$y' = 3x^2 - 3 \Rightarrow y'(2) = 3(4) - 3 = 9$."),
    ("giai-tich-1", 10, 3, "CH.3 · TÍCH PHÂN TỪNG PHẦN", 3, "apply", r"Nguyên hàm $\int x e^x\,dx$ bằng?", [r"$x e^x + C$", r"$(x - 1)e^x + C$", r"$(x + 1)e^x + C$", r"$\frac{x^2}{2}e^x + C$"], 1, r"Đặt $u = x, dv = e^x dx \Rightarrow \int x e^x dx = x e^x - e^x + C = (x-1)e^x + C$."),
    ("giai-tich-1", 11, 3, "CH.3 · BẪY TÍCH PHÂN SUY RỘNG", 4, "analyze_trap", r"Tích phân suy rộng $\int_1^{+\infty} \frac{1}{x^p}\,dx$ hội tụ khi và chỉ khi?", [r"$p > 0$", r"$p \ge 1$", r"$p > 1$", r"$p < 1$"], 2, r"Khi $p = 1$, $\int_1^\infty \frac{dx}{x} = \ln x|_1^\infty = +\infty$ (phân kỳ). Do đó chỉ hội tụ khi $p > 1$."),
    ("giai-tich-1", 12, 4, "CH.4 · CHUỖI SỐ & HỘI TỤ", 5, "evaluate", r"Chuỗi điều hòa đan dấu $\sum_{n=1}^{\infty} \frac{(-1)^{n-1}}{n}$ có tính chất nào?", [r"Hội tụ tuyệt đối", r"Bán hội tụ (hội tụ có điều kiện)", r"Phân kỳ ra $+\infty$", r"Phân kỳ dao động"], 1, r"Theo tiêu chuẩn Leibniz chuỗi hội tụ, nhưng $\sum \frac{1}{n}$ phân kỳ nên nó là bán hội tụ."),
    ("giai-tich-1", 13, 4, "CH.4 · CỰC TRỊ & TỐI ƯU", 5, "evaluate", r"Hàm số $f(x) = x^3 - 3x^2 + 2$ có điểm uốn tại hoành độ nào?", [r"$x = 0$", r"$x = 1$", r"$x = 2$", r"$x = -1$"], 1, r"$f''(x) = 6x - 6 = 0 \Leftrightarrow x = 1$ và $f''(x)$ đổi dấu qua $x = 1$."),

    # --- XÁC SUẤT THỐNG KÊ (đủ 4 bậc Bloom: 1-2, 3, 4, 5) ---
    ("xac-suat", 3, 1, "CH.1 · KHÔNG GIAN MẪU", 1, "remember", r"Tung 1 đồng xu cân đối 2 lần. Xác suất để cả 2 lần đều ra mặt Sấp là?", [r"$0.5$", r"$0.25$", r"$0.75$", r"$0.125$"], 1, r"Hai lần tung độc lập nên $P(SS) = 0.5 \times 0.5 = 0.25$."),
    ("xac-suat", 4, 1, "CH.1 · BIẾN CỐ ĐỘC LẬP", 2, "understand", r"Nếu $A$ và $B$ là hai biến cố độc lập với $P(A)=0.4, P(B)=0.5$ thì $P(A \cup B)$ bằng?", [r"$0.9$", r"$0.7$", r"$0.2$", r"$0.8$"], 1, r"$P(A \cup B) = P(A) + P(B) - P(A)P(B) = 0.4 + 0.5 - 0.2 = 0.7$."),
    ("xac-suat", 5, 2, "CH.2 · PHÂN PHỐI NHỊ THỨC", 3, "apply", r"Biến ngẫu nhiên $X \sim B(n=10, p=0.3)$ có kỳ vọng $E(X)$ và phương sai $\text{Var}(X)$ lần lượt là?", [r"$3$ và $2.1$", r"$3$ và $0.9$", r"$7$ và $2.1$", r"$3$ và $3$"], 0, r"Với phân phối nhị thức: $E(X) = np = 3$, $\text{Var}(X) = np(1-p) = 10(0.3)(0.7) = 2.1$."),
    ("xac-suat", 6, 3, "CH.3 · PHÂN PHỐI CHUẨN", 3, "apply", r"Với $X \sim N(\mu=10, \sigma^2=4)$, quy tắc 68-95-99.7 cho biết khoảng $[8, 12]$ chứa khoảng bao nhiêu % dữ liệu?", [r"$50\%$", r"$68\%$", r"$95\%$", r"$99.7\%$"], 1, r"$\sigma = \sqrt{4} = 2$, nên $[8, 12] = [\mu-\sigma, \mu+\sigma]$ chứa khoảng $68\%$."),
    ("xac-suat", 7, 2, "CH.2 · BẪY TÍNH ĐỘC LẬP & XUNG KHẮC", 4, "analyze_trap", r"Cho $P(A) > 0, P(B) > 0$. Nếu $A$ và $B$ xung khắc ($A \cap B = \emptyset$) thì chúng có độc lập không?", [r"Luôn độc lập", r"Không bao giờ độc lập", r"Chỉ độc lập khi $P(A)=P(B)$", r"Tùy vào không gian mẫu"], 1, r"Xung khắc nghĩa là $P(A\cap B)=0 \ne P(A)P(B) > 0$, nên KHÔNG BAO GIỜ độc lập!"),
    ("xac-suat", 8, 3, "CH.3 · PHÂN TÍCH PHƯƠNG SAI TỔNG", 4, "analyze_trap", r"Nếu $X, Y$ độc lập có $\text{Var}(X)=2, \text{Var}(Y)=3$, thì $\text{Var}(2X - Y)$ bằng bao nhiêu?", [r"$1$", r"$5$", r"$11$", r"$7$"], 2, r"$\text{Var}(aX + bY) = a^2\text{Var}(X) + b^2\text{Var}(Y) = 4(2) + (-1)^2(3) = 11$ (chú ý dấu trừ bình phương thành cộng!)."),
    ("xac-suat", 9, 4, "CH.4 · KIỂM ĐỊNH GIẢ THUYẾT", 5, "evaluate", r"Trong kiểm định giả thuyết với mức ý nghĩa $\alpha = 0.05$, khi nào ta bác bỏ giả thuyết gốc $H_0$?", [r"Khi $p\text{-value} > 0.05$", r"Khi $p\text{-value} < 0.05$", r"Khi $p\text{-value} = 1$", r"Khi kích thước mẫu $n < 30$"], 1, r"Nếu $p\text{-value} < \alpha$, bằng chứng thống kê đủ mạnh để bác bỏ $H_0$."),
    ("xac-suat", 10, 4, "CH.4 · ĐỊNH LÝ BAYES NÂNG CAO", 5, "evaluate", r"Một xét nghiệm có độ nhạy 99% và tỷ lệ dương tính giả 1%. Nếu tỷ lệ mắc bệnh thực tế chỉ 0.1%, xác suất mắc bệnh thật khi test dương tính là khoảng?", [r"Khoảng $99\%$", r"Khoảng $90\%$", r"Dưới $10\%$ (Nghịch lý tỷ lệ nền)", r"Đúng $50\%$"], 2, r"Theo Bayes: $P(D|+) \approx \frac{0.99 \times 0.001}{0.99 \times 0.001 + 0.01 \times 0.999} \approx 9\%$ — minh họa kinh điển của Base Rate Fallacy!"),

    # --- VẬT LÝ ĐẠI CƯƠNG (đủ 4 bậc Bloom: 1-2, 3, 4, 5) ---
    ("vat-ly", 2, 1, "CH.1 · ĐƠN VỊ & ĐỘNG NĂNG", 1, "remember", r"Biểu thức động năng tịnh tiến của vật khối lượng $m$ chuyển động với vận tốc $v$ là?", [r"$W_đ = mv$", r"$W_đ = \frac{1}{2}mv^2$", r"$W_đ = mgh$", r"$W_đ = mv^2$"], 1, r"Động năng tịnh tiến: $W_đ = \frac{1}{2}mv^2$."),
    ("vat-ly", 3, 2, "CH.2 · NGUYÊN LÝ I NHIỆT ĐỘNG", 2, "understand", r"Trong quá trình đẳng tích ($V = \text{const}$) của khí lý tưởng, công cơ học $A$ bằng bao nhiêu?", [r"$A = 0$", r"$A = p\Delta V > 0$", r"$A = nRT$", r"$A = Q$"], 0, r"Vì thể tích không đổi ($\Delta V = 0$) nên công $A = -\int p\,dV = 0$."),
    ("vat-ly", 4, 1, "CH.1 · BẢO TOÀN ĐỘNG LƯỢNG", 3, "apply", r"Vật $m_1 = 2\text{ kg}$ chạy $v_1 = 6\text{ m/s}$ va chạm mềm vào vật $m_2 = 4\text{ kg}$ đứng yên. Vận tốc hệ sau va chạm là?", [r"$1\text{ m/s}$", r"$2\text{ m/s}$", r"$3\text{ m/s}$", r"$4\text{ m/s}$"], 1, r"Bảo toàn động lượng: $v = \frac{m_1 v_1}{m_1 + m_2} = \frac{2 \times 6}{2 + 4} = 2\text{ m/s}$."),
    ("vat-ly", 5, 3, "CH.3 · LỰC LORENTZ", 3, "apply", r"Hạt mang điện $q$ bay vuông góc vào từ trường đều $\vec{B}$ với vận tốc $v$. Quỹ đạo của hạt là?", [r"Đường thẳng đều", r"Đường tròn đều", r"Đường Parabol", r"Đứng yên"], 1, r"Lực Lorentz luôn vuông góc với $\vec{v}$, đóng vai trò lực hướng tâm nên quỹ đạo là đường tròn đều."),
    ("vat-ly", 6, 3, "CH.3 · BẪY CẢM ỨNG ĐIỆN TỪ", 4, "analyze_trap", r"Một khung dây dẫn chuyển động tịnh tiến đều trong một từ trường đều rộng vô hạn. Suất điện động cảm ứng trong khung bằng?", [r"Tỉ lệ thuận với $v$", r"Tỉ lệ thuận với $B$", r"Bằng $0$", r"Đạt cực đại"], 2, r"Từ thông $\Phi_B = B S \cos\alpha$ KHÔNG ĐỔI theo thời gian $\Rightarrow \mathcal{E}_c = -\frac{d\Phi_B}{dt} = 0$!"),
    ("vat-ly", 7, 2, "CH.2 · HIỆU SUẤT CARNOT", 4, "analyze_trap", r"Động cơ nhiệt lý tưởng Carnot hoạt động giữa nguồn nóng $600\text{ K}$ và nguồn lạnh $300\text{ K}$ có hiệu suất cực đại là?", [r"$100\%$", r"$50\%$", r"$75\%$", r"$25\%$"], 1, r"Hiệu suất Carnot: $H = 1 - \frac{T_2}{T_1} = 1 - \frac{300}{600} = 50\%$."),
    ("vat-ly", 8, 4, "CH.4 · HIỆU ỨNG QUANG ĐIỆN", 5, "evaluate", r"Để xảy ra hiện tượng quang điện ngoài trên kim loại có công thoát $A$, bước sóng ánh sáng kích thích $\lambda$ phải thỏa mãn?", [r"$\lambda \ge \frac{hc}{A}$", r"$\lambda \le \frac{hc}{A}$", r"Cường độ sáng càng lớn càng tốt bất kể $\lambda$", r"$\lambda = 0$"], 1, r"Năng lượng photon $\frac{hc}{\lambda} \ge A \Leftrightarrow \lambda \le \frac{hc}{A} = \lambda_0$."),
    ("vat-ly", 9, 4, "CH.4 · TỔNG HỢP NGUYÊN LÝ II & ENTROPY", 5, "evaluate", r"Theo Nguyên lý II Nhiệt động lực học, trong một hệ cô lập, quá trình tự diễn biến bất thuận nghịch luôn làm Entropy $S$ thay đổi thế nào?", [r"$\Delta S < 0$", r"$\Delta S = 0$", r"$\Delta S > 0$", r"Không xác định"], 2, r"Trong hệ cô lập, mọi quá trình thực (bất thuận nghịch) đều làm tăng Entropy: $\Delta S > 0$."),
]

SHOP_CATALOG_SEED = [
    ("ball_basic", "consumable", "Bóng Học Thuật", "Bóng bắt Boss giá rẻ — tỷ lệ thấp (đánh giảm HP Boss để dễ bắt hơn!)", "🔴", 80, 99, "ball_basic"),
    ("ball_great", "consumable", "Siêu Bóng Tri Thức", "Bóng bắt Boss trung cấp — tỷ lệ thu phục cao (50% → 90%)", "🔵", 220, 99, "ball_great"),
    ("ball_master", "consumable", "Master Ball Thủ Khoa", "Bóng huyền thoại — 100% CHẮC CHẮN bắt được mọi Boss!", "🟣", 650, 99, "ball_master"),
    ("heal", "consumable", "Bình máu", "Hồi 1 tim ngay trong trận Boss", "❤️", 120, 99, "heal"),
    ("fifty", "consumable", "Gợi ý 50/50", "Loại bỏ 2 đáp án sai trong câu hỏi", "½", 80, 99, "fifty"),
    ("skip", "consumable", "Bỏ qua câu", "Qua câu hỏi hiện tại mà không mất tim", "»", 150, 99, "skip"),
    ("freeze", "consumable", "Đóng băng chuỗi", "Giữ chuỗi ngày học khi bận 1 ngày", "❄️", 200, 3, "freeze"),
    ("av_knight", "avatar", "Hiệp Sĩ Giải Tích", "Giáp bạc hoàng gia, kiếm thép & khiên xanh cổ điển", "🛡️", 0, 1, "Hiệp Sĩ Giải Tích"),
    ("av_trainer", "avatar", "Nhà Huấn Luyện Đỏ", "Mũ lưỡi trai đỏ, balo phiêu lưu & Pokéball chuẩn Pokémon", "🧢", 150, 1, "Nhà Huấn Luyện Đỏ"),
    ("av_ninja", "avatar", "Nhẫn Giả Bóng Đêm", "Khăn choàng đỏ, dao Chakra băng & tốc chạy cực nhanh (+25%)", "🥷", 350, 1, "Nhẫn Giả Bóng Đêm"),
    ("av_mage", "avatar", "Đại Pháp Sư Đạo Hàm", "Mũ phù thủy tinh vân tím & quyền trượng pha lê vàng", "🧙", 500, 1, "Đại Pháp Sư Đạo Hàm"),
    ("av_cyber", "avatar", "Học Giả Tương Lai", "Kính thực tế ảo Neon xanh, áo khoác trắng & vòng hologram (+15% tốc độ)", "🤖", 600, 1, "Học Giả Tương Lai"),
    ("av_dragon", "avatar", "Kỵ Sĩ Rồng Lửa", "Giáp rồng đỏ rực, cặp sừng vàng & thanh kiếm lửa tối thượng", "🐉", 800, 1, "Kỵ Sĩ Rồng Lửa"),
    ("av_royal", "avatar", "Vương Giả Tri Thức", "Vương miện vàng đính ngọc, áo choàng lông trắng & quyền trượng hoàng gia", "👑", 950, 1, "Vương Giả Tri Thức"),
    ("av_celestial", "avatar", "Chiến Binh Tinh Tú", "Huyền thoại! Cánh tinh tú băng lam, vòng hào quang vàng & trượng ánh sao", "✨", 1200, 1, "Chiến Binh Tinh Tú"),
    ("th_night", "theme", "Nền Đêm Học Thuật", "Giao diện Đêm sâu chuẩn bảo vệ mắt", "🌌", 0, 1, "night"),
    ("th_sunset", "theme", "Nền Hoàng Hôn Đỏ", "Giao diện Hoàng hôn chiến đấu rực lửa", "🌅", 350, 1, "sunset"),
    ("th_emerald", "theme", "Nền Rừng Ngọc Bích", "Giao diện Ngọc bích thư thái", "🌲", 350, 1, "emerald"),
    ("fr_gold", "frame", "Khung Vàng Hoàng Gia", "Khung viền vàng mặc định của Học viên", "🟨", 0, 1, "frame_gold"),
    ("fr_ice", "frame", "Khung Băng Tinh Khiết", "Khung viền xanh băng huyền ảo", "💎", 400, 1, "frame_ice"),
    ("fr_fire", "frame", "Khung Rồng Lửa", "Khung viền rực cháy của Kỵ sĩ", "🔥", 600, 1, "frame_fire"),
    ("relic_catch", "relic", "Bùa Thu Phục", "+12% tỷ lệ bắt Boss khi ném Bóng Thường / Siêu Bóng", "📿", 280, 1, "relic_catch"),
    ("relic_heart", "relic", "Giáp Sinh Mệnh", "Tăng máu tối đa trong trận Boss từ 3 Tim → 4 Tim", "🛡️", 350, 1, "relic_heart"),
    ("relic_atk", "relic", "Nhẫn Sát Thương", "Trả lời đúng gây thêm +35% sát thương lên Boss", "💍", 400, 1, "relic_atk"),
    ("relic_gold", "relic", "Túi Vàng Tri Thức", "Tăng +30% Vàng nhận được khi thắng Quiz & bắt Boss", "💰", 320, 1, "relic_gold"),
    ("relic_xp", "relic", "Huy Hiệu Học Bá", "Tăng +25% EXP nhận được để lên cấp nhanh hơn", "⚡", 320, 1, "relic_xp"),
]

DEFAULT_RAID_LOGS = [
    {"actor": "Linh", "action": "hạ 1 câu sét đánh", "dmg": "-420"},
    {"actor": "Peter", "action": "combo ×8", "dmg": "-960"},
    {"actor": "Minh", "action": "giải cứu 3 câu hầm ngục", "dmg": "-300"},
    {"actor": "An", "action": "dùng bình máu cho cả nhóm", "dmg": "+1 ❤️"},
    {"actor": "Titan", "action": "vào giai đoạn 2 lúc 50% HP", "dmg": "🔥"},
]


def seed_account_world(cur: sqlite3.Cursor, acc_id: str, user_name: str, is_starter_hero: bool = False) -> None:
    now_dt = datetime.datetime.now()
    today = datetime.date.today()

    for idx, r in enumerate(STARTER_REALMS):
        ts = (now_dt - datetime.timedelta(minutes=idx)).isoformat()
        cur.execute(
            """
            INSERT OR IGNORE INTO realms
            (account_id, id, name, symbol, pages, analyzed_pages, was_truncated, summary,
             ai_source, ai_warning, confidence_band, source_excerpt, raw_excerpt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                acc_id, r["id"], r["name"], r["symbol"], r["pages"], r["analyzed_pages"],
                r["was_truncated"], r["summary"], r["ai_source"], r["ai_warning"],
                r.get("confidence_band", "high"), r.get("source_excerpt", r["summary"][:200]),
                r["summary"], ts,
            ),
        )
        for n in r["nodes"]:
            cur.execute(
                """
                INSERT OR IGNORE INTO realm_nodes
                (account_id, realm_id, num, name, area, boss_id, boss_name, status, quiz_count, fc_count, accuracy, quote)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    acc_id, r["id"], n["num"], n["name"], n["area"], n["boss_id"], n["boss_name"],
                    n["status"], n["quiz_count"], n["fc_count"], n["accuracy"], n["quote"],
                ),
            )
        for q in r["quiz_bank"]:
            conf_lvl = q.get("confidence_level", "high")
            cur.execute(
                """
                INSERT OR IGNORE INTO questions
                (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question,
                 options_json, correct, explanation, source_excerpt, source_page,
                 confidence_score, confidence_level, ai_source, solved, wrong_attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    acc_id, r["id"], q["q_num"], int(q.get("node_num", 1)), q["chapter"],
                    int(q.get("difficulty", 3)), q.get("bloom_level", "understand"),
                    q["question"], json.dumps(q["options"], ensure_ascii=False), q["correct"],
                    q["explanation"], q.get("source_excerpt", ""), int(q.get("source_page", 0)),
                    float(q.get("confidence_score", 0.90)), conf_lvl, r["ai_source"],
                ),
            )
        for fc in r["flashcards"]:
            cur.execute(
                """
                INSERT OR IGNORE INTO flashcards
                (account_id, realm_id, fc_num, tag, front, prompt, back,
                 ai_source, confidence_band, source_excerpt, next_review_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
                """,
                (
                    acc_id, r["id"], fc["fc_num"], fc["tag"], fc["front"], fc["prompt"], fc["back"],
                    r["ai_source"], "high", fc.get("source_excerpt", r.get("source_excerpt", "")),
                ),
            )

    for b in STARTER_BOSSES:
        cur.execute(
            """
            INSERT OR IGNORE INTO boss_progress
            (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote,
             svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]')
            """,
            (acc_id, *b),
        )
    for q in BLOOM_EXTRA_QUESTIONS:
        rid, qnum, nnum, chap, diff, bloom, qtxt, opts, corr, expl = q
        cur.execute(
            """
            INSERT OR IGNORE INTO questions
            (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question,
             options_json, correct, explanation, source_excerpt, source_page,
             confidence_score, confidence_level, ai_source, solved, wrong_attempts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 0, 0.95, 'high', 'Bộ Đề Chuẩn Bloom', 0, 0)
            """,
            (acc_id, rid, qnum, nnum, chap, diff, bloom, qtxt, json.dumps(opts, ensure_ascii=False), corr, expl),
        )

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
        cur.execute(
            """
            INSERT OR IGNORE INTO schedule_events
            (account_id, id, day_index, time_str, title, sub, ev_type, done, rewarded)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (acc_id, *ev),
        )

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
        cur.execute(
            """
            INSERT OR IGNORE INTO account_quests
            (account_id, quest_id, title, sub, reward, reward_type, progress, target, done, claimed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (acc_id, *q),
        )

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
            """
            INSERT INTO chat_messages
            (account_id, realm_id, role, text, formula_json, citations_json, ai_source, confidence_band, source_excerpt, created_at)
            VALUES (?, 'giai-tich-1', 'user', ?, '[]', '[]', '', '', '', ?)
            """,
            (acc_id, r"Sao đạo hàm của $\sin(x^2)$ lại có thêm $2x$ vậy?", now_iso),
        )
        cur.execute(
            """
            INSERT INTO chat_messages
            (account_id, realm_id, role, text, formula_json, citations_json, ai_source, confidence_band, source_excerpt, created_at)
            VALUES (?, 'giai-tich-1', 'assistant', ?, ?, '[]', 'AI Đã Tóm Tắt & Tạo Quiz', 'high', ?, ?)
            """,
            (
                acc_id,
                r"Lần trước bạn cũng quên phần này, nên mình giải thích kiểu khác nhé. Hãy hình dung **búp bê Nga**: hàm ngoài là $\sin(u)$, hàm trong là $u = x^2$. Khi lấy đạo hàm, bạn mở từng lớp và nhân kết quả của mỗi lớp lại:",
                json.dumps([
                    r"$$\text{Lớp ngoài: } (\sin u)' = \cos(u) = \cos(x^2)$$",
                    r"$$\text{Lớp trong: } (x^2)' = 2x$$",
                    r"$$\Rightarrow \text{Nhân lại: } \frac{d}{dx}[\sin(x^2)] = 2x \cdot \cos(x^2)$$",
                ], ensure_ascii=False),
                r"Quy tắc đạo hàm hàm hợp $[f(g(x))]' = f'(g(x))\cdot g'(x)$.",
                now_iso,
            ),
        )
    else:
        cur.execute(
            """
            INSERT INTO chat_messages
            (account_id, realm_id, role, text, formula_json, citations_json, ai_source, confidence_band, source_excerpt, created_at)
            VALUES (?, 'giai-tich-1', 'assistant', ?, ?, '[]', 'AI Đã Tóm Tắt & Tạo Quiz', 'high', '', ?)
            """,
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
        cur.execute(
            """
            INSERT INTO activity_logs (account_id, log_date, event_type, xp_earned, gold_earned, is_correct, meta_text)
            VALUES (?, ?, ?, ?, ?, ?, '')
            """,
            (acc_id, d_str, ev_t, xp_e, gold_e, is_c),
        )

    cur.execute(
        "UPDATE accounts SET last_active_date = ? WHERE id = ? AND (last_active_date IS NULL OR last_active_date = '')",
        (today.isoformat(), acc_id),
    )
