"""Router học tập & AI Pipeline: Upload tài liệu, Tái tạo Realm, Xóa Realm, Gia sư Gauss (0 raw SQL)."""

import asyncio
import re
from typing import Optional
from fastapi import APIRouter, Body, File, Request, UploadFile
from fastapi.responses import JSONResponse

from dependencies import (
    MAX_UPLOAD_SIZE,
    UPLOAD_CHUNK_SIZE,
    ai_rate_limiter,
    get_active_acc_id,
    study_service,
    upload_rate_limiter,
)
from schemas.requests import (
    ChapterSummaryRequest,
    GaussAskRequest,
    GaussConversationUpdateRequest,
    GaussFollowupSplitRequest,
    GaussSmartTurnRequest,
    GaussSolveSplitRequest,
    GaussTopicCreateRequest,
    GaussTopicUpdateRequest,
    GaussVerifySolutionRequest,
    RealmDeleteRequest,
    RegenerateRealmRequest,
)

router = APIRouter(tags=["study", "ai"])


@router.post("/api/realm/delete")
def api_realm_delete(request: Request, payload: RealmDeleteRequest):
    acc_id = get_active_acc_id(request)
    status, data = study_service.delete_realm(acc_id, payload.realm_id)
    return JSONResponse(data, status_code=status)


@router.post("/api/upload-pdf")
async def api_upload_pdf(request: Request, file: UploadFile = File(...)):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not upload_rate_limiter.check(f"upload:{acc_id}:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn tải tài liệu quá nhanh (tối đa 6 lần/phút). Vui lòng đợi ít giây rồi thử lại!"},
            status_code=429,
        )

    filename = file.filename or "Giao_trinh_moi.pdf"
    clean_name = re.sub(r"\.(pdf|txt|docx|md)$", "", filename, flags=re.IGNORECASE).replace("_", " ").strip()[:80] or "Giáo trình mới"

    chunks = []
    total_bytes = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_SIZE:
            await file.close()
            return JSONResponse(
                {"ok": False, "message": "⚠️ File tải lên vượt quá giới hạn 15MB! Vui lòng chọn file nhỏ hơn hoặc chia nhỏ giáo trình."},
                status_code=413,
            )
        chunks.append(chunk)

    content_bytes = b"".join(chunks)
    if total_bytes == 0:
        return JSONResponse({"ok": False, "message": "⚠️ File tải lên đang rỗng (0 byte)!"}, status_code=400)

    try:
        extract_meta = await asyncio.to_thread(study_service.extract_document, filename, content_bytes)
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=400)

    text_only = re.sub(r"\[Trang \d+\]|\s+", "", extract_meta["full_text"] or "")
    if len(text_only) < 20:
        return JSONResponse(
            {
                "ok": False,
                "message": "⚠️ Không đọc được chữ trong tài liệu! File PDF này có thể là bản chụp ảnh (scan) không có lớp văn bản (text layer). Vui lòng dùng file PDF có thể bôi đen chữ hoặc file DOCX/TXT.",
            },
            status_code=400,
        )

    try:
        ai_result = await asyncio.to_thread(
            study_service.analyze_document,
            clean_name,
            extract_meta["full_text"],
            extract_meta["total_pages"],
            extract_meta.get("chapters"),
        )
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=422)

    new_realm = await asyncio.to_thread(study_service.save_uploaded_realm, acc_id, clean_name, extract_meta, ai_result)

    # Tự động sinh đủ 4 Boss theo 4 bậc Bloom (Thường -> Hiếm -> Sử Thi -> Huyền Thoại), random ngoại hình từ 15 loài
    def _seed_realm_bosses():
        import random
        from dependencies import get_repo
        repo = get_repo()
        rid = new_realm["id"]
        short_title = clean_name[:26]
        common_pick = random.choice([("slime", "Slime", "#34d399"), ("cyber_owl", "Cú Mèo", "#06b6d4"), ("crystal_beetle", "Bọ Pha Lê", "#ec4899")])
        rare_pick = random.choice([("dragon", "Rồng", "#ff4d6d"), ("phoenix", "Phượng Hoàng", "#f97316"), ("frost_wolf", "Sói Băng", "#38bdf8"), ("sphinx", "Nhân Sư", "#eab308"), ("golem", "Golem", "#60a5fa")])
        epic_pick = random.choice([("hydra", "Hydra", "#f5c542"), ("kraken", "Kraken", "#0ea5e9"), ("shadow_knight", "Kỵ Sĩ", "#6366f1"), ("thunder_griffin", "Điểu Sư", "#facc15"), ("magma_tortoise", "Rùa Dung Nham", "#ef4444")])
        legend_pick = random.choice([("titan", "Titan", "#8b5cf6"), ("void_serpent", "Xà Vương", "#a855f7")])
        templates = [
            (f"{common_pick[0]}_{rid}", f"{common_pick[1]} {short_title}", f"Boss Thường · {short_title}", 650, common_pick[0], common_pick[2], 180, 90),
            (f"{rare_pick[0]}_{rid}", f"{rare_pick[1]} {short_title}", f"Boss Hiếm · {short_title}", 950, rare_pick[0], rare_pick[2], 260, 130),
            (f"{epic_pick[0]}_{rid}", f"{epic_pick[1]} {short_title}", f"Boss Sử Thi · {short_title}", 1200, epic_pick[0], epic_pick[2], 350, 175),
            (f"{legend_pick[0]}_{rid}", f"{legend_pick[1]} {short_title}", f"Boss Huyền Thoại · {short_title}", 1500, legend_pick[0], legend_pick[2], 500, 250),
        ]
        with repo.atomic_transaction() as (conn, cur):
            for bid, bname, label, mhp, svg_t, col, rxp, rgold in templates:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO boss_progress
                    (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote,
                     svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '[]')
                    """,
                    (acc_id, bid, bname, label, rid, mhp, mhp, f"Ôn kỹ kiến thức {short_title}", f"Hãy chứng minh ngươi đã nắm vững {short_title}!", svg_t, col, rxp, rgold),
                )

    await asyncio.to_thread(_seed_realm_bosses)

    trunc_note = ""
    if extract_meta["was_truncated"]:
        trunc_note = f" (Tài liệu dài: AI đã phân tích {extract_meta['analyzed_pages']}/{extract_meta['total_pages']} trang · {extract_meta['analyzed_chars']:,} ký tự đầu)."

    warn_note = f" [{new_realm['ai_warning']}]" if new_realm.get("ai_warning") else ""
    return JSONResponse({
        "ok": True,
        "realm": new_realm,
        "ai_source": new_realm["ai_source"],
        "ai_warning": new_realm.get("ai_warning", ""),
        "confidence_band": new_realm.get("confidence_band", "high"),
        "source_excerpt": new_realm.get("source_excerpt", ""),
        "was_truncated": extract_meta["was_truncated"],
        "quiz_count": len(new_realm["quiz_bank"]),
        "fc_count": len(new_realm["flashcards"]),
        "message": f"✨ Đã đọc '{clean_name}': Tạo {len(new_realm['nodes'])} chương, {len(new_realm['quiz_bank'])} Quiz, {len(new_realm['flashcards'])} Flashcard (+120 XP · +80 🪙)!{trunc_note}{warn_note}",
    })


@router.post("/api/ai/regenerate-realm")
async def api_ai_regenerate_realm(request: Request, payload: RegenerateRealmRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Quá nhiều yêu cầu AI (tối đa 15 lần/phút). Vui lòng đợi ít giây!"}, status_code=429)

    try:
        realm = await asyncio.to_thread(study_service.regenerate_realm, acc_id, payload.realm_id, payload.topic.strip())
    except LookupError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=404)
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=422)

    warn = f" ({realm['ai_warning']})" if realm.get("ai_warning") else ""
    return JSONResponse({
        "ok": True,
        "message": f"🤖 {realm['ai_source']}: Đã cập nhật Tóm tắt, {len(realm['quiz_bank'])} Quiz & {len(realm['flashcards'])} Flashcard mới!{warn}",
        "realm": realm,
    })


@router.post("/api/realms/{realm_id}/nodes/{node_id}/summary")
async def api_generate_chapter_summary(
    request: Request,
    realm_id: str,
    node_id: int,
    payload: Optional[ChapterSummaryRequest] = Body(default=None),
):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Quá nhiều yêu cầu AI (tối đa 15 lần/phút). Vui lòng đợi ít giây!"},
            status_code=429,
        )

    force_refresh = bool(payload.force_refresh) if payload else False
    result = await asyncio.to_thread(
        study_service.generate_chapter_summary,
        realm_id,
        node_id,
        acc_id,
        force_refresh,
    )
    if result is None:
        return JSONResponse(
            {"ok": False, "message": "Không tìm thấy chương học này trong tài khoản của bạn."},
            status_code=404,
        )
    return JSONResponse({"ok": True, "summary": result, **result})


@router.post("/api/gauss/ask")
async def api_gauss_ask(request: Request, payload: GaussAskRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Bạn hỏi Gauss quá nhanh (tối đa 15 lần/phút). Đợi ít giây nhé!"}, status_code=429)

    reply, updated_user = await asyncio.to_thread(study_service.ask_gauss, acc_id, payload.question.strip(), payload.realm_id)
    return JSONResponse({"ok": True, "reply": reply, "user": updated_user})


@router.post("/api/gauss/solve-split")
async def api_gauss_solve_split(request: Request, payload: GaussSolveSplitRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Bạn thao tác AI quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây!"}, status_code=429)

    clean_q = payload.question.strip()
    if not clean_q:
        return JSONResponse({"ok": False, "message": "Vui lòng nhập đề bài hoặc câu hỏi mới."}, status_code=422)

    result = await asyncio.to_thread(
        study_service.solve_new_problem_split,
        clean_q,
        payload.realm_id,
        acc_id,
    )
    return JSONResponse({"ok": True, **result})


@router.post("/api/gauss/followup-split")
async def api_gauss_followup_split(request: Request, payload: GaussFollowupSplitRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Bạn hỏi thêm quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây!"}, status_code=429)

    clean_q = payload.followup_question.strip()
    if not clean_q:
        return JSONResponse({"ok": False, "message": "Vui lòng nhập câu hỏi hoặc yêu cầu ví dụ."}, status_code=422)

    result = await asyncio.to_thread(
        study_service.ask_followup_right_pane,
        clean_q,
        payload.current_context,
        payload.realm_id,
        acc_id,
    )
    return JSONResponse({"ok": True, **result})


@router.post("/api/gauss/verify-solution")
async def api_gauss_verify_solution(request: Request, payload: GaussVerifySolutionRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Bạn kiểm chứng quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây!"}, status_code=429)

    conv_id = (payload.conversation_id or "").strip() or None
    if conv_id:
        result = await asyncio.to_thread(
            study_service.verify_solution_independently,
            conversation_id=conv_id,
            account_id=acc_id,
        )
        if result is None:
            return JSONResponse({"ok": False, "message": "Không tìm thấy bài toán cần kiểm chứng!"}, status_code=404)
        return JSONResponse({"ok": True, **result})

    if not payload.question.strip() or not payload.final_answer.strip():
        return JSONResponse(
            {"ok": False, "message": "Cần cung cấp `conversation_id` hoặc đầy đủ `question` và `final_answer`."},
            status_code=422,
        )

    result = await asyncio.to_thread(
        study_service.verify_solution_independently,
        payload.question.strip(),
        payload.steps,
        payload.final_answer.strip(),
    )
    return JSONResponse({"ok": True, **result})


# ==================== GAUSS STUDIO: 3-TIER TREE (SUBJECTS -> TOPICS -> CONVERSATIONS) & SMART TURN ====================


@router.get("/api/gauss/tree")
async def api_gauss_tree(request: Request):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, **tree})


@router.get("/api/gauss/topics")
async def api_gauss_list_topics(request: Request):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    topics = await asyncio.to_thread(study_service.list_gauss_topics, acc_id)
    return JSONResponse({"ok": True, "topics": topics})


@router.post("/api/gauss/topics")
async def api_gauss_create_topic(request: Request, payload: GaussTopicCreateRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    clean_name = payload.name.strip()
    if not clean_name:
        return JSONResponse({"ok": False, "message": "Tên thư mục chủ đề không được để trống."}, status_code=422)
    try:
        topic = await asyncio.to_thread(
            study_service.create_gauss_topic,
            acc_id,
            clean_name,
            payload.accent_color,
            payload.realm_id,
            payload.custom_subject_name,
        )
    except LookupError as err:
        return JSONResponse({"ok": False, "message": str(err)}, status_code=404)
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, "topic": topic, "tree": tree})


@router.patch("/api/gauss/topics/{topic_id}")
async def api_gauss_update_topic(request: Request, topic_id: str, payload: GaussTopicUpdateRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    fields_set = payload.model_fields_set
    update_subject = ("realm_id" in fields_set) or ("custom_subject_name" in fields_set)
    try:
        updated = await asyncio.to_thread(
            study_service.update_gauss_topic,
            acc_id,
            topic_id,
            payload.name,
            payload.accent_color,
            update_subject=update_subject,
            realm_id=payload.realm_id if "realm_id" in fields_set else None,
            custom_subject_name=payload.custom_subject_name if "custom_subject_name" in fields_set else None,
        )
    except LookupError as err:
        return JSONResponse({"ok": False, "message": str(err)}, status_code=404)
    if not updated:
        return JSONResponse({"ok": False, "message": "Không tìm thấy thư mục chủ đề này."}, status_code=404)
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, "topic": updated, "tree": tree})


@router.delete("/api/gauss/topics/{topic_id}")
async def api_gauss_delete_topic(request: Request, topic_id: str, delete_conversations: bool = False):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    res = await asyncio.to_thread(
        study_service.delete_gauss_topic,
        acc_id,
        topic_id,
        delete_conversations,
    )
    if not res:
        return JSONResponse({"ok": False, "message": "Không tìm thấy thư mục chủ đề cần xóa."}, status_code=404)
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, **res, "topics": tree["topics"], "tree": tree})


@router.get("/api/gauss/conversations/{conv_id}")
async def api_gauss_get_conversation(request: Request, conv_id: str):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    conv = await asyncio.to_thread(study_service.get_gauss_conversation, acc_id, conv_id)
    if not conv:
        return JSONResponse({"ok": False, "message": "Không tìm thấy bài toán này."}, status_code=404)
    return JSONResponse({"ok": True, "conversation": conv})


@router.patch("/api/gauss/conversations/{conv_id}")
async def api_gauss_update_conversation(request: Request, conv_id: str, payload: GaussConversationUpdateRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    updated = await asyncio.to_thread(
        study_service.update_gauss_conversation,
        acc_id,
        conv_id,
        payload.title,
        payload.topic_id,
    )
    if not updated:
        return JSONResponse(
            {"ok": False, "message": "Không tìm thấy bài toán hoặc thư mục đích không hợp lệ."},
            status_code=404,
        )
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, "conversation": updated, "topics": tree["topics"], "tree": tree})


@router.delete("/api/gauss/conversations/{conv_id}")
async def api_gauss_delete_conversation(request: Request, conv_id: str):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    deleted = await asyncio.to_thread(study_service.delete_gauss_conversation, acc_id, conv_id)
    if not deleted:
        return JSONResponse({"ok": False, "message": "Không tìm thấy bài toán cần xóa."}, status_code=404)
    tree = await asyncio.to_thread(study_service.get_gauss_tree, acc_id)
    return JSONResponse({"ok": True, "deleted_conversation_id": conv_id, "topics": tree["topics"], "tree": tree})


@router.post("/api/gauss/smart-turn")
async def api_gauss_smart_turn(request: Request, payload: GaussSmartTurnRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn thao tác AI quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây!"},
            status_code=429,
        )

    clean_msg = payload.message.strip()
    if not clean_msg:
        return JSONResponse({"ok": False, "message": "Vui lòng nhập nội dung câu hỏi hoặc bài toán."}, status_code=422)

    try:
        result = await asyncio.to_thread(
            study_service.handle_smart_turn,
            clean_msg,
            acc_id,
            payload.conversation_id,
            payload.topic_id,
            payload.realm_id,
            payload.custom_subject_name,
            payload.force_new_problem,
        )
    except LookupError as err:
        return JSONResponse({"ok": False, "message": str(err)}, status_code=404)

    return JSONResponse({"ok": True, **result})
