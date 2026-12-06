"""
Script tải tự động KaTeX (CSS, JS, Fonts) và DOMPurify về thư mục static/ để chạy Offline 100%.
Chạy 1 lần khi máy có mạng: python setup_offline.py
"""
import io
import os
import tarfile
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
KATEX_DIR = STATIC_DIR / "katex"
JS_DIR = STATIC_DIR / "js"
FONTS_DIR = STATIC_DIR / "fonts"

KATEX_VER = "0.16.11"
DOMPURIFY_VER = "3.1.6"

OFFLINE_FONTS = {
    "Philosopher-Bold.woff2": "https://fonts.gstatic.com/s/philosopher/v21/vEFI2_5QCwIS4_Dhez5jcWjValgU8tc.woff2",
    "BeVietnamPro-Regular.woff2": "https://fonts.gstatic.com/s/bevietnampro/v12/QdVPSTAyLFyeg_IDWvOJmVES_Hw4BXo.woff2",
    "BeVietnamPro-SemiBold.woff2": "https://fonts.gstatic.com/s/bevietnampro/v12/QdVMSTAyLFyeg_IDWvOJmVES_HToIW86Rb0.woff2",
    "BeVietnamPro-Bold.woff2": "https://fonts.gstatic.com/s/bevietnampro/v12/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG86Rb0.woff2",
    "JetBrainsMono-Bold.woff2": "https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbY2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8L6tTNVOV.woff2",
}


def download_file(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Đang tải {url} -> {dest.relative_to(BASE_DIR)} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "StudyBoss-OfflineSetup/3.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read(25 * 1024 * 1024 + 1)
        if len(data) > 25 * 1024 * 1024:
            raise ValueError('Tệp tải về vượt quá giới hạn an toàn 25MB!')
        dest.write_bytes(data)


def main():
    print("=== StudyBoss 3.1 - Cài đặt tài nguyên Offline ===")
    try:
        # 1. Tải gói KaTeX đầy đủ (bao gồm thư mục fonts/)
        katex_tar_url = f"https://github.com/KaTeX/KaTeX/releases/download/v{KATEX_VER}/katex.tar.gz"
        print(f"Đang tải KaTeX v{KATEX_VER} từ GitHub Releases...")
        req = urllib.request.Request(katex_tar_url, headers={"User-Agent": "StudyBoss-OfflineSetup/3.1"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw_tar = resp.read(25 * 1024 * 1024 + 1)
            if len(raw_tar) > 25 * 1024 * 1024:
                raise ValueError('Gói KaTeX vượt quá giới hạn an toàn 25MB!')

        KATEX_DIR.mkdir(parents=True, exist_ok=True)
        (KATEX_DIR / "fonts").mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                name = member.name.lstrip("./")
                if name in ("katex/katex.min.css", "katex/katex.min.js"):
                    target = KATEX_DIR / Path(name).name
                    target.write_bytes(tf.extractfile(member).read())
                elif name == "katex/contrib/auto-render.min.js":
                    (KATEX_DIR / "auto-render.min.js").write_bytes(tf.extractfile(member).read())
                elif name.startswith("katex/fonts/"):
                    (KATEX_DIR / "fonts" / Path(name).name).write_bytes(tf.extractfile(member).read())
        print("[OK] Đã cài đặt KaTeX và toàn bộ font công thức toán vào static/katex/!")

        # 2. Tải DOMPurify
        dompurify_url = f"https://cdn.jsdelivr.net/npm/dompurify@{DOMPURIFY_VER}/dist/purify.min.js"
        download_file(dompurify_url, JS_DIR / "purify.min.js")
        print("[OK] Đã cài đặt DOMPurify vào static/js/purify.min.js!")

        # 3. Tải 5 font chữ Offline (latin + vietnamese)
        for fname, furl in OFFLINE_FONTS.items():
            download_file(furl, FONTS_DIR / fname)
        print("[OK] Đã cài đặt 5 file font Offline vào static/fonts/!")

        print("\nHoàn tất bước tải thư viện JS/Toán học!")
        print("Để chạy Offline hoàn toàn cả giao diện Tailwind CSS:")
        print("1. Tải Tailwind Standalone CLI v3 (tailwindcss.exe trên Windows) đặt vào thư mục gốc.")
        print("2. Chạy: .\\tailwindcss.exe -c tailwind.config.js -i input.css -o static/css/tailwind.min.css --minify")
        print("3. Khởi động lại server: python main.py (tự động ưu tiên dùng file trong static/).")
    except Exception as exc:
        print(f"[LỖI] Không thể tải tài nguyên offline: {exc}")


if __name__ == "__main__":
    main()
