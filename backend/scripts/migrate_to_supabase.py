"""
Script CLI de migration des données locales (SQLite / PostgreSQL) vers Supabase (PostgreSQL Cloud).

Utilisation :
    py -3 backend/scripts/migrate_to_supabase.py "postgresql://postgres.[ref]:[mot_de_passe]@aws-0-eu-west-3.pooler.supabase.com:6543/postgres"
"""
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy.orm import sessionmaker  # noqa: E402
from app.database import (  # noqa: E402
    Base,
    SessionLocal,
    build_engine_for_url,
    mask_database_url,
    normalize_database_url,
)
from app.models import (  # noqa: E402
    AuditLog,
    Diploma,
    DiplomaTemplate,
    QRCodeScan,
    Speciality,
    Student,
    User,
)

MIGRATION_ORDER = (
    User,
    Speciality,
    DiplomaTemplate,
    Student,
    Diploma,
    QRCodeScan,
    AuditLog,
)


def migrate(target_raw_url: str) -> dict[str, int]:
    target_url = normalize_database_url(target_raw_url)
    print(f"Connexion à la base cible : {mask_database_url(target_url)}")

    target_engine = build_engine_for_url(target_url)
    source_db = SessionLocal()
    TargetSession = sessionmaker(autocommit=False, autoflush=False, bind=target_engine)
    target_db = TargetSession()

    counts: dict[str, int] = {}
    try:
        print("Création / vérification du schéma sur Supabase…")
        Base.metadata.create_all(bind=target_engine)

        for model in MIGRATION_ORDER:
            table_name = model.__tablename__
            rows = source_db.query(model).all()
            cols = [col.name for col in model.__table__.columns]
            for obj in rows:
                data = {col: getattr(obj, col) for col in cols}
                target_db.merge(model(**data))
            target_db.commit()
            counts[table_name] = len(rows)
            print(f"  ✔ {table_name} : {len(rows)} enregistrement(s) migré(s)")

        print(f"\nMigration terminée avec succès ({sum(counts.values())} enregistrements au total).")
        return counts
    except Exception:
        target_db.rollback()
        raise
    finally:
        source_db.close()
        target_db.close()
        target_engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print('Usage : py -3 backend/scripts/migrate_to_supabase.py "<SUPABASE_DB_URL>"')
        sys.exit(1)
    migrate(sys.argv[1])
