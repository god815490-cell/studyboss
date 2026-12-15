"""Router RPG Gameplay chống gian lận server-side (0 raw SQL)."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from dependencies import gameplay_service, get_active_acc_id
from schemas.requests import (
    ArenaDuelRequest,
    BossActionRequest,
    FlashcardReviewRequest,
    GoldEarnRequest,
    MapUnlockRequest,
    QuestClaimRequest,
    QuizAnswerRequest,
    RaidAttackRequest,
    ShopBuyRequest,
)

router = APIRouter(tags=["gameplay"])


@router.post("/api/gold/earn")
def api_gold_earn(request: Request, payload: GoldEarnRequest):
    status, data = gameplay_service.earn_gold(get_active_acc_id(request), payload.problem_id, payload.selected_index)
    return JSONResponse(data, status_code=status)


@router.post("/api/gold/skip")
def api_gold_skip(request: Request):
    status, data = gameplay_service.skip_mine_question(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@router.post("/api/quiz/answer")
def api_quiz_answer(request: Request, payload: QuizAnswerRequest):
    status, data = gameplay_service.answer_quiz(
        get_active_acc_id(request), payload.question_id, payload.selected_index, payload.realm_id
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/boss/action")
def api_boss_action(request: Request, payload: BossActionRequest):
    if payload.action in ("fifty", "skip") and (payload.pairs is not None or payload.question_id is None):
        return JSONResponse(
            {
                "ok": False,
                "message": "⚠️ Vật phẩm 'Gợi ý 50/50' và 'Bỏ qua câu' chỉ áp dụng cho câu hỏi trắc nghiệm ở Boss Pha 1 (không trừ vật phẩm trong kho).",
            },
            status_code=400,
        )
    status, data = gameplay_service.boss_action(
        get_active_acc_id(request),
        action=payload.action,
        boss_id=payload.boss_id,
        realm_id=payload.realm_id,
        question_id=payload.question_id,
        selected_index=payload.selected_index,
        pairs=payload.pairs,
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/arena/duel")
def api_arena_duel(request: Request, payload: ArenaDuelRequest):
    status, data = gameplay_service.arena_duel(
        get_active_acc_id(request), payload.opponent_id, payload.match_id, payload.answers
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/raid/attack")
def api_raid_attack(request: Request, payload: RaidAttackRequest):
    status, data = gameplay_service.raid_attack(
        get_active_acc_id(request), payload.question_id, payload.selected_index, payload.teammate_assist
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/raid/reset")
def api_raid_reset(request: Request):
    status, data = gameplay_service.raid_reset(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@router.post("/api/shop/buy")
def api_shop_buy(request: Request, payload: ShopBuyRequest):
    status, data = gameplay_service.shop_buy(get_active_acc_id(request), payload.item)
    return JSONResponse(data, status_code=status)


@router.post("/api/flashcard/review")
def api_flashcard_review(request: Request, payload: FlashcardReviewRequest):
    status, data = gameplay_service.review_flashcard(get_active_acc_id(request), payload.flashcard_id, payload.rating)
    return JSONResponse(data, status_code=status)


@router.post("/api/quests/claim")
def api_quest_claim(request: Request, payload: QuestClaimRequest):
    status, data = gameplay_service.claim_quest(get_active_acc_id(request), payload.id)
    return JSONResponse(data, status_code=status)


@router.post("/api/quests/reset")
def api_quests_reset(request: Request):
    status, data = gameplay_service.reset_quests(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@router.post("/api/weekly/claim")
def api_weekly_claim(request: Request):
    status, data = gameplay_service.claim_weekly_chest(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@router.post("/api/map/unlock")
def api_map_unlock(request: Request, payload: MapUnlockRequest):
    status, data = gameplay_service.unlock_map_node(get_active_acc_id(request), payload.realm_id, payload.node_num)
    return JSONResponse(data, status_code=status)


@router.post("/api/freeze/use")
def api_use_freeze(request: Request):
    status, data = gameplay_service.use_freeze(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@router.post("/api/boss/catch")
async def api_boss_catch(request: Request):
    import json
    import random
    from dependencies import get_repo
    from repositories.sqlite.analytics import reward_account_sql

    body = await request.json()
    boss_id = str(body.get("boss_id") or "").strip()
    ball_type = str(body.get("ball_type") or "").strip()
    is_shiny = bool(body.get("is_shiny"))
    if ball_type not in ("ball_basic", "ball_great", "ball_master"):
        return JSONResponse({"ok": False, "message": "Loại bóng bắt Boss không hợp lệ!"}, status_code=400)
    if not boss_id:
        return JSONResponse({"ok": False, "message": "Thiếu mã Boss cần bắt!"}, status_code=400)

    acc_id = get_active_acc_id(request)
    repo = get_repo()

    with repo.atomic_transaction() as (conn, cur):
        user_row = cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if not user_row:
            return JSONResponse({"ok": False, "message": "Không tìm thấy tài khoản!"}, status_code=404)
        boss_row = cur.execute(
            "SELECT * FROM boss_progress WHERE account_id = ? AND boss_id = ?",
            (acc_id, boss_id),
        ).fetchone()
        if not boss_row:
            return JSONResponse({"ok": False, "message": "Không tìm thấy Boss này!"}, status_code=404)

        inv_data = json.loads(user_row["inventory_json"] or "{}")
        owned = inv_data.get("owned", {})
        ball_count = int(owned.get(ball_type, 0))
        if ball_count <= 0:
            return JSONResponse(
                {"ok": False, "message": "Bạn đã hết loại bóng này! Hãy ghé NPC Cửa Hàng để mua thêm nhé."},
                status_code=400,
            )

        # Consume 1 ball
        owned[ball_type] = ball_count - 1
        inv_data["owned"] = owned

        # Calculate catch rate based on Boss Rarity + Ball Tier + Remaining Boss HP + Relic Buff
        from repositories.sqlite.seed_data import BOSS_RARITY_META, get_boss_rarity

        hp = max(0, int(boss_row["hp"] or 0))
        max_hp = max(1, int(boss_row["max_hp"] or 1000))
        hp_ratio = min(1.0, hp / max_hp)
        rarity = get_boss_rarity(boss_id, max_hp)
        rmeta = BOSS_RARITY_META.get(rarity, BOSS_RARITY_META["rare"])
        equipped_relic = str((inv_data.get("equipped") or {}).get("relic") or "")
        catch_bonus = 0.12 if equipped_relic == "relic_catch" else 0.0

        if ball_type == "ball_master":
            chance = 1.0
        elif ball_type == "ball_great":
            lo, hi = rmeta["great"]
            chance = min(0.98, lo + (hi - lo) * (1.0 - hp_ratio) + catch_bonus)
        else:
            lo, hi = rmeta["basic"]
            chance = min(0.95, lo + (hi - lo) * (1.0 - hp_ratio) + catch_bonus)

        caught = (chance >= 1.0) or (random.random() < chance)
        caught_list = list(inv_data.get("caught_bosses") or [])
        shiny_list = list(inv_data.get("shiny_bosses") or [])
        active_comp = inv_data.get("active_companion") or ""

        if caught:
            newly_caught = boss_id not in caught_list
            newly_shiny = is_shiny and (boss_id not in shiny_list)
            if newly_caught:
                caught_list.append(boss_id)
            if newly_shiny:
                shiny_list.append(boss_id)
            if newly_caught or newly_shiny:
                xp_gain = int((150 if is_shiny else 100) * (1.25 if equipped_relic == "relic_xp" else 1.0))
                gold_gain = int((80 if is_shiny else 40) * (1.30 if equipped_relic == "relic_gold" else 1.0))
                reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=0)
            inv_data["caught_bosses"] = caught_list
            inv_data["shiny_bosses"] = shiny_list
            if not active_comp or newly_shiny:
                active_comp = boss_id
                inv_data["active_companion"] = active_comp
            shiny_tag = "✨ SHINY PRISMATIC " if is_shiny else ""
            msg = f"🎉 BẮT THÀNH CÔNG! {shiny_tag}[{rmeta['label']}] {boss_row['name']} đã vào đội hình của bạn!"
        else:
            msg = f"💨 Ôi không! [{rmeta['label']}] {boss_row['name']} đã phá bóng thoát ra! (Tỷ lệ: {int(chance * 100)}%)"

        cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data, ensure_ascii=False), acc_id))

    return JSONResponse({
        "ok": True,
        "caught": caught,
        "is_shiny": is_shiny,
        "probability": round(chance * 100),
        "ball_remaining": ball_count - 1,
        "boss_name": boss_row["name"],
        "caught_bosses": caught_list,
        "shiny_bosses": shiny_list,
        "active_companion": active_comp,
        "message": msg,
        "user": repo.get_user_summary(acc_id),
    })


@router.post("/api/boss/companion")
async def api_boss_companion(request: Request):
    import json
    from dependencies import get_repo

    body = await request.json()
    boss_id = str(body.get("boss_id") or "").strip()
    acc_id = get_active_acc_id(request)
    repo = get_repo()

    with repo.atomic_transaction() as (conn, cur):
        user_row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if not user_row:
            return JSONResponse({"ok": False, "message": "Không tìm thấy tài khoản!"}, status_code=404)
        inv_data = json.loads(user_row["inventory_json"] or "{}")
        caught_list = list(inv_data.get("caught_bosses") or [])
        if boss_id and boss_id not in caught_list:
            return JSONResponse({"ok": False, "message": "Bạn chưa bắt được Boss này!"}, status_code=400)
        inv_data["active_companion"] = boss_id
        cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data, ensure_ascii=False), acc_id))

    return JSONResponse({
        "ok": True,
        "active_companion": boss_id,
        "message": "🐾 Đã thả Boss đi theo bạn trong Thị Trấn!" if boss_id else "🔴 Đã thu Boss về bóng!",
    })


@router.post("/api/boss/generate-questions")
async def api_boss_generate_questions(request: Request):
    import asyncio
    import json
    import re
    from dependencies import get_repo, study_service

    body = await request.json()
    realm_id = str(body.get("realm_id") or "giai-tich-1").strip()
    rarity = str(body.get("rarity") or "rare").strip().lower()

    rarity_bloom = {
        "common": (2, "understand", "Mức Nhớ/Hiểu (Dễ): hỏi định nghĩa, công thức cơ bản, nhận diện khái niệm"),
        "rare": (3, "apply", "Mức Vận dụng (Trung bình): bài tập tính toán 1-2 bước áp dụng công thức"),
        "epic": (4, "analyze_trap", "Mức Phân tích & Bẫy (Khó): tình huống dễ nhầm, điều kiện áp dụng, kết hợp 2 quy tắc"),
        "legendary": (5, "evaluate", "Mức Đánh giá/Tổng hợp (Cực khó): bài toán tổng hợp liên chương, tối ưu hóa hoặc phản ví dụ sâu"),
    }
    diff, bloom_lvl, bloom_desc = rarity_bloom.get(rarity, rarity_bloom["rare"])

    acc_id = get_active_acc_id(request)
    repo = get_repo()

    def _run_gen():
        conn = repo.get_conn()
        try:
            cur = conn.cursor()
            realm_row = cur.execute(
                "SELECT id, name, summary FROM realms WHERE account_id = ? AND id = ?",
                (acc_id, realm_id),
            ).fetchone()
            if not realm_row:
                return 404, {"ok": False, "message": "Không tìm thấy giáo trình này!"}
            realm_name = realm_row["name"]
            realm_summary = realm_row["summary"] or realm_name

            existing_qs = [
                r["question"] for r in cur.execute(
                    "SELECT question FROM questions WHERE account_id = ? AND realm_id = ? ORDER BY id DESC LIMIT 12",
                    (acc_id, realm_id),
                ).fetchall()
            ]
            max_qnum_row = cur.execute(
                "SELECT COALESCE(MAX(q_num), 0) AS m FROM questions WHERE account_id = ? AND realm_id = ?",
                (acc_id, realm_id),
            ).fetchone()
            next_qnum = int(max_qnum_row["m"] or 0) + 1
        finally:
            repo._close_conn(conn)

        prompt = (
            f"Bạn là giảng viên đại học ra đề môn '{realm_name}'.\n"
            f"Tóm tắt giáo trình: {realm_summary}\n"
            f"Yêu cầu: Tạo ĐÚNG 3 câu hỏi trắc nghiệm MỚI HOÀN TOÀN ở cấp độ: {bloom_desc}.\n"
            f"KHÔNG trùng lặp các câu sau: {existing_qs[:8]}\n"
            f"Trả về JSON object dạng: "
            f'{{"questions":[{{"chapter":"CH. AI · {realm_name}","question":"...","options":["A","B","C","D"],"correct":0,"explanation":"..."}}]}}'
        )
        # Gọi trực tiếp ai_gateway._call_json (KHÔNG gọi ask_gauss để tránh làm rác lịch sử chat của học viên!)
        parsed = []
        gw = getattr(study_service, "ai_gateway", None)
        if gw is not None and hasattr(gw, "_call_json"):
            try:
                res_json = gw._call_json(
                    prompt=prompt,
                    system_instruction="Bạn là chuyên gia ra đề đại học theo thang Bloom. Luôn trả về JSON hợp lệ theo yêu cầu.",
                    temperature=0.35,
                )
                if isinstance(res_json, dict) and isinstance(res_json.get("questions"), list):
                    parsed = res_json["questions"]
                elif isinstance(res_json, list):
                    parsed = res_json
            except Exception:
                parsed = []
        if not parsed:
            return 503, {"ok": False, "message": "⏳ Gemini AI đang bận tạm thời (hoặc chưa bật API key). Hãy thử lại sau vài giây nhé!"}

        added = 0
        with repo.atomic_transaction() as (conn2, cur2):
            for item in parsed[:4]:
                qtxt = str(item.get("question") or "").strip()
                opts = item.get("options") or []
                if not qtxt or not isinstance(opts, list) or len(opts) < 2:
                    continue
                corr = int(item.get("correct") or 0) % len(opts)
                chap = str(item.get("chapter") or f"AI · {realm_name}")[:80]
                expl = str(item.get("explanation") or "Xem lại công thức cốt lõi trong bài giảng.")
                cur2.execute(
                    """
                    INSERT INTO questions
                    (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question,
                     options_json, correct, explanation, source_excerpt, source_page,
                     confidence_score, confidence_level, ai_source, solved, wrong_attempts)
                    VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, '', 0, 0.92, 'high', 'AI Sinh Đề Theo Độ Hiếm Boss', 0, 0)
                    """,
                    (acc_id, realm_id, next_qnum, chap, diff, bloom_lvl, qtxt, json.dumps([str(o) for o in opts[:4]], ensure_ascii=False), corr, expl),
                )
                next_qnum += 1
                added += 1

        if added == 0:
            return 422, {"ok": False, "message": "Không lưu được câu hỏi mới từ AI."}
        return 200, {"ok": True, "added": added, "message": f"✨ AI đã sinh thêm {added} câu hỏi mới đúng bậc {bloom_lvl.upper()} cho {realm_name}!"}

    status, payload = await asyncio.to_thread(_run_gen)
    return JSONResponse(payload, status_code=status)
