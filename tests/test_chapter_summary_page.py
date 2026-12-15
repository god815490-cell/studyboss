"""Kiểm thử trang đọc tóm tắt chương riêng GET /realm/{realm_id}/chapter/{node_id} (Chống IDOR + Persistence)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import database
import dependencies
from main import app
from repositories.sqlite_repo import SqliteDataRepository


def _sample_multi_chapter_doc() -> str:
    return "\n\n".join([
        "[Trang 1]\nChương 1: Khái niệm Giới hạn\nGiới hạn hàm số được định nghĩa là giá trị mà $f(x)$ tiến tới khi $x \\to a$. "
        "Công thức chuẩn: $\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1$.",
        "[Trang 2]\nHàm số liên tục là hàm thỏa mãn $\\lim_{x \\to a} f(x) = f(a)$.",
        "[Trang 3]\nChương 2: Đạo hàm Hàm hợp\nQuy tắc chuỗi được định nghĩa là $[f(g(x))]' = f'(g(x)) \\cdot g'(x)$. "
        "Đạo hàm hàm mũ bao gồm công thức $(e^u)' = u' \\cdot e^u$.",
        "[Trang 4]\nVi phân bậc nhất là biểu thức $df = f'(x)\\,dx$.",
        "[Trang 5]\nChương 3: Tích phân Từng phần\nTích phân từng phần chính là công thức $\\int u\\,dv = u\\cdot v - \\int v\\,du$. "
        "Định lý Newton Leibniz là công thức $\\int_a^b f(x)\\,dx = F(b) - F(a)$.",
    ])


@pytest.fixture()
def isolated_app(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "chapter_summary_page_test.db"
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

    return TestClient(app), repo


def test_chapter_summary_page_200_navigation_and_realm_links(isolated_app):
    """GET /realm/{realm_id}/chapter/{node_id} trả 200 cho chủ sở hữu, đúng tiêu đề & link điều hướng."""
    client, _ = isolated_app
    doc = _sample_multi_chapter_doc()

    up = client.post(
        "/api/upload-pdf",
        files={"file": ("Giai_Tich_Tom_Tat.txt", doc.encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200, up.text
    realm = up.json()["realm"]
    realm_id = realm["id"]
    nodes = realm["nodes"]
    assert len(nodes) == 3

    ch1, ch2, ch3 = nodes[0], nodes[1], nodes[2]

    # Kiểm tra trang /realm có link trực tiếp sang trang tóm tắt chương
    realm_html = client.get(f"/realm?id={realm_id}")
    assert realm_html.status_code == 200
    assert f'/realm/{realm_id}/chapter/{ch2["id"]}' in realm_html.text

    # Mở trang đọc riêng của Chương 2
    resp = client.get(f"/realm/{realm_id}/chapter/{ch2['id']}")
    assert resp.status_code == 200
    html = resp.text
    assert ch2["name"] in html
    assert "01 // TỔNG QUAN" in html
    assert "02 // NỘI DUNG TÓM TẮT CHI TIẾT" in html
    assert "02A // KHÁI NIỆM" in html
    assert "02B // HỆ THỐNG CÔNG THỨC CẦN NHỚ" in html
    assert "03 // ĐIỂM CỐT LÕI CẦN NHỚ" in html
    assert "04 // LƯU Ý" in html
    assert "05 // NGUỒN ĐỐI CHIẾU TRONG TÀI LIỆU" in html
    assert len(ch2.get("concepts") or []) >= 1
    assert len(ch2.get("formulas") or []) >= 1
    assert f'/realm?id={realm_id}' in html
    assert f'/realm/{realm_id}/chapter/{ch1["id"]}' in html
    assert f'/realm/{realm_id}/chapter/{ch3["id"]}' in html
    assert f'/quiz?realm_id={realm_id}' in html
    assert f'/boss?boss_id={ch2["boss_id"]}' in html
    # Không rò rỉ CDN ngoài
    assert "cdn.tailwindcss.com" not in html
    assert "cdn.jsdelivr.net" not in html


def test_chapter_summary_page_blocks_idor_with_404(isolated_app):
    """User B gọi GET /realm/{realm_id}/chapter/{node_id} của User A phải nhận HTTP 404."""
    client_a, _ = isolated_app
    login_a = client_a.post("/api/login", json={"email": "peter@studyboss.vn", "password": "studyboss123"})
    assert login_a.status_code == 200

    up = client_a.post(
        "/api/upload-pdf",
        files={"file": ("Rieng_Tu_Peter.txt", _sample_multi_chapter_doc().encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200
    realm = up.json()["realm"]
    realm_id = realm["id"]
    node_id = realm["nodes"][0]["id"]

    # Chủ sở hữu (Peter) truy cập thành công -> 200
    ok_resp = client_a.get(f"/realm/{realm_id}/chapter/{node_id}")
    assert ok_resp.status_code == 200

    # User B (Linh) truy cập vào chương của Peter -> 404 chống IDOR
    client_b = TestClient(app)
    login_b = client_b.post("/api/login", json={"email": "linh@studyboss.vn", "password": "studyboss123"})
    assert login_b.status_code == 200

    idor_resp = client_b.get(f"/realm/{realm_id}/chapter/{node_id}")
    assert idor_resp.status_code == 404

    # Node không tồn tại -> 404
    not_found = client_a.get(f"/realm/{realm_id}/chapter/999999")
    assert not_found.status_code == 404


def test_post_summary_persists_and_renders_on_subsequent_get(isolated_app):
    """POST /api/realms/{realm_id}/nodes/{node_id}/summary lưu SQLite để lần GET sau hiển thị trực tiếp."""
    client, _ = isolated_app
    up = client.post(
        "/api/upload-pdf",
        files={"file": ("Giai_Tich_Cache.txt", _sample_multi_chapter_doc().encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200
    realm = up.json()["realm"]
    realm_id = realm["id"]
    ch3 = realm["nodes"][2]  # Chương 3: Tích phân Từng phần (Trang 5)
    node_id = ch3["id"]

    post_resp = client.post(
        f"/api/realms/{realm_id}/nodes/{node_id}/summary",
        json={"force_refresh": False},
    )
    assert post_resp.status_code == 200, post_resp.text
    payload = post_resp.json()
    assert payload["ok"] is True
    assert payload["detailed_summary"].strip() != ""
    assert "Tích phân" in payload["detailed_summary"] or "Newton" in payload["detailed_summary"]
    assert isinstance(payload["concepts"], list) and len(payload["concepts"]) >= 1
    assert isinstance(payload["formulas"], list) and len(payload["formulas"]) >= 1
    assert any("$$" in f["expression"] for f in payload["formulas"])

    # Lần GET sau phải render trực tiếp nội dung đã lưu từ SQLite
    get_resp = client.get(f"/realm/{realm_id}/chapter/{node_id}")
    assert get_resp.status_code == 200
    assert payload["summary_source"] in get_resp.text
    assert "Newton" in get_resp.text or "Tích phân từng phần" in get_resp.text
    assert "02A // KHÁI NIỆM" in get_resp.text
    assert "02B // HỆ THỐNG CÔNG THỨC CẦN NHỚ" in get_resp.text
