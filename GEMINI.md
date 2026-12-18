# StudyBoss — Project Context & Engineering Rules

> This file is automatically loaded by Antigravity so any session or account opening this repository immediately understands StudyBoss's architecture, live deployment, conventions, and hard constraints.

## 1. Project Overview
- **Product:** **StudyBoss** — single-screen Pokémon-style 2D Pixel RPG gamified learning web app (Vietnamese UI).
- **Stack:** FastAPI (Python 3.12) + Jinja2 single-page game template (`templates/town_prototype.html`) + HTML5 Canvas / DOM sprite engine (`static/js/pixel_sprites.js`) + SQLite / **Turso Cloud SQLite (libSQL HTTP)** + **Gemini AI** RAG & Quiz generation.
- **Production:**
  - Live URL: `https://studyboss-esp3.vercel.app` (Vercel Hobby serverless)
  - GitHub: `https://github.com/god815490-cell/studyboss.git`
  - Active Production Branch: `polish/ai-and-ui` (pushing to `origin polish/ai-and-ui` auto-deploys to Vercel).
  - Full-unlock VIP test account: `test@studyboss.vn` / `123456` (`id='tester'`, Level 25, 99,999 Gold, all 32/32 shop items, 6 caught bosses including Mega Shiny Rayquaza).
- **Communication Preference:** Respond concisely in **Vietnamese** with clickable `file:///` links.

## 2. Non-Negotiable Architecture Contracts
Always keep `tests/test_rebuild_logic_contracts.py` green:
1. `main.py` MUST stay `<= 150` lines.
2. Every file under `repositories/**/*.py` MUST stay `<= 450` lines.
3. **Zero raw SQL outside `repositories/`**: never call `.execute(` or `atomic_transaction(` in `routers/`, `services/`, `gateways/`, or `main.py`.
4. **Never commit or print secrets**: `.env`, `vapid_keys.json`, and `*.db` are gitignored. Never log `GEMINI_API_KEY`, `TURSO_AUTH_TOKEN`, `SECRET_KEY`, or VAPID private keys.
5. **Zero credit-card services**: keep deployment & integrations strictly on free tiers (Vercel Hobby + Turso Free + Gemini API).

## 3. Core Subsystems & File Map
- **Entry & Routing:**
  - `main.py` — FastAPI app, lifespan `init_db(False)`, static mounts, router registration.
  - `routers/pages.py` — `/` Town shell & `/api/town-state` hydration.
  - `routers/auth.py` — Auth, guest accounts, `/api/health` (verifies Turso/SQLite ping).
  - `routers/gameplay.py` — Quiz, Boss Battle, Catch, AI Boss question generation (`/api/boss/generate-questions`), Shop, Mount/Companion equip, Calendar, Push Notifications.
  - `routers/ai.py` — Professor AI RAG (`/api/gauss/ask`), PDF/DOCX/TXT ingestion & lecture summary generation.
- **Database & Turso Cloud Adapter (`repositories/sqlite/`):**
  - `turso_adapter.py` — Pure-Python libSQL Hrana v2 HTTP adapter with thread-local HTTP/1.1 Keep-Alive connection pool (`http.client.HTTPSConnection`), deferred `PRAGMA foreign_keys=ON`, and 120-statement pipeline chunking.
  - `schema.py` & `starter_content.py` — Schema init + FK-safe `sync_existing_accounts_starter_content()` + starter `realm_chunks` RAG backfill (`starter_sync_v = 'v5_rag_chunks_sync'`). Always batch multi-row inserts for Turso latency. Do not wipe `guest_%` accounts globally on Turso multi-user serverless.
  - `study_repo.py` — Batched `create_realm_bundle_sql` & `replace_realm_content_sql`; uploaded PDF chapters scale Boss rarity across 4 Bloom HP tiers (`750 / 1050 / 1450 / 2000`).
  - `analytics.py` — `stats_summary` (KPIs, 7-day EXP chart, per-realm coverage, `recent_history` `LIMIT 15`) with rolling cap of 250 `activity_logs` rows/account.
- **AI RAG & Failover (`gateways/` & `ai_engine.py`):**
  - `gateways/gemini_gateway.py` — Primary model `gemini-4-hydrogen` with 60s model circuit breaker, 5.5s Vercel fast cutoff, and fast Vercel failover prioritizing `gemini-3.5-flash-lite` (~1.2s) before `gemini-3.8-flash` / `gemini-2.5-flash`.
  - `gateways/llm_gateway.py` — `UnifiedLLMGateway` supports both text and `call_json()`.
- **Frontend Game Engine (`templates/town_prototype.html` & `static/`):**
  - **Vercel Static Edge CDN (`vercel.json`):** `/static/img/*` and `/static/katex/*` use `immutable` 1-year cache; `/static/js/*` and CSS use `max-age=0, must-revalidate`. Whenever editing `static/js/pixel_sprites.js`, bump its `?v=...` query param in `templates/town_prototype.html` (currently `?v=mnt4`).
  - **5 Town NPCs** (unified 16×18 chibi pixel grid scaled 10× to 160×180 in `static/img/characters/npc_*.png`):
    1. `quiz` — NPC Làm Quiz `(240, 74)` behind Arena counter
    2. `schedule` — NPC Lịch Học `(108, 106)`
    3. `librarian` — NPC Thủ Thư `(336, 84)` in front of Study Center (opens Lecture Codex & Quiz Stats)
    4. `shop` — NPC Cửa Hàng `(404, 92)` behind PokéMart counter
    5. `ai` — NPC Giáo Sư AI `(324, 204)`
  - **Shop Mounts vs Boss Companions:**
    - 6 3D voxel-chibi Shop Mounts (`static/img/mounts/*.png`: `mt_broom`, `mt_cloud`, `mt_sword`, `mt_cyber`, `mt_kirin`, `mt_jade_dragon`) render on `#world-mount` (hotkey `M`, top-bar pill, HUD quick-cycle).
    - Caught Bosses (`static/img/monsters/*.png`, including Mega Shiny variants & Rayquaza) render separately on `#world-companion` and faithfully follow behind the player even while riding a mount.
  - **Zero-Lag UI Rules:**
    - Equipping mounts/avatars/relics and switching Boss companions MUST update optimistically in `0ms` before syncing in background; avoid blocking `await refreshGameState()` waterfalls.
    - Never mutate layout-triggering styles (`width`, `height`, `className`) per animation frame inside `render()`.
    - While an NPC dialogue box is open, lock player movement until the user closes it or presses `Esc`.

## 4. Verification Checklist Before Pushing
- JS syntax check: `node --check static/js/pixel_sprites.js` and inline `<script>` inside `templates/town_prototype.html`.
- Backend & contract tests:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/test_rebuild_logic_contracts.py -q
  ```
- Full test suite (when modifying backend/AI/DB):
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -q
  ```
- Windows PowerShell 5.1 note: use `;` (not `&&` or `||`) when chaining commands.
