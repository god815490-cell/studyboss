"""Bộ kiểm thử hợp đồng kiến trúc & nâng cấp Backend/AI (LOGIC-01..LOGIC-10)."""

import ast
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from core.interfaces import (
    AIAnalyzer,
    AIGateway,
    DataRepository,
    DocumentExtractor,
    LLMGateway,
    LLMProvider,
    Repository,
    StudyRepository,
)
from core.rate_limit import SimpleRateLimiter
from gateways.document_extractor import DefaultDocumentExtractor
from gateways.errors import GeminiAPIError, LLMGatewayError
from gateways.gemini_gateway import GeminiAIGateway
from gateways.local_fallback_gateway import RuleBasedAIGateway
from gateways.ollama_gateway import OllamaAIGateway
from repositories.sqlite_repo import SqliteDataRepository
from services.study_service import StudyService
from services.tutor_service import TutorService

ROOT_DIR = Path(__file__).resolve().parent.parent


class _FakeClock:
    def __init__(self, start: float = 100.0):
        self.now = start

    def __call__(self) -> float:
        return self.now


class _StubLLMProvider(LLMProvider):
    """Provider giả lập để chứng minh khả năng hoán đổi hoàn toàn qua ABC mà không sửa services/ hay main.py."""

    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        return {
            "symbol": r"$\Sigma$",
            "summary": f"Tóm tắt chuẩn cho {clean_name}.",
            "ai_source": "StubLLMProvider (UnitTest)",
            "ai_warning": "",
            "confidence_band": "high",
            "source_excerpt": "[Trang 1] Đoạn trích mẫu từ giáo trình.",
            "boss": {
                "name": "Boss Kiểm Thử",
                "svg_type": "dragon",
                "weakness": "Kiểm thử đơn vị",
                "quote": "Hãy vượt qua bài kiểm thử!",
                "hp": 600,
                "max_hp": 600,
                "reward_xp": 200,
                "reward_gold": 100,
            },
            "nodes": [
                {"num": 1, "name": "Chương 1", "area": "ẢI 1", "boss_id": "slime", "boss_name": "Boss 1", "status": "current", "quiz_count": 1, "fc_count": 1, "accuracy": 0, "quote": "Trích dẫn 1"},
                {"num": 2, "name": "Chương 2", "area": "ẢI 2", "boss_id": "dragon", "boss_name": "Boss 2", "status": "locked", "quiz_count": 1, "fc_count": 1, "accuracy": 0, "quote": "Trích dẫn 2"},
                {"num": 3, "name": "Chương 3", "area": "ẢI 3", "boss_id": "hydra", "boss_name": "Boss 3", "status": "locked", "quiz_count": 1, "fc_count": 1, "accuracy": 0, "quote": "Trích dẫn 3"},
                {"num": 4, "name": "Chương 4", "area": "ẢI 4", "boss_id": "titan", "boss_name": "Boss 4", "status": "boss_locked", "quiz_count": 1, "fc_count": 1, "accuracy": 0, "quote": "Trích dẫn 4"},
            ],
            "quiz_bank": [
                {
                    "id": 1,
                    "node_num": 1,
                    "chapter": "CH.1 · KIỂM THỬ",
                    "difficulty": 3,
                    "bloom_level": "apply",
                    "question": "Nguyên tắc Program to an Interface giúp đạt lợi ích nào?",
                    "options": [
                        "Hoán đổi provider/repository mà không sửa service",
                        "Bắt buộc dùng raw SQL trong route handler",
                        "Loại bỏ hoàn toàn kiểm thử tự động",
                        "Nhúng API key trực tiếp xuống HTML",
                    ],
                    "correct": 0,
                    "explanation": "Lập trình theo interface (ABC) tách rời nghiệp vụ khỏi chi tiết triển khai cụ thể.",
                    "source_excerpt": "[Trang 2] Program to an Interface cho phép hoán đổi implementation dễ dàng.",
                    "source_page": 2,
                    "confidence_score": 0.92,
                    "confidence_level": "high",
                    "confidence_band": "high",
                    "ai_source": "StubLLMProvider (UnitTest)",
                }
            ],
            "flashcards": [
                {
                    "id": 1,
                    "tag": "KIẾN TRÚC",
                    "front": "Dependency Inversion",
                    "prompt": "Tầng cao phụ thuộc vào gì?",
                    "back": "Phụ thuộc vào abstraction (ABC), không phụ thuộc concrete class.",
                    "ai_source": "StubLLMProvider (UnitTest)",
                    "confidence_band": "high",
                    "source_excerpt": "[Trang 2] Dependency Inversion Principle.",
                }
            ],
        }

    async def analyze_document_batch_async(
        self, clean_name: str, chunks: List[str], pages_count: int
    ) -> AsyncIterator[Dict[str, Any]]:
        for ch in chunks:
            yield self.analyze_document(clean_name, ch, pages_count)

    def ask_tutor(
        self,
        question: str,
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "role": "assistant",
            "text": f"Trả lời từ Stub cho {realm_name}: {question}",
            "formula": [],
            "citations": [{"page_num": 2, "label": "[Trang 2]", "excerpt": "Trích dẫn mẫu trang 2."}],
            "ai_source": "StubLLMProvider (UnitTest)",
            "confidence_band": "high",
            "source_excerpt": "Trích dẫn mẫu trang 2.",
            "rewardable": True,
        }


@pytest.fixture()
def isolated_app_env(tmp_path, monkeypatch):
    db_file = tmp_path / "rebuild_contracts.db"
    monkeypatch.setenv("STUDYBOSS_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MODE", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_ENABLED", "0")
    monkeypatch.setenv("STRICT_CSRF_HEADER", "0")

    import database
    import main

    repo = SqliteDataRepository(str(db_file))
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "DB_FILE", str(db_file))
    monkeypatch.setattr(database, "default_repo", repo)
    monkeypatch.setattr(main, "default_repo", repo)
    monkeypatch.setattr(main.study_service, "repo", repo)
    monkeypatch.setattr(main.gameplay_service, "repo", repo)
    main.ai_rate_limiter.reset()
    main.auth_rate_limiter.reset()

    with TestClient(main.app) as client:
        yield {"client": client, "repo": repo, "main": main}


class TestStaticArchitectureBoundaries:
    def test_no_utf8_bom_and_all_python_files_parse_cleanly(self):
        for py_file in ROOT_DIR.rglob("*.py"):
            if ".venv" in py_file.parts:
                continue
            raw = py_file.read_bytes()
            assert not raw.startswith(b"\xef\xbb\xbf"), f"Phát hiện UTF-8 BOM ở {py_file}"
            ast.parse(raw.decode("utf-8"), filename=str(py_file))

    def test_no_circular_import_between_gemini_and_openai_gateways(self):
        assert GeminiAPIError is LLMGatewayError
        oai_src = (ROOT_DIR / "gateways" / "openai_compatible.py").read_text(encoding="utf-8")
        assert "gateways.gemini_gateway" not in oai_src

    def test_zero_raw_sql_outside_repositories_and_thin_entrypoint(self):
        targets = [ROOT_DIR / "main.py", ROOT_DIR / "dependencies.py"]
        targets.extend((ROOT_DIR / "routers").glob("*.py"))
        targets.extend((ROOT_DIR / "services").glob("*.py"))
        for fpath in targets:
            src = fpath.read_text(encoding="utf-8")
            assert ".execute(" not in src, f"Vi phạm lớp: phát hiện raw SQL .execute() trong {fpath.name}"
            assert "atomic_transaction(" not in src, f"Vi phạm lớp: phát hiện atomic_transaction() trong {fpath.name}"

        for svc_name in ("gameplay_service.py", "study_service.py", "tutor_service.py", "auth_service.py", "calendar_service.py"):
            src = (ROOT_DIR / "services" / svc_name).read_text(encoding="utf-8")
            assert "get_full_state(" not in src, f"Service {svc_name} vẫn gọi get_full_state()"

        main_lines = (ROOT_DIR / "main.py").read_text(encoding="utf-8").splitlines()
        assert len(main_lines) <= 150, f"main.py quá dài ({len(main_lines)} dòng)"

        for repo_file in (ROOT_DIR / "repositories").rglob("*.py"):
            n_lines = len(repo_file.read_text(encoding="utf-8").splitlines())
            assert n_lines <= 450, f"File repository {repo_file.name} vượt quá 450 dòng ({n_lines}L)"

    def test_interfaces_and_provider_swappability(self):
        assert LLMGateway is LLMProvider
        assert AIGateway is LLMProvider
        assert AIAnalyzer is LLMProvider
        assert DataRepository is StudyRepository
        assert Repository is StudyRepository

        repo = SqliteDataRepository(":memory:")
        repo.init_schema(force_reset=True)
        assert isinstance(repo, StudyRepository)
        assert isinstance(DefaultDocumentExtractor(), DocumentExtractor)
        assert isinstance(RuleBasedAIGateway(), LLMProvider)
        assert isinstance(OllamaAIGateway(), LLMProvider)
        assert isinstance(GeminiAIGateway(), LLMProvider)

        stub_llm = _StubLLMProvider()
        study = StudyService(repo=repo, extractor=DefaultDocumentExtractor(), ai_gateway=stub_llm)
        meta = study.extract_document("arch.txt", b"[Trang 1]\nNoi dung kien truc phan mem chuan ABC." * 3)
        ai_res = study.analyze_document("Kien Truc", meta["full_text"], meta["total_pages"])
        realm = study.save_uploaded_realm("guest", "Kien Truc", meta, ai_res)
        assert realm["ai_source"] == "StubLLMProvider (UnitTest)"
        assert realm["confidence_band"] == "high"
        assert realm["quiz_bank"][0]["source_page"] == 2
        assert realm["quiz_bank"][0]["confidence_band"] == "high"
        assert realm["flashcards"][0]["ai_source"] == "StubLLMProvider (UnitTest)"

        reply, user = study.ask_gauss("guest", "Giải thích ABC?", realm["id"])
        assert reply["ai_source"] == "StubLLMProvider (UnitTest)"
        assert reply["confidence_band"] == "high"
        assert reply["citations"][0]["label"] == "[Trang 2]"
        assert user["id"] == "guest"


class TestRateLimiterUnit:
    def test_sliding_window_and_stale_key_cleanup(self):
        clock = _FakeClock(100.0)
        limiter = SimpleRateLimiter(max_requests=2, window_seconds=10, clock=clock, cleanup_threshold=2)
        assert limiter.check("k1") is True
        assert limiter.check("k1") is True
        assert limiter.check("k1") is False

        clock.now = 111.0
        assert limiter.check("k1") is True

        # Trigger stale cleanup
        limiter.check("k2")
        limiter.check("k3")
        clock.now = 130.0
        assert limiter.check("k4") is True
        assert "k1" not in limiter._hits


class TestGaussMemoryIsolationAndAIMetadata:
    def test_gauss_memory_isolated_by_realm_id(self, isolated_app_env):
        client = isolated_app_env["client"]
        doc_a = (
            "[Trang 1]\n"
            "Mạng Quang Lượng Tử được định nghĩa là hệ thống truyền dẫn sử dụng photon vướng víu để mã hóa khóa tuyệt mật.\n"
            "Vướng víu lượng tử được gọi là hiện tượng hai photon chia sẻ trạng thái lượng tử bất kể khoảng cách địa lý.\n"
            "Bộ lặp lượng tử được cấu tạo từ bộ nhớ nguyên tử lạnh giúp khuếch đại trạng thái Bell mà không đo sụp đổ hàm sóng.\n"
            "Giao thức BB84 là phương pháp phân phối khóa lượng tử giúp phát hiện nghe lén dựa trên định lý không sao chép.\n"
            "Định lý không sao chép chính là nguyên lý cấm tạo bản sao hoàn hảo của một trạng thái lượng tử bất kỳ.\n"
            "Cáp sợi quang rỗng lõi bao gồm ống dẫn sóng khí hiếm giúp giảm suy hao photon đơn ở tần số 120 GHz.\n"
        )
        doc_b = (
            "[Trang 1]\n"
            "Sinh học Biển Sâu được định nghĩa là ngành nghiên cứu các hệ sinh thái quanh miệng phun thủy nhiệt ở độ sâu 4000 mét.\n"
            "Vi khuẩn hóa tự dưỡng được gọi là sinh vật tổng hợp chất hữu cơ từ hydro sunfua thay vì ánh sáng mặt trời.\n"
            "Giun ống khổng lồ Riftia là loài động vật cộng sinh với vi khuẩn hóa tự dưỡng trong môi trường áp suất cực lớn.\n"
            "Áp suất thủy tĩnh chính là lực ép cột nước vượt mức 400 atm đòi hỏi màng tế bào giàu axit béo không bão hòa.\n"
            "Miệng phun thủy nhiệt được cấu tạo từ các ống khói khoáng chất phun nước nóng giàu lưu huỳnh dưới đáy đại dương.\n"
            "Chuỗi thức ăn hóa tổng hợp bao gồm vi khuẩn oxy hóa lưu huỳnh, giun ống và cua trắng không phụ thuộc quang hợp.\n"
        )
        r_a = client.post("/api/upload-pdf", files={"file": ("Quang_Luong_Tu.txt", doc_a.encode("utf-8"), "text/plain")})
        r_b = client.post("/api/upload-pdf", files={"file": ("Sinh_Hoc_Bien.txt", doc_b.encode("utf-8"), "text/plain")})
        assert r_a.status_code == 200 and r_b.status_code == 200
        realm_a = r_a.json()["realm"]["id"]
        realm_b = r_b.json()["realm"]["id"]

        # Hỏi Gauss ở Môn A
        ask_a = client.post("/api/gauss/ask", json={"question": "Mạng Quang Lượng Tử hoạt động thế nào?", "realm_id": realm_a})
        assert ask_a.status_code == 200
        reply_a = ask_a.json()["reply"]
        assert reply_a["rewardable"] is True
        assert reply_a["ai_source"]
        assert reply_a["confidence_band"] in ("high", "medium", "low")
        assert len(reply_a["citations"]) >= 1
        assert reply_a["citations"][0]["label"] == "[Trang 1]"

        # Chuyển sang Môn B (chưa có lịch sử chat) và hỏi câu nối tiếp ngắn -> KHÔNG được lẫn ngữ cảnh Môn A!
        ask_b = client.post("/api/gauss/ask", json={"question": "giải thích kĩ hơn", "realm_id": realm_b})
        assert ask_b.status_code == 200
        reply_b = ask_b.json()["reply"]
        assert "Quang Lượng Tử" not in reply_b["text"]
        assert "photon" not in reply_b["text"].lower()

    def test_quiz_metadata_and_anticheat_contract(self, isolated_app_env):
        client = isolated_app_env["client"]
        doc = (
            "[Trang 1]\n"
            "Học có giám sát được định nghĩa là phương pháp huấn luyện mô hình dựa trên tập dữ liệu đã gắn nhãn đầu vào và đầu ra.\n"
            "Tập kiểm định được gọi là tập dữ liệu tách biệt dùng để đánh giá khả năng tổng quát hóa của mô hình học máy.\n"
            "[Trang 2]\n"
            "Hàm mất mát Cross-Entropy được định nghĩa là thước đo sai lệch giữa phân phối xác suất dự đoán và nhãn thực tế.\n"
            "Thuật toán Gradient Descent chính là phương pháp tối ưu lặp cập nhật trọng số theo hướng ngược gradient của hàm mất mát.\n"
            "[Trang 3]\n"
            "Chính quy hóa L2 được gọi là kỹ thuật cộng thêm bình phương chuẩn vector trọng số vào hàm mất mát để giảm overfitting.\n"
            "Dropout là kỹ thuật vô hiệu hóa ngẫu nhiên một tỷ lệ neuron trong lúc huấn luyện nhằm tăng khả năng tổng quát hóa.\n"
            "Batch Normalization là phương pháp chuẩn hóa đầu ra của mỗi tầng theo mini-batch giúp mạng hội tụ nhanh và ổn định hơn.\n"
        )
        r_up = client.post("/api/upload-pdf", files={"file": ("ML_Pages.txt", doc.encode("utf-8"), "text/plain")})
        assert r_up.status_code == 200
        body = r_up.json()
        realm = body["realm"]
        assert realm["ai_source"]
        assert realm["confidence_band"] in ("high", "medium", "low")
        assert realm["source_excerpt"]

        q0 = realm["quiz_bank"][0]
        # Chống gian lận: không rò rỉ đáp án/lời giải trước khi trả lời
        assert "correct" not in q0
        assert "explanation" not in q0
        assert "source_excerpt" not in q0
        # Nhưng metadata minh bạch vẫn có đủ
        assert q0["confidence_level"] in ("high", "medium", "low")
        assert q0["confidence_band"] == q0["confidence_level"]
        assert 0.0 <= q0["confidence_score"] <= 1.0
        assert isinstance(q0["source_page"], int)

        # Flashcard mang metadata minh bạch
        fc0 = realm["flashcards"][0]
        assert fc0["ai_source"]
        assert fc0["confidence_band"] in ("high", "medium", "low")

        # Sau khi trả lời, server trả đầy đủ giải thích + trích dẫn + trang + độ tin cậy
        ans = client.post("/api/quiz/answer", json={"question_id": q0["id"], "selected_index": 0, "realm_id": realm["id"]})
        assert ans.status_code == 200
        adata = ans.json()
        assert "explanation" in adata
        assert "source_excerpt" in adata
        assert "source_page" in adata
        assert adata["confidence_band"] in ("high", "medium", "low")
        assert adata["ai_source"]


class TestLeanPayloadAndEnhancedCSRF:
    def test_shop_buy_returns_lean_delta_dto(self, isolated_app_env):
        client = isolated_app_env["client"]
        repo = isolated_app_env["repo"]
        full_size = len(str(repo.get_full_state("guest")))

        r = client.post("/api/shop/buy", json={"item": "fifty"})
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True
        assert "user" in data and "shop_item" in data and "inventory" in data
        assert "realms" not in data
        assert "realms" not in data.get("state", {})
        assert len(str(data)) < full_size * 0.45

    def test_light_shell_pages_and_csrf_guards(self, isolated_app_env, monkeypatch):
        client = isolated_app_env["client"]
        assert client.get("/landing").status_code == 200
        assert client.get("/login").status_code == 200

        # Sec-Fetch-Site: cross-site bị chặn 403 ngay cả khi không gửi Origin/Referer
        r_cross = client.post(
            "/api/settings/theme",
            json={"theme": "sunset"},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert r_cross.status_code == 403

        # STRICT_CSRF_HEADER=1 yêu cầu header X-Requested-With: StudyBoss-UI
        monkeypatch.setenv("STRICT_CSRF_HEADER", "1")
        r_no_hdr = client.post("/api/settings/theme", json={"theme": "sunset"})
        assert r_no_hdr.status_code == 403

        r_ok_hdr = client.post(
            "/api/settings/theme",
            json={"theme": "sunset"},
            headers={"X-Requested-With": "StudyBoss-UI"},
        )
        assert r_ok_hdr.status_code == 200

    def test_root_shows_landing_for_guest_and_dashboard_for_logged_in_user(self, isolated_app_env):
        client = isolated_app_env["client"]

        # "/" vào thẳng Thị Trấn Pixel RPG (town_prototype.html) cho cả khách lẫn tài khoản đã đăng nhập
        r_guest = client.get("/")
        assert r_guest.status_code == 200
        assert "town-canvas" in r_guest.text

        # Đăng nhập tài khoản thật -> "/" vẫn mở Thị Trấn RPG và /api/town/state trả đúng tài khoản thật
        r_login = client.post("/api/login", json={"email": "peter@studyboss.vn", "password": "studyboss123"})
        assert r_login.status_code == 200 and r_login.json()["ok"] is True

        r_auth = client.get("/")
        assert r_auth.status_code == 200
        assert "town-canvas" in r_auth.text
        st = client.get("/api/town/state").json()
        assert st["ok"] is True and st["is_guest"] is False and st["account_id"] == "peter"
