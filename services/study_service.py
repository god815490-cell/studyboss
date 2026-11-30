"""Service điều phối nghiệp vụ học tập, phân tích tài liệu AI và Gia sư Gauss."""

import datetime
import json
import re
from typing import Any, Dict, Tuple

from core.interfaces import AIGateway, DocumentExtractor
from repositories.sqlite_repo import SqliteDataRepository


class StudyService:
    """Orchestrator cho Upload tài liệu, Tái tạo Realm, Xóa Realm và Gia sư Gauss."""

    def __init__(
        self,
        repo: SqliteDataRepository,
        extractor: DocumentExtractor,
        ai_gateway: AIGateway,
    ):
        self.repo = repo
        self.extractor = extractor
        self.ai_gateway = ai_gateway

    def extract_document(self, filename: str, content_bytes: bytes) -> Dict[str, Any]:
        return self.extractor.extract(filename, content_bytes)

    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        return self.ai_gateway.analyze_document(clean_name, full_text, pages_count)

    def save_uploaded_realm(
        self, acc_id: str, clean_name: str, extract_meta: dict, ai_result: dict
    ) -> dict:
        now_iso = datetime.datetime.now().isoformat()
        with self.repo.atomic_transaction() as (conn, cur):
            base_slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "realm"
            realm_id = base_slug
            idx_s = 1
            while cur.execute("SELECT 1 FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone():
                idx_s += 1
                realm_id = f"{base_slug}-{idx_s}"

            boss_info = ai_result["boss"]
            custom_boss_id = f"boss_{realm_id[:14].replace('-', '_')}"

            cur.execute("""
            INSERT INTO realms
            (account_id, id, name, symbol, pages, analyzed_pages, was_truncated, summary, ai_source, ai_warning, raw_excerpt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                acc_id, realm_id, clean_name, ai_result["symbol"],
                extract_meta["total_pages"], extract_meta["analyzed_pages"],
                1 if extract_meta["was_truncated"] else 0,
                ai_result["summary"], ai_result["ai_source"], ai_result.get("ai_warning", ""),
                extract_meta["full_text"][:2000], now_iso,
            ))

            cur.execute("""
            INSERT OR REPLACE INTO boss_progress
            (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote, svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '#f5c542', ?, ?, 0, '[]')
            """, (
                acc_id, custom_boss_id, boss_info["name"],
                f"Boss Học Phần · {clean_name[:22]}", realm_id,
                boss_info["hp"], boss_info["max_hp"], boss_info["weakness"],
                boss_info["quote"], boss_info["svg_type"],
                boss_info["reward_xp"], boss_info["reward_gold"],
            ))

            for i, n in enumerate(ai_result["nodes"]):
                b_id = custom_boss_id if i == 0 else n["boss_id"]
                b_name = boss_info["name"] if i == 0 else n["boss_name"]
                cur.execute("""
                INSERT INTO realm_nodes
                (account_id, realm_id, num, name, area, boss_id, boss_name, status, quiz_count, fc_count, accuracy, quote)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    acc_id, realm_id, n["num"], n["name"], n["area"],
                    b_id, b_name, n["status"], len(ai_result["quiz_bank"]), len(ai_result["flashcards"]), 0, n["quote"],
                ))

            for q in ai_result["quiz_bank"]:
                cur.execute("""
                INSERT INTO questions
                (account_id, realm_id, q_num, chapter, question, options_json, correct, explanation, solved, wrong_attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """, (
                    acc_id, realm_id, q["id"], q["chapter"], q["question"],
                    json.dumps(q["options"], ensure_ascii=False), q["correct"], q["explanation"],
                ))

            for fc in ai_result["flashcards"]:
                cur.execute("""
                INSERT INTO flashcards
                (account_id, realm_id, fc_num, tag, front, prompt, back, next_review_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, '')
                """, (acc_id, realm_id, fc["id"], fc["tag"], fc["front"], fc["prompt"], fc["back"]))

            self.repo.reward_account_sql(cur, acc_id, xp_add=120, gold_add=80)
            self.repo.log_activity(cur, acc_id, "upload", xp_earned=120, gold_earned=80, meta_text=clean_name)

        st = self.repo.get_full_state(acc_id, include_answers=False)
        return next(r for r in st["realms"] if r["id"] == realm_id)

    def regenerate_realm(self, acc_id: str, realm_id: str, custom_topic: str) -> dict:
        st_prev = self.repo.get_full_state(acc_id, include_answers=False)
        realms = st_prev.get("realms") or []
        realm_prev = next((r for r in realms if r["id"] == realm_id), realms[0] if realms else None)
        if not realm_prev or not realm_prev.get("id"):
            raise ValueError("Chưa có giáo trình nào để tái tạo nội dung!")

        source_text = (
            custom_topic
            or realm_prev.get("raw_excerpt")
            or realm_prev.get("summary")
            or " ".join(n.get("quote", "") for n in realm_prev.get("nodes", []))
        )
        ai_result = self.ai_gateway.analyze_document(realm_prev["name"], source_text, realm_prev.get("pages", 10))

        with self.repo.atomic_transaction() as (conn, cur):
            cur.execute(
                "UPDATE realms SET summary = ?, ai_source = ?, ai_warning = ? WHERE account_id = ? AND id = ?",
                (ai_result["summary"], ai_result["ai_source"], ai_result.get("ai_warning", ""), acc_id, realm_prev["id"]),
            )
            boss_row = cur.execute(
                "SELECT boss_id FROM boss_progress WHERE account_id = ? AND realm_id = ? ORDER BY boss_id LIMIT 1",
                (acc_id, realm_prev["id"]),
            ).fetchone()
            if not boss_row:
                raise ValueError("Không tìm thấy Boss của giáo trình cần tái tạo.")
            custom_boss_id = boss_row["boss_id"]
            boss_info = ai_result["boss"]
            cur.execute(
                """
                UPDATE boss_progress
                SET name = ?, chapter_label = ?, hp = ?, max_hp = ?, weakness = ?,
                    quote = ?, svg_type = ?, reward_xp = ?, reward_gold = ?,
                    defeated = 0, phase2_matched_json = '[]'
                WHERE account_id = ? AND boss_id = ? AND realm_id = ?
                """,
                (
                    boss_info["name"], f"Boss Học Phần · {realm_prev['name'][:22]}",
                    boss_info["hp"], boss_info["max_hp"], boss_info["weakness"],
                    boss_info["quote"], boss_info["svg_type"],
                    boss_info["reward_xp"], boss_info["reward_gold"],
                    acc_id, custom_boss_id, realm_prev["id"],
                ),
            )
            cur.execute("DELETE FROM realm_nodes WHERE account_id = ? AND realm_id = ?", (acc_id, realm_prev["id"]))
            for i, node in enumerate(ai_result["nodes"]):
                node_boss_id = custom_boss_id if i == 0 else node["boss_id"]
                node_boss_name = boss_info["name"] if i == 0 else node["boss_name"]
                cur.execute(
                    """
                    INSERT INTO realm_nodes
                    (account_id, realm_id, num, name, area, boss_id, boss_name, status,
                     quiz_count, fc_count, accuracy, quote)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        acc_id, realm_prev["id"], node["num"], node["name"], node["area"],
                        node_boss_id, node_boss_name, node["status"],
                        len(ai_result["quiz_bank"]), len(ai_result["flashcards"]), node["quote"],
                    ),
                )
            cur.execute("DELETE FROM questions WHERE account_id = ? AND realm_id = ?", (acc_id, realm_prev["id"]))
            for q in ai_result["quiz_bank"]:
                cur.execute(
                    """
                    INSERT INTO questions (account_id, realm_id, q_num, chapter, question, options_json, correct, explanation, solved, wrong_attempts)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                    """,
                    (acc_id, realm_prev["id"], q["id"], q["chapter"], q["question"], json.dumps(q["options"], ensure_ascii=False), q["correct"], q["explanation"]),
                )
            cur.execute("DELETE FROM flashcards WHERE account_id = ? AND realm_id = ?", (acc_id, realm_prev["id"]))
            for fc in ai_result["flashcards"]:
                cur.execute(
                    """
                    INSERT INTO flashcards (account_id, realm_id, fc_num, tag, front, prompt, back, next_review_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, '')
                    """,
                    (acc_id, realm_prev["id"], fc["id"], fc["tag"], fc["front"], fc["prompt"], fc["back"]),
                )

        st_after = self.repo.get_full_state(acc_id, include_answers=False)
        return next((r for r in st_after["realms"] if r["id"] == realm_prev["id"]), st_after["realms"][0])

    def ask_gauss(self, acc_id: str, question: str, realm_id: str) -> Tuple[dict, dict]:
        st_read = self.repo.get_full_state(acc_id, include_answers=False)
        realms = st_read.get("realms") or []
        realm = next((r for r in realms if r["id"] == realm_id), realms[0] if realms else {"name": "Chưa có giáo trình", "summary": "", "nodes": []})
        realm_summary = realm.get("summary") or " ".join(n.get("quote", "") for n in realm.get("nodes", []))
        reply = self.ai_gateway.ask_tutor(question, realm["name"], realm_summary, st_read["user"]["name"])

        now_iso = datetime.datetime.now().isoformat()
        with self.repo.atomic_transaction() as (conn, cur):
            cur.execute(
                "INSERT INTO chat_messages (account_id, role, text, formula_json, created_at) VALUES (?, 'user', ?, '[]', ?)",
                (acc_id, question, now_iso),
            )
            cur.execute(
                "INSERT INTO chat_messages (account_id, role, text, formula_json, created_at) VALUES (?, 'assistant', ?, ?, ?)",
                (acc_id, reply["text"], json.dumps(reply.get("formula", []), ensure_ascii=False), now_iso),
            )
            cur.execute("""
            DELETE FROM chat_messages
            WHERE account_id = ? AND id NOT IN (
                SELECT id FROM chat_messages WHERE account_id = ? ORDER BY id DESC LIMIT 100
            )
            """, (acc_id, acc_id))
            rewardable = bool(reply.get("rewardable", True))
            if rewardable:
                self.repo.reward_account_sql(cur, acc_id, xp_add=15, gold_add=10)
                self.repo.log_activity(cur, acc_id, "gauss", xp_earned=15, gold_earned=10)

        reply["rewardable"] = rewardable
        return reply, self.repo.get_user_summary(acc_id)

    def delete_realm(self, acc_id: str, realm_id: str) -> Tuple[int, dict]:
        with self.repo.atomic_transaction() as (conn, cur):
            row = cur.execute("SELECT name FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone()
            if not row:
                return 404, {"ok": False, "message": "Không tìm thấy giáo trình này!"}
            cur.execute("DELETE FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id))
            cur.execute("DELETE FROM boss_progress WHERE account_id = ? AND realm_id = ? AND boss_id LIKE 'boss_%'", (acc_id, realm_id))
            deleted_name = row["name"]
        return 200, {"ok": True, "message": f"🗑️ Đã xóa giáo trình '{deleted_name}' cùng toàn bộ Quiz/Flashcard liên quan!"}
