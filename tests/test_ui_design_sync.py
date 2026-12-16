"""Automated UI/UX Design System Synchronization & Superpowers Verification Suite."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import database
import dependencies
import main
from repositories.sqlite_repo import SqliteDataRepository

ALL_GET_ROUTES = [
    "/",
    "/landing",
    "/login",
    "/onboarding",
    "/dashboard",
    "/realm",
    "/quiz",
    "/boss",
    "/boss-phase2",
    "/map",
    "/flashcard",
    "/adaptive",
    "/gauss",
    "/shop",
    "/arena",
    "/raid",
    "/quests",
    "/calendar",
    "/stats",
    "/weekly-summary",
    "/notifications",
    "/design-system",
]


class _VisibleHtmlInspector(HTMLParser):
    """Extracts visible text & non-JS HTML attributes (ignoring <script> and <style> blocks)."""

    def __init__(self):
        super().__init__()
        self._skip_depth = 0
        self.text_chunks = []
        self.attr_values = []
        self.external_asset_urls = []
        self.static_urls = set()

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in ("script", "style"):
            self._skip_depth += 1
        attr_dict = dict(attrs)
        for k, v in attrs:
            if v is None:
                continue
            kl = k.lower()
            if kl in ("src", "href"):
                if v.startswith("/static/"):
                    self.static_urls.add(v.split("?")[0].split("#")[0])
                elif t in ("script", "link", "img", "iframe") and (
                    v.startswith("http://") or v.startswith("https://") or v.startswith("//")
                ):
                    self.external_asset_urls.append((t, v))
            if not kl.startswith("on") and kl not in ("d", "points", "viewbox", "style", "class"):
                self.attr_values.append(f"{kl}={v}")

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.text_chunks.append(data)


@pytest.fixture()
def ui_env(tmp_path, monkeypatch):
    db_path = tmp_path / "ui_verify.db"
    repo = SqliteDataRepository(str(db_path))
    repo.init_schema(force_reset=True)
    monkeypatch.setattr(database, "default_repo", repo)
    dependencies.study_service.repo = repo
    dependencies.tutor_service.repo = repo
    dependencies.gameplay_service.repo = repo
    dependencies.auth_service.repo = repo
    dependencies.calendar_service.repo = repo
    with TestClient(main.app) as client:
        yield {"client": client, "repo": repo}


def test_static_template_hygiene_and_safe_api_fetch():
    templates_dir = Path(__file__).resolve().parent.parent / "templates"
    html_files = sorted(templates_dir.rglob("*.html"))
    assert len(html_files) >= 22

    bare_fetch_re = re.compile(r"(?<![A-Za-z0-9_])fetch\s*\(")
    safe_fetch_re = re.compile(r"safeApiFetch\s*\(")
    try_block_re = re.compile(r"\btry\s*\{")
    forbidden_css_re = re.compile(
        r"hover:scale-105|scale-105|from-purple|to-pink|bg-night|bg-dungeon|bg-slate|text-ivory|text-muted|drop-shadow-\[0_12px_22px_rgba\(129,140,248"
    )

    top_level_pages = [
        f for f in html_files
        if f.parent == templates_dir and f.name not in ("base.html", "town_prototype.html")
    ]
    assert len(top_level_pages) >= 21

    for f in html_files:
        content = f.read_text(encoding="utf-8")
        assert not forbidden_css_re.search(content), f"Legacy neon/purple/scale class found in {f.name}"
        if f.name not in ("base.html", "town_prototype.html"):
            assert not bare_fetch_re.search(content), f"Bare fetch() found in {f.name} — must use safeApiFetch()"
        safe_calls = len(safe_fetch_re.findall(content))
        if f.name not in ("base.html", "town_prototype.html") and safe_calls > 0:
            try_blocks = len(try_block_re.findall(content))
            assert try_blocks >= safe_calls, f"{f.name} has {safe_calls} safeApiFetch() calls but only {try_blocks} try/catch blocks"

    for page in top_level_pages:
        content = page.read_text(encoding="utf-8")
        assert "glass-panel" in content, f"Missing .glass-panel in {page.name}"
        assert "ceramic-card" in content, f"Missing .ceramic-card in {page.name}"


def test_all_22_get_routes_200_zero_cdn_zero_404_zero_none_undefined(ui_env):
    client: TestClient = ui_env["client"]
    static_dir = dependencies.STATIC_DIR
    has_local_tailwind = (static_dir / "css" / "tailwind.min.css").is_file()
    assert has_local_tailwind is True, "static/css/tailwind.min.css must exist"

    discovered_static = set()
    raw_leak_re = re.compile(r"\b(?:None|Undefined|undefined)\b")

    for route in ALL_GET_ROUTES:
        resp = client.get(route)
        assert resp.status_code == 200, f"GET {route} returned {resp.status_code}"

        inspector = _VisibleHtmlInspector()
        inspector.feed(resp.text)
        discovered_static.update(inspector.static_urls)

        # 0 external CDN links when has_local_tailwind is True (allow Google Fonts on standalone Pixel RPG "/")
        non_font_ext = [
            item for item in inspector.external_asset_urls
            if not (route == "/" and "fonts.goog" in item[1] or (route == "/" and "fonts.gstatic" in item[1]))
        ]
        assert non_font_ext == [], (
            f"External CDN asset found on {route}: {non_font_ext}"
        )

        # 0 raw None / Undefined in visible text or attributes
        visible_text = " ".join(inspector.text_chunks)
        m_txt = raw_leak_re.search(visible_text)
        assert m_txt is None, f"Raw '{m_txt.group(0)}' leaked in visible text on {route}"

        for attr_pair in inspector.attr_values:
            m_attr = raw_leak_re.search(attr_pair)
            assert m_attr is None, f"Raw '{m_attr.group(0)}' leaked in attribute '{attr_pair}' on {route}"

    # Also extract url(...) references inside local CSS bundles (fonts, katex fonts)
    for css_rel in ("/static/css/tailwind.min.css", "/static/katex/katex.min.css"):
        discovered_static.add(css_rel)
        css_file = static_dir.parent / css_rel.lstrip("/")
        if css_file.is_file():
            css_txt = css_file.read_text(encoding="utf-8", errors="ignore")
            for raw_u in re.findall(r"url\(([^)]+)\)", css_txt):
                u = raw_u.strip().strip("'\"")
                if u.startswith("data:"):
                    continue
                assert not u.startswith("http://") and not u.startswith("https://"), f"External URL in {css_rel}: {u}"
                if u.startswith("/static/"):
                    discovered_static.add(u.split("?")[0].split("#")[0])
                elif not u.startswith("/"):
                    resolved = (css_file.parent / u.split("?")[0].split("#")[0]).resolve()
                    rel_static = "/" + resolved.relative_to(static_dir.parent.resolve()).as_posix()
                    discovered_static.add(rel_static)

    assert len(discovered_static) >= 5
    for static_url in sorted(discovered_static):
        s_resp = client.get(static_url)
        assert s_resp.status_code == 200, f"Static asset 404/error: {static_url} -> {s_resp.status_code}"


def test_all_22_get_routes_with_zero_realms_have_no_none_or_500(ui_env):
    client: TestClient = ui_env["client"]
    repo: SqliteDataRepository = ui_env["repo"]
    for r in list(repo.get_full_state("guest")["realms"]):
        repo.delete_realm("guest", r["id"])

    raw_leak_re = re.compile(r"\b(?:None|Undefined|undefined)\b")
    for route in ALL_GET_ROUTES:
        resp = client.get(route)
        assert resp.status_code == 200, f"Empty-state GET {route} returned {resp.status_code}"
        inspector = _VisibleHtmlInspector()
        inspector.feed(resp.text)
        visible_text = " ".join(inspector.text_chunks)
        assert raw_leak_re.search(visible_text) is None, f"Empty-state raw None/Undefined on {route}"


def test_flashcard_3d_srs_map_dynamic_chapters_and_design_system_tokens(ui_env):
    client: TestClient = ui_env["client"]
    repo: SqliteDataRepository = ui_env["repo"]

    # 1. Flashcard 3D flip + monospace SRS date badge
    r_fc = client.get("/flashcard")
    assert r_fc.status_code == 200
    assert "fc-perspective" in r_fc.text
    assert "fc-flip-inner" in r_fc.text
    assert 'id="fc-srs-badge"' in r_fc.text
    assert "font-mono" in r_fc.text and "SRS //" in r_fc.text

    # 2. Map dynamic tactical diagram adapts to actual chapter count (test 2 chapters vs 6 chapters)
    with repo.atomic_transaction() as (conn, cur):
        cur.execute("DELETE FROM realm_nodes WHERE account_id = 'guest' AND realm_id = 'giai-tich-1' AND num > 2")
    r_map_2 = client.get("/map?realm_id=giai-tich-1")
    assert r_map_2.status_code == 200
    assert "[ SECTOR_MAP // 2 CHƯƠNG ]" in r_map_2.text
    assert 'id="map-node-1"' in r_map_2.text
    assert 'id="map-node-2"' not in r_map_2.text

    with repo.atomic_transaction() as (conn, cur):
        for n_num in (3, 4, 5, 6):
            cur.execute(
                """
                INSERT INTO realm_nodes (account_id, realm_id, num, area, name, boss_id, boss_name, quiz_count, fc_count, accuracy, status, quote)
                VALUES ('guest', 'giai-tich-1', ?, ?, ?, 'dragon', 'Rồng Giải Tích', 5, 4, 0, 'locked', 'Kiểm thử sơ đồ động')
                """,
                (n_num, f"CHƯƠNG {n_num}", f"Chương mở rộng {n_num}"),
            )
    r_map_6 = client.get("/map?realm_id=giai-tich-1")
    assert r_map_6.status_code == 200
    assert "[ SECTOR_MAP // 6 CHƯƠNG ]" in r_map_6.text
    assert 'id="map-node-5"' in r_map_6.text

    # 3. Design System reflects exact Sunlit Ceramic & Liquid Glass palette & primitives
    r_ds = client.get("/design-system")
    assert r_ds.status_code == 200
    for token_hex in (
        "#F6F1E9",
        "#EDE5D8",
        "#FCF9F4",
        "#FFFDF9",
        "#1F1A17",
        "#6E645C",
        "#D95D39",
        "#E86A4A",
        "#2EAE7D",
        "#3B6EF6",
    ):
        assert token_hex in r_ds.text, f"Missing token {token_hex} in design_system.html"
    assert "glass-panel" in r_ds.text
    assert "ceramic-card" in r_ds.text
    assert "btn-primary" in r_ds.text
    assert "setAppTheme" in r_ds.text

    # 4. Boss Phase 1 & Phase 2 frosted dark espresso stage (#1E1916), sculpted bronze-coral SVG & 60fps HP gauge
    for boss_route in ("/boss", "/boss-phase2"):
        r_b = client.get(boss_route)
        assert r_b.status_code == 200
        assert "boss-stage-espresso" in r_b.text
        assert "boss-hp-trail" in r_b.text
        assert "boss-hp-fill" in r_b.text
        assert "hp-segmented-dark" in r_b.text
        assert "<linearGradient" in r_b.text


def test_eval_csv_20_samples_and_changelog_standards():
    import csv
    from gateways.quiz_quality_gate import check_latex_balanced

    root_dir = Path(__file__).resolve().parent.parent
    eval_path = root_dir / "eval.csv"
    changelog_path = root_dir / "CHANGELOG.md"

    assert eval_path.is_file(), "eval.csv must exist in project root"
    assert changelog_path.is_file(), "CHANGELOG.md must exist in project root"
    assert not eval_path.read_bytes().startswith(b"\xef\xbb\xbf"), "eval.csv must not contain UTF-8 BOM"
    assert not changelog_path.read_bytes().startswith(b"\xef\xbb\xbf"), "CHANGELOG.md must not contain UTF-8 BOM"

    with eval_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    assert len(rows) == 20, f"Expected 20 AI evaluation samples in eval.csv, got {len(rows)}"
    normal_rows = [r for r in rows if r.get("category") == "normal"]
    trap_rows = [r for r in rows if r.get("category") == "hard_trap"]
    assert len(normal_rows) == 14, f"Expected 14 normal samples, got {len(normal_rows)}"
    assert len(trap_rows) == 6, f"Expected 6 hard/trap samples, got {len(trap_rows)}"

    for r in rows:
        assert r.get("id", "").startswith("EVAL-")
        assert r.get("input_query", "").strip()
        assert r.get("expected_behavior", "").strip()
        assert check_latex_balanced(r["input_query"]), f"Unbalanced LaTeX in {r['id']} input_query"
        assert check_latex_balanced(r["expected_behavior"]), f"Unbalanced LaTeX in {r['id']} expected_behavior"

    cl_text = changelog_path.read_text(encoding="utf-8")
    assert "[3.1.0]" in cl_text
    assert "Sunlit Ceramic & Liquid Glass" in cl_text
    assert "eval.csv" in cl_text
