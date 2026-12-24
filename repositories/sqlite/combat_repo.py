"""SQLite transactions cho nhóm chiến đấu & chấm điểm server-side: Quiz, Boss (P1+P2), Arena, Raid."""

import json
import secrets
from typing import Optional, Tuple

from repositories.sqlite.analytics import log_activity, reward_account_sql, verify_question_sql

SERVER_PHASE2_PAIRS = {0: 0, 1: 1, 2: 2, 3: 3}


def answer_quiz_tx(
    repo, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""
) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        ver = verify_question_sql(cur, acc_id, question_id, selected_index, realm_id)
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
                cur.execute(
                    """
                    UPDATE account_quests
                    SET progress = MIN(target, progress + 1),
                        done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                    WHERE account_id = ? AND quest_id = 'q3'
                    """,
                    (acc_id,),
                )

            if not already_rewarded:
                u_row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
                eq_relic = ""
                if u_row and u_row["inventory_json"]:
                    eq_relic = str((json.loads(u_row["inventory_json"]).get("equipped") or {}).get("relic") or "")
                xp_gain = int(round((30 if diff >= 4 else 20) * (1.25 if eq_relic == "relic_xp" else 1.0)))
                gold_gain = int(round((25 + min(25, s_correct * 5)) * (1.30 if eq_relic == "relic_gold" else 1.0)))
                cur.execute("UPDATE questions SET solved = 1 WHERE id = ?", (ver["db_id"],))
                reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=120)
                cur.execute(
                    """
                    UPDATE account_quests
                    SET progress = MIN(target, progress + 1),
                        done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                    WHERE account_id = ? AND quest_id = 'q1'
                    """,
                    (acc_id,),
                )
            if s_correct >= 5 and diff < 5:
                diff += 1
            log_activity(cur, acc_id, "quiz", xp_earned=xp_gain, gold_earned=gold_gain, is_correct=1)
        else:
            s_wrong += 1
            s_correct = 0
            cur.execute("UPDATE questions SET wrong_attempts = wrong_attempts + 1 WHERE id = ?", (ver["db_id"],))
            if s_wrong >= 2 and diff > 1:
                diff -= 1
            log_activity(cur, acc_id, "quiz", xp_earned=0, gold_earned=0, is_correct=0)

        cur.execute(
            """
            UPDATE account_adaptive
            SET difficulty = ?, streak_correct = ?, streak_wrong = ?, history_json = ?
            WHERE account_id = ?
            """,
            (diff, s_correct, s_wrong, json.dumps(history), acc_id),
        )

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
        "source_excerpt": ver.get("source_excerpt", ""),
        "source_page": ver.get("source_page", 0),
        "confidence_score": ver.get("confidence_score", 0.85),
        "confidence_level": ver.get("confidence_level", "high"),
        "confidence_band": ver.get("confidence_band", "high"),
        "ai_source": ver.get("ai_source", ""),
        "already_rewarded": already_rewarded,
        "rescued_from_dungeon": rescued_from_dungeon,
        "xp_gain": xp_gain,
        "gold_gain": gold_gain,
        "user": repo.get_user_summary(acc_id),
        "adaptive": adaptive_out,
    }


def _boss_phase2_match(cur, acc_id: str, actual_boss_id: str, pairs: list, already_matched: set):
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
        cur.execute(
            "UPDATE boss_progress SET phase2_matched_json = ? WHERE account_id = ? AND boss_id = ?",
            (json.dumps(sorted(already_matched)), acc_id, actual_boss_id),
        )
        return None, True, len(newly_matched) * 70
    if wrong_count == 0:
        return (400, {"ok": False, "message": "Các cặp này đã được nối trước đó! Hãy chọn thêm cặp mới."}), False, 0
    return None, False, 0


def _boss_phase1_attack(cur, acc_id: str, realm_id: str, question_id: Optional[int], selected_index: Optional[int]):
    if question_id is None or selected_index is None:
        return (400, {"ok": False, "message": "Thiếu question_id hoặc selected_index!"}), False, 0
    ver = verify_question_sql(cur, acc_id, question_id, selected_index, realm_id)
    if not ver:
        return (404, {"ok": False, "message": "Không tìm thấy câu hỏi!"}), False, 0
    is_correct = ver["correct"]
    dmg = 0
    if is_correct:
        q_row = cur.execute("SELECT difficulty FROM questions WHERE id = ?", (ver["db_id"],)).fetchone()
        q_diff = int(q_row["difficulty"] or 3) if q_row else 3
        dmg = 150 if q_diff <= 2 else (185 if q_diff == 3 else (225 if q_diff == 4 else 270))
        cur.execute("UPDATE questions SET solved = 1 WHERE id = ?", (ver["db_id"],))
        if ver["wrong_attempts"] > 0:
            cur.execute("UPDATE questions SET wrong_attempts = 0 WHERE id = ?", (ver["db_id"],))
            cur.execute(
                """
                UPDATE account_quests
                SET progress = MIN(target, progress + 1),
                    done = CASE WHEN progress + 1 >= target THEN 1 ELSE done END
                WHERE account_id = ? AND quest_id = 'q3'
                """,
                (acc_id,),
            )
    else:
        cur.execute("UPDATE questions SET wrong_attempts = wrong_attempts + 1 WHERE id = ?", (ver["db_id"],))
    return None, is_correct, dmg


def _boss_use_item(
    cur, acc_id: str, action: str, user: dict, inv_data: dict, owned_map: dict,
    realm_id: str, question_id: Optional[int], pairs: Optional[list],
):
    if action in ("fifty", "skip") and (pairs is not None or question_id is None):
        return (
            400,
            {
                "ok": False,
                "message": "⚠️ Vật phẩm 'Gợi ý 50/50' và 'Bỏ qua câu' chỉ áp dụng cho câu hỏi trắc nghiệm ở Boss Pha 1 (không trừ vật phẩm trong kho).",
            },
        ), "", []

    cnt = owned_map.get(action, 0)
    hidden_indices = []
    if cnt <= 0:
        return (400, {"ok": False, "message": "Bạn đã hết vật phẩm này! Hãy mua thêm trong Cửa hàng phép thuật."}), "", hidden_indices

    if action == "heal":
        if user["hearts"] < user["max_hearts"]:
            owned_map["heal"] = cnt - 1
            inv_data["owned"] = owned_map
            cur.execute(
                "UPDATE accounts SET hearts = hearts + 1, inventory_json = ? WHERE id = ?",
                (json.dumps(inv_data), acc_id),
            )
            return None, "❤️ Đã dùng Bình máu: Hồi phục +1 Tim!", hidden_indices
        return (400, {"ok": False, "message": "Tim của bạn đang đầy!"}), "", hidden_indices

    if action == "fifty":
        ver = verify_question_sql(cur, acc_id, question_id, 0, realm_id)
        if not ver:
            return (
                404,
                {
                    "ok": False,
                    "message": "Không tìm thấy câu hỏi hợp lệ để dùng Gợi ý 50/50 (không trừ vật phẩm trong kho).",
                },
            ), "", []
        owned_map["fifty"] = cnt - 1
        inv_data["owned"] = owned_map
        cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
        c_idx = ver["correct_idx"]
        hidden_indices = [i for i in range(4) if i != c_idx][:2]
        return None, "½ Đã dùng Gợi ý 50/50: Loại bỏ 2 đáp án sai!", hidden_indices

    owned_map["skip"] = cnt - 1
    inv_data["owned"] = owned_map
    cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
    return None, "» Đã bỏ qua đòn tấn công này mà không mất tim!", hidden_indices


def boss_action_tx(
    repo,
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

    with repo.atomic_transaction() as (conn, cur):
        clean_boss_id = (boss_id or "").strip()
        if clean_boss_id:
            boss_row = cur.execute(
                "SELECT * FROM boss_progress WHERE account_id = ? AND boss_id = ?",
                (acc_id, clean_boss_id),
            ).fetchone()
        else:
            boss_row = cur.execute(
                "SELECT * FROM boss_progress WHERE account_id = ? LIMIT 1",
                (acc_id,),
            ).fetchone()
        if not boss_row:
            return 404, {"ok": False, "message": "Không tìm thấy Boss tương ứng cho tài khoản này."}
        boss = dict(boss_row)
        actual_boss_id = boss["boss_id"]
        user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        inv_data = json.loads(user["inventory_json"] or "{}")
        owned_map = inv_data.get("owned", {})
        equipped_relic = str((inv_data.get("equipped") or {}).get("relic") or "")
        effective_max_hearts = 4 if equipped_relic == "relic_heart" else max(3, int(user.get("max_hearts") or 3))
        if int(user.get("max_hearts") or 3) != effective_max_hearts:
            user["max_hearts"] = effective_max_hearts
            cur.execute("UPDATE accounts SET max_hearts = ? WHERE id = ?", (effective_max_hearts, acc_id))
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
                err, is_correct, dmg = _boss_phase2_match(cur, acc_id, actual_boss_id, pairs, already_matched)
            else:
                err, is_correct, dmg = _boss_phase1_attack(cur, acc_id, realm_id, question_id, selected_index)
            if err:
                return err

            if is_correct:
                if equipped_relic == "relic_atk" and dmg > 0:
                    dmg = int(round(dmg * 1.35))
                xp_mult = 1.25 if equipped_relic == "relic_xp" else 1.0
                gold_mult = 1.30 if equipped_relic == "relic_gold" else 1.0
                new_hp = max(0, boss["hp"] - dmg)
                was_defeated = bool(boss["defeated"])
                now_defeated = 1 if (new_hp == 0 or was_defeated) else 0
                cur.execute(
                    "UPDATE boss_progress SET hp = ?, defeated = ? WHERE account_id = ? AND boss_id = ?",
                    (new_hp, now_defeated, acc_id, actual_boss_id),
                )
                if new_hp == 0:
                    xp_rew = int(round((boss["reward_xp"] if not was_defeated else 60) * xp_mult))
                    gold_rew = int(round((boss["reward_gold"] if not was_defeated else 30) * gold_mult))
                    reward_account_sql(cur, acc_id, xp_add=xp_rew, gold_add=gold_rew, raid_dmg_add=dmg * 2)
                    log_activity(cur, acc_id, "boss", xp_earned=xp_rew, gold_earned=gold_rew, is_correct=1)
                    cur.execute("UPDATE account_quests SET progress = target, done = 1 WHERE account_id = ? AND quest_id = 'q2'", (acc_id,))
                    cur.execute(
                        "UPDATE realm_nodes SET status = 'done', accuracy = MAX(accuracy, 90) WHERE account_id = ? AND boss_id = ? AND status = 'current'",
                        (acc_id, actual_boss_id),
                    )
                    msg = f"🎉 Đã hạ gục {boss['name']}! Rớt kho báu +{xp_rew} XP & +{gold_rew} 🪙!"
                else:
                    xp_hit = int(round(45 * xp_mult))
                    gold_hit = int(round(30 * gold_mult))
                    reward_account_sql(cur, acc_id, xp_add=xp_hit, gold_add=gold_hit, raid_dmg_add=dmg)
                    log_activity(cur, acc_id, "boss", xp_earned=xp_hit, gold_earned=gold_hit, is_correct=1)
                    atk_note = " (💍 +35% ATK!)" if equipped_relic == "relic_atk" else ""
                    msg = f"⚔️ Đòn chuẩn xác! Gây -{dmg} HP{atk_note} lên {boss['name']} · Nhận +{xp_hit} XP & +{gold_hit} 🪙!"
            else:
                new_hearts = max(0, int(user["hearts"]) - 1)
                cur.execute("UPDATE accounts SET hearts = ? WHERE id = ?", (new_hearts, acc_id))
                log_activity(cur, acc_id, "boss", xp_earned=0, gold_earned=0, is_correct=0)
                if new_hearts == 0:
                    msg = f"💀 Bạn đã hết tim (0 ❤️) trước đòn phản công của {boss['name']}! Hãy dùng ❤️ Bình máu hoặc ⛺ Nghỉ ngơi hồi sinh."
                else:
                    msg = f"💥 Sai rồi! {boss['name']} phản đòn làm bạn mất 1 ❤️ (còn {new_hearts} ❤️)"
            verified_matched_list = sorted(already_matched)

        elif action in ("heal", "fifty", "skip"):
            err, msg, hidden_indices = _boss_use_item(
                cur, acc_id, action, user, inv_data, owned_map, realm_id, question_id, pairs
            )
            if err:
                return err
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
            cur.execute(
                "UPDATE accounts SET hearts = max_hearts WHERE id = ?",
                (acc_id,),
            )
            msg = f"🔄 Đã triệu hồi lại {boss['name']} với đầy đủ {boss['max_hp']} HP và hồi đầy Tim!"
            verified_matched_list = []

    boss_state = repo.get_bosses_state(acc_id)
    correct_idx_out = None
    explanation_out = ""
    if action == "attack" and question_id is not None:
        conn_r = repo.get_conn()
        try:
            qr = conn_r.cursor().execute(
                "SELECT correct, explanation FROM questions WHERE account_id = ? AND id = ?",
                (acc_id, question_id),
            ).fetchone()
            if qr:
                correct_idx_out = int(qr["correct"])
                explanation_out = qr["explanation"] or ""
        finally:
            repo._close_conn(conn_r)

    return 200, {
        "ok": True,
        "correct": is_correct,
        "correct_index": correct_idx_out,
        "explanation": explanation_out,
        "damage": dmg,
        "hidden_indices": hidden_indices,
        "removed_indices": hidden_indices,
        "phase2_matched": verified_matched_list,
        "message": msg,
        "boss": boss_state["bosses"].get(actual_boss_id, boss_state["boss"]),
        "user": repo.get_user_summary(acc_id),
    }


def arena_duel_tx(repo, acc_id: str, opponent_id: str, match_id: str, answers: list) -> Tuple[int, dict]:
    if opponent_id == acc_id:
        return 400, {"ok": False, "message": "Không thể tự thách đấu chính mình!"}

    q_ids = [a.question_id for a in answers[:3]]
    if len(q_ids) > 1 and len(set(q_ids)) != len(q_ids):
        return 400, {"ok": False, "message": "⚠️ Các hiệp đấu 1v1 phải gồm những câu hỏi khác nhau!"}

    with repo.atomic_transaction() as (conn, cur):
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
            ver = verify_question_sql(cur, acc_id, ans.question_id, ans.selected_index)
            if not ver:
                return 404, {"ok": False, "message": "Không tìm thấy câu hỏi hợp lệ cho hiệp đấu!"}
            if ver["correct"]:
                player_score += 160
            else:
                player_score += 20
                opp_score += 95
            opp_score += 110 if idx % 2 == 0 else 90

        if player_score >= opp_score:
            reward_account_sql(cur, acc_id, xp_add=180, gold_add=120, raid_dmg_add=player_score)
            log_activity(cur, acc_id, "duel", xp_earned=180, gold_earned=120, is_correct=1, meta_text=match_key)
            msg = f"🏆 Chiến thắng 1v1 trước {opp_row['name']} ({player_score} vs {opp_score} sát thương)! Nhận +180 XP & +120 🪙!"
        else:
            reward_account_sql(cur, acc_id, xp_add=40, gold_add=25, raid_dmg_add=player_score)
            reward_account_sql(cur, opp_row["id"], xp_add=120, gold_add=80, raid_dmg_add=opp_score)
            log_activity(cur, acc_id, "duel", xp_earned=40, gold_earned=25, is_correct=0, meta_text=match_key)
            msg = f"⚔️ Trận đấu kịch tính! {opp_row['name']} thắng sát nút ({opp_score} vs {player_score}). Bạn nhận +40 XP & +25 🪙 khích lệ!"

    return 200, {
        "ok": True,
        "player_score": player_score,
        "opp_score": opp_score,
        "message": msg,
        "user": repo.get_user_summary(acc_id),
        "leaderboard": repo.get_public_leaderboard(),
    }
