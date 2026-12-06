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

STARTER_BOSSES = [
    ("slime", "Slime Giới Hạn", "Boss Chương 1 · Rừng Giới Hạn", "giai-tich-1", 400, 600, r"Định lý kẹp & giới hạn $\lim_{x\to 0} \frac{\sin x}{x} = 1$", r"Ta sẽ nuốt chửng mọi hàm số không liên tục tại $x \to 0$!", "slime", "#34d399", 180, 90, 1),
    ("dragon", "Rồng Đạo Hàm", "Boss Chương 2 · Sa Mạc Đạo Hàm", "giai-tich-1", 560, 1000, r"Quy tắc chuỗi $[f(g(x))]' = f'(g(x))\cdot g'(x)$ (x2 sát thương)", r"Ngươi quên nhân đạo hàm hàm trong ư? Hãy nhận lấy ngọn lửa $\frac{\partial}{\partial x}$!", "dragon", "#ff4d6d", 250, 120, 0),
    ("hydra", "Hydra Tích Phân", "Boss Chương 3 · Đầm Lầy Tích Phân", "giai-tich-1", 900, 1200, r"Đổi biến số & tích phân từng phần $\int u\,dv = uv - \int v\,du$", r"Mỗi lần ngươi đổi biến sai, ta lại mọc thêm một cái đầu!", "hydra", "#f5c542", 320, 160, 0),
    ("golem", "Golem Phân Phối", "Boss Xác Suất · Pháo Đài Ngẫu Nhiên", "xac-suat", 850, 1100, r"Kỳ vọng $E(X) = \sum x_i P(X=x_i)$ & Phân phối chuẩn Gauss", r"Xác suất ngươi vượt qua lớp giáp đá $\sum$ của ta chỉ là $0.01\%$!", "golem", "#60a5fa", 280, 140, 0),
    ("titan", "Titan Ôn Thi Cuối Kỳ", "Raid Boss Tổng Hợp · Lâu Đài Chuỗi Số", "giai-tich-1", 1400, 2000, r"Tổng hợp 8 chương Giải tích & Chuỗi lũy thừa $\sum_{n=0}^{\infty} a_n x^n$", r"Ta là sự hội tụ của mọi kỳ thi cuối kỳ! Cả tổ đội của ngươi đã sẵn sàng chưa?", "titan", "#8b5cf6", 800, 350, 0),
]

SHOP_CATALOG_SEED = [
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
