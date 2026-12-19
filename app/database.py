"""SQLAlchemy database connection, SQLite pragmas, and FTS5 initialization."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DB_PATH, ensure_directories


class Base(DeclarativeBase):
    """Declarative base for all GEMA ORM models."""


def _configure_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.close()


def create_gema_engine(db_path: Path | str | None = None) -> Engine:
    """Create a SQLAlchemy engine pointing to the local SQLite database."""
    if db_path is None:
        ensure_directories()
        target = DB_PATH
    else:
        target = Path(db_path)
        target.parent.mkdir(parents=True, exist_ok=True)

    url = f"sqlite:///{target.as_posix()}"
    eng = create_engine(
        url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    event.listen(eng, "connect", _configure_sqlite_pragmas)
    return eng


engine = create_gema_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


FTS5_DDL = [
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
        content,
        section_title,
        content='document_chunks',
        content_rowid='id',
        tokenize='unicode61 remove_diacritics 2'
    );
    """,
    """
    CREATE TRIGGER IF NOT EXISTS document_chunks_ai AFTER INSERT ON document_chunks BEGIN
        INSERT INTO document_chunks_fts(rowid, content, section_title)
        VALUES (new.id, new.content, COALESCE(new.section_title, ''));
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS document_chunks_ad AFTER DELETE ON document_chunks BEGIN
        INSERT INTO document_chunks_fts(document_chunks_fts, rowid, content, section_title)
        VALUES ('delete', old.id, old.content, COALESCE(old.section_title, ''));
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS document_chunks_au AFTER UPDATE ON document_chunks BEGIN
        INSERT INTO document_chunks_fts(document_chunks_fts, rowid, content, section_title)
        VALUES ('delete', old.id, old.content, COALESCE(old.section_title, ''));
        INSERT INTO document_chunks_fts(rowid, content, section_title)
        VALUES (new.id, new.content, COALESCE(new.section_title, ''));
    END;
    """,
]


def init_db(target_engine: Engine | None = None) -> None:
    """Create all ORM tables and the SQLite FTS5 index with sync triggers."""
    from app import models  # noqa: F401  Ensure ORM metadata is registered

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        for stmt in FTS5_DDL:
            conn.execute(text(stmt))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
