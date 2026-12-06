"""
Bộ kiểm thử cho nâng cấp Gia sư AI Gauss:
- Auto-load `.env` (không ghi đè biến đã set sẵn) & đồng bộ AI Provider / UI label
- Lưu toàn văn vào `realm_chunks` theo trang `[Trang X]` và truy xuất RAG > 15.000 ký tự
- Trí nhớ hội thoại 6 tin nhắn gần nhất & mở rộng câu hỏi nối tiếp ('giải thích kĩ hơn', 'cho ví dụ')
- Làm sạch Offline Fallback (tuyệt đối không lộ văn phong giải thích trắc nghiệm 'Các phương án còn lại...')
"""

import json
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from core.env_loader import load_dotenv_file
from gateways.gemini_gateway import GeminiAIGateway, GeminiAPIError
from gateways.local_fallback_gateway import RuleBasedAIGateway
from gateways.ollama_gateway import OllamaAIGateway
from repositories.sqlite_repo import SqliteDataRepository


def _build_long_ai_basics_document() -> str:
    """Tạo tài liệu AI Basics dài > 17.000 ký tự gồm 12 trang [Trang 1]..[Trang 12]."""
    pages: List[str] = []

    pages.append(
        "[Trang 1]\n"
        "Chương 1: Tổng quan Trí tuệ Nhân tạo\n"
        "Trí tuệ nhân tạo được định nghĩa là lĩnh vực khoa học máy tính xây dựng các hệ thống có khả năng suy luận và học hỏi từ dữ liệu.\n"
        "Học máy bao gồm các phương pháp giúp máy tính cải thiện hiệu năng theo kinh nghiệm mà không cần lập trình cứng từng quy tắc.\n"
        + ("Nội dung dẫn nhập về lịch sử phát triển trí tuệ nhân tạo qua các thập kỷ và ứng dụng trong đời sống hiện đại. " * 14)
    )

    filler_topics = [
        ("Học có giám sát", "sử dụng tập dữ liệu đã gắn nhãn để ánh xạ đầu vào tới đầu ra mong muốn trong bài toán phân loại và hồi quy."),
        ("Học không giám sát", "tìm kiếm cấu trúc ẩn và phân cụm dữ liệu chưa gắn nhãn như thuật toán K-Means và phân tích thành phần chính."),
        ("Cây quyết định", "chia không gian đặc trưng theo từng nút điều kiện dựa trên độ giảm entropy hoặc chỉ số Gini."),
        ("Rừng ngẫu nhiên", "kết hợp nhiều cây quyết định huấn luyện trên các tập con dữ liệu khác nhau để giảm phương sai mô hình."),
        ("Mạng nơ-ron nhân tạo", "bao gồm nhiều tầng nơ-ron kết nối với nhau qua trọng số và hàm kích hoạt phi tuyến."),
        ("Lan truyền ngược", "tính toán độ dốc hàm mất mát theo từng trọng số từ tầng ra về tầng vào để cập nhật tham số."),
        ("Mạng tích chập CNN", "chuyên xử lý ảnh số nhờ các bộ lọc tích chập trích xuất đặc trưng không gian cục bộ."),
        ("Mạng hồi tiếp RNN", "lưu giữ trạng thái ẩn theo thời gian để xử lý dữ liệu chuỗi như văn bản và âm thanh."),
        ("Cơ chế chú ý Attention", "gán trọng số động cho từng vị trí trong chuỗi đầu vào nhằm nắm bắt phụ thuộc tầm xa."),
        ("Đánh giá mô hình", "dựa trên các chỉ số như độ chính xác, Precision, Recall và F1-score trên tập kiểm thử độc lập."),
    ]
    for idx, (term, desc) in enumerate(filler_topics, start=2):
        body = (
            f"[Trang {idx}]\n"
            f"Chương {(idx - 1) // 3 + 1}: {term}\n"
            f"{term} được định nghĩa là kỹ thuật {desc}\n"
            + (f"Phân tích mở rộng về nguyên lý vận hành, ưu nhược điểm và phạm vi ứng dụng thực tế của {term} trong hệ thống công nghiệp. " * 12)
        )
        pages.append(body)

    # Trang 12 nằm hoàn toàn sau mốc 15.000 ký tự
    pages.append(
        "[Trang 12]\n"
        "Chương 4: Học tăng cường nâng cao\n"
        "Học tăng cường ngược (Inverse Reinforcement Learning) được định nghĩa là bài toán suy luận hàm phần thưởng tiềm ẩn từ hành vi quan sát của chuyên gia thay vì thiết kế hàm thưởng thủ công.\n"
        "Trong thực tế, học tăng cường ngược giúp xe tự lái học phong cách lái an toàn từ tài xế kinh nghiệm và hỗ trợ robot mô phỏng thao tác tinh vi trong phẫu thuật.\n"
    )

    full_doc = "\n\n".join(pages)
    assert len(full_doc) > 15_000, f"Tài liệu test cần > 15.000 ký tự, hiện tại: {len(full_doc)}"
    return full_doc


def _make_mock_gemini_response(payload_dict: Dict[str, Any]) -> MagicMock:
    envelope = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [{"text": json.dumps(payload_dict, ensure_ascii=False)}]
                },
            }
        ]
    }
    resp = MagicMock()
    resp.read.return_value = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


@pytest.fixture()
def isolated_gauss_env(tmp_path, monkeypatch):
    db_file = tmp_path / "gauss_rag_test.db"
    monkeypatch.setenv("STUDYBOSS_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MODE", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_ENABLED", "0")

    import database
    import main

    repo = SqliteDataRepository(str(db_file))
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "DB_FILE", str(db_file))
    monkeypatch.setattr(database, "default_repo", repo)
    monkeypatch.setattr(main, "default_repo", repo)
    monkeypatch.setattr(main.study_service, "repo", repo)
    monkeypatch.setattr(main.gameplay_service, "repo", repo)
    main.ai_rate_limiter._hits.clear()
    main.auth_rate_limiter._hits.clear()

    with TestClient(main.app) as client:
        yield {"client": client, "repo": repo, "main": main}


class TestGaussRAGAndMemory:
    def test_dotenv_loader_does_not_override_existing_env(self, tmp_path, monkeypatch):
        env_file = tmp_path / ".env"
        env_file.write_text(
            "# Comment line\n"
            "TEST_SB_KEY_NEW=hello_from_dotenv\n"
            "TEST_SB_KEY_QUOTED=\"quoted value # not comment\"\n"
            "export TEST_SB_KEY_EXISTING=from_dotenv_should_not_win\n",
            encoding="utf-8",
        )
        monkeypatch.delenv("TEST_SB_KEY_NEW", raising=False)
        monkeypatch.delenv("TEST_SB_KEY_QUOTED", raising=False)
        monkeypatch.setenv("TEST_SB_KEY_EXISTING", "already_set_in_os")

        count = load_dotenv_file(env_file, override=False)
        assert count == 2
        assert __import__("os").environ["TEST_SB_KEY_NEW"] == "hello_from_dotenv"
        assert __import__("os").environ["TEST_SB_KEY_QUOTED"] == "quoted value # not comment"
        assert __import__("os").environ["TEST_SB_KEY_EXISTING"] == "already_set_in_os"

    def test_rag_retrieves_last_page_beyond_15000_chars(self, isolated_gauss_env):
        client = isolated_gauss_env["client"]
        repo = isolated_gauss_env["repo"]
        long_doc = _build_long_ai_basics_document()

        r_up = client.post(
            "/api/upload-pdf",
            files={"file": ("AI_Basics_Long.txt", long_doc.encode("utf-8"), "text/plain")},
        )
        assert r_up.status_code == 200
        realm_id = r_up.json()["realm"]["id"]

        # Xác nhận bảng realm_chunks đã lưu đầy đủ tới Trang 12 (vượt mốc 15.000 ký tự)
        ctx = repo.get_realm_tutor_context("guest", realm_id)
        pages_stored = {int(c["page_num"]) for c in ctx["chunks"]}
        assert 12 in pages_stored
        assert len(ctx["chunks"]) >= 12

        # Hỏi khái niệm duy nhất nằm ở Trang 12 (Offline RAG)
        r_ask = client.post(
            "/api/gauss/ask",
            json={"question": "Học tăng cường ngược là gì?", "realm_id": realm_id},
        )
        assert r_ask.status_code == 200
        reply = r_ask.json()["reply"]
        assert reply["rewardable"] is True
        assert "[Trang 12]" in reply["text"]
        assert "hàm phần thưởng tiềm ẩn" in reply["text"].lower() or "inverse reinforcement learning" in reply["text"].lower()
        # Môn lý thuyết AI Basics không được tự bịa công thức toán học
        assert reply["formula"] == []
        # Không báo lỗi sai 'Chưa cấu hình Gemini'
        assert "Chưa cấu hình Gemini" not in reply.get("ai_warning", "")
        assert reply.get("ai_source") == "Gia sư Nội Bộ (Offline RAG)"

    def test_followup_question_keeps_previous_topic_offline_and_online(self, isolated_gauss_env, monkeypatch):
        client = isolated_gauss_env["client"]
        long_doc = _build_long_ai_basics_document()

        r_up = client.post(
            "/api/upload-pdf",
            files={"file": ("AI_Basics_Followup.txt", long_doc.encode("utf-8"), "text/plain")},
        )
        assert r_up.status_code == 200
        realm_id = r_up.json()["realm"]["id"]

        # Lượt 1: hỏi khái niệm ở Trang 12
        r1 = client.post(
            "/api/gauss/ask",
            json={"question": "Giải thích về Học tăng cường ngược?", "realm_id": realm_id},
        )
        assert r1.status_code == 200
        assert r1.json()["reply"]["rewardable"] is True

        # Lượt 2 (Offline): hỏi nối tiếp ngắn 'giải thích kĩ hơn'
        r2 = client.post(
            "/api/gauss/ask",
            json={"question": "giải thích kĩ hơn", "realm_id": realm_id},
        )
        assert r2.status_code == 200
        reply2 = r2.json()["reply"]
        assert reply2["rewardable"] is True
        assert "chưa tìm thấy" not in reply2["text"].lower()
        assert "chưa có đủ dữ liệu" not in reply2["text"].lower()
        assert "[Trang 12]" in reply2["text"]
        assert "học tăng cường ngược" in reply2["text"].lower() or "inverse reinforcement" in reply2["text"].lower()

        # Lượt 3 (Online Gemini mock): kiểm tra truyền lịch sử hội thoại (<= 6 tin nhắn) và RAG Trang 12 vào payload
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFAKE_TEST_KEY")
        captured_payloads: List[Dict[str, Any]] = []

        def fake_urlopen(req, timeout=35.0):
            captured_payloads.append(json.loads(req.data.decode("utf-8")))
            return _make_mock_gemini_response({
                "text": "**Giải thích dễ hiểu**: Học tăng cường ngược suy ra mục tiêu từ hành vi chuyên gia. **Ví dụ thực tế**: Xe tự lái. **Trích dẫn**: [Trang 12].",
                "formula": [],
            })

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            r3 = client.post(
                "/api/gauss/ask",
                json={"question": "cho ví dụ", "realm_id": realm_id},
            )

        assert r3.status_code == 200
        reply3 = r3.json()["reply"]
        assert reply3["ai_warning"] == ""
        assert reply3["ai_source"].startswith("Gemini AI (")
        assert len(captured_payloads) == 1
        sent_contents = captured_payloads[0]["contents"]
        # Phải có lịch sử hội thoại nhiều lượt trước lượt hiện tại
        assert len(sent_contents) >= 3
        last_user_prompt = sent_contents[-1]["parts"][0]["text"]
        assert "[Trang 12]" in last_user_prompt
        assert "Học tăng cường ngược" in last_user_prompt

    def test_offline_chat_never_leaks_quiz_explanation_boilerplate(self, isolated_gauss_env):
        client = isolated_gauss_env["client"]
        repo = isolated_gauss_env["repo"]
        long_doc = _build_long_ai_basics_document()

        r_up = client.post(
            "/api/upload-pdf",
            files={"file": ("AI_Basics_CleanChat.txt", long_doc.encode("utf-8"), "text/plain")},
        )
        assert r_up.status_code == 200
        realm_id = r_up.json()["realm"]["id"]

        # Xác nhận quiz_bank thực sự có câu giải thích chứa 'Các phương án còn lại'
        ctx = repo.get_realm_tutor_context("guest", realm_id)
        assert any("Các phương án còn lại" in (q.get("explanation") or "") for q in ctx["quiz_bank"])

        # Hỏi Gauss về khái niệm có trong quiz_bank -> chat KHÔNG được lộ văn phong trắc nghiệm
        r_ask = client.post(
            "/api/gauss/ask",
            json={"question": "Rừng ngẫu nhiên là gì?", "realm_id": realm_id},
        )
        assert r_ask.status_code == 200
        reply_text = r_ask.json()["reply"]["text"]
        assert r_ask.json()["reply"]["rewardable"] is True
        assert "Các phương án còn lại" not in reply_text
        assert "phương án nhiễu" not in reply_text.lower()
        assert "đáp án nhiễu" not in reply_text.lower()
        assert "[Trang " in reply_text

    def test_provider_sync_and_ui_badge_status(self, isolated_gauss_env, monkeypatch):
        client = isolated_gauss_env["client"]

        # 1. Offline -> UI hiển thị Gia sư Nội Bộ (Offline RAG)
        page_off = client.get("/gauss")
        assert page_off.status_code == 200
        assert 'id="gauss-provider-badge"' in page_off.text
        assert "Gia sư Nội Bộ (Offline RAG)" in page_off.text

        # 2. Gemini bật -> UI hiển thị đúng model Gemini
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFAKE_TEST_KEY")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")
        page_gem = client.get("/gauss")
        assert page_gem.status_code == 200
        assert "Gemini AI (gemini-2.5-flash)" in page_gem.text

        # 3. Gemini lỗi -> Cascade sang Ollama thành công: giữ nguyên ai_source của Ollama, không báo 'Gia sư Nội Bộ'
        monkeypatch.setenv("OLLAMA_ENABLED", "1")
        monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")

        def fail_gemini(**kwargs):
            raise GeminiAPIError("Quota exceeded", status_code=429)

        def ok_ollama(**kwargs):
            assert isinstance(kwargs.get("history"), list)
            return {"text": "Ollama giải thích trực tiếp từ [Trang 1].", "formula": []}

        ollama_gw = OllamaAIGateway(fallback_gateway=RuleBasedAIGateway(), chat_caller=ok_ollama)
        gemini_gw = GeminiAIGateway(fallback_gateway=ollama_gw, json_caller=fail_gemini)

        res = gemini_gw.ask_tutor(
            "Học máy là gì?",
            "AI Basics",
            "Tóm tắt AI Basics",
            "Học viên",
            realm_context={
                "chunks": [{"page_num": 1, "chunk_index": 0, "content": "Học máy là nhánh của AI."}],
                "chat_history": [{"role": "user", "text": "Chào Gauss"}],
            },
        )
        assert res["ai_source"] == "Ollama Local (qwen2.5:7b)"
        assert "Ollama Local (qwen2.5:7b)" in res["ai_warning"]
        assert "Gia sư Nội Bộ" not in res["ai_warning"]
