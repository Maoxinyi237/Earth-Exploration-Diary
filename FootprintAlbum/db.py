from __future__ import annotations

from pathlib import Path

from sqlmodel import SQLModel, Session, create_engine


BASE_DIR = Path(__file__).resolve().parent
ALBUM_DIR = BASE_DIR / "data" / "albums"
DB_PATH = ALBUM_DIR / "meta.db"

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})


def init_db() -> None:
    ALBUM_DIR.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)


def get_session() -> Session:
    return Session(engine)


def session_dep():
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()

