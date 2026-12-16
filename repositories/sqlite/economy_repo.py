"""SQLite transactions cho nhóm kinh tế, SRS, nhiệm vụ & bản đồ: Gold Mine, Shop, Flashcard, Quests, Chest, Map, Freeze."""

import datetime
import json
from typing import Tuple

from core.progression import current_iso_week_key
from repositories.sqlite.analytics import log_activity, reward_account_sql
from repositories.sqlite.queries import query_shop_items

SERVER_MINE_PROBLEMS = {
    0: {"ans": 0, "gold": 60, "xp": 35},
    1: {"ans": 1, "gold": 60, "xp": 35},
    2: {"ans": 2, "gold": 60, "xp": 35},
    3: {"ans": 0, "gold": 60, "xp": 35},
    4: {"ans": 1, "gold": 60, "xp": 35},
}


def earn_gold_tx(repo, acc_id: str, problem_id: int, selected_index: int) -> Tuple[int, dict]:
    prob = SERVER_MINE_PROBLEMS.get(problem_id)
    if not prob:
        return 400, {"ok": False, "message": "Câu đố không tồn tại!"}

    with repo.atomic_transaction() as (conn, cur):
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
        reward_account_sql(cur, acc_id, xp_add=prob["xp"], gold_add=prob["gold"], raid_dmg_add=prob["xp"] * 5)
        log_activity(cur, acc_id, "mine", xp_earned=prob["xp"], gold_earned=prob["gold"], is_correct=1)

    return 200, {
        "ok": True,
        "correct": True,
        "next_problem_id": next_id,
        "message": f"🪙 +{prob['gold']} Vàng · +{prob['xp']} XP (Đào vàng Toán học)!",
        "user": repo.get_user_summary(acc_id),
    }


def skip_mine_question_tx(repo, acc_id: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        row = cur.execute("SELECT active_mine_id FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        expected_id = int(row["active_mine_id"]) if row else 0
        next_id = (expected_id + 1) % len(SERVER_MINE_PROBLEMS)
        cur.execute("UPDATE accounts SET active_mine_id = ? WHERE id = ?", (next_id, acc_id))
    return 200, {"ok": True, "next_problem_id": next_id}


def shop_buy_tx(repo, acc_id: str, item_id: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        item_row = cur.execute("SELECT * FROM shop_catalog WHERE id = ?", (item_id,)).fetchone()
        if not item_row:
            return 404, {"ok": False, "message": "Vật phẩm không tồn tại!"}

        item = dict(item_row)
        user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        inv_data = json.loads(user["inventory_json"] or "{}")
        owned_map = inv_data.get("owned", {})
        equipped_map = inv_data.get("equipped", {})
        cur_owned = owned_map.get(item_id, 1 if item["price"] == 0 else 0)

        if item["category"] in ("avatar", "theme", "frame", "relic", "mount") and cur_owned > 0:
            equipped_map[item["category"]] = item_id
            inv_data["equipped"] = equipped_map
            if item["category"] == "avatar":
                cur.execute("UPDATE accounts SET avatar_icon = ?, title = ?, inventory_json = ? WHERE id = ?", (item["icon"], item["meta_value"], json.dumps(inv_data), acc_id))
            elif item["category"] == "theme":
                cur.execute("UPDATE accounts SET theme_id = ?, inventory_json = ? WHERE id = ?", (item["meta_value"], json.dumps(inv_data), acc_id))
            elif item["category"] == "frame":
                cur.execute("UPDATE accounts SET frame_id = ?, inventory_json = ? WHERE id = ?", (item["meta_value"], json.dumps(inv_data), acc_id))
            elif item["category"] == "relic":
                new_max_h = 4 if item_id == "relic_heart" else 3
                new_h = min(new_max_h, max(int(user["hearts"]), new_max_h if item_id == "relic_heart" else int(user["hearts"])))
                cur.execute("UPDATE accounts SET max_hearts = ?, hearts = ?, inventory_json = ? WHERE id = ?", (new_max_h, new_h, json.dumps(inv_data), acc_id))
            else:
                cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data), acc_id))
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
            elif item["category"] in ("avatar", "theme", "frame", "relic", "mount"):
                equipped_map[item["category"]] = item_id
                inv_data["equipped"] = equipped_map
                if item["category"] == "avatar":
                    cur.execute("UPDATE accounts SET gold = ?, avatar_icon = ?, title = ?, inventory_json = ? WHERE id = ?", (new_gold, item["icon"], item["meta_value"], json.dumps(inv_data), acc_id))
                elif item["category"] == "theme":
                    cur.execute("UPDATE accounts SET gold = ?, theme_id = ?, inventory_json = ? WHERE id = ?", (new_gold, item["meta_value"], json.dumps(inv_data), acc_id))
                elif item["category"] == "frame":
                    cur.execute("UPDATE accounts SET gold = ?, frame_id = ?, inventory_json = ? WHERE id = ?", (new_gold, item["meta_value"], json.dumps(inv_data), acc_id))
                elif item["category"] == "relic":
                    new_max_h = 4 if item_id == "relic_heart" else 3
                    new_h = min(new_max_h, max(int(user["hearts"]), new_max_h if item_id == "relic_heart" else int(user["hearts"])))
                    cur.execute("UPDATE accounts SET gold = ?, max_hearts = ?, hearts = ?, inventory_json = ? WHERE id = ?", (new_gold, new_max_h, new_h, json.dumps(inv_data), acc_id))
                else:
                    cur.execute("UPDATE accounts SET gold = ?, inventory_json = ? WHERE id = ?", (new_gold, json.dumps(inv_data), acc_id))
            else:
                cur.execute("UPDATE accounts SET gold = ?, inventory_json = ? WHERE id = ?", (new_gold, json.dumps(inv_data), acc_id))
            action_res, msg = "bought", f"🛒 Đã mua & kích hoạt {item['name']} (-{item['price']} 🪙)!"

        shop_items = query_shop_items(conn, owned_map, equipped_map)

    user_dto = repo.get_user_summary(acc_id)
    bought_item = next((x for x in shop_items if x["id"] == item_id), None)
    return 200, {
        "ok": True,
        "action": action_res,
        "message": msg,
        "user": user_dto,
        "shop_item": bought_item,
        "shop_items": shop_items,
        "inventory": user_dto["inventory"] if user_dto else {},
        # Lean compat stub cho template shop.html (không chứa realms/questions/chat!)
        "state": {"user": user_dto, "shop_items": shop_items},
    }


def review_flashcard_tx(repo, acc_id: str, flashcard_id: int, rating: str) -> Tuple[int, dict]:
    xp_map = {"again": 10, "hard": 15, "good": 25}
    gold_map = {"again": 5, "hard": 10, "good": 15}
    days_map = {"again": 1, "hard": 3, "good": 7}

    today = datetime.date.today()
    today_str = today.isoformat()
    next_due = (today + datetime.timedelta(days=days_map[rating])).isoformat()

    xp_gain = 0
    gold_gain = 0
    already_reviewed = False

    with repo.atomic_transaction() as (conn, cur):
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
            reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=60)
            log_activity(cur, acc_id, "flashcard", xp_earned=xp_gain, gold_earned=gold_gain, is_correct=1)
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
        "user": repo.get_user_summary(acc_id),
        "quest": q4_out,
    }


def claim_quest_tx(repo, acc_id: str, quest_id: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        q = cur.execute("SELECT * FROM account_quests WHERE account_id = ? AND quest_id = ?", (acc_id, quest_id)).fetchone()
        if not q:
            return 404, {"ok": False, "message": "Nhiệm vụ không tồn tại!"}
        if q["claimed"]:
            return 400, {"ok": False, "message": "Nhiệm vụ này đã nhận thưởng rồi!"}
        if not q["done"] or int(q["progress"]) < int(q["target"]):
            return 400, {"ok": False, "message": f"⚠️ Bạn chưa hoàn thành nhiệm vụ '{q['title']}' ({q['progress']}/{q['target']})!"}
        cur.execute("UPDATE account_quests SET claimed = 1 WHERE account_id = ? AND quest_id = ?", (acc_id, quest_id))
        if q["reward_type"] == "gold":
            reward_account_sql(cur, acc_id, xp_add=25, gold_add=q["reward"])
            log_activity(cur, acc_id, "quest", xp_earned=25, gold_earned=q["reward"])
        else:
            reward_account_sql(cur, acc_id, xp_add=q["reward"], gold_add=40)
            log_activity(cur, acc_id, "quest", xp_earned=q["reward"], gold_earned=40)
        q_title = q["title"]

    quests = repo.get_quests_state(acc_id)
    claimed_q = next((x for x in quests if x["id"] == quest_id), None)
    return 200, {
        "ok": True,
        "message": f"🎁 Đã nhận thưởng nhiệm vụ '{q_title}'!",
        "user": repo.get_user_summary(acc_id),
        "quest": claimed_q,
        "quests": quests,
    }


def reset_quests_tx(repo, acc_id: str) -> Tuple[int, dict]:
    today_str = datetime.date.today().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        row = cur.execute("SELECT last_quest_reset_date FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if row and row["last_quest_reset_date"] == today_str:
            return 429, {"ok": False, "message": "⏳ Bạn đã làm mới bảng nhiệm vụ hôm nay rồi! Hãy quay lại vào ngày mai."}
        cur.execute("UPDATE account_quests SET progress = 0, done = 0, claimed = 0 WHERE account_id = ?", (acc_id,))
        cur.execute("UPDATE accounts SET last_quest_reset_date = ? WHERE id = ?", (today_str, acc_id))

    return 200, {
        "ok": True,
        "message": "🔄 Đã làm mới bảng nhiệm vụ ngày về mốc 0! Hãy làm Quiz, Boss và Flashcard để hoàn thành.",
        "quests": repo.get_quests_state(acc_id),
        "user": repo.get_user_summary(acc_id),
    }


def claim_weekly_chest_tx(repo, acc_id: str) -> Tuple[int, dict]:
    week_key = current_iso_week_key()
    with repo.atomic_transaction() as (conn, cur):
        user = cur.execute("SELECT last_claimed_week FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if user and user["last_claimed_week"] == week_key:
            return 400, {"ok": False, "message": f"Bạn đã mở Rương Tuần ({week_key}) rồi!"}
        cur.execute("UPDATE accounts SET last_claimed_week = ? WHERE id = ?", (week_key, acc_id))
        reward_account_sql(cur, acc_id, xp_add=200, gold_add=300)
        log_activity(cur, acc_id, "weekly_chest", xp_earned=200, gold_earned=300)
    return 200, {
        "ok": True,
        "message": f"🎉 Đã mở Rương Tuần ({week_key}): +300 Vàng & +200 XP!",
        "user": repo.get_user_summary(acc_id),
    }


def unlock_map_node_tx(repo, acc_id: str, realm_id: str, node_num: int) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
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

    realm_out = repo.get_realm_detail(acc_id, realm_id, include_answers=False) or {}
    return 200, {"ok": True, "message": f"🔓 Đã mở khóa Ải {node_num} trên bản đồ!", "realm": realm_out}


def use_freeze_tx(repo, acc_id: str) -> Tuple[int, dict]:
    today_str = datetime.date.today().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        user = dict(cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        if (user.get("last_freeze_date") or "").strip() == today_str:
            return 400, {"ok": False, "message": "❄️ Bạn đã kích hoạt Đóng băng chuỗi cho hôm nay rồi!"}
        inv_data = json.loads(user["inventory_json"] or "{}")
        owned_map = inv_data.get("owned", {})
        if user["freeze_count"] <= 0 and owned_map.get("freeze", 0) <= 0:
            return 400, {"ok": False, "message": "Bạn đã hết Đóng băng chuỗi! Hãy mua trong Cửa hàng phép thuật."}

        new_freeze = max(0, user["freeze_count"] - 1)
        owned_map["freeze"] = new_freeze
        inv_data["owned"] = owned_map
        cur.execute(
            "UPDATE accounts SET freeze_count = ?, last_freeze_date = ?, inventory_json = ? WHERE id = ?",
            (new_freeze, today_str, json.dumps(inv_data), acc_id),
        )
        streak_val = user["streak"]

    return 200, {
        "ok": True,
        "message": f"❄️ Đã kích hoạt Đóng băng chuỗi! Chuỗi {streak_val} ngày của bạn đã được bảo vệ an toàn.",
        "user": repo.get_user_summary(acc_id),
    }
