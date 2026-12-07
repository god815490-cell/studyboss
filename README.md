# StudyBoss 3.1 — AI Study RPG (Bản hoàn thiện nộp đồ án)

## Điểm nổi bật dành cho người mới & chấm đồ án
1. **Vào là học ngay, vẫn tách bạch phân quyền Admin:**
   - Người lần đầu mở trang vào thẳng chế độ **Học viên Trải nghiệm** (`guest`, `is_admin=0`) kèm hướng dẫn nhanh 3 bước và 3 giáo trình mẫu.
   - Quyền Quản trị viên (`peter@studyboss.vn`, mật khẩu `studyboss123`, `is_admin=1`) chỉ kích hoạt khi đăng nhập qua `/login` (mật khẩu băm `PBKDF2-HMAC-SHA256`, phiên Cookie ký số `HMAC-SHA256`).
   - Hỗ trợ nút **Đăng xuất**, **Xóa giáo trình** (có xác nhận, an toàn khi danh sách rỗng), và mặc định `DEV_MODE=0` (bật `DEV_MODE=1` nếu muốn chuyển nhanh tài khoản khi demo).
2. **AI Đọc PDF/DOCX/TXT song ngữ Việt – Anh & Gia sư Gauss (Split AI Studio 3 tầng):**
   - Hỗ trợ đa nhà cung cấp qua `LLMGateway`: **Google Gemini** (`x-goog-api-key`), **OpenAI-compatible** (Groq/OpenRouter/DeepSeek/OpenAI), **Ollama** cục bộ và **Offline NLP Fallback**.
   - Phòng thủ Prompt Injection (`systemInstruction`, `responseSchema`, regex vô hiệu hóa thẻ bọc), kiểm duyệt Pydantic + `parse_llm_json_safe` xử lý single-backslash LaTeX, bắt lỗi `401/403/429/5xx/MAX_TOKENS` minh bạch.
   - Chặn file `> 15 MB` (`413`), PDF scan (`400`), kiểm tra magic bytes, chống ZIP/XML Bomb cho `.docx`.
3. **Chống gian lận Server-side & Tối ưu hiệu năng:**
   - Dùng khóa chính duy nhất `questions.id` chống lệch đáp án giữa các môn; khép kín cả 4 nhiệm vụ (gồm giải cứu Hầm ngục `q3`), SRS hẹn ngày cho Flashcard, Boss giảm tim về `0` kèm nút Nghỉ ngơi hồi sinh, lọc DTO công khai cho Bảng xếp hạng (0 rò rỉ email).
   - SQLite **17 bảng chuẩn hóa** (`PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `wal_checkpoint(TRUNCATE)` khi tắt server, giao dịch `BEGIN IMMEDIATE` + `RLock`), tích hợp cây 3 tầng `gauss_topics` / `gauss_conversations` và `realm_chunks` RAG.

## Hướng dẫn chạy nhanh 1 lệnh

### Cách 1: Docker Compose (Khuyên dùng cho máy chấm đồ án — không cần cài Python hay `.env`)
```bash
docker compose up --build
```
Mở trình duyệt tại `http://127.0.0.1:8000` (dữ liệu SQLite lưu bền vững trong volume `studyboss_data` tại `/app/data/studyboss.db`).

### Cách 2: Script 1 click (không cần Docker)
- **Windows:** Nhấp đúp hoặc chạy `run_windows.bat`
- **macOS / Linux:** `chmod +x run_mac_linux.sh && ./run_mac_linux.sh`

### Cách 3: Thủ công bằng Python
```bash
pip install -r requirements.txt
python main.py
```

## Chạy kiểm thử tự động (trước khi bảo vệ đồ án)
```bash
pip install httpx pytest
python test_smoke.py
python -m pytest -v
```
*(Toàn bộ bộ test tự động chạy trên CSDL tạm cô lập `STUDYBOSS_DB_PATH` và 100% Offline, không ảnh hưởng `studyboss.db` thật.)*

## Chuẩn bị chạy Offline 100% (tắt Wi-Fi)
```bash
python setup_offline.py
# Sau đó build CSS tĩnh bằng Tailwind Standalone CLI v3:
.\tailwindcss-windows-x64.exe -c tailwind.config.js -i input.css -o static/css/tailwind.min.css --minify
```

## Cấu hình AI (`.env`)
Copy `.env.example` thành `.env` rồi điền API key (`AI_PROVIDER` = `auto` | `gemini` | `openai_compatible` | `ollama`).
- Kiểm tra kết nối nhanh: `python check_ai_connection.py`
- Khi chạy `python main.py`, terminal in rõ `[AI] Active Provider: ... | Model: ...`.
- Nếu chạy sau HTTPS Reverse Proxy / Cloudflare Tunnel, Uvicorn đã bật sẵn `--proxy-headers` và CSRF Guard tự nhận diện `X-Forwarded-Host`.
