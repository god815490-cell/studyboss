"""Router render 22 màn hình HTML với view-scoped state (0 raw SQL, không over-fetch trên /landing, /login)."""

import re
from fastapi import APIRouter, Request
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
    acc_id = get_active_acc_id(request)
    if acc_id == "guest":
        light_state = get_repo().get_light_shell_state(acc_id)
        return render_screen(request, "landing", "landing.html", "Trang chủ StudyBoss", False, preloaded_state=light_state)
    return render_screen(request, "dashboard", "dashboard.html", "Sảnh chính", True)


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


@router.get("/realm", response_class=HTMLResponse)
def realm_view(request: Request, id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_repo().get_full_state(acc_id, include_answers=False)
    realm = dict(pick_realm_safe(state, id))
    realm["chapters"] = [
        {
            "num": n["num"],
            "title": f"Ch.{n['num']} {n['name']}",
            "boss": n["boss_name"],
            "boss_id": n["boss_id"],
            "accuracy": n.get("accuracy", 0),
            "quiz_count": n.get("quiz_count", 15),
            "fc_count": n.get("fc_count", 12),
            "status": "done" if "done" in n["status"] else ("current" if n["status"] == "current" else "locked"),
            "summary": n.get("quote", ""),
        }
        for n in realm.get("nodes", [])
    ]
    return render_screen(request, "realm", "realm.html", f"Vùng đất {realm['name']}", True, {"realm": realm}, preloaded_state=state)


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
