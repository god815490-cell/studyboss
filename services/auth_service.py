"""Service điều phối xác thực (PBKDF2-SHA256), quản lý tài khoản, onboarding & cài đặt (0 raw SQL)."""

import os
from typing import Optional, Tuple

from core.interfaces import StudyRepository
from core.security import hash_password, verify_password

GOAL_LABELS = {
    "high_score": "Thi đạt điểm cao",
    "deep_understand": "Hiểu sâu kiến thức",
    "quick_review": "Ôn nhanh trước thi",
}


class AuthService:
    """Orchestrator cho Login, Signup, Account Switch, Onboarding, Theme, Admin DB Reset."""

    def __init__(self, repo: StudyRepository):
        self.repo = repo

    def login(self, email: str, password: str) -> Tuple[int, dict, Optional[str]]:
        row = self.repo.get_account_auth_by_email(email)
        if not row or not verify_password(password, row["password_hash"]):
            return 401, {"ok": False, "message": "❌ Email hoặc mật khẩu không đúng!"}, None
        return (
            200,
            {"ok": True, "message": f"🏰 Chào mừng {row['full_name']} quay lại cổng thành!", "redirect": "/dashboard"},
            row["id"],
        )

    def switch_account(self, account_id: str, dev_mode: bool) -> Tuple[int, dict, Optional[str]]:
        if not dev_mode:
            return (
                403,
                {"ok": False, "message": "🔒 Chế độ chuyển nhanh tài khoản chỉ mở khi bật DEV_MODE=1. Vui lòng đăng nhập bằng mật khẩu tại /login."},
                None,
            )
        user = self.repo.get_user_summary(account_id)
        if not user:
            return 404, {"ok": False, "message": "Không tìm thấy tài khoản!"}, None
        return (
            200,
            {"ok": True, "message": f"👤 Đã chuyển sang tài khoản {user['full_name']} (Hạng #{user['rank']})!", "user": user},
            account_id,
        )

    def create_account(
        self, full_name: str, email: str, password: str, rpg_class: str
    ) -> Tuple[int, dict, Optional[str]]:
        pw_hash = hash_password(password)
        return self.repo.create_account(
            full_name=full_name.strip(),
            email=email,
            password_hash=pw_hash,
            rpg_class=rpg_class,
        )

    def save_onboarding(
        self, acc_id: str, goal: str, daily_minutes: int, reminder_time: str, rpg_class: str
    ) -> Tuple[int, dict]:
        user = self.repo.update_onboarding(acc_id, goal, daily_minutes, reminder_time, rpg_class)
        return 200, {
            "ok": True,
            "message": f"✅ Đã lưu lối chơi: {GOAL_LABELS[goal]} · {daily_minutes} phút/ngày · Nhắc lúc {reminder_time} · Hệ {rpg_class}!",
            "user": user,
        }

    def update_theme(self, acc_id: str, theme: str) -> Tuple[int, dict]:
        res = self.repo.update_theme(acc_id, theme)
        if isinstance(res, tuple) and len(res) == 2:
            return res
        return 200, {"ok": True, "theme": theme, "message": "🎨 Đã đổi giao diện chủ đề!"}

    def reset_database(self, acc_id: str) -> Tuple[int, dict]:
        if os.environ.get("DEV_MODE", "0") != "1":
            return 403, {"ok": False, "message": "🔒 Chức năng Reset Database bị khóa ở môi trường Production (chỉ mở khi bật DEV_MODE=1)."}
        user = self.repo.get_user_summary(acc_id)
        if not user or not user.get("is_admin"):
            return 403, {"ok": False, "message": "🔒 Chỉ tài khoản Quản trị viên đã đăng nhập mới có quyền Reset Database!"}
        self.repo.init_schema(force_reset=True)
        return 200, {"ok": True, "message": "✅ Đã khôi phục Database gốc thành công!"}
