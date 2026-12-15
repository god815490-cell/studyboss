"""Automated verification for lecturer feedback UI/UX & combat upgrades."""

import pytest
from fastapi.testclient import TestClient

import database
import dependencies
import main
from repositories.sqlite_repo import SqliteDataRepository


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "feedback_verify.db"
    repo = SqliteDataRepository(str(db_path))
    repo.init_schema(force_reset=True)
    monkeypatch.setattr(database, "default_repo", repo)
    dependencies.study_service.repo = repo
    dependencies.tutor_service.repo = repo
    dependencies.gameplay_service.repo = repo
    dependencies.auth_service.repo = repo
    dependencies.calendar_service.repo = repo
    with TestClient(main.app) as c:
        yield c


def test_red_damage_screen_flash_and_pokemon_boss_battle_phase1(client):
    resp = client.get("/boss")
    assert resp.status_code == 200
    html = resp.text
    # Global red damage screen vignette
    assert 'id="damage-screen-flash"' in html
    assert "triggerDamageScreenFlash" in html
    # Pokémon-style 2-character battle stage (Hero vs Boss)
    assert 'id="hero-avatar"' in html
    assert 'id="boss-avatar"' in html
    assert "pokemon-platform" in html
    assert "hero-attack-lunge" in html
    assert "boss-hurt-flash" in html
    assert "boss-attack-lunge" in html
    assert "hero-hit-recoil" in html


def test_boss_phase2_pokemon_arena_and_distinct_pair_colors(client):
    resp = client.get("/boss-phase2")
    assert resp.status_code == 200
    html = resp.text
    assert 'id="p2-hero-avatar"' in html
    assert 'id="p2-boss-emblem"' in html
    assert "PAIR_COLORS" in html
    # 4 distinct, readable colors for the 4 matching pairs
    for hex_color in ("#0D9488", "#2563EB", "#D97706", "#E11D48"):
        assert hex_color in html
    assert "triggerDamageScreenFlash" in html


def test_quiz_score_review_and_explanations_ui(client):
    resp = client.get("/quiz")
    assert resp.status_code == 200
    html = resp.text
    assert 'id="quiz-summary-view"' in html
    assert 'id="quiz-review-list"' in html
    assert 'id="summary-score-ratio"' in html
    assert 'id="summary-accuracy"' in html
    assert "openQuizSummary" in html
    assert "renderReviewList" in html
    assert "setReviewFilter" in html


def test_flashcard_category_tree_ui(client):
    resp = client.get("/flashcard")
    assert resp.status_code == 200
    html = resp.text
    assert 'id="fc-category-tree"' in html
    assert 'id="fc-tree-search"' in html
    assert 'id="fc-due-only-btn"' in html
    assert "renderCategoryTree" in html
    assert "selectCategoryFilter" in html
    assert "jumpToCardInTree" in html


def test_decluttered_dashboard_and_navbar(client):
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    html = resp.text
    assert 'id="quickstart-banner"' not in html
    assert 'id="syllabus-dropzone"' in html
    assert 'id="realms-container"' in html
