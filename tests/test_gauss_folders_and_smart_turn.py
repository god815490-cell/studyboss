"""Bộ kiểm thử cho Split AI Studio có Thư mục Chủ đề (Folder -> Conversations) & Smart Intent Routing:
1. CRUD `gauss_topics` & `gauss_conversations`, chuyển bài sang thư mục khác, xóa thư mục an toàn (không lỗi FK).
2. Bảo mật chống IDOR tuyệt đối giữa 2 tài khoản (`peter` vs `guest`).
3. `/api/gauss/smart-turn` xử lý chuẩn cả 3 nhánh: `new_problem` (kèm tự tạo/khớp thư mục), `add_example`, `explain_followup`
   (cả Offline Fallback lẫn Online Gemini mock 1 lượt gọi).
4. `/api/gauss/verify-solution` với `conversation_id` lưu kết quả kiểm chứng vào `state_json`.
"""

import json
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from repositories.sqlite_repo import SqliteDataRepository


def _mock_gemini_json(payload_dict: Dict[str, Any]) -> MagicMock:
    envelope = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(payload_dict, ensure_ascii=False)}]},
            }
        ]
    }
    resp = MagicMock()
    resp.read.return_value = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


@pytest.fixture()
def studio_env(tmp_path, monkeypatch):
    db_file = tmp_path / "gauss_folders_test.db"
    monkeypatch.setenv("STUDYBOSS_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MODE", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_ENABLED", "0")

    import database
    import main

    repo = SqliteDataRepository(str(db_file))
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "DB_FILE", str(db_file))
    monkeypatch.setattr(database, "default_repo", repo)
    monkeypatch.setattr(main, "default_repo", repo)
    monkeypatch.setattr(main.study_service, "repo", repo)
    monkeypatch.setattr(main.tutor_service, "repo", repo)
    monkeypatch.setattr(main.gameplay_service, "repo", repo)
    main.ai_rate_limiter.reset()
    main.auth_rate_limiter.reset()

    with TestClient(main.app) as client_guest, TestClient(main.app) as client_peter:
        r_login = client_peter.post(
            "/api/login",
            json={"email": "peter@studyboss.vn", "password": "studyboss123"},
        )
        assert r_login.status_code == 200 and r_login.json()["ok"] is True
        yield {
            "guest": client_guest,
            "peter": client_peter,
            "repo": repo,
            "main": main,
        }


class TestGaussFoldersAndConversationsCRUD:
    def test_topic_and_conversation_crud_move_and_safe_delete(self, studio_env):
        client: TestClient = studio_env["guest"]

        # 1. Tạo 2 thư mục chủ đề với màu gốm chuẩn
        r_t1 = client.post("/api/gauss/topics", json={"name": "Đạo hàm", "accent_color": "#D95D39"})
        r_t2 = client.post("/api/gauss/topics", json={"name": "Tích phân", "accent_color": "#2EAE7D"})
        assert r_t1.status_code == 200 and r_t2.status_code == 200
        t1 = r_t1.json()["topic"]
        t2 = r_t2.json()["topic"]
        assert t1["name"] == "Đạo hàm" and t1["accent_color"] == "#D95D39"
        assert t2["name"] == "Tích phân" and t2["accent_color"] == "#2EAE7D"

        # 2. Đổi tên và đổi màu thư mục t1
        r_patch_t1 = client.patch(
            f"/api/gauss/topics/{t1['id']}",
            json={"name": "Đạo hàm nâng cao", "accent_color": "#3B6EF6"},
        )
        assert r_patch_t1.status_code == 200
        assert r_patch_t1.json()["topic"]["name"] == "Đạo hàm nâng cao"
        assert r_patch_t1.json()["topic"]["accent_color"] == "#3B6EF6"

        # 3. Tạo bài toán bên trong thư mục t1 qua /api/gauss/smart-turn
        r_turn = client.post(
            "/api/gauss/smart-turn",
            json={
                "message": "Tính đạo hàm của hàm số y = cos(3x)",
                "topic_id": t1["id"],
                "realm_id": "giai-tich-1",
            },
        )
        assert r_turn.status_code == 200
        conv = r_turn.json()["conversation"]
        assert conv["topic_id"] == t1["id"]
        assert len(conv["state"]["steps"]) >= 2

        # 4. Đọc lại chi tiết bài toán từ DB
        r_get = client.get(f"/api/gauss/conversations/{conv['id']}")
        assert r_get.status_code == 200
        assert r_get.json()["conversation"]["id"] == conv["id"]
        assert r_get.json()["conversation"]["state"]["final_answer"]

        # 5. Đổi tiêu đề và chuyển bài toán từ t1 -> t2
        r_move = client.patch(
            f"/api/gauss/conversations/{conv['id']}",
            json={"title": "Ôn tập cos(3x)", "topic_id": t2["id"]},
        )
        assert r_move.status_code == 200
        moved = r_move.json()["conversation"]
        assert moved["title"] == "Ôn tập cos(3x)"
        assert moved["topic_id"] == t2["id"]

        # Xác nhận GET /api/gauss/topics phản ánh đúng số lượng bài
        topics_list = client.get("/api/gauss/topics").json()["topics"]
        by_id = {t["id"]: t for t in topics_list}
        assert by_id[t1["id"]]["conversation_count"] == 0
        assert by_id[t2["id"]]["conversation_count"] == 1
        assert by_id[t2["id"]]["conversations"][0]["title"] == "Ôn tập cos(3x)"

        # 6. Xóa thư mục t2 (mặc định delete_conversations=false) -> KHÔNG lỗi FK, bài tự chuyển về 'Chưa phân loại'
        r_del_t2 = client.delete(f"/api/gauss/topics/{t2['id']}")
        assert r_del_t2.status_code == 200
        del_info = r_del_t2.json()
        assert del_info["moved_count"] == 1
        assert del_info["moved_to_topic_id"]
        r_conv_after = client.get(f"/api/gauss/conversations/{conv['id']}")
        assert r_conv_after.status_code == 200
        assert r_conv_after.json()["conversation"]["topic_id"] == del_info["moved_to_topic_id"]
        assert r_conv_after.json()["conversation"]["topic_name"] == "Chưa phân loại"

        # 7. Xóa bài toán & xác nhận biến mất
        r_del_conv = client.delete(f"/api/gauss/conversations/{conv['id']}")
        assert r_del_conv.status_code == 200
        assert client.get(f"/api/gauss/conversations/{conv['id']}").status_code == 404

    def test_idor_isolation_between_accounts(self, studio_env):
        peter: TestClient = studio_env["peter"]
        guest: TestClient = studio_env["guest"]

        # Peter tạo thư mục riêng & bài toán riêng
        p_topic = peter.post("/api/gauss/topics", json={"name": "Bí mật Giải tích Peter"}).json()["topic"]
        p_conv = peter.post(
            "/api/gauss/smart-turn",
            json={"message": "Tính đạo hàm của hàm số y = cos(3x)", "topic_id": p_topic["id"]},
        ).json()["conversation"]

        # Guest tạo thư mục của mình để thử tấn công chuyển chéo
        g_conv = guest.post(
            "/api/gauss/smart-turn",
            json={"message": "Giải phương trình x^2 - 5x + 6 = 0"},
        ).json()["conversation"]

        # Guest KHÔNG thấy thư mục của Peter
        guest_topic_ids = {t["id"] for t in guest.get("/api/gauss/topics").json()["topics"]}
        assert p_topic["id"] not in guest_topic_ids

        # Guest bị chặn (404) trên mọi thao tác đọc/sửa/xóa/hỏi tiếp/kiểm chứng tài nguyên của Peter
        assert guest.patch(f"/api/gauss/topics/{p_topic['id']}", json={"name": "Hacked"}).status_code == 404
        assert guest.delete(f"/api/gauss/topics/{p_topic['id']}").status_code == 404
        assert guest.get(f"/api/gauss/conversations/{p_conv['id']}").status_code == 404
        assert guest.patch(f"/api/gauss/conversations/{p_conv['id']}", json={"title": "Hacked"}).status_code == 404
        assert guest.delete(f"/api/gauss/conversations/{p_conv['id']}").status_code == 404
        # Guest không thể chuyển bài của mình vào thư mục của Peter
        assert guest.patch(f"/api/gauss/conversations/{g_conv['id']}", json={"topic_id": p_topic["id"]}).status_code == 404
        # Guest không thể smart-turn vào conversation/topic của Peter
        assert guest.post(
            "/api/gauss/smart-turn",
            json={"message": "cho thêm ví dụ", "conversation_id": p_conv["id"]},
        ).status_code == 404
        assert guest.post(
            "/api/gauss/smart-turn",
            json={"message": "Giải phương trình x^2 - 4x + 3 = 0", "topic_id": p_topic["id"]},
        ).status_code == 404
        # Guest không thể verify conversation của Peter
        assert guest.post("/api/gauss/verify-solution", json={"conversation_id": p_conv["id"]}).status_code == 404

        # Tài nguyên của Peter vẫn nguyên vẹn 100%
        p_check = peter.get(f"/api/gauss/conversations/{p_conv['id']}")
        assert p_check.status_code == 200
        assert p_check.json()["conversation"]["topic_name"] == "Bí mật Giải tích Peter"


class TestSmartTurnThreeBranchesAndVerify:
    def test_smart_turn_offline_all_three_branches_and_persisted_verify(self, studio_env):
        client: TestClient = studio_env["guest"]

        # 1. Nhánh `new_problem` (chưa có conversation_id & chưa chọn topic_id) -> tự tạo thư mục & bài toán
        r1 = client.post(
            "/api/gauss/smart-turn",
            json={"message": "Tính đạo hàm của hàm số y = cos(3x)", "realm_id": "giai-tich-1"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["ok"] is True
        assert d1["intent"] == "new_problem"
        conv1 = d1["conversation"]
        assert conv1["id"].startswith("conv_")
        assert conv1["topic_id"].startswith("top_")
        assert len(conv1["title"]) <= 60
        assert len(conv1["state"]["steps"]) >= 2
        assert conv1["state"]["examples"] == []
        assert conv1["state"]["followups"] == []

        # 2. Nhánh `add_example` -> nối vào state.examples của cùng conversation_id
        r2 = client.post(
            "/api/gauss/smart-turn",
            json={
                "message": "Cho thêm ví dụ minh họa tương tự đi",
                "conversation_id": conv1["id"],
                "realm_id": "giai-tich-1",
            },
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["intent"] == "add_example"
        assert d2["conversation"]["id"] == conv1["id"]
        assert len(d2["conversation"]["state"]["examples"]) == 1
        assert len(d2["conversation"]["state"]["examples"][0]["steps"]) >= 2
        assert d2["conversation"]["state"]["followups"] == []

        # 3. Nhánh `explain_followup` -> nối vào state.followups (không chạm mảng examples)
        r3 = client.post(
            "/api/gauss/smart-turn",
            json={
                "message": "Mình chưa hiểu Bước 2, tại sao đạo hàm cos lại có dấu trừ?",
                "conversation_id": conv1["id"],
                "realm_id": "giai-tich-1",
            },
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["intent"] == "explain_followup"
        assert d3["conversation"]["id"] == conv1["id"]
        assert len(d3["conversation"]["state"]["examples"]) == 1
        assert len(d3["conversation"]["state"]["followups"]) == 1
        assert d3["conversation"]["state"]["followups"][0]["related_step_no"] == 2

        # 4. Nút `+ Bài mới` (`force_new_problem=True`) dù đang gửi kèm `conversation_id` -> tạo bài mới & tự khớp thư mục cùng chủ đề
        r4 = client.post(
            "/api/gauss/smart-turn",
            json={
                "message": "Tính đạo hàm của hàm số y = sin(x^2 + 1)",
                "conversation_id": conv1["id"],
                "force_new_problem": True,
                "realm_id": "giai-tich-1",
            },
        )
        assert r4.status_code == 200
        d4 = r4.json()
        assert d4["intent"] == "new_problem"
        assert d4["conversation"]["id"] != conv1["id"]
        # Cùng nhóm chủ đề đạo hàm nên tự gom vào đúng thư mục vừa tạo trước đó!
        assert d4["conversation"]["topic_id"] == conv1["topic_id"]

        # 5. Kiểm chứng độc lập theo `conversation_id` -> trả verdict hợp lệ & lưu vào `state_json`
        r_ver = client.post("/api/gauss/verify-solution", json={"conversation_id": conv1["id"]})
        assert r_ver.status_code == 200
        v_data = r_ver.json()
        assert v_data["ok"] is True
        assert v_data["verdict"] in ("verified", "needs_review", "error_found")
        assert v_data["summary"]
        assert isinstance(v_data["issues"], list)

        # Kiểm tra reload conversation đã lưu kết quả verification
        reloaded = client.get(f"/api/gauss/conversations/{conv1['id']}").json()["conversation"]
        assert reloaded["state"]["independent_verification"]["verdict"] == v_data["verdict"]
        assert len(reloaded["state"]["examples"]) == 1
        assert len(reloaded["state"]["followups"]) == 1

    def test_smart_turn_online_gemini_single_call_routing(self, studio_env, monkeypatch):
        client: TestClient = studio_env["guest"]
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySMART_TURN_TEST_KEY")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")

        # Tạo sẵn 1 thư mục 'Giới hạn' để xác minh LLM gom đúng vào thư mục này trong 1 lần gọi
        existing_topic = client.post("/api/gauss/topics", json={"name": "Giới hạn", "accent_color": "#3B6EF6"}).json()["topic"]

        call_count = 0

        def fake_urlopen(req, timeout=35.0):
            nonlocal call_count
            call_count += 1
            body = json.loads(req.data.decode("utf-8"))
            prompt_text = body["contents"][-1]["parts"][0]["text"]
            assert "Giới hạn" in prompt_text
            if call_count == 1:
                return _mock_gemini_json({
                    "intent": "new_problem",
                    "title": "Tính giới hạn sin(5x)/x",
                    "suggested_topic": "Giới hạn",
                    "problem_summary": "Tính $\\lim_{x \\to 0} \\frac{\\sin(5x)}{x}$.",
                    "steps": [
                        {
                            "step_no": 1,
                            "title": "Biến đổi về giới hạn cơ bản",
                            "solution_math": "$$\\lim_{x \\to 0} 5 \\cdot \\frac{\\sin(5x)}{5x} = 5$$",
                            "explanation": "Đặt $u = 5x \\to 0$ và dùng $\\lim_{u \\to 0} \\frac{\\sin u}{u} = 1$.",
                            "rule_or_theorem": "Giới hạn lượng giác cơ bản",
                            "citation": "Kiến thức nền tảng",
                        }
                    ],
                    "final_answer": "$$5$$",
                    "verification": {"method": "L'Hôpital", "check_math": "$$\\lim_{x\\to 0}\\frac{5\\cos(5x)}{1}=5$$", "status": "passed"},
                    "common_mistakes": ["Quên nhân hệ số $5$."],
                    "confidence_band": "high",
                })
            return _mock_gemini_json({
                "intent": "explain_followup",
                "related_step_no": 1,
                "answer_title": "Vì sao phải nhân chia cho 5?",
                "explanation_text": "Để mẫu khớp đúng biểu thức $5x$ bên trong $\\sin(5x)$ nhằm áp dụng chuẩn $\\lim_{u\\to 0}\\frac{\\sin u}{u}=1$.",
                "quick_tip": "Luôn đối chiếu hệ số trước $x$ trong $\\sin(kx)$.",
                "citation": "Kiến thức nền tảng",
            })

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            r_new = client.post(
                "/api/gauss/smart-turn",
                json={"message": "Tính lim sin(5x)/x khi x -> 0"},
            )
            assert r_new.status_code == 200
            d_new = r_new.json()
            assert call_count == 1
            assert d_new["intent"] == "new_problem"
            assert d_new["conversation"]["topic_id"] == existing_topic["id"]
            assert d_new["conversation"]["state"]["ai_source"] == "Gemini AI (gemini-2.5-flash)"

            r_fu = client.post(
                "/api/gauss/smart-turn",
                json={
                    "message": "Tại sao phải nhân chia cho 5 ở bước 1?",
                    "conversation_id": d_new["conversation"]["id"],
                },
            )
            assert r_fu.status_code == 200
            d_fu = r_fu.json()
            assert call_count == 2
            assert d_fu["intent"] == "explain_followup"
            assert d_fu["conversation"]["state"]["followups"][0]["related_step_no"] == 1
