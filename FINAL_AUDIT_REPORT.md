# BÁO CÁO KIỂM ĐỊNH TỔNG THỂ CHỈ ĐỌC (FINAL PRE-SUBMISSION AUDIT) — STUDYBOSS

- **Dự án kiểm định:** `C:\Users\hqlapsg\Downloads\studyboss-v3-final` (nhánh `polish/ai-and-ui` @ `9a64887` + 4 file đang chỉnh sửa cục bộ trên đĩa: `gateways/document_extractor.py`, `gateways/schemas.py`, `templates/dashboard.html`, `tests/test_ai_and_gameplay.py`)
- **Thời điểm kiểm định:** 2026-12-07
- **Chế độ thực hiện:** Chỉ đọc 100% (Read-Only) — không chỉnh sửa, xóa hay refactor bất kỳ file mã nguồn, HTML, CSS, cấu hình hay `studyboss.db` nào. Toàn bộ kiểm thử chạy trên CSDL tạm cô lập (`STUDYBOSS_DB_PATH` trong `%TEMP%`) và `EXPLAIN QUERY PLAN` chạy ở chế độ `file:studyboss.db?mode=ro`.

---

## 1. Kiểm thử tự động, Logic nghiệp vụ & Độ bền API — **7.8 / 10**

### 1.1 Kết quả bộ kiểm thử tự động (DB tạm cô lập, `.venv\Scripts\python.exe` — Python 3.14.6)

| Bộ test | Lệnh thực thi | Kết quả | Warnings | Thời gian |
|---|---|---|---|---|
| Smoke & Security Suite | `.\.venv\Scripts\python.exe test_smoke.py` (`STUDYBOSS_DB_PATH` tạm) | **20 / 20 PASS** (0 fail) | **0** | **5.96s** |
| Pytest Full Suite | `.\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider` (`STUDYBOSS_DB_PATH` tạm) | **83 / 83 PASS** (0 fail) | **0** | **88.42s** |
| **Tổng cộng** | | **103 / 103 PASS** | **0** | **94.38s** |

### 1.2 Hợp đồng API (62 route trong `routers/`: 22 GET trang + 40 API) & Lỗi Input biên
- **Đã xác minh xử lý tốt:** JSON sai cú pháp trả `422` (`main.py:107-117`); trường gian lận client-side bị `StrictRequest(extra="forbid")` chặn trả `400` (`main.py:111-115`); file vượt 15 MB (`MAX_UPLOAD_MB`) trả `413` (`routers/study.py:53-63`); file 0 byte, PDF hỏng/scan, DOCX ZIP-bomb/XML-bomb trả `400` (`routers/study.py:72-73`, `gateways/document_extractor.py:81-145`).
- **Các lỗi hợp đồng API & HTTP 500 đã tái hiện thực tế:**
  1. **[P0 — HTTP 500 thật] `POST /api/account/create` crash `IndexError` khi `full_name` toàn khoảng trắng:**
     - **Vị trí:** `schemas/requests.py:33`, `services/auth_service.py:52`, `repositories/sqlite/account_repo.py:28`.
     - **Nguyên nhân gốc:** `AccountCreateRequest.full_name` chỉ kiểm tra `min_length=1` trước khi `.strip()`. Chuỗi `"   "` đi qua validation → bị strip thành `""` → `full_name.split()[-1]` văng `IndexError: list index out of range`.
     - **Tái hiện (đã probe live):** `POST /api/account/create` với `{"full_name": "   ", "password": "password123"}` → **HTTP `500 Internal Server Error`**.
  2. **[P0 — HTTP 500 & thiếu 404] `POST /api/boss/action` crash 500 khi tài khoản có 0 boss; `boss_id` không tồn tại tự sửa nhầm boss khác:**
     - **Vị trí:** `repositories/sqlite/combat_repo.py:225-231`.
     - **Nguyên nhân gốc:** Khi `boss_id` không khớp, code fallback `SELECT * FROM boss_progress WHERE account_id = ? LIMIT 1` rồi gọi ngay `dict(boss_row)`. Nếu user xóa hết môn (0 boss), `dict(None)` văng `TypeError` → **HTTP 500**. Nếu còn boss khác, request sai `boss_id` vẫn trả **HTTP 200** và reset/đánh nhầm boss đầu tiên.
     - **Tái hiện (đã probe live):** `POST /api/boss/action` với `{"action": "reset", "boss_id": "nonexistent-boss"}` → **HTTP `200`** (`Đã triệu hồi lại Rồng Đạo Hàm`).
  3. **[P1 — Fallback ghi đè nhầm] `POST /api/ai/regenerate-realm` với `realm_id` không tồn tại tự lấy realm mới nhất:**
     - **Vị trí:** `repositories/sqlite/study_repo.py:172-181`, `services/study_service.py:44-46`.
     - **Nguyên nhân gốc:** `get_realm_for_regeneration_sql()` fallback sang `ORDER BY created_at DESC LIMIT 1` thay vì trả `404`.
     - **Tái hiện (đã probe live):** `POST /api/ai/regenerate-realm` với `{"realm_id": "nonexistent-realm", "topic": ""}` → chạm nhầm vào `Giải tích 1` (trả `422` do ít câu định nghĩa, hoặc `200` ghi đè toàn bộ câu hỏi nếu realm mới nhất là tài liệu upload).
  4. **[P1 — Nhận chuỗi trắng & cộng thưởng] `POST /api/gauss/ask` không chặn `question: "   "`:**
     - **Vị trí:** `schemas/requests.py:61`, `routers/study.py:140`, `repositories/sqlite/study_repo.py:257-294`.
     - **Nguyên nhân gốc:** Khác với `/api/gauss/smart-turn` (`routers/study.py:343-345`), route `/api/gauss/ask` không kiểm tra `payload.question.strip()`.
     - **Tái hiện (đã probe live):** `POST /api/gauss/ask` với `{"question": "   "}` → **HTTP `200`**, lưu tin nhắn rỗng và cộng XP/Gold.
  5. **[P1 — Input biên nhỏ khác]:**
     - `POST /api/calendar/add` (`schemas/requests.py:46`, `repositories/sqlite/account_repo.py:99`): `{"day_index": 0, "title": "   ", "time": "badtime"}` → **HTTP `200`** (lưu lịch rỗng và giờ sai định dạng).
     - `POST /api/calendar/delete` (`repositories/sqlite/account_repo.py:143-151`): không kiểm tra `cur.rowcount`, trả `200` cho `event_id` không tồn tại.
     - `POST /api/boss/action` với `action="skip"` (`repositories/sqlite/combat_repo.py:202-205`): tiêu hao vật phẩm `skip` mà không kiểm tra `question_id` có tồn tại không (khác với `fifty` ở dòng 186).
     - `PATCH /api/gauss/topics/{id}` & `PATCH /api/gauss/conversations/{id}` (`repositories/sqlite/gauss_studio_repo.py:224,376`): nhận chuỗi trắng trả `200` no-op thay vì `422`.

### 1.3 Ngoại lệ, HTTP Timeout & Dead code / Import thừa
- **HTTP calls thiếu `timeout` (Backend):** **0** (`gemini_gateway.py:207`, `openai_compatible.py:97`, `ollama_gateway.py:54-55`, `setup_offline.py:33,47` đều có timeout rõ ràng).
- **`except Exception` nuốt lỗi không ghi log:**
  - `services/tutor_service.py:70-71, 75-76, 104-111, 145-153, 178-179, 372-383`: bắt mọi `Exception` từ `ai_gateway` hoặc DB và rơi về fallback mà **không gọi `logger.warning/exception`**, che giấu hoàn toàn lỗi lập trình nếu có.
  - `repositories/sqlite/schema.py:366-367`: nuốt mọi lỗi khi đọc `app_meta` và bật `needs_rebuild = True` (xóa bảng) không log.
  - `repositories/sqlite/analytics.py:132-133`, `repositories/sqlite/gauss_tree_queries.py:126-127`, `core/ai_config.py:83-84`: nuốt lỗi parse/probe không log.
- **Dead code & Import thừa đáng chú ý:**
  - `dependencies.py:73`: **`upload_rate_limiter = SimpleRateLimiter(max_requests=6, window_seconds=60)` bị bỏ quên không dùng** — `/api/upload-pdf` (`routers/study.py:42`) đang dùng nhầm `ai_rate_limiter` (15 req/phút).
  - `core/security.py:90-104`: hàm `_check_pair_balanced()` không được gọi (bản trùng nằm ở `gateways/quiz_quality_gate.py:38`).
  - Import thừa: `default_repo` (`main.py:22`), `SERVER_PHASE2_PAIRS`/`SERVER_MINE_PROBLEMS` (`services/gameplay_service.py:6-7`), `import secrets` (`repositories/sqlite/combat_repo.py:4`).

### 1.4 Luồng nghiệp vụ khép kín
- **Hoạt động trơn tru:** Đăng ký/Đăng nhập (trừ bug trắng `full_name` và modal đăng ký không có ô nhập email) → Upload tài liệu → Đọc tóm tắt chương (`/realm`) → Quiz/Flashcard → Đánh Boss (Phase 1 & 2) → Split AI Studio 3 tầng (`/gauss`, `/api/gauss/tree`, `/api/gauss/smart-turn`, `/api/gauss/verify-solution`).
- **Thiếu tính năng:** **Citation Drawer chưa tồn tại.** Quiz/Flashcard/Realm hiển thị trích dẫn inline tĩnh; trong Split AI Studio (`templates/gauss.html:1726-1733, 1918-1920`), nguồn trích dẫn chỉ là badge `<span>` **không bấm được** và chưa có endpoint `GET /api/realms/{id}/chunks/{cid}` để mở ngăn kéo xem trang gốc.

---

## 2. Lõi AI, RAG, Chú thích nguồn & Công thức Toán (LaTeX) — **6.5 / 10**

### 2.1 Gateways, Key `AQ.`, Retry & `parse_llm_json_safe`
- **Truyền Key `AQ.` Google AI Studio — ĐẠT:** `gateways/gemini_gateway.py:25,170,195-203` gọi thẳng `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, truyền duy nhất 1 header `"x-goog-api-key": effective_key`, không lặp `?key=`, không ép sang Vertex AI; `redact_api_secrets()` (`:32-40`) che cả key `AIza*` lẫn `AQ.*`.
- **Retry 429/5xx — CÒN THIẾU SÓT:**
  - `gateways/gemini_gateway.py:273-297`: chỉ retry `429` và `503` (tôn trọng `Retry-After` trần 5s), **không retry `500`, `502`, `504`** (break ngay).
  - `gateways/openai_compatible.py:75,95,140`: **lỗi off-by-one** — tăng `attempt += 1` ở dòng 95 rồi kiểm tra `if attempt < 2:` ở dòng 140 nên chỉ retry tối đa **1 lần** dù vòng lặp cho phép 3.
  - `gateways/ollama_gateway.py:138-142`: không retry 5xx.
- **[P0 — CRITICAL] Thiếu `parse_llm_json_safe` khi LLM trả Single-Backslash LaTeX:**
  - **Vị trí:** `gateways/gemini_gateway.py:246`, `gateways/openai_compatible.py:110,115`, `gateways/ollama_gateway.py:152`, `core/security.py:77`.
  - **Nguyên nhân gốc:** Cả 3 gateway gọi `json.loads()` trực tiếp không có bộ tiền xử lý escape backslash.
  - **Tái hiện thực tế:**
    - JSON chứa `{"text": "\sin(x)"}`, `{"text": "\sqrt{2}"}`, `{"text": "\alpha"}` → văng **`json.JSONDecodeError: Invalid \escape`**, làm hỏng cả lượt gọi AI online và ép rơi về Offline Fallback.
    - JSON chứa `{"text": "$x \ne 0$"}` → `\n` bị parse thành xuống dòng; `_BROKEN_NEWLINE_LATEX_RE` (`core/security.py:77`) chỉ khớp `\n(eq|abla|otin)\b`, **bỏ sót `\ne\b`** nên chuỗi bị hỏng vĩnh viễn thành `'$x \ne 0$'`.

### 2.2 Lập chỉ mục toàn văn & `realm_nodes`
- **[P1] Vẫn còn cắt cụt cứng ở 150 trang:** `gateways/document_extractor.py:19,100-105` vẫn đặt `MAX_PDF_PAGES_ANALYZED = 150` (`reader.pages[:150]`). Mọi trang từ 151 trở đi bị loại bỏ trước khi tạo `realm_chunks` lẫn phân tích AI.
- **[P1] Chưa có `outline` + Stratified Sampling:** `sample_document_text()` (`gateways/document_extractor.py:46-75`) chỉ cắt ghép cơ học 60% đầu / 20% giữa / 20% cuối (`MAX_AI_TEXT_CHARS = 48_000`; ngoài ra `llm_gateway.py:241` dùng `max(MAX_AI_TEXT_CHARS, ...)` vô hiệu hóa mức trần mặc định `DEFAULT_CLOUD_MAX_TEXT_CHARS = 36_000`).
- **[P1] `realm_nodes` chưa lưu `page_start..page_end` và `chapter_summary`:** `repositories/sqlite/schema.py:109-125` và `gateways/schemas.py:211-235` không có 3 cột này (chỉ dùng cột `quote`).

### 2.3 Bộ hậu kiểm trích dẫn (`verify_and_ground_citation`)
- **[P1] Chưa được cài đặt:** Không tồn tại `verify_and_ground_citation` hay 3 trạng thái `exact_chunk` / `rematched` / `general_knowledge`.
- **Rủi ro bịa số trang:** `extract_source_page()` (`gateways/quiz_quality_gate.py:224-259`) nhận bất kỳ `[Trang X]` nào AI tự viết trong `source_excerpt` mà không đối chiếu ngược với `realm_chunks`; tương tự `step["citation"]` và `followup["citation"]` trong Split AI Studio (`gateways/llm_gateway.py:503-516, 868-883`) được chấp nhận nguyên văn → AI có thể bịa `[Trang 999]` trên PDF 5 trang.

### 2.4 Split AI Studio 3 tầng & `Kiểm chứng độc lập`
- **ĐẠT:** Cả 3 nhánh `new_problem`, `add_example`, `explain_followup` và nút `Kiểm chứng độc lập` (`verify_solution` / `verify_solution_independently`) chạy ổn định cả Online lẫn Offline Fallback không crash (`services/tutor_service.py:165-540`, `gateways/local_fallback_gateway.py:724-1329, 1693-1786`).
- *Lỗi nhỏ:* Offline `verify_solution` (`local_fallback_gateway.py:1187-1209`) phụ thuộc `check_latex_balanced()`, nên báo oan `"error_found"` cho công thức hợp lệ chứa `\left\{ ... \right.`.

### 2.5 Kiểm thử thực nghiệm `normalize_math_text` & `safe_truncate_latex`
Đã chạy trực tiếp qua `.venv\Scripts\python.exe` trên các ca khó:
1. **`\left\{ ... \right.` — [P0 BUG]:** Input `$$\left\{ x \in \mathbb{R} \mid x > 0 \right.$$` → Output bị biến thành **`$$\left\{ x \in \mathbb{R} \mid x > 0 \right.}$$`** (dư 1 dấu `}` làm **vỡ KaTeX**). Nguyên nhân: `_fix_braces()` (`core/security.py:166-169`, lặp lại ở `quiz_quality_gate.py:68-78`) đếm nhầm `\{` đã escape là dấu `{` chưa đóng.
2. **Tiền tệ `$50` — [P0 BUG]:** `_CURRENCY_DOLLAR_RE` (`core/security.py:83`) chỉ bắt dạng `50$`, bỏ sót `$50`. Input `"Chi phí khóa học là $50 mỗi tháng."` bị dòng `152` thêm `$` ở cuối thành **`"Chi phí khóa học là $50 mỗi tháng.$"`** (biến cả câu tiếng Việt thành công thức toán); cặp `"$50 ... $100"` bị render sai thành khối toán.
3. **`\begin{cases} ... \\ ... \end{cases}` — [P1 BUG biên]:** Khi có dấu cách (`\\ -x`) thì **PASS**, nhưng nếu viết sát lệnh Whitelist như `\\\sin(x)` thì `_LATEX_DOUBLE_BS_RE` (`core/security.py:55-72,210`) rút gọn nhầm thành `\\sin(x)`, làm hỏng dấu xuống dòng `\\`.
4. **Tiếng Việt trong `\text{...}` — PASS:** Xử lý đúng cả dạng sạch lẫn dạng bị `\t` (`\x09ext{...}`).
5. **`safe_truncate_latex` (`gateways/schemas.py:14-31`) — [P1 BUG]:** Không xử lý `\(...\)` / `\[...\]`; không bỏ qua `\$` trước khi đếm `$`; cắt nhầm tại `$50`; và điều kiện `if pos > 0:` (`:23,29`) bỏ qua công thức mở đầu ở vị trí `0`, trả về LaTeX cụt (`$$f(x) = \begin{cas`).

---

## 3. Giao diện (UI/UX), Hiển thị & Sẵn sàng Offline 100% — **8.2 / 10**

### 3.1 Hệ thiết kế `Sunlit Ceramic & Liquid Glass` & Tương phản WCAG AA
- **Đồng nhất thiết kế:** **0 class tím-neon cũ sót lại** trên toàn bộ 22 template và `input.css`.
- **Tương phản chính & KaTeX:** Rất tốt — chữ chính (`#1F1A17` trên `#F6F1E9`/`#FCF9F4` đạt **15.3–16.4:1**), sân đấu Boss tối (`.boss-stage-espresso` `#1E1916` với `#FAF6F0`/`#F0C28A`/`#E86A4A` đạt **5.47–16.18:1**), và công thức KaTeX (>15:1 ở cả nền sáng & tối) đều **PASS WCAG AA**.
- **Lỗi CSS & Tương phản phụ cần lưu ý:**
  - **[P1 — Mất viền Boss trên theme sáng]:** `input.css:662-673` ghi đè `.border-white/10` và `.border-white/15` thành màu tối `rgba(31,26,23,0.09–0.13)` khi `body:not([data-theme="void"])`, khiến viền các hộp trong `.boss-stage-espresso` (`templates/boss.html:41,59,65,71,84,93`, `boss_phase2.html:155-167`, `raid.html:30,65,66`) bị tàng hình.
  - **[P1 — Class Tailwind v3 không hợp lệ]:** Hơn 100 vị trí dùng opacity `/12` (`bg-coral/12`, `bg-mint/12`, `border-espresso/12`... — không nằm trong thang mặc định của Tailwind v3 và không được sinh trong `tailwind.min.css`), cùng `sm:p-4.5` (`templates/dashboard.html:236`) và `backdrop-blur-xs` (`templates/gauss.html:26`).
  - **[P1 — Tương phản nhãn nhỏ <18px]:** `text-mint` (`#2EAE7D`, 2.68:1), `text-coral` (`#E86A4A`, 3.03:1), `text-terracotta` (`#D95D39`, 3.59:1) trên nền ceramic/sand và `#FFFDF9` trên `bg-mint` (2.77:1, `boss.html:77`) dưới mức WCAG AA 4.5:1 cho chữ nhỏ.

### 3.2 Sẵn sàng Offline 100% — **ĐẠT (cần rebuild CSS)**
- **0 link CDN ngoài** trong toàn bộ HTML/CSS/JS runtime.
- **100% tài nguyên `/static/...` tồn tại thật trên đĩa:** `static/css/tailwind.min.css` (71 KB), `static/js/purify.min.js`, bộ KaTeX + đủ **60/60** font trong `static/katex/fonts/`, và đủ **5/5** font WOFF2 trong `static/fonts/` (`Philosopher-Bold`, `BeVietnamPro-Regular/SemiBold/Bold`, `JetBrainsMono-Bold`).
- **[P1 — Build CSS cũ hơn template]:** `static/css/tailwind.min.css` (`2026-12-06 14:28:18`) cũ hơn `templates/dashboard.html` (`2026-12-06 18:57:48`) gần 4,5 giờ → class `max-w-[30px]` ở `templates/dashboard.html:247` chưa có trong bản build CSS hiện tại.

### 3.3 An toàn Frontend & Responsive (1280×720 / Mobile)
- **XSS — ĐẠT TUYỆT ĐỐI:** 0 chỗ dùng `|safe`, `outerHTML`, `insertAdjacentHTML`, `document.write`; `renderStudyContent()` (`templates/base.html:74-90`) đi qua `escapeHtmlSafe` + `DOMPurify.sanitize` với whitelist thẻ chặt.
- **`safeApiFetch()` — TỐT NHƯNG THIẾU TIMEOUT:** 43/43 lệnh gọi API đều đi qua `safeApiFetch()` (`templates/base.html:100-142`) có `try/catch` và kiểm tra `r.ok` (0 lệnh `fetch()` trần bỏ qua wrapper). Tuy nhiên **[P1] hoàn toàn chưa có `AbortController` timeout** — các request AI/upload chậm có thể treo giao diện vô hạn.
- **Responsive 1280×720 & Mobile:** Công thức KaTeX dài đã bọc `overflow-x-auto` rất tốt (`input.css:415-425`, `.rich-math-text`). Tuy nhiên **[P1] Split Studio trên laptop 1280×720** (`templates/gauss.html:30,106`) đặt `lg:min-h-[600px]` cộng padding layout (`base.html:153` `pt-24 pb-10` + `gauss.html:19` `py-3.5`) lên tới **764px** > 720px, đẩy thanh nhập chat xuống dưới màn hình (phải cuộn trang ngoài).

---

## 4. Bảo mật, Dữ liệu & Hiệu năng SQLite — **7.2 / 10**

### 4.1 Bảo mật
- **Chống IDOR — ĐẠT:** Toàn bộ endpoint hiện có — bao gồm toàn bộ nhóm `/api/gauss/*` (`routers/study.py:133-361`, `services/tutor_service.py:194-196,301-313`, `gauss_studio_repo.py`) và quiz/boss/flashcard/calendar/shop/settings — đều kiểm tra chặt `account_id` từ cookie ký số HMAC-SHA256. *(Lưu ý: `/api/realms/{id}/chunks/{cid}` và `/api/realms/{id}/nodes/{nid}/summary` chưa tồn tại trong nhánh này.)*
- **[P0 — Vỡ CSRF khi demo qua HTTPS Reverse Proxy / Cloudflare Tunnel]:**
  - **Vị trí:** `main.py:78-104` và `main.py:130`.
  - **Nguyên nhân gốc:** `csrf_origin_guard` chỉ so `urlparse(origin or referer).netloc != request.headers.get("host", "")`, không đọc `X-Forwarded-Host` / `X-Forwarded-Proto` và chưa bật `ProxyHeadersMiddleware` / `--proxy-headers`.
  - **Tái hiện (đã probe live):** `POST /api/settings/theme` với `Host: 127.0.0.1:8000`, `Origin: https://studyboss.trycloudflare.com`, `X-Forwarded-Host: studyboss.trycloudflare.com`, `X-Forwarded-Proto: https` → **HTTP `403 Forbidden`**. Ngoài ra, rate limiter (`routers/auth.py:28,60`) đọc `request.client.host` nên gom mọi người dùng sau tunnel thành chung 1 IP `127.0.0.1`.
- **[P1 — Lộ đáp án Boss Phase 2 & Bypass Shop Theme]:**
  - `routers/pages.py:127-152` + `templates/boss_phase2.html:194-213` in trực tiếp `pickLeft({{ pair.id }})` và `pickRight({{ pair.id }})` khớp `SERVER_PHASE2_PAIRS = {0:0, 1:1, 2:2, 3:3}` (`combat_repo.py:9`) → mở DevTools thấy ngay cặp đáp án.
  - `POST /api/settings/theme` cho phép đổi sang `sunset`/`emerald`/`void` mà không kiểm tra `inventory_json` (đã probe live `200 OK` trên `guest`).
- **Cookie & Bí mật:** `HttpOnly`, `SameSite=Lax`, `secure=HTTPS_ONLY` (mặc định `0`), PBKDF2-SHA256 200k vòng; `api_logout` (`routers/auth.py:43`) thiếu thuộc tính khớp khi `delete_cookie`. **0 rò rỉ API key** trong code/log/git.

### 4.2 SQLite & Hiệu năng
- **Migration:** Có `run_safe_migrations()` + `ensure_gauss_studio_schema()` (`schema.py:288-336`, `gauss_studio_repo.py:36-82`) tương thích ngược tốt trong cùng `SCHEMA_VERSION`. Tuy nhiên **[P1]** nếu đổi `SCHEMA_VERSION`, `schema.py:361-371` chạy `DDL_SCRIPT` `DROP TABLE` 18 bảng (mất sạch dữ liệu) và còn quên drop `gauss_topics`/`gauss_conversations`.
- **WAL & Pragmas:** Có `journal_mode=WAL`, `busy_timeout=30000`, `foreign_keys=ON`, `BEGIN IMMEDIATE` + `RLock`. **Thiếu** `PRAGMA synchronous=NORMAL` và `PRAGMA wal_checkpoint` khi tắt server.
- **Index & `EXPLAIN QUERY PLAN` thực tế trên `studyboss.db` (`mode=ro`):**
  - `chat_messages` đã có `idx_chat_acc_id` (`SEARCH chat_messages USING INDEX idx_chat_acc_id`).
  - **[P1 — Full Table Scan khi đăng nhập]:** `SELECT id FROM accounts WHERE LOWER(email) = ?` (`account_repo.py:17,39`) → **`SCAN accounts`** (không dùng được `UNIQUE(email)` phân biệt hoa/thường). Thiếu thêm index trên `activity_logs(account_id, event_type, meta_text)` và `boss_progress(account_id, realm_id)`.
- **`state_json` & `executemany()`:**
  - `gauss_conversations.state_json` (`gauss_studio_repo.py:335,377`, `tutor_service.py:508,530`) **không có giới hạn kích thước** khi append `examples`/`followups` vô hạn.
  - Upload sách dài (`study_repo.py:28-157`) chèn từng dòng `realm_chunks`, `questions`, `flashcards` bằng vòng lặp `cur.execute()` thay vì `executemany()`.
  - `render_screen()` (`dependencies.py:155`) vẫn gọi `get_full_state()` trên 18/22 trang HTML kể cả các trang nhẹ (`/shop`, `/quests`, `/calendar`).

---

## 5. Đóng gói Docker, Tính di động & Hồ sơ nộp Đồ án — **4.8 / 10**

- **Hạ tầng Docker & Khởi chạy 1 lệnh — THIẾU TRÊN NHÁNH CHÍNH (P0):**
  - `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `run_windows.bat`, `run_mac_linux.sh`: **KHÔNG TỒN TẠI** trong `C:\Users\hqlapsg\Downloads\studyboss-v3-final` (phần Docker hiện nằm rời ở worktree `dockerize_studyboss_production`, chưa hợp nhất về `polish/ai-and-ui`).
  - `main.py:130`: hardcode `host="127.0.0.1", port=8000` (không đọc `HOST`/`PORT` cho container) và chưa bật `--proxy-headers`.
- **`requirements.txt` & `.env.example`:** `requirements.txt` (7 gói) sạch hoàn toàn, **0 gói chỉ có trên Windows** (nhưng thiếu `httpx`/`pytest` để thầy chạy test và chưa pin `==`). `.env.example` sạch nhưng thiếu `SESSION_SECRET`, `HTTPS_ONLY`, `STRICT_CSRF_HEADER`, `STUDYBOSS_DB_PATH`.
- **Rác repo & `.gitignore`:**
  - `.gitignore` đã chặn `.env`, `*.db*`, `.venv/`, `__pycache__/`, `tailwindcss*.exe`, nhưng **thiếu `.pytest_cache/`**.
  - **5 file nháp/kế hoạch nội bộ vẫn đang được track trong Git** nên sẽ lọt vào file zip nộp bài nếu không dọn: `OPTIMIZATION_PLAN.md`, `QUIZ_AI_UPGRADE_PLAN.md`, `REBUILD_PLAN.md`, `REVIEW_REPORT.md`, `UI_TEXT_AUDIT.md`.
- **Tài liệu đồ án (`README.md`, `eval.csv`, `CHANGELOG.md`):**
  - `eval.csv`: **Đạt tốt** — 20 kịch bản đánh giá định lượng (`EVAL-01`..`EVAL-20`, gồm 14 normal + 6 hard_trap, 20/20 PASS).
  - `README.md`: Bị **lỗi mã hóa ký tự (mojibake)** ở phần cuối (`## C?u hnh AI (.env)`), ghi sai số bảng SQLite (`13 bảng` thay vì thực tế `17 bảng`), chưa hướng dẫn `pytest` hay Docker 1 lệnh.
  - `CHANGELOG.md`: Chi tiết tới `v3.1.0`, nhưng chưa ghi nhận tính năng Split AI Studio 3 tầng mới nhất.

---

## 6. Tổng kết & Chuẩn bị Bảo vệ Đồ án

### 6.1 Bảng điểm tổng hợp & Phán quyết

| STT | Hạng mục kiểm định | Điểm (/10) | Tóm tắt bằng chứng |
|---:|---|:---:|---|
| 1 | Kiểm thử tự động, Logic nghiệp vụ & Độ bền API | **7.8** | 103/103 test PASS (0 warning); còn 2 lỗi HTTP 500 thật (`account/create` trắng, `boss/action` 0 boss), thiếu Citation Drawer. |
| 2 | Lõi AI, RAG, Chú thích nguồn & Công thức Toán | **6.5** | Đa gateway + `AQ.` + Split Studio 3 tầng hoạt động tốt; nhưng thiếu `parse_llm_json_safe`, `_fix_braces` làm vỡ `\left\{`, bỏ sót `$50`, còn cắt 150 trang & chưa có `verify_and_ground_citation`. |
| 3 | Giao diện (UI/UX), Hiển thị & Sẵn sàng Offline 100% | **8.2** | `Sunlit Ceramic` sạch 100%, 0 CDN, 100% font/asset local, 0 XSS, 43/43 qua `safeApiFetch`; cần thêm `AbortController` timeout, rebuild CSS và sửa lỗi `/12` + Boss border. |
| 4 | Bảo mật, Dữ liệu & Hiệu năng SQLite | **7.2** | 0 IDOR, 0 lộ key, WAL + `BEGIN IMMEDIATE` tốt; nhưng vỡ CSRF 403 sau Tunnel, lộ đáp án Boss Phase 2, `SCAN accounts`, thiếu `synchronous=NORMAL` & `executemany()`. |
| 5 | Đóng gói Docker, Tính di động & Hồ sơ nộp | **4.8** | Có `eval.csv` (20 mẫu), `.env.example`, `requirements.txt` sạch; nhưng thiếu toàn bộ Docker/Compose/script 1 lệnh trên nhánh chính, `README.md` lỗi font cuối file & còn 5 file nháp tracked trong git. |
| 6 | Độ hoàn thiện tổng thể & Sẵn sàng bảo vệ | **7.0** | Nền tảng kiến trúc & kiểm thử rất vững, chỉ cần vá gọn nhóm P0 và hợp nhất nhánh Docker/Indexing là sẵn sàng bảo vệ điểm cao. |
| | **ĐIỂM TRUNG BÌNH** | **6.92 / 10** | |

- **PHÁN QUYẾT SẴN SÀNG NỘP:** **`FIX P0 BEFORE SUBMIT`**

---

### 6.2 Ba bảng hành động theo mức độ ưu tiên

#### Bảng P0 — Bắt buộc sửa ngay trước khi nộp / demo
| ID | Vấn đề | Vị trí (`file:line`) | Tác động |
|---|---|---|---|
| **P0-1** | **HTTP 500** khi đăng ký với `full_name` toàn khoảng trắng (`"   "`) | `schemas/requests.py:33`, `repositories/sqlite/account_repo.py:28` | Crash server ngay khi test input biên |
| **P0-2** | **HTTP 500** khi `POST /api/boss/action` trên tài khoản 0 boss (+ fallback đánh nhầm boss khác khi sai `boss_id`) | `repositories/sqlite/combat_repo.py:225-231` | Crash 500 hoặc làm hỏng trạng thái boss khác |
| **P0-3** | **Vỡ CSRF (`403`) khi mở link Cloudflare Tunnel / HTTPS reverse proxy** (không đọc `X-Forwarded-Host`/`X-Forwarded-Proto`) | `main.py:78-104, 130` | Mọi thao tác POST bị chặn 403 khi thầy truy cập qua tunnel |
| **P0-4** | **`_fix_braces` phá hỏng `\left\{ ... \right.` thành `\right.}`** & regex tiền tệ bỏ sót **`$50`** (thêm `$` biến câu thành công thức) | `core/security.py:83,152,166-169`, `gateways/quiz_quality_gate.py:68-78` | Công thức hệ phương trình / tập hợp và văn bản chứa `$50` bị vỡ hiển thị KaTeX |
| **P0-5** | **Thiếu `parse_llm_json_safe`** — LLM trả single-backslash `\sin`, `\sqrt`, `\alpha` văng `JSONDecodeError`; `\ne` hỏng thành newline | `gateways/gemini_gateway.py:246`, `gateways/openai_compatible.py:110`, `core/security.py:77` | Rớt lượt gọi AI online oan về Offline Fallback hoặc hỏng công thức `\ne` |
| **P0-6** | **Thiếu Docker / Compose / script chạy 1 lệnh** trên nhánh chính `polish/ai-and-ui` + `main.py:130` hardcode `127.0.0.1` | Thư mục gốc, `main.py:130` | Không chạy được 1 lệnh trên máy giảng viên (cần merge nhánh `dockerize_studyboss_production`) |

#### Bảng P1 — Nên sửa nếu còn thời gian
| ID | Vấn đề | Vị trí (`file:line`) | Tác động |
|---|---|---|---|
| **P1-1** | Thêm `AbortController` timeout vào `safeApiFetch()` & rebuild `static/css/tailwind.min.css` (mới hơn `dashboard.html:247`) | `templates/base.html:100-142`, `static/css/tailwind.min.css` | Tránh treo UI khi AI/upload chậm và nạp đủ class CSS mới |
| **P1-2** | Hợp nhất full-document indexing (bỏ trần 150 trang) + `verify_and_ground_citation` + Citation Drawer | `gateways/document_extractor.py:19`, `gateways/quiz_quality_gate.py:224-259`, `templates/gauss.html:1726` | Ngăn AI bịa `[Trang 999]`, không cắt sách >150 trang và bấm xem được trang gốc |
| **P1-3** | Vá lộ đáp án Boss Phase 2 trong HTML, check ownership ở `/api/settings/theme`, gắn `upload_rate_limiter` cho `/api/upload-pdf` | `templates/boss_phase2.html:194-213`, `routers/study.py:42`, `dependencies.py:73` | Bịt kín gian lận DevTools và giới hạn tải file đúng 6 req/phút |
| **P1-4** | Ghi log trong 6 khối `except Exception` của `tutor_service.py`, sửa lỗi off-by-one retry ở `openai_compatible.py:140`, thêm retry `500/502/504` cho Gemini | `services/tutor_service.py:70-383`, `gateways/openai_compatible.py:140`, `gateways/gemini_gateway.py:273` | Dễ debug và tăng độ bền khi gọi Cloud AI |
| **P1-5** | Tối ưu SQLite: thêm index `accounts(email COLLATE NOCASE)` & `activity_logs(account_id, event_type, meta_text)`, bật `synchronous=NORMAL` + `wal_checkpoint`, dùng `executemany()`, giới hạn `state_json` | `repositories/sqlite/schema.py`, `study_repo.py:28-157`, `gauss_studio_repo.py:335` | Loại bỏ `SCAN accounts`, tăng tốc upload sách dài và tránh phình JSON |
| **P1-6** | Sửa lỗi CSS: viền Boss tối bị ẩn (`input.css:662-673`), thay `/12` bằng `/15` hoặc arbitrary `/[0.12]`, chỉnh `lg:min-h-[600px]` cho màn 1280×720; sửa mojibake `README.md` và dọn 5 file `*_PLAN.md`/`REVIEW_REPORT.md` trước khi nén nộp | `input.css`, `templates/gauss.html:30`, `README.md` | Giao diện sắc nét trên máy chiếu 720p và hồ sơ nộp sạch chuyên nghiệp |

#### Bảng P2 — Đưa vào mục "Hướng phát triển tương lai" trong báo cáo
| ID | Hạng mục | Gợi ý trình bày |
|---|---|---|
| **P2-1** | Chuyển `SimpleRateLimiter` sang Redis | Hiện chạy in-memory (`core/rate_limit.py:9-47`) phù hợp 1 worker; chuyển sang Redis khi triển khai đa worker/Kubernetes. |
| **P2-2** | Hybrid RAG (BM25 + Vector Embeddings) & OCR cho PDF scan | Mở rộng từ `realm_chunks` BM25 sang tìm kiếm ngữ nghĩa đa ngôn ngữ và hỗ trợ giáo trình PDF ảnh scan. |
| **P2-3** | Nâng cấp hệ thống Migration bằng Alembic | Thay thế cơ chế kiểm tra `SCHEMA_VERSION` thủ công (`schema.py:361`) bằng chuỗi migration có rollback tự động. |

---

### 6.3 Checklist 5 phút tự test tay trước giờ bảo vệ (tránh lỗi "quê" trên máy chiếu)

1. **Phút 1 — Test Offline 100%:** Ngắt Wi-Fi, mở `http://127.0.0.1:8000/dashboard`, nhấn `Ctrl+Shift+R`, kiểm tra DevTools → **Network**: xác nhận **0 request đỏ**, đủ font tiếng Việt, KaTeX và nút bấm sắc nét.
2. **Phút 2 — Test màn hình máy chiếu 1280×720:** Chuyển cửa sổ/DevTools về `1280×720`, mở `/gauss` (Split AI Studio 3 tầng), `/quiz`, `/boss`: kiểm tra khung chat thông minh ở đáy có nhìn thấy ngay mà không bị khuất, công thức toán dài có thanh cuộn ngang gọn không.
3. **Phút 3 — Test 3 nhánh Split Studio + Kiểm chứng độc lập (cả Online & Offline):** Tạo 1 bài toán mới (`new_problem`) → bấm thêm ví dụ (`add_example`) → hỏi giải thích 1 bước (`explain_followup`) → bấm `Kiểm chứng độc lập`; thử công thức có hệ phương trình `\begin{cases}` và `\left\{ ... \right.`.
4. **Phút 4 — Test Bảo mật & Input biên:** Mở `/quiz` nhấn `Ctrl+U` tìm `"correct":` (phải không có); thử đăng ký tên `"   "` và đổi mật khẩu sai để chắc chắn không văng HTTP 500; thử upload 1 file PDF thật và kiểm tra tạo Quiz/Flashcard thành công.
5. **Phút 5 — Test Link Tunnel / Docker (nếu demo qua mạng):** Nếu dự định cho giảng viên mở app qua Cloudflare Tunnel (`https://...trycloudflare.com`), thử đăng nhập và nộp 1 câu Quiz trên chính link tunnel đó để đảm bảo không dính `403 CSRF Guard`.

---

### 6.4 Top 5 câu hỏi phản biện khó nhất từ giảng viên & gợi ý trả lời (bám sát code thật)

1. **Câu hỏi 1 (Kiến trúc AI & Chống phụ thuộc nhà cung cấp):** *"Nếu Google Gemini hết quota (429), mất mạng, hoặc nhà trường muốn chạy mô hình nội bộ không gửi tài liệu ra ngoài thì kiến trúc của em xử lý thế nào?"*
   - **Gợi ý trả lời:** Chỉ rõ tầng trừu tượng `LLMGateway` (`gateways/llm_gateway.py`) với 4 triển khai độc lập: `GeminiGateway`, `OpenAICompatibleGateway`, `OllamaGateway` (chạy cục bộ 100% nội bộ) và `LocalFallbackGateway` (`RuleBasedAIGateway`). Khi Cloud AI gặp 429/5xx/mất mạng, hệ thống tự hạ cấp mượt sang Offline NLP kèm thông báo nguồn AI minh bạch mà không sập luồng học.

2. **Câu hỏi 2 (Độ chính xác AI & Ảo giác):** *"Làm sao em đảm bảo câu hỏi Quiz hay lời giải của gia sư Gauss bám sát giáo trình sinh viên tải lên chứ không bịa kiến thức?"*
   - **Gợi ý trả lời:** Trình bày 2 lớp kiểm soát hiện có: (1) Khi upload, tài liệu được tách thành `realm_chunks` theo từng trang (`chunk_document_by_pages`) và truy xuất bằng BM25 làm ngữ cảnh RAG cho gia sư (`services/tutor_service.py`), kết hợp nút **Kiểm chứng độc lập** (`/api/gauss/verify-solution`) chấm chéo lời giải; (2) Quiz đi qua `gateways/quiz_quality_gate.py` kiểm tra chất lượng, cấm đáp án kiểu "Tất cả đều đúng", và đã đánh giá định lượng 20 kịch bản trong `eval.csv` (gồm 6 bẫy khó). *(Lưu ý: nhấn mạnh bước hoàn thiện `verify_and_ground_citation` để đối chiếu số trang tự động.)*

3. **Câu hỏi 3 (Chống gian lận & Bảo mật web):** *"Em thiết kế chống gian lận điểm số, chống IDOR giữa các sinh viên và chống XSS khi AI sinh HTML/LaTeX như thế nào?"*
   - **Gợi ý trả lời:** (1) Chống gian lận bằng `StrictRequest(extra="forbid")` (`main.py:111`) chặn trường `gold`/`xp`/`damage` từ client, `include_answers=False` cắt đáp án trước khi render HTML, và chấm điểm hoàn toàn phía server (`verify_question_sql`); (2) Chống IDOR bằng cách trích `account_id` từ cookie ký số HMAC-SHA256 và lọc `WHERE account_id = ?` trên mọi bảng kể cả cây 3 tầng `gauss_topics`/`gauss_conversations` (đã có test IDOR tự động trong `tests/test_gauss_three_tier_tree.py`); (3) Chống XSS bằng 0 `|safe` và `renderStudyContent()` đi qua `DOMPurify.sanitize` với whitelist thẻ tối thiểu (`templates/base.html:74-90`).

4. **Câu hỏi 4 (SQLite & Đồng thời):** *"Tại sao chọn SQLite cho hệ thống web đa người dùng? Nếu cả lớp nộp bài Quiz cùng lúc có bị khóa database (`database is locked`) không?"*
   - **Gợi ý trả lời:** SQLite giúp ứng dụng chạy 100% Offline, không cần cài server DB rời, rất phù hợp sinh viên tự học. Để chống xung đột ghi đồng thời, `repositories/sqlite/connection.py` bật `PRAGMA journal_mode=WAL`, `busy_timeout=30000`, và bọc mọi giao dịch ghi bằng `BEGIN IMMEDIATE` + `threading.RLock()` — đã kiểm chứng bằng bài test đồng thời #19 trong `test_smoke.py` với 4 luồng ghi song song thành công không mất dữ liệu.

5. **Câu hỏi 5 (Kiểm thử & Độ tin cậy phần mềm):** *"Em làm sao kiểm chứng các chỉnh sửa AI/UI không làm hỏng tính năng cũ trước khi nộp?"*
   - **Gợi ý trả lời:** Hệ thống có bộ kiểm thử tự động gồm **103 test case** (20 kịch bản tích hợp bảo mật/smoke trong `test_smoke.py` + 83 unit/contract/UI test trong `tests/`, chạy cô lập hoàn toàn khỏi `.env` và DB thật qua `conftest.py` và `STUDYBOSS_DB_PATH`), phủ từ kiến trúc sạch (0 raw SQL ngoài `repositories/`), chống IDOR, kiểm tra 22 trang GET không lỗi 404/CDN/None, đến chuẩn hóa công thức LaTeX và 3 nhánh Split AI Studio.
