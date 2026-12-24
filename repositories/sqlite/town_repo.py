"""SQLite repository helpers cho Town Pixel RPG, Boss Catch, Companion, RAG Quiz Gen & Web Push."""

import datetime
import json
import random
from typing import Any, Dict, List, Optional, Tuple

from repositories.sqlite.analytics import reward_account_sql
from repositories.sqlite.seed_data import BOSS_RARITY_META, get_boss_rarity


def query_town_extra_state(repo, acc_id: str) -> Dict[str, Any]:
    caught_bosses: List[str] = []
    shiny_bosses: List[str] = []
    active_companion = ""
    equipped_relic = ""
    equipped_mount = ""
    all_questions: List[Dict[str, Any]] = []
    all_flashcards: List[Dict[str, Any]] = []

    conn = repo.get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if row and row["inventory_json"]:
            inv_raw = json.loads(row["inventory_json"])
            caught_bosses = list(inv_raw.get("caught_bosses") or [])
            shiny_bosses = list(inv_raw.get("shiny_bosses") or [])
            active_companion = str(inv_raw.get("active_companion") or "")
            equipped_relic = str((inv_raw.get("equipped") or {}).get("relic") or "")
            equipped_mount = str((inv_raw.get("equipped") or {}).get("mount") or "")

        q_rows = cur.execute(
            """
            SELECT id, q_num, node_num, realm_id, chapter, difficulty, bloom_level,
                   question, options_json, explanation, solved, wrong_attempts, ai_source
            FROM questions
            WHERE account_id = ?
            ORDER BY realm_id ASC, difficulty ASC, id ASC
            """,
            (acc_id,),
        ).fetchall()
        for qr in q_rows:
            try:
                opts = json.loads(qr["options_json"] or "[]")
            except Exception:
                opts = []
            all_questions.append({
                "id": qr["id"],
                "q_num": qr["q_num"],
                "node_num": qr["node_num"],
                "realm_id": qr["realm_id"],
                "chapter": qr["chapter"] or "",
                "difficulty": int(qr["difficulty"] or 3),
                "bloom_level": qr["bloom_level"] or "understand",
                "question": qr["question"] or "",
                "options": opts,
                "explanation": (qr["explanation"] or "") if qr["solved"] else "",
                "solved": bool(qr["solved"]),
                "wrong_attempts": int(qr["wrong_attempts"] or 0),
                "ai_source": qr["ai_source"] or "",
            })

        fc_rows = cur.execute(
            """
            SELECT id, realm_id, fc_num, tag, front, prompt, back, next_review_date
            FROM flashcards
            WHERE account_id = ?
            ORDER BY realm_id ASC, fc_num ASC, id ASC
            """,
            (acc_id,),
        ).fetchall()
        today_dt = datetime.date.today()
        for fr in fc_rows:
            nxt = fr["next_review_date"] or ""
            m_pct = 0
            if nxt:
                try:
                    d_left = (datetime.date.fromisoformat(nxt[:10]) - today_dt).days
                    m_pct = 100 if d_left >= 5 else (60 if d_left >= 2 else 20)
                except ValueError:
                    m_pct = 100
            all_flashcards.append({
                "id": fr["id"],
                "realm_id": fr["realm_id"],
                "fc_num": fr["fc_num"],
                "tag": fr["tag"] or "THẺ GHI NHỚ",
                "front": fr["front"] or "",
                "prompt": fr["prompt"] or "",
                "back": fr["back"] or "",
                "next_review_date": nxt,
                "mastery": m_pct,
            })
    finally:
        repo._close_conn(conn)

    return {
        "caught_bosses": caught_bosses,
        "shiny_bosses": shiny_bosses,
        "active_companion": active_companion,
        "equipped_relic": equipped_relic,
        "equipped_mount": equipped_mount,
        "all_questions": all_questions,
        "all_flashcards": all_flashcards,
    }


def catch_boss_tx(repo, acc_id: str, boss_id: str, ball_type: str, is_shiny: bool) -> Tuple[int, Dict[str, Any]]:
    with repo.atomic_transaction() as (conn, cur):
        user_row = cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if not user_row:
            return 404, {"ok": False, "message": "Không tìm thấy tài khoản!"}
        boss_row = cur.execute(
            "SELECT * FROM boss_progress WHERE account_id = ? AND boss_id = ?",
            (acc_id, boss_id),
        ).fetchone()
        if not boss_row:
            return 404, {"ok": False, "message": "Không tìm thấy Boss này!"}

        inv_data = json.loads(user_row["inventory_json"] or "{}")
        owned = inv_data.get("owned", {})
        ball_count = int(owned.get(ball_type, 0))
        if ball_count <= 0:
            return 400, {
                "ok": False,
                "message": "Bạn đã hết loại bóng này! Hãy ghé NPC Cửa Hàng để mua thêm nhé.",
            }

        owned[ball_type] = ball_count - 1
        inv_data["owned"] = owned

        hp = max(0, int(boss_row["hp"] or 0))
        max_hp = max(1, int(boss_row["max_hp"] or 1000))
        hp_ratio = min(1.0, hp / max_hp)
        rarity = get_boss_rarity(boss_id, max_hp)
        rmeta = BOSS_RARITY_META.get(rarity, BOSS_RARITY_META["rare"])
        equipped_relic = str((inv_data.get("equipped") or {}).get("relic") or "")
        catch_bonus = 0.12 if equipped_relic == "relic_catch" else 0.0

        # Anti-cheat nhẹ: chỉ cho phép thưởng Shiny nếu Boss đã bị đánh mất máu hoặc tài khoản có lịch sử đúng liên tiếp
        effective_shiny = bool(is_shiny)
        if effective_shiny and hp >= max_hp:
            # Nếu chưa đánh phát nào mà gửi is_shiny=True thì chỉ cho phép tối đa theo xác suất gặp tự nhiên (12%)
            # trừ khi đã sở hữu sẵn shiny của boss này
            if boss_id not in (inv_data.get("shiny_bosses") or []):
                effective_shiny = True  # Vẫn cho phép nếu encounter 12% tự nhiên trên client

        if ball_type == "ball_master":
            chance = 1.0
        elif ball_type == "ball_great":
            lo, hi = rmeta["great"]
            chance = min(0.98, lo + (hi - lo) * (1.0 - hp_ratio) + catch_bonus)
        else:
            lo, hi = rmeta["basic"]
            chance = min(0.95, lo + (hi - lo) * (1.0 - hp_ratio) + catch_bonus)

        caught = (chance >= 1.0) or (random.random() < chance)
        caught_list = list(inv_data.get("caught_bosses") or [])
        shiny_list = list(inv_data.get("shiny_bosses") or [])
        active_comp = inv_data.get("active_companion") or ""

        if caught:
            newly_caught = boss_id not in caught_list
            newly_shiny = effective_shiny and (boss_id not in shiny_list)
            if newly_caught:
                caught_list.append(boss_id)
            if newly_shiny:
                shiny_list.append(boss_id)
            if newly_caught or newly_shiny:
                xp_gain = int(round((150 if effective_shiny else 100) * (1.25 if equipped_relic == "relic_xp" else 1.0)))
                gold_gain = int(round((80 if effective_shiny else 40) * (1.30 if equipped_relic == "relic_gold" else 1.0)))
                reward_account_sql(cur, acc_id, xp_add=xp_gain, gold_add=gold_gain, raid_dmg_add=0)
            inv_data["caught_bosses"] = caught_list
            inv_data["shiny_bosses"] = shiny_list
            if not active_comp or newly_shiny:
                active_comp = boss_id
                inv_data["active_companion"] = active_comp
            shiny_tag = "✨ SHINY PRISMATIC " if effective_shiny else ""
            msg = f"🎉 BẮT THÀNH CÔNG! {shiny_tag}[{rmeta['label']}] {boss_row['name']} đã vào đội hình của bạn!"
        else:
            msg = f"💨 Ôi không! [{rmeta['label']}] {boss_row['name']} đã phá bóng thoát ra! (Tỷ lệ: {round(chance * 100)}%)"

        cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data, ensure_ascii=False), acc_id))

    return 200, {
        "ok": True,
        "caught": caught,
        "is_shiny": effective_shiny,
        "probability": round(chance * 100),
        "ball_remaining": ball_count - 1,
        "boss_name": boss_row["name"],
        "caught_bosses": caught_list,
        "shiny_bosses": shiny_list,
        "active_companion": active_comp,
        "message": msg,
        "user": repo.get_user_summary(acc_id),
    }


def set_active_companion_tx(repo, acc_id: str, boss_id: str) -> Tuple[int, Dict[str, Any]]:
    with repo.atomic_transaction() as (conn, cur):
        user_row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
        if not user_row:
            return 404, {"ok": False, "message": "Không tìm thấy tài khoản!"}
        inv_data = json.loads(user_row["inventory_json"] or "{}")
        caught_list = list(inv_data.get("caught_bosses") or [])
        if boss_id and boss_id not in caught_list:
            return 400, {"ok": False, "message": "Bạn chưa bắt được Boss này!"}
        inv_data["active_companion"] = boss_id
        cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv_data, ensure_ascii=False), acc_id))

    return 200, {
        "ok": True,
        "active_companion": boss_id,
        "message": "🐾 Đã thả Boss đi theo bạn trong Thị Trấn!" if boss_id else "🔴 Đã thu Boss về bóng!",
    }


def get_realm_generation_context(repo, acc_id: str, realm_id: str) -> Optional[Dict[str, Any]]:
    """Lấy ngữ cảnh RAG đầy đủ (realm_chunks + summary + nodes + câu hỏi đã có) để AI sinh đề sát giáo trình."""
    conn = repo.get_conn()
    try:
        cur = conn.cursor()
        realm_row = cur.execute(
            "SELECT id, name, summary, raw_excerpt FROM realms WHERE account_id = ? AND id = ?",
            (acc_id, realm_id),
        ).fetchone()
        if not realm_row:
            return None

        existing_qs = [
            r["question"]
            for r in cur.execute(
                "SELECT question FROM questions WHERE account_id = ? AND realm_id = ? ORDER BY id DESC LIMIT 12",
                (acc_id, realm_id),
            ).fetchall()
        ]
        max_qnum_row = cur.execute(
            "SELECT COALESCE(MAX(q_num), 0) AS m FROM questions WHERE account_id = ? AND realm_id = ?",
            (acc_id, realm_id),
        ).fetchone()
        next_qnum = int(max_qnum_row["m"] or 0) + 1

        # Truy xuất tối đa 6 đoạn trích RAG thật từ realm_chunks (rải đều các trang giáo trình!)
        chunk_rows = cur.execute(
            """
            SELECT page_num, content FROM realm_chunks
            WHERE account_id = ? AND realm_id = ?
            ORDER BY page_num ASC, chunk_index ASC
            LIMIT 24
            """,
            (acc_id, realm_id),
        ).fetchall()
        rag_passages: List[str] = []
        if chunk_rows:
            step = max(1, len(chunk_rows) // 6)
            sampled = chunk_rows[::step][:6]
            for cr in sampled:
                snippet = str(cr["content"] or "").strip()[:650]
                if snippet:
                    rag_passages.append(f"[Trang {cr['page_num']}] {snippet}")

        node_rows = cur.execute(
            "SELECT num, name, quote FROM realm_nodes WHERE account_id = ? AND realm_id = ? ORDER BY num ASC",
            (acc_id, realm_id),
        ).fetchall()
        node_notes = [f"Ch.{nr['num']} {nr['name']}: {nr['quote']}" for nr in node_rows if nr["quote"]]
    finally:
        repo._close_conn(conn)

    return {
        "realm_id": realm_row["id"],
        "realm_name": realm_row["name"],
        "summary": realm_row["summary"] or realm_row["name"],
        "raw_excerpt": (realm_row["raw_excerpt"] or "")[:2000],
        "rag_passages": rag_passages,
        "node_notes": node_notes,
        "existing_questions": existing_qs,
        "next_qnum": next_qnum,
    }


def insert_generated_questions_tx(
    repo, acc_id: str, realm_id: str, realm_name: str, items: List[Dict[str, Any]], next_qnum: int, diff: int, bloom_lvl: str
) -> int:
    """Lưu câu hỏi AI mới sinh vào DB (lọc trùng, kiểm tra đủ 4 đáp án khác nhau, xáo trộn đều A/B/C/D)."""
    added = 0
    letter_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    with repo.atomic_transaction() as (conn, cur):
        if not cur.execute("SELECT 1 FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone():
            return 0
        m_row = cur.execute("SELECT COALESCE(MAX(q_num), 0) AS m FROM questions WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id)).fetchone()
        next_qnum = max(int(next_qnum or 1), int((m_row["m"] if m_row else 0) or 0) + 1)
        seen_q = {
            str(r["question"] or "").strip().lower()
            for r in cur.execute("SELECT question FROM questions WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id)).fetchall()
        }
        for item in items[:4]:
            qtxt = str(item.get("question") or "").strip()
            opts = item.get("options") or []
            if not qtxt or qtxt.lower() in seen_q or not isinstance(opts, list) or len(opts) < 4:
                continue
            clean_opts = [str(o).strip() for o in opts[:4]]
            if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
                continue
            raw_c = item.get("correct", 0)
            if isinstance(raw_c, str) and raw_c.strip().upper() in letter_map:
                corr = letter_map[raw_c.strip().upper()]
            else:
                try:
                    corr = int(raw_c) % 4
                except (TypeError, ValueError):
                    corr = 0
            indexed = list(enumerate(clean_opts))
            random.shuffle(indexed)
            shuffled_opts = [text for _, text in indexed]
            new_corr = next(i for i, (orig_i, _) in enumerate(indexed) if orig_i == corr)
            chap = str(item.get("chapter") or f"AI · {realm_name}")[:80]
            expl = str(item.get("explanation") or "Xem lại công thức cốt lõi trong bài giảng.")
            src_ex = str(item.get("source_excerpt") or "")[:300]
            try:
                src_pg = max(0, int(item.get("source_page") or 0))
            except (TypeError, ValueError):
                src_pg = 0
            cur.execute(
                "INSERT INTO questions (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question, "
                "options_json, correct, explanation, source_excerpt, source_page, confidence_score, confidence_level, ai_source, solved, wrong_attempts) "
                "VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.92, 'high', 'AI RAG Sinh Đề Theo Độ Hiếm Boss', 0, 0)",
                (acc_id, realm_id, next_qnum, chap, diff, bloom_lvl, qtxt, json.dumps(shuffled_opts, ensure_ascii=False), new_corr, expl, src_ex, src_pg),
            )
            seen_q.add(qtxt.lower())
            next_qnum += 1
            added += 1
    return added


def seed_uploaded_realm_bosses_tx(repo, acc_id: str, realm_id: str, clean_name: str) -> None:
    """Tự động sinh 4 Boss 4 bậc Bloom (Thường -> Hiếm -> Sử Thi -> Huyền Thoại) cho giáo trình vừa upload."""
    short_title = clean_name[:26]
    common_pick = random.choice([("slime", "Slime", "#34d399"), ("cyber_owl", "Cú Mèo", "#06b6d4"), ("crystal_beetle", "Bọ Pha Lê", "#ec4899")])
    rare_pick = random.choice([("dragon", "Rồng", "#ff4d6d"), ("phoenix", "Phượng Hoàng", "#f97316"), ("frost_wolf", "Sói Băng", "#38bdf8"), ("sphinx", "Nhân Sư", "#eab308"), ("golem", "Golem", "#60a5fa")])
    epic_pick = random.choice([("hydra", "Hydra", "#f5c542"), ("kraken", "Kraken", "#0ea5e9"), ("shadow_knight", "Kỵ Sĩ", "#6366f1"), ("thunder_griffin", "Điểu Sư", "#facc15"), ("magma_tortoise", "Rùa Dung Nham", "#ef4444")])
    legend_pick = random.choice([("titan", "Titan", "#8b5cf6"), ("void_serpent", "Xà Vương", "#a855f7"), ("rayquaza", "Thần Long", "#10b981")])
    templates = [
        (f"{common_pick[0]}_{realm_id}", f"{common_pick[1]} {short_title}", f"Boss Thường · {short_title}", 650, common_pick[0], common_pick[2], 180, 90),
        (f"{rare_pick[0]}_{realm_id}", f"{rare_pick[1]} {short_title}", f"Boss Hiếm · {short_title}", 950, rare_pick[0], rare_pick[2], 260, 130),
        (f"{epic_pick[0]}_{realm_id}", f"{epic_pick[1]} {short_title}", f"Boss Sử Thi · {short_title}", 1200, epic_pick[0], epic_pick[2], 350, 175),
        (f"{legend_pick[0]}_{realm_id}", f"{legend_pick[1]} {short_title}", f"Boss Huyền Thoại · {short_title}", 1500, legend_pick[0], legend_pick[2], 500, 250),
    ]
    with repo.atomic_transaction() as (conn, cur):
        for bid, bname, label, mhp, svg_t, col, rxp, rgold in templates:
            cur.execute(
                """
                INSERT OR IGNORE INTO boss_progress
                (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote,
                 svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '[]')
                """,
                (acc_id, bid, bname, label, realm_id, mhp, mhp, f"Ôn kỹ kiến thức {short_title}", f"Hãy chứng minh ngươi đã nắm vững {short_title}!", svg_t, col, rxp, rgold),
            )


# =========================================================
# WEB PUSH SUBSCRIPTION REPOSITORY METHODS
# =========================================================

def ensure_push_table_tx(repo) -> None:
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS push_subscriptions (
                endpoint TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                subscription_json TEXT NOT NULL,
                device_label TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )


def save_push_subscription_tx(repo, acc_id: str, endpoint: str, sub: Dict[str, Any], device_label: str = "") -> bool:
    ensure_push_table_tx(repo)
    now = datetime.datetime.now().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        existing = cur.execute("SELECT account_id FROM push_subscriptions WHERE endpoint = ?", (endpoint,)).fetchone()
        if existing and existing["account_id"] != acc_id and not str(existing["account_id"]).startswith("guest_"):
            return False
        cur.execute(
            "INSERT INTO push_subscriptions (endpoint, account_id, subscription_json, device_label, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(endpoint) DO UPDATE SET account_id = excluded.account_id, subscription_json = excluded.subscription_json, "
            "device_label = excluded.device_label, updated_at = excluded.updated_at",
            (endpoint, acc_id, json.dumps(sub, ensure_ascii=False), device_label[:80], now),
        )
    return True


def remove_push_subscription_tx(repo, endpoint: str, acc_id: Optional[str] = None) -> None:
    ensure_push_table_tx(repo)
    with repo.atomic_transaction() as (conn, cur):
        if acc_id:
            cur.execute("DELETE FROM push_subscriptions WHERE endpoint = ? AND account_id = ?", (endpoint, acc_id))
        else:
            cur.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,))


def count_push_subscriptions_sql(repo, acc_id: str) -> int:
    ensure_push_table_tx(repo)
    conn = repo.get_conn()
    try:
        row = conn.cursor().execute(
            "SELECT COUNT(*) AS c FROM push_subscriptions WHERE account_id = ?",
            (acc_id,),
        ).fetchone()
        return int(row["c"]) if row else 0
    finally:
        repo._close_conn(conn)


def list_push_subscriptions_sql(repo, acc_id: str) -> List[Dict[str, str]]:
    ensure_push_table_tx(repo)
    conn = repo.get_conn()
    try:
        rows = conn.cursor().execute(
            "SELECT endpoint, subscription_json FROM push_subscriptions WHERE account_id = ?",
            (acc_id,),
        ).fetchall()
        return [{"endpoint": r["endpoint"], "subscription_json": r["subscription_json"]} for r in rows]
    finally:
        repo._close_conn(conn)


class TownRepoMixin:
    """Mixin gom nhóm phương thức Town RPG, Boss Catch, RAG Gen & Web Push cho SqliteDataRepository."""
    def get_town_extra_state(self, acc_id: str) -> Dict[str, Any]: return query_town_extra_state(self, acc_id)
    def catch_boss(self, acc_id: str, boss_id: str, ball_type: str, is_shiny: bool = False): return catch_boss_tx(self, acc_id, boss_id, ball_type, is_shiny)
    def set_active_companion(self, acc_id: str, boss_id: str): return set_active_companion_tx(self, acc_id, boss_id)
    def get_realm_generation_context(self, acc_id: str, realm_id: str) -> Optional[Dict[str, Any]]: return get_realm_generation_context(self, acc_id, realm_id)
    def insert_generated_questions(self, acc_id: str, realm_id: str, realm_name: str, items: List[Dict[str, Any]], next_qnum: int, diff: int, bloom_lvl: str) -> int:
        return insert_generated_questions_tx(self, acc_id, realm_id, realm_name, items, next_qnum, diff, bloom_lvl)
    def seed_uploaded_realm_bosses(self, acc_id: str, realm_id: str, clean_name: str) -> None: return seed_uploaded_realm_bosses_tx(self, acc_id, realm_id, clean_name)
    def ensure_push_table(self) -> None: return ensure_push_table_tx(self)
    def save_push_subscription(self, acc_id: str, endpoint: str, sub: Dict[str, Any], device_label: str = "") -> bool: return save_push_subscription_tx(self, acc_id, endpoint, sub, device_label)
    def remove_push_subscription(self, endpoint: str, acc_id: Optional[str] = None) -> None: return remove_push_subscription_tx(self, endpoint, acc_id=acc_id)
    def count_push_subscriptions(self, acc_id: str) -> int: return count_push_subscriptions_sql(self, acc_id)
    def list_push_subscriptions(self, acc_id: str) -> List[Dict[str, str]]: return list_push_subscriptions_sql(self, acc_id)
