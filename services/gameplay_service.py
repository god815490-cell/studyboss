"""Service điều phối toàn bộ nghiệp vụ RPG gameplay (Quiz, Boss, Arena, Raid, Shop, SRS, Quest)."""

import datetime
import json
import secrets
from typing import Optional, Tuple

from core.progression import current_iso_week_key
from repositories.sqlite_repo import SqliteDataRepository

SERVER_MINE_PROBLEMS = {
    0: {"ans": 0, "gold": 60, "xp": 35},
    1: {"ans": 1, "gold": 60, "xp": 35},
    2: {"ans": 2, "gold": 60, "xp": 35},
    3: {"ans": 0, "gold": 60, "xp": 35},
    4: {"ans": 1, "gold": 60, "xp": 35},
}

SERVER_PHASE2_PAIRS = {0: 0, 1: 1, 2: 2, 3: 3}


class GameplayService:
    """Tách biệt logic nghiệp vụ RPG khỏi FastAPI Request/Response."""

    def __init__(self, repo: SqliteDataRepository):
        self.repo = repo

    def earn_gold(self, acc_id: str, problem_id: int, selected_index: int) -> Tuple[int, dict]:
        prob = SERVER_MINE_PROBLEMS.get(problem_id)
        if not prob:
            return 400, {"ok": False, "message": "Câu đố không tồn tại!"}

        with self.repo.atomic_transaction() as (conn, cur):
            row = cur.execute("SELECT active_mine_id FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            expected_id = int(row["active_mine_id"]) if row else 0
            if problem_id != expected_id:
                return 409, {
                    "ok": False,
                    "correct": False,
                    "expected_problem_id": expected_id,
                    "message": "⚠️ Câu đố này đã được giải hoặc không khớp lượt hiện tại. Hệ thống đã chuyển sang câu mới!",
                }

            if selected_index != prob["ans"]:
                return 200, {"ok": False, "correct": False, "message": "✕ Chưa đúng rồi! Hãy kiểm tra lại công thức nhé."}

            next_id = (expected_id + 1) % len(SERVER_MINE_PROBLEMS)
            cur.execute("UPDATE accounts SET active_mine_id = ? WHERE id = ?", (next_id, acc_id))
            self.repo.reward_account_sql(cur, acc_id, xp_add=prob["xp"], gold_add=prob["gold"], raid_dmg_add=prob["xp"] * 5)
            self.repo.log_activity(cur, acc_id, "mine", xp_earned=prob["xp"], gold_earned=prob["gold"], is_correct=1)

        return 200, {
            "ok": True,
            "correct": True,
            "next_problem_id": next_id,
            "message": f"🪙 +{prob['gold']} Vàng · +{prob['xp']} XP (Đào vàng Toán học)!",
            "user": self.repo.get_user_summary(acc_id),
        }

    def answer_quiz(self, acc_id: str, question_id: int, selected_index: int, realm_id: str = "") -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            ver = self.repo.verify_question_sql(cur, acc_id, question_id, selected_index, realm_id)
            if not ver:
                return 404, {"ok": False, "message": "Không tìm thấy câu hỏi!"}

            ad = dict(cur.execute("SELECT * FROM account_adaptive WHERE account_id = ?", (acc_id,)).fetchone())
            history = json.loads(ad["history_json"] or "[]")
            history.append(ver["correct"])
            history = history[-10:]

            diff = int(ad["difficulty"])
            s_correct = int(ad["streak_correct"])
            s_wrong = int(ad["streak_wrong"])
            xp_gain = 0
            gold_gain = 0
            already_rewarded = ver["already_solved"]
            rescued_from_dungeon = False

            if ver["correct"]:
                s_correct += 1
                s_wrong = 0
                if ver["wrong_attempts"] > 0:
                    rescued_from_dungeon = True
                    cur.execute("UPDATE questions SET wrong_attempts = 0 WHERE id = ?", (ver["db_id"],))
                    cur.execute("""
                    UPDATE account_quests
                    SET progress = MIN(target, progress + 1),
                        done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                    WHERE account_id = ? AND quest_id = 'q3'
                    """, (acc_id,))

                if not already_rewarded:
                    xp_gain = 30 if diff >= 4 else 20
                    gold_gain = 25 + min(25, s_correct * 5)
                    cur.execute("UPDATE questions SET solved = 1 WHERE id = ?", (ver["db_id"],))
                    self.repo.reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=120)
                    cur.execute("""
                    UPDATE account_quests
                    SET progress = MIN(target, progress + 1),
                        done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                    WHERE account_id = ? AND quest_id = 'q1'
                    """, (acc_id,))
                if s_correct >= 5 and diff < 5:
                    diff += 1
                self.repo.log_activity(cur, acc_id, "quiz", xp_earned=xp_gain, gold_earned=gold_gain, is_correct=1)
            else:
                s_wrong += 1
                s_correct = 0
                cur.execute("UPDATE questions SET wrong_attempts = wrong_attempts + 1 WHERE id = ?", (ver["db_id"],))
                if s_wrong >= 2 and diff > 1:
                    diff -= 1
                self.repo.log_activity(cur, acc_id, "quiz", xp_earned=0, gold_earned=0, is_correct=0)

            cur.execute("""
            UPDATE account_adaptive
            SET difficulty = ?, streak_correct = ?, streak_wrong = ?, history_json = ?
            WHERE account_id = ?
            """, (diff, s_correct, s_wrong, json.dumps(history), acc_id))

        adaptive_out = {
            "difficulty": diff,
            "streak_correct": s_correct,
            "streak_wrong": s_wrong,
            "history": history,
        }
        return 200, {
            "ok": True,
            "question_id": ver["question_id"],
            "correct": ver["correct"],
            "correct_index": ver["correct_idx"],
            "explanation": ver["explanation"],
            "already_rewarded": already_rewarded,
            "rescued_from_dungeon": rescued_from_dungeon,
            "xp_gain": xp_gain,
            "gold_gain": gold_gain,
            "user": self.repo.get_user_summary(acc_id),
            "adaptive": adaptive_out,
        }

    def boss_action(
        self,
        acc_id: str,
        action: str,
        boss_id: str = "dragon",
        realm_id: str = "",
        question_id: Optional[int] = None,
        selected_index: Optional[int] = None,
        pairs: Optional[list] = None,
    ) -> Tuple[int, dict]:
        msg = ""
        dmg = 0
        hidden_indices = []
        is_correct = False
        verified_matched_list = []

        with self.repo.atomic_transaction() as (conn, cur):
            boss_row = cur.execute(
                "SELECT * FROM boss_progress WHERE account_id = ? AND boss_id = ?",
                (acc_id, boss_id),
            ).fetchone()
            if not boss_row:
                boss_row = cur.execute("SELECT * FROM boss_progress WHERE account_id = ? LIMIT 1", (acc_id,)).fetchone()
            boss = dict(boss_row)
            actual_boss_id = boss["boss_id"]
            user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
            inv_data = json.loads(user["inventory_json"] or "{}")
            owned_map = inv_data.get("owned", {})
            already_matched = set(json.loads(boss.get("phase2_matched_json") or "[]"))

            if action == "attack":
                if int(user["hearts"]) <= 0:
                    return 400, {
                        "ok": False,
                        "message": "💔 Bạn đã cạn sạch Tim (0 ❤️)! Hãy dùng ❤️ Bình máu (hoặc bấm ⛺ Nghỉ ngơi hồi sinh nếu đã hết bình máu).",
                    }
                if boss["hp"] <= 0:
                    return 400, {
                        "ok": False,
                        "message": f"🏆 {boss['name']} đã bị hạ gục! Hãy bấm '↻ Hồi đầy HP Boss' nếu muốn luyện đấu lại.",
                    }

                if pairs is not None:
                    newly_matched = []
                    wrong_count = 0
                    for pair in pairs:
                        if SERVER_PHASE2_PAIRS.get(pair.left_id) == pair.right_id:
                            if pair.left_id not in already_matched:
                                already_matched.add(pair.left_id)
                                newly_matched.append(pair.left_id)
                        else:
                            wrong_count += 1

                    if newly_matched:
                        is_correct = True
                        dmg = len(newly_matched) * 70
                        cur.execute(
                            "UPDATE boss_progress SET phase2_matched_json = ? WHERE account_id = ? AND boss_id = ?",
                            (json.dumps(sorted(already_matched)), acc_id, actual_boss_id),
                        )
                    elif wrong_count == 0:
                        return 400, {"ok": False, "message": "Các cặp này đã được nối trước đó! Hãy chọn thêm cặp mới."}
                    else:
                        is_correct = False
                        dmg = 0
                else:
                    if question_id is None or selected_index is None:
                        return 400, {"ok": False, "message": "Thiếu question_id hoặc selected_index!"}
                    ver = self.repo.verify_question_sql(cur, acc_id, question_id, selected_index, realm_id)
                    if not ver:
                        return 404, {"ok": False, "message": "Không tìm thấy câu hỏi!"}
                    is_correct = ver["correct"]
                    dmg = 150 if is_correct else 0
                    if not is_correct:
                        cur.execute("UPDATE questions SET wrong_attempts = wrong_attempts + 1 WHERE id = ?", (ver["db_id"],))
                    elif ver["wrong_attempts"] > 0:
                        cur.execute("UPDATE questions SET wrong_attempts = 0 WHERE id = ?", (ver["db_id"],))
                        cur.execute("""
                        UPDATE account_quests
                        SET progress = MIN(target, progress + 1),
                            done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                        WHERE account_id = ? AND quest_id = 'q3'
                        """, (acc_id,))

                if is_correct:
                    new_hp = max(0, boss["hp"] - dmg)
                    was_defeated = bool(boss["defeated"])
                    now_defeated = 1 if (new_hp == 0 or was_defeated) else 0
                    cur.execute(
                        "UPDATE boss_progress SET hp = ?, defeated = ? WHERE account_id = ? AND boss_id = ?",
                        (new_hp, now_defeated, acc_id, actual_boss_id),
                    )
                    if new_hp == 0:
                        xp_rew = boss["reward_xp"] if not was_defeated else 60
                        gold_rew = boss["reward_gold"] if not was_defeated else 30
                        self.repo.reward_account_sql(cur, acc_id, xp_add=xp_rew, gold_add=gold_rew, raid_dmg_add=dmg * 2)
                        self.repo.log_activity(cur, acc_id, "boss", xp_earned=xp_rew, gold_earned=gold_rew, is_correct=1)
                        cur.execute("UPDATE account_quests SET progress = target, done = 1 WHERE account_id = ? AND quest_id = 'q2'", (acc_id,))
                        cur.execute(
                            "UPDATE realm_nodes SET status = 'done', accuracy = MAX(accuracy, 90) WHERE account_id = ? AND boss_id = ? AND status = 'current'",
                            (acc_id, actual_boss_id),
                        )
                        msg = f"🎉 Đã hạ gục {boss['name']}! Rớt kho báu +{xp_rew} XP & +{gold_rew} 🪙!"
                    else:
                        self.repo.reward_account_sql(cur, acc_id, xp_add=45, gold_add=30, raid_dmg_add=dmg)
                        self.repo.log_activity(cur, acc_id, "boss", xp_earned=45, gold_earned=30, is_correct=1)
                        msg = f"⚔️ Đòn chuẩn xác! Gây -{dmg} HP lên {boss['name']} · Nhận +45 XP & +30 🪙!"
                else:
                    new_hearts = max(0, int(user["hearts"]) - 1)
                    cur.execute("UPDATE accounts SET hearts = ? WHERE id = ?", (new_hearts, acc_id))
                    self.repo.log_activity(cur, acc_id, "boss", xp_earned=0, gold_earned=0, is_correct=0)
                    if new_hearts == 0:
                        msg = f"💀 Bạn đã hết tim (0 ❤️) trước đòn phản công của {boss['name']}! Hãy dùng ❤️ Bình máu hoặc ⛺ Nghỉ ngơi hồi sinh."
                    else:
                        msg = f"💥 Sai rồi! {boss['name']} phản đòn làm bạn mất 1 ❤️ (còn {new_hearts} ❤️)"

                verified_matched_list = sorted(already_matched)

            elif action in ("heal", "fifty", "skip"):
                cnt = owned_map.get(action, 0)
                if cnt <= 0:
                    msg = "Bạn đã hết vật phẩm này! Hãy mua thêm trong Cửa hàng phép thuật."
                elif action == "heal":
                    if user["hearts"] < user["max_hearts"]:
                        owned_map["heal"] = cnt - 1
                        inv_data["owned"] = owned_map
                        cur.execute("UPDATE accounts SET hearts = hearts + 1, inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
                        msg = "❤️ Đã dùng Bình máu: Hồi phục +1 Tim!"
                    else:
                        msg = "Tim của bạn đang đầy!"
                elif action == "fifty":
                    owned_map["fifty"] = cnt - 1
                    inv_data["owned"] = owned_map
                    cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
                    ver = self.repo.verify_question_sql(cur, acc_id, question_id or 1, 0, realm_id)
                    c_idx = ver["correct_idx"] if ver else 0
                    hidden_indices = [i for i in range(4) if i != c_idx][:2]
                    msg = "½ Đã dùng Gợi ý 50/50: Loại bỏ 2 đáp án sai!"
                elif action == "skip":
                    owned_map["skip"] = cnt - 1
                    inv_data["owned"] = owned_map
                    cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
                    msg = "» Đã bỏ qua đòn tấn công này mà không mất tim!"
                verified_matched_list = sorted(already_matched)

            elif action == "revive":
                if int(user["hearts"]) > 0:
                    msg = "Bạn vẫn còn tim để tiếp tục chiến đấu!"
                elif owned_map.get("heal", 0) > 0:
                    msg = "Bạn đang có Bình máu trong túi — hãy bấm nút ❤️ Bình máu để hồi phục!"
                else:
                    cur.execute("UPDATE accounts SET hearts = 2 WHERE id = ?", (acc_id,))
                    msg = "⛺ Nghỉ ngơi tại trại thành công: Hồi phục 2 ❤️ để tiếp tục thử thách!"
                verified_matched_list = sorted(already_matched)

            elif action == "reset":
                cur.execute(
                    "UPDATE boss_progress SET hp = max_hp, phase2_matched_json = '[]' WHERE account_id = ? AND boss_id = ?",
                    (acc_id, actual_boss_id),
                )
                msg = f"🔄 Đã triệu hồi lại {boss['name']} với đầy đủ {boss['max_hp']} HP!"
                verified_matched_list = []

        updated = self.repo.get_full_state(acc_id)
        return 200, {
            "ok": True,
            "correct": is_correct,
            "damage": dmg,
            "hidden_indices": hidden_indices,
            "phase2_matched": verified_matched_list,
            "message": msg,
            "boss": updated["bosses"].get(actual_boss_id, updated["boss"]),
            "user": updated["user"],
        }

    def arena_duel(self, acc_id: str, opponent_id: str, match_id: str, answers: list) -> Tuple[int, dict]:
        if opponent_id == acc_id:
            return 400, {"ok": False, "message": "Không thể tự thách đấu chính mình!"}

        q_ids = [a.question_id for a in answers[:3]]
        if len(q_ids) > 1 and len(set(q_ids)) != len(q_ids):
            return 400, {"ok": False, "message": "⚠️ Các hiệp đấu 1v1 phải gồm những câu hỏi khác nhau!"}

        with self.repo.atomic_transaction() as (conn, cur):
            match_key = f"match:{match_id}"
            if cur.execute(
                "SELECT 1 FROM activity_logs WHERE account_id = ? AND event_type = 'duel' AND meta_text = ? LIMIT 1",
                (acc_id, match_key),
            ).fetchone():
                return 409, {"ok": False, "message": "Trận đấu này đã được xử lý trước đó."}
            opp_row = cur.execute("SELECT id, name FROM accounts WHERE id = ?", (opponent_id,)).fetchone()
            if not opp_row:
                return 404, {"ok": False, "message": "Không tìm thấy đối thủ!"}

            player_score = 0
            opp_score = 0
            for idx, ans in enumerate(answers[:3]):
                ver = self.repo.verify_question_sql(cur, acc_id, ans.question_id, ans.selected_index)
                if ver and ver["correct"]:
                    player_score += 160
                else:
                    player_score += 20
                    opp_score += 95
                opp_score += 110 if idx % 2 == 0 else 90

            if player_score >= opp_score:
                self.repo.reward_account_sql(cur, acc_id, xp_add=180, gold_add=120, raid_dmg_add=player_score)
                self.repo.log_activity(cur, acc_id, "duel", xp_earned=180, gold_earned=120, is_correct=1, meta_text=match_key)
                msg = f"🏆 Chiến thắng 1v1 trước {opp_row['name']} ({player_score} vs {opp_score} sát thương)! Nhận +180 XP & +120 🪙!"
            else:
                self.repo.reward_account_sql(cur, acc_id, xp_add=40, gold_add=25, raid_dmg_add=player_score)
                self.repo.reward_account_sql(cur, opp_row["id"], xp_add=120, gold_add=80, raid_dmg_add=opp_score)
                self.repo.log_activity(cur, acc_id, "duel", xp_earned=40, gold_earned=25, is_correct=0, meta_text=match_key)
                msg = f"⚔️ Trận đấu kịch tính! {opp_row['name']} thắng sát nút ({opp_score} vs {player_score}). Bạn nhận +40 XP & +25 🪙 khích lệ!"

        updated = self.repo.get_full_state(acc_id)
        return 200, {
            "ok": True,
            "player_score": player_score,
            "opp_score": opp_score,
            "message": msg,
            "user": updated["user"],
            "leaderboard": updated["leaderboard"],
        }

    def raid_attack(self, acc_id: str, question_id: int, selected_index: int, teammate_assist: bool = True) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            raid_row = dict(cur.execute("SELECT * FROM raid_state WHERE id = 'main'").fetchone())
            if raid_row["hp"] <= 0:
                return 400, {"ok": False, "message": "🏆 Titan đã bị hạ! Hãy triệu hồi lại để bắt đầu mùa Raid mới."}

            ver = self.repo.verify_question_sql(cur, acc_id, question_id, selected_index)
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
                    self.repo.reward_account_sql(cur, acc_id, xp_add=800, gold_add=300, raid_dmg_add=dmg)
                    inv_data = json.loads(user["inventory_json"] or "{}")
                    inv_data.setdefault("owned", {})["fr_raid"] = 1
                    inv_data.setdefault("equipped", {})["frame"] = "fr_raid"
                    cur.execute("UPDATE accounts SET frame_id = 'frame_raid', inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
                    logs.insert(0, {"actor": "Tổ đội K67", "action": "đã hạ gục TITAN ÔN THI CUỐI KỲ!", "dmg": "🏆 +800 XP"})
                    self.repo.log_activity(cur, acc_id, "raid", xp_earned=800, gold_earned=300, is_correct=1, meta_text=raid_question_key)
                    msg = "🎉 CHIẾN THẮNG RAID! Titan Ôn Thi đã bị hạ! Nhận +800 XP, +300 🪙 & Khung Huyền Thoại Raid!"
                else:
                    self.repo.reward_account_sql(cur, acc_id, xp_add=65, gold_add=45, raid_dmg_add=dmg)
                    self.repo.log_activity(cur, acc_id, "raid", xp_earned=65, gold_earned=45, is_correct=1, meta_text=raid_question_key)
                    msg = f"⚔️ Đòn tổ đội chuẩn xác! Tổng sát thương -{total_dmg} HP lên Titan (+65 XP · +45 🪙)!"
            else:
                logs.insert(0, {"actor": "Titan", "action": "phản đòn sóng xung kích", "dmg": "-1 ❤️"})
                logs = logs[:8]
                self.repo.log_activity(cur, acc_id, "raid", xp_earned=0, gold_earned=0, is_correct=0)
                msg = "💥 Trả lời sai! Titan tạo khiên chắn phản đòn!"

            cur.execute("UPDATE raid_state SET hp = ?, logs_json = ? WHERE id = 'main'", (hp, json.dumps(logs, ensure_ascii=False)))

        updated = self.repo.get_full_state(acc_id)
        return 200, {
            "ok": True,
            "correct": ver["correct"],
            "message": msg,
            "raid_boss": updated["raid_boss"],
            "leaderboard": sorted(updated["leaderboard"], key=lambda x: x["raid_damage"], reverse=True),
            "user": updated["user"],
        }

    def raid_reset(self, acc_id: str) -> Tuple[int, dict]:
        init_logs = [
            {"actor": "Linh", "action": "hạ 1 câu sét đánh", "dmg": "-420"},
            {"actor": "Peter", "action": "combo ×8", "dmg": "-960"},
            {"actor": "Minh", "action": "giải cứu 3 câu hầm ngục", "dmg": "-300"},
            {"actor": "An", "action": "dùng bình máu cho cả nhóm", "dmg": "+1 ❤️"},
            {"actor": "Titan", "action": "vào giai đoạn 2 lúc 50% HP", "dmg": "🔥"},
        ]
        with self.repo.atomic_transaction() as (conn, cur):
            raid_row = cur.execute("SELECT hp FROM raid_state WHERE id = 'main'").fetchone()
            user_row = cur.execute("SELECT is_admin FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            if raid_row and int(raid_row["hp"]) > 0 and not (user_row and user_row["is_admin"]):
                return 403, {"ok": False, "message": "🔒 Chỉ có thể triệu hồi lại Titan sau khi hạ gục xong (HP = 0) hoặc bởi Quản trị viên!"}
            new_round_id = secrets.token_urlsafe(18)
            cur.execute(
                "UPDATE raid_state SET hp = 34000, max_hp = 100000, round_id = ?, logs_json = ? WHERE id = 'main'",
                (new_round_id, json.dumps(init_logs, ensure_ascii=False)),
            )
        updated = self.repo.get_full_state(acc_id)
        return 200, {"ok": True, "message": "🔄 Đã triệu hồi lại Titan Ôn Thi Cuối Kỳ!", "raid_boss": updated["raid_boss"]}

    def shop_buy(self, acc_id: str, item_id: str) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            item_row = cur.execute("SELECT * FROM shop_catalog WHERE id = ?", (item_id,)).fetchone()
            if not item_row:
                return 404, {"ok": False, "message": "Vật phẩm không tồn tại!"}

            item = dict(item_row)
            user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
            inv_data = json.loads(user["inventory_json"] or "{}")
            owned_map = inv_data.get("owned", {})
            equipped_map = inv_data.get("equipped", {})
            cur_owned = owned_map.get(item_id, 1 if item["price"] == 0 else 0)

            if item["category"] in ("avatar", "theme", "frame") and cur_owned > 0:
                equipped_map[item["category"]] = item_id
                inv_data["equipped"] = equipped_map
                if item["category"] == "avatar":
                    cur.execute("UPDATE accounts SET avatar_icon = ?, title = ?, inventory_json = ? WHERE id = ?", (item["icon"], item["meta_value"], json.dumps(inv_data), acc_id))
                elif item["category"] == "theme":
                    cur.execute("UPDATE accounts SET theme_id = ?, inventory_json = ? WHERE id = ?", (item["meta_value"], json.dumps(inv_data), acc_id))
                elif item["category"] == "frame":
                    cur.execute("UPDATE accounts SET frame_id = ?, inventory_json = ? WHERE id = ?", (item["meta_value"], json.dumps(inv_data), acc_id))
                action_res, msg = "equipped", f"✨ Đã trang bị {item['name']}!"
            else:
                if cur_owned >= item["max_stack"]:
                    return 400, {"ok": False, "message": f"Đã đạt giới hạn tối đa ({item['max_stack']}) cho {item['name']}!"}
                if user["gold"] < item["price"]:
                    return 400, {"ok": False, "message": f"Thiếu vàng! Cần {item['price']} 🪙 (Bạn có {user['gold']} 🪙)."}

                new_gold = user["gold"] - item["price"]
                owned_map[item_id] = cur_owned + 1
                inv_data["owned"] = owned_map

                if item_id == "freeze":
                    cur.execute("UPDATE accounts SET gold = ?, freeze_count = freeze_count + 1, inventory_json = ? WHERE id = ?", (new_gold, json.dumps(inv_data), acc_id))
                elif item["category"] in ("avatar", "theme", "frame"):
                    equipped_map[item["category"]] = item_id
                    inv_data["equipped"] = equipped_map
                    if item["category"] == "avatar":
                        cur.execute("UPDATE accounts SET gold = ?, avatar_icon = ?, title = ?, inventory_json = ? WHERE id = ?", (new_gold, item["icon"], item["meta_value"], json.dumps(inv_data), acc_id))
                    elif item["category"] == "theme":
                        cur.execute("UPDATE accounts SET gold = ?, theme_id = ?, inventory_json = ? WHERE id = ?", (new_gold, item["meta_value"], json.dumps(inv_data), acc_id))
                    elif item["category"] == "frame":
                        cur.execute("UPDATE accounts SET gold = ?, frame_id = ?, inventory_json = ? WHERE id = ?", (new_gold, item["meta_value"], json.dumps(inv_data), acc_id))
                else:
                    cur.execute("UPDATE accounts SET gold = ?, inventory_json = ? WHERE id = ?", (new_gold, json.dumps(inv_data), acc_id))
                action_res, msg = "bought", f"🛒 Đã mua & kích hoạt {item['name']} (-{item['price']} 🪙)!"

        return 200, {"ok": True, "action": action_res, "message": msg, "state": self.repo.get_full_state(acc_id)}

    def review_flashcard(self, acc_id: str, flashcard_id: int, rating: str) -> Tuple[int, dict]:
        xp_map = {"again": 10, "hard": 15, "good": 25}
        gold_map = {"again": 5, "hard": 10, "good": 15}
        days_map = {"again": 1, "hard": 3, "good": 7}

        today = datetime.date.today()
        today_str = today.isoformat()
        next_due = (today + datetime.timedelta(days=days_map[rating])).isoformat()

        xp_gain = 0
        gold_gain = 0
        already_reviewed = False

        with self.repo.atomic_transaction() as (conn, cur):
            is_due = True
            fc_row = cur.execute(
                "SELECT id, next_review_date FROM flashcards WHERE account_id = ? AND id = ?",
                (acc_id, flashcard_id),
            ).fetchone()
            if not fc_row:
                return 404, {"ok": False, "message": "Không tìm thấy flashcard của tài khoản này!"}
            cur_nxt = fc_row["next_review_date"] or ""
            if cur_nxt and cur_nxt > today_str:
                is_due = False
                already_reviewed = True
            cur.execute("UPDATE flashcards SET next_review_date = ? WHERE account_id = ? AND id = ?", (next_due, acc_id, fc_row["id"]))

            if is_due:
                xp_gain = xp_map[rating]
                gold_gain = gold_map[rating]
                self.repo.reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=60)
                self.repo.log_activity(cur, acc_id, "flashcard", xp_earned=xp_gain, gold_earned=gold_gain, is_correct=1)
                q4 = cur.execute("SELECT * FROM account_quests WHERE account_id = ? AND quest_id = 'q4'", (acc_id,)).fetchone()
                if q4 and q4["progress"] < q4["target"]:
                    new_prog = q4["progress"] + 1
                    new_done = 1 if new_prog >= q4["target"] else 0
                    cur.execute("UPDATE account_quests SET progress = ?, done = ? WHERE account_id = ? AND quest_id = 'q4'", (new_prog, new_done, acc_id))

            q4_row = cur.execute("SELECT * FROM account_quests WHERE account_id = ? AND quest_id = 'q4'", (acc_id,)).fetchone()
            q4_out = {
                "id": q4_row["quest_id"], "title": q4_row["title"], "sub": q4_row["sub"],
                "reward": q4_row["reward"], "reward_type": q4_row["reward_type"],
                "progress": q4_row["progress"], "target": q4_row["target"],
                "done": bool(q4_row["done"]), "claimed": bool(q4_row["claimed"]),
            } if q4_row else None

        msg = (
            f"✓ Đã ghi nhớ! (Thẻ này hẹn ôn lại ngày {next_due} — ôn thêm không cộng thưởng lặp)"
            if already_reviewed
            else f"⚡ +{xp_gain} XP · +{gold_gain} 🪙! Hẹn ôn lại ngày {next_due}"
        )
        return 200, {
            "ok": True,
            "already_reviewed": already_reviewed,
            "next_review_date": next_due,
            "xp_gain": xp_gain,
            "gold_gain": gold_gain,
            "message": msg,
            "user": self.repo.get_user_summary(acc_id),
            "quest": q4_out,
        }

    def claim_quest(self, acc_id: str, quest_id: str) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            q = cur.execute("SELECT * FROM account_quests WHERE account_id = ? AND quest_id = ?", (acc_id, quest_id)).fetchone()
            if not q:
                return 404, {"ok": False, "message": "Nhiệm vụ không tồn tại!"}
            if q["claimed"]:
                return 400, {"ok": False, "message": "Nhiệm vụ này đã nhận thưởng rồi!"}
            if not q["done"] or int(q["progress"]) < int(q["target"]):
                return 400, {"ok": False, "message": f"⚠️ Bạn chưa hoàn thành nhiệm vụ '{q['title']}' ({q['progress']}/{q['target']})!"}
            cur.execute("UPDATE account_quests SET claimed = 1 WHERE account_id = ? AND quest_id = ?", (acc_id, quest_id))
            if q["reward_type"] == "gold":
                self.repo.reward_account_sql(cur, acc_id, xp_add=25, gold_add=q["reward"])
                self.repo.log_activity(cur, acc_id, "quest", xp_earned=25, gold_earned=q["reward"])
            else:
                self.repo.reward_account_sql(cur, acc_id, xp_add=q["reward"], gold_add=40)
                self.repo.log_activity(cur, acc_id, "quest", xp_earned=q["reward"], gold_earned=40)
            q_title = q["title"]

        updated = self.repo.get_full_state(acc_id)
        claimed_q = next((x for x in updated["quests"] if x["id"] == quest_id), None)
        return 200, {
            "ok": True,
            "message": f"🎁 Đã nhận thưởng nhiệm vụ '{q_title}'!",
            "user": updated["user"],
            "quest": claimed_q,
            "quests": updated["quests"],
        }

    def reset_quests(self, acc_id: str) -> Tuple[int, dict]:
        today_str = datetime.date.today().isoformat()
        with self.repo.atomic_transaction() as (conn, cur):
            row = cur.execute("SELECT last_quest_reset_date FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            if row and row["last_quest_reset_date"] == today_str:
                return 429, {"ok": False, "message": "⏳ Bạn đã làm mới bảng nhiệm vụ hôm nay rồi! Hãy quay lại vào ngày mai."}
            cur.execute("UPDATE account_quests SET progress = 0, done = 0, claimed = 0 WHERE account_id = ?", (acc_id,))
            cur.execute("UPDATE accounts SET last_quest_reset_date = ? WHERE id = ?", (today_str, acc_id))

        updated = self.repo.get_full_state(acc_id)
        return 200, {
            "ok": True,
            "message": "🔄 Đã làm mới bảng nhiệm vụ ngày về mốc 0! Hãy làm Quiz, Boss và Flashcard để hoàn thành.",
            "quests": updated["quests"],
            "user": updated["user"],
        }

    def claim_weekly_chest(self, acc_id: str) -> Tuple[int, dict]:
        week_key = current_iso_week_key()
        with self.repo.atomic_transaction() as (conn, cur):
            user = cur.execute("SELECT last_claimed_week FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            if user and user["last_claimed_week"] == week_key:
                return 400, {"ok": False, "message": f"Bạn đã mở Rương Tuần ({week_key}) rồi!"}
            cur.execute("UPDATE accounts SET last_claimed_week = ? WHERE id = ?", (week_key, acc_id))
            self.repo.reward_account_sql(cur, acc_id, xp_add=200, gold_add=300)
            self.repo.log_activity(cur, acc_id, "weekly_chest", xp_earned=200, gold_earned=300)
        return 200, {
            "ok": True,
            "message": f"🎉 Đã mở Rương Tuần ({week_key}): +300 Vàng & +200 XP!",
            "user": self.repo.get_user_summary(acc_id),
        }

    def unlock_map_node(self, acc_id: str, realm_id: str, node_num: int) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            target = cur.execute(
                "SELECT * FROM realm_nodes WHERE account_id = ? AND realm_id = ? AND num = ?",
                (acc_id, realm_id, node_num),
            ).fetchone()
            if not target:
                return 404, {"ok": False, "message": "Không tìm thấy ải này trên bản đồ!"}
            if "locked" not in (target["status"] or ""):
                return 400, {"ok": False, "message": "Ải này đã được mở khóa từ trước!"}

            if node_num > 1:
                prev = cur.execute(
                    "SELECT status, name FROM realm_nodes WHERE account_id = ? AND realm_id = ? AND num = ?",
                    (acc_id, realm_id, node_num - 1),
                ).fetchone()
                if prev and prev["status"] not in ("done", "boss_done"):
                    return 400, {
                        "ok": False,
                        "message": f"🔒 Cần chinh phục Ải {node_num - 1} ({prev['name']}) bằng cách hạ Boss trước khi mở khóa Ải {node_num}!",
                    }

            cur.execute(
                "UPDATE realm_nodes SET status = 'current' WHERE account_id = ? AND realm_id = ? AND num = ?",
                (acc_id, realm_id, node_num),
            )

        updated = self.repo.get_full_state(acc_id)
        realm_out = next((r for r in updated["realms"] if r["id"] == realm_id), updated["realms"][0] if updated["realms"] else {})
        return 200, {"ok": True, "message": f"🔓 Đã mở khóa Ải {node_num} trên bản đồ!", "realm": realm_out}

    def use_freeze(self, acc_id: str) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
            inv_data = json.loads(user["inventory_json"] or "{}")
            owned_map = inv_data.get("owned", {})
            if user["freeze_count"] <= 0 and owned_map.get("freeze", 0) <= 0:
                return 400, {"ok": False, "message": "Bạn đã hết Đóng băng chuỗi! Hãy mua trong Cửa hàng phép thuật."}

            new_freeze = max(0, user["freeze_count"] - 1)
            owned_map["freeze"] = new_freeze
            inv_data["owned"] = owned_map
            cur.execute("UPDATE accounts SET freeze_count = ?, inventory_json = ? WHERE id = ?", (new_freeze, json.dumps(inv_data), acc_id))
            streak_val = user["streak"]

        return 200, {
            "ok": True,
            "message": f"❄️ Đã kích hoạt Đóng băng chuỗi! Chuỗi {streak_val} ngày của bạn đã được bảo vệ an toàn.",
            "user": self.repo.get_user_summary(acc_id),
        }
