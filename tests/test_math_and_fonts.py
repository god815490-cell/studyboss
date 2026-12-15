"""Unit tests cho chuẩn hóa LaTeX/KaTeX, font chữ tiếng Việt + KaTeX 100% Offline và thứ tự render Frontend."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

import ai_engine
import main
from core.security import normalize_math_text
from gateways.llm_gateway import (
    BLOOM_QUIZ_SYSTEM_INSTRUCTION,
    CONCEPT_SYSTEM_INSTRUCTION,
    CRITIQUE_SYSTEM_INSTRUCTION,
    GAUSS_TUTOR_SYSTEM_INSTRUCTION,
    RPG_SYSTEM_INSTRUCTION,
)
from gateways.quiz_quality_gate import check_latex_balanced
from gateways.schemas import validate_ai_analysis

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"


class TestNormalizeMathText:
    def test_restores_json_single_backslash_control_chars(self):
        # \x0c -> \f (\frac, \forall)
        assert normalize_math_text("$\x0crac{1}{2}$ và $\x0corall x \\in \\mathbb{R}$") == (
            r"$\frac{1}{2}$ và $\forall x \in \mathbb{R}$"
        )
        # \x09 -> \t (\theta, \times, \text, \to, \tan)
        raw_tab = "$\x09heta$, $a \x09imes b$, $\x09ext{giới hạn}$, $x \x09o 0$, $\x09an(x)$"
        assert normalize_math_text(raw_tab) == (
            r"$\theta$, $a \times b$, $\text{giới hạn}$, $x \to 0$, $\tan(x)$"
        )
        # \x08 -> \b (\beta, \begin, \bar)
        raw_bs = "$\x08eta + \x08ar{x}$ và $$\x08egin{cases} x \\\\ y \\end{cases}$$"
        assert normalize_math_text(raw_bs) == (
            r"$\beta + \bar{x}$ và $$\begin{cases} x \\ y \end{cases}$$"
        )
        # \x0d -> \r (\right, \rho, \rightarrow)
        raw_cr = r"$\left(x\x0dight)$, $\x0dho$, $A \x0dightarrow B$".replace(r"\x0d", "\x0d")
        assert normalize_math_text(raw_cr) == r"$\left(x\right)$, $\rho$, $A \rightarrow B$"

    def test_preserves_vietnamese_and_calculus_formulas(self):
        expr = r"Tính giới hạn $\lim_{x \to 0} \frac{\sin(5x)}{x} = 5$ với $\forall x \in \mathbb{R}, x \neq 0$."
        assert normalize_math_text(expr) == expr

        vn_display = r"$$\text{Định lý kẹp: } \int_0^{\infty} e^{-x}\,dx = 1 \le \sum_{n=1}^{\infty} \frac{1}{n^2}$$"
        assert normalize_math_text(vn_display) == vn_display
        assert ai_engine.normalize_math_text(vn_display) == vn_display

    def test_normalizes_whitespace_and_repairs_delimiters_without_breaking_currency(self):
        spaced = r"Giá trị $ \frac{\sin(5x)}{x} $ và \( x_1 + x_2 \)."
        assert normalize_math_text(spaced) == r"Giá trị $\frac{\sin(5x)}{x}$ và \(x_1 + x_2\)."

        # Không làm hỏng ký hiệu tiền tệ 50$
        currency = "Chi phí dự kiến là 50$ cho cả khóa học."
        repaired_currency = normalize_math_text(currency)
        assert check_latex_balanced(repaired_currency) is True
        assert "50" in repaired_currency

        # Vá công thức thiếu $ hoặc ngoặc } ở cuối
        broken = "Kết quả là $\x0crac{1}{2"
        fixed = normalize_math_text(broken)
        assert fixed == r"Kết quả là $\frac{1}{2}$"
        assert check_latex_balanced(fixed) is True

        # Vá \neq / \nabla bị gãy dòng bên trong cả khối display $$...$$
        broken_disp = "$$x \neq 0$$".replace(r"\n", "\n")
        assert normalize_math_text(broken_disp) == r"$$x \neq 0$$"

    def test_validate_ai_analysis_and_prompts_enforce_latex_hygiene(self):
        dirty_payload = {
            "symbol": r"$\Omega$",
            "summary": "Tóm tắt: $\x0crac{d}{dx}(\x09an x) = \\sec^2 x$ với $x \x09o 0$.",
            "boss": {
                "name": "Rồng Giới Hạn",
                "svg_type": "dragon",
                "weakness": "Công thức $\x08eta + \x0crac{1}{2}$",
                "quote": "Giải $\x09ext{giới hạn}$ đi!",
                "hp": 900,
                "max_hp": 900,
                "reward_xp": 280,
                "reward_gold": 150,
            },
            "nodes": [
                {
                    "num": 1,
                    "name": "Giới hạn",
                    "area": "ẢI 1",
                    "boss_id": "slime",
                    "boss_name": "Slime",
                    "status": "current",
                    "quiz_count": 5,
                    "fc_count": 4,
                    "accuracy": 0,
                    "quote": "$\\lim_{x \x09o 0} \x0crac{\\sin(5x)}{x} = 5$",
                }
            ],
            "quiz_bank": [
                {
                    "id": 1,
                    "chapter": "CH.1",
                    "question": "Tính $\\lim_{x \x09o 0} \x0crac{\\sin(5x)}{x}$?",
                    "options": ["$5$", "$1$", "$0$", "$\\infty$"],
                    "correct": 0,
                    "explanation": "Áp dụng $\\lim_{u \x09o 0} \x0crac{\\sin u}{u} = 1$ với $u = 5x$, suy ra kết quả bằng $5$.",
                }
            ],
            "flashcards": [
                {
                    "id": 1,
                    "tag": "CH.1",
                    "front": "$\x0crac{\\sin(5x)}{x}$ khi $x \x09o 0$",
                    "prompt": "Giá trị giới hạn là bao nhiêu?",
                    "back": "$\x09ext{Kết quả: } 5$ vì $\x08eta = 5$.",
                }
            ],
        }
        cleaned = validate_ai_analysis(dirty_payload)
        assert r"\frac{d}{dx}(\tan x)" in cleaned["summary"]
        assert r"\beta + \frac{1}{2}" in cleaned["boss"]["weakness"]
        assert r"\text{giới hạn}" in cleaned["boss"]["quote"]
        assert r"\lim_{x \to 0} \frac{\sin(5x)}{x} = 5" in cleaned["nodes"][0]["quote"]
        assert r"\frac{\sin(5x)}{x}" in cleaned["quiz_bank"][0]["question"]
        assert r"\text{Kết quả: } 5" in cleaned["flashcards"][0]["back"]

        # System prompt yêu cầu escape \\ trong JSON và \text{...} cho tiếng Việt
        for prompt in (
            CONCEPT_SYSTEM_INSTRUCTION,
            RPG_SYSTEM_INSTRUCTION,
            BLOOM_QUIZ_SYSTEM_INSTRUCTION,
            CRITIQUE_SYSTEM_INSTRUCTION,
            GAUSS_TUTOR_SYSTEM_INSTRUCTION,
        ):
            assert r"\\" in prompt
            assert r"\text{...}" in prompt


class TestOfflineFontsAndFrontendMathContract:
    def test_all_css_referenced_font_files_exist_and_return_http_200(self):
        css_files = [
            ROOT_DIR / "input.css",
            STATIC_DIR / "css" / "tailwind.min.css",
            STATIC_DIR / "katex" / "katex.min.css",
        ]
        font_urls = set()

        for css_path in css_files:
            assert css_path.is_file(), f"Thiếu file CSS: {css_path}"
            css_text = css_path.read_text(encoding="utf-8")
            for raw_url in re.findall(r"url\(([^)]+)\)", css_text):
                u = raw_url.strip().strip("'\"")
                if u.startswith("data:"):
                    continue
                assert not u.startswith(("http://", "https://", "//")), f"Phát hiện CDN ngoài trong {css_path.name}: {u}"
                if not re.search(r"\.(?:woff2|woff|ttf)(?:[?#].*)?$", u, re.IGNORECASE):
                    continue
                clean_u = u.split("?")[0].split("#")[0]
                if clean_u.startswith("/static/"):
                    disk_path = ROOT_DIR / clean_u.lstrip("/")
                    route_url = clean_u
                else:
                    disk_path = (css_path.parent / clean_u).resolve()
                    route_url = "/" + disk_path.relative_to(ROOT_DIR.resolve()).as_posix()

                assert disk_path.is_file(), f"File font không tồn tại trên đĩa: {disk_path}"
                assert disk_path.stat().st_size > 1000, f"File font bị rỗng/hỏng: {disk_path}"
                font_urls.add(route_url)

        # Kiểm tra chắc chắn có đủ font tiếng Việt + bộ font KaTeX cốt lõi
        required_fonts = [
            "/static/fonts/BeVietnamPro-Regular.woff2",
            "/static/fonts/BeVietnamPro-SemiBold.woff2",
            "/static/fonts/BeVietnamPro-Bold.woff2",
            "/static/katex/fonts/KaTeX_Main-Regular.woff2",
            "/static/katex/fonts/KaTeX_Math-Italic.woff2",
            "/static/katex/fonts/KaTeX_AMS-Regular.woff2",
            "/static/katex/fonts/KaTeX_Size1-Regular.woff2",
            "/static/katex/fonts/KaTeX_Size2-Regular.woff2",
            "/static/katex/fonts/KaTeX_Size3-Regular.woff2",
            "/static/katex/fonts/KaTeX_Size4-Regular.woff2",
        ]
        for rf in required_fonts:
            assert rf in font_urls, f"Thiếu khai báo font bắt buộc trong CSS: {rf}"

        with TestClient(main.app) as client:
            for url in sorted(font_urls):
                resp = client.get(url)
                assert resp.status_code == 200, f"Route font lỗi {resp.status_code}: {url}"
                assert len(resp.content) > 1000

    def test_frontend_render_helpers_and_katex_css_rules(self):
        base_html = (ROOT_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        assert "window.renderStudyContent" in base_html
        assert "window.renderStudyMath" in base_html
        assert "throwOnError: false" in base_html
        assert "strict: 'ignore'" in base_html or 'strict: "ignore"' in base_html
        assert "@@SBMATH" in base_html
        # katex.min.css phải nạp TRƯỚC tailwind.min.css để custom CSS trong input.css ghi đè chuẩn
        assert base_html.index("/static/katex/katex.min.css") < base_html.index("/static/css/tailwind.min.css")

        # Tất cả màn hình động đều gọi renderStudyMath / renderStudyContent
        for tpl_name in (
            "quiz.html",
            "boss.html",
            "boss_phase2.html",
            "gauss.html",
            "flashcard.html",
            "realm.html",
        ):
            tpl_text = (ROOT_DIR / "templates" / tpl_name).read_text(encoding="utf-8")
            assert "renderStudyMath(" in tpl_text, f"{tpl_name} chưa gọi window.renderStudyMath(...)"

        # Kiểm tra tailwind.min.css đã rebuild đầy đủ quy tắc KaTeX mới
        tw_css = (STATIC_DIR / "css" / "tailwind.min.css").read_text(encoding="utf-8")
        assert "font-size:1.15em" in tw_css
        assert "border-radius:12px" in tw_css
        assert "overflow-x:auto" in tw_css
        assert "Be Vietnam Pro" in tw_css
        assert "unicode-range:" in tw_css
        assert "u+2190-21ff" in tw_css.lower()
        assert "u+22??" in tw_css.lower() or "u+2200-22ff" in tw_css.lower()
        assert "katex-ignore" in base_html

        # Kiểm tra các bản vá UI Gauss & Chapter Summary (ai_warning, abort guard, Dark Mode tokens)
        gauss_html = (ROOT_DIR / "templates" / "gauss.html").read_text(encoding="utf-8")
        assert "gauss-ai-warning-banner" in gauss_html
        assert "smartTurnAbortedByUser" in gauss_html
        assert 'onclick="submitSmartTurn(event)"' not in gauss_html

        cs_html = (ROOT_DIR / "templates" / "chapter_summary.html").read_text(encoding="utf-8")
        assert "bg-[#FCF9F4]" not in cs_html
        assert "bg-[#FBF3EB]" not in cs_html
        assert "text-[#1F1A17]" not in cs_html
