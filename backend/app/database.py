from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import StaticPool, NullPool
import os
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "ist_diplomes.db"
_env_db = (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or "").strip()
if _env_db:
    DATABASE_URL = _env_db
elif os.getenv("VERCEL"):
    DATABASE_URL = f"sqlite:///{(Path(tempfile.gettempdir()) / 'ist_diplomes.db').as_posix()}"
else:
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

# Compatibilité hébergeurs (Render, Railway, Neon…) : "postgres://" -> pilote psycopg 3
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]

if DATABASE_URL.startswith("sqlite:///"):
    _raw_sqlite = DATABASE_URL.removeprefix("sqlite:///")
    if os.name == "nt" and _raw_sqlite.startswith("/"):
        _raw_sqlite = _raw_sqlite[1:]
    _sqlite_file = Path(_raw_sqlite)
    if _sqlite_file.parent and not _sqlite_file.parent.exists():
        _sqlite_file.parent.mkdir(parents=True, exist_ok=True)

_is_sqlite = "sqlite" in DATABASE_URL
_is_memory_sqlite = _is_sqlite and ":memory:" in DATABASE_URL
if _is_memory_sqlite:
    _engine_kwargs = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
elif _is_sqlite:
    _engine_kwargs = {"connect_args": {"check_same_thread": False, "timeout": 30}, "poolclass": NullPool}
else:
    _engine_kwargs = {"pool_pre_ping": True, "pool_recycle": 300}
engine = create_engine(DATABASE_URL, **_engine_kwargs)

if _is_sqlite and not _is_memory_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        finally:
            cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
