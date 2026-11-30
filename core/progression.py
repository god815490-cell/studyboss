"""Logic tính toán cấp độ, XP và chu kỳ thời gian học tập."""

import datetime


def total_xp_from_level(level: int, current_level_xp: int = 0) -> int:
    """Tính tổng XP tích lũy từ level hiện tại và XP lẻ trong level."""
    lvl = max(1, int(level))
    base_xp = 125 * lvl * (lvl - 1)
    return base_xp + max(0, int(current_level_xp))


def calculate_level_progress(total_xp: int) -> dict:
    """Quy đổi tổng XP thành level, XP hiện tại, XP cần để lên cấp và phần trăm."""
    rem_xp = max(0, int(total_xp))
    level = 1
    while True:
        xp_next = level * 250
        if rem_xp < xp_next:
            break
        rem_xp -= xp_next
        level += 1
    xp_percent = min(100, int((rem_xp / xp_next) * 100)) if xp_next > 0 else 0
    return {
        "level": level,
        "current_level_xp": rem_xp,
        "xp": rem_xp,
        "xp_next": xp_next,
        "total_xp": max(0, int(total_xp)),
        "xp_percent": xp_percent,
    }


def current_iso_week_key() -> str:
    """Trả về khóa tuần ISO dạng YYYY-Www."""
    iso = datetime.date.today().isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"
