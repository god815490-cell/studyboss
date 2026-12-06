"""Bộ kiểm thử cho Split AI Studio 3 tầng (`Môn học` -> `Chủ đề` -> `Bài toán`):
1. `GET /api/gauss/tree` trả đúng cấu trúc 3 tầng gồm: `realms` đã upload (`RAG PDF`), môn tự tạo (`custom_subject_name`)
   và nhóm `Tự do / Ngoài giáo trình`; hỗ trợ chuyển chủ đề giữa các môn học & chặn IDOR tuyệt đối giữa 2 tài khoản
   (kể cả chặn dùng chéo `realm_id` của tài khoản khác).
2. `/api/gauss/smart-turn` xử lý chuẩn cả 3 nhánh `new_problem`, `add_example`, `explain_followup` và tự gắn đúng
   `realm_id` + truy xuất `realm_chunks` `[Trang X]` khi tạo bài trong môn có PDF hoặc qua `topic_id` gắn PDF.
3. Nâng cấp tương thích ngược DB cũ (tự thêm cột `custom_subject_name` không mất dữ liệu cũ) & UI 3 tầng trên `/gauss`.
"""

import json
import sqlite3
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
def three_tier_env(tmp_path, monkeypatch):
    db_file = tmp_path / "gauss_three_tier_test.db"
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
            "db_file": db_file,
        }


def _upload_sample_pdf_realm(client: TestClient, filename: str, text: str) -> str:
    resp = client.post(
        "/api/upload-pdf",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["realm"]["id"]


class TestThreeTierTreeTransferAndIDOR:
    def test_tree_structure_uploaded_custom_free_and_subject_transfer(self, three_tier_env):
        client: TestClient = three_tier_env["guest"]

        doc_text = (
            "[Trang 1]\n"
            "Chương 1: Tín hiệu rời rạc\n"
            "Tín hiệu rời rạc được định nghĩa là dãy giá trị xác định tại các thời điểm rời rạc.\n"
            "Hệ thống tuyến tính bất biến bao gồm tính chất chồng chất và bất biến theo thời gian.\n"
            "Tích chập rời rạc là phép toán tính đáp ứng đầu ra của hệ LTI từ đáp ứng xung.\n"
            "Lấy mẫu Nyquist là điều kiện tần số lấy mẫu lớn hơn gấp đôi băng thông tín hiệu.\n"
            "[Trang 5]\n"
            "Chương 2: Biến đổi Z\n"
            "Biến đổi Z được định nghĩa là chuỗi lũy thừa ánh xạ dãy rời rạc sang mặt phẳng phức.\n"
        )
        uploaded_rid = _upload_sample_pdf_realm(client, "Xu_Ly_Tin_Hieu.txt", doc_text)

        # 1. Tạo chủ đề trong: (a) Môn PDF đã upload, (b) Môn tự tạo thủ công, (c) Tự do / Ngoài giáo trình
        r_pdf_top = client.post(
            "/api/gauss/topics",
            json={"name": "Biến đổi Z", "accent_color": "#3B6EF6", "realm_id": uploaded_rid},
        )
        r_custom_top = client.post(
            "/api/gauss/topics",
            json={"name": "Cơ học lượng tử", "accent_color": "#2EAE7D", "custom_subject_name": "Vật lý đại cương"},
        )
        r_free_top = client.post(
            "/api/gauss/topics",
            json={"name": "Mẹo giải nhanh", "accent_color": "#D95D39"},
        )
        assert r_pdf_top.status_code == 200
        assert r_custom_top.status_code == 200
        assert r_free_top.status_code == 200

        t_pdf = r_pdf_top.json()["topic"]
        t_custom = r_custom_top.json()["topic"]
        t_free = r_free_top.json()["topic"]

        assert t_pdf["realm_id"] == uploaded_rid and t_pdf["has_rag"] is True and t_pdf["subject_type"] == "realm"
        assert t_custom["realm_id"] is None and t_custom["custom_subject_name"] == "Vật lý đại cương"
        assert t_custom["subject_type"] == "custom" and t_custom["has_rag"] is False
        assert t_free["realm_id"] is None and t_free["custom_subject_name"] is None and t_free["subject_type"] == "free"

        # 2. Kiểm tra GET /api/gauss/tree trả đủ 3 nhóm tầng Môn học
        r_tree = client.get("/api/gauss/tree")
        assert r_tree.status_code == 200
        tree = r_tree.json()
        assert tree["ok"] is True
        subjects = tree["subjects"]
        subj_types = {s["type"] for s in subjects}
        assert {"realm", "custom", "free"}.issubset(subj_types)

        pdf_subj = next(s for s in subjects if s["type"] == "realm" and s["realm_id"] == uploaded_rid)
        custom_subj = next(s for s in subjects if s["type"] == "custom" and s["name"] == "Vật lý đại cương")
        free_subj = next(s for s in subjects if s["type"] == "free")

        assert pdf_subj["has_rag"] is True and pdf_subj["badge"] == "RAG PDF"
        assert [t["id"] for t in pdf_subj["topics"]] == [t_pdf["id"]]
        assert custom_subj["has_rag"] is False
        assert [t["id"] for t in custom_subj["topics"]] == [t_custom["id"]]
        assert free_subj["name"] == "Tự do / Ngoài giáo trình"
        assert any(t["id"] == t_free["id"] for t in free_subj["topics"])

        # 3. Chuyển chủ đề `t_free` từ Tự do -> Môn PDF -> Môn tự tạo -> về lại Tự do
        r_mv1 = client.patch(f"/api/gauss/topics/{t_free['id']}", json={"realm_id": uploaded_rid})
        assert r_mv1.status_code == 200
        assert r_mv1.json()["topic"]["realm_id"] == uploaded_rid
        assert r_mv1.json()["topic"]["subject_type"] == "realm"

        r_mv2 = client.patch(
            f"/api/gauss/topics/{t_free['id']}",
            json={"realm_id": None, "custom_subject_name": "Vật lý đại cương"},
        )
        assert r_mv2.status_code == 200
        assert r_mv2.json()["topic"]["realm_id"] is None
        assert r_mv2.json()["topic"]["custom_subject_name"] == "Vật lý đại cương"
        assert r_mv2.json()["topic"]["subject_type"] == "custom"

        r_mv3 = client.patch(
            f"/api/gauss/topics/{t_free['id']}",
            json={"realm_id": None, "custom_subject_name": None},
        )
        assert r_mv3.status_code == 200
        assert r_mv3.json()["topic"]["realm_id"] is None
        assert r_mv3.json()["topic"]["custom_subject_name"] is None
        assert r_mv3.json()["topic"]["subject_type"] == "free"

    def test_idor_blocks_cross_account_realms_topics_and_tree(self, three_tier_env):
        peter: TestClient = three_tier_env["peter"]
        guest: TestClient = three_tier_env["guest"]

        # Peter upload 1 giáo trình riêng mà Guest không sở hữu
        peter_doc = (
            "[Trang 1]\n"
            "Mật mã học khóa công khai được định nghĩa là hệ mật dùng cặp khóa công khai và khóa bí mật.\n"
            "Thuật toán RSA là hệ mật bất đối xứng dựa trên độ khó phân tích thừa số nguyên tố của số nguyên lớn.\n"
            "Hàm băm SHA-256 là hàm một chiều ánh xạ thông điệp sang chuỗi 256 bit cố định.\n"
            "Chữ ký số bao gồm quy trình ký bằng khóa bí mật và xác minh bằng khóa công khai.\n"
            "Trao đổi khóa Diffie-Hellman là giao thức thiết lập khóa chung qua kênh không an toàn.\n"
        )
        peter_rid = _upload_sample_pdf_realm(peter, "Mat_Ma_Peter.txt", peter_doc)

        peter_topic = peter.post(
            "/api/gauss/topics",
            json={"name": "RSA Nội bộ", "realm_id": peter_rid},
        ).json()["topic"]
        peter_custom = peter.post(
            "/api/gauss/topics",
            json={"name": "Ghi chú mật", "custom_subject_name": "An toàn thông tin Peter"},
        ).json()["topic"]
        guest_topic = guest.post(
            "/api/gauss/topics",
            json={"name": "Chủ đề của Guest"},
        ).json()["topic"]

        # 1. Guest gọi GET /api/gauss/tree KHÔNG thấy realm, custom subject hay topic nào của Peter
        guest_tree = guest.get("/api/gauss/tree").json()
        guest_realm_ids = {s["realm_id"] for s in guest_tree["subjects"] if s["realm_id"]}
        guest_subject_names = {s["name"] for s in guest_tree["subjects"]}
        guest_topic_ids = {t["id"] for t in guest_tree["topics"]}
        assert peter_rid not in guest_realm_ids
        assert "An toàn thông tin Peter" not in guest_subject_names
        assert peter_topic["id"] not in guest_topic_ids
        assert peter_custom["id"] not in guest_topic_ids

        # 2. Guest bị chặn (404) khi cố gắn topic mới, chuyển topic, hoặc gọi smart-turn vào `peter_rid`
        assert guest.post(
            "/api/gauss/topics",
            json={"name": "Trộm giáo trình", "realm_id": peter_rid},
        ).status_code == 404
        assert guest.patch(
            f"/api/gauss/topics/{guest_topic['id']}",
            json={"realm_id": peter_rid},
        ).status_code == 404
        assert guest.post(
            "/api/gauss/smart-turn",
            json={"message": "Thuật toán RSA là gì?", "realm_id": peter_rid},
        ).status_code == 404
        assert guest.post(
            "/api/gauss/smart-turn",
            json={"message": "Thuật toán RSA là gì?", "topic_id": peter_topic["id"]},
        ).status_code == 404


class TestSmartTurnThreeBranchesAndPdfRag:
    def test_smart_turn_all_three_branches_and_pdf_rag_binding(self, three_tier_env):
        client: TestClient = three_tier_env["guest"]

        doc_text = (
            "[Trang 1]\n"
            "Chương 1: Mở đầu Xử lý ảnh\n"
            "Ảnh số được định nghĩa là ma trận hai chiều các điểm ảnh lượng tử hóa.\n"
            "Lược đồ mức xám bao gồm phân bố tần suất xuất hiện của từng cường độ sáng.\n"
            "Bộ lọc trung vị là kỹ thuật lọc phi tuyến giúp khử nhiễu muối tiêu hiệu quả.\n"
            "Phân ngưỡng Otsu là phương pháp chọn ngưỡng tối ưu cực đại hóa phương sai liên lớp.\n"
            "[Trang 9]\n"
            "Chương 3: Phát hiện biên\n"
            "Toán tử Sobel được định nghĩa là cặp mặt nạ tích chập 3x3 ước lượng đạo hàm ảnh theo trục ngang và trục dọc.\n"
        )
        pdf_rid = _upload_sample_pdf_realm(client, "Xu_Ly_Anh.txt", doc_text)

        # 1. Nhánh `new_problem` truyền `realm_id` PDF -> tự tạo topic gắn đúng `realm_id` và truy xuất RAG `[Trang 9]`
        r1 = client.post(
            "/api/gauss/smart-turn",
            json={"message": "Toán tử Sobel là gì?", "realm_id": pdf_rid},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["ok"] is True and d1["intent"] == "new_problem"
        conv1 = d1["conversation"]
        assert conv1["realm_id"] == pdf_rid
        assert conv1["has_rag"] is True
        assert conv1["state"]["realm_id"] == pdf_rid
        assert any("[Trang 9]" in st["citation"] for st in conv1["state"]["steps"])
        assert "tree" in d1

        # 2. Nhánh `add_example` nối vào `examples` của đúng `conversation_id`
        r2 = client.post(
            "/api/gauss/smart-turn",
            json={"message": "Cho thêm ví dụ minh họa", "conversation_id": conv1["id"]},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["intent"] == "add_example"
        assert d2["conversation"]["id"] == conv1["id"]
        assert len(d2["conversation"]["state"]["examples"]) == 1

        # 3. Nhánh `explain_followup` nối vào `followups` của đúng `conversation_id`
        r3 = client.post(
            "/api/gauss/smart-turn",
            json={"message": "Mình chưa hiểu Bước 1, giải thích rõ hơn giúp mình?", "conversation_id": conv1["id"]},
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["intent"] == "explain_followup"
        assert d3["conversation"]["id"] == conv1["id"]
        assert len(d3["conversation"]["state"]["followups"]) == 1
        assert d3["conversation"]["state"]["followups"][0]["related_step_no"] == 1

        # 4. Tạo bài mới CHỈ truyền `topic_id` thuộc môn PDF (KHÔNG truyền `realm_id`) -> tự kế thừa `realm_id` của topic cho RAG
        pdf_topic = client.post(
            "/api/gauss/topics",
            json={"name": "Biên ảnh Sobel", "realm_id": pdf_rid},
        ).json()["topic"]
        r4 = client.post(
            "/api/gauss/smart-turn",
            json={"message": "Toán tử Sobel dùng để làm gì?", "topic_id": pdf_topic["id"]},
        )
        assert r4.status_code == 200
        d4 = r4.json()
        assert d4["intent"] == "new_problem"
        assert d4["conversation"]["topic_id"] == pdf_topic["id"]
        assert d4["conversation"]["realm_id"] == pdf_rid
        assert any("[Trang 9]" in st["citation"] for st in d4["conversation"]["state"]["steps"])

    def test_smart_turn_online_auto_routes_suggested_subject_and_topic(self, three_tier_env, monkeypatch):
        client: TestClient = three_tier_env["guest"]
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTHREE_TIER_TEST")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")

        mock_payload = {
            "intent": "new_problem",
            "title": "Đạo hàm của cos(3x)",
            "suggested_subject": "Giải tích 1",
            "suggested_topic": "Đạo hàm hàm hợp",
            "problem_summary": "Tính $\\frac{d}{dx}[\\cos(3x)]$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Áp dụng quy tắc chuỗi",
                    "solution_math": "$$y' = -\\sin(3x)\\cdot 3 = -3\\sin(3x)$$",
                    "explanation": "Đạo hàm lớp ngoài $\\cos u$ là $-\\sin u$, nhân đạo hàm lớp trong $(3x)' = 3$.",
                    "rule_or_theorem": "Quy tắc chuỗi",
                    "citation": "Kiến thức nền tảng",
                }
            ],
            "final_answer": "$$y' = -3\\sin(3x)$$",
            "verification": {"method": "Nguyên hàm ngược", "check_math": "$$\\int -3\\sin(3x)dx = \\cos(3x)+C$$", "status": "passed"},
            "common_mistakes": ["Quên dấu trừ ở $-\\sin(3x)$."],
            "confidence_band": "high",
        }

        call_count = 0

        def fake_urlopen(req, timeout=35.0):
            nonlocal call_count
            call_count += 1
            body = json.loads(req.data.decode("utf-8"))
            prompt_txt = body["contents"][-1]["parts"][0]["text"]
            assert "Giải tích 1" in prompt_txt
            return _mock_gemini_json(mock_payload)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            resp = client.post(
                "/api/gauss/smart-turn",
                json={"message": "Tính đạo hàm của y = cos(3x)"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert call_count == 1
        assert data["intent"] == "new_problem"
        # Tự động gom vào đúng realm `giai-tich-1` khớp với `suggested_subject: "Giải tích 1"`!
        assert data["conversation"]["realm_id"] == "giai-tich-1"
        assert data["conversation"]["topic_name"] == "Đạo hàm hàm hợp"
        assert data["conversation"]["has_rag"] is True


def test_legacy_db_migration_adds_custom_subject_name_without_data_loss(tmp_path):
    """Kiểm tra tương thích ngược: DB cũ có `gauss_topics` chưa có cột `custom_subject_name` tự nâng cấp an toàn."""
    db_file = tmp_path / "legacy_upgrade.db"
    repo = SqliteDataRepository(str(db_file))
    repo.init_schema(force_reset=True)

    # Giả lập DB cũ chỉ có các cột cũ của `gauss_topics`
    conn = sqlite3.connect(str(db_file))
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("DROP TABLE gauss_topics")
    conn.execute(
        """
        CREATE TABLE gauss_topics (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            realm_id TEXT DEFAULT NULL,
            name TEXT NOT NULL,
            accent_color TEXT NOT NULL DEFAULT '#D95D39',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO gauss_topics (id, account_id, realm_id, name, accent_color, created_at, updated_at) "
        "VALUES ('top_legacy1', 'guest', 'giai-tich-1', 'Chuỗi số', '#2EAE7D', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
    )
    conn.commit()
    conn.close()

    # Chạy init_schema (không force_reset) -> chạy run_safe_migrations
    repo2 = SqliteDataRepository(str(db_file))
    repo2.init_schema(force_reset=False)

    tree = repo2.get_gauss_tree("guest")
    legacy_topics = [t for t in tree["topics"] if t["id"] == "top_legacy1"]
    assert len(legacy_topics) == 1
    assert legacy_topics[0]["name"] == "Chuỗi số"
    assert legacy_topics[0]["realm_id"] == "giai-tich-1"
    assert legacy_topics[0]["custom_subject_name"] is None


def test_gauss_page_renders_three_tier_ui_markers(three_tier_env):
    client: TestClient = three_tier_env["guest"]
    resp = client.get("/gauss")
    assert resp.status_code == 200
    html = resp.text
    for marker in (
        'id="gauss-folder-sidebar"',
        'id="breadcrumb-subject-name"',
        'id="rag-context-badge"',
        'id="smart-subject-select"',
        'id="new-topic-subject-select"',
        'id="new-topic-custom-subject-input"',
        "/api/gauss/tree",
        "/api/gauss/smart-turn",
        "LỖI HAY MẮC",
    ):
        assert marker in html, f"Thiếu marker UI 3 tầng trên /gauss: {marker}"
