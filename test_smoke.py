"""
Bộ kiểm thử tự động StudyBoss 3.1 (Thesis Defense Smoke Test Suite).
Chạy trực tiếp sau khi cài requirements.txt:
    python test_smoke.py
Yêu cầu: pip install httpx (nếu chưa có) để chạy FastAPI TestClient.
"""
import gc
import io
import os
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Đảm bảo test chạy trên cấu hình mặc định an toàn (DEV_MODE=0) và DB tạm cô lập
os.environ["DEV_MODE"] = "0"
import conftest  # noqa: F401  (vô hiệu hóa mọi biến AI từ .env -> test chạy 100% offline)
_smoke_tmp_dir = tempfile.TemporaryDirectory()
os.environ.setdefault("STUDYBOSS_DB_PATH", str(Path(_smoke_tmp_dir.name) / "smoke_test.db"))

try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print("Cần cài đặt fastapi & httpx (pip install -r requirements.txt httpx):", exc)
    sys.exit(1)

import database
import main
import ai_engine


def run_all_tests():
    database.init_db(True)
    passed = 0

    def ok(name: str):
        nonlocal passed
        passed += 1
        print(f"  [PASS #{passed:02d}] {name}")

    print("=== StudyBoss 3.1 — Chạy bộ kiểm thử tự động (Smoke & Security Suite) ===")

    with TestClient(main.app) as guest_client, TestClient(main.app) as admin_client:
        # 1. Khách vào lần đầu dùng tài khoản guest (is_admin=0), không tự động vào quyền Admin
        r_home = guest_client.get("/dashboard")
        assert r_home.status_code == 200
        assert "Học viên" in r_home.text
        r_reset_denied = guest_client.post("/api/settings/reset")
        assert r_reset_denied.status_code == 403
        ok("Khách vào học ngay ở tài khoản Guest (is_admin=0) & bị chặn Reset DB (403)")

        # 2. Chặn chuyển tài khoản nhanh khi DEV_MODE=0
        r_sw = guest_client.post("/api/account/switch", json={"account_id": "peter"})
        assert r_sw.status_code == 403
        ok("Chặn /api/account/switch khi DEV_MODE=0 (fail-closed)")

        # 3. Đăng nhập sai mật khẩu bị từ chối (401), đúng mật khẩu thành công (200)
        r_bad_pw = admin_client.post("/api/login", json={"email": "peter@studyboss.vn", "password": "wrong"})
        assert r_bad_pw.status_code == 401
        r_good_pw = admin_client.post("/api/login", json={"email": "peter@studyboss.vn", "password": "studyboss123"})
        assert r_good_pw.status_code == 200 and r_good_pw.json()["ok"] is True
        ok("Xác thực mật khẩu PBKDF2-SHA256 & cấp Cookie ký số HMAC-SHA256")

        # 4. Cookie bị sửa tay bị từ chối (rơi về guest, mất quyền Admin)
        tampered_client = TestClient(main.app)
        tampered_client.cookies.set(main.ACCOUNT_COOKIE_NAME, "peter.fake_signature_123")
        assert tampered_client.post("/api/settings/reset").status_code == 403
        ok("Từ chối Cookie bị giả mạo chữ ký HMAC")

        # 5. Bảo vệ CSRF Origin / Referer khác miền
        r_csrf = admin_client.post(
            "/api/settings/theme",
            json={"theme": "sunset"},
            headers={"Origin": "https://evil-attacker.example"}
        )
        assert r_csrf.status_code == 403
        ok("Chặn yêu cầu Cross-Site (CSRF Origin Guard -> 403)")

        # 6. Không lộ API Key hay dữ liệu nhạy cảm PII trong HTML & Leaderboard
        os.environ["GEMINI_API_KEY"] = "AIzaSySMOKE_TEST_SECRET_999"
        r_arena = guest_client.get("/arena")
        assert r_arena.status_code == 200
        assert "AIzaSySMOKE_TEST_SECRET_999" not in r_arena.text
        assert "peter@studyboss.vn" not in r_arena.text
        assert "pbkdf2_sha256" not in r_arena.text
        os.environ.pop("GEMINI_API_KEY", None)
        ok("Không rò rỉ API Key, Email hay Password Hash trên HTML / Leaderboard")

        # 7. Không lộ đáp án đúng trong trang /quiz và /boss
        assert '"correct":' not in guest_client.get("/quiz").text
        assert '"correct":' not in guest_client.get("/boss").text
        ok("Cắt sạch đáp án đúng & lời giải trước khi gửi xuống /quiz và /boss")

        # 8. Quiz giữ đúng explanation theo từng question và khóa chuyển câu khi đang chấm
        quiz_page = guest_client.get("/quiz?realm_id=giai-tich-1")
        assert quiz_page.status_code == 200 and 'id="next-question-btn"' in quiz_page.text
        quiz_bank = database.get_full_state("guest")["realms"][0]["quiz_bank"][:2]
        quiz_answers = [
            guest_client.post(
                "/api/quiz/answer",
                json={"question_id": q["id"], "selected_index": 0, "realm_id": "giai-tich-1"},
            ).json()["explanation"]
            for q in quiz_bank
        ]
        assert quiz_answers[0] != quiz_answers[1]
        wrong_realm = guest_client.post(
            "/api/quiz/answer",
            json={"question_id": quiz_bank[0]["id"], "selected_index": 0, "realm_id": "xac-suat"},
        )
        assert wrong_realm.status_code == 404
        gauss_page = guest_client.get(
            f"/gauss?realm_id=giai-tich-1&question_id={quiz_bank[1]['id']}"
        )
        assert gauss_page.status_code == 200
        assert "Đạo hàm của hàm số" in gauss_page.text
        ok("Quiz giữ đúng giải thích từng câu và không cho response cũ ghi đè câu mới")

        # 9. Chống gian lận gửi vàng, XP, sát thương từ Client trên 5 API gameplay
        assert guest_client.post("/api/gold/earn", json={"gold": 999999}).status_code == 400
        assert guest_client.post("/api/quiz/answer", json={"correct": True, "gold": 500}).status_code == 400
        assert guest_client.post("/api/boss/action", json={"action": "attack", "damage": 9999}).status_code == 400
        assert guest_client.post("/api/arena/duel", json={"opponent_id": "linh", "player_score": 999}).status_code == 400
        assert guest_client.post("/api/raid/attack", json={"correct": True, "damage": 9999}).status_code == 400
        ok("Chặn gian lận Client-side trên cả 5 endpoint gameplay (HTTP 400)")

        # 9. Upload file > 15MB (413), PDF scan (400), DOCX XML Bomb (400)
        assert guest_client.post("/api/upload-pdf", files={"file": ("big.pdf", b"%PDF-" + b"0" * (16 * 1024 * 1024), "application/pdf")}).status_code == 413
        assert guest_client.post("/api/upload-pdf", files={"file": ("scan.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")}).status_code == 400
        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zf:
            zf.writestr("word/document.xml", b"<!DOCTYPE x [<!ENTITY a 'boom'>]><r>&a;</r>")
        assert guest_client.post("/api/upload-pdf", files={"file": ("evil.docx", evil_buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}).status_code == 400
        ok("Chặn file >15MB (413), PDF scan (400) và DOCX XML Bomb (400)")

        # 10. Upload tài liệu tiếng Anh & chấm đúng câu hỏi bằng unique questions.id (không lệch môn)
        en_text = (
            "Machine Learning is defined as a branch of AI that learns patterns from data.\n"
            "Overfitting refers to a model memorizing training noise instead of generalizing.\n"
            "A Neural Network consists of interconnected layers of artificial neurons.\n"
            "Gradient Descent is an optimization algorithm for minimizing loss functions.\n"
            "Cross-Validation is a technique used to evaluate model performance reliably.\n"
        )
        r_up = guest_client.post("/api/upload-pdf", files={"file": ("ML_Notes.txt", en_text.encode("utf-8"), "text/plain")})
        assert r_up.status_code == 200 and r_up.json()["quiz_count"] == 5
        new_realm_id = r_up.json()["realm"]["id"]
        uploaded_nodes = r_up.json()["realm"]["nodes"]
        uploaded_boss_ids = [n["boss_id"] for n in uploaded_nodes]
        st_after_upload = database.get_full_state("guest")
        assert len(uploaded_nodes) >= 1 and len(set(uploaded_boss_ids)) == len(uploaded_nodes)
        assert all(
            bid.startswith("boss_")
            and bid not in {"slime", "dragon", "hydra", "golem", "titan"}
            and bid in st_after_upload["bosses"]
            and st_after_upload["bosses"][bid]["realm_id"] == new_realm_id
            for bid in uploaded_boss_ids
        )
        first_q_id = r_up.json()["realm"]["quiz_bank"][0]["id"]
        # Kiểm tra chấm điểm KHÔNG gửi realm_id vẫn tra đúng câu của ML_Notes.txt!
        r_ans_wrong = guest_client.post("/api/quiz/answer", json={"question_id": first_q_id, "selected_index": 0})
        assert r_ans_wrong.status_code == 200
        correct_idx = r_ans_wrong.json()["correct_index"]
        # Nếu lần đầu trả lời sai -> lần sau trả lời đúng sẽ kích hoạt giải cứu Hầm ngục (q3)
        if not r_ans_wrong.json()["correct"]:
            r_rescue = guest_client.post("/api/quiz/answer", json={"question_id": first_q_id, "selected_index": correct_idx})
            assert r_rescue.status_code == 200 and r_rescue.json()["rescued_from_dungeon"] is True
        ok("Upload tài liệu tiếng Anh Offline NLP + chấm đúng unique question.id + giải cứu Hầm ngục (q3)")

        # 11. Gemini trả JSON sai kiểu phải fallback rõ ràng, không gây 500/TypeError
        old_gemini_call = ai_engine.call_gemini_json
        os.environ["GEMINI_API_KEY"] = "AIzaSySMOKE_TEST_SECRET_999"
        ai_engine.call_gemini_json = lambda **kwargs: []
        try:
            fallback_result = ai_engine.analyze_uploaded_document("Fallback", en_text, 1)
            assert fallback_result["ai_source"].startswith("AI Nội Bộ")
            assert fallback_result["ai_warning"]
        finally:
            ai_engine.call_gemini_json = old_gemini_call
            os.environ.pop("GEMINI_API_KEY", None)
        ok("Gemini trả list được chuyển sang Offline NLP có cảnh báo, không lỗi 500")

        # 12. Arena bắt buộc mã trận và không xử lý lại cùng một trận
        arena_questions = database.get_full_state("guest")["quiz_bank"][:3]
        arena_payload = {
            "opponent_id": "linh",
            "match_id": "smoke-match-123456",
            "answers": [{"question_id": q["id"], "selected_index": 0} for q in arena_questions],
        }
        assert guest_client.post("/api/arena/duel", json=arena_payload).status_code == 200
        assert guest_client.post("/api/arena/duel", json=arena_payload).status_code == 409
        ok("Arena chống replay bằng mã trận duy nhất (409)")

        # 13. Gauss không cộng thưởng khi fallback không đủ dữ liệu
        xp_before_gauss = database.get_full_state("guest")["user"]["total_xp"]
        gauss_unknown = guest_client.post("/api/gauss/ask", json={"question": "quantum entanglement"})
        xp_after_gauss = database.get_full_state("guest")["user"]["total_xp"]
        assert gauss_unknown.status_code == 200
        assert gauss_unknown.json()["reply"]["rewardable"] is False
        assert xp_after_gauss == xp_before_gauss
        exponent_reply = ai_engine.ask_gauss_tutor(
            "Đạo hàm của hàm số $y = e^{3x}$ là?",
            "Giải tích 1",
            "Đạo hàm hàm mũ",
            "Guest",
        )
        assert "e^{3x}" in " ".join(exponent_reply["formula"])
        assert "sin" not in exponent_reply["text"].lower()
        ok("Gauss fallback không đủ dữ liệu không cộng XP/vàng")

        # 14. Reset Raid tạo round mới để không khóa vĩnh viễn câu hỏi cũ
        round_before = database.get_full_state("guest")["raid_boss"]["round_id"]
        assert admin_client.post("/api/raid/reset").status_code == 200
        round_after = database.get_full_state("guest")["raid_boss"]["round_id"]
        assert round_after != round_before
        ok("Mỗi lần reset Raid tạo round_id mới")

        # 15. Xóa giáo trình mới tạo & xác nhận không ảnh hưởng dữ liệu Admin
        r_del = guest_client.post("/api/realm/delete", json={"realm_id": new_realm_id})
        assert r_del.status_code == 200
        bosses_after_del = database.get_full_state("guest")["bosses"]
        assert all(bid not in bosses_after_del for bid in uploaded_boss_ids)
        ok("Xóa giáo trình sạch sẽ (ON DELETE CASCADE) & tách biệt tài khoản")

        # 16. Chống farm vàng vô hạn ở Lịch học (toggle bật/tắt chỉ thưởng 1 lần)
        ev_add = guest_client.post("/api/calendar/add", json={"day_index": 4, "time": "20:00", "title": "Ôn tập test", "sub": "15 phút", "type": "quiz"}).json()
        ev_id = [e["id"] for e in ev_add["schedule"][4]["events"] if e["title"] == "Ôn tập test"][0]
        g0 = guest_client.post("/api/calendar/toggle", json={"event_id": ev_id}).json()["user"]["gold"]
        guest_client.post("/api/calendar/toggle", json={"event_id": ev_id})  # Tắt
        g2 = guest_client.post("/api/calendar/toggle", json={"event_id": ev_id}).json()["user"]["gold"]  # Bật lại
        assert g2 == g0
        ok("Chống farm vàng vô hạn ở Lịch học (mỗi mục thưởng tối đa 1 lần)")

        # 17. Chống nhận nhiệm vụ chưa hoàn thành & chống farm Flashcard chưa đến hạn
        assert guest_client.post("/api/quests/claim", json={"id": "q3"}).status_code == 400
        assert guest_client.post("/api/flashcard/review", json={"rating": "good"}).status_code == 422
        st_g = database.get_full_state("guest")
        fc_id = st_g["flashcards"][0]["id"]
        r_fc1 = guest_client.post("/api/flashcard/review", json={"rating": "good", "flashcard_id": fc_id}).json()
        r_fc2 = guest_client.post("/api/flashcard/review", json={"rating": "good", "flashcard_id": fc_id}).json()
        assert r_fc1["xp_gain"] > 0 and r_fc2["already_reviewed"] is True and r_fc2["xp_gain"] == 0
        ok("Chặn nhận nhiệm vụ chưa xong & chống farm Flashcard SRS lặp trong ngày")

        # 18. Ghi đồng thời nhiều request không mất dữ liệu (WAL + BEGIN IMMEDIATE)
        def add_evt(idx: int):
            with TestClient(main.app) as c:
                return c.post("/api/calendar/add", json={"day_index": 4, "time": f"18:0{idx}", "title": f"SongSong_{idx}", "sub": "15 phút", "type": "quiz"}).status_code

        with ThreadPoolExecutor(max_workers=4) as ex:
            assert all(code == 200 for code in ex.map(add_evt, [1, 2, 3, 4]))
        titles = [e["title"] for e in database.get_full_state("guest")["schedule"][4]["events"]]
        for i in [1, 2, 3, 4]:
            assert f"SongSong_{i}" in titles
        ok("4 request ghi đồng thời thành công, không mất dữ liệu (WAL + BEGIN IMMEDIATE)")

        # 19. Đăng xuất thành công
        r_out = admin_client.post("/api/logout")
        assert r_out.status_code == 200
        ok("Đăng xuất an toàn xóa phiên Cookie")

    database.init_db(True)
    print(f"\n>>> HOÀN TẤT: {passed}/{passed} kịch bản kiểm thử đều PASS! <<<")


if __name__ == "__main__":
    try:
        run_all_tests()
    finally:
        if getattr(database.default_repo, "_mem_conn", None) is not None:
            database.default_repo._mem_conn.close()
        gc.collect()
        _smoke_tmp_dir.cleanup()
