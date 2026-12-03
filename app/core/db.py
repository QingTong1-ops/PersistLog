from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

_database_url = settings.resolved_database_url()
# MySQL column defaults such as CURRENT_TIMESTAMP use the session time zone.
# Keep every connection in UTC so naive TIMESTAMP/DATETIME values match the
# UTC ISO strings returned by the API, regardless of the server's local zone.
_connect_args = (
    {"init_command": "SET time_zone = '+00:00'"}
    if _database_url.startswith("mysql")
    else {}
)

engine = create_engine(
    _database_url,
    connect_args=_connect_args,
    echo=settings.database_echo,
    pool_pre_ping=True,
    pool_recycle=settings.database_pool_recycle,
    pool_size=settings.database_pool_size,
    max_overflow=10,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
