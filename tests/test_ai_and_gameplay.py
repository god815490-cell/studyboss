"""
Bộ kiểm thử tự động chuyên sâu StudyBoss 3.1 (AI Engine, Gemini Mock, Gauss, Boss, Arena/Raid, Empty-State).
Chạy 100% offline, hoàn toàn cô lập DB bằng `tmp_path` + `STUDYBOSS_DB_PATH`.
"""

import io
import json
import os
import urllib.error
import zipfile
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

import ai_engine
from gateways.document_extractor import MAX_AI_TEXT_CHARS, MAX_PDF_PAGES_ANALYZED
from repositories.sqlite_repo import SqliteDataRepository

SAMPLE_ML_TEXT = (
    "Machine Learning is defined as a branch of AI that learns patterns from data.\n"
    "Overfitting refers to a model memorizing training noise instead of generalizing.\n"
    "A Neural Network consists of interconnected layers of artificial neurons.\n"
    "Gradient Descent is an optimization algorithm for minimizing loss functions.\n"
    "Cross-Validation is a technique used to evaluate model performance reliably.\n"
)


def _valid_ai_payload(
    *,
    quiz_bank: List[Dict[str, Any]] | None = None,
    boss_overrides: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    boss = {
        "name": "Rồng Kiểm Thử",
        "svg_type": "dragon",
        "weakness": "Định lý cốt lõi",
        "quote": "Hãy chứng minh kiến thức của ngươi!",
        "hp": 900,
        "max_hp": 900,
        "reward_xp": 300,
        "reward_gold": 150,
    }
    if boss_overrides:
        boss.update(boss_overrides)

    default_quiz = [
        {
            "id": 1,
            "chapter": "CH.1 · CƠ BẢN",
            "question": "Đạo hàm của $x^2$ là gì?",
            "options": ["$2x$", "$x$", "$x^2$", "$2$"],
            "correct": 0,
            "explanation": "Áp dụng công thức $(x^n)' = n x^{n-1}$.",
        }
    ]
    return {
        "symbol": r"$\Omega$",
        "summary": "Tóm tắt giáo trình kiểm thử.",
        "boss": boss,
        "nodes": [
            {
                "num": 1,
                "name": "Chương 1",
                "area": "ẢI 1",
                "boss_id": "slime",
                "boss_name": "Slime 1",
                "status": "current",
                "quiz_count": 5,
                "fc_count": 5,
                "accuracy": 0,
                "quote": "Khởi đầu chương 1.",
            }
        ],
        "quiz_bank": default_quiz if quiz_bank is None else quiz_bank,
        "flashcards": [
            {
                "id": 1,
                "tag": "KHÁI NIỆM",
                "front": "Đạo hàm cơ bản",
                "prompt": "Công thức đạo hàm $x^n$?",
                "back": "$(x^n)' = n x^{n-1}$",
            }
        ],
    }


def _make_mock_http_response(body_obj: Dict[str, Any]) -> MagicMock:
    raw = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
    resp = MagicMock()
    resp.read.return_value = raw
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


def _make_http_error(code: int, body: str = '{"error":"simulated"}') -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
        code=code,
        msg=f"HTTP {code}",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    """
    Cô lập hoàn toàn SQLite vào `tmp_path/studyboss_test.db` thông qua `STUDYBOSS_DB_PATH`.
    Không bao giờ đụng tới file `studyboss.db` thật.
    """
    db_file = tmp_path / "studyboss_test.db"
    monkeypatch.setenv("STUDYBOSS_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MODE", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    import database
    import main

    repo = SqliteDataRepository(str(db_file))
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "DB_FILE", str(db_file))
    monkeypatch.setattr(database, "default_repo", repo)
    monkeypatch.setattr(main, "default_repo", repo)
    monkeypatch.setattr(main.study_service, "repo", repo)
    monkeypatch.setattr(main.gameplay_service, "repo", repo)

    # Làm sạch bộ đếm rate limiter trước mỗi test
    main.ai_rate_limiter._hits.clear()
    main.auth_rate_limiter._hits.clear()

    return {"main": main, "database": database, "repo": repo, "db_file": db_file}


@pytest.fixture()
def client(isolated_app):
    main = isolated_app["main"]
    with TestClient(main.app) as c:
        yield c


# ============================================================================
# NHÓM 1: UNIT TEST CHO ai_engine.py
# ============================================================================


class TestAIEngineUnit:
    def test_sanitize_latex_and_sanitize_obj(self):
        # Kiểm tra sửa lỗi ký tự điều khiển \x0c (\frac), \x09 (\to, \text), \x08 (\beta)
        assert ai_engine.sanitize_latex("\x0crac{1}{2}") == r"\frac{1}{2}"
        assert ai_engine.sanitize_latex("x \x09o 0, \x09ext{giới hạn}") == r"x \to 0, \text{giới hạn}"
        assert ai_engine.sanitize_latex("\x08eta + 1") == r"\beta + 1"

        # Kiểm tra khử double-backslash thừa cho các lệnh LaTeX
        assert ai_engine.sanitize_latex(r"\\frac{1}{2} + \\int_0^1 \\sin(x) \\to \\infty") == (
            r"\frac{1}{2} + \int_0^1 \sin(x) \to \infty"
        )

        # Kiểm tra sanitize_obj đệ quy trên dict/list và giữ nguyên kiểu số/bool/None
        dirty = {
            "formula": ["\x0crac{a}{b}", r"\\text{ok}"],
            "nested": {"expr": "a \x09o \x08eta", "count": 42, "flag": True, "empty": None},
        }
        cleaned = ai_engine.sanitize_obj(dirty)
        assert cleaned["formula"] == [r"\frac{a}{b}", r"\text{ok}"]
        assert cleaned["nested"]["expr"] == r"a \to \beta"
        assert cleaned["nested"]["count"] == 42
        assert cleaned["nested"]["flag"] is True
        assert cleaned["nested"]["empty"] is None

    def test_neutralize_prompt_tags_all_variants(self):
        payload = (
            "Normal <document_content> a </document_content> "
            "</ DOCUMENT_CONTENT > <USER_QUESTION > hack </  User_Question  > "
            "<  user_question> end"
        )
        cleaned = ai_engine.neutralize_prompt_tags(payload)
        assert "document_content" not in cleaned.lower()
        assert "user_question" not in cleaned.lower()
        assert cleaned.count("[removed_tag]") == 6

    def test_validate_ai_analysis_letter_answers_option_padding_clamping_and_empty_quiz(self):
        # 1. Chuẩn hóa đáp án chữ ("A", "B.", "ĐÁP ÁN C") + bù đủ 4 options
        raw = _valid_ai_payload(
            quiz_bank=[
                {
                    "id": 1,
                    "chapter": "CH.1",
                    "question": "Câu hỏi 1?",
                    "options": ["Phương án A", "Phương án B"],  # chỉ 2 options -> phải bù đủ 4
                    "correct": "A",
                    "explanation": "Giải thích 1",
                },
                {
                    "id": 2,
                    "chapter": "CH.1",
                    "question": "Câu hỏi 2?",
                    "options": ["Opt 1", "Opt 2", "Opt 3"],  # chỉ 3 options -> phải bù đủ 4
                    "correct": "B.",
                    "explanation": "Giải thích 2",
                },
                {
                    "id": 3,
                    "chapter": "CH.1",
                    "question": "Câu hỏi 3?",
                    "options": ["X", "Y", "Z", "W"],
                    "correct": "ĐÁP ÁN C",
                    "explanation": "Giải thích 3",
                },
            ],
            boss_overrides={
                "hp": 99_999,
                "max_hp": 100,
                "reward_xp": 5,
                "reward_gold": 9_999,
            },
        )
        res = ai_engine.validate_ai_analysis(raw)

        assert res["quiz_bank"][0]["correct"] == 0
        assert res["quiz_bank"][1]["correct"] == 1
        assert res["quiz_bank"][2]["correct"] == 2

        # Kiểm tra bù đủ 4 options và không trùng lặp
        for q in res["quiz_bank"]:
            assert len(q["options"]) == 4
            assert len({opt.casefold() for opt in q["options"]}) == 4

        # Kiểm tra giới hạn hp [300, 3000], reward_xp [50, 1000], reward_gold [30, 500]
        assert res["boss"]["hp"] == 3000
        assert res["boss"]["max_hp"] == 3000  # max(hp, max_hp)
        assert res["boss"]["reward_xp"] == 50
        assert res["boss"]["reward_gold"] == 500

        # Kiểm tra giới hạn cận dưới hp/reward_gold và cận trên reward_xp
        raw_low = _valid_ai_payload(
            boss_overrides={"hp": 10, "max_hp": 20, "reward_xp": 50_000, "reward_gold": 1}
        )
        res_low = ai_engine.validate_ai_analysis(raw_low)
        assert res_low["boss"]["hp"] == 300
        assert res_low["boss"]["max_hp"] == 300
        assert res_low["boss"]["reward_xp"] == 1000
        assert res_low["boss"]["reward_gold"] == 30

        # 2. Ném ValueError khi quiz_bank rỗng
        raw_empty = _valid_ai_payload(quiz_bank=[])
        with pytest.raises(ValueError, match="quiz_bank"):
            ai_engine.validate_ai_analysis(raw_empty)

    def test_extract_text_from_bytes_security_and_truncation(self):
        # Sai magic bytes PDF
        with pytest.raises(ValueError, match="magic bytes"):
            ai_engine.extract_text_from_bytes("fake.pdf", b"NOT_A_PDF_HEADER_12345")

        # Sai magic bytes DOCX
        with pytest.raises(ValueError, match="magic bytes"):
            ai_engine.extract_text_from_bytes("fake.docx", b"NOT_A_ZIP_HEADER_12345")

        # File nhị phân giả danh .txt (chứa null byte)
        with pytest.raises(ValueError, match="nhị phân"):
            ai_engine.extract_text_from_bytes("binary.txt", b"\x89PNG\r\n\x1a\n\x00\x00\x00IHDR")

        # File PDF > 30 trang -> cắt cụt (was_truncated=True, analyzed_pages=30)
        writer = PdfWriter()
        for _ in range(MAX_PDF_PAGES_ANALYZED + 5):
            writer.add_blank_page(width=200, height=200)
        pdf_buf = io.BytesIO()
        writer.write(pdf_buf)
        pdf_meta = ai_engine.extract_text_from_bytes("big_book.pdf", pdf_buf.getvalue())
        assert pdf_meta["total_pages"] == MAX_PDF_PAGES_ANALYZED + 5
        assert pdf_meta["analyzed_pages"] == MAX_PDF_PAGES_ANALYZED
        assert pdf_meta["was_truncated"] is True

        # File TXT > MAX_AI_TEXT_CHARS ký tự -> was_truncated=True, analyzed_chars == MAX_AI_TEXT_CHARS
        repeat_n = (MAX_AI_TEXT_CHARS // 40) + 50
        long_txt = ("Machine Learning is defined as a branch of AI.\n" * repeat_n).encode("utf-8")
        assert len(long_txt) > MAX_AI_TEXT_CHARS
        txt_meta = ai_engine.extract_text_from_bytes("long.txt", long_txt)
        assert txt_meta["total_chars"] > MAX_AI_TEXT_CHARS
        assert txt_meta["analyzed_chars"] == MAX_AI_TEXT_CHARS
        assert txt_meta["was_truncated"] is True


# ============================================================================
# NHÓM 2: MOCK GEMINI REST API (urllib.request.urlopen)
# ============================================================================


class TestGeminiRestAPIMock:
    def test_happy_path_direct_gemini(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyUNIT_TEST_FAKE_KEY")
        gemini_json = _valid_ai_payload()
        api_envelope = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": json.dumps(gemini_json, ensure_ascii=False)}]},
                }
            ]
        }

        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(api_envelope)) as mock_open:
            res = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 3)

        assert mock_open.call_count == 1
        assert "Gemini AI" in res["ai_source"]
        assert res["ai_warning"] == ""
        assert len(res["quiz_bank"]) == 1

    @pytest.mark.parametrize("status_code", [401, 403])
    def test_http_401_403_fail_fast_no_retry(self, monkeypatch, status_code):
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyBAD_KEY")

        with (
            patch("urllib.request.urlopen", side_effect=_make_http_error(status_code)) as mock_open,
            patch("time.sleep") as mock_sleep,
        ):
            res = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)

        assert mock_open.call_count == 1
        assert mock_sleep.call_count == 0
        assert res["ai_source"].startswith("AI Nội Bộ")
        assert "401/403" in res["ai_warning"]

    @pytest.mark.parametrize("status_code", [429, 503])
    def test_http_429_503_retry_twice_then_fallback(self, monkeypatch, status_code):
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyQUOTA_KEY")

        def raise_err(*args, **kwargs):
            raise _make_http_error(status_code)

        with (
            patch("urllib.request.urlopen", side_effect=raise_err) as mock_open,
            patch("time.sleep") as mock_sleep,
        ):
            res = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)

        # 3 model (gemini-4-hydrogen -> gemini-3.8-flash -> gemini-3.5-flash-lite) × 2 attempt => 3 lần retry
        assert mock_sleep.call_count == 3
        assert mock_open.call_count == 6
        assert res["ai_source"].startswith("AI Nội Bộ")
        assert str(status_code) in res["ai_warning"]

    def test_max_tokens_and_safety_block_handled_safely(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTEST_KEY")

        max_tokens_env = {
            "candidates": [
                {
                    "finishReason": "MAX_TOKENS",
                    "content": {"parts": [{"text": '{"symbol": "X"'}]},
                }
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(max_tokens_env)):
            res_mt = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert res_mt["ai_source"].startswith("AI Nội Bộ")
        assert "MAX_TOKENS" in res_mt["ai_warning"]

        safety_block_env = {"promptFeedback": {"blockReason": "SAFETY"}}
        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(safety_block_env)):
            res_sf = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert res_sf["ai_source"].startswith("AI Nội Bộ")
        assert "SAFETY" in res_sf["ai_warning"]

    def test_truncated_json_and_invalid_pydantic_schema_fallback(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTEST_KEY")

        # 1. JSON bị cắt giữa chừng
        truncated_env = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": '{"symbol": "$\\Omega$", "quiz_bank": ['}]},
                }
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(truncated_env)):
            res_trunc = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert res_trunc["ai_source"].startswith("AI Nội Bộ")
        assert res_trunc["ai_warning"] != ""

        # 2. JSON hợp lệ cú pháp nhưng sai schema Pydantic (quiz_bank rỗng)
        bad_schema_env = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"text": json.dumps(_valid_ai_payload(quiz_bank=[]), ensure_ascii=False)}
                        ]
                    },
                }
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(bad_schema_env)):
            res_bad = ai_engine.analyze_uploaded_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert res_bad["ai_source"].startswith("AI Nội Bộ")
        assert "schema" in res_bad["ai_warning"].lower()


# ============================================================================
# NHÓM 3: KIỂM THỬ GIA SƯ GAUSS (/api/gauss/ask)
# ============================================================================


class TestGaussTutorAPI:
    def test_gauss_gemini_success_and_non_calculus_fallback(self, client, monkeypatch):
        # 1. Mock Gemini trả lời thành công
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyGAUSS_TEST_KEY")
        gemini_tutor_resp = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "text": "Định luật II Newton liên hệ lực và gia tốc.",
                                        "formula": [r"$$\vec{F} = m\vec{a}$$"],
                                    },
                                    ensure_ascii=False,
                                )
                            }
                        ]
                    },
                }
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_mock_http_response(gemini_tutor_resp)):
            r_ok = client.post(
                "/api/gauss/ask",
                json={"question": "Giải thích Định luật II Newton?", "realm_id": "vat-ly"},
            )
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["ok"] is True
        assert body["reply"]["ai_warning"] == ""
        assert body["reply"]["rewardable"] is True
        assert "Newton" in body["reply"]["text"]

        # 2. Fallback nội bộ với môn không phải Giải tích (Vật lý + giáo trình ML_Notes mới upload)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        r_phys = client.post(
            "/api/gauss/ask",
            json={"question": "Định luật II Newton là gì?", "realm_id": "vat-ly"},
        )
        assert r_phys.status_code == 200
        phys_reply = r_phys.json()["reply"]
        assert phys_reply["rewardable"] is True
        assert "Vật lý" in phys_reply["text"] or "Newton" in phys_reply["text"]
        assert "búp bê Nga" not in phys_reply["text"]

        # Upload ML_Notes.txt và hỏi về Overfitting
        r_up = client.post(
            "/api/upload-pdf",
            files={"file": ("ML_Notes.txt", SAMPLE_ML_TEXT.encode("utf-8"), "text/plain")},
        )
        assert r_up.status_code == 200
        ml_realm_id = r_up.json()["realm"]["id"]

        r_ml = client.post(
            "/api/gauss/ask",
            json={"question": "What is Overfitting?", "realm_id": ml_realm_id},
        )
        assert r_ml.status_code == 200
        ml_reply = r_ml.json()["reply"]
        assert ml_reply["rewardable"] is True
        assert "overfitting" in ml_reply["text"].lower()

    def test_gauss_rate_limiter_429_after_15_requests(self, client):
        for i in range(15):
            r = client.post(
                "/api/gauss/ask",
                json={"question": f"Định luật II Newton lần {i}", "realm_id": "vat-ly"},
            )
            assert r.status_code == 200, f"Request #{i + 1} bị chặn sớm với mã {r.status_code}"

        r_16 = client.post(
            "/api/gauss/ask",
            json={"question": "Câu hỏi thứ 16 vượt giới hạn", "realm_id": "vat-ly"},
        )
        assert r_16.status_code == 429


# ============================================================================
# NHÓM 4: LUỒNG CHIẾN ĐẤU BOSS PHA 1 & PHA 2 (/api/boss/action)
# ============================================================================


class TestBossBattleFlow:
    def _get_first_question_with_answer(self, repo: SqliteDataRepository, acc_id: str = "guest"):
        st = repo.get_full_state(acc_id, include_answers=True)
        q = st["realms"][0]["quiz_bank"][0]
        return q["id"], q["correct"], st["realms"][0]["id"]

    def test_boss_hearts_zero_blocks_attack_then_heal_and_revive(self, client, isolated_app):
        repo = isolated_app["repo"]
        q_id, correct_idx, realm_id = self._get_first_question_with_answer(repo)
        wrong_idx = (correct_idx + 1) % 4

        # Trả lời sai liên tiếp cho đến khi tim về 0
        hearts = repo.get_full_state("guest")["user"]["hearts"]
        for _ in range(hearts):
            r = client.post(
                "/api/boss/action",
                json={
                    "action": "attack",
                    "boss_id": "dragon",
                    "realm_id": realm_id,
                    "question_id": q_id,
                    "selected_index": wrong_idx,
                },
            )
            assert r.status_code == 200
            assert r.json()["correct"] is False

        assert repo.get_full_state("guest")["user"]["hearts"] == 0

        # Tấn công tiếp khi 0 tim bị chặn (400)
        r_blocked = client.post(
            "/api/boss/action",
            json={
                "action": "attack",
                "boss_id": "dragon",
                "realm_id": realm_id,
                "question_id": q_id,
                "selected_index": correct_idx,
            },
        )
        assert r_blocked.status_code == 400

        # Dùng heal hồi 1 tim thành công
        r_heal = client.post("/api/boss/action", json={"action": "heal", "boss_id": "dragon"})
        assert r_heal.status_code == 200
        assert r_heal.json()["user"]["hearts"] == 1

        # Làm cạn tim lần nữa và cạn sạch bình heal -> dùng revive hồi 2 tim
        with repo.atomic_transaction() as (conn, cur):
            row = cur.execute("SELECT inventory_json FROM accounts WHERE id = 'guest'").fetchone()
            inv = json.loads(row["inventory_json"])
            inv["owned"]["heal"] = 0
            cur.execute(
                "UPDATE accounts SET hearts = 0, inventory_json = ? WHERE id = 'guest'",
                (json.dumps(inv),),
            )

        r_revive = client.post("/api/boss/action", json={"action": "revive", "boss_id": "dragon"})
        assert r_revive.status_code == 200
        assert r_revive.json()["user"]["hearts"] == 2

    def test_boss_fifty_and_skip_phase1(self, client, isolated_app):
        repo = isolated_app["repo"]
        q_id, correct_idx, realm_id = self._get_first_question_with_answer(repo)

        inv_before = repo.get_full_state("guest")["user"]["inventory"]
        fifty_before = inv_before["fifty"]
        skip_before = inv_before["skip"]

        r_fifty = client.post(
            "/api/boss/action",
            json={"action": "fifty", "boss_id": "dragon", "realm_id": realm_id, "question_id": q_id},
        )
        assert r_fifty.status_code == 200
        hidden = r_fifty.json()["hidden_indices"]
        assert len(hidden) == 2
        assert len(set(hidden)) == 2
        assert correct_idx not in hidden
        assert r_fifty.json()["user"]["inventory"]["fifty"] == fifty_before - 1

        r_skip = client.post(
            "/api/boss/action",
            json={"action": "skip", "boss_id": "dragon", "realm_id": realm_id, "question_id": q_id},
        )
        assert r_skip.status_code == 200
        assert r_skip.json()["user"]["inventory"]["skip"] == skip_before - 1

    def test_boss_defeat_rewards_once_updates_q2_and_practice_reward_on_rematch(self, client, isolated_app):
        repo = isolated_app["repo"]
        q_id, correct_idx, realm_id = self._get_first_question_with_answer(repo)

        # Đặt HP dragon = 150 (1 đòn kết liễu), defeated = 0
        with repo.atomic_transaction() as (conn, cur):
            cur.execute(
                "UPDATE boss_progress SET hp = 150, defeated = 0 WHERE account_id = 'guest' AND boss_id = 'dragon'"
            )

        st_before = repo.get_full_state("guest")
        xp_before = st_before["user"]["total_xp"]
        gold_before = st_before["user"]["gold"]
        dragon = st_before["bosses"]["dragon"]
        big_xp = dragon["reward_xp"]
        big_gold = dragon["reward_gold"]
        assert big_xp > 60 and big_gold > 30

        # Hạ gục lần 1 -> nhận thưởng lớn + hoàn thành q2
        r_kill1 = client.post(
            "/api/boss/action",
            json={
                "action": "attack",
                "boss_id": "dragon",
                "realm_id": realm_id,
                "question_id": q_id,
                "selected_index": correct_idx,
            },
        )
        assert r_kill1.status_code == 200
        assert r_kill1.json()["boss"]["hp"] == 0
        assert r_kill1.json()["user"]["total_xp"] == xp_before + big_xp
        assert r_kill1.json()["user"]["gold"] == gold_before + big_gold

        q2 = next(q for q in repo.get_full_state("guest")["quests"] if q["id"] == "q2")
        assert q2["done"] is True
        assert q2["progress"] == q2["target"]

        # Reset boss và hạ gục lần 2 -> chỉ nhận thưởng luyện tập (+60 XP, +30 Vàng)
        assert client.post("/api/boss/action", json={"action": "reset", "boss_id": "dragon"}).status_code == 200
        with repo.atomic_transaction() as (conn, cur):
            cur.execute(
                "UPDATE boss_progress SET hp = 150 WHERE account_id = 'guest' AND boss_id = 'dragon'"
            )

        st_mid = repo.get_full_state("guest")
        xp_mid = st_mid["user"]["total_xp"]
        gold_mid = st_mid["user"]["gold"]

        r_kill2 = client.post(
            "/api/boss/action",
            json={
                "action": "attack",
                "boss_id": "dragon",
                "realm_id": realm_id,
                "question_id": q_id,
                "selected_index": correct_idx,
            },
        )
        assert r_kill2.status_code == 200
        assert r_kill2.json()["boss"]["hp"] == 0
        assert r_kill2.json()["user"]["total_xp"] == xp_mid + 60
        assert r_kill2.json()["user"]["gold"] == gold_mid + 30

    def test_boss_phase2_pairs_duplicate_block_and_item_protection(self, client, isolated_app):
        repo = isolated_app["repo"]
        hp_before = repo.get_full_state("guest")["bosses"]["dragon"]["hp"]

        # Ghép đúng cặp (0, 0) -> tăng sát thương & lưu phase2_matched
        r_p2 = client.post(
            "/api/boss/action",
            json={"action": "attack", "boss_id": "dragon", "pairs": [{"left_id": 0, "right_id": 0}]},
        )
        assert r_p2.status_code == 200
        body = r_p2.json()
        assert body["correct"] is True
        assert body["damage"] == 70
        assert 0 in body["phase2_matched"]
        assert body["boss"]["hp"] == max(0, hp_before - 70)

        # Gửi lại cặp đã ghép -> bị chặn 400
        r_dup = client.post(
            "/api/boss/action",
            json={"action": "attack", "boss_id": "dragon", "pairs": [{"left_id": 0, "right_id": 0}]},
        )
        assert r_dup.status_code == 400

        # Gửi fifty và skip ở Pha 2 -> bị chặn 400 và KHÔNG mất vật phẩm
        inv_before = repo.get_full_state("guest")["user"]["inventory"]
        fifty_before = inv_before["fifty"]
        skip_before = inv_before["skip"]

        r_p2_fifty = client.post(
            "/api/boss/action",
            json={"action": "fifty", "boss_id": "dragon", "pairs": [{"left_id": 1, "right_id": 1}]},
        )
        assert r_p2_fifty.status_code == 400

        r_p2_skip = client.post(
            "/api/boss/action",
            json={"action": "skip", "boss_id": "dragon"},
        )
        assert r_p2_skip.status_code == 400

        inv_after = repo.get_full_state("guest")["user"]["inventory"]
        assert inv_after["fifty"] == fifty_before
        assert inv_after["skip"] == skip_before


# ============================================================================
# NHÓM 5: ARENA DUEL & RAID (/api/arena/duel, /api/raid/attack, /api/raid/reset)
# ============================================================================


class TestArenaAndRaid:
    def test_arena_block_self_duel_and_duplicate_question_id(self, client, isolated_app):
        repo = isolated_app["repo"]
        questions = repo.get_full_state("guest")["quiz_bank"]
        q1_id = questions[0]["id"]

        # Chặn tự đấu chính mình
        r_self = client.post(
            "/api/arena/duel",
            json={
                "opponent_id": "guest",
                "match_id": "self-duel-match-00001",
                "answers": [{"question_id": q1_id, "selected_index": 0}],
            },
        )
        assert r_self.status_code == 400

        # Chặn gửi trùng question_id trong cùng 1 trận 1v1
        r_dup_q = client.post(
            "/api/arena/duel",
            json={
                "opponent_id": "linh",
                "match_id": "dup-q-match-00000001",
                "answers": [
                    {"question_id": q1_id, "selected_index": 0},
                    {"question_id": q1_id, "selected_index": 1},
                ],
            },
        )
        assert r_dup_q.status_code == 400

    def test_raid_attack_and_reset_authorization(self, isolated_app):
        main = isolated_app["main"]
        repo = isolated_app["repo"]
        st = repo.get_full_state("guest", include_answers=True)
        q0 = st["quiz_bank"][0]
        raid_hp_before = st["raid_boss"]["hp"]
        assert raid_hp_before > 0

        with TestClient(main.app) as guest_client, TestClient(main.app) as admin_client:
            # Tấn công Raid đúng -> giảm HP Titan
            r_atk = guest_client.post(
                "/api/raid/attack",
                json={"question_id": q0["id"], "selected_index": q0["correct"], "teammate_assist": True},
            )
            assert r_atk.status_code == 200
            assert r_atk.json()["correct"] is True
            assert r_atk.json()["raid_boss"]["hp"] < raid_hp_before

            # Người dùng thường (guest) reset Raid khi HP > 0 -> 403
            r_guest_reset = guest_client.post("/api/raid/reset")
            assert r_guest_reset.status_code == 403

            # Admin đăng nhập và reset Raid khi HP > 0 -> 200
            r_login = admin_client.post(
                "/api/login",
                json={"email": "peter@studyboss.vn", "password": "studyboss123"},
            )
            assert r_login.status_code == 200
            r_admin_reset = admin_client.post("/api/raid/reset")
            assert r_admin_reset.status_code == 200
            assert r_admin_reset.json()["ok"] is True


# ============================================================================
# NHÓM 6: TRẠNG THÁI BIÊN 0 GIÁO TRÌNH (EMPTY-STATE RESILIENCE)
# ============================================================================


class TestEmptyStateResilience:
    def test_all_core_pages_return_200_with_zero_realms(self, client, isolated_app):
        repo = isolated_app["repo"]
        realms = repo.get_full_state("guest")["realms"]
        assert len(realms) > 0

        # Xóa toàn bộ giáo trình của tài khoản guest
        for r in realms:
            res_del = client.post("/api/realm/delete", json={"realm_id": r["id"]})
            assert res_del.status_code == 200

        assert repo.get_full_state("guest")["realms"] == []

        routes = [
            "/dashboard",
            "/realm",
            "/quiz",
            "/boss",
            "/flashcard",
            "/map",
            "/gauss",
            "/stats",
            "/weekly-summary",
        ]
        for route in routes:
            resp = client.get(route)
            assert resp.status_code == 200, f"GET {route} trả về {resp.status_code} khi có 0 giáo trình!"


# ============================================================================
# NHÓM 7: KIỂM THỬ NÂNG CẤP PA5 (HYBRID 3-TIER CASCADE + QUALITY GATE + SCHEMA)
# ============================================================================


class TestQuizAIUpgradePA5:
    def test_quality_gate_latex_repair_and_flagging(self):
        from gateways.quiz_quality_gate import (
            audit_quiz_bank,
            check_latex_balanced,
            repair_latex_delimiters,
        )

        assert check_latex_balanced(r"$\frac{1}{2} + x^2$") is True
        assert check_latex_balanced(r"$\frac{1}{2") is False
        repaired = repair_latex_delimiters(r"$\frac{1}{2")
        assert check_latex_balanced(repaired) is True

        sample_bank = [
            {
                "id": 1,
                "question": "Câu 1?",
                "options": ["Đáp án đúng rất dài chi tiết hơn hẳn các đáp án khác để kiểm tra length bias", "A", "B", "Tất cả đều đúng"],
                "correct": 0,
                "explanation": "Ngắn",
            },
            {
                "id": 2,
                "question": r"Đạo hàm của $x^2$?",
                "options": [r"$2x$", r"$x^2$", r"$2$", r"$x$"],
                "correct": 0,
                "explanation": "Áp dụng công thức đạo hàm lũy thừa $(x^n)' = n x^{n-1}$ với $n=2$ ta được $2x$.",
            },
        ]
        cleaned, flagged = audit_quiz_bank(sample_bank, "Đạo hàm của $x^2$ là $2x$.")
        assert len(cleaned) == 2
        assert len(flagged) == 1
        assert "banned_option" in flagged[0]["reasons"]
        assert "short_explanation" in flagged[0]["reasons"]

    def test_gemini_dual_model_3_step_pipeline_and_critique(self, monkeypatch):
        from eval_quiz_quality import SAMPLE_MATH_DOC, _run_mock_dual_model_pipeline, evaluate_quiz_bank

        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash-lite")
        monkeypatch.setenv("GEMINI_MODEL_QUIZ", "gemini-2.5-pro")
        res = _run_mock_dual_model_pipeline("Giai_tich_1_Mau", SAMPLE_MATH_DOC)
        assert "Dual-Model" in res["ai_source"]
        assert "gemini-2.5-pro" in res["ai_source"]
        assert len(res["quiz_bank"]) == 4
        metrics = evaluate_quiz_bank(res["quiz_bank"], SAMPLE_MATH_DOC)
        assert metrics["total_score"] >= 85.0
        assert metrics["latex_score"] == 100.0
        assert metrics["distractor_score"] == 100.0

    def test_ollama_gateway_success_and_fallback_to_nlp_v2(self, monkeypatch):
        from gateways.ollama_gateway import OllamaAIGateway

        monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")

        def mock_ollama_ok(**kwargs):
            return _valid_ai_payload(
                quiz_bank=[
                    {
                        "id": 1,
                        "node_num": 1,
                        "chapter": "CH.1 · ML",
                        "difficulty": 3,
                        "bloom_level": "apply",
                        "question": "Kỹ thuật nào giảm Overfitting hiệu quả?",
                        "options": ["Regularization L2", "Tăng số chiều tùy ý", "Xóa tập kiểm thử", "Bỏ hàm mất mát"],
                        "correct": 0,
                        "explanation": "Regularization L2 thêm phạt trọng số vào hàm mất mát giúp mô hình tổng quát hóa tốt hơn trên tập test.",
                        "source_excerpt": "Overfitting refers to a model memorizing training noise instead of generalizing.",
                    }
                ]
            )

        gw_ok = OllamaAIGateway(chat_caller=mock_ollama_ok)
        res_ok = gw_ok.analyze_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert "Ollama Local LLM (qwen2.5:7b" in res_ok["ai_source"]
        assert res_ok["quiz_bank"][0]["bloom_level"] == "apply"

        def mock_ollama_fail(**kwargs):
            raise RuntimeError("connection refused")

        gw_fail = OllamaAIGateway(chat_caller=mock_ollama_fail)
        res_fb = gw_fail.analyze_document("ML Notes", SAMPLE_ML_TEXT, 2)
        assert res_fb["ai_source"].startswith("AI Nội Bộ NLP v2")
        assert "Ollama Local" in res_fb["ai_warning"]
        assert len(res_fb["quiz_bank"]) == 5

    def test_offline_nlp_v2_headings_bloom_and_eval_rubric(self):
        from eval_quiz_quality import SAMPLE_CS_DOC, SAMPLE_MATH_DOC, evaluate_quiz_bank

        for name, doc in (("Giai_tich_1", SAMPLE_MATH_DOC), ("Machine_Learning", SAMPLE_CS_DOC)):
            res = ai_engine.local_analyze_document(name, doc, 4)
            assert res["ai_source"].startswith("AI Nội Bộ NLP v2")
            node_nums = {q["node_num"] for q in res["quiz_bank"]}
            assert len(node_nums) >= 3
            metrics = evaluate_quiz_bank(res["quiz_bank"], doc)
            assert metrics["latex_score"] == 100.0
            assert metrics["distractor_score"] == 100.0
            assert metrics["grounding_score"] >= 85.0
            assert metrics["explanation_score"] == 100.0
            assert metrics["total_score"] >= 80.0

    def test_sqlite_backward_compatible_migration_and_anticheat_source_excerpt(self, tmp_path):
        import sqlite3

        db_file = tmp_path / "legacy_studyboss.db"
        repo = SqliteDataRepository(str(db_file))
        repo.init_schema(force_reset=True)

        # Kiểm tra anti-cheat: include_answers=False trả difficulty/bloom_level/node_num nhưng ẨN correct, explanation, source_excerpt
        public_state = repo.get_full_state("guest", include_answers=False)
        q_pub = public_state["quiz_bank"][0]
        assert "difficulty" in q_pub and 1 <= q_pub["difficulty"] <= 5
        assert "bloom_level" in q_pub
        assert "node_num" in q_pub
        assert "correct" not in q_pub
        assert "explanation" not in q_pub
        assert "source_excerpt" not in q_pub

        # Mô phỏng bảng questions cũ (thiếu 4 cột mới) và chạy lại init_schema(force_reset=False)
        conn = sqlite3.connect(str(db_file))
        conn.execute("PRAGMA foreign_keys=OFF;")
        conn.execute("ALTER TABLE questions RENAME TO questions_new;")
        conn.execute("""
            CREATE TABLE questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id TEXT NOT NULL,
                realm_id TEXT NOT NULL,
                q_num INTEGER NOT NULL,
                chapter TEXT,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct INTEGER NOT NULL,
                explanation TEXT,
                solved INTEGER DEFAULT 0,
                wrong_attempts INTEGER DEFAULT 0,
                UNIQUE (account_id, realm_id, q_num)
            );
        """)
        conn.execute("""
            INSERT INTO questions (id, account_id, realm_id, q_num, chapter, question, options_json, correct, explanation, solved, wrong_attempts)
            SELECT id, account_id, realm_id, q_num, chapter, question, options_json, correct, explanation, solved, wrong_attempts
            FROM questions_new;
        """)
        conn.execute("DROP TABLE questions_new;")
        conn.commit()
        conn.close()

        # Migration tự động thêm 4 cột mới với DEFAULT mà không mất bản ghi cũ
        repo.init_schema(force_reset=False)
        migrated_state = repo.get_full_state("guest", include_answers=True)
        assert len(migrated_state["quiz_bank"]) > 0
        assert migrated_state["quiz_bank"][0]["difficulty"] == 3
        assert migrated_state["quiz_bank"][0]["bloom_level"] == "understand"
        assert migrated_state["quiz_bank"][0]["node_num"] == 1

    def test_adaptive_and_boss_pages_render_with_new_metadata(self, client):
        r_ad = client.get("/adaptive")
        assert r_ad.status_code == 200
        assert "pickNextAdaptiveIdx" in r_ad.text
        assert "ad-q-diff-pill" in r_ad.text
        assert "ad-next-btn" in r_ad.text

        r_boss = client.get("/boss?boss_id=dragon&realm_id=giai-tich-1")
        assert r_boss.status_code == 200

