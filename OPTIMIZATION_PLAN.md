# Kế hoạch Tối ưu & Kiểm định Kiến trúc — StudyBoss 3.1 (`OPTIMIZATION_PLAN.md`)

> **Vai trò kiểm định:** Principal Software Architect
> **Phạm vi kiểm tra:** Toàn bộ codebase StudyBoss 3.1 (kiến trúc 5 tầng: `main.py`, `core/`, `gateways/`, `repositories/`, `services/`, facade `ai_engine.py` & `database.py`, 22 template `templates/*.html`, `test_smoke.py`, `tests/test_architecture.py`).
> **Trạng thái lượt này:** Chỉ kiểm định (read-only) & lập kế hoạch tối ưu — chưa sửa mã nguồn.

---

## 1. Nguyên tắc Bảo mật & Offline Bất biến (Non-Negotiable Guardrails)

Mọi hạng mục triển khai trong kế hoạch này **BẮT BUỘC** bảo toàn 100% các nguyên tắc sau:

1. **Fail-Closed Auth & Phân quyền:** `DEV_MODE=0` mặc định (chặn `/api/account/switch` trả HTTP `403`); khách vào lần đầu ở tài khoản `guest` (`is_admin=0`), các thao tác quản trị (`/api/settings/reset`, reset Raid sớm) kiểm tra `is_admin=1`.
2. **Mật khẩu & Phiên đăng nhập:** Giữ nguyên `PBKDF2-HMAC-SHA256` (200.000 vòng lặp + salt 16 bytes) trong `core/security.py`, phiên cookie `studyboss_session` ký số `HMAC-SHA256`, `HttpOnly`, `SameSite=Lax`, `Secure` theo `HTTPS_ONLY`.
3. **CSRF & Anti-Cheat Server-side:** Giữ nguyên `csrf_origin_guard`, `StrictRequest` (`extra="forbid"`) chặn gửi `gold/xp/damage/correct/player_score` từ client (HTTP `400`), và `verify_question_sql` chấm điểm 100% trên server.
4. **Không rò rỉ bí mật & đáp án:** `GEMINI_API_KEY` chỉ đọc từ biến môi trường, gửi qua header `x-goog-api-key`, tuyệt đối không render vào HTML/JSON; mọi route render trang dùng `include_answers=False` (không lộ `correct`, `explanation`, hay ánh xạ cặp đúng của Boss Pha 2 ra HTML); Leaderboard tiếp tục lọc qua `_public_leaderboard_dto` (không lộ `email`/`password_hash`).
5. **Hỗ trợ chạy 100% Offline:** Tuyệt đối **không thêm bất kỳ link CDN ngoài nào** (JS/CSS/Font). Mọi helper frontend mới viết bằng Vanilla JS thuần và dùng tài nguyên cục bộ trong `static/` (`static/katex/`, `static/js/purify.min.js`, và khuyến nghị build sẵn `static/css/tailwind.min.css` bằng Tailwind Standalone CLI v3 trước khi bảo vệ đồ án).

---

## 2. Đánh giá hiện trạng kiến trúc

Qua kiểm định toàn bộ codebase, StudyBoss 3.1 đã tách tốt sang kiến trúc 5 tầng (`core/interfaces.py`, `gateways/`, `repositories/sqlite_repo.py`, `services/`) kèm facade tương thích ngược (`ai_engine.py`, `database.py`), đồng thời đã có một số truy vấn nhẹ (`get_user_summary`, `get_schedule_only`) và 2 index đầu tiên (`idx_accounts_total_xp`, `idx_activity_acc_date`).

Tuy nhiên, vẫn còn **16 hạng mục tồn đọng** thuộc 4 nhóm trọng yếu (7 `P0`, 8 `P1`, 1 `P2`) gây ảnh hưởng trực tiếp tới độ tin cậy AI, toàn vẹn dữ liệu, trải nghiệm giao diện và độ phủ kiểm thử trước khi bảo vệ đồ án.

---

## 3. Bảng tổng hợp các hạng mục tối ưu (`OPT-01` → `OPT-16`)

| Mã ID | Nhóm | Mức ưu tiên | Hạng mục tối ưu | File liên quan | Model thực thi đề xuất |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **OPT-01** | 1. Lõi AI | **P0** | Nâng cấp `call_gemini_json` (timeout linh hoạt, retry/backoff + jitter + `Retry-After`) & lấy mẫu văn bản dài đầu–giữa–cuối | `gateways/gemini_gateway.py`, `gateways/document_extractor.py`, `ai_engine.py`, `main.py` | **Opus** |
| **OPT-02** | 1. Lõi AI | **P0** | Tạo Boss riêng cho tất cả chương (node 1..4) khi upload & regenerate giáo trình, chống đụng độ `boss_id` | `services/study_service.py`, `gateways/local_fallback_gateway.py`, `gateways/schemas.py` | **Sonnet** |
| **OPT-03** | 1. Lõi AI | **P1** | Thay thế fallback cứng Giải tích của `ask_gauss_tutor` bằng bộ truy xuất ngữ cảnh theo môn học hiện tại | `gateways/local_fallback_gateway.py`, `gateways/gemini_gateway.py`, `services/study_service.py`, `core/interfaces.py` | **Opus** |
| **OPT-04** | 1. Lõi AI | **P1** | Cải tiến `local_analyze_document`: tách câu an toàn với LaTeX/số thập phân/viết tắt & phân tầng từ khóa chống nhiễu `"là"/"are"` | `gateways/local_fallback_gateway.py` | **Sonnet** |
| **OPT-05** | 2. Hiệu năng & Dữ liệu | **P0** | Hỗ trợ biến môi trường `STUDYBOSS_DB_PATH` để cô lập DB khi chạy test (không xóa `studyboss.db` thật) | `repositories/sqlite_repo.py`, `database.py`, `test_smoke.py` | **Carbon** |
| **OPT-06** | 2. Hiệu năng & Dữ liệu | **P1** | Thay thế toàn bộ `get_full_state()` thừa sau API POST bằng scoped queries & bổ sung đầy đủ SQLite indexes | `repositories/sqlite_repo.py`, `core/interfaces.py`, `services/gameplay_service.py`, `services/study_service.py` | **Opus** |
| **OPT-07** | 2. Hiệu năng & Dữ liệu | **P1** | Tính & cập nhật `streak` động theo ngày hoạt động (`last_active_date`, `last_freeze_date`) và đồng bộ UI chuỗi ngày | `repositories/sqlite_repo.py`, `services/gameplay_service.py`, `templates/quests.html`, `templates/base.html` | **Sonnet** |
| **OPT-08** | 2. Hiệu năng & Dữ liệu | **P1** | Đồng bộ hợp đồng `api_arena_duel` (số câu nhận vs số câu chấm) & chặn `question_id` không tồn tại | `main.py`, `services/gameplay_service.py`, `templates/arena.html` | **Carbon** |
| **OPT-09** | 3. Frontend | **P0** | Sửa lỗi dán trùng `dismissQuickstart()` bên trong `claimQuest()` ở `dashboard.html` & sửa nút cứng "Vào Giải tích 1" | `templates/dashboard.html` | **Carbon** |
| **OPT-10** | 3. Frontend | **P0** | Sửa rò rỉ `addEventListener` trong `unlockSelectedNode()` & vẽ động tọa độ + mũi tên SVG theo số chương ở `map.html` | `templates/map.html` | **Sonnet** |
| **OPT-11** | 3. Frontend | **P0** | Sửa lỗi runtime ở `boss.html` (mảng rỗng, `#dmg-popup` cứng, hết giờ 18s) & `boss_phase2.html` (`fifty`/`skip` trừ oan, cặp ghép cứng Giải tích) | `templates/boss.html`, `templates/boss_phase2.html`, `services/gameplay_service.py`, `main.py` | **Opus** |
| **OPT-12** | 3. Frontend | **P1** | Cập nhật live `#raid-contrib-list` sau khi đánh Titan & làm mới `#raid-logs-box` sau `resetTitanRaid()` ở `raid.html` | `templates/raid.html` | **Carbon** |
| **OPT-13** | 3. Frontend | **P1** | Chuẩn hóa `safeApiFetch` (`try/catch` + chống kẹt nút disabled), guard mảng rỗng `flipCard()`, đồng bộ DOM sau regenerate & cờ `rewardable` | `templates/base.html`, `templates/flashcard.html`, `templates/quiz.html`, `templates/realm.html`, `templates/gauss.html` | **Sonnet** |
| **OPT-14** | 3. Frontend | **P1** | Động hóa khung "Gauss nhớ" (từ `wrong_attempts > 0` của môn hiện tại) & 3 câu luyện mẫu theo giáo trình ở `gauss.html` | `main.py`, `repositories/sqlite_repo.py`, `templates/gauss.html` | **Sonnet** |
| **OPT-15** | 3. Frontend | **P2** | Nâng cấp `adaptive.html`: ưu tiên chọn câu hỏi theo `difficulty`, câu từng làm sai (`in_dungeon`) & câu chưa giải theo môn | `main.py`, `repositories/sqlite_repo.py`, `templates/adaptive.html` | **Sonnet** |
| **OPT-16** | 4. Kiểm thử | **P0** | Mở rộng bộ kiểm thử `pytest` toàn diện (mock Gemini đa trạng thái, `sanitize_latex`, Boss 0 tim/Pha 2, Arena, Raid phân quyền, 0 realms) | `tests/conftest.py`, `tests/test_ai_gateway.py`, `tests/test_gameplay_flows.py`, `tests/test_empty_state_and_security.py`, `test_smoke.py` | **Sonnet** |

**Phân bổ ưu tiên:** **7 `P0`** (`OPT-01`, `OPT-02`, `OPT-05`, `OPT-09`, `OPT-10`, `OPT-11`, `OPT-16`), **8 `P1`** (`OPT-03`, `OPT-04`, `OPT-06`, `OPT-07`, `OPT-08`, `OPT-12`, `OPT-13`, `OPT-14`), **1 `P2`** (`OPT-15`) — tổng cộng **16 hạng mục**.

---

## 4. Chi tiết phân tích kỹ thuật & Tiêu chí nghiệm thu (Acceptance Criteria)

### Nhóm 1 — Lõi AI System

#### `OPT-01` [P0 · Opus] — Tối ưu `call_gemini_json` (timeout, retry/backoff) & lấy mẫu văn bản dài đầu–giữa–cuối
- **Vấn đề phát hiện trong codebase:**
  - `gateways/gemini_gateway.py:79`: `urllib.request.urlopen(req, timeout=15)` quá gắt khi yêu cầu `gemini-2.5-flash` sinh trọn `DOCUMENT_ANALYSIS_SCHEMA` (1 Boss + 4 chương + 5–8 câu Quiz kèm giải thích LaTeX + 5 Flashcard), dễ gây timeout giả và rơi về Offline NLP.
  - `gateways/gemini_gateway.py:68, 126-145`: Chỉ thử 2 lần với `time.sleep(1.5)` cố định cho 429/503, không đọc header `Retry-After`, không retry lỗi mạng tạm thời (`URLError`/timeout) hoặc `500/502/504`, và không fail-fast khi gặp `blockReason`/`SAFETY` (vẫn thử tiếp model thứ 2 gây tốn thời gian).
  - `gateways/gemini_gateway.py:185`: `full_text[:MAX_AI_TEXT_CHARS]` chỉ lấy 12.000 ký tự đầu — với giáo trình 20–30 trang, AI gần như chỉ thấy bìa, mục lục và Chương 1, bỏ lọt toàn bộ kiến thức giữa và cuối môn.
- **Giải pháp đề xuất:**
  - Bổ sung tham số `timeout: float` (mặc định `45.0`s cho `analyze_document`, `25.0`s cho `ask_tutor`, cho phép ghi đè qua `GEMINI_TIMEOUT_SECONDS`), cấu hình `maxOutputTokens` hợp lý trong `generationConfig` (ví dụ `6144` cho phân tích tài liệu, `1536` cho gia sư) để giảm rủi ro `MAX_TOKENS`.
  - Áp dụng retry tối đa 3 lần với exponential backoff + jitter (ví dụ `1.0s`, `2.5s`, tôn trọng header `Retry-After` với trần an toàn ≤ 5s) cho `429/500/502/503/504` và timeout tạm thời; fail-fast ngay không thử model dự phòng với `401/403/blockReason/SAFETY`.
  - Tạo hàm `sample_document_text(full_text: str, max_chars: int = MAX_AI_TEXT_CHARS) -> str` trong `gateways/document_extractor.py`: khi `len(full_text) > max_chars`, trích theo tỷ lệ **45% đầu – 30% giữa – 25% cuối**, cắt tại ranh giới đoạn/câu tự nhiên kèm nhãn phân tách `[... Lược bớt để tối ưu ngữ cảnh ...]`; cập nhật thông báo `trunc_note` trong `main.py:750` và badge UI cho đúng ngữ nghĩa ("đã lấy mẫu đầu–giữa–cuối").
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] `call_gemini_json` hỗ trợ tham số `timeout` tùy biến theo ngữ cảnh (`analyze_document` dùng ≥ 40s, `ask_tutor` dùng ≥ 20s) và vẫn giữ chữ ký tương thích ngược cho `ai_engine.call_gemini_json`.
  - [ ] Gặp HTTP `401`/`403` hoặc `blockReason`/`SAFETY`: dừng ngay sau 1 request (không sleep, không gọi model thứ 2).
  - [ ] Gặp HTTP `429`/`503`: retry có backoff (tôn trọng `Retry-After` nếu có), thành công ngay nếu lần retry trả `200`, hoặc rơi về Offline NLP kèm `ai_warning` rõ ràng nếu hết lượt.
  - [ ] Với văn bản dài 30.000 ký tự, `sample_document_text` trả chuỗi `<= MAX_AI_TEXT_CHARS` chứa đồng thời nội dung từ phần đầu, phần giữa và phần cuối tài liệu.
  - [ ] Không lộ `GEMINI_API_KEY` trong log lỗi hay URL (chỉ gửi qua header `x-goog-api-key`).

#### `OPT-02` [P0 · Sonnet] — Gán Boss riêng cho từng chương (node 1..4) khi upload & regenerate giáo trình
- **Vấn đề phát hiện trong codebase:**
  - `services/study_service.py:70-72` (`save_uploaded_realm`) và `services/study_service.py:150-152` (`regenerate_realm`): chỉ gán `custom_boss_id` cho `i == 0` (node 1), còn **node 2..4 giữ nguyên `n["boss_id"]` = `"dragon"`, `"hydra"`, `"titan"`** — là các Boss Giải tích 1 mặc định trong `boss_progress`. Kết quả: học viên tải giáo trình Vật lý/ML lên nhưng bấm đánh Boss Ải 2–4 lại gặp "Rồng Đạo Hàm" / "Hydra Tích Phân"!
  - `services/study_service.py:44`: `custom_boss_id = f"boss_{realm_id[:14].replace('-', '_')}"` có nguy cơ đụng độ khóa chính `(account_id, boss_id)` nếu 2 giáo trình trùng 14 ký tự đầu, làm `INSERT OR REPLACE` ghi đè Boss của môn trước.
- **Giải pháp đề xuất:**
  - Tạo hàm sinh `boss_id` không trùng lặp dựa trên slug + 6 ký tự hash của `realm_id` (VD: `boss_{slug[:10]}_{h6}_n{num}`), luôn bắt đầu bằng `boss_` để tương thích với lệnh dọn dẹp `DELETE FROM boss_progress ... AND boss_id LIKE 'boss_%'` trong `delete_realm`.
  - Trong cả `save_uploaded_realm` và `regenerate_realm`: khởi tạo/cập nhật bản ghi `boss_progress` riêng cho **từng node 1..N** (với `realm_id = realm_id`, `svg_type` đa dạng `slime/dragon/hydra/titan`, `name = node["boss_name"]`, `hp/reward` tăng tiến theo số thứ tự chương, `weakness`/`quote` gắn với nội dung chương đó), và gán đúng `node["boss_id"]` tương ứng.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Upload 1 giáo trình mới (ví dụ `ML_Notes.txt`): tất cả 4 node trong `realm_nodes` đều có `boss_id` bắt đầu bằng `boss_` và tồn tại bản ghi tương ứng trong `boss_progress` với `realm_id == new_realm_id`.
  - [ ] Không có node nào của giáo trình mới trỏ sang `slime`/`dragon`/`hydra`/`titan` mặc định của Giải tích 1.
  - [ ] Upload 2 giáo trình có 14 ký tự đầu giống nhau tạo ra các `boss_id` hoàn toàn tách biệt, không ghi đè nhau.
  - [ ] Chạy `regenerate_realm` cập nhật lại sạch sẽ toàn bộ Boss của môn đó; chạy `delete_realm` xóa sạch toàn bộ Boss `boss_*` của môn đó mà không ảnh hưởng môn khác.

#### `OPT-03` [P1 · Opus] — Offline Retrieval Fallback theo ngữ cảnh môn học cho `ask_gauss_tutor`
- **Vấn đề phát hiện trong codebase:**
  - `gateways/local_fallback_gateway.py:153-232`: `RuleBasedAIGateway.ask_tutor` hardcode 6 nhánh Giải tích (`cos(3x)`, `sin(x^2 + 1)`, `e^{3x}`, `e^(sin 2x)`, `từng phần`/`tích phân`, `giới hạn`/`lim`) cho mọi môn học. Thậm chí chuỗi con `"lim"` dễ khớp nhầm với từ tiếng Anh `"limit"`, `"preliminary"` ở môn khác.
  - `services/study_service.py:188-193`: Chỉ truyền `realm_summary` mà chưa truyền kho kiến thức cục bộ của môn (flashcards, quiz explanations, `raw_excerpt`, `nodes.quote`) cho nhánh fallback.
- **Giải pháp đề xuất:**
  - Mở rộng `ask_tutor` (có tham số tùy chọn `realm_context: Optional[Dict[str, Any]] = None` giữ 100% tương thích ngược chữ ký interface) để `StudyService.ask_gauss` truyền kèm `flashcards`, `questions` (`question`, `explanation`), `raw_excerpt`, `nodes` của môn hiện tại.
  - Ở `RuleBasedAIGateway.ask_tutor`:
    1. Chỉ kích hoạt các mẫu Giải tích nhanh khi câu hỏi thực sự chứa biểu thức/từ khóa Toán Giải tích khớp nguyên từ (word-boundary `\blim\b`, không bắt nhầm chuỗi con) và phù hợp môn hiện tại.
    2. Xây dựng bộ truy xuất cục bộ (tokenization Việt–Anh + loại stopword + chấm điểm Jaccard/BM25 nhẹ) tìm top 1–2 mục liên quan nhất từ `flashcards`, `questions`, `nodes`, `raw_excerpt`, `summary` của chính `realm` đang học.
    3. Nếu điểm tương đồng vượt ngưỡng tin cậy: trả câu giải thích có trích dẫn khái niệm + tách công thức LaTeX (`$...$`/`$$...$$`) vào mảng `formula`, trả `rewardable=True`.
    4. Nếu ngoài phạm vi dữ liệu (ví dụ `"quantum entanglement"` ở môn Giải tích): trả thông báo trung thực với `rewardable=False` (không cộng XP/Vàng).
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Khi không có `GEMINI_API_KEY`, hỏi về "Định luật II Newton" ở môn `vat-ly`, "Công thức Bayes" ở môn `xac-suat`, hoặc "Overfitting" ở giáo trình `ML_Notes.txt` mới upload → Gauss trả lời đúng kiến thức từ giáo trình đó (`rewardable=True`), không trả lời công thức Giải tích lạc đề.
  - [ ] Hỏi `"What is preliminary analysis?"` ở môn tiếng Anh không bị kích hoạt nhầm nhánh `"lim"`.
  - [ ] Hỏi câu ngoài phạm vi (`"quantum entanglement"`) vẫn trả `rewardable=False` và không cộng XP/Vàng (giữ PASS test #13).
  - [ ] Hỏi các công thức Giải tích kinh điển (`e^{3x}`, `cos(3x)`) ở môn `giai-tich-1` vẫn trả đúng công thức LaTeX.

#### `OPT-04` [P1 · Sonnet] — Cải tiến `local_analyze_document`: tách câu bảo vệ LaTeX/số thập phân & lọc từ khóa nhiễu
- **Vấn đề phát hiện trong codebase:**
  - `gateways/local_fallback_gateway.py:18`: `re.split(r"(?<=[.!?])\s+|\n+", cleaned_text)` cắt gãy số thập phân/ký hiệu toán (`3. 14`, `Ch. 2`, `VD.`, `Fig. 1`, `e.g.`, `i.e.`) và công thức LaTeX có dấu chấm/chấm than (`n!`).
  - `gateways/local_fallback_gateway.py:22-28`: Từ khóa quá ngắn như `"là"`, `"bằng"`, `"are"`, `"is a"`, `"is an"` đứng chung một nhóm với từ khóa định nghĩa mạnh, dễ bắt nhầm câu hội thoại rác (`"Đây là ví dụ..."`, `"There are many ways..."`) làm định nghĩa.
  - `gateways/local_fallback_gateway.py:85`: `correct_idx = q_id % 4` tạo quy luật lặp `B, C, D, A` dễ đoán mò.
- **Giải pháp đề xuất:**
  - Bước tiền xử lý trước khi tách câu: tạm thay thế block LaTeX (`$$...$$`, `$...$`), số thập phân (`\d+\.\d+`), và viết tắt học thuật phổ biến (`VD.`, `Ch.`, `TS.`, `PGS.`, `ThS.`, `Fig.`, `Eq.`, `Dr.`, `Prof.`, `e.g.`, `i.e.`, `vs.`, `et al.`) bằng placeholder an toàn, sau đó tách câu và khôi phục lại nguyên vẹn.
  - Chia từ khóa thành 2 tầng: **Tầng 1 (độ tin cậy cao)**: `được định nghĩa là`, `được gọi là`, `được cấu tạo`, `chính là`, `bao gồm`, `công thức`, `nguyên lý`, `đặc điểm`, `phân loại`, `is defined as`, `refers to`, `consists of`, `is known as`, `is called`, `includes`, `formula`; **Tầng 2 (bổ sung khi Tầng 1 < 5 cặp)**: `gọi là`, `ý nghĩa`, `thuộc về`, `bằng`, `là`, `means`, `is an`, `is a`, `are` kèm danh sách lọc chủ ngữ nhiễu (`đây`, `đó`, `này`, `nó`, `ta`, `chúng ta`, `kết quả`, `ví dụ`, `there`, `this`, `that`, `it`, `these`, `those`, `they`, `we`, `here`).
  - Tính `correct_idx` bằng hash ổn định của nội dung câu (`int(hashlib.sha256(term.encode()).hexdigest(), 16) % 4`) thay cho `q_id % 4`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Tài liệu chứa `VD. Gia tốc rơi tự do g = 9.81 m/s^2.`, `Ch. 2. Định lý $n! = n(n-1)!$`, `e.g. neural nets` không bị tách gãy câu tại dấu chấm/chấm than trong công thức hoặc viết tắt.
  - [ ] Câu nhiễu như `"Đây là một ví dụ rất đơn giản cho sinh viên."` hoặc `"There are many approaches in this book."` bị loại bỏ khi đã đủ câu định nghĩa chuẩn.
  - [ ] Tài liệu tiếng Việt và tiếng Anh hợp lệ (≥ 5 câu định nghĩa) vẫn sinh đủ 5–10 câu Quiz và Flashcard đạt chuẩn Pydantic `validate_ai_analysis`.
  - [ ] Vị trí đáp án đúng phân bố đa dạng thay vì lặp cứng `1, 2, 3, 0`.

---

### Nhóm 2 — Hiệu năng & Toàn vẹn dữ liệu

#### `OPT-05` [P0 · Carbon] — Hỗ trợ biến môi trường `STUDYBOSS_DB_PATH` để cô lập DB kiểm thử
- **Vấn đề phát hiện trong codebase:**
  - `repositories/sqlite_repo.py:21` cố định `DEFAULT_DB_FILE = Path(__file__).resolve().parent.parent / "studyboss.db"` và `database.py:29` khởi tạo `default_repo = SqliteDataRepository(DB_FILE)` cố định.
  - `test_smoke.py:29, 242` gọi `database.init_db(True)` làm **xóa trắng `studyboss.db` thật** của người dùng mỗi lần chạy test!
- **Giải pháp đề xuất:**
  - Trong `repositories/sqlite_repo.py`: thêm hàm `resolve_db_path() -> str` đọc `os.environ.get("STUDYBOSS_DB_PATH", "").strip()`, nếu có thì dùng đường dẫn đó (hỗ trợ cả `:memory:` lẫn file tạm), nếu không thì fallback về `DEFAULT_DB_FILE`.
  - `database.py` sử dụng `resolve_db_path()` khi khởi tạo `DB_FILE` và `default_repo`.
  - Trong `test_smoke.py`: tạo thư mục tạm bằng `tempfile.TemporaryDirectory()` và gán `os.environ["STUDYBOSS_DB_PATH"]` **trước khi import `database`/`main`**, tự dọn thư mục tạm khi kết thúc.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Chạy `python test_smoke.py` không tạo, không sửa và không xóa file `studyboss.db` ở thư mục gốc (hash/mtime của `studyboss.db` giữ nguyên 100%).
  - [ ] Khởi động `python main.py` khi không đặt `STUDYBOSS_DB_PATH` vẫn dùng `studyboss.db` mặc định như cũ.
  - [ ] Khi đặt `STUDYBOSS_DB_PATH=/path/to/custom.db`, toàn bộ đọc/ghi đều đi vào `custom.db` (tự tạo thư mục cha nếu cần).

#### `OPT-06` [P1 · Opus] — Tách truy vấn nhẹ (scoped queries) thay `get_full_state()` & bổ sung SQLite indexes
- **Vấn đề phát hiện trong codebase:**
  - Dù đã có `get_user_summary` và `get_schedule_only`, vẫn còn **11 vị trí** gọi `get_full_state()` toàn phần sau các API POST nhỏ:
    - `services/gameplay_service.py`: `boss_action` (L303), `arena_duel` (L355), `raid_attack` (L426), `raid_reset` (L454), `shop_buy` (L505), `claim_quest` (L587), `reset_quests` (L606), `unlock_map_node` (L656).
    - `services/study_service.py`: `save_uploaded_realm` (L102), `regenerate_realm` (L106 & L185 — gọi 2 lần!), `ask_gauss` (L189).
  - Thiếu các SQLite indexes quan trọng trong `repositories/sqlite_repo.py:645-646, 715-716`: mới có `idx_accounts_total_xp` và `idx_activity_acc_date`, chưa có index cho `questions(account_id, realm_id)`, `chat_messages(account_id, id)`, `flashcards(account_id, realm_id)`, `realm_nodes(account_id, realm_id, num)`, `boss_progress(account_id, realm_id)`, `activity_logs(account_id, event_type, meta_text)`.
  - Tiện dọn dòng code thừa `vn_weekdays` bị gán trùng ở `repositories/sqlite_repo.py:846-847`.
- **Giải pháp đề xuất:**
  - Bổ sung các phương thức truy vấn theo phạm vi vào `core/interfaces.py` (`DataRepository`) và `repositories/sqlite_repo.py`:
    - `get_boss_by_id(acc_id, boss_id)`
    - `get_leaderboard()` (chỉ đọc `accounts ORDER BY total_xp DESC` qua `_public_leaderboard_dto`)
    - `get_raid_state()` (chỉ đọc `raid_state WHERE id = 'main'`)
    - `get_quests(acc_id)` (chỉ đọc `account_quests`)
    - `get_shop_state(acc_id)` (chỉ đọc `shop_catalog` + `get_user_summary`)
    - `get_realm_detail(acc_id, realm_id, include_answers=False)` (chỉ đọc 1 `realm` cùng `nodes`/`questions`/`flashcards` của riêng môn đó)
  - Thay thế toàn bộ 11 lời gọi `get_full_state()` trong `GameplayService` và `StudyService` bằng các hàm scoped trên (giữ nguyên 100% cấu trúc JSON response cho các template hiện tại).
  - Thêm các `CREATE INDEX IF NOT EXISTS` ở cả nhánh tạo mới lẫn nhánh `else:` trong `init_schema()`:
    - `idx_questions_acc_realm ON questions(account_id, realm_id)`
    - `idx_chat_acc_id ON chat_messages(account_id, id DESC)`
    - `idx_activity_acc_type_meta ON activity_logs(account_id, event_type, meta_text)`
    - `idx_flashcards_acc_realm ON flashcards(account_id, realm_id)`
    - `idx_nodes_acc_realm ON realm_nodes(account_id, realm_id, num)`
    - `idx_boss_acc_realm ON boss_progress(account_id, realm_id)`
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Không còn lời gọi `get_full_state()` nào trong `services/gameplay_service.py` và `services/study_service.py`.
  - [ ] Kiểm tra `PRAGMA index_list(...)` xác nhận toàn bộ các index mới đều tồn tại trên cả DB tạo mới lẫn DB nâng cấp từ bản cũ.
  - [ ] `EXPLAIN QUERY PLAN` cho truy vấn `questions`, `chat_messages`, `activity_logs` đều dùng `SEARCH ... USING INDEX` thay vì `SCAN`.
  - [ ] Tất cả response JSON của các API POST giữ nguyên schema, không làm gãy bất kỳ trang HTML nào.

#### `OPT-07` [P1 · Sonnet] — Cập nhật `streak` động theo ngày hoạt động & đồng bộ UI chuỗi ngày
- **Vấn đề phát hiện trong codebase:**
  - Cột `accounts.streak` chỉ được gán cứng khi seed/tạo tài khoản, chưa bao giờ tăng khi học viên hoàn thành Quiz/Boss/Flashcard/Lịch học trong ngày mới, cũng không ghi nhận ngày đóng băng khi dùng `use_freeze()`.
  - `templates/quests.html:49-57` hardcode 7 ô chuỗi ngày T2–CN (cố định T4 là băng, T6 là Hôm nay).
- **Giải pháp đề xuất:**
  - Thêm 2 cột `last_active_date TEXT DEFAULT ''` và `last_freeze_date TEXT DEFAULT ''` vào bảng `accounts` (kèm lệnh kiểm tra `PRAGMA table_info(accounts)` + `ALTER TABLE` an toàn nếu nâng cấp DB cũ).
  - Tạo hàm `update_streak_on_activity(cur, acc_id, today)` gọi tự động trong `log_activity()`:
    - Nếu `last_active_date == today`: giữ nguyên `streak` (đã ghi nhận hôm nay).
    - Nếu `last_active_date == yesterday` hoặc `last_freeze_date == yesterday`: `streak += 1`, `last_active_date = today`.
    - Nếu cách > 1 ngày: nếu khoảng cách đúng 2 ngày và `freeze_count > 0` có thể giữ/tăng hoặc reset `streak = 1` nếu không có đóng băng, rồi cập nhật `last_active_date = today`.
  - Cập nhật `use_freeze()`: ghi `last_freeze_date = today` (chặn bấm đóng băng trùng nhiều lần trong cùng 1 ngày gây lãng phí vật phẩm).
  - Truyền danh sách trạng thái 7 ngày thực tế trong tuần (`week_streak_days`, tính từ `activity_logs` + `last_freeze_date`) để render động trong `templates/quests.html`, và cập nhật `.global-streak-val` trong `updateGlobalUserStats()` (`templates/base.html`).
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Tài khoản có `last_active_date = hôm qua` khi làm 1 hoạt động hôm nay (quiz/flashcard/boss/calendar) tự động tăng `streak` thêm `+1` và cập nhật `last_active_date = hôm nay`.
  - [ ] Làm hoạt động thứ 2 trong cùng ngày không tăng `streak` lặp lại.
  - [ ] Tài khoản bỏ học quá 1 ngày không có đóng băng sẽ reset `streak` về `1` khi học lại; nếu hôm qua có dùng đóng băng (`last_freeze_date = hôm qua`) thì chuỗi được bảo toàn và tăng tiếp.
  - [ ] Gọi `/api/freeze/use` lần 2 trong cùng ngày trả thông báo hợp lý và không trừ thêm `freeze_count`.
  - [ ] Lưới 7 ngày trên `/quests` phản ánh đúng ngày thực tế trong tuần hiện tại.

#### `OPT-08` [P1 · Carbon] — Đồng bộ hợp đồng `api_arena_duel` & xác thực `question_id`
- **Vấn đề phát hiện trong codebase:**
  - `main.py:259`: `ArenaDuelRequest.answers` chấp nhận `min_length=1, max_length=5`, nhưng `services/gameplay_service.py:319, 336` cắt cứng `answers[:3]` — âm thầm bỏ qua câu 4 và câu 5!
  - `services/gameplay_service.py:337-342`: Nếu client gửi `question_id` không tồn tại (`ver is None`), server không trả lỗi mà vẫn cộng `+20` điểm cho người chơi.
- **Giải pháp đề xuất:**
  - Dùng hằng số dùng chung `MAX_DUEL_ROUNDS = 3` (khớp luật đấu 3 hiệp hiển thị trên `templates/arena.html:95`) cho cả `ArenaDuelRequest` (`max_length=3`) lẫn `GameplayService.arena_duel` (chấm toàn bộ `answers` nhận được, không slice ngầm `[:3]`).
  - Trong `arena_duel`, nếu `ver is None` (câu hỏi không tồn tại hoặc không thuộc tài khoản), trả ngay HTTP `404` (`"Không tìm thấy câu hỏi hợp lệ cho hiệp đấu!"`).
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Gửi payload > 3 câu trả lời tới `/api/arena/duel` bị Pydantic từ chối rõ ràng (`422`), không cắt ngầm.
  - [ ] Gửi 1–3 câu hợp lệ khác nhau được chấm đủ 100% số câu gửi lên.
  - [ ] Gửi `question_id` không tồn tại trong `/api/arena/duel` trả HTTP `404` và không ghi nhận trận đấu hay thưởng XP/Vàng.

---

### Nhóm 3 — Lỗi thực tế ở Frontend Templates

#### `OPT-09` [P0 · Carbon] — Sửa lỗi dán trùng `dismissQuickstart()` & nút cứng ở `dashboard.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/dashboard.html:228-236`: Đoạn kiểm tra `localStorage` và khai báo `function dismissQuickstart()` bị dán trùng vào bên trong thân hàm `claimQuest(id)` (trong khi đã có bản gốc ở dòng 242–250).
  - `templates/dashboard.html:65`: Nút `<a href="/realm">Vào Giải tích 1</a>` viết cứng tên môn dù người dùng đã xóa `giai-tich-1` hoặc đang có 0 giáo trình.
  - `claimQuest(id)` thiếu `try/catch` và không vô hiệu hóa nút khi đang gửi request.
- **Giải pháp đề xuất:**
  - Xóa hoàn toàn đoạn dán thừa dòng 228–236 bên trong `claimQuest(id)`; bọc `claimQuest` bằng `try/catch` và khóa nút tạm thời.
  - Đổi nút dòng 65 thành liên kết động tới `data.realms[0]` nếu danh sách không rỗng (`Vào {{ data.realms[0].name }}`), hoặc ẩn nút khi `data.realms|length == 0`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Trong `templates/dashboard.html`, `function dismissQuickstart()` chỉ xuất hiện đúng 1 lần ở phạm vi top-level script.
  - [ ] Bấm nhận thưởng nhiệm vụ trên Dashboard cập nhật mượt danh sách nhiệm vụ + vàng/XP, không lỗi JS console ngay cả khi mạng chập chờn.
  - [ ] Khi xóa hết giáo trình (0 realms), Dashboard hiển thị trạng thái rỗng sạch sẽ và không còn nút cứng "Vào Giải tích 1".

#### `OPT-10` [P0 · Sonnet] — Sửa rò rỉ event listener & vẽ động đường dẫn SVG ở `map.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/map.html:164`: Bên trong `unlockSelectedNode()` gọi `document.addEventListener('click', ...)` lặp lại mỗi lần mở khóa ải, gây rò rỉ listener và gọi `selectMapNode()` nhiều lần trên 1 cú click!
  - `templates/map.html:41-65`: SVG vẽ cứng 5 đường mũi tên cho 6 nút của Giải tích 1; khi chuyển sang môn upload (4 chương) hoặc Xác suất/Vật lý (4 chương), 2 mũi tên cuối dư thừa trỏ vào khoảng trống. Khi có 0 giáo trình (`NODES = []`), popover hiển thị dữ liệu cứng "Hydra Tích Phân đang chờ".
- **Giải pháp đề xuất:**
  - Xóa dòng `document.addEventListener('click', ...)` thừa bên trong `unlockSelectedNode()` (giữ duy nhất 1 delegation listener ở ngoài); thêm `try/catch` và guard `if (!n) return;`.
  - Tính toán tọa độ các node động theo `N = NODES.length` (phân bố đều theo chiều ngang với độ uốn lượn sóng mềm mại cho 1..10 node) và sinh động chính xác `N - 1` đường cong Bezier SVG nối từ tâm node `i` sang node `i + 1` (tô màu vàng cho chặng đã mở/hoàn thành, màu tím mờ cho chặng đang khóa).
  - Khi `NODES.length === 0`, ẩn SVG map và hiển thị thông báo trống kèm nút quay lại `/dashboard` để tải giáo trình.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Mở khóa ải 3 lần liên tiếp: `selectMapNode()` chỉ chạy đúng 1 lần cho mỗi cú click vào node.
  - [ ] Môn 6 chương vẽ đúng 5 mũi tên nối khớp 6 nút; môn 4 chương (upload mới / Vật lý / Xác suất) vẽ đúng 3 mũi tên nối khớp 4 nút, không dư mũi tên lơ lửng.
  - [ ] Truy cập `/map` khi có 0 giáo trình không lỗi JS và hiển thị giao diện trạng thái trống thân thiện.

#### `OPT-11` [P0 · Opus] — Sửa toàn diện `boss.html` & `boss_phase2.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/boss.html`:
    - Dòng 40: `(current_boss.hp / current_boss.max_hp * 100)|int` có nguy cơ chia cho `0` hoặc lỗi thuộc tính khi `current_boss` rỗng.
    - Dòng 124: `#dmg-popup` hiển thị cố định `-150` mọi lúc, kể cả chưa đánh hoặc đánh sai.
    - Dòng 174 & 197: `QUESTIONS[qIdx % QUESTIONS.length]` ném `TypeError` khi `QUESTIONS` rỗng (`q` là `undefined`, truy cập `q.id` crash nút `heal`/`reset`/`revive`).
    - Dòng 257–262: Bộ đếm 18s giảm về `0` rồi đứng im, không có xử lý hết giờ và không tạm dừng khi trận đã kết thúc.
  - `templates/boss_phase2.html` & `services/gameplay_service.py`:
    - Dòng 16–18 & 169–189: Cho phép bấm `fifty`/`skip` làm **trừ mất vật phẩm trong DB** nhưng không hề có tác dụng gì ở Pha 2; đồng thời thiếu hiển thị số tim người chơi và nút `⛺ Hồi sinh` khi về 0 tim.
    - Dòng 51–81 & `services/gameplay_service.py:19`: Hardcode 4 cặp đạo hàm Giải tích (`SERVER_PHASE2_PAIRS = {0: 0, 1: 1, 2: 2, 3: 3}`) cho mọi Boss của mọi môn học!
- **Giải pháp đề xuất:**
  - **`boss.html`**:
    - Bảo vệ mẫu Jinja2: `{% set boss_max_hp = current_boss.max_hp or 1 %}` (áp dụng cho cả `boss_phase2.html`).
    - Guard `const q = QUESTIONS.length > 0 ? QUESTIONS[qIdx % QUESTIONS.length] : null;` và chỉ gửi `question_id` khi có `q` (cho phép `heal`/`reset`/`revive` vẫn hoạt động ngay cả khi `QUESTIONS` rỗng).
    - Ẩn `#dmg-popup` mặc định (`opacity-0`), chỉ bật animation hiển thị `-${data.damage}` (màu vàng) khi đánh trúng hoặc `-1 ❤️` (màu đỏ) khi đánh trượt, rồi ẩn lại sau 900ms.
    - Xử lý hết giờ 18s: khi `timeLeft === 0` (và còn câu hỏi, Boss HP > 0, player hearts > 0, không đang gửi request), hiển thị cảnh báo hết giờ, chuyển sang câu hỏi mới (hoặc gửi lượt hết giờ minh bạch) và reset đồng hồ 18s; tạm dừng timer khi hết tim hoặc hạ xong Boss.
    - Bọc `attackBoss()` và `useBossItem()` trong `try/catch` + biến khóa `bossBusy` chống double-click.
  - **`boss_phase2.html` + Backend (`main.py`, `services/gameplay_service.py`)**:
    - Xây dựng hàm sinh bộ 4 cặp ghép động ở server từ `flashcards` của môn gắn với Boss (rút gọn `front` ↔ `back` an toàn LaTeX, xáo trộn cột phải theo thứ tự deterministic theo `(account_id, boss_id)` mà **không lộ ánh xạ đúng ra HTML** — mỗi nút cột phải chỉ mang mã token/index đã xáo trộn để server đối chiếu); chỉ fallback sang 4 cặp đạo hàm mẫu khi môn là `giai-tich-1` hoặc có ít hơn 4 flashcard.
    - Bổ sung thanh Tim & nút `⛺ Hồi sinh` cho `boss_phase2.html`.
    - Cho `fifty` và `skip` ở Pha 2: triển khai tác dụng thực tế (VD: `fifty` trả `hint_pair` gợi ý 1 cặp chưa ghép trên server mà không trừ oan nếu đã ghép xong; hoặc chặn/vô hiệu hóa rõ ràng cả ở UI lẫn backend khi `mode == "phase2"` để tuyệt đối không trừ vật phẩm vô ích). Khuyến nghị **chặn `skip` ở Pha 2 (ẩn nút + backend trả 400 không trừ đồ)** và **làm `fifty` thành Gợi ý 1 cặp đúng trên server** (từ chối nếu đã khớp hết 4 cặp).
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Truy cập `/boss` khi 0 realms / `QUESTIONS` rỗng không ném lỗi JS; các nút `heal`/`reset`/`revive` không crash.
  - [ ] `#dmg-popup` ẩn lúc mới vào trang, chỉ hiện đúng sát thương thực nhận từ server khi đánh trúng/trượt.
  - [ ] Hết 18 giây ở Pha 1 có xử lý rõ ràng (không đứng chết tại `00:00`), dừng đếm khi Boss HP = 0 hoặc người chơi 0 tim.
  - [ ] Ở `/boss-phase2`, chọn Boss của môn khác (VD: giáo trình mới upload có ≥ 4 flashcard) hiển thị 4 cặp ghép lấy từ chính môn đó, **không lộ đáp án ghép đúng trong HTML nguồn**.
  - [ ] Ở `/boss-phase2`, không thể bấm vật phẩm gây trừ kho đồ mà không có hiệu ứng; hiển thị đủ số tim và nút hồi sinh khi còn 0 tim.

#### `OPT-12` [P1 · Carbon] — Cập nhật bảng đóng góp sát thương & nhật ký trận ở `raid.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/raid.html:122-161`: `sendRaidStrike()` bỏ qua `json.leaderboard` mà server đã trả về — bảng `#raid-contrib-list` bị đứng yên cho tới khi F5.
  - `templates/raid.html:173-183`: `resetTitanRaid()` chỉ cập nhật thanh HP mà không làm mới `#raid-logs-box` từ `json.raid_boss.logs`.
  - Thiếu `try/catch` và khóa chống bấm đúp trên cả 2 hàm.
- **Giải pháp đề xuất:**
  - Tách 2 hàm render DOM thuần an toàn (`textContent`, chống XSS): `renderRaidLogs(logs)` và `renderRaidContributors(leaderboard, myUserId)`.
  - Gọi `renderRaidContributors(json.leaderboard)` + `renderRaidLogs(json.raid_boss.logs)` trong `sendRaidStrike()`, và gọi `renderRaidLogs(json.raid_boss.logs)` trong `resetTitanRaid()`.
  - Bọc cả 2 hàm trong `try/catch` với biến khóa `raidBusy`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Sau mỗi đòn đánh Titan thành công, `#raid-contrib-list` tự cập nhật số sát thương & thứ tự đóng góp ngay lập tức không cần reload.
  - [ ] Sau khi Admin (hoặc người chơi lúc HP = 0) bấm `resetTitanRaid()`, cả thanh HP lẫn `#raid-logs-box` đều được làm mới đồng bộ.
  - [ ] Lỗi mạng không làm treo nút đáp án và hiển thị toast thông báo rõ ràng.

#### `OPT-13` [P1 · Sonnet] — Chuẩn hóa `safeApiFetch`, guard mảng rỗng `flashcard.html` & đồng bộ lỗi/trạng thái ở `quiz/realm/gauss`
- **Vấn đề phát hiện trong codebase:**
  - `templates/flashcard.html:81-92`: `flipCard()` thiếu kiểm tra `if (!CARDS || CARDS.length === 0) return;` (click vào thẻ khi rỗng gây `TypeError`); `rateCard()` (L94-110) thiếu `try/catch` và khóa in-flight; dòng 28 dùng cứng `data.quests[3]` dễ lỗi chỉ số nếu thứ tự nhiệm vụ thay đổi.
  - `templates/realm.html:116-151`: `deleteThisRealm()` và `regenerateRealmAI()` thiếu `try/catch` — nếu `fetch` lỗi mạng hoặc server trả non-JSON, `#btn-regen-ai` bị kẹt `disabled = true` vĩnh viễn! Ngoài ra, sau `regenerateRealmAI()` thành công không cập nhật lại danh sách chương/số lượng Quiz & Flashcard trên DOM; dòng 23–24, 83 dùng `(realm.quiz_bank or data.quiz_bank)|length` dễ hiện sai số lượng của môn khác nếu môn hiện tại rỗng.
  - `templates/quiz.html:109-194`: Cần vô hiệu hóa trực quan các nút đáp án khi `answerPending = true` và khôi phục sạch sẽ khi lỗi, đồng thời parse JSON an toàn khi server trả HTTP 500/429.
  - `templates/gauss.html:138, 162`: Luôn hiện `(+15 XP · +10 🪙)` kể cả khi `reply.rewardable === false`; thiếu khóa nút Gửi khi AI đang trả lời.
- **Giải pháp đề xuất:**
  - Thêm hàm dùng chung `async function safeApiFetch(url, options)` trong `templates/base.html` (Vanilla JS 100% offline): xử lý `try/catch`, kiểm tra content-type trước `res.json()`, trả object chuẩn `{ok, status, data, message}`.
  - Áp dụng `safeApiFetch` + `finally` mở khóa nút cho `flashcard.html`, `quiz.html`, `realm.html`, `gauss.html` (và các form/nút chính trong `base.html`, `calendar.html`, `quests.html`, `shop.html`, `arena.html`).
  - `flashcard.html`: thêm guard rỗng đầu `flipCard()`, tra cứu nhiệm vụ `q4` theo `id == 'q4'` thay vì index `[3]`.
  - `realm.html`: bọc `try/catch/finally` khôi phục `btn-regen-ai`, sửa bộ đếm dùng trực tiếp `realm.quiz_bank|length` & `realm.flashcards|length`, và tự động đồng bộ/reload nhẹ vùng chương sau khi regenerate thành công.
  - `gauss.html`: chỉ hiển thị `(+15 XP · +10 🪙)` khi `r.rewardable === true`; khóa input/nút gửi trong lúc chờ phản hồi và mở lại trong `finally`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Ở `/flashcard` khi có 0 thẻ, click lật thẻ hoặc bấm đánh giá không phát sinh lỗi console.
  - [ ] Giả lập tắt server/ngắt mạng rồi bấm nút ở `/realm` (Regenerate), `/flashcard`, `/quiz`, `/gauss` → hiển thị toast lỗi thân thiện và **không có nút nào bị kẹt `disabled`/`locked`**.
  - [ ] Ở `/gauss`, khi hỏi câu không đủ dữ liệu (`rewardable=false`), bong bóng trả lời và toast **không** ghi `(+15 XP · +10 🪙)`.

#### `OPT-14` [P1 · Sonnet] — Cá nhân hóa động khung "Gauss nhớ" & 3 câu luyện mẫu trên `gauss.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/gauss.html:11-16`: 3 dòng trong khung **"GAUSS NHỚ RẰNG BẠN"** bị hardcode hoàn toàn về Giải tích (`Sai 4 lần quy tắc chuỗi...`).
  - `templates/gauss.html:46-61`: 3 nút câu hỏi luyện nhanh bị hardcode 3 bài đạo hàm Giải tích cho mọi môn học.
- **Giải pháp đề xuất:**
  - Trong `repositories/sqlite_repo.py` & `main.py` (`gauss_view`): truy vấn thực tế từ bảng `questions` của `active_realm.id`:
    - **Điểm cần củng cố:** top câu có `wrong_attempts > 0` sắp xếp theo `wrong_attempts DESC` (hiển thị tên chương/câu hỏi và số lần sai thực tế).
    - **Điểm đã vững:** top câu có `solved = 1 AND wrong_attempts = 0`.
    - Nếu học viên chưa làm câu nào trong môn đó, hiển thị trạng thái trung thực: *"Chưa có lỗi sai nào trong môn {{ active_realm.name }} — hãy làm Quiz để Gauss ghi nhớ điểm yếu của bạn!"*.
  - Sinh **3 nút câu luyện nhanh** động từ `active_realm.quiz_bank` (ưu tiên câu có `in_dungeon=True` trước, rồi đến các câu chưa giải, tối đa 3 câu) kèm nhãn độ khó/chương tương ứng.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Làm sai 1 câu ở môn `xac-suat` (hoặc môn mới upload) → vào `/gauss?realm_id=...` thấy ngay câu/chương vừa làm sai xuất hiện trong khung **"GAUSS NHỚ RẰNG BẠN"** với số lần sai chính xác.
  - [ ] 3 nút câu hỏi luyện nhanh trên `/gauss?realm_id=vat-ly` hoặc giáo trình upload hiển thị đúng câu hỏi thuộc môn đó (không còn cứng `cos(3x)`/`sin(x^2+1)`/`e^(sin 2x)`).
  - [ ] Khi có 0 giáo trình, `/gauss` vẫn render HTTP `200` sạch sẽ, không lỗi template.

#### `OPT-15` [P2 · Sonnet] — Chọn câu hỏi thích ứng thực sự trên `adaptive.html`
- **Vấn đề phát hiện trong codebase:**
  - `templates/adaptive.html:6, 71-79`: Chữ phụ đề hardcode `"Quiz Ch.3 · Tích phân"`, còn logic JS chỉ lấy tuần tự `AD_QUESTIONS[adIdx % AD_QUESTIONS.length]` bắt đầu từ `adIdx = 3` — chưa hề ưu tiên câu từng làm sai (`wrong_attempts > 0`) hay chọn câu theo bậc `difficulty` (1..5).
- **Giải pháp đề xuất:**
  - Bổ sung bộ chọn môn học (`realm_id`) trên `/adaptive` và gắn metadata thích ứng (`in_dungeon`, `wrong_attempts`, `solved`, `tier` 1..5 ước lượng theo độ dài/chương/tỷ lệ sai) cho mỗi câu trong `adaptive_pool` (vẫn cắt sạch `correct`/`explanation`).
  - Triển khai thuật toán chọn câu hỏi kế tiếp (`pickNextAdaptiveQuestion(adaptiveState, pool, recentIds)`):
    - Tránh lặp lại câu vừa làm (trừ khi môn chỉ có 1 câu).
    - Nếu `streak_wrong >= 1` hoặc có câu trong Hầm ngục (`in_dungeon === true`) ở mức khó thấp/trung bình → ưu tiên chọn câu từng làm sai để củng cố.
    - Nếu `difficulty >= 4` → ưu tiên câu chưa giải (`!solved`) có `tier` cao nhất.
    - Cập nhật trạng thái `solved` / `in_dungeon` ngay trên `pool` sau mỗi kết quả từ `/api/quiz/answer` và bọc `fetch` bằng `safeApiFetch`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] Trả lời sai câu X → hệ thống đánh dấu `in_dungeon = true` và ưu tiên đưa câu X (hoặc câu cùng mức độ phù hợp) lên luyện lại khi độ khó giảm/ôn củng cố, không chỉ duyệt vòng tròn `adIdx++`.
  - [ ] Khi đạt chuỗi đúng cao (`difficulty >= 4`), câu chưa giải có độ khó cao được ưu tiên xuất hiện trước câu đã giải.
  - [ ] Đổi môn trên `/adaptive?realm_id=...` cập nhật đúng tên môn & ngân hàng câu hỏi (không còn cứng `"Quiz Ch.3 · Tích phân"`).

---

### Nhóm 4 — Độ phủ kiểm thử (`pytest` + `test_smoke.py`)

#### `OPT-16` [P0 · Sonnet] — Mở rộng bộ kiểm thử tự động `pytest` trên DB cô lập
- **Vấn đề phát hiện trong codebase:**
  - Hiện chỉ có `test_smoke.py` (19 kịch bản tuần tự, ghi đè DB thật) và `tests/test_architecture.py` (6 unit test cơ bản).
  - Thiếu hoàn toàn kiểm thử tự động cho: các mã lỗi/trạng thái thực tế của Gemini REST API, `sanitize_latex`, Boss 0 tim + hồi sinh, Boss Pha 2, Arena Duel biên, phân quyền Raid reset, trạng thái xóa sạch 0 realms, và streak động.
- **Giải pháp đề xuất:**
  - Tạo `tests/conftest.py` cấu hình fixture `isolated_app` (dùng `tmp_path` + `STUDYBOSS_DB_PATH` + reset rate limiter giữa các test) đảm bảo chạy `pytest -v` nhanh, độc lập, không đụng `studyboss.db`.
  - Tạo 3 module test mới trong `tests/`:
    1. `tests/test_ai_gateway.py`:
       - Mock `urllib.request.urlopen` kiểm thử đầy đủ `call_gemini_json`: `200` (JSON chuẩn + JSON bọc ```` ```json ````), `401`/`403` (fail-fast 1 call), `429` & `503` (retry thành công ở lần 2 + fallback khi cạn retry), `finishReason="MAX_TOKENS"`, `finishReason="SAFETY"` / `promptFeedback.blockReason`, JSON lỗi cú pháp / schema sai kiểu, và timeout mạng (`URLError`).
       - Unit test `sanitize_latex` & `sanitize_obj` (`\x0c`/`\x09`/`\x08`, `\\frac` → `\frac`, dict/list lồng nhau, giá trị `None`/số).
       - Unit test `sample_document_text` (đầu–giữa–cuối) & `RuleBasedAIGateway` (tách câu bảo vệ LaTeX/số thập phân, lọc nhiễu `"là"/"are"`, Gauss retrieval đa môn).
    2. `tests/test_gameplay_flows.py`:
       - **Boss Pha 1:** giảm tim về `0` → bị chặn đánh (`400`); kiểm tra `revive` bị từ chối khi còn `heal`, sau khi dùng hết `heal` thì `revive` hồi `2` tim; kiểm tra `fifty` luôn trả 2 đáp án sai (không bao giờ trả `correct_idx`), `skip` trừ kho đồ; hạ Boss (`hp=0`) thưởng full lần đầu + hoàn thành `q2` + mở trạng thái `done` cho node, đánh lại sau `reset` chỉ nhận thưởng farm (`60 XP / 30 🪙`).
       - **Boss Pha 2:** nối đúng cặp trừ `70 HP/cặp`, nối trùng trả `400`, nối sai mất `1 ❤️`, xác thực bộ cặp động theo môn không lộ đáp án ra HTML, kiểm tra `fifty`/`skip` không trừ oan vật phẩm.
       - **Arena Duel:** chặn tự đấu (`400`), chặn trùng `question_id` (`400`), chặn > 3 câu (`422`), chặn `question_id` không tồn tại (`404`), chặn replay `match_id` (`409`), kiểm tra cộng điểm thắng/thua.
       - **Raid Reset phân quyền:** `guest` (`is_admin=0`) gọi `/api/raid/reset` khi `hp > 0` → `403`; `peter` (`is_admin=1`) gọi → `200` + `round_id` mới; `guest` gọi khi `hp == 0` → `200` được phép.
       - **Streak động:** kiểm tra tăng streak qua ngày kế tiếp, không tăng lặp trong ngày, và bảo vệ bằng `use_freeze`.
    3. `tests/test_empty_state_and_security.py`:
       - Xóa sạch toàn bộ 3 giáo trình mẫu (0 realms) → gửi `GET` tới toàn bộ 15+ route trang (`/`, `/dashboard`, `/realm`, `/map`, `/quiz`, `/flashcard`, `/boss`, `/boss-phase2`, `/adaptive`, `/gauss`, `/arena`, `/raid`, `/stats`, `/weekly-summary`, `/quests`, `/calendar`) đều trả HTTP `200` không lỗi 500; kiểm tra `/api/ai/regenerate-realm` trả `422` an toàn và `/api/gauss/ask` trả `200` an toàn.
       - Kiểm tra hồi quy bảo mật: `DEV_MODE=0`, HMAC cookie giả, CSRF Origin, không lộ `GEMINI_API_KEY` hay `"correct":` trong HTML, không chèn CDN mới ngoài cơ chế offline fallback hiện có.
  - Giữ `test_smoke.py` chạy độc lập (đã dùng DB tạm theo `OPT-05`) để tương thích lệnh bảo vệ đồ án `python test_smoke.py`.
- **Tiêu chí nghiệm thu (Acceptance Criteria):**
  - [ ] `pytest -v` (bao gồm cả `tests/test_architecture.py` và 3 file test mới) đạt 100% PASS với thời gian chạy < 15 giây (mock toàn bộ sleep/network).
  - [ ] `python test_smoke.py` đạt 100% PASS và không thay đổi `studyboss.db` thật.
  - [ ] Mọi kịch bản yêu cầu (Gemini 200/401/429/503/MAX_TOKENS/SAFETY/JSON lỗi, `sanitize_latex`, Boss 0 tim + hồi sinh, Boss Pha 2, Arena Duel, Raid reset phân quyền, 0 realms) đều có test case tường minh và assert chặt chẽ.

---

## 5. Lộ trình thực thi khuyến nghị (4 Sóng triển khai)

1. **Sóng 1 — An toàn dữ liệu & Hồi quy (`P0` nền tảng):** `OPT-05` (`STUDYBOSS_DB_PATH`) → `OPT-09` (`dashboard.html`) → `OPT-10` (`map.html`).
2. **Sóng 2 — Lõi AI & Boss đa môn (`P0` nghiệp vụ lõi):** `OPT-01` (Gemini timeout/backoff + lấy mẫu đầu–giữa–cuối) → `OPT-02` (Boss riêng cho node 1..4) → `OPT-11` (`boss.html` & `boss_phase2.html`).
3. **Sóng 3 — Hiệu năng, Streak & Cá nhân hóa (`P1`):** `OPT-06` (scoped queries + SQLite indexes) → `OPT-07` (streak động) → `OPT-08` (Arena Duel) → `OPT-03` & `OPT-04` (Gauss retrieval + Offline NLP) → `OPT-12`, `OPT-13`, `OPT-14` (Frontend resilience & Gauss động).
4. **Sóng 4 — Thích ứng & Khóa chất lượng (`P2` + `P0` QA):** `OPT-15` (`adaptive.html`) → `OPT-16` (bộ `pytest` đầy đủ + chạy lại `python test_smoke.py` & `python -m unittest -v`).
