import json
import os
import re
import tempfile
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import StaticPool, NullPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "ist_diplomes.db"


def supabase_config_path() -> Path:
    """Retourne le chemin du fichier de configuration Supabase persistant."""
    base_dir = Path(os.environ.get("MEDIA_DIR") or BACKEND_DIR)
    return base_dir / ".supabase_config.json"


def load_saved_supabase_config() -> dict:
    """Lit la configuration Supabase sauvegardée depuis l'interface admin."""
    path = supabase_config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def normalize_database_url(raw_url: str) -> str:
    """Normalise une URL PostgreSQL/Supabase pour SQLAlchemy + psycopg 3."""
    url = str(raw_url or "").strip()
    if not url:
        return url
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]

    low = url.lower()
    if ("supabase.co" in low or "supabase.com" in low) and "sslmode=" not in low:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


def mask_database_url(url: str) -> str:
    """Masque le mot de passe dans une URL de connexion avant affichage."""
    text = str(url or "")
    if not text:
        return ""
    return re.sub(r"(://[^:/@]+):([^@]+)@", r"\1:********@", text)


def detect_database_backend(url: str) -> str:
    low = str(url or "").lower()
    if "supabase.co" in low or "supabase.com" in low:
        return "supabase"
    if "postgresql" in low or low.startswith("postgres://"):
        return "postgresql"
    return "sqlite"


def build_engine_for_url(db_url: str):
    """Crée un engine SQLAlchemy adapté à SQLite, PostgreSQL ou Supabase Pooler."""
    normalized = normalize_database_url(db_url)
    if normalized.startswith("sqlite:///"):
        raw_sqlite = normalized.removeprefix("sqlite:///")
        if os.name == "nt" and raw_sqlite.startswith("/"):
            raw_sqlite = raw_sqlite[1:]
        if raw_sqlite and ":memory:" not in raw_sqlite:
            sqlite_file = Path(raw_sqlite)
            if sqlite_file.parent and not sqlite_file.parent.exists():
                sqlite_file.parent.mkdir(parents=True, exist_ok=True)

    is_sqlite = "sqlite" in normalized
    is_memory_sqlite = is_sqlite and ":memory:" in normalized

    if is_memory_sqlite:
        kwargs = {
            "connect_args": {"check_same_thread": False},
            "poolclass": StaticPool,
        }
    elif is_sqlite:
        kwargs = {
            "connect_args": {"check_same_thread": False, "timeout": 30},
            "poolclass": NullPool,
        }
    else:
        kwargs = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        }
        low = normalized.lower()
        # Indispensable pour le Transaction Pooler PgBouncer de Supabase (port 6543) avec psycopg 3
        if "supabase.co" in low or "supabase.com" in low or ":6543" in low:
            kwargs["connect_args"] = {"prepare_threshold": None}

    eng = create_engine(normalized, **kwargs)

    if is_sqlite and not is_memory_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA busy_timeout=30000")
                cursor.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            finally:
                cursor.close()

    return eng


# ── Résolution de l'URL active (priorité Supabase Cloud > env > config > SQLite) ──
_saved_supa = load_saved_supabase_config()
_env_db = (
    os.getenv("SUPABASE_DB_URL")
    or os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or ""
).strip()
DB_ENV_OVERRIDE = bool(_env_db)

if _env_db:
    DATABASE_URL = normalize_database_url(_env_db)
elif _saved_supa.get("enabled") and str(_saved_supa.get("db_url") or "").strip():
    DATABASE_URL = normalize_database_url(str(_saved_supa["db_url"]).strip())
elif os.getenv("VERCEL"):
    DATABASE_URL = f"sqlite:///{(Path(tempfile.gettempdir()) / 'ist_diplomes.db').as_posix()}"
else:
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

DATABASE_BACKEND = detect_database_backend(DATABASE_URL)
engine = build_engine_for_url(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
