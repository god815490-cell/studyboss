# StudyBoss 3.1 — AI Study RPG (Bản hoàn thiện nộp đồ án)

## Điểm nổi bật dành cho người mới & chấm đồ án
1. **Vào là học ngay, vẫn tách bạch phân quyền Admin:**
   - Người lần đầu mở trang vào thẳng chế độ **Học viên Trải nghiệm** (`guest`, `is_admin=0`) kèm hướng dẫn nhanh 3 bước và 3 giáo trình mẫu.
   - Quyền Quản trị viên (`peter@studyboss.vn`, mật khẩu `studyboss123`, `is_admin=1`) chỉ kích hoạt khi đăng nhập qua `/login` (mật khẩu băm `PBKDF2-HMAC-SHA256`, phiên Cookie ký số `HMAC-SHA256`).
   - Hỗ trợ nút **Đăng xuất**, **Xóa giáo trình** (có xác nhận, an toàn khi danh sách rỗng), và mặc định `DEV_MODE=0` (bật `DEV_MODE=1` nếu muốn chuyển nhanh tài khoản khi demo).
2. **AI Đọc PDF/DOCX/TXT song ngữ Việt – Anh & Gia sư Gauss:**
   - Đọc `GEMINI_API_KEY` duy nhất từ biến môi trường, gửi qua header `x-goog-api-key`.
   - Phòng thủ Prompt Injection (`systemInstruction`, `responseSchema`, regex vô hiệu hóa thẻ bọc), kiểm duyệt Pydantic có giới hạn biên, bắt lỗi `401/403/429/503/MAX_TOKENS` minh bạch.
   - Chế độ Offline NLP tự quét định nghĩa cả **tiếng Việt và tiếng Anh** để sinh Quiz Cloze & Flashcard 100% từ file tải lên.
   - Chặn file `> 15 MB` (`413`), PDF scan (`400`), kiểm tra magic bytes, chống ZIP/XML Bomb cho `.docx`.
3. **Chống gian lận Server-side & Tối ưu hiệu năng:**
   - Dùng khóa chính duy nhất `questions.id` chống lệch đáp án giữa các môn; khép kín cả 4 nhiệm vụ (gồm giải cứu Hầm ngục `q3`), SRS hẹn ngày cho Flashcard, Boss giảm tim về `0` kèm nút Nghỉ ngơi hồi sinh, lọc DTO công khai cho Bảng xếp hạng (0 rò rỉ email).
   - SQLite 13 bảng chuẩn hóa (`WAL` bật 1 lần trong `init_db`, giao dịch `BEGIN IMMEDIATE`), bỏ hoàn toàn truy vấn N+1 và bỏ gọi thừa `get_full_state()` 2 lần.

## Hướng dẫn chạy nhanh
```bash
pip install -r requirements.txt
# (Tùy chọn) Thiết lập Gemini API Key:
# Windows PowerShell: $env:GEMINI_API_KEY="AIzaSy..."
# Linux/macOS:        export GEMINI_API_KEY="AIzaSy..."

python main.py
```
Mở trình duyệt tại `http://127.0.0.1:8000` (tự tạo `studyboss.db` mới với khóa phiên ngẫu nhiên).

## Chạy kiểm thử tự động (trước khi bảo vệ đồ án)
```bash
pip install httpx
python test_smoke.py
```

## Chuẩn bị chạy Offline 100% (tắt Wi-Fi)
```bash
python setup_offline.py
# Sau đó build CSS tĩnh bằng Tailwind Standalone CLI v3:
.\tailwindcss.exe -c tailwind.config.js -i input.css -o static/css/tailwind.min.css --minify
```

## C?u h�nh AI (.env)

Copy `.env.example` th�nh `.env` r?i di?n key (`AI_PROVIDER` = auto | gemini | openai_compatible | ollama). Ki?m tra nhanh: `python check_ai_connection.py`. Khi ch?y `python main.py` terminal in `[AI] Active Provider: ... | Model: ...`.

