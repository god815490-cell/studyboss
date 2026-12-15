"""Regression tests khóa chặt toàn bộ 6 lỗi P0 & các lỗi P1 cốt lõi từ FINAL_AUDIT_REPORT.md."""

import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import database
import main
from core.security import normalize_math_text, parse_llm_json_safe
from gateways.quiz_quality_gate import check_latex_balanced, repair_latex_delimiters
from repositories.sqlite_repo import SqliteDataRepository


@pytest.fixture()
def audit_client(tmp_path, monkeypatch):
    db_file = tmp_path / "audit_regression.db"
    monkeypatch.setenv("STUDYBOSS_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MODE", "0")
    repo = SqliteDataRepository(db_file)
    repo.init_schema(force_reset=True)

    monkeypatch.setattr(database, "default_repo", repo)
    import dependencies
    monkeypatch.setattr(dependencies.get_auth_service(), "repo", repo)
    monkeypatch.setattr(dependencies.gameplay_service, "repo", repo)
    monkeypatch.setattr(dependencies.study_service, "repo", repo)
    monkeypatch.setattr(dependencies.study_service.tutor_service, "repo", repo)
    monkeypatch.setattr(dependencies.tutor_service, "repo", repo)
    monkeypatch.setattr(main, "default_repo", repo)

    with TestClient(main.app, raise_server_exceptions=False) as client:
        yield client, repo, db_file


class TestP0Regressions:
    def test_p0_1_whitespace_inputs_return_422_never_500(self, audit_client):
        client, _, _ = audit_client

        # Account create với full_name toàn khoảng trắng -> 422 (trước đây crash HTTP 500)
        r_acc = client.post(
            "/api/account/create",
            json={"full_name": "   ", "password": "password123"},
        )
        assert r_acc.status_code == 422

        # Calendar add với title toàn khoảng trắng -> 422
        r_cal = client.post(
            "/api/calendar/add",
            json={"day_index": 0, "title": "   ", "time": "20:00"},
        )
        assert r_cal.status_code == 422

        # Gauss ask với question toàn khoảng trắng -> 422
        r_gauss = client.post("/api/gauss/ask", json={"question": "   "})
        assert r_gauss.status_code == 422

    def test_p0_2_nonexistent_boss_and_realm_return_404_and_zero_bosses_no_500(self, audit_client):
        client, repo, _ = audit_client

        # Nonexistent boss_id -> 404 (không fallback reset nhầm boss khác)
        r_boss = client.post(
            "/api/boss/action",
            json={"action": "reset", "boss_id": "nonexistent-boss-xyz"},
        )
        assert r_boss.status_code == 404

        # Nonexistent realm_id trong regenerate-realm -> 404 (không ghi đè realm khác)
        r_regen = client.post(
            "/api/ai/regenerate-realm",
            json={"realm_id": "nonexistent-realm-xyz", "topic": "test"},
        )
        assert r_regen.status_code == 404

        # Xóa sạch toàn bộ boss_progress của guest -> gọi /api/boss/action trả 404 (không crash dict(None) 500)
        with repo.atomic_transaction() as (_, cur):
            cur.execute("DELETE FROM boss_progress WHERE account_id = 'guest'")
        r_zero_boss = client.post(
            "/api/boss/action",
            json={"action": "reset", "boss_id": "dragon"},
        )
        assert r_zero_boss.status_code == 404

    def test_p0_3_csrf_origin_guard_supports_cloudflare_tunnel_forwarded_host(self, audit_client):
        client, _, _ = audit_client

        # Mô phỏng Cloudflare Tunnel / HTTPS Reverse Proxy: Host là 127.0.0.1:8000, X-Forwarded-Host là public domain
        r_tunnel_ok = client.post(
            "/api/settings/theme",
            json={"theme": "night"},
            headers={
                "Host": "127.0.0.1:8000",
                "Origin": "https://studyboss-demo.trycloudflare.com",
                "X-Forwarded-Host": "studyboss-demo.trycloudflare.com",
                "X-Forwarded-Proto": "https",
            },
        )
        assert r_tunnel_ok.status_code == 200

        # Origin giả mạo không khớp cả Host lẫn X-Forwarded-Host -> vẫn bị chặn 403
        r_tunnel_evil = client.post(
            "/api/settings/theme",
            json={"theme": "night"},
            headers={
                "Host": "127.0.0.1:8000",
                "Origin": "https://evil-attacker.example",
                "X-Forwarded-Host": "studyboss-demo.trycloudflare.com",
                "X-Forwarded-Proto": "https",
            },
        )
        assert r_tunnel_evil.status_code == 403

    def test_p0_4_latex_escaped_braces_currency_and_cases_double_backslash(self):
        # \left\{ ... \right. không bị thêm dấu } thừa
        expr_set = r"$$\left\{ x \in \mathbb{R} \mid x > 0 \right.$$"
        assert normalize_math_text(expr_set) == expr_set
        assert check_latex_balanced(expr_set) is True
        assert repair_latex_delimiters(expr_set) == expr_set

        # Tiền tệ dạng $50 không bị gắn $ cuối câu thành khối toán
        currency_prefix = "Chi phí khóa học là $50 mỗi tháng."
        fixed_currency = normalize_math_text(currency_prefix)
        assert not fixed_currency.endswith("$")
        assert r"\$50" in fixed_currency
        assert check_latex_balanced(fixed_currency) is True

        # \begin{cases} với \\\sin(x) không bị phá dấu xuống dòng \\
        cases_expr = r"$$f(x) = \begin{cases} x^2 \\\sin(x) \end{cases}$$"
        assert normalize_math_text(cases_expr) == cases_expr

        # \ne bị tách dòng thành \n + e phải khôi phục về \ne
        broken_ne = "$x \ne 0$"
        assert normalize_math_text(broken_ne) == r"$x \ne 0$"

    def test_p0_5_parse_llm_json_safe_handles_single_backslash_latex_and_wrapper_text(self):
        raw = 'Đây là kết quả:\n```json\n{"text": "Tính $\\sin(x) + \\sqrt{x} + \\alpha$", "ok": true}\n```'
        # Biến \\sin thành single-backslash \sin giống hệt đầu ra lỗi của LLM
        single_bs = raw.replace("\\\\sin", "\\sin").replace("\\\\sqrt", "\\sqrt").replace("\\\\alpha", "\\alpha")
        parsed = parse_llm_json_safe(single_bs)
        assert parsed["ok"] is True
        assert r"\sin(x)" in parsed["text"]
        assert r"\sqrt{x}" in parsed["text"]
        assert r"\alpha" in parsed["text"]


class TestP1HardeningRegressions:
    def test_theme_ownership_blocks_unowned_paid_theme(self, audit_client):
        client, _, _ = audit_client
        # guest chưa mua th_emerald (350 vàng) -> 403
        r_denied = client.post("/api/settings/theme", json={"theme": "emerald"})
        assert r_denied.status_code == 403
        # night miễn phí -> 200
        r_free = client.post("/api/settings/theme", json={"theme": "night"})
        assert r_free.status_code == 200

    def test_sqlite_indexes_and_synchronous_normal(self, audit_client):
        _, repo, _ = audit_client
        conn = repo.get_conn()
        try:
            sync_mode = conn.execute("PRAGMA synchronous;").fetchone()[0]
            # 1 == NORMAL in SQLite
            assert sync_mode == 1
            plan = [
                dict(r)["detail"]
                for r in conn.execute(
                    "EXPLAIN QUERY PLAN SELECT id FROM accounts WHERE LOWER(email) = ?",
                    ("peter@studyboss.vn",),
                ).fetchall()
            ]
            assert any("idx_accounts_email_lower" in step for step in plan)
        finally:
            repo._close_conn(conn)


class TestEphemeralGuestMode:
    def test_unauthenticated_browser_gets_ephemeral_session_isolated_and_cleared_on_close(self, audit_client):
        _, repo, _ = audit_client
        sample_doc = (
            "Đại số tuyến tính được định nghĩa là nhánh toán học nghiên cứu về không gian vector và ánh xạ tuyến tính.\n"
            "Ma trận khả nghịch được gọi là ma trận vuông có định thức khác không và tồn tại ma trận nghịch đảo.\n"
            "Giá trị riêng là đại lượng vô hướng thỏa mãn phương trình đặc trưng của biến đổi tuyến tính.\n"
            "Hệ phương trình tuyến tính bao gồm nhiều phương trình bậc nhất với nhiều ẩn số liên kết nhau.\n"
            "Định thức của ma trận chính là giá trị đặc trưng phản ánh tỷ lệ biến đổi thể tích không gian.\n"
        )

        # Trình duyệt A chưa đăng nhập -> nhận cookie phiên tạm (KHÔNG có Max-Age/Expires)
        with TestClient(main.app, base_url="http://127.0.0.1:8000") as browser_a, \
             TestClient(main.app, base_url="http://127.0.0.1:8000") as browser_b:
            r_a0 = browser_a.get("/dashboard")
            assert r_a0.status_code == 200
            set_cookie_a = r_a0.headers.get("set-cookie", "")
            assert "studyboss_guest_session=" in set_cookie_a
            assert "Max-Age=" not in set_cookie_a and "Expires=" not in set_cookie_a

            # Trình duyệt A tải tài liệu lên trong phiên tạm
            r_up = browser_a.post(
                "/api/upload-pdf",
                files={"file": ("Dai_So_Tam.txt", sample_doc.encode("utf-8"), "text/plain")},
            )
            assert r_up.status_code == 200
            assert "Dai So Tam" in browser_a.get("/dashboard").text

            # Trình duyệt B (khách khác chưa đăng nhập) hoàn toàn tách biệt, không thấy file của A
            assert "Dai So Tam" not in browser_b.get("/dashboard").text

            # Khách tạm không xuất hiện trên bảng xếp hạng công khai
            lb_ids = [p["id"] for p in repo.get_full_state("peter")["leaderboard"]]
            assert all(not pid.startswith("guest_") for pid in lb_ids)

            # Khi đóng trình duyệt A (tạo phiên trình duyệt mới không còn session cookie) -> quay lại trạng thái sạch
            with TestClient(main.app, base_url="http://127.0.0.1:8000") as browser_a_reopened:
                assert "Dai So Tam" not in browser_a_reopened.get("/dashboard").text

            # Khi đăng nhập tài khoản thật -> dữ liệu lưu bền vững vào SQLite & phiên tạm bị dọn
            r_login = browser_a.post(
                "/api/login",
                json={"email": "peter@studyboss.vn", "password": "studyboss123"},
            )
            assert r_login.status_code == 200
            assert "studyboss_session=" in r_login.headers.get("set-cookie", "")
            assert "Max-Age=" in r_login.headers.get("set-cookie", "")

        # Dọn sạch phiên tạm khi tắt server -> không còn bản ghi guest_* trong DB, tài khoản thật vẫn nguyên vẹn
        repo.cleanup_ephemeral_guests()
        conn = repo.get_conn()
        try:
            ephemeral_left = conn.execute("SELECT COUNT(*) FROM accounts WHERE id LIKE 'guest_%'").fetchone()[0]
            assert ephemeral_left == 0
            assert conn.execute("SELECT 1 FROM accounts WHERE id = 'peter'").fetchone() is not None
        finally:
            repo._close_conn(conn)
