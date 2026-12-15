"""Router render 22 màn hình HTML với view-scoped state (0 raw SQL, không over-fetch trên /landing, /login)."""

import re
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from dependencies import (
    get_active_acc_id,
    get_active_ai_provider_label,
    get_repo,
    pick_realm_safe,
    render_screen,
)
from gateways.schemas import safe_truncate_latex

router = APIRouter(tags=["pages"])


@router.get("/", response_class=HTMLResponse)
def root_view(request: Request):
    return render_screen(request, "town", "town_prototype.html", "Thị Trấn StudyBoss (Pixel RPG)", False)


@router.get("/sw.js")
def pwa_service_worker():
    from pathlib import Path
    from fastapi.responses import FileResponse
    from dependencies import STATIC_DIR
    sw_path = Path(STATIC_DIR) / "sw.js"
    return FileResponse(
        str(sw_path),
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@router.get("/landing", response_class=HTMLResponse)
def landing_view(request: Request):
    acc_id = get_active_acc_id(request)
    light_state = get_repo().get_light_shell_state(acc_id)
    return render_screen(request, "landing", "landing.html", "Trang chủ StudyBoss", False, preloaded_state=light_state)


@router.get("/login", response_class=HTMLResponse)
def login_view(request: Request):
    acc_id = get_active_acc_id(request)
    light_state = get_repo().get_light_shell_state(acc_id)
    return render_screen(request, "login", "login.html", "Đăng nhập & Bảo mật", False, preloaded_state=light_state)


@router.get("/onboarding", response_class=HTMLResponse)
def onboarding_view(request: Request):
    acc_id = get_active_acc_id(request)
    light_state = get_repo().get_light_shell_state(acc_id)
    return render_screen(request, "onboarding", "onboarding.html", "Chọn lối chơi của bạn", False, preloaded_state=light_state)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_view(request: Request):
    return render_screen(request, "dashboard", "dashboard.html", "Sảnh chính", True)


def _format_chapter_card(n: dict) -> dict:
    p_start = int(n.get("page_start") or 1)
    p_end = max(p_start, int(n.get("page_end") or p_start))
    raw_status = str(n.get("status") or "locked")
    norm_status = "done" if "done" in raw_status else ("current" if raw_status == "current" else "locked")
    return {
        "id": n.get("id"),
        "num": int(n.get("num") or 1),
        "name": n.get("name") or f"Chương {n.get('num') or 1}",
        "title": f"Ch.{n['num']} {n['name']}",
        "area": n.get("area") or f"CHƯƠNG {n.get('num') or 1}",
        "page_start": p_start,
        "page_end": p_end,
        "boss": n.get("boss_name") or "Rồng Học Thuật",
        "boss_name": n.get("boss_name") or "Rồng Học Thuật",
        "boss_id": n.get("boss_id") or "dragon",
        "accuracy": int(n.get("accuracy") or 0),
        "quiz_count": int(n.get("quiz_count") or 15),
        "fc_count": int(n.get("fc_count") or 12),
        "status": norm_status,
        "quote": n.get("quote", ""),
        "overview": n.get("chapter_overview", ""),
        "chapter_summary": n.get("chapter_summary", ""),
        "summary": n.get("chapter_summary") or n.get("quote", ""),
        "concepts": n.get("concepts") or [],
        "formulas": n.get("formulas") or [],
        "key_points": n.get("key_points") or [],
        "pitfalls": n.get("pitfalls") or [],
        "citations": n.get("summary_citations") or [],
        "summary_citations": n.get("summary_citations") or [],
        "summary_source": n.get("summary_source") or "",
        "summary_updated_at": n.get("summary_updated_at") or "",
    }


@router.get("/realm", response_class=HTMLResponse)
def realm_view(request: Request, id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    realm = dict(pick_realm_safe(state, id))
    realm["chapters"] = [_format_chapter_card(n) for n in realm.get("nodes", [])]
    return render_screen(request, "realm", "realm.html", f"Vùng đất {realm['name']}", True, {"realm": realm}, preloaded_state=state)


@router.get("/realm/{realm_id}/chapter/{node_id}", response_class=HTMLResponse)
def chapter_summary_view(request: Request, realm_id: str, node_id: int):
    repo = get_repo()
    acc_id = get_active_acc_id(request)
    realm = repo.get_realm_detail(acc_id, realm_id, include_answers=False)
    if not realm:
        raise HTTPException(status_code=404, detail="Không tìm thấy học phần này.")

    chapters = [_format_chapter_card(n) for n in realm.get("nodes", [])]
    target_idx = next((i for i, ch in enumerate(chapters) if int(ch.get("id") or 0) == int(node_id)), -1)
    if target_idx < 0:
        raise HTTPException(status_code=404, detail="Không tìm thấy chương học này.")

    current_node = chapters[target_idx]
    prev_node = chapters[target_idx - 1] if target_idx > 0 else None
    next_node = chapters[target_idx + 1] if target_idx + 1 < len(chapters) else None

    # Thu thập đoạn trích nguyên văn theo số trang từ realm_chunks để đối chiếu khi bấm chip [Trang X]
    citation_excerpts: dict[str, str] = {}
    ctx = repo.get_node_and_chunks_for_summary(acc_id, realm_id, node_id)
    if ctx:
        for ch_row in ctx.get("chunks") or []:
            pg_key = str(int(ch_row.get("page_num") or 1))
            snippet = re.sub(r"\s+", " ", str(ch_row.get("content") or "").strip())
            if snippet and pg_key not in citation_excerpts:
                citation_excerpts[pg_key] = snippet[:420]

    light_state = repo.get_light_shell_state(acc_id)
    page_title = f"Ch.{current_node['num']} {current_node['name']} · {realm['name']}"
    return render_screen(
        request,
        "realm",
        "chapter_summary.html",
        page_title,
        True,
        {
            "realm": realm,
            "node": current_node,
            "chapters": chapters,
            "prev_node": prev_node,
            "next_node": next_node,
            "citation_excerpts": citation_excerpts,
        },
        preloaded_state=light_state,
    )


@router.get("/quiz", response_class=HTMLResponse)
def quiz_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(
        request, "quiz", "quiz.html", f"Quiz: {active_realm['name']}", False,
        {"active_realm": active_realm, "active_quiz_bank": active_realm["quiz_bank"]},
        preloaded_state=state,
    )


@router.get("/boss", response_class=HTMLResponse)
def boss_view(request: Request, boss_id: str = "dragon", realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    selected_boss = state["bosses"].get(boss_id, state["boss"])
    realm = pick_realm_safe(state, realm_id or selected_boss.get("realm_id", ""))
    all_quiz = realm["quiz_bank"]
    boss_quiz = all_quiz
    target_node_num = None
    m_node = re.search(r"_n(\d+)$", str(boss_id or ""))
    if m_node:
        target_node_num = int(m_node.group(1))
    else:
        matched_node = next((n for n in realm.get("nodes", []) if n.get("boss_id") == boss_id), None)
        if matched_node and matched_node.get("num"):
            target_node_num = int(matched_node["num"])
    if target_node_num is not None:
        scoped = [q for q in all_quiz if int(q.get("node_num", 1)) == target_node_num]
        if len(scoped) >= 3:
            boss_quiz = scoped
    return render_screen(
        request, "boss", "boss.html", f"Đánh Boss: {selected_boss.get('name', 'Boss')}", False,
        {"current_boss": selected_boss, "boss_quiz": boss_quiz, "active_realm_id": realm["id"]},
        preloaded_state=state,
    )


@router.get("/boss-phase2", response_class=HTMLResponse)
def boss_phase2_view(request: Request, boss_id: str = "dragon"):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    selected_boss = state["bosses"].get(boss_id, state["boss"])
    realm_id = selected_boss.get("realm_id")
    target_realm = next((r for r in state["realms"] if r["id"] == realm_id), None)
    if not target_realm and state["realms"]:
        target_realm = state["realms"][0]

    fcs = (target_realm.get("flashcards") or []) if target_realm else []
    if len(fcs) >= 4:
        phase2_pairs = [
            {
                "id": i,
                "left": safe_truncate_latex(fcs[i].get("front", ""), 80),
                "right": safe_truncate_latex(fcs[i].get("back", ""), 120),
            }
            for i in range(4)
        ]
        phase2_is_custom = True
    else:
        phase2_pairs = [
            {"id": 0, "left": r"$\sin(x^2)$", "right": r"$2x \cdot \cos(x^2)$"},
            {"id": 1, "left": r"$e^{3x}$", "right": r"$3 \cdot e^{3x}$"},
            {"id": 2, "left": r"$\ln(x)$", "right": r"$\frac{1}{x}$"},
            {"id": 3, "left": r"$x^3$", "right": r"$3x^2$"},
        ]
        phase2_is_custom = False

    return render_screen(
        request, "boss-phase2", "boss_phase2.html", f"Trận Boss GĐ2: {selected_boss.get('name', 'Boss')}", False,
        {
            "current_boss": selected_boss,
            "phase2_pairs": phase2_pairs,
            "phase2_is_custom": phase2_is_custom,
            "phase2_right_order": [0, 2, 1, 3],
        },
        preloaded_state=state,
    )


@router.get("/calendar", response_class=HTMLResponse)
def calendar_view(request: Request):
    return render_screen(request, "calendar", "calendar.html", "Lịch hành trình", True)


@router.get("/stats", response_class=HTMLResponse)
def stats_view(request: Request):
    return render_screen(request, "stats", "stats.html", "Sổ tay chiến tích", True)


@router.get("/shop", response_class=HTMLResponse)
def shop_view(request: Request):
    return render_screen(request, "shop", "shop.html", "Cửa hàng phép thuật", True)


@router.get("/quests", response_class=HTMLResponse)
def quests_view(request: Request):
    return render_screen(request, "quests", "quests.html", "Bảng nhiệm vụ & Mỏ vàng", True)


@router.get("/map", response_class=HTMLResponse)
def map_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(request, "map", "map.html", "Bản đồ hành trình", True, {"active_realm": active_realm}, preloaded_state=state)


@router.get("/flashcard", response_class=HTMLResponse)
def flashcard_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(
        request, "flashcard", "flashcard.html", f"Flashcard: {active_realm['name']}", True,
        {"active_realm": active_realm, "active_flashcards": active_realm["flashcards"]},
        preloaded_state=state,
    )


@router.get("/arena", response_class=HTMLResponse)
def arena_view(request: Request):
    return render_screen(request, "arena", "arena.html", "Đấu trường bạn bè & Bảng xếp hạng", True)


@router.get("/raid", response_class=HTMLResponse)
def raid_view(request: Request):
    return render_screen(request, "raid", "raid.html", "Raid nhóm lớp: Titan Ôn Thi", True)


@router.get("/adaptive", response_class=HTMLResponse)
def adaptive_view(request: Request):
    return render_screen(request, "adaptive", "adaptive.html", "Độ khó thích ứng", True)


@router.get("/gauss", response_class=HTMLResponse)
def gauss_view(request: Request, realm_id: str = "", question_id: int = 0):
    repo = get_repo()
    acc_id = get_active_acc_id(request)
    state = repo.get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    active_rid = active_realm.get("id", "")
    # Lọc lịch sử chat Gauss đúng theo môn học đang mở (LOGIC-04)
    if active_rid:
        state["gauss_chat"] = repo.get_gauss_chat(acc_id, realm_id=active_rid, limit=50)

    initial_question = ""
    if question_id > 0:
        question = next((q for q in active_realm.get("quiz_bank", []) if int(q.get("id", 0)) == question_id), None)
        if question:
            initial_question = question["question"]

    weak_rows = repo.get_realm_weaknesses(acc_id, active_rid, limit=3)
    if weak_rows:
        gauss_weaknesses = [
            {
                "type": "weakness",
                "chapter": row.get("chapter") or active_realm["name"],
                "question": row.get("question") or "",
                "wrong_attempts": int(row.get("wrong_attempts") or 0),
                "label": f"Sai {int(row.get('wrong_attempts') or 0)} lần · {row.get('chapter') or active_realm['name']}: {(row.get('question') or '')[:90]}",
            }
            for row in weak_rows
        ]
    else:
        summary_text = (active_realm.get("summary") or "").strip()
        gauss_weaknesses = [
            {
                "type": "summary",
                "chapter": active_realm["name"],
                "question": "",
                "wrong_attempts": 0,
                "label": summary_text or f"Chưa có lỗi sai nào trong môn {active_realm['name']} — hãy làm Quiz để Gauss ghi nhớ điểm yếu của bạn!",
            }
        ]

    gauss_tree = repo.get_gauss_tree(acc_id)

    return render_screen(
        request, "gauss", "gauss.html", "Gia sư AI - Hiền triết Gauss", True,
        {
            "active_realm": active_realm,
            "initial_question": initial_question,
            "gauss_weaknesses": gauss_weaknesses,
            "gauss_tree": gauss_tree,
            "gauss_topics": gauss_tree["topics"],
            "gauss_provider_label": get_active_ai_provider_label(),
        },
        preloaded_state=state,
    )


@router.get("/weekly-summary", response_class=HTMLResponse)
def weekly_summary_view(request: Request):
    return render_screen(request, "weekly-summary", "weekly_summary.html", "Tổng kết tuần", True)


@router.get("/notifications", response_class=HTMLResponse)
def notifications_view(request: Request):
    return render_screen(request, "notifications", "notifications.html", "Kịch bản thông báo", True)


@router.get("/design-system", response_class=HTMLResponse)
def design_system_view(request: Request):
    acc_id = get_active_acc_id(request)
    light_state = get_repo().get_light_shell_state(acc_id)
    return render_screen(request, "settings", "design_system.html", "Cài đặt & Design System", True, preloaded_state=light_state)


@router.get("/town", response_class=HTMLResponse)
def town_prototype_view(request: Request):
    return render_screen(request, "town", "town_prototype.html", "Thị Trấn StudyBoss (Pixel RPG)", False)


@router.get("/api/town/state")
def town_state_api(request: Request):
    import json
    from fastapi.responses import JSONResponse
    from repositories.sqlite.seed_data import BOSS_RARITY_META, get_boss_rarity

    acc_id = get_active_acc_id(request)
    repo = get_repo()
    state = repo.get_full_state(acc_id, include_answers=False)

    caught_bosses = []
    shiny_bosses = []
    active_companion = ""
    equipped_relic = ""
    all_questions = []
    all_flashcards = []
    conn = repo.get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if row and row["inventory_json"]:
            inv_raw = json.loads(row["inventory_json"])
            caught_bosses = list(inv_raw.get("caught_bosses") or [])
            shiny_bosses = list(inv_raw.get("shiny_bosses") or [])
            active_companion = str(inv_raw.get("active_companion") or "")
            equipped_relic = str((inv_raw.get("equipped") or {}).get("relic") or "")

        q_rows = cur.execute(
            """
            SELECT id, q_num, node_num, realm_id, chapter, difficulty, bloom_level,
                   question, options_json, explanation, solved, wrong_attempts, ai_source
            FROM questions
            WHERE account_id = ?
            ORDER BY realm_id ASC, difficulty ASC, id ASC
            """,
            (acc_id,),
        ).fetchall()
        for qr in q_rows:
            try:
                opts = json.loads(qr["options_json"] or "[]")
            except Exception:
                opts = []
            all_questions.append({
                "id": qr["id"],
                "q_num": qr["q_num"],
                "node_num": qr["node_num"],
                "realm_id": qr["realm_id"],
                "chapter": qr["chapter"] or "",
                "difficulty": int(qr["difficulty"] or 3),
                "bloom_level": qr["bloom_level"] or "understand",
                "question": qr["question"] or "",
                "options": opts,
                "explanation": qr["explanation"] or "",
                "solved": bool(qr["solved"]),
                "wrong_attempts": int(qr["wrong_attempts"] or 0),
                "ai_source": qr["ai_source"] or "",
            })

        fc_rows = cur.execute(
            """
            SELECT id, realm_id, fc_num, tag, front, prompt, back, next_review_date
            FROM flashcards
            WHERE account_id = ?
            ORDER BY realm_id ASC, fc_num ASC, id ASC
            """,
            (acc_id,),
        ).fetchall()
        for fr in fc_rows:
            all_flashcards.append({
                "id": fr["id"],
                "realm_id": fr["realm_id"],
                "fc_num": fr["fc_num"],
                "tag": fr["tag"] or "THẺ GHI NHỚ",
                "front": fr["front"] or "",
                "prompt": fr["prompt"] or "",
                "back": fr["back"] or "",
                "next_review_date": fr["next_review_date"] or "",
                "mastery": 100 if fr["next_review_date"] else 0,
            })
    finally:
        repo._close_conn(conn)

    enriched_bosses = []
    for b in (state.get("boss_list") or []):
        item = dict(b)
        bid = item.get("boss_id") or item.get("id") or "dragon"
        rkey = get_boss_rarity(bid, int(item.get("max_hp") or 1000))
        rmeta = BOSS_RARITY_META.get(rkey, BOSS_RARITY_META["rare"])
        item["rarity"] = rkey
        item["rarity_label"] = rmeta["label"]
        item["rarity_color"] = rmeta["color"]
        item["rarity_bg"] = rmeta["bg"]
        item["rarity_order"] = rmeta["order"]
        item["catch_rates"] = {"basic": list(rmeta["basic"]), "great": list(rmeta["great"])}
        enriched_bosses.append(item)

    enriched_bosses.sort(key=lambda x: (x.get("realm_id") or "", x.get("rarity_order") or 2, x.get("max_hp") or 0))

    return JSONResponse(
        {
            "ok": True,
            "account_id": acc_id,
            "is_guest": acc_id == "guest" or str(acc_id).startswith("guest_"),
            "user": state.get("user", {}),
            "caught_bosses": caught_bosses,
            "shiny_bosses": shiny_bosses,
            "active_companion": active_companion,
            "equipped_relic": equipped_relic,
            "realms": [
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "subject": r.get("subject", ""),
                    "summary": r.get("summary", ""),
                    "pages": r.get("pages", 0),
                    "progress": r.get("progress", 0),
                    "nodes": [
                        {
                            "id": n.get("id"),
                            "num": n.get("num"),
                            "name": n.get("name"),
                            "area": n.get("area", ""),
                            "status": n.get("status"),
                            "boss_name": n.get("boss_name"),
                            "quote": n.get("quote", ""),
                            "overview": n.get("chapter_overview", ""),
                            "chapter_summary": n.get("chapter_summary") or n.get("quote", ""),
                            "concepts": n.get("concepts") or [],
                            "formulas": n.get("formulas") or [],
                            "key_points": n.get("key_points") or [],
                            "pitfalls": n.get("pitfalls") or [],
                            "page_start": int(n.get("page_start") or 1),
                            "page_end": int(n.get("page_end") or 1),
                            "summary_source": n.get("summary_source", ""),
                        }
                        for n in (r.get("nodes") or [])
                    ],
                }
                for r in (state.get("realms") or [])
            ],
            "quiz_bank": all_questions or state.get("quiz_bank", []),
            "boss": state.get("boss", {}),
            "boss_list": enriched_bosses,
            "shop_items": state.get("shop_items", []),
            "quests": state.get("quests", []),
            "schedule": state.get("schedule", []),
            "gauss_chat": (state.get("gauss_chat") or [])[-12:],
            "stats_summary": state.get("stats_summary", {}),
            "flashcards": all_flashcards or state.get("flashcards", []),
            "ai_provider": get_active_ai_provider_label(),
        }
    )
