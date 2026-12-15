"""Kiểm thử chia chương động (2..20 chương) và tóm tắt chương theo yêu cầu (Cache DB + chống IDOR)."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import database
import dependencies
from gateways.document_extractor import DefaultDocumentExtractor, extract_document_chapters
from main import app
from repositories.sqlite_repo import SqliteDataRepository


def _build_seven_chapter_doc() -> str:
    """Tạo tài liệu học thuật 14 trang với đúng 7 chương rõ ràng, mỗi chương 2 trang."""
    chapters_data = [
        (
            "Chương 1: Hàm số và Giới hạn",
            "Giới hạn hàm số được định nghĩa là giá trị mà $f(x)$ tiến tới khi $x \\to a$. "
            "Công thức giới hạn cơ bản: $\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1$.",
            "Hàm số liên tục là hàm thỏa mãn $\\lim_{x \\to a} f(x) = f(a)$ tại điểm khảo sát.",
        ),
        (
            "Chương 2: Đạo hàm và Vi phân",
            "Đạo hàm được định nghĩa là giới hạn tỷ số gia số $f'(x) = \\lim_{h \\to 0} \\frac{f(x+h)-f(x)}{h}$. "
            "Quy tắc chuỗi bao gồm công thức $[f(g(x))]' = f'(g(x)) \\cdot g'(x)$.",
            "Vi phân bậc nhất của hàm số là biểu thức $df = f'(x)\\,dx$ dùng để xấp xỉ tuyến tính.",
        ),
        (
            "Chương 3: Ứng dụng Đạo hàm",
            "Quy tắc L'Hôpital áp dụng cho dạng vô định $\\frac{0}{0}$ hoặc $\\frac{\\infty}{\\infty}$ bằng $\\lim \\frac{f'(x)}{g'(x)}$.",
            "Điểm cực trị là điểm mà đạo hàm triệt tiêu hoặc không xác định và đổi dấu qua điểm đó.",
        ),
        (
            "Chương 4: Nguyên hàm và Tích phân bất định",
            "Nguyên hàm được định nghĩa là hàm $F(x)$ thỏa mãn $F'(x) = f(x)$ trên khoảng xác định.",
            "Tích phân từng phần bao gồm công thức $\\int u\\,dv = u\\cdot v - \\int v\\,du$ với thứ tự ưu tiên chọn $u$.",
        ),
        (
            "Chương 5: Tích phân xác định",
            "Định lý cơ bản Newton Leibniz chính là công thức $\\int_a^b f(x)\\,dx = F(b) - F(a)$.",
            "Tích phân suy rộng là tích phân có cận vô cực hoặc hàm dưới dấu tích phân không bị chặn.",
        ),
        (
            "Chương 6: Ứng dụng Tích phân",
            "Diện tích hình phẳng được định nghĩa là $S = \\int_a^b |f(x) - g(x)|\\,dx$ trên đoạn $[a, b]$.",
            "Thể tích khối tròn xoay bao gồm công thức $V = \\pi \\int_a^b [f(x)]^2\\,dx$ quanh trục $Ox$.",
        ),
        (
            "Chương 7: Chuỗi số và Chuỗi lũy thừa",
            "Chuỗi số hội tụ được định nghĩa là chuỗi có dãy tổng riêng $S_n$ hội tụ về giới hạn hữu hạn.",
            "Tiêu chuẩn D'Alembert là phép kiểm tra tỷ số $L = \\lim_{n \\to \\infty} \\left|\\frac{a_{n+1}}{a_n}\\right| < 1$.",
        ),
    ]
    parts = []
    page_no = 1
    for title, p1_body, p2_body in chapters_data:
        parts.append(f"[Trang {page_no}]\n{title}\n{p1_body}")
        page_no += 1
        parts.append(f"[Trang {page_no}]\n{p2_body}")
        page_no += 1
    return "\n\n".join(parts)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch):
    """Môi trường SQLite tách biệt cho từng test (Offline mode xác định, không gọi mạng)."""
    db_file = tmp_path / "dynamic_chapters_test.db"
    repo = SqliteDataRepository(db_file)
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "default_repo", repo)
    monkeypatch.setattr(dependencies.study_service, "repo", repo)
    monkeypatch.setattr(dependencies.study_service.tutor_service, "repo", repo)
    monkeypatch.setattr(dependencies.gameplay_service, "repo", repo)
    monkeypatch.setattr(dependencies.auth_service, "repo", repo)
    monkeypatch.setattr(dependencies.calendar_service, "repo", repo)
    monkeypatch.setenv("AI_PROVIDER", "offline")

    dependencies.upload_rate_limiter._hits.clear()
    dependencies.ai_rate_limiter._hits.clear()
    dependencies.auth_rate_limiter._hits.clear()

    client = TestClient(app)
    yield client, repo


def test_extract_document_chapters_priorities():
    """Kiểm tra cả 3 mức ưu tiên của extract_document_chapters (Outline, Heading, Cụm trang)."""
    # Ưu tiên 1: Outline / PDF Bookmarks có 9 chương -> ra đủ 9 chương
    pages_90 = [(i, f"Nội dung trang {i}") for i in range(1, 91)]
    outline_9 = [{"title": f"Chapter {k}: Topic {k}", "page": (k - 1) * 10 + 1, "level": 1} for k in range(1, 10)]
    ch_outline = extract_document_chapters(pages_90, outline=outline_9)
    assert len(ch_outline) == 9
    assert ch_outline[0]["page_start"] == 1
    assert ch_outline[-1]["page_end"] == 90
    assert [c["order_index"] for c in ch_outline] == list(range(1, 10))

    # Ưu tiên 2: Quét tiêu đề cấp chương (12 chương) -> ra đủ 12 chương
    pages_12 = [(i, f"Chương {i}: Chủ đề lớn {i}\nĐịnh nghĩa cốt lõi của chương {i}.") for i in range(1, 13)]
    ch_heading = extract_document_chapters(pages_12, outline=[])
    assert len(ch_heading) == 12
    assert ch_heading[0]["page_start"] == 1
    assert ch_heading[-1]["page_end"] == 12

    # Ưu tiên 3: Không có tiêu đề rõ (30 trang) -> tự chia theo cụm trang, KHÔNG ép cứng 4
    pages_30 = [(i, f"Đoạn văn bản thuần không có tiêu đề chương ở trang {i}.") for i in range(1, 31)]
    ch_cluster = extract_document_chapters(pages_30, outline=[])
    assert 2 <= len(ch_cluster) <= 20
    assert len(ch_cluster) != 4
    assert ch_cluster[0]["page_start"] == 1
    assert ch_cluster[-1]["page_end"] == 30


def test_upload_seven_chapters_creates_exact_seven_nodes_and_renders_pages(isolated_env):
    """Tài liệu 7 chương upload phải tạo đúng 7 realm_nodes (không cắt/gộp về 4) và /realm, /map trả 200."""
    client, repo = isolated_env
    doc_text = _build_seven_chapter_doc()

    # Kiểm tra trực tiếp extractor
    meta = DefaultDocumentExtractor().extract("Giai_tich_7_chuong.txt", doc_text.encode("utf-8"))
    assert len(meta["chapters"]) == 7
    assert meta["chapters"][0]["page_start"] == 1
    assert meta["chapters"][-1]["page_end"] == 14

    # Upload qua API thật
    resp = client.post(
        "/api/upload-pdf",
        files={"file": ("Giai_tich_7_chuong.txt", doc_text.encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True

    realm = body["realm"]
    nodes = realm["nodes"]
    assert len(nodes) == 7, f"Kỳ vọng đúng 7 chương nhưng nhận {len(nodes)}"

    # Kiểm tra page_start..page_end tăng dần và phủ hết 1..14, không chương nào rỗng tóm tắt nền
    prev_start = 0
    for idx, n in enumerate(nodes, start=1):
        assert n["num"] == idx
        assert n["page_start"] >= prev_start
        assert n["page_start"] <= n["page_end"]
        assert n["chapter_summary"].strip() != ""
        prev_start = n["page_start"]
    assert nodes[0]["page_start"] == 1
    assert nodes[-1]["page_end"] == 14

    # Kiểm tra /realm và /map render HTTP 200 mượt mà với 7 chương
    realm_page = client.get(f"/realm?id={realm['id']}")
    assert realm_page.status_code == 200
    assert "Ch.7" in realm_page.text
    assert "Tr. 13–14" in realm_page.text
    assert "ĐỌC TÓM TẮT CHƯƠNG" in realm_page.text

    map_page = client.get(f"/map?realm_id={realm['id']}")
    assert map_page.status_code == 200
    assert "7 CHƯƠNG" in map_page.text
    assert "Ch.7" in map_page.text


def test_chapter_summary_endpoint_persistence_cache_and_idor(isolated_env):
    """POST /api/realms/{realm_id}/nodes/{node_id}/summary: sinh tóm tắt thật, cache DB ở lần 2, chặn IDOR User B."""
    client, repo = isolated_env
    doc_text = _build_seven_chapter_doc()

    # Đăng nhập User A (peter)
    login_a = client.post(
        "/api/login",
        json={"email": "peter@studyboss.vn", "password": "studyboss123"},
    )
    assert login_a.status_code == 200

    up = client.post(
        "/api/upload-pdf",
        files={"file": ("Giai_tich_Peter.txt", doc_text.encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200
    realm = up.json()["realm"]
    realm_id = realm["id"]
    node_5 = realm["nodes"][4]  # Chương 5: Tích phân xác định (Trang 9-10)
    node_id = node_5["id"]
    assert node_5["page_start"] == 9
    assert node_5["page_end"] == 10

    # Lần gọi 1: Sinh tóm tắt và lưu vĩnh viễn vào SQLite (cached=False)
    r1 = client.post(
        f"/api/realms/{realm_id}/nodes/{node_id}/summary",
        json={"force_refresh": False},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["ok"] is True
    assert d1["cached"] is False
    assert d1["detailed_summary"].strip() != ""
    assert len(d1["concepts"]) >= 1
    assert len(d1["formulas"]) >= 1
    assert len(d1["key_points"]) >= 1
    assert any("Trang 9" in c or "Trang 10" in c for c in d1["citations"])
    assert "Newton" in d1["detailed_summary"] or "Tích phân" in d1["detailed_summary"]

    # Lần gọi 2 (force_refresh=False): Phải trả ngay từ DB cache, KHÔNG gọi lại LLM
    with patch.object(
        dependencies.study_service.ai_gateway,
        "summarize_chapter",
        side_effect=AssertionError("Không được gọi lại LLM khi đã có cache DB!"),
    ):
        r2 = client.post(
            f"/api/realms/{realm_id}/nodes/{node_id}/summary",
            json={"force_refresh": False},
        )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["ok"] is True
    assert d2["cached"] is True
    assert d2["detailed_summary"] == d1["detailed_summary"]
    assert d2["concepts"] == d1["concepts"]
    assert d2["formulas"] == d1["formulas"]

    # Chống IDOR: User B (linh) gọi vào chương của User A (peter) phải nhận 404
    client_b = TestClient(app)
    login_b = client_b.post(
        "/api/login",
        json={"email": "linh@studyboss.vn", "password": "studyboss123"},
    )
    assert login_b.status_code == 200

    idor_resp = client_b.post(
        f"/api/realms/{realm_id}/nodes/{node_id}/summary",
        json={"force_refresh": False},
    )
    assert idor_resp.status_code == 404
    assert idor_resp.json()["ok"] is False
