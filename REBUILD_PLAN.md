# StudyBoss 3.1 — Kế Hoạch Tái Thiết Lập Đồng Bộ (Backend/AI & UI/UX)

> **Phạm vi tài liệu**: Phân tích tĩnh toàn bộ codebase StudyBoss 3.1 (Graphify Dependency Audit) và lập lộ trình tái thiết lập đồng bộ theo quy trình phân rã tác vụ an toàn (Superpowers Execution Plan).
> **Trạng thái baseline kiểm thử**: `python -m pytest -q` → **38 passed** (8.76s).

---

## 1. Phân Tích Đồ Thị Phụ Thuộc Hiện Tại (Graphify Audit)

### 1.1. Sơ Đồ Phụ Thuộc Hiện Tại (As-Is Dependency Graph)

```mermaid
flowchart TB
    subgraph UI["Tầng Web UI (22 Templates — 0 Partials)"]
        T_BASE["templates/base.html<br/>(940L · 10 scripts · 8 fetch · 32 onclick)"]
        T_CORE["6 Màn hình lõi<br/>landing / dashboard / realm / quiz / boss / gauss"]
        T_SUB["15 Màn hình phụ<br/>login / onboarding / boss_phase2 / map / flashcard<br/>arena / raid / adaptive / shop / quests / calendar<br/>stats / weekly_summary / notifications / design_system"]
        T_CORE --> T_BASE
        T_SUB --> T_BASE
    end

    subgraph ENTRY["Tầng Entrypoint & Facades"]
        MAIN["main.py (1,036L)<br/>22 Page Routes + 28 API Routes<br/>22 Pydantic Models + RateLimiter<br/>+ 12 raw SQL .execute()"]
        DB_FAC["database.py (78L)<br/>Backward-compat Facade"]
        AI_FAC["ai_engine.py (105L)<br/>Backward-compat Facade"]
    end

    subgraph SVC["Tầng Service (Gắn cứng SQLite)"]
        GP_SVC["services/gameplay_service.py (703L)<br/>65 raw SQL .execute() · 8x get_full_state()"]
        ST_SVC["services/study_service.py (251L)<br/>20 raw SQL .execute() · 3x get_full_state()"]
    end

    subgraph CORE["Tầng Core (Interfaces & Helpers)"]
        IFACE["core/interfaces.py (66L)<br/>AIGateway(3m), DataRepository(5m), DocumentExtractor(1m)"]
        SEC["core/security.py (122L)"]
        AICFG["core/ai_config.py (160L)"]
        PROG["core/progression.py (38L)"]
        ENV["core/env_loader.py (63L)"]
    end

    subgraph GW["Tầng AI Gateways (Liên kết chéo)"]
        GEM["gateways/gemini_gateway.py (640L)"]
        OAI["gateways/openai_compatible.py (162L)"]
        OLL["gateways/ollama_gateway.py (317L · UTF-8 BOM)"]
        LOC["gateways/local_fallback_gateway.py (688L)"]
        RAG["gateways/rag_retriever.py (530L)"]
        SCH["gateways/schemas.py (523L)"]
        QAT["gateways/quiz_quality_gate.py (249L)"]
        EXT["gateways/document_extractor.py (165L)"]
    end

    subgraph REPO["Tầng Storage (God Repository)"]
        SQLITE["repositories/sqlite_repo.py (1,457L)<br/>Schema + Hardcoded Seed + Analytics<br/>+ get_full_state (11+ queries)"]
    end

    subgraph TESTS["Tầng Tests (38 tests)"]
        T_ARCH["tests/test_architecture.py (128L)"]
        T_GAME["tests/test_ai_and_gameplay.py (964L)"]
        T_RAG["tests/test_gauss_rag_and_memory.py (300L)"]
        T_SMK["test_smoke.py (272L)"]
    end

    T_CORE -. "fetch('/api/*')" .-> MAIN
    T_SUB -. "fetch('/api/*')" .-> MAIN
    T_BASE -. "8x fetch('/api/*')" .-> MAIN

    MAIN --> DB_FAC
    MAIN --> AI_FAC
    MAIN --> GP_SVC
    MAIN --> ST_SVC
    MAIN --> SQLITE
    MAIN --> GEM
    MAIN --> OLL
    MAIN --> LOC
    MAIN --> EXT
    MAIN --> SCH

    DB_FAC --> SQLITE
    AI_FAC --> GEM
    AI_FAC --> OLL
    AI_FAC --> LOC
    AI_FAC --> OAI
    AI_FAC --> EXT
    AI_FAC --> SCH
    AI_FAC --> QAT

    GP_SVC ==>|"Vi phạm lớp: 65 raw SQL"| SQLITE
    ST_SVC ==>|"Vi phạm lớp: 20 raw SQL"| SQLITE
    ST_SVC --> IFACE
    ST_SVC --> RAG
    ST_SVC --> QAT

    GEM <==>|"Circular import: GeminiAPIError"| OAI
    GEM --> LOC
    GEM --> RAG
    GEM --> SCH
    GEM --> QAT
    GEM --> EXT
    OLL --> LOC
    OLL --> RAG
    OLL --> SCH
    OLL --> QAT
    LOC --> RAG
    LOC --> SCH
    LOC --> QAT
    SCH --> QAT

    SQLITE --> IFACE
    SQLITE --> SEC
    SQLITE --> PROG
    SQLITE --> AICFG

    T_GAME --> MAIN
    T_GAME --> DB_FAC
    T_GAME --> AI_FAC
    T_RAG --> MAIN
    T_RAG --> SQLITE
    T_ARCH --> IFACE
    T_ARCH --> GP_SVC
    T_ARCH --> ST_SVC
    T_SMK --> MAIN
```

### 1.2. Chẩn Đoán Kỹ Thuật Chi Tiết (Số Liệu Đo Thực Tế)

#### A. File phình to & gánh nhiều trách nhiệm (God Files & Tight Coupling)
| File | Quy mô | Trách nhiệm bị trộn lẫn | Hậu quả |
|---|---|---|---|
| `repositories/sqlite_repo.py` | **1,457 dòng**, 21 methods | Schema + migration (`init_schema` 385L), dữ liệu mẫu hardcode (`STARTER_REALMS`, `STARTER_BOSSES`, `seed_account_world` 159L), tính toán lịch/thống kê (`_compute_dynamic_calendar_and_stats` 100L), gom state toàn cục (`get_full_state` 193L), gom ngữ cảnh RAG (`get_realm_tutor_context` 88L). | Khó viết unit test tách biệt, khó thay đổi schema, mọi truy vấn nhỏ đều kéo theo cả monolith. |
| `main.py` | **1,036 dòng**, 60 hàm, 23 class | Cấu hình app, `SimpleRateLimiter`, 22 Pydantic request models, auth/cookie helpers, 22 HTML routes, 28 JSON API routes, **12 lệnh raw SQL `.execute()`** (login, create account, onboarding, calendar CRUD, settings theme), DI wiring. | Router không còn mỏng; sửa auth/calendar/settings buộc phải chạm entrypoint chính. |
| `templates/base.html` | **940 dòng**, 10 `<script>`, 32 `onclick`, 8 `fetch()` | Layout shell, Mobile topbar, Desktop sidebar, Utility dock, Modal đổi tài khoản, Modal Mỏ Vàng (+ `MINE_PROBLEMS` hardcode), Modal Cài đặt/AI/Design System, Toast, KaTeX/DOMPurify runtime, global stats sync. | Trang nhẹ như `/landing`, `/login`, `/quiz` vẫn phải tải toàn bộ HTML + JS của 3 modal và sidebar. |
| `services/gameplay_service.py` | **703 dòng**, 15 methods | Toàn bộ 10 cơ chế game (Gold Mine, Quiz, Boss P1+P2 `184L`, Arena, Raid, Shop, Flashcard SRS, Quests, Weekly Chest, Map, Freeze) + **65 lệnh raw SQL `.execute()`** + phụ thuộc thẳng `SqliteDataRepository`. | Không thể mock Repository theo ABC; `boss_action` 184 dòng khó bảo trì. |
| `gateways/local_fallback_gateway.py` | **688 dòng** | NLP offline segmentation, TF-IDF cosine, distractor perturbation, rule-based quiz generator (`243L`), offline Gauss tutor (`114L`). | Trùng lặp logic tách câu/tokenization với `rag_retriever.py`. |
| `gateways/gemini_gateway.py` | **640 dòng** | HTTP transport (`call_gemini_json` 177L), model config, prompt constants, pipeline 3 bước (`_run_v2_pipeline` 132L), tutor (`83L`), fallback wiring. | **Circular import** với `gateways/openai_compatible.py` (import `GeminiAPIError` ngược lại). |
| `templates/boss.html` | **614 dòng** | Trận Boss Pha 1, SVG quái vật, thanh HP, bảng vật phẩm, bộ câu hỏi trắc nghiệm, JS điều khiển lượt đánh. | Trùng lặp logic quiz/option/feedback với `quiz.html`, `adaptive.html`, `arena.html`, `raid.html`. |
| `gateways/ollama_gateway.py` | **317 dòng** | Có ký tự **UTF-8 BOM (`U+FEFF`)** ở dòng 1 (gây `SyntaxError` khi công cụ chuẩn phân tích AST bằng `utf-8` thuần). | Dễ lỗi tooling/CI/linter. |

#### B. Vi phạm ranh giới phân lớp (Layer Boundary Violations)
1. **Interface `DataRepository` quá mỏng**: `core/interfaces.py` chỉ định nghĩa 5 method (`init_schema`, `account_exists`, `get_user_summary`, `get_schedule_only`, `get_full_state`). Vì thiếu contract nghiệp vụ, tầng Router và Service bỏ qua ABC và chạy thẳng raw SQL:
   - `main.py`: **12** `.execute()` / **6** `atomic_transaction()`.
   - `services/study_service.py`: **20** `.execute()` / **4** `atomic_transaction()` + type-hint `SqliteDataRepository`.
   - `services/gameplay_service.py`: **65** `.execute()` / **14** `atomic_transaction()` + type-hint `SqliteDataRepository`.
2. **Router truy cập biến private của facade**: `main.py` L88-89 lấy trực tiếp `ai_engine._default_ollama_gateway` và `ai_engine._default_ai_gateway`.
3. **Gateway phụ thuộc chéo**: `gemini_gateway.py` ↔ `openai_compatible.py` (lỗi chung `LLMGatewayError` chưa tách về `core/`).

#### C. Code trùng lặp (Backend & Frontend)
- **Backend**:
  - Logic `INSERT INTO questions` và `INSERT INTO flashcards` lặp nguyên khối ở `StudyService.save_uploaded_realm()` (L126-143) và `StudyService.regenerate_realm()` (L178-199).
  - Pattern `acc_id = get_active_acc_id(request); state = get_full_state(...); pick_realm_safe(...)` lặp ở 7 page routes trong `main.py`.
  - Tokenization / tách câu học thuật trùng lặp giữa `gateways/local_fallback_gateway.py` và `gateways/rag_retriever.py`.
- **Frontend (22 templates, 0 `{% include %}`)**:
  - Thanh chuyển môn học (Realm Selector pills) copy-paste ở **7 trang**: `quiz.html`, `boss.html`, `gauss.html`, `flashcard.html`, `map.html`, `adaptive.html`, `realm.html`.
  - Khung câu hỏi trắc nghiệm 4 đáp án + phím tắt `[1-4 / A-D]` + panel phản hồi lặp ở **5 trang**: `quiz.html`, `boss.html`, `adaptive.html`, `arena.html`, `raid.html`.
  - Boilerplate `fetch('/api/...', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(...)})` + xử lý lỗi + `showToast` + `updateGlobalUserStats` lặp **32 lần** trên 19 templates.
  - Khối Empty State ("Chưa có giáo trình") và Progress Bar / Stat Pill lặp rải rác ở `dashboard.html`, `realm.html`, `quiz.html`, `flashcard.html`, `stats.html`.

#### D. API & Render thừa payload (Over-fetching / Payload Bloat)
1. **Mọi HTML route đều gọi `get_full_state()`**: Kể cả `/landing`, `/login`, `/onboarding`, `/stats`, `/shop`, `/calendar` đều chạy **11+ truy vấn SQL**, load toàn bộ `realms` kèm `raw_excerpt` (tối đa 15.000 ký tự/môn), toàn bộ `questions`, `flashcards`, `chat_messages` (50 tin), `leaderboard`, `bosses`, `raid_boss`, `shop_items` rồi chạy `sanitize_obj()` đệ quy lên toàn bộ cây JSON!
2. **8 endpoint Gameplay gọi `get_full_state()` sau mỗi thao tác**:
   - `shop_buy` (`services/gameplay_service.py` L523) trả thẳng `"state": self.repo.get_full_state(acc_id)` — mua 1 bình máu trả về cả kho giáo trình + lịch sử chat!
   - `boss_action`, `arena_duel`, `raid_attack`, `raid_reset`, `claim_quest`, `reset_quests`, `unlock_map_node` đều gọi `get_full_state()` chỉ để trích 1-2 nhánh nhỏ (`bosses`, `quests`, `raid_boss`, `realms`).
3. **3 vị trí trong `StudyService` gọi `get_full_state()`** chỉ để lấy lại 1 `realm` duy nhất (`save_uploaded_realm`, `regenerate_realm`).
4. **Trùng lặp trường trong `get_full_state()`**: trả đồng thời `accounts` và `leaderboard` (2 bản sao giống hệt nhau), trả đồng thời `bosses`, `boss_list` và `boss`.

#### E. Các nút thắt giữa tầng UI với tầng AI / DB
1. **Trí nhớ hội thoại Gauss bị lẫn môn học**: Bảng `chat_messages` không có cột `realm_id`. Khi học viên đổi môn trên `/gauss?realm_id=...`, `get_realm_tutor_context()` lấy 6 tin nhắn gần nhất của *mọi môn*, làm `expand_followup_query()` mở rộng sai ngữ cảnh sang môn cũ.
2. **Thiếu độ tin cậy & số trang trích dẫn ở Quiz**: `gateways/quiz_quality_gate.py` đã tính `compute_grounding_overlap()`, `compute_length_ratio()`, `check_latex_balanced()` nhưng **không lưu** `confidence_score`, `confidence_level` (`high`/`medium`/`low`) và `source_page` vào bảng `questions` và không hiển thị trên `quiz.html`.
3. **Nút thắt CSP & inline JS**: `main.py` L177 bắt buộc giữ `script-src 'self' 'unsafe-inline'` vì toàn bộ 20 template nhúng `<script>` inline và 32 `onclick=` trong `base.html`.
4. **CSRF guard chỉ dựa trên Origin/Referer**: Khi trình duyệt/proxy ẩn `Referer` trên request không có `Origin`, guard cho qua nếu cả 2 header đều trống; cần bổ sung token/custom header xác thực mạnh hơn cho POST API.

---

## 2. Thiết Kế Kiến Trúc Logic Đích (5 Lớp Sạch)

### 2.1. Sơ Đồ Kiến Trúc Đích (Target 5-Layer Architecture)

```mermaid
flowchart LR
    subgraph L1["Lớp 1: Web UI (Jinja2 + Tailwind)"]
        SHELL["base.html (Slim Shell)"]
        COMP["templates/components/<br/>Partials dùng chung"]
        PAGES["6 Core Screens +<br/>15 Secondary Screens"]
        JSMOD["static/js/<br/>api.js · katex.js · quiz_engine.js · modals.js"]
    end

    subgraph L2["Lớp 2: API & Page Routers (FastAPI)"]
        R_PAGE["routers/pages.py<br/>View-scoped context"]
        R_AUTH["routers/auth.py<br/>Login/Signup/Session"]
        R_STUDY["routers/study.py<br/>Upload/Regen/Gauss"]
        R_GAME["routers/gameplay.py<br/>Quiz/Boss/Arena/Raid/Shop/FC"]
        R_CAL["routers/calendar.py<br/>Schedule/Settings"]
        MW["Middleware: Security Headers,<br/>CSRF Guard, RateLimiter"]
    end

    subgraph L3["Lớp 3: Services / Orchestrators"]
        S_AUTH["AuthService<br/>PBKDF2 + HMAC + Onboarding"]
        S_STUDY["StudyService<br/>Upload + Chunking + Quiz Gate"]
        S_TUTOR["TutorService<br/>Page-RAG + Realm Memory"]
        S_GAME["GameplayService<br/>(tách Boss/Combat/Economy)"]
        S_CAL["CalendarService<br/>Schedule + Idempotent Reward"]
    end

    subgraph L4["Lớp 4: Interfaces (ABC trong core/interfaces.py)"]
        I_REPO["StudyRepository (ABC)<br/>Domain methods, zero raw SQL leak"]
        I_LLM["LLMGateway (ABC)<br/>analyze_document / ask_tutor / status"]
        I_EXT["DocumentExtractor (ABC)<br/>extract()"]
    end

    subgraph L5["Lớp 5: Storage & External Gateways"]
        DB_SQL["repositories/sqlite/<br/>connection.py (WAL) · schema.py<br/>seed_data.py · study_repo.py<br/>gameplay_repo.py · analytics.py"]
        GW_LLM["gateways/<br/>errors.py · gemini_gateway.py<br/>openai_compatible.py · ollama_gateway.py<br/>local_fallback_gateway.py<br/>rag_retriever.py · quiz_quality_gate.py"]
    end

    L1 -->|"HTTP GET / JSON POST<br/>(Lean Delta DTO)"| L2
    L2 -->|"StrictRequest (extra=forbid)"| L3
    L3 -->|"Chỉ gọi qua ABC"| L4
    L5 -. "Implements" .-> L4
```

### 2.2. Tách Bạch 3 Trụ Cột Cốt Lõi

#### Trụ cột 1 — Xác thực & Bảo mật (`core/security.py`, `core/rate_limit.py`, `services/auth_service.py`, `routers/auth.py`)
- **Mật khẩu**: Giữ chuẩn `PBKDF2-HMAC-SHA256` (200.000 vòng lặp + salt ngẫu nhiên 16 byte + so sánh `hmac.compare_digest`).
- **Session Cookie**: Ký `HMAC-SHA256` với secret bền vững lưu trong `app_meta`, cờ `HttpOnly=True`, `SameSite=Lax`, `Secure=HTTPS_ONLY`, `max_age=30d`.
- **CSRF Defense-in-Depth**:
  - Giữ `csrf_origin_guard` kiểm tra `Origin`/`Referer` trùng `Host`.
  - Bổ sung kiểm tra custom header `X-Requested-With: StudyBoss-UI` (hoặc double-submit CSRF cookie/header) cho các API thay đổi trạng thái (cho phép tương thích ngược với `TestClient` qua config rõ ràng).
- **Rate Limiting**: Tách `SimpleRateLimiter` từ `main.py` sang `core/rate_limit.py`, áp dụng riêng biệt cho nhóm `auth` (12 req/phút/IP), `ai` (15 req/phút/acc+IP), và `upload` (6 req/phút/acc+IP).
- **Privacy & Prompt Injection**: Giữ `pseudonymize_name()` + `neutralize_prompt_tags()` ở mọi gateway trước khi gửi LLM; không bao giờ in API key ra log hoặc HTML.

#### Trụ cột 2 — Gameplay Chống Gian Lận Server-Side (`services/gameplay_service.py` + `repositories/sqlite/gameplay_repo.py`)
- **Strict Input Contract**: Toàn bộ request kế thừa `StrictRequest(extra="forbid")`; từ chối ngay HTTP 400 nếu client gửi bất kỳ trường nào trong `FORBIDDEN_CHEAT_FIELDS` (`gold`, `xp`, `damage`, `correct`, `player_score`, `opp_score`, `amount`, `xp_gain`, `gold_gain`).
- **Server-Only Grading & Idempotency**:
  - Đáp án (`correct`, `explanation`, `source_excerpt`) không bao giờ có trong HTML/JSON render (`include_answers=False`), chỉ trả về **sau khi** server chấm câu trả lời qua `verify_question()`.
  - Bảo toàn tính idempotent: `schedule_events.rewarded`, `account_quests.claimed`, `arena_matches.match_id`, `boss_progress.phase2_matched_json`, `accounts.last_claimed_week`, `accounts.last_freeze_date`.
- **Lean Delta Response**: Mọi API gameplay chỉ trả về `{ok, message, user: user_summary, <entity_delta>}` (ví dụ `shop_buy` trả `user` + `shop_item` + `inventory`, KHÔNG trả `get_full_state()`).
- **Phân rã `GameplayService`**: Tách `boss_action` (184L) thành các phương thức con rõ ràng (`_boss_phase1_attack`, `_boss_phase2_match`, `_boss_use_item`, `_boss_reset_or_revive`) và chuyển toàn bộ 65 câu lệnh SQL vào `StudyRepository`.

#### Trụ cột 3 — AI Pipeline (Page-RAG, Trí Nhớ Gauss, Quiz Có Độ Khó + Trích Dẫn + Độ Tin Cậy)
1. **RAG theo trang (`gateways/rag_retriever.py` + bảng `realm_chunks`)**:
   - Khi upload PDF/DOCX/TXT, tách văn bản theo marker `[Trang X]` và lưu đầy đủ vào `realm_chunks(account_id, realm_id, page_num, chunk_index, content)`.
   - Khi truy vấn, BM25 song ngữ Việt-Anh chọn top-K chunks có kèm `page_num`, đính kèm trực tiếp `[Trang X]` vào nguồn trích dẫn cho cả **Gauss** lẫn **Quiz**.
2. **Trí nhớ hội thoại Gauss tách theo môn (`services/tutor_service.py` + bảng `chat_messages`)**:
   - Migration thêm cột `realm_id TEXT NOT NULL DEFAULT ''` vào `chat_messages` + index `(account_id, realm_id, id)`.
   - `get_realm_tutor_context(acc_id, realm_id)` chỉ đọc 6 tin nhắn gần nhất thuộc đúng `realm_id` đó (tránh lẫn Giải tích sang Hóa học).
   - Giữ cơ chế `is_followup_question()` + `expand_followup_query()` và lưu lại cặp `(user, assistant)` kèm `realm_id` và `citations_json` (các trang tham chiếu).
3. **Sinh Quiz đạt chuẩn 3 chiều (Độ khó + Trích dẫn nguồn + Mức độ tin cậy)**:
   - Mở rộng `QuizQuestion` (`gateways/schemas.py`), `audit_quiz_bank()` (`gateways/quiz_quality_gate.py`) và bảng `questions` thêm 3 cột:
     - `source_page INTEGER DEFAULT 0` (trích xuất từ `[Trang X]` trong `source_excerpt` hoặc khớp BM25 với `realm_chunks`).
     - `confidence_score REAL DEFAULT 0.85` (tính tất định trong `[0.0, 1.0]` từ 4 yếu tố: `grounding_overlap`, `latex_balanced`, `length_ratio`, `distractor_hygiene` + `explanation_depth`).
     - `confidence_level TEXT DEFAULT 'high'` (`high` ≥ 0.80, `medium` 0.55–0.79, `low` < 0.55).
   - Lưu đầy đủ `(difficulty, bloom_level, source_excerpt, source_page, confidence_score, confidence_level)` vào SQLite và trả về cho UI Quiz hiển thị minh bạch sau khi làm bài (badge độ khó + Bloom + độ tin cậy + trích dẫn `[Trang X]`).
4. **Chuẩn hóa Gateway Cascade**:
   - Đổi tên/bổ sung alias `LLMGateway(ABC)` kế thừa/thống nhất với `AIGateway(ABC)` (giữ tương thích ngược cho `test_architecture.py`).
   - Tách `LLMGatewayError` (alias `GeminiAPIError`) sang `gateways/errors.py` để **xóa triệt để circular import** giữa `gemini_gateway.py` và `openai_compatible.py`.
   - Xóa UTF-8 BOM ở `gateways/ollama_gateway.py`.

---

## 3. Thiết Kế Kiến Trúc UI/UX Theo Luồng Người Dùng Cốt Lõi

### 3.1. Phân Nhóm Toàn Bộ 22 Template

#### A. Khung Layout Gốc & 6 Màn Hình Lõi (Core User Journey)
| # | File Template | Route | Vai trò trong luồng cốt lõi | Dữ liệu tối thiểu cần nạp (View-Scoped) |
|---|---|---|---|---|
| 0 | `templates/base.html` | *(Layout)* | Khung vỏ mỏng: `<head>`, Tailwind/KaTeX/DOMPurify, Toast, Sidebar (chỉ render khi `show_sidebar`), slot `{% block content %}` và `{% block modals %}`. | `user_summary`, `ai_status`, `assets_flags` (KHÔNG nạp toàn bộ realms/quiz/chat). |
| 1 | `templates/landing.html` | `/landing` | Cổng giới thiệu sản phẩm, giá trị AI RPG & CTA bắt đầu / đăng nhập. | `user_summary` (nhẹ), `ai_status`. |
| 2 | `templates/dashboard.html` | `/`, `/dashboard` | Sảnh chính: tổng quan XP/Level/Streak, nút Upload PDF/DOCX/TXT, danh sách Môn học (Realms), Nhiệm vụ ngày. | `user_summary`, `realms_summary` (không kèm `raw_excerpt`/toàn bộ quiz), `quests`, `daily_stats`. |
| 3 | `templates/realm.html` | `/realm?id=...` | Trung tâm 1 Môn học: tóm tắt AI, lộ trình 4 chương (nodes), tái tạo nội dung AI, xóa môn, nút vào Quiz / Boss / Flashcard / Gauss. | `user_summary`, `realms_nav`, `active_realm` (detail + nodes + counts). |
| 4 | `templates/quiz.html` | `/quiz?realm_id=...` | Luyện Quiz tập trung (distraction-free): phím tắt `[1-4 / A-D]`, badge Độ khó + Bloom + Độ tin cậy (`confidence_level`), phản hồi server + trích dẫn `[Trang X]`, nút "Hỏi AI Gauss". | `user_summary`, `realms_nav`, `active_realm_meta`, `active_quiz_bank` (no answers), `adaptive_streak`. |
| 5 | `templates/boss.html` | `/boss?boss_id=...` | Đánh Boss theo chương (Pha 1 trắc nghiệm + liên kết mượt sang Pha 2 ghép cặp `boss_phase2.html`), HP bar, vật phẩm (Hồi máu, 50/50, Bỏ qua). | `user_summary`, `realms_nav`, `current_boss`, `boss_quiz` (no answers), `inventory`. |
| 6 | `templates/gauss.html` | `/gauss?realm_id=...` | Gia sư AI Gauss: chọn môn học, gợi ý lỗ hổng kiến thức (`weaknesses`), chat có trí nhớ theo môn, hiển thị công thức KaTeX & thẻ nguồn `[Trang X]`. | `user_summary`, `realms_nav`, `active_realm_meta`, `gauss_chat` (lọc theo `realm_id`), `gauss_weaknesses`, `ai_status`. |

#### B. Nhóm Màn Hình Phụ (15 Templates — Chế độ mở rộng & Tiện ích)
| Nhóm chức năng | Templates | Route | Kết nối với 6 màn hình lõi | Dữ liệu tối thiểu cần nạp |
|---|---|---|---|---|
| **Xác thực & Khởi tạo** | `login.html`, `onboarding.html` | `/login`, `/onboarding` | Từ `landing` / `base` → vào `dashboard` | `user_summary`, `dev_mode`, `accounts_preview` (chỉ khi `DEV_MODE=1`). |
| **Boss Pha 2** | `boss_phase2.html` | `/boss-phase2` | Chuyển tiếp trực tiếp khi hạ HP Boss Pha 1 ở `boss.html` | `user_summary`, `current_boss`, `phase2_pairs`. |
| **Ôn tập bổ trợ** | `flashcard.html`, `map.html`, `adaptive.html` | `/flashcard`, `/map`, `/adaptive` | Mở từ `realm.html` và Sidebar | `user_summary`, `realms_nav`, dữ liệu riêng từng mode (`flashcards` / `nodes` / `adaptive` + `quiz_bank`). |
| **Thi đấu & Cộng đồng** | `arena.html`, `raid.html` | `/arena`, `/raid` | Mở từ Sidebar ("Chế độ mở rộng") | `user_summary`, `leaderboard` / `raid_boss`, `quiz_bank` (subset). |
| **Kinh tế & Nhiệm vụ** | `shop.html`, `quests.html` | `/shop`, `/quests` | Mở từ Sidebar / Header Xu | `user_summary`, `shop_items` / `quests`. |
| **Kế hoạch & Báo cáo** | `calendar.html`, `stats.html`, `weekly_summary.html`, `notifications.html` | `/calendar`, `/stats`, `/weekly-summary`, `/notifications` | Mở từ Sidebar & `dashboard.html` | `user_summary`, `schedule` + `calendar_meta` / `stats_summary` / `weekly_summary`. |
| **Cấu hình & Hệ thống** | `design_system.html` | `/design-system` | Mở từ Modal Cài đặt / Sidebar | `user_summary`, `ai_status`, `dev_mode`. |

### 3.2. Danh Mục Thành Phần Dùng Chung Cần Tách

#### A. Jinja2 Partials (`templates/components/`)
| Partial | Thay thế code trùng lặp tại | Mô tả & Props truyền vào |
|---|---|---|
| `components/sidebar.html` | `base.html` (L148-358) | Mobile topbar + Desktop sidebar + Utility dock (chỉ include khi `show_sidebar` hoặc trang auth). |
| `components/toast.html` | `base.html` (L139-147) | Thanh thông báo nổi `#global-toast`. |
| `components/modal_account.html` | `base.html` (L364-415) | Modal chuyển/tạo tài khoản (chỉ render khi người dùng đã vào app, không nhồi vào `/landing`). |
| `components/modal_gold_mine.html` | `base.html` (L416-445) | Modal Mỏ Vàng Toán Học (tách khỏi `base.html`). |
| `components/modal_settings.html` | `base.html` (L446-639) | Modal Cài đặt thời gian học, mục tiêu, trạng thái AI, chủ đề. |
| `components/realm_switcher.html` | 7 trang (`quiz`, `boss`, `gauss`, `flashcard`, `map`, `adaptive`, `realm`) | Thanh pill chọn môn học tái sử dụng với `target_path` & `param_name` (`realm_id` hoặc `id`). |
| `components/quiz_stage.html` | `quiz.html`, `boss.html`, `adaptive.html`, `arena.html`, `raid.html` | Khung câu hỏi + metadata pills (Chương, Độ khó `★ x/5`, Bloom, Độ tin cậy `confidence_level`) + lưới 4 đáp án + panel phản hồi kèm trích dẫn `[Trang X]`. |
| `components/empty_realm.html` | `dashboard.html`, `realm.html`, `quiz.html`, `flashcard.html`, `gauss.html`, `stats.html` | Trạng thái trống thống nhất kèm CTA "Tải giáo trình PDF/DOCX/TXT". |
| `components/ai_status_badge.html` | `base.html`, `dashboard.html`, `gauss.html`, `design_system.html` | Huy hiệu trạng thái AI Provider (`Gemini` / `OpenAI-compatible` / `Ollama` / `Offline RAG`) nhất quán màu sắc & tooltip. |

#### B. JavaScript Modules Tĩnh (`static/js/`) — Giảm Inline Script & Tiến Tới Siết CSP
| Module | Tách từ | Nhiệm vụ |
|---|---|---|
| `static/js/core_api.js` | 32 lệnh `fetch()` rải ở 19 templates | Hàm `sbFetch(url, payload)` thống nhất: tự gắn `Content-Type`, `X-Requested-With: StudyBoss-UI`, bắt lỗi HTTP/network, tự gọi `showToast()` và `updateGlobalUserStats(res.user)`. |
| `static/js/math_render.js` | `base.html` (L70-138) | `renderRichMathText()`, `renderMathInPage()`, tích hợp `DOMPurify` + `KaTeX` offline-first. |
| `static/js/app_shell.js` | `base.html` (L641-939) | Điều khiển Sidebar drawer, Toast, Account modal, Gold Mine modal, Settings modal (thay thế 32 inline `onclick=` bằng `data-action` event delegation). |
| `static/js/quiz_runner.js` | `quiz.html`, `boss.html`, `adaptive.html`, `arena.html`, `raid.html` | Engine render câu hỏi, phím tắt `[1-4 / A-D]`, hiển thị badge độ khó/Bloom/độ tin cậy + trích dẫn `[Trang X]`, khóa chống double-click (`answerPending`). |

---

## 4. Lộ Trình Thực Thi Chi Tiết (Ordered Execution Plan)

> **Nguyên tắc an toàn**: Mỗi tác vụ giữ nguyên tương thích ngược cho toàn bộ test cũ (`38 passed`) trước khi dọn facade/legacy, chia nhỏ thành 2 đường ray song song có điểm đồng bộ: **Backend/AI (`LOGIC-01..10`)** trước để ổn định contract API + DTO, sau đó **Frontend/UI (`UI-01..08`)** tiêu thụ contract sạch.

### 4.1. Nhóm Tác Vụ Backend & AI (`LOGIC-01` → `LOGIC-10`)

#### `LOGIC-01`: Dọn vệ sinh mã nguồn & cắt circular import ở tầng Gateway
- **Mục tiêu**: Xóa UTF-8 BOM ở `gateways/ollama_gateway.py`; tách exception chung `LLMGatewayError` (giữ alias `GeminiAPIError`) sang `gateways/errors.py` để cắt circular import giữa `gateways/gemini_gateway.py` và `gateways/openai_compatible.py`.
- **File tác động**: `gateways/errors.py` (mới), `gateways/gemini_gateway.py`, `gateways/openai_compatible.py`, `gateways/ollama_gateway.py`.
- **Tiêu chí nghiệm thu**:
  - Toàn bộ file `.py` parse sạch bằng `ast.parse` với encoding `utf-8` (không còn BOM).
  - Không còn phụ thuộc vòng giữa `gemini_gateway` và `openai_compatible`.
- **Lệnh test**: `python -m pytest tests/test_architecture.py tests/test_ai_and_gameplay.py -q`

#### `LOGIC-02`: Mở rộng Contract `core/interfaces.py` (`StudyRepository`, `LLMGateway`)
- **Mục tiêu**: Nâng cấp `core/interfaces.py` định nghĩa đầy đủ interface nghiệp vụ cho `StudyRepository` (giữ alias `DataRepository`) và `LLMGateway` (giữ alias `AIGateway`) bao gồm các nhóm method: Auth/Account, Realm/Study, Tutor Context & Chat, Gameplay, Schedule, View-Scoped Queries.
- **File tác động**: `core/interfaces.py`, `core/rate_limit.py` (tách `SimpleRateLimiter` khỏi `main.py`).
- **Tiêu chí nghiệm thu**:
  - `SqliteDataRepository` implement đầy đủ `StudyRepository`; `GeminiAIGateway`, `OllamaAIGateway`, `RuleBasedAIGateway` implement `LLMGateway`.
  - `SimpleRateLimiter` có unit test riêng cho sliding window & stale key cleanup.
- **Lệnh test**: `python -m pytest tests/test_architecture.py -q`

#### `LOGIC-03`: Tách `repositories/sqlite_repo.py` (1,457L) thành package `repositories/sqlite/`
- **Mục tiêu**: Phân rã God file `sqlite_repo.py` thành các module nhỏ gọn dưới `repositories/sqlite/`:
  - `connection.py` (SQLite WAL, busy_timeout, `atomic_transaction`)
  - `schema.py` (DDL + migrations, gồm migration mới ở `LOGIC-04` & `LOGIC-05`)
  - `seed_data.py` (`STARTER_REALMS`, `STARTER_BOSSES`, `seed_account_world`)
  - `analytics.py` (`_compute_dynamic_calendar_and_stats`)
  - `queries.py` (các view-scoped queries: `get_dashboard_state`, `get_realm_detail`, `get_quiz_state`, `get_boss_state`, `get_gauss_state`, `get_shop_state`, v.v.)
  - Giữ `repositories/sqlite_repo.py` làm facade hợp nhất (`SqliteDataRepository`) để 100% test & `database.py` không gãy.
- **Tiêu chí nghiệm thu**:
  - Không có file nào trong `repositories/` vượt quá 450 dòng.
  - `get_full_state()` vẫn hoạt động tương thích ngược, đồng thời các hàm view-scoped mới chỉ query đúng bảng cần thiết.
- **Lệnh test**: `python -m pytest -q`

#### `LOGIC-04`: Nâng cấp trí nhớ hội thoại Gauss tách theo `realm_id`
- **Mục tiêu**: Thêm cột `realm_id TEXT NOT NULL DEFAULT ''` và `citations_json TEXT NOT NULL DEFAULT '[]'` vào bảng `chat_messages` (kèm migration an toàn `ALTER TABLE` cho DB hiện có); cập nhật `get_realm_tutor_context()` và `ask_gauss()` chỉ truy xuất/lưu hội thoại đúng `realm_id`.
- **File tác động**: `repositories/sqlite/schema.py`, `repositories/sqlite_repo.py`, `services/study_service.py` (hoặc `services/tutor_service.py`), `gateways/rag_retriever.py`.
- **Tiêu chí nghiệm thu**:
  - Hỏi Gauss ở Môn A rồi chuyển sang Môn B và hỏi câu nối tiếp ("giải thích kỹ hơn") → không bị lẫn ngữ cảnh Môn A.
  - Phản hồi của Gauss trả kèm `citations` (danh sách `[Trang X]` từ `realm_chunks`).
- **Lệnh test**: `python -m pytest tests/test_gauss_rag_and_memory.py -q`

#### `LOGIC-05`: Nâng cấp AI Quiz Pipeline — Độ khó + Trích dẫn trang `[Trang X]` + Mức độ tin cậy (`confidence`)
- **Mục tiêu**:
  - Mở rộng `gateways/quiz_quality_gate.py`: hàm `audit_quiz_bank()` tính `confidence_score` (`0.0..1.0`), `confidence_level` (`high`/`medium`/`low`) và suy luận `source_page` (từ `[Trang X]` trong `source_excerpt` hoặc khớp `realm_chunks`).
  - Mở rộng `QuizQuestion` trong `gateways/schemas.py` và bảng `questions` trong SQLite thêm 3 cột: `source_page`, `confidence_score`, `confidence_level`.
  - Cập nhật `verify_question_sql()` trả về cả `source_excerpt`, `source_page`, `confidence_score`, `confidence_level` sau khi chấm đáp án.
- **File tác động**: `gateways/quiz_quality_gate.py`, `gateways/schemas.py`, `repositories/sqlite/schema.py`, `services/study_service.py`, `repositories/sqlite_repo.py`.
- **Tiêu chí nghiệm thu**:
  - Mọi câu hỏi mới sinh (Online Gemini/OpenAI, Ollama, và Offline Fallback) đều có đủ `difficulty`, `bloom_level`, `source_excerpt`, `source_page`, `confidence_score`, `confidence_level`.
  - Khi `include_answers=False`, `correct`/`explanation` vẫn bị ẩn hoàn toàn, nhưng metadata `difficulty`, `bloom_level`, `confidence_level` được hiển thị hợp lệ.
- **Lệnh test**: `python -m pytest tests/test_ai_and_gameplay.py -q`

#### `LOGIC-06`: Loại bỏ toàn bộ raw SQL khỏi `StudyService` & tách `TutorService`
- **Mục tiêu**:
  - Đổi type-hint của `StudyService` sang `repo: StudyRepository`, chuyển 20 lệnh `.execute()` sang các method repository (`create_realm_bundle`, `replace_realm_content`, `delete_realm`, `append_chat_turn`), loại bỏ code lặp insert questions/flashcards.
  - Tách `TutorService` (`services/tutor_service.py`) chuyên trách RAG + Gauss memory + weaknesses.
  - Bỏ 3 lệnh gọi `get_full_state()` trong `StudyService`, thay bằng `repo.get_realm_detail(acc_id, realm_id)`.
- **File tác động**: `services/study_service.py`, `services/tutor_service.py` (mới), `repositories/sqlite_repo.py`.
- **Tiêu chí nghiệm thu**:
  - `services/study_service.py` và `services/tutor_service.py` có **0** lệnh `.execute()` trực tiếp.
- **Lệnh test**: `python -m pytest tests/test_architecture.py tests/test_gauss_rag_and_memory.py -q`

#### `LOGIC-07`: Loại bỏ toàn bộ raw SQL & cắt payload thừa trong `GameplayService`
- **Mục tiêu**:
  - Đổi type-hint sang `repo: StudyRepository`; chuyển 65 lệnh `.execute()` vào `repositories/sqlite/gameplay_repo.py`.
  - Tách `boss_action()` (184L) thành các helper rõ ràng cho Pha 1, Pha 2, vật phẩm, hồi sinh/reset.
  - **Loại bỏ toàn bộ 8 lệnh `get_full_state()`** trong `GameplayService`: trả về lean delta DTO (ví dụ `shop_buy` trả `{ok, action, message, user, shop_item, inventory}` thay vì cả `get_full_state()`).
- **File tác động**: `services/gameplay_service.py`, `repositories/sqlite/gameplay_repo.py`.
- **Tiêu chí nghiệm thu**:
  - `services/gameplay_service.py` có **0** lệnh `.execute()` và **0** lệnh `get_full_state()`.
  - Kích thước JSON response của `/api/shop/buy`, `/api/boss/action`, `/api/quests/claim`, `/api/map/unlock` giảm > 70% và vẫn vượt qua toàn bộ anti-cheat tests.
- **Lệnh test**: `python -m pytest tests/test_ai_and_gameplay.py tests/test_architecture.py -q`

#### `LOGIC-08`: Tách `AuthService` & `CalendarService` khỏi `main.py`
- **Mục tiêu**: Di chuyển toàn bộ logic login, create account, onboarding, settings theme, calendar add/toggle/delete (hiện đang có 12 raw SQL `.execute()` trong `main.py`) sang `services/auth_service.py` và `services/calendar_service.py`, chỉ gọi qua `StudyRepository`.
- **File tác động**: `services/auth_service.py` (mới), `services/calendar_service.py` (mới), `main.py`, `repositories/sqlite_repo.py`.
- **Tiêu chí nghiệm thu**:
  - `main.py` có **0** lệnh `.execute()` và **0** `atomic_transaction()`.
- **Lệnh test**: `python -m pytest test_smoke.py tests/test_ai_and_gameplay.py -q`

#### `LOGIC-09`: Phân rã `main.py` (1,036L) thành `routers/` + `schemas/requests.py` + `dependencies.py`
- **Mục tiêu**:
  - Tách 22 Pydantic request models sang `schemas/requests.py`.
  - Tách FastAPI routers: `routers/pages.py`, `routers/auth.py`, `routers/study.py`, `routers/gameplay.py`, `routers/calendar.py`.
  - Chuyển `routers/pages.py` dùng **view-scoped queries** (`get_dashboard_state`, `get_realm_detail`, `get_quiz_state`, `get_boss_state`, `get_gauss_state`, `get_light_shell_state` cho `/landing`, `/login`) thay vì gọi `get_full_state()` trên mọi trang.
  - `main.py` chỉ còn ~120 dòng (lifespan, middlewares, exception handler, include_router).
- **Tiêu chí nghiệm thu**:
  - Mọi route cũ giữ nguyên URL và HTTP status code.
  - `/landing` và `/login` không còn truy vấn bảng `questions`, `flashcards`, `chat_messages`.
- **Lệnh test**: `python -m pytest -q`

#### `LOGIC-10`: Gia cố bảo mật CSRF Header & Kiểm thử tích hợp toàn tuyến Backend/AI
- **Mục tiêu**:
  - Nâng cấp middleware CSRF trong `main.py`: ngoài kiểm tra `Origin`/`Referer`, kiểm tra thêm custom header `X-Requested-With` trên browser POST (có cơ chế cấu hình rõ ràng để không phá curl/API test).
  - Bổ sung bộ test mới cho: `confidence_level` + `source_page`, Gauss memory isolation theo `realm_id`, lean DTO payload size, và 0 raw SQL trong `main.py`/`services/`.
- **Tiêu chí nghiệm thu**:
  - Toàn bộ test cũ + test mới đạt 100% pass.
- **Lệnh test**: `python -m pytest -v`

---

### 4.2. Nhóm Tác Vụ Giao Diện & Trải Nghiệm (`UI-01` → `UI-08`)

#### `UI-01`: Tách JS Runtime dùng chung sang `static/js/`
- **Mục tiêu**: Tạo `static/js/core_api.js` (`sbFetch` kèm `X-Requested-With: StudyBoss-UI`, auto toast, auto `updateGlobalUserStats`), `static/js/math_render.js` (KaTeX + DOMPurify), và `static/js/app_shell.js` (Sidebar, Toast, 3 Modals bằng `data-action` thay thế 32 inline `onclick=`).
- **File tác động**: `static/js/core_api.js`, `static/js/math_render.js`, `static/js/app_shell.js`, `templates/base.html`.
- **Tiêu chí nghiệm thu**:
  - Không còn inline `onclick=` trong `base.html`.
  - Mọi tương tác modal/sidebar/toast hoạt động giống hệt bản gốc ở cả desktop và mobile.
- **Lệnh test**: `python -m pytest test_smoke.py -q` + kiểm tra thủ công console trình duyệt (0 lỗi JS).

#### `UI-02`: Thu gọn `templates/base.html` (940L → < 180L) bằng Jinja2 Partials
- **Mục tiêu**: Tách `base.html` thành các partials dưới `templates/components/`:
  - `components/toast.html`
  - `components/sidebar.html`
  - `components/modal_account.html`
  - `components/modal_gold_mine.html`
  - `components/modal_settings.html`
  - `components/ai_status_badge.html`
  - Chỉ include các modal ứng dụng khi `show_sidebar` hoặc trang có nhu cầu (không nhồi vào `/landing`, `/login`).
- **Tiêu chí nghiệm thu**:
  - `templates/base.html` < 180 dòng; 0 thay đổi visual regression trên thanh điều hướng & modals.
- **Lệnh test**: `python -m pytest test_smoke.py -q`

#### `UI-03`: Tạo 3 Partial nghiệp vụ dùng chung (`realm_switcher`, `empty_realm`, `quiz_stage`) + `static/js/quiz_runner.js`
- **Mục tiêu**:
  - Tạo `templates/components/realm_switcher.html`, `templates/components/empty_realm.html`, `templates/components/quiz_stage.html`.
  - Tạo `static/js/quiz_runner.js` gom logic render câu hỏi, phím tắt `[1-4 / A-D]`, khóa chống double-click, hiển thị lời giải KaTeX, badge độ khó, Bloom, **độ tin cậy (`confidence_level`)** và **trích dẫn trang (`[Trang X]`)**.
- **Tiêu chí nghiệm thu**:
  - Partial và JS runner chạy độc lập, không hardcode endpoint (nhận `endpoint` qua config/data-attribute).
- **Lệnh test**: `python -m pytest tests/test_ai_and_gameplay.py -q`

#### `UI-04`: Tái thiết lập 3 Màn Hình Lõi đầu luồng (`landing.html`, `dashboard.html`, `realm.html`)
- **Mục tiêu**:
  - Chuẩn hóa `landing.html` (không tải modal nặng/full state).
  - Chuẩn hóa `dashboard.html` dùng `components/empty_realm.html`, `components/ai_status_badge.html`, `sbFetch` cho upload PDF (kèm trạng thái tiến trình rõ ràng: Đọc trang → Phân tích AI → Quality Gate) và nhận thưởng quest.
  - Chuẩn hóa `realm.html` dùng `components/realm_switcher.html`, `components/empty_realm.html`, `sbFetch` cho tái tạo/xóa môn; bỏ inline boilerplate fetch.
- **Tiêu chí nghiệm thu**:
  - Luồng Landing → Dashboard → Upload PDF → Vào Realm hiển thị đúng dữ liệu từ view-scoped context (không phụ thuộc `raw_excerpt` toàn cục).
- **Lệnh test**: `python -m pytest test_smoke.py -q`

#### `UI-05`: Tái thiết lập Màn Hình Lõi `quiz.html` (Hiển thị Độ khó + Trích dẫn `[Trang X]` + Độ tin cậy)
- **Mục tiêu**:
  - Chuyển `quiz.html` sang dùng `components/realm_switcher.html`, `components/quiz_stage.html`, và `static/js/quiz_runner.js`.
  - Bổ sung **Confidence Pill** (`Độ tin cậy: Cao / Trung bình / Cần kiểm chứng` theo `confidence_level` + tooltip `confidence_score`) và **Page Citation Tag** (`Nguồn: Trang X — "..."`) trong panel phản hồi sau khi trả lời.
- **Tiêu chí nghiệm thu**:
  - Phím tắt `[1-4 / A-D]`, nút `Hỏi AI Gauss` (truyền đúng `realm_id` & `question_id`), KaTeX, và trích dẫn `[Trang X]` hoạt động chuẩn.
- **Lệnh test**: `python -m pytest tests/test_ai_and_gameplay.py -k "quiz or PA5" -q`

#### `UI-06`: Tái thiết lập Màn Hình Lõi `boss.html` & đồng bộ `boss_phase2.html`
- **Mục tiêu**:
  - Rút gọn `boss.html` (614L → ~280L) bằng cách dùng `components/realm_switcher.html`, `components/quiz_stage.html` và `static/js/quiz_runner.js` + `sbFetch` cho `/api/boss/action`.
  - Đồng bộ `boss_phase2.html` dùng `sbFetch` và đọc lean delta response từ `LOGIC-07`.
- **Tiêu chí nghiệm thu**:
  - Luồng Boss Pha 1 (attack, heal, fifty, skip, revive, reset) → chuyển Pha 2 (ghép cặp) → hạ Boss cập nhật HP/XP/Gold chính xác không cần reload toàn trang.
- **Lệnh test**: `python -m pytest tests/test_ai_and_gameplay.py -k "Boss" -q`

#### `UI-07`: Tái thiết lập Màn Hình Lõi `gauss.html` (Trí nhớ theo môn + Thẻ nguồn `[Trang X]`)
- **Mục tiêu**:
  - Dùng `components/realm_switcher.html`, `components/ai_status_badge.html`, `components/empty_realm.html` và `sbFetch` cho `/api/gauss/ask`.
  - Hiển thị rõ chỉ báo ngữ cảnh môn học đang chat (nhờ `LOGIC-04`), render thẻ trích dẫn `[Trang X]` bấm xem nhanh đoạn nguồn, và danh sách lỗ hổng kiến thức (`gauss_weaknesses`).
- **Tiêu chí nghiệm thu**:
  - Đổi môn trên `realm_switcher` tải đúng lịch sử chat của môn đó; công thức LaTeX trong câu trả lời render sạch qua `math_render.js`.
- **Lệnh test**: `python -m pytest tests/test_gauss_rag_and_memory.py -q`

#### `UI-08`: Đồng bộ 15 Màn Hình Phụ, Cập Nhật `sbFetch` & Build lại CSS/Siết CSP
- **Mục tiêu**:
  - Cập nhật các màn hình phụ (`login`, `onboarding`, `flashcard`, `map`, `adaptive`, `arena`, `raid`, `shop`, `quests`, `calendar`, `stats`, `weekly_summary`, `notifications`, `design_system`) dùng `components/realm_switcher.html`, `components/empty_realm.html`, `sbFetch`, và tương thích 100% với lean delta DTO của `LOGIC-07` (đặc biệt `shop.html` không còn đọc `res.state`).
  - Biên dịch lại `static/css/tailwind.min.css` từ `input.css` nếu có utility class mới.
  - Chạy rà soát cuối toàn bộ 22 route HTML + 28 API endpoints.
- **Tiêu chí nghiệm thu**:
  - 0 lỗi 404/500 trên tất cả 22 trang; 0 lỗi console JS; toàn bộ test suite đạt 100% pass.
- **Lệnh test**: `python -m pytest -v`

---

## 5. Bảng Tổng Hợp Thứ Tự Thực Thi & Điểm Kiểm Soát (Checkpoints)

| Giai đoạn | Tác vụ | Điểm kiểm soát (Gate) |
|---|---|---|
| **Phase 1: Nền tảng & Ranh giới** | `LOGIC-01` → `LOGIC-02` → `LOGIC-03` | Hết circular import, hết BOM, tách `sqlite_repo.py` thành package, `pytest` xanh 100%. |
| **Phase 2: AI Pipeline nâng cao** | `LOGIC-04` → `LOGIC-05` | Gauss memory tách theo `realm_id`; Quiz có đủ `difficulty` + `source_page` + `confidence_score/level`. |
| **Phase 3: Tách Service & Router** | `LOGIC-06` → `LOGIC-07` → `LOGIC-08` → `LOGIC-09` → `LOGIC-10` | **0** raw SQL ngoài `repositories/`; **0** `get_full_state()` thừa ở API; `main.py` mỏng < 150L. |
| **Phase 4: Hệ sinh thái UI dùng chung** | `UI-01` → `UI-02` → `UI-03` | `base.html` < 180L; `templates/components/` & `static/js/` sẵn sàng. |
| **Phase 5: 6 Màn hình lõi & 15 Màn hình phụ** | `UI-04` → `UI-05` → `UI-06` → `UI-07` → `UI-08` | Toàn bộ 22 trang dùng chung partials + `sbFetch` + lean DTO; `python -m pytest -v` xanh 100%. |
