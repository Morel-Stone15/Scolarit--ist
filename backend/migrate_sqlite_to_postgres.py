"""
Migre la base SQLite locale (backend/ist_diplomes.db) vers PostgreSQL (Neon, Render, etc.).

Utilisation :
    python backend/migrate_sqlite_to_postgres.py "postgresql://user:pass@host/db?sslmode=require"
"""
import os
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

TABLE_ORDER = [
    "users",
    "specialities",
    "diploma_templates",
    "students",
    "diplomas",
    "qrcode_scans",
    "audit_logs",
]


def main():
    if len(sys.argv) < 2:
        print("Usage: python backend/migrate_sqlite_to_postgres.py <POSTGRES_DATABASE_URL>")
        sys.exit(1)

    target_url = sys.argv[1].strip()
    if target_url.startswith("postgres://"):
        target_url = "postgresql+psycopg://" + target_url[len("postgres://"):]
    elif target_url.startswith("postgresql://"):
        target_url = "postgresql+psycopg://" + target_url[len("postgresql://"):]

    sqlite_path = BACKEND_DIR / "ist_diplomes.db"
    if not sqlite_path.exists():
        print(f"Base SQLite introuvable : {sqlite_path}")
        sys.exit(1)

    os.environ["DATABASE_URL"] = target_url
    from sqlalchemy import create_engine, text
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from app.database import Base
    from app import models  # noqa: F401 — enregistre les tables

    pg_engine = create_engine(target_url, pool_pre_ping=True)
    Base.metadata.create_all(bind=pg_engine)

    src = sqlite3.connect(str(sqlite_path))
    src.row_factory = sqlite3.Row
    try:
        with pg_engine.begin() as dst:
            for table_name in TABLE_ORDER:
                table = Base.metadata.tables.get(table_name)
                if table is None:
                    continue
                exists = src.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (table_name,),
                ).fetchone()
                if not exists:
                    print(f"  [SKIP] {table_name} absente de SQLite")
                    continue

                rows = [dict(r) for r in src.execute(f'SELECT * FROM "{table_name}"').fetchall()]
                if not rows:
                    print(f"  [0]    {table_name}")
                    continue

                valid_cols = set(table.columns.keys())
                # Convertir les booléens SQLite (0/1) pour PostgreSQL
                bool_cols = {
                    col.name
                    for col in table.columns
                    if str(col.type).upper() in ("BOOLEAN", "BOOL")
                }
                cleaned_rows = []
                for row in rows:
                    item = {}
                    for k, v in row.items():
                        if k not in valid_cols:
                            continue
                        if k in bool_cols and v is not None:
                            v = bool(v)
                        item[k] = v
                    cleaned_rows.append(item)

                # Insertion par lots idempotente (ignore les IDs déjà existants)
                inserted = 0
                batch_size = 200
                for i in range(0, len(cleaned_rows), batch_size):
                    batch = cleaned_rows[i : i + batch_size]
                    stmt = pg_insert(table).values(batch).on_conflict_do_nothing()
                    res = dst.execute(stmt)
                    if res.rowcount and res.rowcount > 0:
                        inserted += res.rowcount
                print(f"  [OK]   {table_name}: {len(cleaned_rows)} lues, {inserted} insérées")
    finally:
        src.close()
        pg_engine.dispose()

    print("\nMigration terminée avec succès !")


if __name__ == "__main__":
    main()
