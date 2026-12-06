# Changelog — StudyBoss 3.1 (AI Study RPG)

Tài liệu này ghi nhận đầy đủ lịch sử phát triển, nâng cấp kiến trúc, kiểm định AI và hoàn thiện giao diện của dự án **StudyBoss** theo chuẩn [Keep a Changelog 1.1.0](https://keepachangelog.com/vi/1.1.0/) và thang đánh giá đồ án môn học.

---

## [3.1.0] - 2026-12-04 — Bản Hoàn Thiện Bảo Vệ Đồ Án (Sunlit Ceramic & Trusted AI)

### Added (Tính năng & Tài liệu mới)
- **Hệ thống Thiết kế `Sunlit Ceramic & Liquid Glass` (100% Offline):**
  - Thiết lập bảng màu chuẩn độ tương phản WCAG AA ($\ge 4.5:1$): nền cát nắng chiều ấm (`#F6F1E9`), gốm mờ (`#FCF9F4`), gốm nổi (`#FFFDF9`), kính mờ phản quang (`backdrop-filter: blur(18px)`), mực in Espresso (`#1F1A17`) và 3 sắc nhấn kỷ luật Coral (`#E86A4A`), Mint (`#2EAE7D`), Cobalt (`#3B6EF6`).
  - Hỗ trợ 4 chủ đề đồng bộ (`Sunlit Ceramic`, `Apricot Dusk`, `Celadon Porcelain`, `Warm Obsidian`) chuyển đổi tức thời không cần tải lại trang.
  - Đóng gói cục bộ 100% font chữ (`Philosopher`, `Be Vietnam Pro`, `JetBrains Mono` định dạng `.woff2`), `KaTeX`, `DOMPurify` và bundle tĩnh `static/css/tailwind.min.css` (**0 CDN ngoài, 0 lỗi 404 tĩnh** khi ngắt kết nối Internet).
- **Sân đấu Boss Tương Phản & Chồng Thẻ Gốm 3D SRS:**
  - `boss.html` & `boss_phase2.html`: Đặt riêng sân khấu đối kháng trong thẻ đen Espresso mờ (`#1E1916`, `.boss-stage-espresso`) có viền kính tinh tế trên nền sáng chung; thiết kế bộ 5 minh họa SVG hình học điêu khắc vàng đồng–san hô (`slime`, `dragon`, `hydra`, `golem`, `titan`) và thanh máu phân đoạn 10 khoang tụt mượt 60fps trên GPU (`scaleX` + thanh trễ sát thương vàng đồng + bộ đếm `requestAnimationFrame`).
  - `flashcard.html`: Chồng thẻ gốm 3 lớp (`.fc-deck-stack`) lật 3D mượt (`rotateY(180deg)`, `preserve-3d`), hiển thị huy hiệu lịch ôn `SRS // YYYY-MM-DD` kèm bộ 3 nút đánh giá mức nhớ SM-2 (`Chưa nhớ`, `Hơi nhớ`, `Nhớ chắc`) hỗ trợ phím tắt `Space`, `1-3`, `←/→`.
- **Page-Level RAG, Trí Nhớ Hội Thoại Theo Môn & Nhãn Độ Tin Cậy AI:**
  - Tách văn bản tài liệu tải lên theo từng trang vào bảng `realm_chunks` và truy xuất bằng thuật toán **BM25 song ngữ Việt–Anh**, trả về thẻ trích dẫn chính xác `[Trang X]` cho cả **Quiz** và **Gia sư Gauss**.
  - Cô lập lịch sử hội thoại của Gia sư Gauss theo từng `realm_id` (`chat_messages.realm_id`), hỗ trợ mở rộng câu hỏi nối tiếp (`expand_followup_query`) mà không bị lẫn ngữ cảnh giữa các môn học.
  - Bổ sung cổng kiểm định chất lượng `gateways/quiz_quality_gate.py` chấm điểm `confidence_score` & `confidence_level` (`high` / `medium` / `low`) dựa trên độ bám sát nguồn, cân bằng độ dài đáp án, vệ sinh nhiễu và cân bằng công thức LaTeX.
- **Bộ Dữ Liệu Kiểm Thử AI Chuẩn Hóa (`eval.csv`) & Script Đánh Giá (`eval_quiz_quality.py`):**
  - Bổ sung `eval.csv` gồm **20 kịch bản kiểm thử AI chuẩn hóa** (**14 câu thường** đa môn Toán – Lý – Xác suất – Học máy + **6 câu khó/bẫy** gồm bẫy đạo hàm hàm hợp, đụng độ từ khóa đa ngôn ngữ `"lim"`, chống bịa ngoài giáo trình `rewardable=False`, chống rò rỉ trí nhớ chéo môn, chống Prompt Injection & lựa chọn `"Tất cả đều đúng"`, và bẫy Accuracy ảo trên dữ liệu mất cân bằng).
  - Bổ sung bộ kiểm thử tự động đồng bộ giao diện `tests/test_ui_design_sync.py` và hợp đồng kiến trúc `tests/test_rebuild_logic_contracts.py`.

### Changed (Cải tiến kiến trúc & Trải nghiệm)
- **Kiến trúc 5 lớp sạch (Clean 5-Layer Architecture):**
  - Tinh gọn `main.py` (< 150 dòng), tách toàn bộ route sang `routers/` (`pages.py`, `auth.py`, `study.py`, `gameplay.py`, `calendar.py`), tách nghiệp vụ sang `services/` và đóng gói 100% câu lệnh SQL bên trong `repositories/` thông qua giao diện trừu tượng `StudyRepository` (`core/interfaces.py`).
  - Chuẩn hóa hệ thống cổng AI theo `LLMProvider` / `LLMGateway` ABC với cơ chế dự phòng 3 tầng tự động: **Online LLM (`Gemini` / `OpenAI-Compatible`) → Local LLM (`Ollama`) → Offline NLP v2 (`RuleBasedAIGateway`)**.
- **Tối ưu hiệu năng truy vấn & Payload (Lean Delta DTO):**
  - Các trang vỏ nhẹ (`/landing`, `/login`, `/onboarding`, `/design-system`) dùng `get_light_shell_state()` thay vì nạp toàn bộ kho câu hỏi; các API thao tác nhanh (`/api/shop/buy`, `/api/boss/action`, `/api/quests/claim`, ...) chỉ trả delta DTO gọn nhẹ cùng các chỉ mục SQLite tối ưu.
- **Đồng bộ toàn bộ 22 trang giao diện & Xử lý lỗi mạng an toàn:**
  - Đồng bộ đồng nhất `.glass-panel` và `.ceramic-card` trên toàn bộ các màn hình (`realm`, `map`, `adaptive`, `shop`, `arena`, `raid`, `calendar`, `stats`, `quests`, `weekly_summary`, `notifications`, `login`, `onboarding`, `design_system`, `dashboard`, `quiz`, `gauss`, `landing`).
  - Chuẩn hóa hàm `safeApiFetch()` và bọc `try/catch/finally` cho mọi lời gọi bất đồng bộ trên toàn bộ template nhằm ngăn chặn treo nút bấm khi mất kết nối.

### Fixed (Sửa lỗi)
- Khắc phục lỗi chia sẻ chung Boss mặc định khi tải giáo trình mới: tự động khởi tạo Boss riêng (`boss_*`) và lọc câu hỏi đúng chương (`node_num`) cho từng ải 1..4.
- Khắc phục lỗi sơ đồ `map.html` vẽ thừa mũi tên cứng: chuyển sang đồ thị đường cong Bezier SVG tự động co giãn chính xác theo số chương thực tế ($1..N$ chương).
- Khắc phục lỗi cắt chuỗi làm vỡ công thức KaTeX bằng hàm `safe_truncate_latex()` và tự động cân bằng dấu `$` / `{}`.
- Cô lập hoàn toàn cơ sở dữ liệu kiểm thử qua biến môi trường `STUDYBOSS_DB_PATH` để `python test_smoke.py` và `pytest` không bao giờ ghi đè `studyboss.db` thật.

### Security (Bảo mật & Chống gian lận)
- Băm mật khẩu chuẩn `PBKDF2-HMAC-SHA256` (200.000 vòng lặp, salt ngẫu nhiên 16 byte), ký phiên Cookie bằng `HMAC-SHA256` (`HttpOnly`, `SameSite=Lax`), mặc định `DEV_MODE=0` (fail-closed).
- Bảo vệ CSRF đa lớp (`Origin`/`Referer` + `Sec-Fetch-Site: cross-site` + tùy chọn `STRICT_CSRF_HEADER`) và giới hạn tốc độ trượt (`SimpleRateLimiter`) riêng cho nhóm Auth, AI và Upload.
- Chấm điểm 100% phía Server (`include_answers=False` khi render HTML); `StrictRequest(extra="forbid")` chặn tuyệt đối hành vi gửi khống `gold`, `xp`, `damage`, `correct` từ phía Client (HTTP 400).
- Kiểm tra magic bytes, chặn file tải lên `> 15MB` (HTTP 413), từ chối PDF dạng ảnh scan không có lớp chữ (HTTP 400) và chặn tấn công DOCX ZIP/XML Entity Bomb (HTTP 400).

---

## [3.0.0] - 2026-11-28 — Đa Tầng AI Gateway & Chuẩn Hóa Cơ Sở Dữ Liệu

### Added
- Bổ sung `OpenAICompatibleAIGateway` và `OllamaAIGateway` bên cạnh `GeminiAIGateway` và `RuleBasedAIGateway`, cho phép cấu hình linh hoạt qua `.env` và kiểm tra kết nối bằng `check_ai_connection.py`.
- Thiết kế chế độ **Raid Nhóm Lớp (`raid.html`)**, **Đấu Trường 1v1 (`arena.html`)** chống phát lại trận đấu bằng `match_id` duy nhất (HTTP 409), và **Độ Khó Thích Ứng (`adaptive.html`)** tự điều chỉnh bậc 1–5 theo chuỗi trả lời thực tế.

### Changed
- Nâng cấp SQLite lên chế độ `WAL` (`Write-Ahead Logging`) kết hợp giao dịch nguyên tử `BEGIN IMMEDIATE` đảm bảo an toàn ghi đồng thời đa luồng.

---

## [2.0.0] - 2026-11-15 — Xác Thực Phiên, Kinh Tế Học Tập & Chống Gian Lận

### Added
- Xây dựng hệ thống đa tài khoản độc lập (`guest`, học viên đăng ký, quản trị viên `is_admin=1`), Cửa hàng vật phẩm 4 nhóm (`shop.html`), Bảng nhiệm vụ hàng ngày (`quests.html`), Lịch học kỷ luật (`calendar.html`) và Đóng băng chuỗi (`Streak Freeze`).
- Bổ sung bộ kiểm thử khói tự động `test_smoke.py` kiểm tra toàn trình từ đăng nhập, phân quyền đến chống farm thưởng lặp lại.

---

## [1.0.0] - 2026-11-01 — Khởi Tạo Nguyên Mẫu StudyBoss MVP

### Added
- Khởi tạo ứng dụng FastAPI + Jinja2 đầu tiên cho phép tải tài liệu học tập, sinh bộ câu hỏi trắc nghiệm cơ bản, thẻ ghi nhớ Flashcard và màn hình đánh Boss chương đầu tiên.

---

## Bảng Đối Chiếu Tiêu Chí Đánh Giá Môn Học

| Hạng mục đánh giá | Hiện trạng đạt được trong bản `v3.1.0` | Minh chứng trong dự án |
| :--- | :--- | :--- |
| **1. Kiến trúc & Mã nguồn sạch** | Kiến trúc 5 lớp tách biệt, lập trình theo Interface ABC, 0 raw SQL ngoài tầng Repository | `core/interfaces.py`, `routers/`, `services/`, `repositories/sqlite/` |
| **2. Chất lượng & An toàn AI** | Pipeline 3 tầng dự phòng (Online → Ollama → Offline NLP v2), Page-RAG `[Trang X]`, nhãn độ tin cậy, chống bịa & chống Prompt Injection | `gateways/`, `eval_quiz_quality.py`, `eval.csv` (14 thường + 6 bẫy) |
| **3. UI/UX & Chạy Offline 100%** | Design System `Sunlit Ceramic & Liquid Glass`, 22/22 GET routes trả HTTP 200, 0 CDN ngoài, 0 static 404, bọc `try/catch` toàn diện | `input.css`, `static/css/tailwind.min.css`, `templates/*.html` |
| **4. Bảo mật & Chống gian lận** | `PBKDF2-SHA256`, `HMAC` Cookie, CSRF Guard, chấm điểm 100% Server, lọc XML Bomb & PDF scan | `core/security.py`, `schemas/requests.py`, `test_smoke.py` |
| **5. Kiểm thử tự động** | 100% kịch bản `test_smoke.py` và toàn bộ unit/integration tests trong `pytest` đều PASS | `test_smoke.py`, `tests/` |
