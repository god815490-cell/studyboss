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
    from dependencies import get_repo

    body = await request.json()
    boss_id = str(body.get("boss_id") or "").strip()
    ball_type = str(body.get("ball_type") or "").strip()
    is_shiny = bool(body.get("is_shiny"))
    if ball_type not in ("ball_basic", "ball_great", "ball_master"):
        return JSONResponse({"ok": False, "message": "Loại bóng bắt Boss không hợp lệ!"}, status_code=400)
    if not boss_id:
        return JSONResponse({"ok": False, "message": "Thiếu mã Boss cần bắt!"}, status_code=400)

    acc_id = get_active_acc_id(request)
    status, data = get_repo().catch_boss(acc_id, boss_id, ball_type, is_shiny=is_shiny)
    return JSONResponse(data, status_code=status)


@router.post("/api/boss/companion")
async def api_boss_companion(request: Request):
    from dependencies import get_repo

    body = await request.json()
    boss_id = str(body.get("boss_id") or "").strip()
    acc_id = get_active_acc_id(request)
    status, data = get_repo().set_active_companion(acc_id, boss_id)
    return JSONResponse(data, status_code=status)


@router.post("/api/boss/generate-questions")
async def api_boss_generate_questions(request: Request):
    import asyncio
    from dependencies import ai_rate_limiter, get_repo, study_service

    acc_id = get_active_acc_id(request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"bossgen:{acc_id}:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn tạo đề AI quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây rồi thử lại!"},
            status_code=429,
        )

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
    repo = get_repo()

    def _run_gen():
        ctx = repo.get_realm_generation_context(acc_id, realm_id)
        if not ctx:
            return 404, {"ok": False, "message": "Không tìm thấy giáo trình này!"}

        realm_name = ctx["realm_name"]
        rag_block = "\n\n".join(ctx["rag_passages"]) if ctx["rag_passages"] else (ctx["raw_excerpt"] or ctx["summary"])
        nodes_block = "\n".join(ctx["node_notes"][:6])

        prompt = (
            f"Bạn là giảng viên đại học ra đề môn '{realm_name}'.\n"
            f"Tóm tắt tổng quan: {ctx['summary']}\n"
            f"Các chương trọng tâm:\n{nodes_block}\n\n"
            f"TRÍCH ĐOẠN GIÁO TRÌNH GỐC (BẮT BUỘC bám sát nội dung này, không bịa ngoài tài liệu):\n{rag_block}\n\n"
            f"Yêu cầu: Tạo ĐÚNG 3 câu hỏi trắc nghiệm MỚI HOÀN TOÀN ở cấp độ: {bloom_desc}.\n"
            f"KHÔNG trùng lặp các câu sau: {ctx['existing_questions'][:8]}\n"
            f"Đáp án đúng phải phân bổ đều giữa 0, 1, 2, 3 (KHÔNG dồn vào 1 vị trí).\n"
            f"Trả về JSON object dạng: "
            f'{{"questions":[{{"chapter":"CH. AI · {realm_name}","question":"...","options":["...","...","...","..."],"correct":0,"explanation":"...","source_page":1,"source_excerpt":"..."}}]}}'
        )
        parsed = []
        gw = getattr(study_service, "ai_gateway", None)
        call_fn = getattr(gw, "call_json", None) or getattr(gw, "_call_json", None)
        if callable(call_fn):
            try:
                res_json = call_fn(
                    prompt=prompt,
                    system_instruction="Bạn là chuyên gia ra đề đại học theo thang Bloom. Bám sát trích đoạn RAG của giáo trình và luôn trả về JSON hợp lệ.",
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

        added = repo.insert_generated_questions(acc_id, realm_id, realm_name, parsed, ctx["next_qnum"], diff, bloom_lvl)
        if added == 0:
            return 422, {"ok": False, "message": "Không lưu được câu hỏi mới từ AI."}
        return 200, {"ok": True, "added": added, "message": f"✨ AI RAG đã sinh thêm {added} câu hỏi mới bám sát giáo trình đúng bậc {bloom_lvl.upper()} cho {realm_name}!"}

    status, payload = await asyncio.to_thread(_run_gen)
    return JSONResponse(payload, status_code=status)
