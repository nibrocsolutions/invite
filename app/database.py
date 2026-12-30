from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

settings.data_dir.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def prepare_database(bind=None) -> None:
    from app.events import migrate_schema, seed_first_event
    from app import models as _models  # noqa: F401

    target = bind or engine
    Base.metadata.create_all(bind=target)
    migrate_schema(target)
    session_factory = sessionmaker(bind=target, autoflush=False, autocommit=False)
    db = session_factory()
    try:
        seed_first_event(db)
    finally:
        db.close()
