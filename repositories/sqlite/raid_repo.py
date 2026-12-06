"""SQLite transactions cho Raid Boss tổ đội."""

import json
import secrets
from typing import Tuple

from repositories.sqlite.analytics import log_activity, reward_account_sql, verify_question_sql


def raid_attack_tx(repo, acc_id: str, question_id: int, selected_index: int, teammate_assist: bool = True) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        raid_row = dict(cur.execute("SELECT * FROM raid_state WHERE id = 'main'").fetchone())
        if raid_row["hp"] <= 0:
            return 400, {"ok": False, "message": "🏆 Titan đã bị hạ! Hãy triệu hồi lại để bắt đầu mùa Raid mới."}

        ver = verify_question_sql(cur, acc_id, question_id, selected_index)
        if not ver:
            return 404, {"ok": False, "message": "Không tìm thấy câu hỏi!"}
        raid_round_id = raid_row["round_id"]
        raid_question_key = f"round:{raid_round_id}:question:{question_id}"
        previous_success = cur.execute(
            """
            SELECT 1 FROM activity_logs
            WHERE account_id = ? AND event_type = 'raid' AND meta_text = ? AND is_correct = 1
            LIMIT 1
            """,
            (acc_id, raid_question_key),
        ).fetchone()
        if previous_success:
            return 409, {"ok": False, "message": "Câu hỏi này đã được dùng để nhận thưởng Raid rồi."}

        user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        logs = json.loads(raid_row["logs_json"] or "[]")
        hp = int(raid_row["hp"])

        if ver["correct"]:
            dmg = 960
            total_dmg = dmg
            logs.insert(0, {"actor": user["name"], "action": "combo chí mạng", "dmg": f"-{dmg}"})
            if teammate_assist:
                assist_dmg = 420
                total_dmg += assist_dmg
                ally_name = "Linh" if user["name"] != "Linh" else "Minh"
                ally_id = "linh" if acc_id != "linh" else "minh"
                cur.execute("UPDATE accounts SET raid_damage = raid_damage + ? WHERE id = ?", (assist_dmg, ally_id))
                logs.insert(0, {"actor": ally_name, "action": "hỗ trợ đòn sét đánh", "dmg": f"-{assist_dmg}"})

            hp = max(0, hp - total_dmg)
            logs = logs[:8]
            if hp == 0:
                reward_account_sql(cur, acc_id, xp_add=800, gold_add=300, raid_dmg_add=dmg)
                inv_data = json.loads(user["inventory_json"] or "{}")
                inv_data.setdefault("owned", {})["fr_raid"] = 1
                inv_data.setdefault("equipped", {})["frame"] = "fr_raid"
                cur.execute("UPDATE accounts SET frame_id = 'frame_raid', inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
                logs.insert(0, {"actor": "Tổ đội StudyBoss", "action": "đã hạ gục TITAN ÔN THI CUỐI KỲ!", "dmg": "🏆 +800 XP"})
                log_activity(cur, acc_id, "raid", xp_earned=800, gold_earned=300, is_correct=1, meta_text=raid_question_key)
                msg = "🎉 CHIẾN THẮNG RAID! Titan Ôn Thi đã bị hạ! Nhận +800 XP, +300 🪙 & Khung Huyền Thoại Raid!"
            else:
                reward_account_sql(cur, acc_id, xp_add=65, gold_add=45, raid_dmg_add=dmg)
                log_activity(cur, acc_id, "raid", xp_earned=65, gold_earned=45, is_correct=1, meta_text=raid_question_key)
                msg = f"⚔️ Đòn tổ đội chuẩn xác! Tổng sát thương -{total_dmg} HP lên Titan (+65 XP · +45 🪙)!"
        else:
            logs.insert(0, {"actor": "Titan", "action": "phản đòn sóng xung kích", "dmg": "-1 ❤️"})
            logs = logs[:8]
            log_activity(cur, acc_id, "raid", xp_earned=0, gold_earned=0, is_correct=0)
            msg = "💥 Trả lời sai! Titan tạo khiên chắn phản đòn!"

        cur.execute("UPDATE raid_state SET hp = ?, logs_json = ? WHERE id = 'main'", (hp, json.dumps(logs, ensure_ascii=False)))

    return 200, {
        "ok": True,
        "correct": ver["correct"],
        "message": msg,
        "raid_boss": repo.get_raid_state(),
        "leaderboard": sorted(repo.get_public_leaderboard(), key=lambda x: x["raid_damage"], reverse=True),
        "user": repo.get_user_summary(acc_id),
    }


def raid_reset_tx(repo, acc_id: str) -> Tuple[int, dict]:
    init_logs = [
        {"actor": "Titan", "action": "vừa được triệu hồi trở lại với 100.000 HP!", "dmg": "🔥 100% HP"},
        {"actor": "Hệ thống Raid", "action": "mở đợt hợp kích mới cho toàn bộ thành viên", "dmg": "⚔️ Sẵn sàng"},
    ]
    with repo.atomic_transaction() as (conn, cur):
        raid_row = cur.execute("SELECT hp FROM raid_state WHERE id = 'main'").fetchone()
        user_row = cur.execute("SELECT is_admin FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if raid_row and int(raid_row["hp"]) > 0 and not (user_row and user_row["is_admin"]):
            return 403, {"ok": False, "message": "🔒 Chỉ có thể triệu hồi lại Titan sau khi hạ gục xong (HP = 0) hoặc bởi Quản trị viên!"}
        new_round_id = secrets.token_urlsafe(18)
        cur.execute(
            "UPDATE raid_state SET hp = 100000, max_hp = 100000, round_id = ?, logs_json = ? WHERE id = 'main'",
            (new_round_id, json.dumps(init_logs, ensure_ascii=False)),
        )
    return 200, {
        "ok": True,
        "message": "🔄 Đã triệu hồi lại Titan Ôn Thi Cuối Kỳ (100.000 HP)!",
        "raid_boss": repo.get_raid_state(),
    }
