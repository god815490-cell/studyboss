# Báo cáo Kiểm định Chỉ đọc (Read-Only Code & UX Audit) — StudyBoss 3.1

> **Phạm vi & Nguyên tắc kiểm định**
> - **Chế độ:** Chỉ đọc 100% (Read-Only). Không chỉnh sửa, xóa hay refactor bất kỳ file mã nguồn, HTML, CSS hay cơ sở dữ liệu nào (`studyboss.db` nguyên vẹn `405,504` bytes).
> - **Trạng thái công cụ yêu cầu:** Đã kiểm tra hệ thống skill/plugin cục bộ (`~/.gemini`); hai gói `karpathy-guidelines` và `Graphify` **không có mặt** trong môi trường hiện tại. Đợt kiểm định áp dụng trực tiếp chuẩn kỷ luật kỹ thuật thực nghiệm (chỉ báo cáo bằng chứng xác thực theo tệp, số dòng và kịch bản tái hiện cụ thể).
> - **Môi trường kiểm thử:** Windows · Python `3.14.6` (`.venv`) · `pytest 9.2.0` · SQLite WAL mode.

---

## Bảng Tổng hợp Điểm số (Thang 10)

| # | Hạng mục kiểm định | Điểm | Đánh giá tóm tắt |
|---|---|---:|---|
| 1 | **Kiểm thử & Tĩnh (Static Checks)** | **8.2 / 10** | 103/103 test PASS (0 fail, 0 warning), bảo mật nền tảng tốt (CSRF, HMAC, PBKDF2, timeout HTTP đầy đủ), nhưng còn lỗi crash 500 biên (`full_name="   "`, `boss_row=None`), fallback ghi đè nhầm `realm_id`, một số `except Exception` nuốt lỗi không log và `upload_rate_limiter` bỏ quên. |
| 2 | **Độ bền AI, RAG & LaTeX** | **7.2 / 10** | Kiến trúc `UnifiedLLMGateway` 3 tầng và Quality Gate bài bản, nhưng còn các edge-case làm vỡ `json.loads` khi LLM trả single-backslash LaTeX, lệch chỉ số `correct` khi khử đáp án trùng, lỗi regex `normalize_math_text` với `\\` & `\{` & `$50`, và mất RAG ở 2 nhánh quan trọng. |
| 3 | **Offline Readiness & Giao diện** | **9.2 / 10** | Xuất sắc: 0 link CDN trong HTML/CSS, 10/10 file `/static/` & 60/60 font KaTeX đầy đủ, 0 class tím-neon sót lại, 44/44 `safeApiFetch()` có `try/catch` + check `.ok`, 0 `innerHTML` chưa sanitize. Chỉ còn CSP whitelist CDN cũ, thiếu `AbortController` timeout và thiếu font-weight 400 cho `JetBrains Mono`. |
| 4 | **Hiệu năng & Schema SQLite** | **7.6 / 10** | `/api/gauss/tree` không bị N+1 (3 query phẳng, bỏ `state_json`), WAL + `BEGIN IMMEDIATE` ổn định. Cần bổ sung 5 index còn thiếu (xác minh qua `EXPLAIN QUERY PLAN`), giới hạn phình `state_json`, bỏ trùng lặp payload 3x, chuyển `synchronous=NORMAL` và giảm số lần mở kết nối lặp. |
| 5 | **Mức độ sẵn sàng Demo & Khả năng nâng cấp** | **8.4 / 10** | Tổng thể kiến trúc phân lớp rõ ràng, dễ bảo trì; xử lý xong nhóm **P0 (8 mục)** là sẵn sàng bảo vệ/demo ở mức production-grade. |
| | **Điểm trung bình tổng thể** | **8.1 / 10** | **Tốt — Nền tảng vững, cần vá các edge-case P0 trước khi demo trực tiếp.** |

---

## 1. Kiểm thử & Tĩnh (Static Checks) — **8.2 / 10**

### 1.1 Kết quả chạy bộ kiểm thử tự động
Cả hai bộ kiểm thử chạy trong DB tạm cô lập (`STUDYBOSS_DB_PATH`), không chạm tới `studyboss.db` thật:

| Lệnh chạy | Tổng test | Pass | Fail | Warning | Thời gian |
|---|---:|---:|---:|---:|---:|
| `.venv\Scripts\python.exe test_smoke.py` | 20 | **20** | 0 | 0 | ~3.0s |
| `.venv\Scripts\python.exe -m pytest -v` | 83 | **83** | 0 | 0 | 51.57s |
| **Tổng cộng** | **103** | **103** | **0** | **0** | **~54.6s** |

### 1.2 Quét lỗi tĩnh Python, Bảo mật, IDOR & HTTP Timeout

- **HTTP Call Timeout (ĐẠT 100%):**
  - `gateways/gemini_gateway.py:207`: `urllib.request.urlopen(req, timeout=request_timeout)` (mặc định 35s).
  - `gateways/openai_compatible.py:97`: `urllib.request.urlopen(req, timeout=request_timeout)` (mặc định 35s).
  - `gateways/ollama_gateway.py:54-55, 62, 128`: `HTTPConnection/HTTPSConnection(..., timeout=timeout)` (probe `0.5s`, chat mặc định `45s`).
  - `setup_offline.py:33, 47`: `timeout=30` và `timeout=45`.
- **Bare `except:` (ĐẠT):** Không có `except:` trần nào trong toàn bộ dự án.
- **`except Exception:` nuốt lỗi không ghi log (CẦN CẢI THIỆN):**
  - `services/tutor_service.py:104, 145, 178, 372`: Bắt `except Exception:` rồi âm thầm nhảy sang `_offline_fallback` mà **không gọi `logger.warning(...)` và không gắn `ai_warning`**, khiến lỗi runtime ở gateway bị che giấu hoàn toàn.
  - `services/tutor_service.py:70, 75`: Nuốt ngoại lệ DB trong `_load_realm_context_safe` thành `{}` không log.
  - `repositories/sqlite/gauss_tree_queries.py:126`: `_safe_parse_state()` trả `{}` im lặng nếu `state_json` bị hỏng JSON (nguy cơ mất dữ liệu không biết).
  - `repositories/sqlite/analytics.py:132`: `except Exception: pass` khi parse `log_date`.
  - `repositories/sqlite/schema.py:366`: `except Exception: needs_rebuild = True` — nếu lỗi tạm thời kiểu `OperationalError: database is locked`, **nhánh này có thể kích hoạt `DDL_SCRIPT` xóa sạch toàn bộ dữ liệu DB thật** (rất đáng lưu ý, chỉ nên bắt `sqlite3.OperationalError` khi thiếu bảng `app_meta`!).
- **Biến / Import chưa sử dụng (Dead code thực sự, loại trừ re-export facade ở `main.py`, `ai_engine.py`, `database.py`):**
  - `dependencies.py:73`: `upload_rate_limiter = SimpleRateLimiter(max_requests=6, window_seconds=60)` **chưa từng được dùng**; `/api/upload-pdf` (`routers/study.py:42`) dùng nhầm `ai_rate_limiter` (15 lần/phút thay vì 6 lần/phút).
  - `gateways/local_fallback_gateway.py:276`: biến local `idf_map` trong `analyze_document()` tính xong không sử dụng.
  - `gateways/quiz_quality_gate.py:16`: import thừa `sanitize_latex`.
  - `repositories/sqlite/combat_repo.py:4`: import thừa `secrets`.
  - `repositories/sqlite/gauss_studio_repo.py:7`: import thừa `List`.
  - `repositories/sqlite/schema.py:9`: import thừa `Callable`, `Optional`.
  - `services/gameplay_service.py:6-7`: import thừa `SERVER_PHASE2_PAIRS`, `SERVER_MINE_PROBLEMS`.
  - `setup_offline.py:6`: import thừa `os`.
  - `gateways/schemas.py:679`: nhánh 3 ngôi thừa `len(steps_out) + 1 if step_no <= 0 else len(steps_out) + 1` khiến khối parse `step_no` ở dòng 662-666 thành dead code.
- **Kiểm tra IDOR, Xác thực & Edge-case gây HTTP 500:**
  - **Tốt:** Tất cả endpoint `gauss_topics`, `gauss_conversations`, `realms`, `questions`, `flashcards`, `schedule_events`, `boss_progress` đều ràng buộc `account_id = ?` ở tầng SQL. Không phát hiện lỗ hổng đọc/ghi chéo tài khoản (cross-account IDOR).
  - **Lỗi logic ownership fallback nguy hiểm tại `repositories/sqlite/study_repo.py:172-181` (`/api/ai/regenerate-realm`):** Nếu client gửi `realm_id` không tồn tại hoặc thuộc tài khoản khác, hàm không trả `404` mà âm thầm fallback sang `ORDER BY created_at DESC LIMIT 1` rồi **ghi đè toàn bộ Quiz/Flashcard/Boss của giáo trình gần nhất của user**. Tương tự ở `repositories/sqlite/tutor_queries.py:53-62` (gửi `realm_id` sai vẫn âm thầm nạp ngữ cảnh môn gần nhất thay vì từ chối hoặc trả rỗng).
  - **Lỗi crash HTTP 500 khi input toàn khoảng trắng (`repositories/sqlite/account_repo.py:28`):** `AccountCreateRequest.full_name` chỉ có `min_length=1` (`schemas/requests.py:33`), sau khi `auth_service.py:52` gọi `.strip()`, chuỗi `"   "` thành `""` -> `full_name.split()[-1]` văng `IndexError` (HTTP 500). Tương tự `calendar_add_tx` (`account_repo.py:99`) cho phép chèn `title=""`.
  - **Lỗi crash HTTP 500 khi tài khoản không còn Boss (`repositories/sqlite/combat_repo.py:229-231`):** Nếu `boss_row` là `None`, `dict(boss_row)` văng `TypeError`. Ngoài ra nếu truyền `boss_id` sai, hệ thống âm thầm đánh Boss đầu tiên thay vì báo `404`.
  - **Thiếu bảo vệ anti-farm ở `/api/arena/duel` (`routers/gameplay.py:64-69`, `repositories/sqlite/combat_repo.py:338-370`):** Không có rate limit và `match_id` do client tự sinh. Kẻ gian có thể gửi hàng loạt `match_id` ngẫu nhiên và cố tình trả lời sai để tự cộng `+40 XP / +25 vàng` liên tục và buff `+120 XP / +80 vàng` cho tài khoản đối thủ.

---

## 2. Độ bền AI, RAG & LaTeX — **7.2 / 10**

Mọi edge-case dưới đây đều đã được **kiểm chứng thực nghiệm trực tiếp** trên codebase hiện tại:

### 2.1 Rủi ro vỡ JSON trong `LLMGateway`
1. **Single-backslash LaTeX làm `json.loads()` sập TRƯỚC khi `normalize_math_text` chạy:**
   - Vị trí: `gateways/gemini_gateway.py:246`, `gateways/openai_compatible.py:110`, `gateways/ollama_gateway.py:152`.
   - Bằng chứng thực nghiệm: `json.loads(r'{"text": "Đạo hàm $\sin(x)$"}')` -> **`JSONDecodeError: Invalid \escape`**.
   - Nguyên nhân: `normalize_math_text` chỉ cứu được `\f`, `\t`, `\b`, `\r`, `\n` vì đây là control escape hợp lệ trong JSON. Còn mọi lệnh LaTeX bắt đầu bằng chữ khác (`\sin`, `\cos`, `\sqrt`, `\lim`, `\alpha`, `\pi`, `\infty`, `\left`, `\sum`, `\int`, `\cdot`, `\mathbb`, `\{`, `\(`, `\[`) nếu LLM quên gõ 2 dấu `\\` sẽ **làm văng `JSONDecodeError` ngay tại bước parse** và ép rơi về Offline Fallback một cách oan uổng.
2. **Trích xuất JSON chưa nhất quán giữa 3 provider:**
   - `gateways/gemini_gateway.py:243-246`: Chỉ strip `^```json` ở đầu/cuối; nếu Gemini có lời dẫn trước khối code fence sẽ lỗi parse (chưa có fallback tìm khối `{...}` cân bằng).
   - `gateways/openai_compatible.py:112`: Dùng regex tham lam `re.search(r"\{.*\}", content, re.S)` — nếu có dấu `}` nằm trong văn bản sau JSON sẽ bắt sai phạm vi.
   - `gateways/openai_compatible.py:124-143`: Nếu lần 1 `use_json_mode=True` bị HTTP 400 (`attempt` tăng lên 1), sau đó lần 2 gặp HTTP 429 (`attempt` tăng lên 2), điều kiện `if attempt < 2:` thành `False` -> **mất hoàn toàn cơ hội retry 429**.
   - `gateways/ollama_gateway.py:143-152`: Không bắt `json.JSONDecodeError`, `TimeoutError`, `OSError` để bọc thành `LLMGatewayError` (khiến log & thông báo lỗi mất đồng nhất).
3. **Bẫy Validation & Lệch đáp án đúng trong `gateways/schemas.py`:**
   - **Lệch chỉ số `correct` nghiêm trọng (`gateways/schemas.py:95-115`):** `QuizQuestion.normalize_options` khử trùng lặp và chèn đệm `"Phương án khác 1"` nhưng không ánh xạ lại `correct`. Thực nghiệm: `QuizQuestion(options=['A', 'a', 'B', 'C'], correct=3)` biến thành `options=['A', 'B', 'C', 'Phương án khác 1']` với `correct=3` -> **đáp án đúng bị trỏ nhầm vào `"Phương án khác 1"`** (vốn còn vi phạm chính `BANNED_OPTION_RE` ở `quiz_quality_gate.py:20`!).
   - **Hủy toàn bộ output online chỉ vì 1 câu trùng (`gateways/schemas.py:349-358`):** `AIAnalysisResult.reject_duplicate_learning_content` văng `ValueError` khi có 2 câu hỏi/flashcard trùng nhau -> vứt bỏ toàn bộ kết quả LLM và rơi về Offline NLP thay vì khử trùng giữ lại các câu hợp lệ.
   - **Chờ lãng phí khi 1 nhánh song song lỗi (`gateways/llm_gateway.py:344-348`):** Trong `ThreadPoolExecutor(max_workers=2)`, nếu `fut_rpg.result()` lỗi sớm, block `with` vẫn chặn đợi `fut_quiz` hoàn tất (có thể tới 35s) mới rơi về fallback.

### 2.2 Edge-case mất ngữ cảnh RAG & điều hướng sai trong `handle_smart_turn`
1. **Mất 100% ngữ cảnh PDF khi LLM tự điều hướng sang môn đã upload (`services/tutor_service.py:315-475`):**
   - Khi user hỏi ở chế độ `Tự do` (`topic_id=None`, `realm_id=""`) một câu hỏi về môn PDF đã tải lên (VD: Giải tích 1), `rag_realm_id` ban đầu là `""` -> `_load_realm_context_safe` trả `ctx = {}` (0 chunk RAG).
   - Sau đó LLM trả `suggested_subject = "Giải tích 1"`, `handle_smart_turn` khớp `matched_realm` (dòng 424-433), gán bài vào môn Giải tích 1 và lưu **`"has_rag": True`** (dòng 470) — dù câu trả lời lượt 1 **không hề đọc một chunk PDF nào**!
2. **Câu hỏi toán ngắn làm BM25 trả rỗng & bị nhận nhầm là câu hỏi nối tiếp (`gateways/rag_retriever.py:101-109, 247-271`):**
   - `tokenize_bilingual` loại mọi token có `len < 2` và loại stopwords (`"tính"`, `"giải"`, ...).
   - Thực nghiệm với `q = "Tính $x^2 - 4 = 0$"`:
     - `tokenize_bilingual(q)` -> **`[]`** -> `retrieve_top_chunks()` lập tức trả **`[]`** (mất sạch RAG ngay cả khi PDF có đúng bài tập đó).
     - `is_followup_question(q)` (dòng 268: `len(words) <= 5 and len(meaningful) == 0`) -> **`True`**! Trong `ask_tutor`, `expand_followup_query` sẽ trộn chủ đề cũ không liên quan vào bài toán mới.
3. **Offline intent classifier nhốt câu hỏi lý thuyết mới vào bài cũ (`gateways/local_fallback_gateway.py:1708`):**
   - Thực nghiệm: `classify_smart_turn_intent("Giải thích cơ chế Backpropagation trong mạng neural", has_active_conversation=True)` -> **`"explain_followup"`** vì `"giai thich"` nằm trong `_FOLLOWUP_GUARD_WORDS` và được kiểm tra trước.
4. **Offline Fallback lặp chính đề bài & gợi ý lạc môn (`gateways/local_fallback_gateway.py:1131, 1357-1360, 1572, 1620`):**
   - `_QUAD_RE` không bắt được phương trình khuyết `bx` (`2x^2 - 8 = 0`), khuyết `c` (`x^2 - 5x = 0`) hoặc vế phải khác 0 (`x^2 + 2x = 3`).
   - Nếu bài chính là `x^2 - 5x + 6 = 0` và user bấm "Thêm ví dụ", `algebra_bank[0]` sinh ra **y hệt** `x^2 - 5x + 6 = 0`.
   - Nhánh `explain_only` dòng 1131 luôn gợi ý *"thử thay $x = 0$ hoặc $x = 1$"* ngay cả với môn lý thuyết/CNTT/Lịch sử.

### 2.3 Edge-case lỗi hiển thị LaTeX trong `normalize_math_text` & cắt chuỗi
1. **Phá hủy dấu xuống dòng `\\` trong ma trận/hệ phương trình (`core/security.py:55-72, 210`):**
   - Thực nghiệm: `normalize_math_text(r'$\begin{cases} 1 \\\text{else} \end{cases}$')` -> `'$\\begin{cases} 1 \\\\text{else} \\end{cases}$'` (`\text` bị biến thành `\\` + chữ thường `text`!).
2. **`_fix_braces` đếm nhầm ngoặc escape `\{` / `\}` (`core/security.py:166-175` và `gateways/quiz_quality_gate.py:68-79, 122-132`):**
   - Thực nghiệm: `normalize_math_text(r'$\left\{ x \in \mathbb{R} \right.$')` -> `'$\\left\\{ x \\in \\mathbb{R} \\right.}$'` -> **chèn thừa dấu `}` gây KaTeX ParseError**!
3. **Xử lý ký hiệu tiền tệ `$` còn hai lỗi đối xứng (`core/security.py:83, 146-152` & `templates/base.html:58`):**
   - Tiền tệ dạng `$50` (đứng trước số) không khớp `_CURRENCY_DOLLAR_RE`: thực nghiệm `normalize_math_text('Giá sản phẩm là $50 tại cửa hàng')` -> `'Giá sản phẩm là $50 tại cửa hàng$'` (biến cả đoạn văn tiếng Việt thành công thức in nghiêng!).
   - Tiền tệ dạng `50$` được chuyển thành `50\$`, nhưng KaTeX `auto-render` ở frontend không bỏ dấu `\` ngoài khối toán -> người dùng nhìn thấy ký tự thô `50\$`.
4. **Cắt chuỗi thô `[:N]` sau `normalize_math_text` làm rách cặp `$...$` / `$$...$$`:**
   - Xuất hiện tại: `gateways/schemas.py:667, 670, 671, 742, 743, 805, 831, 838, 987, 1007`, `routers/pages.py:237` (`question[:90]`), `gateways/rag_retriever.py:539` (`[:240]`), `gateways/local_fallback_gateway.py:1236` (`clean_ans[:140]`).
   - Ngoài ra `safe_truncate_latex` (`gateways/schemas.py:13-30`) chưa hỗ trợ `\$`, `\(...\)` và `\[...\]`.
5. **`_BROKEN_NEWLINE_LATEX_RE` (`core/security.py:77`):** Chỉ khôi phục `\neq`, `\nabla`, `\notin` trong `$...$` đơn, bỏ sót `$$...$$`, `\(...\)` và các lệnh `\nu`, `\neg`, `\nexists`, `\ni`.

---

## 3. Offline Readiness & Giao diện — **9.2 / 10**

### 3.1 Kết quả rà soát toàn diện 28 template HTML & `input.css`
- **Link CDN ngoài còn sót trong `templates/` và `input.css`:** **0** (100% sạch CDN; chỉ còn SVG namespace `http://www.w3.org/2000/svg` và comment bản quyền trong `tailwind.min.css`).
- **Kiểm tra file `/static/...`:**
  - `10/10` đường dẫn `/static/...` duy nhất trong HTML & `input.css` đều tồn tại thực trên đĩa (`BeVietnamPro-*`, `Philosopher-Bold`, `JetBrainsMono-Bold`, `tailwind.min.css`, `katex.min.css`, `katex.min.js`, `auto-render.min.js`, `purify.min.js`).
  - `60/60` file font trong `static/katex/katex.min.css` đều tồn tại đầy đủ trong `static/katex/fonts/`.
  - `static/css/tailwind.min.css` (71.1 KB) đã được build mới hơn `input.css` và toàn bộ 28 template.
  - `58` route đăng ký khớp 100% với mọi `href="/..."` trong template (0 broken link).
- **Class CSS tím-neon cũ (`purple`, `violet`, `fuchsia`, `neon`, mã hex `#a855f7`/`#8b5cf6`/`#7c3aed`...):** **0 class/style còn sót** trong toàn bộ `templates/`, `input.css` và `tailwind.min.css` (chỉ có 3 dòng comment chú thích `"Zero Purple/Neon"` trong `input.css:61, 182, 684`).
- **An toàn XSS & `fetch()`:**
  - `0` chỗ dùng Jinja `|safe`; mọi hiển thị nội dung AI đi qua `renderStudyContent` -> `formatSafeRichMathHtml` -> `DOMPurify.sanitize` (`templates/base.html:52-94`).
  - `44/44` điểm gọi API đều đi qua `safeApiFetch()` và đều có `try/catch` + kiểm tra `r.ok`/`res.ok`.

### 3.2 Các điểm tồn đọng nhỏ cần hoàn thiện
1. **CSP header vẫn mở cổng cho CDN cũ (`main.py:66-74`):** `script-src`, `style-src`, `font-src` vẫn whitelist `cdn.tailwindcss.com`, `cdn.jsdelivr.net`, `fonts.googleapis.com`, `fonts.gstatic.com` dù ứng dụng đã 100% offline.
2. **`safeApiFetch()` thiếu `AbortController` timeout (`templates/base.html:100-142`):** Nếu endpoint AI/upload bị treo hoặc nghẽn mạng, UI sẽ kẹt trạng thái loading vô thời hạn.
3. **Thiếu `font-weight: 400` cho `JetBrains Mono` và `Philosopher` (`input.css:12-19, 52-59`):** Cả hai `@font-face` chỉ khai báo `font-weight: 700`, khiến thẻ `<code>` (`templates/base.html:68`) và các đoạn `font-mono` thông thường bị fallback về `Consolas`/`Courier New` thay vì `JetBrains Mono`.
4. **3 cờ kiểm tra asset dư thừa mỗi request (`dependencies.py:158-162`):** `has_local_tailwind`, `has_local_katex`, `has_local_dompurify` chạy 4 lời gọi `Path.is_file()` ở mọi lần render HTML nhưng **không có bất kỳ template nào đọc 3 biến này**.
5. **`logoutAccount()` (`templates/base.html:467-475`):** Không kiểm tra `r.ok` trước khi chuyển trang `/login` (nếu CSRF/server lỗi 403, phiên cookie vẫn còn nhưng trình duyệt vẫn chuyển trang).

---

## 4. Hiệu năng & Schema SQLite — **7.6 / 10**

### 4.1 Kiểm tra truy vấn N+1 (đặc biệt `/api/gauss/tree`) & Over-fetching
- **`/api/gauss/tree` (`repositories/sqlite/gauss_tree_queries.py:158-260`) — KHÔNG có N+1:**
  - Chỉ chạy đúng **3 truy vấn phẳng** (`realms`, `gauss_topics`, `gauss_conversations`) và không tải cột nặng `state_json`, sau đó gom nhóm trên RAM bằng dictionary (`by_topic`) trong độ phức tạp tuyến tính `O(R + T + C)`.
- **Tuy nhiên tồn tại dư thừa truy vấn & trùng lặp payload đáng kể ở các điểm sau:**
  1. **Trùng lặp payload 3 lần trên 6 API Gauss (`routers/study.py:252-330`, `services/tutor_service.py:488-539`):** Các endpoint `POST/PATCH/DELETE` topic/conversation và `/api/gauss/smart-turn` trả về đồng thời `"topics": tree["topics"]` và `"tree": tree` — trong khi `tree` đã chứa cả `tree["topics"]` lẫn `tree["subjects"][*]["topics"]` (phình JSON response gấp ~3 lần).
  2. **Mở/đóng kết nối SQLite lặp lại nhiều lần trong 1 request:**
     - `handle_smart_turn` (`services/tutor_service.py:300-533`) mở/đóng **7 kết nối SQLite riêng biệt**, trong đó gọi `get_gauss_tree()` 2 lần (trước và sau khi lưu).
     - `render_screen` trên `/gauss` (`routers/pages.py:216-253`) gọi `get_full_state` (truy vấn `chat_messages` lần 1), rồi lập tức gọi `get_gauss_chat` ghi đè lần 2, cộng `get_realm_weaknesses` và `get_gauss_tree`.
  3. **Over-fetching toàn bộ state + chạy regex đệ quy mỗi lần tải trang (`routers/pages.py:49-276`, `dependencies.py:154`):** 17/22 màn hình gọi `get_full_state()` (~15 query SQL tải toàn bộ realms, questions, flashcards, chat, logs...) rồi chạy `sanitize_obj()` (chạy hàng chục regex LaTeX lên từng chuỗi) trên toàn bộ cấu trúc dữ liệu ở mọi GET request.
  4. **Chèn từng dòng trong vòng lặp (`repositories/sqlite/study_repo.py:79-113, 150-157`):** Chèn `realm_chunks`, `questions`, `flashcards` bằng `for` + `cur.execute()` thay vì `cur.executemany()`.

### 4.2 Kiểm tra Index SQLite (Xác minh bằng `EXPLAIN QUERY PLAN` trên `studyboss.db`)
Hiện DB có 8 index chính + 4 index của Gauss Studio (sẽ tạo qua migration). Qua `EXPLAIN QUERY PLAN`, phát hiện **5 truy vấn quan trọng chưa có index tối ưu**:

| Truy vấn | File & Dòng | Kế hoạch hiện tại (`EXPLAIN QUERY PLAN`) | Index đề xuất |
|---|---|---|---|
| Đăng nhập / kiểm tra trùng email (`LOWER(email) = ?`) | `repositories/sqlite/account_repo.py:17, 39` | **`SCAN accounts`** (quét toàn bảng) | `CREATE INDEX idx_accounts_lower_email ON accounts(LOWER(email))` |
| Chống replay Arena & Raid (`account_id, event_type, meta_text`) | `repositories/sqlite/combat_repo.py:340`, `raid_repo.py:23` | Chỉ dùng `account_id` trong `idx_activity_acc_date`, lọc thủ công toàn bộ lịch sử user | `CREATE INDEX idx_activity_acc_type_meta ON activity_logs(account_id, event_type, meta_text)` |
| Xóa / tái tạo Boss theo giáo trình | `repositories/sqlite/study_repo.py:215, 235` | Chỉ dùng `account_id`, quét hết Boss của user | `CREATE INDEX idx_boss_progress_acc_realm ON boss_progress(account_id, realm_id)` |
| Cập nhật node khi hạ Boss (`account_id, boss_id`) | `repositories/sqlite/combat_repo.py:272` | Chỉ dùng `account_id`, quét hết các node | `CREATE INDEX idx_realm_nodes_acc_boss ON realm_nodes(account_id, boss_id)` |
| Sắp xếp danh sách giáo trình theo `created_at DESC` | `repositories/sqlite/gauss_tree_queries.py:164`, `queries.py:278` | **`USE TEMP B-TREE FOR ORDER BY`** | `CREATE INDEX idx_realms_acc_created ON realms(account_id, created_at DESC)` |

### 4.3 Kích thước `state_json` & Tính nhất quán Schema
- **Không giới hạn tăng trưởng `state_json` (`services/tutor_service.py:508, 530`, `repositories/sqlite/gauss_studio_repo.py:377`):** Mỗi lượt `add_example` hoặc `explain_followup` nối dài vô hạn vào mảng `examples` / `followups` trong `gauss_conversations.state_json` và ghi đè toàn bộ chuỗi JSON. Sau 20–30 lượt hỏi trong 1 bài, 1 dòng `state_json` dễ đạt **50–150 KB+**, gây phình WAL và chậm JSON parse/serialize.
- **Dữ liệu cũ trong `state_json` sau khi xóa Realm (`repositories/sqlite/study_repo.py:239-242`):** Khi xóa giáo trình, `gauss_topics.realm_id` được đặt về `NULL` (đúng), nhưng trường `realm_id` và `has_rag: true` bên trong `gauss_conversations.state_json` không được đồng bộ lại.
- **Thiếu `DROP TABLE` cho bảng Gauss trong `DDL_SCRIPT` (`repositories/sqlite/schema.py:19-39`):** Khi rebuild schema mà không xóa file DB (hoặc ở `:memory:`), `gauss_conversations` và `gauss_topics` không nằm trong danh sách `DROP TABLE IF EXISTS`.

### 4.4 Cơ chế khóa WAL & Concurrency
- **Đã triển khai tốt:** `PRAGMA journal_mode=WAL` (`schema.py:358`), `PRAGMA busy_timeout=30000` + `PRAGMA foreign_keys=ON` (`connection.py:59-60`), `BEGIN IMMEDIATE` + `COMMIT`/`ROLLBACK` (`connection.py:68-82`).
- **Điểm cần tối ưu / phòng ngừa:**
  1. **`PRAGMA synchronous` đang ở mức `2` (`FULL`)** (xác minh trực tiếp trên `studyboss.db`): Trong chế độ WAL, đặt `PRAGMA synchronous=NORMAL` (`1`) trên mỗi kết nối (hoặc khi init) giúp giảm 2–5x độ trễ ghi đĩa do bỏ `fsync` từng commit mà vẫn an toàn khi crash ứng dụng.
  2. **Không có `PRAGMA wal_checkpoint(TRUNCATE)` khi shutdown (`main.py:49-53`):** `lifespan` chưa dọn file `-wal`/`-shm` sau `yield`.
  3. **Nguy cơ tự deadlock với `threading.RLock()` (`repositories/sqlite/connection.py:39, 70-82`):** Nếu mã nguồn tương lai vô tình gọi lồng `atomic_transaction()` trong cùng 1 thread, `RLock` cho phép đi vào và mở kết nối thứ 2 chạy `BEGIN IMMEDIATE` trong khi kết nối 1 đang giữ write lock -> **treo 30 giây rồi văng `database is locked`**.
  4. **`get_session_secret()` (`repositories/sqlite/connection.py:98`):** Nếu `app_meta` thiếu khóa `session_secret`, hàm sinh secret ngẫu nhiên chỉ lưu trên RAM mà không ghi lại DB -> khởi động lại server sẽ vô hiệu hóa toàn bộ cookie đăng nhập.

---

## 5. Đề xuất sửa theo mức độ ưu tiên (P0 / P1 / P2)

### Bảng P0 — Lỗi nghiêm trọng bắt buộc sửa (An toàn dữ liệu, Chính xác chấm điểm & Chống Crash)

| Mã | File & Số dòng | Vấn đề cụ thể | Hướng sửa ngắn gọn |
|---|---|---|---|
| **P0-1** | `gateways/schemas.py:95-115` | `QuizQuestion.normalize_options` khử trùng làm **lệch chỉ số `correct`** sang đáp án sai hoặc sang `"Phương án khác 1"` (bị cấm). | Chuyển chuẩn hóa `options` + `correct` sang `@model_validator(mode="before")` để theo dõi giá trị đáp án đúng trước khi lọc trùng, và báo lỗi/đổi fallback không vi phạm `BANNED_OPTION_RE`. |
| **P0-2** | `gateways/gemini_gateway.py:246`<br>`gateways/openai_compatible.py:110`<br>`gateways/ollama_gateway.py:152` | Single-backslash LaTeX (`\sin`, `\sqrt`, `\alpha`...) làm `json.loads()` văng `JSONDecodeError` trước khi `normalize_math_text` chạy -> rơi nhầm sang Offline Fallback. | Viết helper dùng chung `parse_llm_json_safe(raw_text)`: nếu `json.loads` lỗi `Invalid \escape`, tự động escape `\` không hợp lệ trong chuỗi JSON (trừ `\" \\ \/ \b \f \n \r \t \uXXXX`) rồi parse lại và trích khối JSON cân bằng dấu ngoặc. |
| **P0-3** | `repositories/sqlite/account_repo.py:28`<br>`schemas/requests.py:33, 46` | Gửi `full_name="   "` vào `/api/account/create` gây **`IndexError` (HTTP 500)**; `calendar_add` nhận `title="   "` rỗng. | Thêm `@field_validator` strip & kiểm tra chuỗi không rỗng trong `AccountCreateRequest` và `CalendarAddRequest` (hoặc chặn sớm HTTP 422), đồng thời fallback an toàn ở `account_repo.py:28`. |
| **P0-4** | `repositories/sqlite/study_repo.py:172-181`<br>`repositories/sqlite/combat_repo.py:225-232` | Truyền `realm_id` sai vào `/api/ai/regenerate-realm` âm thầm **ghi đè giáo trình mới nhất** của user; `boss_action_tx` crash `TypeError` (HTTP 500) nếu user không có boss nào. | Khi `realm_id` được chỉ định rõ nhưng không tìm thấy trong `account_id`, trả `None`/404 thay vì fallback `LIMIT 1`. Ở `boss_action_tx`, kiểm tra `if not boss_row: return 404, ...`. |
| **P0-5** | `repositories/sqlite/schema.py:362-367` | `except Exception: needs_rebuild = True` trong `init_sqlite_schema` có thể **xóa sạch toàn bộ DB thật** nếu gặp lỗi khóa tạm thời (`database is locked`). | Chỉ đặt `needs_rebuild = True` khi bắt `sqlite3.OperationalError` có chứa `"no such table"` hoặc khi truy vấn `app_meta` trả `None`/sai version; mọi lỗi DB khác phải `raise`. |
| **P0-6** | `core/security.py:55-72, 146-175, 210` | `normalize_math_text` làm hỏng `\\\text` trong `\begin{cases}`, chèn dư `}` vào `$\left\{ x \right.$` (gây KaTeX ParseError), và phá văn bản chứa tiền tệ `$50`. | Thêm negative lookbehind `(?<!\\)` cho `_LATEX_DOUBLE_BS_RE` (tránh phá `\\\cmd`), bỏ qua `\{`/`\}` khi đếm ngoặc trong `_fix_braces`, và bổ sung pattern nhận diện tiền tệ dẫn đầu `(?<!\\)\$\d+(?:[.,]\d+)?\b`. |
| **P0-7** | `gateways/rag_retriever.py:106-109, 268` | Câu hỏi toán ngắn như `"Tính $x^2 - 4 = 0$"` cho `tokenize_bilingual = []` -> **mất 100% RAG** và bị `is_followup_question` nhận nhầm thành câu hỏi nối tiếp. | Không coi câu chứa ký hiệu toán/số (`$`, `^`, `=`, `\`, chữ số) là follow-up ở dòng 268; giữ lại biểu thức/biến toán và số học làm token phụ trong `tokenize_bilingual`. |
| **P0-8** | `services/tutor_service.py:315-470` | `handle_smart_turn` khi tự điều hướng từ `Tự do` sang môn PDF đã upload lại giải lượt 1 với **0 chunk RAG** nhưng vẫn lưu `has_rag = True`. | Trước khi gọi LLM ở chế độ `Tự do`, đối chiếu nhanh `clean_msg` với tên/từ khóa các realm của user để nạp trước `rag_realm_id` (hoặc đặt `has_rag = bool(effective_rid)` trung thực cho lượt 1 và thông báo lượt sau sẽ dùng RAG PDF). |

---

### Bảng P1 — Nên sửa để mượt, nhanh & an toàn hơn khi Demo

| Mã | File & Số dòng | Vấn đề cụ thể | Hướng sửa ngắn gọn |
|---|---|---|---|
| **P1-1** | `gateways/schemas.py:667, 670, 671, 742, 743, 805, 831, 838, 987, 1007`<br>`routers/pages.py:237`<br>`gateways/rag_retriever.py:539`<br>`gateways/local_fallback_gateway.py:1236` | Cắt chuỗi thô `[:N]` sau `normalize_math_text` dễ cắt đôi công thức `$...$` / `$$...$$`. | Thay toàn bộ phép cắt chuỗi thô ở các trường có thể chứa toán bằng `safe_truncate_latex(s, N)` và nâng cấp `safe_truncate_latex` hỗ trợ thêm `\(...\)`, `\[...\]`, `\$`. |
| **P1-2** | `repositories/sqlite/schema.py:271-278, 328-336` | Thiếu 5 index SQLite (đã chứng minh qua `EXPLAIN QUERY PLAN`), đặc biệt `SCAN accounts` khi đăng nhập và quét full `activity_logs` khi check replay Arena/Raid. | Thêm 5 `CREATE INDEX IF NOT EXISTS`: `accounts(LOWER(email))`, `activity_logs(account_id, event_type, meta_text)`, `boss_progress(account_id, realm_id)`, `realm_nodes(account_id, boss_id)`, `realms(account_id, created_at DESC)`. |
| **P1-3** | `services/tutor_service.py:508, 530` | Mảng `examples` và `followups` trong `gauss_conversations.state_json` tăng không giới hạn, gây phình DB & chậm WAL. | Giới hạn tối đa (VD: 15 examples, 30 followups hoặc tổng `state_json` <= 128 KB) và cắt gọn `citations.excerpt` trước khi lưu. |
| **P1-4** | `services/tutor_service.py:104, 145, 178, 372` | 4 khối `except Exception:` nuốt lỗi im lặng khi `ai_gateway` văng ngoại lệ không lường trước, không ghi log và không gán `ai_warning`. | Ghi `logger.warning(...)` kèm loại lỗi (đã redact secret) và gắn `ai_warning` rõ ràng để người dùng biết đã chuyển sang Offline Fallback. |
| **P1-5** | `dependencies.py:73`<br>`routers/study.py:42`<br>`routers/gameplay.py:64` | `upload_rate_limiter` (6 lần/phút) khai báo nhưng bỏ quên; `/api/arena/duel` không có rate limit nên dễ farm XP/vàng bằng trận thua. | Dùng `upload_rate_limiter` cho `/api/upload-pdf` và thêm rate limiter (VD: 10 trận/phút) hoặc giới hạn thưởng thua ngày cho `/api/arena/duel`. |
| **P1-6** | `main.py:66-74` | Header `Content-Security-Policy` vẫn whitelist các CDN ngoài (`tailwindcss.com`, `jsdelivr.net`, `fonts.googleapis.com`, `fonts.gstatic.com`). | Thu gọn CSP về `'self'` (`script-src 'self' 'unsafe-inline'`, `style-src 'self' 'unsafe-inline'`, `font-src 'self' data:`) đúng chuẩn 100% Offline. |
| **P1-7** | `templates/base.html:100-142` | `safeApiFetch()` không có `AbortController` timeout — nếu server/AI treo, giao diện xoay vô hạn. | Thêm `timeoutMs` (mặc định 45.000ms cho API thường, 90.000ms cho upload/AI) bằng `AbortController` + `clearTimeout` trong `finally`. |
| **P1-8** | `gateways/schemas.py:349-358` | `AIAnalysisResult` từ chối toàn bộ output của LLM nếu trùng 1 câu hỏi hoặc 1 flashcard. | Chuyển sang tự động khử trùng (giữ phần tử đầu tiên) ở `validate_quiz_list` / `validate_fc_list`; chỉ `raise ValueError` nếu sau khi lọc còn rỗng. |
| **P1-9** | `gateways/openai_compatible.py:124-143`<br>`gateways/ollama_gateway.py:143-152` | OpenAI gateway mất retry 429 sau khi fallback `use_json_mode`; Ollama gateway chưa wrap `JSONDecodeError`/`OSError` thành `LLMGatewayError`. | Tách biến đếm retry 429/5xx khỏi lần tắt `use_json_mode`; bọc parse/network error ở `ollama_gateway.py` bằng `LLMGatewayError`. |
| **P1-10** | `repositories/sqlite/connection.py:59-61`<br>`main.py:49-53` | WAL đang dùng `PRAGMA synchronous=FULL` (chậm ghi) và không checkpoint khi tắt server. | Đặt `PRAGMA synchronous=NORMAL;` trong `get_conn()` (khi không phải `:memory:`) và chạy `PRAGMA wal_checkpoint(TRUNCATE);` sau `yield` trong `lifespan`. |
| **P1-11** | `input.css:12-19, 52-59` | `@font-face` cho `JetBrains Mono` và `Philosopher` chỉ khai báo `font-weight: 700` -> `<code>` và chữ mono thường bị rơi về font hệ thống. | Thêm khai báo `font-weight: 400 700;` (hoặc tải thêm `JetBrainsMono-Regular.woff2`) và rebuild `tailwind.min.css`. |
| **P1-12** | `gateways/local_fallback_gateway.py:1131, 1620, 1708` | Offline intent bắt `"giai thich"` nhốt câu hỏi lý thuyết mới vào bài cũ; ví dụ tương tự #1 trùng `x^2 - 5x + 6 = 0`; mẹo `$x=0, x=1$` xuất hiện ở môn lý thuyết. | Chỉ coi `"giai thich"` là follow-up khi câu ngắn hoặc nhắc `"bước N"`/`"lại"`/`"kĩ hơn"`; lọc bỏ ví dụ trùng `problem_text` trong `algebra_bank`; chỉ gợi ý thay số `$x=0,1$` khi bài có biểu thức toán. |

---

### Bảng P2 — Ý tưởng nâng cấp về sau (Tối ưu sâu & Kiến trúc dài hạn)

| Mã | File & Số dòng | Vấn đề / Cơ hội cải tiến | Hướng nâng cấp ngắn gọn |
|---|---|---|---|
| **P2-1** | `routers/pages.py:49-276`<br>`dependencies.py:154-162` | 17/22 trang HTML gọi `get_full_state()` (~15 query) rồi chạy `sanitize_obj()` đệ quy toàn dict; 3 cờ `has_local_*` tính dư thừa mỗi request. | Tách view-scoped loader cho từng trang (như đã làm tốt ở `/landing`, `/login`); chỉ chuẩn hóa LaTeX lúc ghi DB thay vì chạy regex lại ở mọi lần đọc; bỏ 3 cờ `has_local_*` không dùng. |
| **P2-2** | `routers/study.py:252-330`<br>`services/tutor_service.py:327, 482-539` | Các API Gauss trả trùng `topics` + `tree.topics` + `tree.subjects[].topics` (gấp 3x kích thước) và mở/đóng 7 kết nối SQLite trong 1 turn. | Chuẩn hóa frontend đọc duy nhất `res.data.tree`; gộp đọc/ghi trong `TutorService` qua 1 kết nối hoặc thread-local connection pool nhẹ. |
| **P2-3** | `repositories/sqlite/connection.py:39, 70-82, 98`<br>`repositories/sqlite/schema.py:19-39` | `RLock` tiềm ẩn deadlock nếu gọi lồng `atomic_transaction()`; `DDL_SCRIPT` thiếu `DROP TABLE` 2 bảng Gauss; `get_session_secret` không lưu lại DB khi fallback. | Dùng `threading.Lock()` hoặc biến đếm depth tái sử dụng chung `conn` khi lồng transaction; thêm `DROP TABLE IF EXISTS gauss_conversations; DROP TABLE IF EXISTS gauss_topics;` vào `DDL_SCRIPT`; persist `session_secret` vào `app_meta`. |
| **P2-4** | `repositories/sqlite/study_repo.py:79-113, 150-157, 239-242` | Vòng lặp `cur.execute()` lẻ khi lưu chunks/questions/flashcards; xóa realm chưa cập nhật `has_rag`/`realm_id` trong `state_json`. | Đổi sang `cur.executemany(...)` tăng tốc upload PDF lớn; đồng bộ xóa cờ `has_rag` khi đọc `conv_row_to_dict` (ưu tiên `meta["has_rag"]` thay vì giá trị cũ trong `state_json`). |
| **P2-5** | `gateways/local_fallback_gateway.py:276`<br>`gateways/quiz_quality_gate.py:16`<br>`repositories/sqlite/combat_repo.py:4`<br>`repositories/sqlite/gauss_studio_repo.py:7`<br>`repositories/sqlite/schema.py:9`<br>`services/gameplay_service.py:6-7`<br>`setup_offline.py:6` | Còn 7 vị trí import/biến local thừa (dead code) và `templates/base.html:469` chưa kiểm tra `r.ok` khi logout. | Dọn sạch các import/biến thừa, bật `ruff check` trong bước kiểm tra trước commit, và kiểm tra `r.ok` ở `logoutAccount()`. |
| **P2-6** | `gateways/rag_retriever.py:325-426`<br>`gateways/document_extractor.py:19` | BM25 hiện tạo lại token cho toàn bộ `realm_chunks` mỗi lượt hỏi; PDF cắt cứng ở 30 trang đầu (`MAX_PDF_PAGES_ANALYZED = 30`). | Tận dụng SQLite **FTS5** (built-in trong Python `sqlite3`, 0 thư viện ngoài) để lập chỉ mục `realm_chunks` tìm kiếm tốc độ cao & hỗ trợ PDF dài >30 trang cho RAG. |
