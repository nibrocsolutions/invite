from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import prepare_database
from app.models import CandySignup, Event


def test_existing_candy_rows_attach_to_seeded_event(tmp_path):
    db_path = tmp_path / "legacy.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE candy_signups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(120) NOT NULL,
                    candy TEXT NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                "INSERT INTO candy_signups (name, candy, created_at) "
                "VALUES ('Alex', 'Peppermint bark', :created)"
            ),
            {"created": datetime.now(timezone.utc).isoformat()},
        )

    prepare_database(engine)
    session = sessionmaker(bind=engine)()
    try:
        event = session.query(Event).one()
        signup = session.query(CandySignup).one()
        assert event.slug == "gingerbread-house-decorating-party"
        assert signup.event_id == event.id
        assert signup.candy == "Peppermint bark"
    finally:
        session.close()
