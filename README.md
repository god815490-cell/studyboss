# StudyBoss — AI Study RPG (Bản hoàn thiện nộp đồ án)

**StudyBoss** là ứng dụng web học tập trò chơi hóa (Gamified Learning) theo phong cách **2D Pixel RPG Pokémon** kết hợp **Giáo sư AI (RAG)** đọc trực tiếp giáo trình PDF/DOCX/TXT, sinh câu hỏi trắc nghiệm, tóm tắt công thức (KaTeX) và đánh Boss săn thưởng.

- **Bản chạy trực tuyến (Live Demo):** https://studyboss-esp3.vercel.app
- **Tài khoản trải nghiệm đầy đủ tính năng (Full-Unlock):** `test@studyboss.vn` / `123456` *(Level 25, 99.999 Vàng, sở hữu toàn bộ 32/32 vật phẩm & thú cưỡi, 6 Boss gồm cả Mega Shiny Rayquaza)*
- **Tài khoản Quản trị viên (Admin):** `peter@studyboss.vn` / `studyboss123` *(băm mật khẩu `PBKDF2-HMAC-SHA256`, Cookie ký `HMAC-SHA256`)*

---

## Tính năng nổi bật
1. **Thị trấn Pixel RPG đơn màn hình (5 NPC chuyên trách):**
   - **NPC Làm Quiz** (Đấu trường Quiz & Đánh Boss theo từng chương bài giảng)
   - **NPC Thủ Thư** (Sổ tay bài giảng tóm tắt công thức, Flashcard SRS & Thống kê lịch sử làm Quiz)
   - **NPC Lịch Học** (PokéNav quản lý lịch học, chuỗi Streak & nhắc học Web Push Notification)
   - **NPC Cửa Hàng** (PokéMart mua vật phẩm hỗ trợ, nhân vật, di vật và **6 Thú cưỡi 3D Pixel**)
   - **NPC Giáo Sư AI** (Hỏi đáp trực tiếp có trích dẫn giáo trình & Nạp file PDF/DOCX/TXT mới)
2. **Hệ thống Boss, Mega Shiny & Thú cưỡi:**
   - 22 loài Boss chia theo độ hiếm & bậc Bloom (Thường → Hiếm → Sử Thi → Huyền Thoại), có biến thể **Mega Shiny** khi đạt combo chuẩn xác; Boss đã bắt đi theo sau nhân vật ngay cả khi cưỡi thú.
   - Đánh giá chi tiết sau mỗi lượt Quiz/Boss, ôn lại riêng các câu làm sai, và bảng **Thống kê Quiz 7 ngày** tích hợp trong `STATS`.
3. **Giáo sư AI RAG & Cơ sở dữ liệu Cloud:**
   - Hỗ trợ đa nhà cung cấp AI qua `LLMGateway`: **Google Gemini** (mặc định `gemini-4-hydrogen` với cơ chế circuit breaker & failover nhanh), **OpenAI-compatible**, **Ollama** cục bộ và **Offline NLP Fallback**.
   - Phòng thủ Prompt Injection, kiểm tra định dạng file tải lên (chặn file > 15 MB, PDF scan, ZIP/XML Bomb).
   - Hỗ trợ chạy **SQLite cục bộ** (17 bảng chuẩn hóa, `WAL`, `BEGIN IMMEDIATE`) và **Turso Cloud SQLite (libSQL HTTP)** lưu dữ liệu bền vững trên Vercel.

---

## Hướng dẫn chạy nhanh

### Cách 1: Script 1 click (Windows / macOS / Linux — không cần Docker)
- **Windows:** Nhấp đúp `run_windows.bat` *(tự tạo `.venv`, cài `requirements.txt` và mở server tại `http://127.0.0.1:8000`)*
- **macOS / Linux:** `chmod +x run_mac_linux.sh && ./run_mac_linux.sh`

### Cách 2: Docker Compose
```bash
docker compose up --build
```
Mở trình duyệt tại `http://127.0.0.1:8000` (dữ liệu SQLite lưu trong volume `studyboss_data`).

### Cách 3: Thủ công bằng Python 3.10+
```bash
python -m venv .venv
pip install -r requirements.txt
python main.py
```

---

## Cấu hình AI (tuỳ chọn — không có API key vẫn chạy chế độ Offline)
Copy `.env.example` thành `.env` rồi điền khóa API của bạn *(không commit `.env` lên Git)*:
- Kiểm tra kết nối AI: `python check_ai_connection.py`
- Nếu cấu hình thêm `TURSO_DATABASE_URL` và `TURSO_AUTH_TOKEN`, ứng dụng tự động kết nối Turso Cloud SQLite.

## Chạy bộ kiểm thử tự động
```bash
python test_smoke.py
python -m pytest -v
```
*(Toàn bộ bài test chạy trên CSDL tạm cô lập `STUDYBOSS_DB_PATH` và 100% Offline, không ảnh hưởng dữ liệu thật.)*
