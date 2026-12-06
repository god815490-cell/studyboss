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
