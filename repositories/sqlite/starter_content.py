"""Dữ liệu khởi tạo Boss, Độ hiếm, Bộ câu hỏi Bloom mở rộng và Cửa hàng PokéMart."""

import datetime
import json
import sqlite3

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
    for prefix in ("titan", "void_serpent", "rayquaza", "legend"):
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
    ("magma_tortoise", "Rùa Dung Nham Cơ Học", "Boss Núi Lửa · Lò Bảo Toàn", "vat-ly", 1300, 1300, r"Bảo toàn động lượng & cơ năng $W = W_{\text{đ}} + W_t$", r"Mai đá dung nham của ta nặng hàng tấn — hãy dùng định luật Newton mà đẩy!", "magma_tortoise", "#ef4444", 350, 175, 0),
    ("void_serpent", "Xà Vương Không Gian", "Boss Huyền Thoại · Khe Nứt Vector", "xac-suat", 1450, 1450, r"Phân phối chuẩn nhiều chiều & tích phân đường", r"Ta uốn cong cả không gian đa chiều — ngươi đủ bản lĩnh thu phục ta không?", "void_serpent", "#a855f7", 450, 220, 0),
    ("voltchu", "Chuột Điện Voltchu", "StudyMon Thường · Thảo Nguyên Điện Từ", "vat-ly", 620, 620, r"Định luật Ohm & dòng điện cơ bản", r"Pika-Volt! Hãy chứng minh kiến thức điện học của cậu đi!", "voltchu", "#facc15", 170, 85, 0),
    ("pyrokit", "Cáo Lửa Pyrokit", "StudyMon Hiếm · Đồi Nhiệt Lượng", "vat-ly", 880, 880, r"Nhiệt dung riêng & truyền nhiệt", r"Đuôi lửa của tớ sẽ thử thách khả năng tính nhiệt động của cậu!", "pyrokit", "#f97316", 240, 120, 0),
    ("aquafin", "Rùa Sóng Aquafin", "StudyMon Thường · Hồ Giải Tích", "giai-tich-1", 600, 600, r"Giới hạn hàm số & tính liên tục", r"Bong bóng giới hạn sẽ giúp cậu ôn lại nền tảng Giải tích!", "aquafin", "#38bdf8", 175, 85, 0),
    ("dracrystal", "Rồng Pha Lê Dracrystal", "StudyMon Sử Thi · Hang Tích Phân", "giai-tich-1", 1120, 1120, r"Tích phân xác định & diện tích hình phẳng", r"Vảy pha lê của tớ chỉ tan chảy trước lời giải tích phân chuẩn xác!", "dracrystal", "#06b6d4", 320, 160, 0),
    ("starwing", "Bướm Sao Starwing", "StudyMon Thường · Vườn Tổ Hợp", "xac-suat", 610, 610, r"Quy tắc cộng, quy tắc nhân & tổ hợp", r"Cánh sao lấp lánh mang đến những câu hỏi xác suất khởi động!", "starwing", "#f472b6", 175, 85, 0),
    ("lunacat", "Mèo Trăng Lunacat", "StudyMon Hiếm · Đêm Xác Suất", "xac-suat", 900, 900, r"Biến cố độc lập & công thức xác suất đầy đủ", r"Ánh trăng sẽ kiểm tra trực giác xác suất của cậu đấy!", "lunacat", "#a855f7", 250, 125, 0),
    ("rayquaza", "Thần Long Rayquaza", "Boss Huyền Thoại · Đỉnh Bầu Trời Vật Lý", "vat-ly", 1800, 1800, r"Tổng hợp Cơ học, Điện từ trường & Quang lượng tử", r"Ta ngự trị tầng khí quyển — chỉ bậc thầy Vật lý mới xứng đáng thu phục ta!", "rayquaza", "#10b981", 650, 320, 0),
]

BLOOM_EXTRA_QUESTIONS = [
    ("giai-tich-1", 7, 1, "CH.1 · GIỚI HẠN CƠ BẢN", 1, "remember", r"Giới hạn cơ bản $\lim_{x \to 0} \frac{\sin x}{x}$ có giá trị bằng bao nhiêu?", [r"$0$", r"$1$", r"$\infty$", r"$-1$"], 1, r"Đây là giới hạn lượng giác cơ bản: $\lim_{x\to 0}\frac{\sin x}{x} = 1$."),
    ("giai-tich-1", 8, 2, "CH.1 · QUY TẮC L'HÔPITAL", 2, "understand", r"Áp dụng quy tắc L'Hôpital, giới hạn $\lim_{x \to 0} \frac{e^x - 1}{x}$ bằng?", [r"$0$", r"$1$", r"$e$", r"$\infty$"], 1, r"Dạng vô định $\frac{0}{0}$: áp dụng L'Hôpital lấy đạo hàm tử và mẫu được $\lim_{x\to 0}\frac{e^x}{1} = e^0 = 1$."),
    ("giai-tich-1", 9, 3, "CH.2 · ĐẠO HÀM & TIẾP TUYẾN", 3, "apply", r"Hệ số góc tiếp tuyến của đồ thị $y = x^3 - 3x + 1$ tại điểm có hoành độ $x = 2$ là?", [r"$6$", r"$12$", r"$9$", r"$3$"], 2, r"$y' = 3x^2 - 3 \Rightarrow y'(2) = 3(4) - 3 = 9$."),
    ("giai-tich-1", 10, 4, "CH.3 · TÍCH PHÂN TỪNG PHẦN", 3, "apply", r"Nguyên hàm $\int x e^x\,dx$ bằng?", [r"$(x - 1)e^x + C$", r"$x e^x + C$", r"$(x + 1)e^x + C$", r"$\frac{x^2}{2}e^x + C$"], 0, r"Đặt $u = x, dv = e^x dx \Rightarrow \int x e^x dx = x e^x - e^x + C = (x-1)e^x + C$."),
    ("giai-tich-1", 11, 4, "CH.3 · BẪY TÍCH PHÂN SUY RỘNG", 4, "analyze_trap", r"Tích phân suy rộng $\int_1^{+\infty} \frac{1}{x^p}\,dx$ hội tụ khi và chỉ khi?", [r"$p > 0$", r"$p \ge 1$", r"$p < 1$", r"$p > 1$"], 3, r"Khi $p = 1$, $\int_1^\infty \frac{dx}{x} = \ln x|_1^\infty = +\infty$ (phân kỳ). Do đó chỉ hội tụ khi $p > 1$."),
    ("giai-tich-1", 12, 6, "CH.6 · CHUỖI SỐ & HỘI TỤ", 5, "evaluate", r"Chuỗi điều hòa đan dấu $\sum_{n=1}^{\infty} \frac{(-1)^{n-1}}{n}$ có tính chất nào?", [r"Hội tụ tuyệt đối", r"Bán hội tụ (hội tụ có điều kiện)", r"Phân kỳ ra $+\infty$", r"Phân kỳ dao động"], 1, r"Theo tiêu chuẩn Leibniz chuỗi hội tụ, nhưng $\sum \frac{1}{n}$ phân kỳ nên nó là bán hội tụ."),
    ("giai-tich-1", 13, 5, "CH.5 · ỨNG DỤNG & ĐIỂM UỐN", 5, "evaluate", r"Hàm số $f(x) = x^3 - 3x^2 + 2$ có điểm uốn tại hoành độ nào?", [r"$x = 0$", r"$x = 2$", r"$x = 1$", r"$x = -1$"], 2, r"$f''(x) = 6x - 6 = 0 \Leftrightarrow x = 1$ và $f''(x)$ đổi dấu qua $x = 1$."),
    ("xac-suat", 3, 1, "CH.1 · KHÔNG GIAN MẪU", 1, "remember", r"Tung 1 đồng xu cân đối 2 lần. Xác suất để cả 2 lần đều ra mặt Sấp là?", [r"$0.5$", r"$0.75$", r"$0.125$", r"$0.25$"], 3, r"Hai lần tung độc lập nên $P(SS) = 0.5 \times 0.5 = 0.25$."),
    ("xac-suat", 4, 1, "CH.1 · BIẾN CỐ ĐỘC LẬP", 2, "understand", r"Nếu $A$ và $B$ là hai biến cố độc lập với $P(A)=0.4, P(B)=0.5$ thì $P(A \cup B)$ bằng?", [r"$0.7$", r"$0.9$", r"$0.2$", r"$0.8$"], 0, r"$P(A \cup B) = P(A) + P(B) - P(A)P(B) = 0.4 + 0.5 - 0.2 = 0.7$."),
    ("xac-suat", 5, 2, "CH.2 · PHÂN PHỐI NHỊ THỨC", 3, "apply", r"Biến ngẫu nhiên $X \sim B(n=10, p=0.3)$ có kỳ vọng $E(X)$ và phương sai $\text{Var}(X)$ lần lượt là?", [r"$3$ và $2.1$", r"$3$ và $0.9$", r"$7$ và $2.1$", r"$3$ và $3$"], 0, r"Với phân phối nhị thức: $E(X) = np = 3$, $\text{Var}(X) = np(1-p) = 10(0.3)(0.7) = 2.1$."),
    ("xac-suat", 6, 3, "CH.3 · PHÂN PHỐI CHUẨN", 3, "apply", r"Với $X \sim N(\mu=10, \sigma^2=4)$, quy tắc 68-95-99.7 cho biết khoảng $[8, 12]$ chứa khoảng bao nhiêu % dữ liệu?", [r"$50\%$", r"$68\%$", r"$95\%$", r"$99.7\%$"], 1, r"$\sigma = \sqrt{4} = 2$, nên $[8, 12] = [\mu-\sigma, \mu+\sigma]$ chứa khoảng $68\%$."),
    ("xac-suat", 7, 2, "CH.2 · BẪY TÍNH ĐỘC LẬP & XUNG KHẮC", 4, "analyze_trap", r"Cho $P(A) > 0, P(B) > 0$. Nếu $A$ và $B$ xung khắc ($A \cap B = \emptyset$) thì chúng có độc lập không?", [r"Luôn độc lập", r"Chỉ độc lập khi $P(A)=P(B)$", r"Tùy vào không gian mẫu", r"Không bao giờ độc lập"], 3, r"Xung khắc nghĩa là $P(A\cap B)=0 \ne P(A)P(B) > 0$, nên KHÔNG BAO GIỜ độc lập!"),
    ("xac-suat", 8, 3, "CH.3 · PHÂN TÍCH PHƯƠNG SAI TỔNG", 4, "analyze_trap", r"Nếu $X, Y$ độc lập có $\text{Var}(X)=2, \text{Var}(Y)=3$, thì $\text{Var}(2X - Y)$ bằng bao nhiêu?", [r"$1$", r"$5$", r"$11$", r"$7$"], 2, r"$\text{Var}(aX + bY) = a^2\text{Var}(X) + b^2\text{Var}(Y) = 4(2) + (-1)^2(3) = 11$ (chú ý dấu trừ bình phương thành cộng!)."),
    ("xac-suat", 9, 4, "CH.4 · KIỂM ĐỊNH GIẢ THUYẾT", 5, "evaluate", r"Trong kiểm định giả thuyết với mức ý nghĩa $\alpha = 0.05$, khi nào ta bác bỏ giả thuyết gốc $H_0$?", [r"Khi $p\text{-value} < 0.05$", r"Khi $p\text{-value} > 0.05$", r"Khi $p\text{-value} = 1$", r"Khi kích thước mẫu $n < 30$"], 0, r"Nếu $p\text{-value} < \alpha$, bằng chứng thống kê đủ mạnh để bác bỏ $H_0$."),
    ("xac-suat", 10, 4, "CH.4 · ĐỊNH LÝ BAYES NÂNG CAO", 5, "evaluate", r"Một xét nghiệm có độ nhạy 99% và tỷ lệ dương tính giả 1%. Nếu tỷ lệ mắc bệnh thực tế chỉ 0.1%, xác suất mắc bệnh thật khi test dương tính là khoảng?", [r"Khoảng $99\%$", r"Khoảng $90\%$", r"Dưới $10\%$ (Nghịch lý tỷ lệ nền)", r"Đúng $50\%$"], 2, r"Theo Bayes: $P(D|+) \approx \frac{0.99 \times 0.001}{0.99 \times 0.001 + 0.01 \times 0.999} \approx 9\%$ — minh họa kinh điển của Base Rate Fallacy!"),
    ("vat-ly", 2, 1, "CH.1 · ĐƠN VỊ & ĐỘNG NĂNG", 1, "remember", r"Biểu thức động năng tịnh tiến của vật khối lượng $m$ chuyển động với vận tốc $v$ là?", [r"$W_{\text{đ}} = mv$", r"$W_{\text{đ}} = mgh$", r"$W_{\text{đ}} = mv^2$", r"$W_{\text{đ}} = \frac{1}{2}mv^2$"], 3, r"Động năng tịnh tiến: $W_{\text{đ}} = \frac{1}{2}mv^2$."),
    ("vat-ly", 3, 2, "CH.2 · NGUYÊN LÝ I NHIỆT ĐỘNG", 2, "understand", r"Trong quá trình đẳng tích ($V = \text{const}$) của khí lý tưởng, công cơ học $A$ bằng bao nhiêu?", [r"$A = 0$", r"$A = p\Delta V > 0$", r"$A = nRT$", r"$A = Q$"], 0, r"Vì thể tích không đổi ($\Delta V = 0$) nên công $A = \int p\,dV = 0$."),
    ("vat-ly", 4, 1, "CH.1 · BẢO TOÀN ĐỘNG LƯỢNG", 3, "apply", r"Vật $m_1 = 2\text{ kg}$ chạy $v_1 = 6\text{ m/s}$ va chạm mềm vào vật $m_2 = 4\text{ kg}$ đứng yên. Vận tốc hệ sau va chạm là?", [r"$1\text{ m/s}$", r"$2\text{ m/s}$", r"$3\text{ m/s}$", r"$4\text{ m/s}$"], 1, r"Bảo toàn động lượng: $v = \frac{m_1 v_1}{m_1 + m_2} = \frac{2 \times 6}{2 + 4} = 2\text{ m/s}$."),
    ("vat-ly", 5, 3, "CH.3 · LỰC LORENTZ", 3, "apply", r"Hạt mang điện $q$ bay vuông góc vào từ trường đều $\vec{B}$ với vận tốc $v$. Quỹ đạo của hạt là?", [r"Đường thẳng đều", r"Đường Parabol", r"Đường tròn đều", r"Đứng yên"], 2, r"Lực Lorentz luôn vuông góc với $\vec{v}$, đóng vai trò lực hướng tâm nên quỹ đạo là đường tròn đều."),
    ("vat-ly", 6, 3, "CH.3 · BẪY CẢM ỨNG ĐIỆN TỪ", 4, "analyze_trap", r"Một khung dây dẫn chuyển động tịnh tiến đều trong một từ trường đều rộng vô hạn. Suất điện động cảm ứng trong khung bằng?", [r"Tỉ lệ thuận với $v$", r"Tỉ lệ thuận với $B$", r"Đạt cực đại", r"Bằng $0$"], 3, r"Từ thông $\Phi_B = B S \cos\alpha$ KHÔNG ĐỔI theo thời gian $\Rightarrow \mathcal{E}_c = -\frac{d\Phi_B}{dt} = 0$!"),
    ("vat-ly", 7, 2, "CH.2 · HIỆU SUẤT CARNOT", 4, "analyze_trap", r"Động cơ nhiệt lý tưởng Carnot hoạt động giữa nguồn nóng $600\text{ K}$ và nguồn lạnh $300\text{ K}$ có hiệu suất cực đại là?", [r"$50\%$", r"$100\%$", r"$75\%$", r"$25\%$"], 0, r"Hiệu suất Carnot: $H = 1 - \frac{T_2}{T_1} = 1 - \frac{300}{600} = 50\%$."),
    ("vat-ly", 8, 4, "CH.4 · HIỆU ỨNG QUANG ĐIỆN", 5, "evaluate", r"Để xảy ra hiện tượng quang điện ngoài trên kim loại có công thoát $A$, bước sóng ánh sáng kích thích $\lambda$ phải thỏa mãn?", [r"$\lambda \ge \frac{hc}{A}$", r"$\lambda \le \frac{hc}{A}$", r"Cường độ sáng càng lớn càng tốt bất kể $\lambda$", r"$\lambda = 0$"], 1, r"Năng lượng photon $\frac{hc}{\lambda} \ge A \Leftrightarrow \lambda \le \frac{hc}{A} = \lambda_0$."),
    ("vat-ly", 9, 2, "CH.2 · NGUYÊN LÝ II & ENTROPY", 5, "evaluate", r"Theo Nguyên lý II Nhiệt động lực học, trong một hệ cô lập, quá trình tự diễn biến bất thuận nghịch luôn làm Entropy $S$ thay đổi thế nào?", [r"$\Delta S < 0$", r"$\Delta S = 0$", r"$\Delta S > 0$", r"Không xác định"], 2, r"Trong hệ cô lập, mọi quá trình thực (bất thuận nghịch) đều làm tăng Entropy: $\Delta S > 0$."),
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
    ("mt_broom", "mount", "Chổi Bay Phù Thủy", "Pháp bảo bay ma thuật (+35% tốc độ di chuyển & vệt sao tím)", "🧹", 300, 1, "mt_broom"),
    ("mt_cloud", "mount", "Cân Đẩu Vân", "Đám mây tiên gia Tề Thiên (+50% tốc độ bay & vệt mây vàng)", "☁️", 550, 1, "mt_cloud"),
    ("mt_sword", "mount", "Thanh Vân Phi Kiếm", "Ngự Kiếm Phi Hành kiểu Tu Tiên (+65% tốc độ & vệt kiếm khí ngọc bích)", "⚔️", 800, 1, "mt_sword"),
    ("mt_cyber", "mount", "Mô Tô Hover Neon", "Siêu xe bay năng lượng tương lai (+75% tốc độ & vệt tia điện Cyan)", "🏍️", 1000, 1, "mt_cyber"),
    ("mt_kirin", "mount", "Bạch Kỳ Lân Thánh Thú", "Thần thú Kỳ Lân trắng bờm vàng (+85% tốc độ & hào quang thánh khiết)", "🦄", 1300, 1, "mt_kirin"),
    ("mt_jade_dragon", "mount", "Thanh Long Ngự Thiên", "Huyền thoại! Rồng Thanh Long tiên giới (+100% tốc độ & vệt sao cầu vồng)", "🐉", 1800, 1, "mt_jade_dragon"),
]

DEFAULT_RAID_LOGS = [
    {"actor": "Linh", "action": "hạ 1 câu sét đánh", "dmg": "-420"},
    {"actor": "Peter", "action": "combo ×8", "dmg": "-960"},
    {"actor": "Minh", "action": "giải cứu 3 câu hầm ngục", "dmg": "-300"},
    {"actor": "An", "action": "dùng bình máu cho cả nhóm", "dmg": "+1 ❤️"},
    {"actor": "Titan", "action": "vào giai đoạn 2 lúc 50% HP", "dmg": "🔥"},
]


def ensure_vip_test_account(cur: sqlite3.Cursor) -> None:
    """Tạo/cập nhật tài khoản Test VIP (test@studyboss.vn / 123456) sở hữu toàn bộ vật phẩm Shop + 99.999 Vàng."""
    from core.progression import calculate_level_progress, total_xp_from_level
    from core.security import hash_password
    from repositories.sqlite.seed_data import seed_account_world

    owned_all = {item[0]: (20 if item[1] == "consumable" else 1) for item in SHOP_CATALOG_SEED}
    vip_inv = {
        "owned": owned_all,
        "equipped": {
            "avatar": "av_celestial",
            "mount": "mt_sword",
            "relic": "relic_atk",
            "theme": "th_night",
            "frame": "fr_gold",
        },
        "caught_bosses": ["rayquaza", "dragon", "voltchu", "phoenix", "slime", "dracrystal"],
        "shiny_bosses": ["rayquaza", "dragon", "phoenix"],
        "active_companion": "rayquaza",
    }
    exists = cur.execute("SELECT inventory_json FROM accounts WHERE id = 'tester'").fetchone()
    if exists:
        try:
            cur_inv = json.loads(exists["inventory_json"] or "{}")
        except Exception:
            cur_inv = {}
        merged_owned = dict(cur_inv.get("owned") or {})
        for k, v in owned_all.items():
            merged_owned[k] = max(int(merged_owned.get(k, 0)), v)
        merged_eq = dict(vip_inv["equipped"])
        merged_eq.update({k: v for k, v in (cur_inv.get("equipped") or {}).items() if v})
        merged_caught = list(dict.fromkeys(list(cur_inv.get("caught_bosses") or []) + vip_inv["caught_bosses"]))
        merged_shiny = list(dict.fromkeys(list(cur_inv.get("shiny_bosses") or []) + vip_inv["shiny_bosses"]))
        merged_inv = {
            **cur_inv,
            "owned": merged_owned,
            "equipped": merged_eq,
            "caught_bosses": merged_caught,
            "shiny_bosses": merged_shiny,
            "active_companion": cur_inv.get("active_companion") or vip_inv["active_companion"],
        }
        today_iso = datetime.date.today().isoformat()
        cur.execute(
            "UPDATE accounts SET is_admin = 0, gold = MAX(gold, 99999), streak = MAX(streak, 30), "
            "last_active_date = ?, inventory_json = ? WHERE id = 'tester'",
            (today_iso, json.dumps(merged_inv, ensure_ascii=False)),
        )
        return

    prog = calculate_level_progress(total_xp_from_level(25, 1200))
    pw_hash = hash_password("123456")
    today_iso = datetime.date.today().isoformat()
    cur.execute(
        "INSERT OR IGNORE INTO accounts (id, name, full_name, title, email, password_hash, is_admin, avatar_icon, "
        "theme_id, frame_id, level, xp, xp_next, total_xp, streak, gold, freeze_count, hearts, max_hearts, goal, "
        "daily_minutes, reminder_time, rpg_class, last_claimed_week, raid_damage, last_quest_reset_date, "
        "active_mine_id, inventory_json, last_active_date, last_freeze_date) "
        "VALUES ('tester','Tester VIP','Tài Khoản Test Full Đồ','Chiến Binh Tinh Tú · VIP','test@studyboss.vn',?,0,'✨',"
        "'night','frame_gold',?,?,?,?,30,99999,10,5,5,'high_score',30,'20:30','Chiến binh','',25000,'',0,?,?,'')",
        (pw_hash, prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"], json.dumps(vip_inv, ensure_ascii=False), today_iso),
    )
    seed_account_world(cur, "tester", "Tester VIP", is_starter_hero=True)


def sync_existing_accounts_starter_content(cur: sqlite3.Cursor) -> None:
    """Đồng bộ cửa hàng, 22 Boss, tài khoản Test VIP, 36 Flashcard, starter RAG chunks và bộ câu hỏi Bloom chuẩn (100% FK-safe, tối ưu Turso <1s)."""
    from repositories.sqlite.seed_data import STARTER_REALMS, seed_account_world
    from repositories.sqlite.starter_flashcards import EXTRA_STARTER_FLASHCARDS

    cur.executemany("INSERT OR REPLACE INTO shop_catalog VALUES (?,?,?,?,?,?,?,?)", SHOP_CATALOG_SEED)
    ensure_vip_test_account(cur)
    cur.execute("UPDATE boss_progress SET realm_id = 'vat-ly' WHERE realm_id = 'vat-ly-dai-cuong'")
    cur.execute(
        "UPDATE realm_nodes SET page_start = ((num - 1) * 18) + 1, page_end = num * 18 "
        "WHERE realm_id IN ('giai-tich-1', 'xac-suat', 'vat-ly') AND page_start = 1 AND page_end = 1"
    )
    # Chỉ đồng bộ các tài khoản thật + starter (bỏ qua các phiên khách tạm guest_% để Turso cold-start < 1s)
    acc_rows = cur.execute("SELECT id, name FROM accounts WHERE id NOT LIKE 'guest_%'").fetchall()
    owned_realms = {(r["account_id"], r["id"]) for r in cur.execute("SELECT account_id, id FROM realms WHERE account_id NOT LIKE 'guest_%'").fetchall()}
    chunked_realms = {(r["account_id"], r["realm_id"]) for r in cur.execute("SELECT DISTINCT account_id, realm_id FROM realm_chunks WHERE account_id NOT LIKE 'guest_%'").fetchall()}
    boss_counts = {r["account_id"]: int(r["c"]) for r in cur.execute("SELECT account_id, COUNT(*) AS c FROM boss_progress WHERE account_id NOT LIKE 'guest_%' GROUP BY account_id").fetchall()}
    bloom_counts = {r["account_id"]: int(r["c"]) for r in cur.execute("SELECT account_id, COUNT(*) AS c FROM questions WHERE account_id NOT LIKE 'guest_%' AND ai_source = 'Bộ Đề Chuẩn Bloom' GROUP BY account_id").fetchall()}
    fc_counts = {r["account_id"]: int(r["c"]) for r in cur.execute("SELECT account_id, COUNT(*) AS c FROM flashcards WHERE account_id NOT LIKE 'guest_%' AND ai_source = 'Bộ Flashcard Chuẩn' GROUP BY account_id").fetchall()}

    starter_ids = {"guest", "peter", "linh", "minh", "an"}
    for row in acc_rows:
        acc_id = row["id"]
        if acc_id in starter_ids and not any(a == acc_id for a, _ in owned_realms):
            seed_account_world(cur, acc_id, row["name"] or acc_id, is_starter_hero=(acc_id in ("guest", "peter")))
            for rid in ("giai-tich-1", "xac-suat", "vat-ly"):
                owned_realms.add((acc_id, rid))
                chunked_realms.add((acc_id, rid))
            boss_counts[acc_id] = len(STARTER_BOSSES)
            bloom_counts[acc_id] = len(BLOOM_EXTRA_QUESTIONS)
            fc_counts[acc_id] = len(EXTRA_STARTER_FLASHCARDS)

    for row in acc_rows:
        acc_id = row["id"]
        for sr in STARTER_REALMS:
            if (acc_id, sr["id"]) in owned_realms and (acc_id, sr["id"]) not in chunked_realms:
                for n in sr["nodes"]:
                    ctext = f"{sr['name']} — Chương {n['num']}: {n['name']} ({n['area']}). Trọng tâm: {n['quote']} Tổng quan học phần: {sr['summary']}"
                    cur.execute(
                        "INSERT OR IGNORE INTO realm_chunks (account_id, realm_id, page_num, chunk_index, content) VALUES (?, ?, ?, 0, ?)",
                        (acc_id, sr["id"], max(1, int(n["num"]) * 18), ctext),
                    )
                chunked_realms.add((acc_id, sr["id"]))
        if boss_counts.get(acc_id, 0) < len(STARTER_BOSSES):
            for b in STARTER_BOSSES:
                cur.execute(
                    "INSERT OR IGNORE INTO boss_progress "
                    "(account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote, "
                    "svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]')",
                    (acc_id, *b),
                )
        if bloom_counts.get(acc_id, 0) < len(BLOOM_EXTRA_QUESTIONS):
            for q in BLOOM_EXTRA_QUESTIONS:
                rid, qnum, nnum, chap, diff, bloom, qtxt, opts, corr, expl = q
                if (acc_id, rid) not in owned_realms:
                    continue
                cur.execute(
                    "INSERT OR IGNORE INTO questions "
                    "(account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question, "
                    "options_json, correct, explanation, source_excerpt, source_page, "
                    "confidence_score, confidence_level, ai_source, solved, wrong_attempts) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 0, 0.95, 'high', 'Bộ Đề Chuẩn Bloom', 0, 0)",
                    (acc_id, rid, qnum, nnum, chap, diff, bloom, qtxt, json.dumps(opts, ensure_ascii=False), corr, expl),
                )
        if fc_counts.get(acc_id, 0) < len(EXTRA_STARTER_FLASHCARDS):
            for rid, fc_num, tag, front, prompt, back, excerpt in EXTRA_STARTER_FLASHCARDS:
                if (acc_id, rid) not in owned_realms:
                    continue
                cur.execute(
                    "INSERT OR IGNORE INTO flashcards "
                    "(account_id, realm_id, fc_num, tag, front, prompt, back, ai_source, confidence_band, source_excerpt, next_review_date) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 'Bộ Flashcard Chuẩn', 'high', ?, '')",
                    (acc_id, rid, fc_num, tag, front, prompt, back, excerpt),
                )

    # Cập nhật chuẩn hóa nội dung & node_num cho bộ Bloom toàn cục trong 1 đợt batch duy nhất (23 lệnh)
    for rid, qnum, nnum, chap, diff, bloom, qtxt, opts, corr, expl in BLOOM_EXTRA_QUESTIONS:
        cur.execute(
            "UPDATE questions SET node_num = ?, chapter = ?, question = ?, options_json = ?, correct = ?, explanation = ? "
            "WHERE realm_id = ? AND q_num = ? AND ai_source = 'Bộ Đề Chuẩn Bloom'",
            (nnum, chap, qtxt, json.dumps(opts, ensure_ascii=False), corr, expl, rid, qnum),
        )
