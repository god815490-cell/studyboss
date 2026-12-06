# BÁO CÁO RÀ SOÁT TOÀN DIỆN UI, VĂN BẢN, LATEX & TƯƠNG TÁC — STUDYBOSS 3.1

- **Ngày thực hiện:** 01/12/2026
- **Vai trò:** Senior QA Engineer & Frontend/UI Auditor
- **Phạm vi quét:** Toàn bộ 22 template trong `templates/*.html`, `input.css`, `static/`, backend (`main.py`, `services/`, `gateways/`, `core/`, `repositories/`, `ai_engine.py`, `database.py`, `setup_offline.py`) và kiểm chứng thực tế bằng `fastapi.testclient.TestClient` + Node.js `v24.18.0` (`vm.Script`).
- **Trạng thái sửa code:** **CHƯA SỬA BẤT KỲ FILE CODE NÀO** (chỉ rà soát và lập báo cáo để duyệt).

---

## 1. BẢNG TỔNG QUAN 5 NHÓM KIỂM TRA

| # | Nhóm kiểm tra | Trạng thái | Blocker | Major | Minor | Tổng lỗi | Tóm tắt ngắn |
|---|---|---|---:|---:|---:|---:|---|
| 1 | Kí tự, Encoding UTF-8, HTML Entities & Markdown Thô | **FAIL** | 1 | 3 | 1 | **5** | 0 lỗi mojibake/UTF-8, nhưng **thiếu toàn bộ 5 file font Offline trong `static/fonts/` (404)**, in thô Markdown từ AI mới, `DOMPurify` + regex `*` làm hỏng LaTeX ở Gauss, và `sanitize_latex` biến `\t` thành literal `\\t`. |
| 2 | Hiển Thị Công Thức Toán (LaTeX / KaTeX) | **FAIL** | 0 | 4 | 0 | **4** | `sanitize_latex` thiếu xử lý `\r` (`\right`), thiếu sửa mất `\` (`frac`, `sqrt`) và thiếu nhiều lệnh double-backslash; `repair_latex_delimiters` bỏ qua `\(...\)` & làm hỏng dấu `$` tiền tệ; `FlashcardItem` cắt chuỗi không bảo vệ LaTeX; công thức dài dễ tràn ngang thẻ đáp án/flashcard. |
| 3 | Chữ, Chính Tả, Ngữ Cảnh & Tràn Khung (Copywriting & Layout) | **FAIL** | 0 | 6 | 7 | **13** | Còn nhiều khối hardcode môn Giải tích 1 / Nhóm K67 / Tuần 45 / 20:30 (`boss_phase2`, `quests`, `raid`, `arena`, `notifications`, `base`); lệch bảng màu Design System v2 vs v3.1; 3 class Tailwind v3 không tồn tại (`w-15`, `backdrop-blur-xs`, `opacity-55`); lộ mã `q3` trong Toast. |
| 4 | Chức Năng Tương Tác UI & Đồng Bộ Trạng Thái | **FAIL** | 2 | 6 | 0 | **8** | **2 lỗi Blocker:** `boss.html` kẹt `bossBusy=true` vĩnh viễn khi API trả lỗi; nút `↻ Đổi câu đố khác` ở Mỏ Vàng luôn bị Server trả HTTP 409. Nhiều nút mua/nhận thưởng/đấu 1v1 thiếu chống double-submit và thiếu `try/catch`. |
| 5 | Kiểm Chứng Thực Tế Bằng Script Tự Động (`TestClient` + Node) | **WARN** | 0* | 0* | 0 | **0*** | **22/22 route GET trả HTTP 200**, 0 lỗi Jinja2 (`Undefined`/`None`/raw `{{`), 0 lỗi cú pháp JS (20/20 block `<script>` hợp lệ), 60/60 font KaTeX đầy đủ. *(5 font thiếu trong CSS đã tính ở Nhóm 1)*. |
| | **TỔNG CỘNG** | **FAIL** | **3** | **19** | **8** | **30** | Cần ưu tiên xử lý 3 Blocker và các lỗi tương thích output AI mới (Markdown + LaTeX + overflow). |

---

## 2. KẾT QUẢ KIỂM CHỨNG TỰ ĐỘNG (NHÓM 5)

Chạy kiểm thử trực tiếp bằng Python 3.14.6 (`TestClient` trên `main.app`) và Node.js `v24.18.0`:

| Hạng mục kiểm tra tự động | Kết quả | Chi tiết |
|---|---|---|
| **HTTP 200 trên tất cả 22 route GET** | **PASS (22/22)** | `/`, `/landing`, `/login`, `/onboarding`, `/dashboard`, `/map`, `/realm`, `/quiz`, `/boss`, `/boss-phase2`, `/flashcard`, `/calendar`, `/stats`, `/shop`, `/quests`, `/arena`, `/raid`, `/adaptive`, `/gauss`, `/weekly-summary`, `/notifications`, `/design-system` đều trả `200 OK`. |
| **File `/static/...` tham chiếu từ HTML** | **PASS** | `/static/css/tailwind.min.css`, `/static/js/purify.min.js`, `/static/katex/katex.min.css`, `/static/katex/katex.min.js`, `/static/katex/auto-render.min.js` và 60/60 file font trong `static/katex/fonts/` đều tồn tại thật. |
| **Asset `url(...)` trong CSS (`input.css`, `tailwind.min.css`)** | **FAIL (5/5 thiếu)** | 5 file font `/static/fonts/*.woff2` bị thiếu hoàn toàn trên đĩa (xem lỗi `#1`). |
| **Lỗi Jinja2 (`Undefined`, `None`, raw `{{` / `{%`)** | **PASS (0 lỗi)** | Không phát hiện chuỗi `Undefined`, `None` hay cú pháp template rò rỉ ra HTML ở bất kỳ route nào. |
| **Quét Encoding UTF-8 / Mojibake / `\ufffd` / Control chars** | **PASS (0 lỗi)** | Quét 49 file `.html`, `.py`, `.css`, `.js` không phát hiện ký tự lỗi font tiếng Việt hay ký tự điều khiển ẩn. |
| **Kiểm tra cú pháp JS trong toàn bộ `<script>`** | **PASS (20/20)** | 20/20 khối `<script>` inline duy nhất trên 22 route vượt qua `new vm.Script(code)` với 0 lỗi cú pháp. |
| **Kiểm tra DOM ID, `onclick` & internal `href`** | **PASS*** | 0 `href` gãy, 0 hàm `onclick` thiếu định nghĩa. 6 trang không có sidebar (`/landing`, `/login`, `/onboarding`, `/quiz`, `/boss`, `/boss-phase2`) không render `#app-sidebar` / `#sidebar-backdrop`, nhưng `toggleSidebar()` đã có guard `if (!sidebar) return;` nên an toàn. |

---

## 3. DANH SÁCH LỖI CHI TIẾT THEO MỨC ĐỘ

### Mức độ `[Blocker]` (3 lỗi — Bắt buộc sửa trước khi bàn giao/demo)

1. **`[input.css : 5-39]` & `[static/css/tailwind.min.css]`** | **Nhóm 1 (Font Offline 404)** |
   - **Mô tả thực tế:** Khai báo 5 `@font-face` trỏ tới `/static/fonts/Philosopher-Bold.woff2`, `/static/fonts/BeVietnamPro-Regular.woff2`, `/static/fonts/BeVietnamPro-SemiBold.woff2`, `/static/fonts/BeVietnamPro-Bold.woff2`, `/static/fonts/JetBrainsMono-Bold.woff2`, nhưng thư mục `static/fonts/` **không tồn tại**. Khi chạy chế độ Offline (`has_local_tailwind = True`), trình duyệt nhận 5 lỗi 404 liên tiếp và mất hoàn toàn font tiếng Việt chủ đạo (`Be Vietnam Pro`, `Philosopher`).
   - **Cách sửa đề xuất:** Tải đủ 5 file `.woff2` (có subset `vietnamese`) đặt vào `static/fonts/` (cập nhật cả `setup_offline.py` để tải tự động), sau đó kiểm tra lại bằng `TestClient` cho 5 URL `/static/fonts/*.woff2` trả về HTTP 200.

2. **`[templates/boss.html : 238-242]`** | **Nhóm 4 (Kẹt trạng thái `bossBusy` vĩnh viễn)** |
   - **Mô tả thực tế:** Trong `attackBoss()`, khi server trả về `!data || !data.ok` (ví dụ: người chơi hết 0 tim ❤️ hoặc Boss đã 0 HP), code gọi `setBossOptionsDisabled(false)` rồi `return` mà **không đặt lại `bossBusy = false`**. Hệ quả là biến `bossBusy` bị kẹt `true` mãi mãi, khóa chết toàn bộ nút tấn công lẫn nút dùng Bình máu, Hồi sinh và Hồi đầy HP Boss cho đến khi người dùng bấm F5.
   - **Cách sửa đề xuất:** Đặt `bossBusy = false;` ngay trước `return;` ở nhánh `!data || !data.ok` (hoặc gom giải phóng trạng thái trong khối `finally` khi không chuyển sang `setTimeout`).

3. **`[templates/base.html : 730-733, 749-765]` & `[services/gameplay_service.py : 33-42]`** | **Nhóm 4 (Hỏng chức năng Đổi câu đố Mỏ Vàng)** |
   - **Mô tả thực tế:** Nút `↻ Đổi câu đố khác` gọi `nextMineQuestion()` chỉ tăng `mineIdx` phía client mà không cập nhật `active_mine_id` trong SQLite. Ngay khi người dùng chọn đáp án cho câu vừa đổi, `POST /api/gold/earn` kiểm tra `problem_id != expected_id` và **luôn trả HTTP 409**, báo lỗi rồi ép giao diện quay ngược về câu cũ.
   - **Cách sửa đề xuất:** Tạo endpoint `POST /api/gold/skip` (hoặc cho phép `earn_gold` đồng bộ câu hiện tại) để cập nhật `active_mine_id` trên server khi bấm `↻ Đổi câu đố khác`, hoặc bỏ nút đổi câu cục bộ nếu muốn ép giải tuần tự theo anti-cheat.

---

### Mức độ `[Major]` (19 lỗi — Ảnh hưởng trực tiếp đến AI mới, hiển thị toán và trải nghiệm chấm điểm)

4. **`[templates/gauss.html : 146-158]`** | **Nhóm 1 & 2 (Markdown thô & làm hỏng LaTeX trong Chat Gauss)** |
   - **Mô tả thực tế:** Hàm `formatAndSanitizeGaussText()` có 3 lỗi nghiêm trọng với output từ Gemini 2.5 Flash / Ollama:
     1. Regex `.replace(/\*(.*?)\*/g, '<em>$1</em>')` chạy **trước** KaTeX nên phá vỡ mọi công thức chứa hai dấu `*` (VD: `$a * b + c * d$` hoặc `$f^*(x) + g^*(x)$`).
     2. `DOMPurify.sanitize(...)` chạy **trước** KaTeX khiến các bất đẳng thức không có khoảng trắng (VD: `$x<y$`, `$0<a<b$`) bị hiểu nhầm là thẻ HTML `<y` / `<a` và bị xóa mất nội dung phía sau.
     3. Không chuyển đổi `` `code` ``, xuống dòng `\n`, danh sách `- item` và tiêu đề `###` (dù `ALLOWED_TAGS` có `code`, `br`), làm câu trả lời dài dính thành một khối chữ.
   - **Cách sửa đề xuất:** Xây dựng helper dùng chung (tách ra file JS hoặc đặt trong `base.html`) theo pipeline: **Stash/bảo vệ các block LaTeX (`$$...$$`, `$...$`, `\[...\]`, `\(...\)`) thành placeholder** -> escape HTML -> parse Markdown an toàn (`**bold**`, `*italic*`, `` `code` ``, danh sách `- `, xuống dòng `<br>`) -> `DOMPurify.sanitize` -> **khôi phục placeholder LaTeX** -> gọi `renderMathInPage(container)`.

5. **`[templates/quiz.html : 39, 116, 135, 227]`, `[templates/flashcard.html : 40-41, 100-101, 113]`, `[templates/realm.html : 55, 85-86, 124, 164, 262]`, `[templates/adaptive.html : 200, 206, 271, 277]`** | **Nhóm 1 (In thô Markdown từ AI mới)** |
   - **Mô tả thực tế:** Toàn bộ vùng hiển thị Câu hỏi Quiz, Giải thích 2 phần, Flashcard (mặt trước/sau) và Tóm tắt Vùng đất đều dùng `.textContent` hoặc `{{ ... }}` thô, không có `whitespace-pre-line` và không render Markdown. Khi model AI mới trả về `**Bước 1:** ... \n- Đáp án A sai vì ...` hoặc `` `O(n log n)` ``, giao diện in thô ký tự `**`, `` ` `` và nén các dòng thành 1 đoạn dài khó đọc.
   - **Cách sửa đề xuất:** Dùng chung helper `renderRichMathText(el, rawText)` (bảo vệ LaTeX + parse Markdown an toàn + `DOMPurify` + `renderMathInPage`) cho giải thích Quiz, mặt sau Flashcard, Tóm tắt Vùng đất và thêm `whitespace-pre-line` cho các khối văn bản đa dòng.

6. **`[core/security.py : 59]`** | **Nhóm 1 (Biến ký tự TAB hợp lệ thành `\t` in thô)** |
   - **Mô tả thực tế:** `text.replace("\x09", "\\t")` thay thế mù quáng mọi ký tự TAB trong chuỗi. Nếu nội dung trích xuất từ PDF/DOCX hoặc câu trả lời AI có TAB thật (`"Mục 1:\tĐịnh nghĩa"`), màn hình sẽ in thô chuỗi `\t` (`Mục 1:\tĐịnh nghĩa`).
   - **Cách sửa đề xuất:** Chỉ phục hồi `\x09` khi đứng ngay trước tiền tố lệnh LaTeX (`re.sub(r"\x09(o\b|ext\b|an\b|imes\b|heta\b|au\b|ilde\b|op\b|riangle)", r"\\t\1", s)`), các `\x09` còn lại chuyển thành khoảng trắng. Tương tự cho `\x0c` (chỉ trước `rac\b|orall\b|lat\b`) và `\x08` (chỉ trước `eta\b|inom\b|ig|egin\b|ar\b|f\b|m\b|oldsymbol\b`).

7. **`[core/security.py : 55-65]`** | **Nhóm 2 (Bộ lọc `sanitize_latex` thiếu nhiều trường hợp AI mới)** |
   - **Mô tả thực tế:**
     1. Chưa phục hồi `\r` (`\x0d`) phát sinh khi AI quên escape `\right`, `\rightarrow`, `\rho`, `\rangle` trong JSON.
     2. Chưa sửa lỗi AI mất dấu `\` trong khối toán (`$frac{1}{2}$`, `$sqrt{x}$`, `$int_0^1 x dx$`).
     3. Regex khử double-backslash `\\\\(...)` thiếu nhiều lệnh toán học/khoa học thông dụng (`\\theta`, `\\phi`, `\\psi`, `\\omega`, `\\delta`, `\\leq`, `\\geq`, `\\neq`, `\\approx`, `\\equiv`, `\\pm`, `\\mp`, `\\in`, `\\notin`, `\\subset`, `\\cup`, `\\cap`, `\\forall`, `\\exists`, `\\nabla`, `\\mathbb`, `\\mathbf`, `\\mathrm`, `\\begin`, `\\end`, `\\binom`, `\\dots`, `\\ldots`, `\\cdots`, `\\mapsto`, `\\iff`).
   - **Cách sửa đề xuất:** Mở rộng `sanitize_latex`: thêm phục hồi `\x0d` trước `ight|ho|angle|floor|ceil`, mở rộng danh sách lệnh khử `\\\\`, và thêm bước bổ sung `\` cho các lệnh toán mất backslash (`frac{`, `sqrt{`, `int_`, `sum_`, `lim_`, `infty`) chỉ bên trong khối `$...$` / `$$...$$`.

8. **`[gateways/quiz_quality_gate.py : 31-86]`** | **Nhóm 2 (Lỗi cân bằng delimiter & bỏ sót `\(...\)` / `$` tiền tệ)** |
   - **Mô tả thực tế:**
     1. `check_latex_balanced()` chỉ kiểm tra `$` và `$$`, bỏ qua hoàn toàn `\(...\)` và `\[...\]` (trả về `True` ngay cả khi thiếu `\)` hoặc `\]`).
     2. Không phân biệt `\$` hoặc dấu `$` tiền tệ: câu `"Giá 50$ và công thức $x^2$"` bị `repair_latex_delimiters()` nối thêm `$` ở cuối thành `"Giá 50$ và công thức $x^2$$"`, làm hỏng toàn bộ đoạn văn.
     3. `repair_latex_delimiters()` chỉ chạy cho `quiz_bank`, chưa áp dụng cho `flashcards`, `summary`, `boss.weakness` và câu trả lời `gauss`.
   - **Cách sửa đề xuất:** Bỏ qua `\$` khi đếm `$`, kiểm tra thêm cặp `\(...\)` và `\[...\]` (hoặc chuẩn hóa `\(...\)` -> `$...$`, `\[...\]` -> `$$...$$`), tránh ghép `$` bừa bãi khi phát hiện mẫu số tiền (`\d+\$`), và áp dụng kiểm tra cho cả Flashcard, Summary, Gauss.

9. **`[gateways/schemas.py : 158, 170, 196]`** | **Nhóm 2 (Cắt cụt chuỗi ngang giữa biểu thức LaTeX)** |
   - **Mô tả thực tế:** `FlashcardItem` (`front`, `back` cắt `s[:600]`; `prompt` cắt `s[:300]`) và `RealmNode` (`quote` cắt `s[:400]`) không dùng `safe_truncate_latex()`. Nếu công thức rơi đúng vị trí ký tự thứ 600, dấu `$` đóng bị cắt mất làm hỏng render KaTeX.
   - **Cách sửa đề xuất:** Thay `s[:600]`, `s[:300]`, `s[:400]` bằng `safe_truncate_latex(s, ...)`.

10. **`[templates/quiz.html : 39, 134]`, `[templates/boss.html : 142, 203]`, `[templates/flashcard.html : 40]`, `[templates/raid.html : 86, 197]`, `[templates/arena.html : 100, 264]`, `[templates/adaptive.html : 30, 205]`** | **Nhóm 2 & 3 (Tràn ngang công thức dài trên 1366x768 & mobile)** |
    - **Mô tả thực tế:** Các nút đáp án và thẻ câu hỏi/flashcard thiếu `min-w-0 break-words overflow-x-auto`. Đặc biệt `boss.html` dùng `lg:grid-cols-4`, `raid.html` đặt `grid-cols-2` bên trong cột 1/3 (`~140px/nút` ở 1366px), `arena.html` đặt `grid-cols-2` trong cột 5/12 -> đáp án chứa công thức tích phân/phân số dài từ AI mới sẽ tràn ngang đè lên viền thẻ.
    - **Cách sửa đề xuất:** Thêm `min-w-0 break-words overflow-x-auto max-w-full` cho container câu hỏi, `optSpan` đáp án và `#fc-title`; đổi `#raid-q-opts`, `#duel-q-opts` thành `grid-cols-1 sm:grid-cols-2` (hoặc `grid-cols-1` ở cột hẹp) và `#boss-options` thành `grid-cols-1 sm:grid-cols-2` để công thức luôn đủ bề ngang.

11. **`[templates/boss_phase2.html : 66-99]`** | **Nhóm 3 (Hardcode cứng môn Giải tích 1)** |
    - **Mô tả thực tế:** Toàn bộ bài nối cặp Giai đoạn 2 bị cứng vào 4 đạo hàm Giải tích 1 (`$\sin(x^2)$`, `$e^{3x}$`, `$\ln(x)$`, `$x^3$`) và tiêu đề `"Nối mỗi hàm số với đạo hàm của nó"`, không liên quan gì tới Boss/giáo trình người dùng đang học.
    - **Cách sửa đề xuất:** Sinh động 4 cặp nối từ `flashcards` (`front` <-> `back`) hoặc `quiz_bank` của học phần gắn với `current_boss.realm_id` (lưu mapping đáp án trên server theo `boss_id`), chỉ fallback về bộ đạo hàm khi học phần chưa có đủ 4 thẻ.

12. **`[templates/quests.html : 34-40]`** | **Nhóm 3 (Hardcode Sự kiện tuần & Đồng hồ giả)** |
    - **Mô tả thực tế:** Khối "SỰ KIỆN TUẦN" luôn hiển thị cứng `Rồng Đạo Hàm x2 XP`, điểm yếu quy tắc chuỗi và 3 nhãn tĩnh `2 ngày / 14 giờ / 05 phút` không đếm ngược và không theo Boss thực tế của người dùng.
    - **Cách sửa đề xuất:** Render tên Boss, điểm yếu từ `data.boss` và tính thời gian đếm ngược thực tế tới cuối tuần (Chủ nhật 23:59) bằng JS.

13. **`[templates/raid.html : 11, 14, 26]` & `[services/gameplay_service.py : 424, 451-455, 464]`** | **Nhóm 3 (Hardcode Nhóm K67 & Sai số HP khi reset Titan)** |
    - **Mô tả thực tế:**
      1. `raid.html:14` hardcode `"Nhóm K67 cùng upload 3 giáo trình · Boss tổng hợp 8 chương"`, dòng 26 hardcode `"Thi sau 4 ngày"`.
      2. `gameplay_service.py:424, 451-455` hardcode `"Tổ đội K67"` và log mẫu của `Linh`, `Peter`, `Minh`, `An`.
      3. Nút `↻ Triệu hồi lại Titan (100k HP)` ở `raid.html:11` mâu thuẫn với `gameplay_service.py:464` đang set `hp = 34000, max_hp = 100000` (triệu hồi lại nhưng chỉ có 34% máu!).
    - **Cách sửa đề xuất:** Đổi mô tả sang số liệu động (`{{ data.realms|length }} giáo trình`, số thành viên thực), bỏ tên nhóm `K67` cứng, và thống nhất `raid_reset` đặt `hp = 100000` (hoặc sửa nhãn nút khớp thực tế).

14. **`[templates/arena.html : 6, 86-92]`** | **Nhóm 3 (Hardcode Nhóm K67 Giải tích & Danh sách Boss cũ)** |
    - **Mô tả thực tế:** Dòng 6 hardcode `Nhóm: K67 Giải tích`; dropdown `#duel-boss-select` hardcode 3 Boss cũ (`Rồng Đạo Hàm`, `Hydra Tích Phân`, `Golem Phân Phối`) thay vì lấy từ `data.boss_list` của người dùng.
    - **Cách sửa đề xuất:** Đổi nhãn nhóm thành tên lớp/học phần chung (`Đấu trường StudyBoss`) và duyệt `{% for b in data.boss_list %}` để đổ danh sách Boss thật.

15. **`[templates/notifications.html : 73-76]`** | **Nhóm 3 (Hardcode Hydra Tích Phân & Mâu thuẫn số Vàng)** |
    - **Mô tả thực tế:** Kịch bản thông báo đầu tiên hardcode `🐉 Hydra Tích Phân đang chờ bạn!` và `mở khóa Chương 4`, đồng thời `data-preview-body` ghi `+160 vàng` trong khi mô tả thẻ ngay bên dưới (dòng 76) lại ghi `+80 vàng`.
    - **Cách sửa đề xuất:** Dùng `{{ data.boss.name }}` và `{{ data.boss.reward_gold }}` để hiển thị đúng Boss và mức thưởng vàng thực tế, thống nhất giữa preview và thẻ mô tả.

16. **`[templates/base.html : 395, 452, 513-520, 560-561]` & `[templates/design_system.html : 17-26]`** | **Nhóm 3 (Hardcode Tuần 45 / 20:30 & Lệch bảng màu Design System)** |
    - **Mô tả thực tế:**
      1. `base.html:560-561` hardcode `🎁 Tổng kết tuần 45` và `🔔 Thông báo 20:30` (không dùng `data.calendar_meta.week_number` và `data.user.reminder_time`).
      2. `base.html:395` ghi `🧭 Lối tắt 21 màn hình` nhưng thực tế chỉ có 20 liên kết trong tab.
      3. `base.html:452, 513-520` và `design_system.html:17-26` vẫn ghi mã màu v2 cũ (`#0f0a1f`, `#1c1433`, `#261b48`, `#f5c542`, `#ff4d6d`, `#34d399`, `#60a5fa`) lệch hoàn toàn so với bảng màu v3.1 đang cấu hình (`#09090b`, `#121218`, `#181822`, `#f5b83d`, `#f43f5e`, `#10b981`, `#38bdf8`).
    - **Cách sửa đề xuất:** Thay chuỗi cứng bằng biến Jinja động (`Tuần {{ data.calendar_meta.week_number }}`, `{{ data.user.reminder_time }}`), sửa số lượng màn hình cho khớp (hoặc bổ sung `/design-system` thành đủ 21), và đồng bộ toàn bộ mã HEX trong Design System theo `tailwind.config.js`.

17. **`[templates/shop.html : 218-235]`, `[templates/quests.html : 139-181]`, `[templates/arena.html : 272-301]`, `[templates/notifications.html : 152-160]`, `[templates/weekly_summary.html : 57-73]`, `[templates/base.html : 749-765]`, `[templates/calendar.html : 362-432]`** | **Nhóm 4 (Double-submit & Thiếu xử lý lỗi mạng `try/catch`)** |
    - **Mô tả thực tế:** Các thao tác gọi API quan trọng như `buyOrEquip()` (mua đồ Shop), `claimQuestNow()` / `resetDailyQuests()`, `answerDuelRound()` (hiệp 3), `activateFreeze()`, `claimWeekly()` (disable nút sau `await` thay vì trước `await`), `solveMineProblem()` và các hàm Lịch đều thiếu cờ khóa chống bấm đúp và/hoặc thiếu `try/catch`. Người dùng bấm nhanh 2 lần có thể gửi trùng request (trừ vàng 2 lần khi mua vật phẩm tiêu hao, hoặc crash im lặng khi rớt mạng).
    - **Cách sửa đề xuất:** Bọc tất cả hàm gọi `POST` bằng biến cờ `busy` (set `true` trước `fetch`, mở lại trong `finally`), vô hiệu hóa nút bấm kèm trạng thái loading trong lúc chờ, và thêm `try/catch` hiển thị `showToast` thân thiện khi lỗi mạng.

18. **`[templates/dashboard.html : 210-217, 236-238]`** | **Nhóm 4 (Kẹt nút `claimQuest` & Không upload lại được cùng 1 file sau lỗi mạng)** |
    - **Mô tả thực tế:** (a) Trong `claimQuest()`, nếu `!json` (server trả lỗi không phải JSON), hàm `return` sớm mà bỏ qua `btnEl.disabled = false` làm nút nhận thưởng bị khóa chết; (b) Trong `uploadSyllabus()`, nhánh `catch` không reset `input.value = ''`, khiến người dùng không thể chọn lại đúng file vừa lỗi để thử lại.
    - **Cách sửa đề xuất:** Thêm `if (btnEl) { btnEl.disabled = false; ... }` trước khi `return` ở nhánh `!json` và thêm `input.value = ''` trong nhánh `catch` của `uploadSyllabus()`.

19. **`[templates/arena.html : 25-45, 205-210, 228-255]`** | **Nhóm 4 (Không đồng bộ Top 3, kẹt trận khi 0 câu hỏi & nhân giả XP)** |
    - **Mô tả thực tế:**
      1. Top 3 bục vinh quang render tĩnh bằng Jinja nên sau khi đấu 1v1 xong, XP/thứ hạng trên Top 3 không cập nhật (chỉ danh sách `#lb-rows` cập nhật).
      2. Khi tài khoản chưa có câu hỏi nào (`DUEL_QUESTIONS.length === 0`), bấm "Gửi lời thách đấu" vẫn chạy đồng hồ `05:00` và đổi nhãn nút thành `"⚡ Đang trong trận Thách đấu 1v1..."` không kết thúc được.
      3. `switchLbPeriod('month' | 'all')` nhân giả `total_xp` với `2.2` và `4.0` thay vì hiển thị dữ liệu thật từ DB.
    - **Cách sửa đề xuất:** Chặn `startPvPDuel()` ngay từ đầu nếu `DUEL_QUESTIONS.length === 0` (kèm toast hướng dẫn tải giáo trình); render lại cả khối Top 3 podium trong `renderLeaderboardDOM()`; tính hoặc gắn nhãn rõ ràng cho bộ lọc Tuần/Tháng/Mọi lúc.

20. **`[templates/base.html : 301, 350, 622-628]`** | **Nhóm 4 (Modal thiếu cuộn dọc trên màn hình thấp & Toast mất sớm)** |
    - **Mô tả thực tế:**
      1. `#account-modal` (dòng 301) và `#gold-mine-modal` (dòng 350) không có `max-h-[90vh] overflow-y-auto` trên khung dialog, dễ bị tràn/che mất nút submit trên màn hình 1366x768 khi có nhiều tài khoản hoặc câu hỏi dài.
      2. `showToast()` tạo `setTimeout` mới mà không `clearTimeout` bộ đếm trước đó -> nếu 2 thông báo hiện liên tiếp cách nhau 2 giây, thông báo thứ 2 sẽ biến mất chỉ sau 1.2 giây.
    - **Cách sửa đề xuất:** Thêm `max-h-[90vh] overflow-y-auto` cho card bên trong `#account-modal` và `#gold-mine-modal`; lưu `let toastTimer = null;` và gọi `clearTimeout(toastTimer)` trước khi hẹn giờ ẩn toast mới.

21. **`[templates/boss.html : 30]`, `[templates/shop.html : 25]`, `[templates/adaptive.html : 27, 248]`** | **Nhóm 4 (Thiếu đồng bộ chỉ số realtime sau thao tác)** |
    - **Mô tả thực tế:**
      1. Nhãn `Cấp {{ data.user.level }}` trên thẻ nhân vật ở `boss.html:30` và huy hiệu `CẤP {{ data.user.level }}` ở `shop.html:25` thiếu class `.global-level-val` -> khi lên cấp ngay trong trận Boss hoặc sau khi đào Mỏ Vàng tại Shop, con số này không cập nhật theo `updateGlobalUserStats()`.
      2. Ở `adaptive.html:27`, banner thưởng ghi `+{{ 30 if init_diff >= 4 else 20 }} XP`, nhưng khi độ khó thay đổi trong JS (`submitAdaptiveAnswer`), chỉ `#ad-lvl-txt` được cập nhật còn mức `+30`/`+20 XP` giữ nguyên cũ.
    - **Cách sửa đề xuất:** Bọc số cấp bằng `<span class="global-level-val">...</span>` ở `boss.html` và `shop.html`; gán `id="ad-xp-reward-txt"` trong `adaptive.html` và cập nhật `ad.difficulty >= 4 ? '30' : '20'` sau mỗi câu trả lời.

22. **`[templates/login.html : 42, 77-97]`** | **Nhóm 4 (Checkbox giả & Thiếu trạng thái loading / `try/catch`)** |
    - **Mô tả thực tế:** Checkbox `"Ghi nhớ phiên ký số"` (dòng 42) không có `id` và không được gửi kèm trong `submitLogin()`; đồng thời `submitLogin()` không khóa nút submit khi đang gửi và không có `try/catch`.
    - **Cách sửa đề xuất:** Hoặc truyền cờ `remember_me` xuống `/api/login` để chỉnh `max_age` của cookie (hoặc đổi thành nhãn thông tin tĩnh); thêm trạng thái loading, khóa nút submit và `try/catch` cho `submitLogin()`.

---

### Mức độ `[Minor]` (8 lỗi — Chính tả, ngữ cảnh nhỏ, class CSS & responsive)

23. **`[templates/realm.html : 65]`** | **Nhóm 1 (HTML Entity)** |
    - **Mô tả thực tế:** `<a href="/boss?boss_id={{ ch.boss_id }}&realm_id={{ realm.id }}">` dùng `&` chưa escape thành `&amp;` trong thuộc tính HTML.
    - **Cách sửa đề xuất:** Đổi `&realm_id=` thành `&amp;realm_id=` cho chuẩn HTML5 và nhất quán với `map.html:60`.

24. **`[templates/quiz.html : 213]`** | **Nhóm 3 (Lộ mã kỹ thuật `q3` trong Toast)** |
    - **Mô tả thực tế:** `showToast('⛓️ Đã giải cứu 1 câu khỏi Hầm ngục (+1 tiến độ q3)!')` in thẳng mã ID cơ sở dữ liệu `q3` cho người dùng.
    - **Cách sửa đề xuất:** Đổi thành `'⛓️ Đã giải cứu 1 câu khỏi Hầm ngục (+1 tiến độ nhiệm vụ Hầm ngục)!'`.

25. **`[templates/dashboard.html : 9]` & `[templates/onboarding.html : 71]`** | **Nhóm 3 (Ngữ cảnh thời gian cứng)** |
    - **Mô tả thực tế:** Dashboard luôn chào `"Chào buổi tối,"` bất kể giờ thực tế; Onboarding luôn hiển thị chữ `"mỗi tối"` cạnh input chọn giờ kể cả khi người dùng chọn `07:00`.
    - **Cách sửa đề xuất:** Tính lời chào theo giờ hiện tại trên client (`Chào buổi sáng/chiều/tối`) ở Dashboard và đổi `"mỗi tối"` thành `"mỗi ngày"` ở Onboarding.

26. **`[templates/boss.html : 77, 102]`** | **Nhóm 3 (Nhãn cứng trên hình Boss)** |
    - **Mô tả thực tế:** Hình Boss loại `slime` hardcode nhãn `Hấp thụ 0/0`, loại `golem` hardcode `GIÁP ĐÁ XÁC SUẤT` ngay cả khi môn học là Kinh tế, Lập trình hay Triết học.
    - **Cách sửa đề xuất:** Thay bằng nhãn RPG trung lập theo hệ Boss (VD: `SLIME KHỞI NGUYÊN`, `GIÁP ĐÁ CỔ ĐẠI`) hoặc lấy từ `current_boss.chapter_label`.

27. **`[templates/map.html : 117, 120, 123, 129, 135, 141, 153]`** | **Nhóm 3 (Class Tailwind sai & tràn nhãn trên bản đồ)** |
    - **Mô tả thực tế:** (a) Dòng 120 dùng `w-15 h-15` không tồn tại trong Tailwind v3; (b) Các nhãn tên chương dùng `whitespace-nowrap` ở vị trí `left: 12%` / `88%` nên tên chương dài từ AI dễ bị cắt mất chữ bởi `overflow-hidden`; (c) Chú thích `Hang ổ Boss` dùng chấm đỏ `bg-hp` nhưng node `boss_locked` lại có viền tím `border-xp`.
    - **Cách sửa đề xuất:** Sửa `w-15 h-15` thành `w-16 h-16`, đổi nhãn node sang `max-w-[130px] text-center line-clamp-2` (bỏ `whitespace-nowrap`), và đồng bộ màu chấm chú thích với màu node Boss.

28. **`[templates/base.html : 212]` & `[templates/notifications.html : 120]`** | **Nhóm 3 (Class Tailwind v3 không hợp lệ)** |
    - **Mô tả thực tế:** `backdrop-blur-xs` (`base.html:212`) và `opacity-55` (`notifications.html:120`) không tồn tại trong Tailwind CSS v3 (build tĩnh không sinh rule CSS cho 2 class này).
    - **Cách sửa đề xuất:** Đổi `backdrop-blur-xs` -> `backdrop-blur-sm` và `opacity-55` -> `opacity-50`.

29. **`[templates/landing.html : 50]` & `[templates/boss_phase2.html : 70]`** | **Nhóm 3 (Responsive Mobile < 400px)** |
    - **Mô tả thực tế:** `ml-28` cố định trên thẻ Rồng Đạo Hàm ở `landing.html:50` và `grid-cols-2 gap-6` cố định ở `boss_phase2.html:70` gây chật/tràn lề trên màn hình điện thoại nhỏ.
    - **Cách sửa đề xuất:** Đổi `ml-28` thành `sm:ml-28` (và `ml-6`/`ml-12` thành `sm:ml-6`/`sm:ml-12`); đổi `grid-cols-2 gap-6` ở `boss_phase2.html` thành `grid-cols-1 sm:grid-cols-2 gap-4 sm:gap-6`.

30. **`[setup_offline.py : 32]`** | **Nhóm 3 (Nhãn phiên bản cũ)** |
    - **Mô tả thực tế:** Dòng log in ra `=== StudyBoss 3.0 - Cài đặt tài nguyên Offline ===`.
    - **Cách sửa đề xuất:** Cập nhật thành `StudyBoss 3.1`.

---

## 4. ĐỀ XUẤT THỨ TỰ KHẮC PHỤC KHI ĐƯỢC DUYỆT

1. **Đợt 1 (Blocker & Tương thích AI mới — Ưu tiên cao nhất):**
   - Sửa 3 Blocker: bổ sung đủ 5 font trong `static/fonts/` (`#1`), sửa kẹt `bossBusy` ở `boss.html` (`#2`), đồng bộ `nextMineQuestion` Mỏ Vàng (`#3`).
   - Nâng cấp pipeline hiển thị Markdown + LaTeX an toàn (bảo vệ công thức khỏi `*` và `DOMPurify`), mở rộng `sanitize_latex`, `repair_latex_delimiters`, `safe_truncate_latex` và chống tràn ngang công thức (`#4`–`#10`).
2. **Đợt 2 (Tương tác UI & Đồng bộ trạng thái):**
   - Thêm chống double-submit, loading & `try/catch` cho toàn bộ API POST ở Shop, Quests, Arena, Notifications, Weekly Summary, Calendar, Login, Dashboard (`#17`–`#22`).
3. **Đợt 3 (Xóa Hardcode & Tinh chỉnh Copywriting/Layout):**
   - Dọn toàn bộ chuỗi cứng Giải tích 1 / K67 / Tuần 45 / 20:30, đồng bộ Design System v3.1 và sửa các class Tailwind/Responsive (`#11`–`#16`, `#23`–`#30`).
