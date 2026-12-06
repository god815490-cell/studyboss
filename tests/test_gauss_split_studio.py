"""Bộ kiểm thử đơn vị & tích hợp cho Split AI Studio (2 cột độc lập trên /gauss):
1. POST /api/gauss/solve-split — bài mới, schema 1-1 chuẩn, RAG theo trang, chuẩn hóa LaTeX & Offline Fallback.
2. POST /api/gauss/followup-split — tự phân loại đúng `mode: "explain_only"` và `mode: "add_example"` (Offline + Online mock).
3. POST /api/gauss/verify-solution — kiểm chứng độc lập trả verdict hợp lệ & soi lỗi công thức.
4. Bảo mật CSRF/StrictRequest & render giao diện Split AI Studio trên GET /gauss.
"""

import json
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from gateways.quiz_quality_gate import check_latex_balanced
from repositories.sqlite_repo import SqliteDataRepository


def _mock_gemini_json(payload_dict: Dict[str, Any]) -> MagicMock:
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
def split_env(tmp_path, monkeypatch):
    db_file = tmp_path / "split_studio_test.db"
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

    with TestClient(main.app) as client:
        yield {"client": client, "repo": repo, "main": main}


class TestSplitAIStudioSolve:
    def test_solve_split_offline_schema_and_fallback_resilience(self, split_env):
        client: TestClient = split_env["client"]

        # 1. Bài toán toán học cụ thể (cos(3x)) -> schema chuẩn 1-1
        resp = client.post(
            "/api/gauss/solve-split",
            json={"question": "Tính đạo hàm của hàm số y = cos(3x)", "realm_id": "giai-tich-1"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["session_id"].startswith("split_")
        assert data["problem_title"]
        assert data["problem_summary"]
        assert isinstance(data["steps"], list) and len(data["steps"]) >= 2
        for idx, step in enumerate(data["steps"], start=1):
            assert step["step_no"] == idx
            assert step["title"]
            assert step["solution_math"]
            assert step["explanation"]
            assert step["rule_or_theorem"]
            assert step["citation"]
            assert check_latex_balanced(step["solution_math"])
            assert check_latex_balanced(step["explanation"])

        assert data["final_answer"]
        assert check_latex_balanced(data["final_answer"])
        assert isinstance(data["verification"], dict)
        assert set(data["verification"].keys()) >= {"method", "check_math", "status"}
        assert isinstance(data["common_mistakes"], list) and 1 <= len(data["common_mistakes"]) <= 2
        assert data["confidence_band"] in ("high", "medium", "low")
        assert data["ai_source"]

        # 2. Câu hỏi lạ hoàn toàn (không khớp mẫu & không có LLM online) -> Offline Fallback vẫn trả JSON hợp lệ, KHÔNG 500
        resp_unknown = client.post(
            "/api/gauss/solve-split",
            json={"question": "Phân tích giả thuyết Riemann bậc cao không có trong giáo trình", "realm_id": ""},
        )
        assert resp_unknown.status_code == 200
        unk = resp_unknown.json()
        assert unk["ok"] is True
        assert len(unk["steps"]) >= 1
        assert unk["confidence_band"] == "low"
        assert unk["ai_source"] == "Gia sư Nội Bộ (Offline RAG)"

    def test_solve_split_rag_citation_and_online_latex_normalization(self, split_env, monkeypatch):
        client: TestClient = split_env["client"]

        doc_text = (
            "[Trang 1]\n"
            "Chương 1: Giới thiệu\n"
            "Mạng nơ-ron sâu được định nghĩa là kiến trúc gồm nhiều tầng ẩn học biểu diễn phân cấp.\n"
            "Tập huấn luyện bao gồm các mẫu đầu vào và nhãn đầu ra tương ứng.\n"
            "Hàm kích hoạt ReLU là hàm phi tuyến giữ nguyên giá trị dương và triệt tiêu giá trị âm.\n"
            "Lan truyền xuôi là quá trình tính đầu ra từ tầng nhập tới tầng xuất.\n"
            "[Trang 7]\n"
            "Chương 3: Biến đổi chuẩn hóa\n"
            "Biến đổi Fourier rời rạc được định nghĩa là phép chiếu tín hiệu miền thời gian sang miền tần số bằng tổ hợp trực giao.\n"
        )
        r_up = client.post(
            "/api/upload-pdf",
            files={"file": ("Tin_Hieu_So.txt", doc_text.encode("utf-8"), "text/plain")},
        )
        assert r_up.status_code == 200
        realm_id = r_up.json()["realm"]["id"]

        # Offline RAG truy xuất đúng [Trang 7]
        r_rag = client.post(
            "/api/gauss/solve-split",
            json={"question": "Biến đổi Fourier rời rạc là gì?", "realm_id": realm_id},
        )
        assert r_rag.status_code == 200
        rag_data = r_rag.json()
        assert any("[Trang 7]" in st["citation"] for st in rag_data["steps"])
        assert rag_data["confidence_band"] == "high"

        # Online Gemini mock với ký tự điều khiển lỗi \x0c (\frac) & \x09 (\to) -> tự chuẩn hóa qua normalize_math_text
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySPLIT_TEST_KEY_123")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")

        dirty_online_payload = {
            "problem_title": "Tính giới hạn $\\lim_{x \x09o 0} \x0crac{\\sin(3x)}{x}$",
            "problem_summary": "Áp dụng giới hạn lượng giác cơ bản khi $x \x09o 0$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Nhân và chia cho $3$",
                    "solution_math": "$$\\lim_{x \x09o 0} 3 \\cdot \x0crac{\\sin(3x)}{3x}$$",
                    "explanation": "Đặt $u = 3x \x09o 0$ khi $x \x09o 0$.",
                    "rule_or_theorem": "Giới hạn cơ bản $\\lim_{u \x09o 0} \x0crac{\\sin u}{u} = 1$",
                    "citation": "Kiến thức nền tảng",
                }
            ],
            "final_answer": "$$3$$",
            "verification": {
                "method": "Kiểm tra bằng L'Hôpital",
                "check_math": "$$\\lim_{x \x09o 0} \x0crac{3\\cos(3x)}{1} = 3$$",
                "status": "passed",
            },
            "common_mistakes": ["Quên nhân hệ số $3$ và ghi kết quả bằng $1$."],
            "confidence_band": "high",
        }
        with patch("urllib.request.urlopen", return_value=_mock_gemini_json(dirty_online_payload)):
            r_on = client.post(
                "/api/gauss/solve-split",
                json={"question": "Tính lim sin(3x)/x khi x -> 0", "realm_id": realm_id},
            )
        assert r_on.status_code == 200
        on_data = r_on.json()
        assert on_data["ai_source"] == "Gemini AI (gemini-2.5-flash)"
        assert "\x0c" not in on_data["steps"][0]["solution_math"]
        assert "\x09" not in on_data["steps"][0]["solution_math"]
        assert r"\frac{\sin(3x)}{3x}" in on_data["steps"][0]["solution_math"]
        assert r"\to" in on_data["steps"][0]["explanation"]


class TestSplitAIStudioFollowupAndVerify:
    def test_followup_split_classifies_explain_only_and_add_example(self, split_env, monkeypatch):
        client: TestClient = split_env["client"]

        # Giải bài chính trước để lấy ngữ cảnh
        solved = client.post(
            "/api/gauss/solve-split",
            json={"question": "Tính đạo hàm của hàm số y = cos(3x)", "realm_id": "giai-tich-1"},
        ).json()
        current_ctx = {
            "session_id": solved["session_id"],
            "question": "Tính đạo hàm của hàm số y = cos(3x)",
            "problem_title": solved["problem_title"],
            "problem_summary": solved["problem_summary"],
            "steps": solved["steps"],
            "final_answer": solved["final_answer"],
            "examples": [],
        }

        # Nhánh 1 (Offline): explain_only khi hỏi chưa hiểu Bước 2
        r_exp = client.post(
            "/api/gauss/followup-split",
            json={
                "followup_question": "Mình chưa hiểu Bước 2, tại sao đạo hàm của cos lại có dấu trừ?",
                "current_context": current_ctx,
                "realm_id": "giai-tich-1",
            },
        )
        assert r_exp.status_code == 200
        exp_data = r_exp.json()
        assert exp_data["ok"] is True
        assert exp_data["mode"] == "explain_only"
        assert exp_data["related_step_no"] == 2
        assert exp_data["answer_title"]
        assert exp_data["explanation_text"]
        assert exp_data["quick_tip"]
        assert exp_data["citation"]
        assert exp_data["ai_source"]

        # Nhánh 2 (Offline): add_example khi yêu cầu thêm ví dụ minh họa
        r_ex1 = client.post(
            "/api/gauss/followup-split",
            json={
                "followup_question": "Cho thêm ví dụ minh họa tương tự đi",
                "current_context": current_ctx,
                "realm_id": "giai-tich-1",
            },
        )
        assert r_ex1.status_code == 200
        ex1 = r_ex1.json()
        assert ex1["ok"] is True
        assert ex1["mode"] == "add_example"
        assert ex1["example_title"]
        assert ex1["example_problem"]
        assert isinstance(ex1["steps"], list) and len(ex1["steps"]) >= 2
        assert ex1["final_answer"]
        assert ex1["takeaway"]
        assert ex1["ai_source"]

        # Xin thêm Ví dụ #2 -> sinh ví dụ khác với Ví dụ #1
        current_ctx["examples"] = [{"example_title": ex1["example_title"], "example_problem": ex1["example_problem"]}]
        r_ex2 = client.post(
            "/api/gauss/followup-split",
            json={
                "followup_question": "Cho thêm 1 bài tương tự nữa",
                "current_context": current_ctx,
                "realm_id": "giai-tich-1",
            },
        )
        assert r_ex2.status_code == 200
        ex2 = r_ex2.json()
        assert ex2["mode"] == "add_example"
        assert ex2["example_problem"] != ex1["example_problem"]

        # Nhánh 3 (Online Gemini mock): xác nhận mode add_example đi qua LLMGateway chuẩn
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFOLLOWUP_TEST_KEY")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")

        online_ex = {
            "mode": "add_example",
            "example_title": "Ví dụ mở rộng: Đạo hàm $\\cos(5x + 1)$",
            "example_problem": "Tính đạo hàm của $y = \\cos(5x + 1)$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Áp dụng quy tắc chuỗi",
                    "solution_math": "$$y' = -\\sin(5x + 1) \\cdot 5 = -5\\sin(5x + 1)$$",
                    "explanation": "Lớp ngoài $\\cos u$ cho $-\\sin u$, lớp trong $5x+1$ có đạo hàm bằng $5$.",
                    "rule_or_theorem": "Quy tắc chuỗi",
                    "citation": "Kiến thức nền tảng",
                }
            ],
            "final_answer": "$$y' = -5\\sin(5x + 1)$$",
            "takeaway": "Hằng số $+1$ có đạo hàm bằng $0$.",
        }
        with patch("urllib.request.urlopen", return_value=_mock_gemini_json(online_ex)):
            r_on_ex = client.post(
                "/api/gauss/followup-split",
                json={
                    "followup_question": "Cho thêm ví dụ khác về cos",
                    "current_context": current_ctx,
                    "realm_id": "giai-tich-1",
                },
            )
        assert r_on_ex.status_code == 200
        on_ex_data = r_on_ex.json()
        assert on_ex_data["mode"] == "add_example"
        assert on_ex_data["ai_source"] == "Gemini AI (gemini-2.5-flash)"
        assert "-5\\sin(5x + 1)" in on_ex_data["final_answer"]

    def test_verify_solution_returns_valid_verdict_and_catches_broken_latex(self, split_env, monkeypatch):
        client: TestClient = split_env["client"]

        # 1. Lời giải chuẩn -> verdict = verified
        clean_steps = [
            {
                "step_no": 1,
                "title": "Tách hàm hợp",
                "solution_math": r"$$u = 3x \Rightarrow u' = 3$$",
                "explanation": "Đặt $u = 3x$.",
            },
            {
                "step_no": 2,
                "title": "Nhân quy tắc chuỗi",
                "solution_math": r"$$y' = -3\sin(3x)$$",
                "explanation": "Áp dụng $(\\cos u)' = -\\sin u \\cdot u'$.",
            },
        ]
        r_ok = client.post(
            "/api/gauss/verify-solution",
            json={
                "question": "Tính đạo hàm của cos(3x)",
                "steps": clean_steps,
                "final_answer": r"$$y' = -3\sin(3x)$$",
            },
        )
        assert r_ok.status_code == 200
        ok_data = r_ok.json()
        assert ok_data["ok"] is True
        assert ok_data["verdict"] == "verified"
        assert ok_data["status"] == "verified"
        assert ok_data["issues"] == []
        assert ok_data["confidence_band"] in ("high", "medium", "low")
        assert ok_data["ai_source"]

        # 2. Lời giải có LaTeX lỗi (thiếu đóng $) -> verdict = error_found & chỉ rõ step_no
        broken_steps = [
            {
                "step_no": 1,
                "title": "Bước lỗi công thức",
                "solution_math": r"$\frac{1}{2",
                "explanation": "Biến đổi bị lỗi đóng ngoặc.",
            }
        ]
        r_bad = client.post(
            "/api/gauss/verify-solution",
            json={
                "question": "Tính phân số",
                "steps": broken_steps,
                "final_answer": r"$\frac{1}{2}$",
            },
        )
        assert r_bad.status_code == 200
        bad_data = r_bad.json()
        assert bad_data["verdict"] == "error_found"
        assert len(bad_data["issues"]) >= 1
        assert bad_data["issues"][0]["step_no"] == 1

        # 3. Online Gemini mock kiểm chứng độc lập phát hiện lỗi dấu
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyVERIFY_TEST_KEY")
        monkeypatch.setenv("GEMINI_MODEL_FAST", "gemini-2.5-flash")
        mock_ver = {
            "verdict": "error_found",
            "summary": "Bước 2 bị thiếu dấu trừ khi lấy đạo hàm của $\\cos(3x)$.",
            "independent_check_math": "$$\\frac{d}{dx}[\\cos(3x)] = -3\\sin(3x) \\neq +3\\sin(3x)$$",
            "issues": [
                {
                    "step_no": 2,
                    "severity": "error",
                    "issue": "Thiếu dấu trừ trong đạo hàm hàm cos.",
                    "suggestion": "Sửa kết quả thành $-3\\sin(3x)$.",
                }
            ],
            "confidence_band": "high",
        }
        with patch("urllib.request.urlopen", return_value=_mock_gemini_json(mock_ver)):
            r_on_ver = client.post(
                "/api/gauss/verify-solution",
                json={
                    "question": "Tính đạo hàm của cos(3x)",
                    "steps": clean_steps,
                    "final_answer": r"$$y' = 3\sin(3x)$$",
                },
            )
        assert r_on_ver.status_code == 200
        on_ver = r_on_ver.json()
        assert on_ver["verdict"] == "error_found"
        assert on_ver["issues"][0]["step_no"] == 2
        assert on_ver["ai_source"] == "Gemini AI (gemini-2.5-flash)"

    def test_split_endpoints_csrf_strict_request_and_gauss_ui_structure(self, split_env):
        client: TestClient = split_env["client"]

        # CSRF cross-origin bị chặn 403 trên cả 3 endpoint mới
        for ep, body in (
            ("/api/gauss/solve-split", {"question": "cos(3x)"}),
            ("/api/gauss/followup-split", {"followup_question": "cho ví dụ", "current_context": {}}),
            ("/api/gauss/verify-solution", {"question": "cos(3x)", "steps": [], "final_answer": "-3sin(3x)"}),
        ):
            r_csrf = client.post(ep, json=body, headers={"Origin": "https://evil.example"})
            assert r_csrf.status_code == 403

        # Chặn trường gian lận từ client (StrictRequest extra='forbid')
        r_cheat = client.post("/api/gauss/solve-split", json={"question": "cos(3x)", "xp": 9999})
        assert r_cheat.status_code == 400

        # Kiểm tra giao diện Split AI Studio 3 vùng (Thư mục + 2 cột + 1 thanh chat thông minh) trên /gauss
        page = client.get("/gauss")
        assert page.status_code == 200
        html = page.text
        for required_marker in (
            'id="gauss-folder-sidebar"',
            'id="split-left-pane"',
            'id="split-right-pane"',
            "Lời giải chuẩn",
            "Giải thích &amp; Hỏi đáp",
            "Kiểm chứng độc lập",
            "01 · Giải thích bài chính",
            "02 · Giải thích ví dụ minh họa",
            "03 · Hỏi đáp thêm về bài này",
            "Nhập bài toán mới, hỏi kỹ hơn về một bước, hoặc gõ 'cho thêm ví dụ'...",
            "+ Bài mới",
            "Chưa hiểu bước này",
            "Cho thêm ví dụ minh họa",
            "/api/gauss/smart-turn",
            "/api/gauss/verify-solution",
        ):
            assert required_marker in html, f"Thiếu thành phần Split AI Studio trong gauss.html: {required_marker}"
