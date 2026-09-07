"""Alembic migrations: upgrade head / downgrade base on a real SQLite file."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config(database_url: str) -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def _tables(db_path: Path) -> set[str]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {row[0] for row in rows}


def test_upgrade_head_creates_feedback_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mig.db"
    database_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    from interview_generator.config import get_settings

    get_settings.cache_clear()
    try:
        command.upgrade(_alembic_config(database_url), "head")

        tables = _tables(db_path)
        assert "interview_feedback" in tables
        assert "alembic_version" in tables

        columns = {
            row[1]
            for row in sqlite3.connect(db_path).execute("PRAGMA table_info(interview_feedback)")
        }
        assert {"id", "question_id", "category", "created_at"} <= columns
    finally:
        get_settings.cache_clear()


def test_downgrade_base_removes_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "mig.db"
    database_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    from interview_generator.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = _alembic_config(database_url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        assert "interview_feedback" not in _tables(db_path)
    finally:
        get_settings.cache_clear()


def test_migrations_are_replayable_from_scratch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """head -> base -> head must converge on the same schema."""
    db_path = tmp_path / "mig.db"
    database_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    from interview_generator.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = _alembic_config(database_url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        assert "interview_feedback" in _tables(db_path)
    finally:
        get_settings.cache_clear()
