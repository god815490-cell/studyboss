"""Kiểm thử chuẩn hóa OOP LLMGateway(ABC), 3 provider độc lập, Pipeline 2 bước Bloom,
RAG/Memory Gauss và check_ai_connection.py (100% offline/mock, không gọi mạng thật).
"""

from abc import ABC
import io
import json
from pathlib import Path
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

import ai_engine
import check_ai_connection
import dependencies
from core.ai_config import provider_log_line, resolve_ai_provider
from gateways import (
    GeminiGateway,
    LLMGateway,
    OllamaGateway,
    OpenAICompatibleGateway,
    RuleBasedAIGateway,
    UnifiedLLMGateway,
)
from gateways.quiz_quality_gate import BANNED_OPTION_RE, audit_quiz_bank, check_latex_balanced
from gateways.schemas import CONCEPT_EXTRACTION_SCHEMA, QUIZ_GENERATION_V2_SCHEMA, RPG_FLASHCARD_SCHEMA

ROOT_DIR = Path(__file__).resolve().parent.parent


def _mock_openai_http_response(payload_dict: dict) -> MagicMock:
    envelope = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"content": json.dumps(payload_dict, ensure_ascii=False)},
            }
        ]
    }
    resp = MagicMock()
    resp.read.return_value = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestLLMGatewayOOPAndEnv:
    def test_llm_gateway_abc_and_three_independent_implementations(self):
        assert issubclass(LLMGateway, ABC)
        assert issubclass(GeminiGateway, LLMGateway)
        assert issubclass(OpenAICompatibleGateway, LLMGateway)
        assert issubclass(OllamaGateway, LLMGateway)
        assert issubclass(UnifiedLLMGateway, LLMGateway)
        assert issubclass(RuleBasedAIGateway, LLMGateway)

        # Cả Tạo Quiz/Phân tích PDF (StudyService) lẫn Gia sư Gauss (TutorService) dùng CHUNG 1 LLMGateway
        assert dependencies.study_service.ai_gateway is dependencies.tutor_service.ai_gateway
        assert isinstance(dependencies.study_service.ai_gateway, UnifiedLLMGateway)
        assert isinstance(dependencies.study_service.ai_gateway, LLMGateway)

    def test_gitignore_and_env_example_hygiene(self):
        gitignore_text = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
        lines = [ln.strip() for ln in gitignore_text.splitlines()]
        assert ".env" in lines
        assert "!.env.example" in lines

        env_example = (ROOT_DIR / ".env.example").read_text(encoding="utf-8")
        for key in ("AI_PROVIDER=", "GEMINI_API_KEY=", "GEMINI_MODEL=gemini-3.8-flash", "LLM_API_KEY=", "LLM_BASE_URL=", "LLM_MODEL=", "OLLAMA_BASE_URL=", "OLLAMA_MODEL="):
            assert key in env_example
        for ln in env_example.splitlines():
            if ln.strip().startswith("GEMINI_API_KEY="):
                assert ln.strip() == "GEMINI_API_KEY="

    def test_provider_log_line_active_and_offline_formats(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AQ.fake_unit_test_auth_key_000")
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
        monkeypatch.delenv("GEMINI_MODEL_FAST", raising=False)
        info_gem = resolve_ai_provider()
        assert info_gem["model"] == "gemini-4-hydrogen"
        assert provider_log_line(info_gem) == "[AI] Active Provider: gemini | Model: gemini-4-hydrogen"

        monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_KEY", "gsk_fake_key")
        monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
        monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")
        info_online = resolve_ai_provider()
        line_online = provider_log_line(info_online)
        assert line_online.startswith("[AI] Active Provider:")
        assert "Groq" in line_online
        assert "| Model: llama-3.3-70b-versatile" in line_online

        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        info_off = resolve_ai_provider()
        line_off = provider_log_line(info_off)
        assert "[AI] Active Provider: Offline Fallback" in line_off
        assert "GEMINI_API_KEY" in line_off

    def test_aq_prefix_gemini_key_calls_native_endpoint_with_single_header(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AQ.unit_test_opaque_auth_key_123456")
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
        monkeypatch.delenv("GEMINI_MODEL_FAST", raising=False)

        captured_reqs = []

        def fake_gemini_urlopen(req, timeout=35.0):
            captured_reqs.append(req)
            envelope = {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps({"text": "Phản hồi từ Gemini 3.8 Flash", "formula": []}, ensure_ascii=False)}]},
                    }
                ]
            }
            resp = MagicMock()
            resp.read.return_value = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
            resp.__enter__.return_value = resp
            resp.__exit__.return_value = False
            return resp

        with patch("urllib.request.urlopen", side_effect=fake_gemini_urlopen):
            reply = ai_engine.ask_gauss_tutor("Giải thích đạo hàm?", "Giải tích 1", "Tóm tắt", "Học viên")

        assert len(captured_reqs) == 1
        req = captured_reqs[0]
        assert req.full_url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"
        assert "aiplatform.googleapis.com" not in req.full_url
        assert "key=" not in req.full_url
        headers_ci = {k.lower(): v for k, v in req.header_items()}
        assert headers_ci.get("x-goog-api-key") == "AQ.unit_test_opaque_auth_key_123456"
        assert "authorization" not in headers_ci
        assert reply["ai_source"] == "Gemini AI (gemini-4-hydrogen)"


class TestOpenAICompatibleTwoStepAndGauss:
    def test_openai_compatible_two_step_quiz_pipeline_and_latex_hygiene(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_KEY", "sk-test-openai-compat")
        monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
        monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")
        monkeypatch.setenv("GEMINI_SELF_CRITIQUE", "0")

        sample_doc = (
            "[Trang 1]\n"
            "Chương 1: Đạo hàm cơ bản.\n"
            "Quy tắc chuỗi cho hàm hợp y = f(g(x)) là đạo hàm lớp ngoài nhân đạo hàm lớp trong.\n"
            "[Trang 2]\n"
            "Chương 2: Tích phân từng phần.\n"
            "Công thức tích phân từng phần áp dụng thứ tự ưu tiên Nhất Lô Nhì Đa Tam Lượng Tứ Mũ.\n"
        )

        called_schemas = []

        def fake_urlopen(req, timeout=35.0):
            assert req.get_header("Authorization") == "Bearer sk-test-openai-compat"
            payload = json.loads(req.data.decode("utf-8"))
            sys_msg = payload["messages"][0]["content"]
            if '"chapters"' in sys_msg:
                called_schemas.append("step1_concepts")
                return _mock_openai_http_response({
                    "chapters": [
                        {
                            "node_num": 1,
                            "chapter_title": "Đạo hàm cơ bản",
                            "concepts": [{
                                "name": "Quy tắc chuỗi",
                                "category": "formula",
                                "importance": 5,
                                "common_misconception": "Quên nhân đạo hàm lớp trong",
                                "source_excerpt": "[Trang 1] Quy tắc chuỗi cho hàm hợp y = f(g(x)).",
                            }],
                        }
                    ]
                })
            if '"flashcards"' in sys_msg:
                called_schemas.append("step2_rpg")
                return _mock_openai_http_response({
                    "symbol": r"$\int$",
                    "summary": "Tóm tắt Giải tích chuẩn Bloom.",
                    "boss": {
                        "name": "Rồng Giải Tích",
                        "svg_type": "dragon",
                        "weakness": "Quy tắc chuỗi",
                        "quote": "Hãy giải đạo hàm hợp!",
                        "hp": 900, "max_hp": 900, "reward_xp": 300, "reward_gold": 150,
                    },
                    "nodes": [
                        {"num": i, "name": f"Chương {i}", "area": f"ẢI {i}", "boss_id": "dragon", "boss_name": f"Boss {i}",
                         "status": "current" if i == 1 else "locked", "quiz_count": 3, "fc_count": 2, "accuracy": 0, "quote": f"Mục tiêu {i}"}
                        for i in range(1, 5)
                    ],
                    "flashcards": [
                        {"id": 1, "tag": "CH.1", "front": "Quy tắc chuỗi", "prompt": "Công thức?", "back": r"$(f(g(x)))' = f'(g(x))\cdot g'(x)$"}
                    ],
                })
            called_schemas.append("step2_quiz")
            return _mock_openai_http_response({
                "quiz_bank": [
                    {
                        "id": 1,
                        "node_num": 1,
                        "chapter": "CH.1 · ĐẠO HÀM",
                        "difficulty": 3,
                        "bloom_level": "apply",
                        # Cố tình chèn lỗi \x0c (\frac), \x09 (\to) và lẻ dấu $ để kiểm tra làm sạch LaTeX
                        "question": "Áp dụng quy tắc chuỗi, đạo hàm của $y = \x0crac{1}{x^2+1}$ khi $x \x09o 1 là gì?",
                        "options": [
                            r"$-\frac{2x}{(x^2+1)^2}$",
                            r"$+\frac{2x}{(x^2+1)^2}$",
                            r"$-\frac{1}{(x^2+1)^2}$",
                            r"$-\frac{2x}{x^2+1}$",
                        ],
                        "correct": 0,
                        "explanation": "Áp dụng quy tắc chuỗi với lớp ngoài $1/u$ và lớp trong $u=x^2+1$, ta thu được $-2x/(x^2+1)^2$; tránh nhầm dấu hoặc quên nhân $2x$.",
                        "source_excerpt": "Quy tắc chuỗi cho hàm hợp y = f(g(x)) là đạo hàm lớp ngoài nhân đạo hàm lớp trong.",
                    },
                    {
                        "id": 2,
                        "node_num": 2,
                        "chapter": "CH.2 · TÍCH PHÂN",
                        "difficulty": 5,
                        "bloom_level": "analyze_trap",
                        "question": "Khi tính tích phân từng phần cho hàm có logarit và đa thức, thứ tự ưu tiên chọn $u$ là gì?",
                        "options": [
                            "Ưu tiên chọn logarit trước rồi mới đến đa thức",
                            "Ưu tiên chọn đa thức trước rồi mới đến logarit",
                            "Ưu tiên chọn hàm mũ trước rồi mới đến lượng giác",
                            "Ưu tiên chọn lượng giác trước rồi mới đến logarit",
                        ],
                        "correct": 0,
                        "explanation": "Theo khẩu quyết Nhất Lô Nhì Đa Tam Lượng Tứ Mũ trong giáo trình, luôn đặt logarit làm $u$ trước đa thức để đạo hàm đơn giản hóa tích phân.",
                        "source_excerpt": "Công thức tích phân từng phần áp dụng thứ tự ưu tiên Nhất Lô Nhì Đa Tam Lượng Tứ Mũ.",
                    },
                ]
            })

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = ai_engine.analyze_uploaded_document("Giai_tich_Groq", sample_doc, 2)

        assert "step1_concepts" in called_schemas
        assert "step2_quiz" in called_schemas
        assert "step2_rpg" in called_schemas
        assert "Groq" in res["ai_source"]
        assert len(res["quiz_bank"]) == 2

        for q in res["quiz_bank"]:
            assert 1 <= q["difficulty"] <= 5
            assert q["confidence_band"] in ("high", "medium", "low")
            assert "[Trang " in q["source_excerpt"]
            assert "\x0c" not in q["question"]
            assert "\x09" not in q["question"]
            assert check_latex_balanced(q["question"])

    def test_openai_compatible_gauss_tutor_with_6_turn_memory_and_followup(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_KEY", "sk-test-openai-compat")
        monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
        monkeypatch.setenv("LLM_MODEL", "deepseek-chat")

        captured = []

        def fake_urlopen(req, timeout=35.0):
            captured.append(json.loads(req.data.decode("utf-8")))
            return _mock_openai_http_response({
                "text": "1. **Giải thích dễ hiểu**: Attention gán trọng số động.\n2. **Ví dụ thực tế**: Dịch máy.\n3. **Trích dẫn**: [Trang 8].",
                "formula": [],
            })

        history = [
            {"role": "user", "text": f"Câu hỏi cũ {i}"} if i % 2 == 0 else {"role": "assistant", "text": f"Trả lời cũ {i}"}
            for i in range(6)
        ] + [
            {"role": "user", "text": "Cơ chế Attention hoạt động ra sao?"},
            {"role": "assistant", "text": "Attention giúp mô hình tập trung vào các từ quan trọng ở [Trang 8]."},
        ]

        realm_ctx = {
            "chunks": [
                {"page_num": 1, "chunk_index": 0, "content": "Giới thiệu chung về lịch sử máy tính."},
                {"page_num": 8, "chunk_index": 1, "content": "Cơ chế Attention tính trọng số tương quan giữa Query và Key để tổng hợp thông tin theo ngữ cảnh dài."},
            ],
            "chat_history": history,
        }

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            reply = ai_engine.ask_gauss_tutor(
                "nói rõ hơn",
                "NLP Hiện Đại",
                "Tóm tắt NLP",
                "Minh",
                realm_context=realm_ctx,
            )

        assert reply["ai_source"] == "DeepSeek (deepseek-chat)"
        assert reply["rewardable"] is True
        assert len(captured) == 1
        sent_messages = captured[0]["messages"]
        # 1 system + tối đa 6 lịch sử gần nhất + 1 user hiện tại = 8
        assert len(sent_messages) == 8
        final_user_msg = sent_messages[-1]["content"]
        assert "[Trang 8]" in final_user_msg
        assert "Attention" in final_user_msg

    def test_quality_gate_forbids_all_true_and_all_false_options(self):
        assert BANNED_OPTION_RE.search("Tất cả đều đúng") is not None
        assert BANNED_OPTION_RE.search("Tất cả đều sai") is not None
        assert BANNED_OPTION_RE.search("Không có phương án nào đúng") is not None

        cleaned, flagged = audit_quiz_bank(
            [
                {
                    "id": 1,
                    "question": "Khái niệm $\x0crac{a}{b} là gì?",
                    "options": ["Phương án một hợp lý", "Phương án hai hợp lý", "Phương án ba hợp lý", "Tất cả đều sai"],
                    "correct": 0,
                    "explanation": "Giải thích chi tiết đủ dài trên sáu mươi ký tự để kiểm tra luật cấm đáp án Tất cả đều sai.",
                    "source_excerpt": "Đoạn gốc từ trang hai.",
                }
            ],
            source_doc="[Trang 2]\nĐoạn gốc từ trang hai về khái niệm cơ bản.",
        )
        assert len(flagged) == 1
        assert "banned_option" in flagged[0]["reasons"]
        assert "\x0c" not in cleaned[0]["question"]
        assert check_latex_balanced(cleaned[0]["question"])
        assert "[Trang 2]" in cleaned[0]["source_excerpt"]


class TestCheckAIConnectionScript:
    def test_check_connection_offline_returns_2(self, monkeypatch, capsys):
        monkeypatch.setenv("AI_PROVIDER", "auto")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.setenv("OLLAMA_ENABLED", "0")

        rc = check_ai_connection.main()
        out = capsys.readouterr().out
        assert rc == 2
        assert "[AI] Active Provider: Offline Fallback" in out

    def test_check_connection_online_mock_success_and_http_error(self, monkeypatch, capsys):
        monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_KEY", "sk-live-secret-never-print")
        monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
        monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")

        with patch("urllib.request.urlopen", return_value=_mock_openai_http_response({"text": "RAG là kỹ thuật kết hợp truy xuất tài liệu và sinh ngôn ngữ."})):
            rc_ok = check_ai_connection.main()
        out_ok = capsys.readouterr().out
        assert rc_ok == 0
        assert "THÀNH CÔNG" in out_ok
        assert "RAG là kỹ thuật" in out_ok
        assert "sk-live-secret-never-print" not in out_ok

        http_401 = urllib.error.HTTPError(
            url="https://api.groq.com/openai/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=io.BytesIO(b'{"error":"invalid api key"}'),
        )
        with patch("urllib.request.urlopen", side_effect=http_401):
            rc_err = check_ai_connection.main()
        out_err = capsys.readouterr().out
        assert rc_err == 1
        assert "[HTTP 401]" in out_err
        assert "sk-live-secret-never-print" not in out_err
