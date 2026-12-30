"""
FastAPI main application — IST Diploma Management System
"""
import os
import re
import json
import io
import base64
import sqlite3
import tempfile
import unicodedata
import uuid
import shutil
import zipfile
import html
import time
from collections import Counter
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List
from urllib.parse import quote

from fastapi import (
    FastAPI, Depends, HTTPException, status,
    UploadFile, File, Request, Body
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from sqlalchemy import inspect, text, extract, func
from sqlalchemy.orm import Session, sessionmaker
import sys

# Ensure backend directory is in sys.path
backend_dir = str(Path(__file__).resolve().parent.parent)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.database import (
    Base,
    engine,
    get_db,
    DATABASE_URL,
    DATABASE_BACKEND,
    DB_ENV_OVERRIDE,
    normalize_database_url,
    build_engine_for_url,
    mask_database_url,
    detect_database_backend,
    supabase_config_path,
    load_saved_supabase_config,
)
from app import models, schemas
from app.models import (
    User, Student, Diploma, Speciality, DiplomaTemplate,
    QRCodeScan, AuditLog,
    UserRole, DiplomaStatus, Mention, DiplomaLevel
)
from app.security import verify_password, hash_password, create_access_token, decode_token
from app.services.qrcode_service import (
    generate_qrcode, build_qrcode_payload, encrypt_data, decrypt_data,
    VERIFY_BASE_URL,
)
from app.services.pdf_service import generate_diploma_pdf
from app.services.verification_pdf_service import generate_verification_pdf
from app.services.document_import import parse_documents

# ── App init ──────────────────────────────────────────────────────────────────
# ── Configuration production (domaine ist-ga.com) ──────────────────────────────────────────
_PUBLIC_DOCS = os.getenv("PUBLIC_DOCS", "true").strip().lower() in ("1", "true", "yes")
_DEFAULT_ORIGINS = (
    "https://ist-ga.com,https://www.ist-ga.com,"
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:8000,http://127.0.0.1:8000"
)
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",")
    if origin.strip()
]

app = FastAPI(
    title="IST Diploma Management API",
    description="API de gestion et distribution des diplômes universitaires — IST",
    version="1.0.0",
    docs_url="/docs" if _PUBLIC_DOCS else None,
    redoc_url="/redoc" if _PUBLIC_DOCS else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"^https://.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Paths ──────────────────────────────────────────────────────────────────────
# When frozen (PyInstaller), launcher.py sets MEDIA_DIR to a writable location
# (e.g., %APPDATA%/IST_Diplomes/media). In development, fall back to the
# standard path relative to this file.
# En mode EXE (PyInstaller), __file__ pointe dans l'archive interne : on utilise
# BACKEND_DIR fourni par launcher.py pour retrouver les assets (logo, drapeau).
BASE_DIR   = Path(os.environ.get("BACKEND_DIR") or Path(__file__).resolve().parent.parent)
_env_media = os.environ.get("MEDIA_DIR")
if _env_media:
    MEDIA_DIR = Path(_env_media)
elif os.environ.get("VERCEL"):
    MEDIA_DIR = Path(tempfile.gettempdir()) / "ist_media"
else:
    MEDIA_DIR = BASE_DIR / "media"
ASSETS_DIR = BASE_DIR / "assets"
for d in [MEDIA_DIR / "photos", MEDIA_DIR / "signatures",
          MEDIA_DIR / "qrcodes", MEDIA_DIR / "pdfs"]:
    d.mkdir(parents=True, exist_ok=True)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


# ── DB init ────────────────────────────────────────────────────────────────────
_DB_INITIALIZED = False


def _init_db_once():
    """Initialise les tables, colonnes et données par défaut (idempotent, sûr en serverless)."""
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    Base.metadata.create_all(bind=engine)
    _ensure_signature_columns()
    _ensure_diploma_columns()
    _seed_initial_data()
    _DB_INITIALIZED = True


@app.middleware("http")
async def _ensure_db_middleware(request: Request, call_next):
    if not _DB_INITIALIZED and request.url.path != "/api/v1/health":
        _init_db_once()
    return await call_next(request)


@app.on_event("startup")
async def startup():
    _init_db_once()


def _ensure_signature_columns():
    """Ajoute les colonnes récemment ajoutées aux bases SQLite existantes."""
    columns = {
        column["name"]
        for column in inspect(engine).get_columns("students")
    }
    with engine.begin() as connection:
        if "biometric_signature_path" not in columns:
            connection.execute(text(
                "ALTER TABLE students ADD COLUMN biometric_signature_path TEXT"
            ))
        if "physical_signature_path" not in columns:
            connection.execute(text(
                "ALTER TABLE students ADD COLUMN physical_signature_path TEXT"
            ))
        if "gender" not in columns:
            connection.execute(text(
                "ALTER TABLE students ADD COLUMN gender TEXT"
            ))


def _ensure_diploma_columns():
    """Ajoute les colonnes récemment ajoutées aux diplômes existants."""
    columns = {
        column["name"]
        for column in inspect(engine).get_columns("diplomas")
    }
    with engine.begin() as connection:
        if "option_name" not in columns:
            connection.execute(text(
                "ALTER TABLE diplomas ADD COLUMN option_name TEXT"
            ))
        if "filiere" not in columns:
            connection.execute(text(
                "ALTER TABLE diplomas ADD COLUMN filiere VARCHAR(200)"
            ))
        connection.execute(text(
            "UPDATE diplomas SET filiere = CASE "
            "WHEN EXISTS ("
            "SELECT 1 FROM specialities "
            "WHERE specialities.id = diplomas.speciality_id "
            "AND lower(coalesce(specialities.department, '')) LIKE '%management%'"
            ") THEN 'Management' ELSE 'Informatique' END "
            "WHERE filiere IS NULL OR filiere = ''"
        ))


def _sqlite_database_path() -> Path:
    if not DATABASE_URL.startswith("sqlite:///"):
        raise RuntimeError("La sauvegarde BDD prend uniquement en charge SQLite")
    raw_path = DATABASE_URL.removeprefix("sqlite:///")
    if os.name == "nt" and raw_path.startswith("/"):
        raw_path = raw_path[1:]
    return Path(raw_path)


def _database_backup_bytes() -> bytes:
    source = sqlite3.connect(str(_sqlite_database_path()))
    destination = sqlite3.connect(":memory:")
    try:
        source.backup(destination)
        return destination.serialize()
    finally:
        destination.close()
        source.close()


def _json_backup_bytes() -> bytes:
    """Exporte toutes les tables via SQLAlchemy (compatible SQLite et PostgreSQL/Neon)."""
    inspector = inspect(engine)
    tables = sorted(
        name for name in inspector.get_table_names()
        if not name.startswith("sqlite_")
    )
    export = {"exported_at": datetime.utcnow().isoformat(), "tables": {}}
    with engine.connect() as connection:
        for table in tables:
            result = connection.execute(text(f'SELECT * FROM "{table}"'))
            export["tables"][table] = [dict(row._mapping) for row in result.fetchall()]
    return json.dumps(
        export,
        ensure_ascii=False,
        indent=2,
        default=str,
    ).encode("utf-8")


def _excel_backup_bytes() -> bytes:
    """Exporte toutes les tables en Excel via SQLAlchemy (compatible SQLite et PostgreSQL/Neon)."""
    from openpyxl import Workbook

    inspector = inspect(engine)
    tables = sorted(
        name for name in inspector.get_table_names()
        if not name.startswith("sqlite_")
    )
    workbook = Workbook()
    workbook.remove(workbook.active)
    with engine.connect() as connection:
        for table in tables:
            result = connection.execute(text(f'SELECT * FROM "{table}"'))
            columns = list(result.keys())
            rows = result.fetchall()
            sheet = workbook.create_sheet(title=table[:31])
            sheet.append(columns)
            for row in rows:
                sheet.append([
                    val.isoformat() if isinstance(val, (datetime, date)) else val
                    for val in row
                ])
            for column_index, column_name in enumerate(columns, start=1):
                sheet.column_dimensions[
                    sheet.cell(1, column_index).column_letter
                ].width = min(max(len(column_name) + 2, 12), 35)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _seed_initial_data():
    db: Session = next(get_db())
    try:
        # Super admin
        if not db.query(User).filter(User.email == "admin@ist.edu").first():
            db.add(User(
                id=str(uuid.uuid4()),
                email="admin@ist.edu",
                password_hash=hash_password("Admin@IST2026"),
                first_name="Super",
                last_name="Administrateur",
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            ))

        # Default specialities
        specs = [
            ("INFO", "Génie Informatique", "Sciences et Technologies"),
            ("ELEC", "Génie Électrique",   "Sciences et Technologies"),
            ("MECA", "Génie Mécanique",    "Sciences et Technologies"),
            ("CIVI", "Génie Civil",        "Sciences et Technologies"),
            ("MATH", "Mathématiques",      "Sciences Fondamentales"),
            ("PHYS", "Physique",           "Sciences Fondamentales"),
            ("CHIM", "Chimie",             "Sciences Fondamentales"),
            ("ECO",  "Sciences Économiques","Sciences Sociales"),
            ("MGE", "Management des Entreprises", "Management"),
            ("GFC", "Gestion Financière et Comptable", "Management"),
            ("MKT", "Marketing et Communication", "Management"),
            ("GRH", "Gestion des Ressources Humaines", "Management"),
            ("MPR", "Management de Projets", "Management"),
        ]
        for code, name, dept in specs:
            if not db.query(Speciality).filter(Speciality.code == code).first():
                db.add(Speciality(id=str(uuid.uuid4()), code=code, name=name, department=dept))

        # Default templates
        legal_text = (
            "1. Vu la loi n° 16/66 du 9 août 1966 portant organisation générale "
            "de l'Enseignement en République Gabonaise.\n"
            "2. Vu la loi n° 21/2000 du 10 janvier 2001 déterminant les principes "
            "fondamentaux de l'Enseignement Supérieur en République Gabonaise.\n"
            "3. Vu le décret n° 00168/PR/MESRS du 12 février 1988 portant "
            "attribution et organisation du Ministère de l'Enseignement Supérieur "
            "et de la Recherche Scientifique, ensemble des textes modificatifs "
            "subséquents.\n"
            "4. Vu le décret n° 0340/PR/MENESTFPCJS du 28 février 2013 portant "
            "application du système Licence-Master-Doctorat dans les universités "
            "et les établissements d'enseignement supérieur en République Gabonaise."
        )
        legacy_master_legal_text = (
            "Loi n° 16/66 du 9 août 1966 portant organisation générale de "
            "l'Enseignement en République Gabonaise. "
            "Loi n° 21/2000 du 10 janvier 2001 déterminant les principes "
            "fondamentaux de l'Enseignement Supérieur en République Gabonaise. "
            "Décret n° 00168/PR/MESRS du 12 février 1988 portant attribution "
            "et organisation du Ministère de l'Enseignement Supérieur et de la "
            "Recherche Scientifique, ensemble des textes modificatifs subséquents. "
            "Décret n° 0340/PR/MENESTFPCJS du 28 février 2013 portant application "
            "du système Licence-Master-Doctorat dans les universités et les "
            "établissements d'enseignement supérieur en République Gabonaise."
        )
        base_template_config = {
            "jury_text": "Vu le procès-verbal de validation des résultats du",
            "legal_text": legal_text,
            "body_text": "Atteste que",
            "issue_place": "Libreville",
            "qr_label": "Scannez pour vérifier",
            "footer_text": "En foi de quoi, le présent diplôme lui est établi "
                           "pour servir et valoir ce que de droit.",
        }
        template_configs = {
            level: dict(base_template_config, title=title)
            for level, title in {
                "LICENCE": "DIPLÔME DE LICENCE",
                "MASTER": "DIPLÔME DE MASTER PROFESSIONNEL",
                "DOCTORAT": "DIPLÔME DE DOCTORAT",
                "DUT": "DIPLÔME UNIVERSITAIRE DE TECHNOLOGIE",
                "BTS": "BREVET DE TECHNICIEN SUPÉRIEUR",
                "INGENIEUR": "DIPLÔME D'INGÉNIEUR",
                "MANAGEMENT": "DIPLÔME DE MANAGEMENT",
            }.items()
        }
        template_configs["MASTER"]["legal_text"] = legal_text
        for config in template_configs.values():
            config.update({
                "director_title": "Le Directeur Général de l'IST",
                "director_name": "Pr. Jean Paul MAMBOUNDOU",
                "minister_title": "Le Ministre de l'Enseignement Supérieur",
                "minister_subtitle": "et de la Recherche Scientifique",
                "minister_name": "Pr. Charles Edgar MOMBO",
            })
        templates = [
            ("Licence", DiplomaLevel.LICENCE,
             "DIPLÔME NATIONAL DE LICENCE EN SCIENCES ET TECHNOLOGIES"),
            ("Master Professionnel",  DiplomaLevel.MASTER,
             "DIPLÔME NATIONAL DE MASTER PROFESSIONNEL"),
            ("Doctorat",DiplomaLevel.DOCTORAT,
             "DIPLÔME NATIONAL DE DOCTORAT"),
            ("DUT",     DiplomaLevel.DUT,
             "DIPLÔME UNIVERSITAIRE DE TECHNOLOGIE"),
            ("BTS",     DiplomaLevel.BTS,
             "BREVET DE TECHNICIEN SUPÉRIEUR"),
            ("Ingénieur",DiplomaLevel.INGENIEUR,
             "DIPLÔME D'INGÉNIEUR D'ÉTAT"),
            ("Management",DiplomaLevel.MANAGEMENT,
             "DIPLÔME DE MANAGEMENT"),
        ]
        for name, level, title in templates:
            template = db.query(DiplomaTemplate).filter(
                DiplomaTemplate.level == level
            ).first()
            if not template:
                db.add(DiplomaTemplate(
                    id=str(uuid.uuid4()), name=name,
                    level=level, full_title=title,
                    layout_config=json.dumps(
                        template_configs.get(level.value, {}),
                        ensure_ascii=False,
                    ),
                    is_active=True,
                ))
            else:
                defaults = template_configs.get(level.value, {})
                try:
                    current_config = json.loads(template.layout_config or "{}")
                    if not isinstance(current_config, dict):
                        current_config = {}
                except (TypeError, ValueError):
                    current_config = {}
                merged_config = dict(defaults)
                merged_config.update(current_config)
                # Réparer les textes corrompus contenant des "?" issus d'un ancien encodage
                for key, default_val in defaults.items():
                    current_val = current_config.get(key)
                    if isinstance(current_val, str) and ("?" in current_val or "\ufffd" in current_val):
                        merged_config[key] = default_val
                if current_config.get("jury_text") in (
                    None,
                    "",
                    "Vu les textes en vigueur et les délibérations du jury",
                ):
                    merged_config["jury_text"] = (
                        "Vu le procès-verbal de validation des résultats du"
                    )
                if current_config.get("body_text") in (
                    None,
                    "",
                    "Pour avoir satisfait à toutes les exigences et épreuves requises "
                    "pour l'obtention du présent diplôme",
                ):
                    merged_config["body_text"] = "Atteste que"
                if current_config.get("footer_text") in (
                    None,
                    "",
                    "Ce document est un diplôme officiel délivré par l'Institut "
                    "Supérieur des Technologies (IST)",
                ):
                    merged_config["footer_text"] = (
                        "En foi de quoi, le présent diplôme lui est établi "
                        "pour servir et valoir ce que de droit."
                    )
                if level == DiplomaLevel.MASTER:
                    if current_config.get("title") in (
                        None,
                        "",
                        "DIPLÔME DE MASTER",
                    ):
                        merged_config["title"] = "DIPLÔME DE MASTER PROFESSIONNEL"
                current_legal_text = merged_config.get("legal_text", "")
                if (
                    not current_legal_text
                    or "..." in current_legal_text
                    or "?" in current_legal_text
                    or current_legal_text == legacy_master_legal_text
                ):
                    merged_config["legal_text"] = legal_text
                for name_key in ("director_name", "minister_name"):
                    name = str(merged_config.get(name_key) or "").strip()
                    if name and not name.lower().startswith("pr."):
                        merged_config[name_key] = f"Pr. {name}"
                template.layout_config = json.dumps(
                    merged_config,
                    ensure_ascii=False,
                )
                if level == DiplomaLevel.MASTER:
                    if template.name == "Master":
                        template.name = "Master Professionnel"
                    if template.full_title == (
                        "DIPLÔME NATIONAL DE MASTER EN SCIENCES ET TECHNOLOGIES"
                    ):
                        template.full_title = (
                            "DIPLÔME NATIONAL DE MASTER PROFESSIONNEL"
                        )

        db.commit()
    except Exception as e:
        db.rollback()
        print(f"Seed warning: {e}")
    finally:
        db.close()


# ── Auth helpers ───────────────────────────────────────────────────────────────
def _get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Non authentifié")
    token = auth.split(" ", 1)[1]
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
    except Exception:
        raise HTTPException(status_code=401, detail="Token invalide")
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable")
    return user


def _require_role(*roles: UserRole):
    def checker(current_user: User = Depends(_get_current_user)):
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé")
        return current_user
    return checker


@app.post("/api/v1/backups/{export_format}", tags=["Sauvegardes"])
def create_backup(
    export_format: str,
    body: schemas.BackupRequest,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN)),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe incorrect. Sauvegarde refusée.",
        )

    export_format = export_format.lower()
    exporters = {
        "excel": (
            _excel_backup_bytes,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "IST_Diplomes_sauvegarde.xlsx",
        ),
        "json": (
            _json_backup_bytes,
            "application/json",
            "IST_Diplomes_sauvegarde.json",
        ),
        "db": (
            _database_backup_bytes,
            "application/x-sqlite3",
            "IST_Diplomes_sauvegarde.db",
        ),
    }
    if export_format not in exporters:
        raise HTTPException(400, "Format de sauvegarde invalide")

    exporter, media_type, filename = exporters[export_format]
    try:
        content = exporter()
    except Exception as exc:
        raise HTTPException(
            500,
            f"Impossible de créer la sauvegarde: {str(exc)}",
        )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


# ── Serial number generators ───────────────────────────────────────────────────
def _gen_matricule(db: Session, speciality_code: str) -> str:
    year = datetime.now().year
    prefix = f"IST-{year}-{speciality_code}"
    existing = db.query(Student.matricule).filter(Student.matricule.like(f"{prefix}-%")).all()
    max_num = 0
    for (m,) in existing:
        try:
            num = int(m.split("-")[-1])
            if num > max_num:
                max_num = num
        except (ValueError, IndexError):
            continue
    candidate_num = max_num + 1
    while db.query(Student.id).filter(Student.matricule == f"{prefix}-{candidate_num:05d}").first() is not None:
        candidate_num += 1
    return f"{prefix}-{candidate_num:05d}"


def _gen_diploma_serial(db: Session) -> str:
    year = datetime.now().year
    prefix = f"DIP-IST-{year}"
    existing = db.query(Diploma.serial_number).filter(Diploma.serial_number.like(f"{prefix}-%")).all()
    max_num = 0
    for (s,) in existing:
        try:
            num = int(s.split("-")[-1])
            if num > max_num:
                max_num = num
        except (ValueError, IndexError):
            continue
    candidate_num = max_num + 1
    while db.query(Diploma.id).filter(Diploma.serial_number == f"{prefix}-{candidate_num:05d}").first() is not None:
        candidate_num += 1
    return f"{prefix}-{candidate_num:05d}"


def _remove_file_if_exists(path: Optional[str]) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _filiere_for_speciality(spec: Optional[Speciality]) -> str:
    if not spec:
        return "Informatique"
    dept = (spec.department or "").lower()
    code = (spec.code or "").upper()
    return (
        "Management"
        if "management" in dept or code in {"MGE", "GFC", "MKT", "GRH", "MPR"}
        else "Informatique"
    )


def _diploma_to_out(diploma: Diploma) -> dict:
    out = schemas.DiplomaOut.model_validate(diploma).model_dump()
    if diploma.student:
        out["student_name"] = f"{diploma.student.last_name.upper()} {diploma.student.first_name}"
    if diploma.speciality:
        out["speciality_name"] = diploma.speciality.name
    if diploma.template:
        out["template_name"] = diploma.template.name
        out["template_level"] = (
            diploma.template.level.value
            if hasattr(diploma.template.level, "value")
            else str(diploma.template.level)
        )
    return out


def _safe_filename(value: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^A-Za-z0-9\-_]+", "_", text).strip("_")
    return (text[:max_len].strip("_") or "diplome")


def _qr_uses_current_domain(diploma: Diploma) -> bool:
    """Vrai si le QR code enregistré pointe déjà vers le domaine public actuel (ex: https://ist-ga.com)."""
    if not diploma.qrcode_data_encrypted:
        return False
    try:
        payload = decrypt_data(diploma.qrcode_data_encrypted)
    except Exception:
        return False
    return isinstance(payload, dict) and str(payload.get("verify_url") or "").startswith(VERIFY_BASE_URL)


def _generate_diploma_artifacts(diploma: Diploma, db: Session) -> tuple[str, str]:
    """Génère le QR code et le PDF pour un diplôme donné et met à jour l'enregistrement."""
    student = diploma.student
    spec = diploma.speciality
    template = diploma.template
    if not student or not template:
        raise HTTPException(
            400,
            f"Données incomplètes pour le diplôme {diploma.serial_number} (étudiant ou modèle manquant).",
        )

    qr_payload = build_qrcode_payload(student, diploma, spec, template)
    encrypted = encrypt_data(qr_payload)
    qr_path = str(MEDIA_DIR / "qrcodes" / f"{diploma.id}_qr.png")
    generate_qrcode(qr_payload, qr_path, token=encrypted)

    pdf_path = str(MEDIA_DIR / "pdfs" / f"{diploma.serial_number}.pdf")
    generate_diploma_pdf(
        student, diploma, spec, template,
        qrcode_path=qr_path,
        output_path=pdf_path,
        assets_dir=str(ASSETS_DIR),
    )

    diploma.qrcode_path = qr_path
    diploma.qrcode_data_encrypted = encrypted
    diploma.pdf_path = pdf_path
    if diploma.status == DiplomaStatus.BROUILLON:
        diploma.status = DiplomaStatus.VALIDE
    db.flush()
    return pdf_path, qr_path


def _normalize_key(value: Optional[str]) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text).strip().lower()
    return text


def _resolve_diploma_level(raw_type: Optional[str]) -> Optional[DiplomaLevel]:
    norm = _normalize_key(raw_type)
    if not norm:
        return None
    direct = {
        "dut": DiplomaLevel.DUT,
        "diplome universitaire de technologie": DiplomaLevel.DUT,
        "diplome universitaire technologie": DiplomaLevel.DUT,
        "licence": DiplomaLevel.LICENCE,
        "licence pro": DiplomaLevel.LICENCE,
        "licence professionnelle": DiplomaLevel.LICENCE,
        "diplome de licence": DiplomaLevel.LICENCE,
        "diplome national de licence": DiplomaLevel.LICENCE,
        "bachelor": DiplomaLevel.LICENCE,
        "bac 3": DiplomaLevel.LICENCE,
        "l3": DiplomaLevel.LICENCE,
        "master": DiplomaLevel.MASTER,
        "master pro": DiplomaLevel.MASTER,
        "master professionnel": DiplomaLevel.MASTER,
        "diplome de master": DiplomaLevel.MASTER,
        "diplome national de master": DiplomaLevel.MASTER,
        "diplome de master professionnel": DiplomaLevel.MASTER,
        "bac 5": DiplomaLevel.MASTER,
        "m2": DiplomaLevel.MASTER,
        "doctorat": DiplomaLevel.DOCTORAT,
        "diplome de doctorat": DiplomaLevel.DOCTORAT,
        "diplome national de doctorat": DiplomaLevel.DOCTORAT,
        "phd": DiplomaLevel.DOCTORAT,
        "these": DiplomaLevel.DOCTORAT,
        "bts": DiplomaLevel.BTS,
        "brevet de technicien superieur": DiplomaLevel.BTS,
        "bac 2": DiplomaLevel.BTS,
        "ingenieur": DiplomaLevel.INGENIEUR,
        "diplome d ingenieur": DiplomaLevel.INGENIEUR,
        "diplome ingenieur": DiplomaLevel.INGENIEUR,
        "ingenieur d etat": DiplomaLevel.INGENIEUR,
        "management": DiplomaLevel.MANAGEMENT,
        "diplome de management": DiplomaLevel.MANAGEMENT,
        "mba": DiplomaLevel.MANAGEMENT,
    }
    if norm in direct:
        return direct[norm]
    if "doctorat" in norm or "phd" in norm:
        return DiplomaLevel.DOCTORAT
    if "ingenieur" in norm:
        return DiplomaLevel.INGENIEUR
    if "management" in norm or "mba" in norm:
        return DiplomaLevel.MANAGEMENT
    if "master" in norm:
        return DiplomaLevel.MASTER
    if "licence" in norm or "bachelor" in norm:
        return DiplomaLevel.LICENCE
    if "dut" in norm or "universitaire de technologie" in norm:
        return DiplomaLevel.DUT
    if "bts" in norm or "technicien superieur" in norm:
        return DiplomaLevel.BTS
    return None


def _normalize_mention_value(raw_mention: Optional[str]) -> Mention:
    norm = _normalize_key(raw_mention)
    mapping = {
        "passable": Mention.PASSABLE,
        "p": Mention.PASSABLE,
        "assez bien": Mention.ASSEZ_BIEN,
        "ab": Mention.ASSEZ_BIEN,
        "bien": Mention.BIEN,
        "b": Mention.BIEN,
        "tres bien": Mention.TRES_BIEN,
        "tb": Mention.TRES_BIEN,
        "felicitations": Mention.FELICITATIONS,
        "felicitations du jury": Mention.FELICITATIONS,
        "f": Mention.FELICITATIONS,
    }
    return mapping.get(norm, Mention.PASSABLE)


def _normalize_gender_value(raw_gender: Optional[str]) -> Optional[str]:
    norm = _normalize_key(raw_gender)
    if norm in {"m", "h", "homme", "masculin", "male", "garcon", "mr", "m."}:
        return "Masculin"
    if norm in {"f", "femme", "feminin", "female", "fille", "mme", "mlle"}:
        return "Féminin"
    raw = str(raw_gender or "").strip()
    return raw or None


def _clean_matricule(value: Optional[str]) -> str:
    s = unicodedata.normalize("NFKC", str(value or "")).strip().upper()
    s = re.sub(r"\s*([/\-])\s*", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _matricule_relaxed_key(value: Optional[str]) -> str:
    cleaned = _clean_matricule(value)
    if not cleaned:
        return ""
    slash_norm = cleaned.replace("-", "/")
    m = re.match(r"^0*(\d+)/(\d{2,4})$", slash_norm)
    if m:
        return f"{int(m.group(1))}/{m.group(2)}"
    return cleaned


def _matricule_matches(supplied: Optional[str], expected: Optional[str]) -> bool:
    sup_clean = _clean_matricule(supplied)
    exp_clean = _clean_matricule(expected)
    if not sup_clean or not exp_clean:
        return False
    candidates = [exp_clean]
    if re.search(r"-\d+$", exp_clean):
        exp_base = re.sub(r"-\d+$", "", exp_clean)
        if exp_base:
            candidates.append(exp_base)
    sup_relaxed = _matricule_relaxed_key(sup_clean)
    for cand in candidates:
        if sup_clean == cand:
            return True
        cand_relaxed = _matricule_relaxed_key(cand)
        if sup_relaxed and cand_relaxed and sup_relaxed == cand_relaxed:
            return True
    return False


# ══════════════════════════════════════════════════════════════════════════════
#  AUTH ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/auth/login", response_model=schemas.TokenResponse, tags=["Auth"])
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email, User.is_active == True).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Identifiants incorrects")
    user.last_login = datetime.utcnow()
    db.commit()
    token = create_access_token({"sub": user.id, "role": user.role.value})
    return schemas.TokenResponse(
        access_token=token,
        user_id=user.id,
        role=user.role.value,
        full_name=f"{user.first_name} {user.last_name}",
    )


@app.get("/api/v1/auth/me", response_model=schemas.UserOut, tags=["Auth"])
def me(current_user: User = Depends(_get_current_user)):
    return current_user


@app.put("/api/v1/auth/me", response_model=schemas.UserOut, tags=["Auth"])
def update_my_profile(
    body: schemas.UserProfileUpdate,
    current_user: User = Depends(_get_current_user),
    db: Session = Depends(get_db),
):
    if body.email and body.email.strip().lower() != current_user.email.lower():
        new_email = body.email.strip().lower()
        existing = db.query(User).filter(User.email == new_email).first()
        if existing and existing.id != current_user.id:
            raise HTTPException(400, "Cette adresse email est déjà utilisée par un autre compte.")
        current_user.email = new_email

    if body.first_name and body.first_name.strip():
        current_user.first_name = body.first_name.strip()

    if body.last_name and body.last_name.strip():
        current_user.last_name = body.last_name.strip()

    if body.new_password and body.new_password.strip():
        if not body.current_password or not verify_password(body.current_password, current_user.password_hash):
            raise HTTPException(401, "Mot de passe actuel incorrect. Veuillez le fournir pour modifier votre mot de passe.")
        current_user.password_hash = hash_password(body.new_password.strip())

    db.commit()
    db.refresh(current_user)
    return current_user



# ══════════════════════════════════════════════════════════════════════════════
#  USERS ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/users", response_model=List[schemas.UserOut], tags=["Users"])
def list_users(
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return db.query(User).all()


@app.post("/api/v1/users", response_model=schemas.UserOut, status_code=201, tags=["Users"])
def create_user(
    body: schemas.UserCreate,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower()
    if not email:
        raise HTTPException(400, "L'adresse email est obligatoire")
    if not body.password or len(body.password.strip()) < 6:
        raise HTTPException(400, "Le mot de passe doit contenir au moins 6 caractères")
    if not body.first_name.strip() or not body.last_name.strip():
        raise HTTPException(400, "Le nom et le prénom sont obligatoires")
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(400, "Email déjà utilisé")
    user = User(
        id=str(uuid.uuid4()),
        email=email,
        password_hash=hash_password(body.password),
        first_name=body.first_name.strip(),
        last_name=body.last_name.strip(),
        role=body.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.put("/api/v1/users/{user_id}", response_model=schemas.UserOut, tags=["Users"])
def update_user(
    user_id: str,
    body: schemas.UserUpdate,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")

    if current_user.role != UserRole.SUPER_ADMIN:
        if user.role == UserRole.SUPER_ADMIN or body.role == UserRole.SUPER_ADMIN:
            raise HTTPException(403, "Seul un Super Administrateur peut modifier ou attribuer le rôle SUPER_ADMIN")

    if user.id == current_user.id and body.is_active is False:
        raise HTTPException(400, "Vous ne pouvez pas désactiver votre propre compte.")

    if body.first_name is not None and body.first_name.strip():
        user.first_name = body.first_name.strip()
    if body.last_name is not None and body.last_name.strip():
        user.last_name = body.last_name.strip()
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None and body.password.strip():
        if len(body.password.strip()) < 6:
            raise HTTPException(400, "Le mot de passe doit contenir au moins 6 caractères")
        user.password_hash = hash_password(body.password.strip())

    db.commit()
    db.refresh(user)
    return user


# ══════════════════════════════════════════════════════════════════════════════
#  SPECIALITIES ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/specialities", response_model=List[schemas.SpecialityOut], tags=["Specialities"])
def list_specialities(db: Session = Depends(get_db)):
    return db.query(Speciality).filter(Speciality.is_active == True).all()


@app.post("/api/v1/specialities", response_model=schemas.SpecialityOut, status_code=201, tags=["Specialities"])
def create_speciality(
    body: schemas.SpecialityCreate,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    code = body.code.strip().upper()
    name = body.name.strip()
    if not code or not name:
        raise HTTPException(400, "Le code et le nom de la filière sont obligatoires")

    existing = db.query(Speciality).filter(Speciality.code == code).first()
    if existing:
        if not existing.is_active:
            existing.is_active = True
            existing.name = name
            if body.department: existing.department = body.department.strip()
            db.commit()
            db.refresh(existing)
            return existing
        raise HTTPException(400, f"Le code de filière '{code}' est déjà utilisé")

    spec = Speciality(
        id=str(uuid.uuid4()),
        code=code,
        name=name,
        department=body.department.strip() if body.department else None,
        is_active=True,
    )
    db.add(spec)
    db.commit()
    db.refresh(spec)
    return spec


@app.put("/api/v1/specialities/{speciality_id}", response_model=schemas.SpecialityOut, tags=["Specialities"])
def update_speciality(
    speciality_id: str,
    body: schemas.SpecialityUpdate,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    spec = db.query(Speciality).filter(Speciality.id == speciality_id).first()
    if not spec:
        raise HTTPException(404, "Filière introuvable")

    values = body.model_dump(exclude_none=True)
    if "code" in values:
        values["code"] = values["code"].strip().upper()
        if not values["code"]:
            raise HTTPException(400, "Le code de filière est obligatoire")
        duplicate = db.query(Speciality).filter(
            Speciality.code == values["code"],
            Speciality.id != speciality_id,
        ).first()
        if duplicate:
            raise HTTPException(400, f"Le code de filière '{values['code']}' est déjà utilisé")

    if "name" in values:
        values["name"] = values["name"].strip()
        if not values["name"]:
            raise HTTPException(400, "Le nom de filière est obligatoire")

    if "department" in values:
        values["department"] = values["department"].strip() or None

    for field, value in values.items():
        setattr(spec, field, value)
    db.commit()
    db.refresh(spec)
    return spec


@app.delete("/api/v1/specialities/{speciality_id}", tags=["Specialities"])
def delete_speciality(
    speciality_id: str,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    spec = db.query(Speciality).filter(Speciality.id == speciality_id).first()
    if not spec:
        raise HTTPException(404, "Filière introuvable")

    linked_students = db.query(Student).filter(Student.speciality_id == speciality_id).count()
    linked_diplomas = db.query(Diploma).filter(Diploma.speciality_id == speciality_id).count()

    if linked_students > 0 or linked_diplomas > 0:
        spec.is_active = False
        db.commit()
        return {"message": f"Filière désactivée avec succès ({linked_students} étudiant(s) et {linked_diplomas} diplôme(s) associés)"}
    else:
        db.delete(spec)
        db.commit()
        return {"message": "Filière supprimée avec succès"}



# ══════════════════════════════════════════════════════════════════════════════
#  TEMPLATES ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/templates", response_model=List[schemas.TemplateOut], tags=["Templates"])
def list_templates(db: Session = Depends(get_db)):
    return db.query(DiplomaTemplate).filter(DiplomaTemplate.is_active == True).all()


@app.get("/api/v1/templates/signatories", tags=["Templates"])
def get_signatories(
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    """Retourne les signataires officiels (Directeur Général & Ministre) actuels."""
    defaults = {
        "director_title": "Le Directeur Général de l'IST",
        "director_name": "Pr. Jean Paul MAMBOUNDOU",
        "minister_title": "Le Ministre de l'Enseignement Supérieur",
        "minister_subtitle": "et de la Recherche Scientifique",
        "minister_name": "Pr. Charles Edgar MOMBO",
    }
    template = db.query(DiplomaTemplate).filter(DiplomaTemplate.is_active == True).first()
    if template and template.layout_config:
        try:
            cfg = json.loads(template.layout_config)
            if isinstance(cfg, dict):
                for k in defaults:
                    val = str(cfg.get(k) or "").strip()
                    if val:
                        defaults[k] = val
        except (TypeError, ValueError):
            pass
    return defaults


@app.put("/api/v1/templates/signatories", tags=["Templates"])
def update_signatories(
    body: schemas.SignatoriesUpdate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE
    )),
    db: Session = Depends(get_db),
):
    """Met à jour le nom et le titre du Directeur Général et du Ministre sur tous les modèles de diplômes."""
    director_name = body.director_name.strip()
    minister_name = body.minister_name.strip()
    if not director_name or not minister_name:
        raise HTTPException(
            400,
            "Les noms du Directeur Général et du Ministre sont obligatoires.",
        )

    updates = {
        "director_name": director_name,
        "minister_name": minister_name,
    }
    if body.director_title is not None and body.director_title.strip():
        updates["director_title"] = body.director_title.strip()
    if body.minister_title is not None and body.minister_title.strip():
        updates["minister_title"] = body.minister_title.strip()
    if body.minister_subtitle is not None:
        updates["minister_subtitle"] = body.minister_subtitle.strip()

    templates = db.query(DiplomaTemplate).filter(DiplomaTemplate.is_active == True).all()
    for tpl in templates:
        try:
            cfg = json.loads(tpl.layout_config or "{}")
            if not isinstance(cfg, dict):
                cfg = {}
        except (TypeError, ValueError):
            cfg = {}
        cfg.update(updates)
        tpl.layout_config = json.dumps(cfg, ensure_ascii=False)

    db.add(AuditLog(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        action="UPDATE_SIGNATORIES",
        table_name="diploma_templates",
        record_id=None,
        new_values=json.dumps(updates, ensure_ascii=False),
    ))
    db.commit()

    return {
        "message": f"Signataires mis à jour sur {len(templates)} modèle(s) de diplôme.",
        "updated_templates_count": len(templates),
        **updates,
    }


@app.put("/api/v1/templates/{template_id}", response_model=schemas.TemplateOut, tags=["Templates"])
def update_template(
    template_id: str,
    body: schemas.TemplateUpdate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE
    )),
    db: Session = Depends(get_db),
):
    template = db.query(DiplomaTemplate).filter(DiplomaTemplate.id == template_id).first()
    if not template:
        raise HTTPException(404, "Modèle de diplôme introuvable")

    values = body.model_dump(exclude_none=True)
    if "name" in values:
        values["name"] = values["name"].strip()
        if not values["name"]:
            raise HTTPException(400, "Le nom du modèle est obligatoire")
    if "full_title" in values:
        values["full_title"] = values["full_title"].strip()
        if not values["full_title"]:
            raise HTTPException(400, "Le titre du diplôme est obligatoire")
    if "layout_config" in values:
        values["layout_config"] = json.dumps(
            values["layout_config"], ensure_ascii=False
        )

    for field, value in values.items():
        setattr(template, field, value)
    db.commit()
    db.refresh(template)
    return template


# ══════════════════════════════════════════════════════════════════════════════
#  STUDENTS ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/students", response_model=List[schemas.StudentOut], tags=["Students"])
def list_students(
    q: Optional[str] = None,
    speciality_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    query = db.query(Student)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (Student.last_name.ilike(like)) |
            (Student.first_name.ilike(like)) |
            (Student.matricule.ilike(like))
        )
    if speciality_id:
        query = query.filter(Student.speciality_id == speciality_id)
    return query.order_by(Student.created_at.desc()).offset(skip).limit(limit).all()


@app.get("/api/v1/students/{student_id}", response_model=schemas.StudentDetail, tags=["Students"])
def get_student(
    student_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    s = db.query(Student).filter(Student.id == student_id).first()
    if not s:
        raise HTTPException(404, "Étudiant introuvable")
    return s


@app.post("/api/v1/students", response_model=schemas.StudentOut, status_code=201, tags=["Students"])
def create_student(
    body: schemas.StudentCreate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    spec = db.query(Speciality).filter(Speciality.id == body.speciality_id).first()
    if not spec:
        raise HTTPException(400, "Spécialité introuvable")
    matricule = (body.matricule.strip() if body.matricule else "") or _gen_matricule(db, spec.code)
    if db.query(Student.id).filter(Student.matricule == matricule).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Un étudiant avec le matricule '{matricule}' existe déjà.",
        )
    student = Student(
        id=str(uuid.uuid4()),
        matricule=matricule,
        created_by=current_user.id,
        **body.model_dump(exclude={"matricule"}),
    )
    try:
        db.add(student)
        db.commit()
        db.refresh(student)
        return student
    except Exception as e:
        db.rollback()
        raise HTTPException(400, f"Erreur lors de l'enregistrement de l'étudiant: {str(e)}")


@app.put("/api/v1/students/{student_id}", response_model=schemas.StudentOut, tags=["Students"])
def update_student(
    student_id: str,
    body: schemas.StudentUpdate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(404, "Étudiant introuvable")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(student, field, value)
    student.updated_at = datetime.utcnow()
    try:
        db.commit()
        db.refresh(student)
        return student
    except Exception as e:
        db.rollback()
        raise HTTPException(400, f"Erreur lors de la modification de l'étudiant: {str(e)}")


@app.delete("/api/v1/students/{student_id}", tags=["Students"])
def delete_student(
    student_id: str,
    body: schemas.DiplomaDeleteRequest = Body(...),
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe incorrect. Suppression refusée."
        )

    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(404, "Étudiant introuvable")

    # Clean up student photo and signature files
    if student.photo_path and os.path.exists(student.photo_path):
        try: os.remove(student.photo_path)
        except Exception: pass
    if student.signature_path and os.path.exists(student.signature_path):
        try: os.remove(student.signature_path)
        except Exception: pass
    for signature_path in (
        student.biometric_signature_path,
        student.physical_signature_path,
    ):
        if signature_path and os.path.exists(signature_path):
            try:
                os.remove(signature_path)
            except Exception:
                pass

    # Clean up associated diplomas, their files, and scans
    diplomas = db.query(Diploma).filter(Diploma.student_id == student_id).all()
    for d in diplomas:
        if d.pdf_path and os.path.exists(d.pdf_path):
            try: os.remove(d.pdf_path)
            except Exception: pass
        if d.qrcode_path and os.path.exists(d.qrcode_path):
            try: os.remove(d.qrcode_path)
            except Exception: pass
        db.query(QRCodeScan).filter(QRCodeScan.diploma_id == d.id).delete(synchronize_session=False)
        db.delete(d)

    db.delete(student)
    db.commit()
    return {"message": "Étudiant et diplômes associés supprimés avec succès"}



@app.post("/api/v1/students/{student_id}/photo", tags=["Students"])
async def upload_photo(
    student_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(_get_current_user),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(404, "Étudiant introuvable")
    ext = Path(file.filename).suffix.lower() if file.filename else ".jpg"
    filename = f"{student_id}_photo{ext}"
    save_path = MEDIA_DIR / "photos" / filename
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    student.photo_path = str(save_path)
    db.commit()
    return {"photo_url": f"/media/photos/{filename}"}


@app.post("/api/v1/students/{student_id}/signature", tags=["Students"])
async def upload_signature(
    student_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(_get_current_user),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(404, "Étudiant introuvable")
    filename = f"{student_id}_signature.png"
    save_path = MEDIA_DIR / "signatures" / filename
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    student.signature_path = str(save_path)
    student.physical_signature_path = str(save_path)
    db.commit()
    return {"signature_url": f"/media/signatures/{filename}"}


@app.post("/api/v1/students/{student_id}/biometric-signature", tags=["Students"])
async def upload_biometric_signature(
    student_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(404, "Étudiant introuvable")

    filename = f"{student_id}_biometric_signature.png"
    save_path = MEDIA_DIR / "signatures" / filename
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    student.biometric_signature_path = str(save_path)
    db.commit()
    return {"signature_url": f"/media/signatures/{filename}"}


# ══════════════════════════════════════════════════════════════════════════════
#  DIPLOMAS ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/diplomas", response_model=List[schemas.DiplomaOut], tags=["Diplômes"])
def list_diplomas(
    student_id: Optional[str] = None,
    status: Optional[str] = None,
    level: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    query = db.query(Diploma)
    if student_id:
        query = query.filter(Diploma.student_id == student_id)
    if status:
        query = query.filter(Diploma.status == status)
    if level:
        resolved_level = _resolve_diploma_level(level)
        if not resolved_level:
            raise HTTPException(400, f"Type de diplôme invalide : {level}")
        query = query.join(DiplomaTemplate, Diploma.template_id == DiplomaTemplate.id).filter(
            DiplomaTemplate.level == resolved_level
        )
    diplomas = query.order_by(Diploma.created_at.desc()).offset(skip).limit(limit).all()
    return [_diploma_to_out(d) for d in diplomas]


@app.post(
    "/api/v1/diplomas/history",
    response_model=List[schemas.DiplomaHistoryOut],
    tags=["Diplômes"],
)
def diploma_history(
    body: schemas.DiplomaHistoryRequest,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe incorrect. Consultation refusée.",
        )

    diplomas = db.query(Diploma).order_by(Diploma.created_at.desc()).all()
    history = []
    for diploma in diplomas:
        history.append({
            "id": diploma.id,
            "serial_number": diploma.serial_number,
            "student_name": (
                f"{diploma.student.last_name.upper()} "
                f"{diploma.student.first_name}"
                if diploma.student else "Étudiant inconnu"
            ),
            "speciality_name": diploma.speciality.name if diploma.speciality else "—",
            "template_name": diploma.template.name if diploma.template else "—",
            "status": diploma.status,
            "created_at": diploma.created_at,
            "created_by_name": (
                f"{diploma.creator.first_name} {diploma.creator.last_name}"
                if diploma.creator else None
            ),
        })
    return history


@app.post("/api/v1/diplomas/parse-file", tags=["Diplômes"])
async def parse_diploma_file(
    file: UploadFile = File(...),
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE
    )),
):
    """
    Extrait automatiquement les enregistrements d'un fichier JSON, ZIP/GZ (JSON),
    PDF (PV de jury IST ou fiche), Word (.docx) ou Excel (.xls/.xlsx).
    """
    filename = file.filename or "document"
    lower_name = filename.lower()
    allowed_suffixes = (".json", ".zip", ".gz", ".pdf", ".docx", ".xls", ".xlsx")
    suffix = next((ext for ext in allowed_suffixes if lower_name.endswith(ext)), "")
    if not suffix:
        raise HTTPException(
            status_code=400,
            detail="Format non pris en charge. Utilisez JSON (.json, .zip, .gz), PDF, Word (.docx) ou Excel (.xlsx).",
        )

    max_bytes = 25 * 1024 * 1024
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Le fichier envoyé est vide.")
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail="Le fichier dépasse la taille maximale autorisée (25 Mo).")

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        records = parse_documents(tmp_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Impossible d'analyser le fichier : {exc}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    by_type = dict(Counter(r.get("diploma_type") or "INCONNU" for r in records))
    return {
        "filename": filename,
        "count": len(records),
        "by_type": by_type,
        "records": records,
    }


@app.post(
    "/api/v1/diplomas/import-records",
    response_model=schemas.DiplomaImportResponse,
    tags=["Diplômes"],
)
def import_diploma_records(
    body: schemas.DiplomaImportRequest,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE
    )),
    db: Session = Depends(get_db),
):
    """
    Crée automatiquement des étudiants (si absents) et leurs diplômes à partir
    d'enregistrements extraits (JSON, PDF, Excel, Word). Le modèle de diplôme
    est choisi automatiquement selon le champ `diploma_type`.
    """
    if not body.records:
        raise HTTPException(400, "Aucun enregistrement à importer.")

    templates = db.query(DiplomaTemplate).filter(DiplomaTemplate.is_active == True).all()
    templates_by_level = {tpl.level: tpl for tpl in templates}
    templates_by_name = {_normalize_key(tpl.name): tpl for tpl in templates}

    specialities = db.query(Speciality).filter(Speciality.is_active == True).all()
    specs_by_id = {sp.id: sp for sp in specialities}
    specs_by_name = {_normalize_key(sp.name): sp for sp in specialities}
    specs_by_code = {_normalize_key(sp.code): sp for sp in specialities}

    default_spec = (
        specs_by_id.get(body.default_speciality_id)
        if body.default_speciality_id
        else (specialities[0] if specialities else None)
    )
    if not default_spec:
        raise HTTPException(400, "Aucune spécialité active disponible dans la base de données.")

    now = datetime.now()
    default_obt_date = body.default_obtention_date or now.date()
    default_acad_year = (body.default_academic_year or f"{now.year - 1}-{now.year}").strip()

    results: List[schemas.DiplomaImportItemResult] = []
    created_count = 0
    error_count = 0
    created_students_count = 0
    updated_students_count = 0
    pdf_generated_count = 0

    for idx, item in enumerate(body.records, start=1):
        student_label = f"{item.last_name.upper()} {item.first_name}".strip()
        try:
            # 1. Resolve template from diploma_type
            level = _resolve_diploma_level(item.diploma_type)
            template = templates_by_level.get(level) if level else None
            if not template:
                template = templates_by_name.get(_normalize_key(item.diploma_type))
            if not template:
                raise ValueError(
                    f"Type de diplôme non reconnu : « {item.diploma_type} ». "
                    "Types supportés : DUT, Licence, Master, Doctorat, BTS, Ingénieur, Management."
                )

            # 2. Resolve speciality & preserve exact filiere from the imported file
            spec = None
            for candidate in (item.option, item.speciality, item.filiere):
                if not candidate:
                    continue
                norm_c = _normalize_key(candidate)
                spec = specs_by_name.get(norm_c) or specs_by_code.get(norm_c)
                if spec:
                    break
            if not spec:
                spec = default_spec

            raw_filiere = (item.filiere or "").strip()
            if raw_filiere:
                filiere = raw_filiere[:200]
            elif body.default_filiere and body.default_filiere.strip():
                filiere = body.default_filiere.strip()[:200]
            elif template.level == DiplomaLevel.MANAGEMENT or "management" in _normalize_key(item.diploma_type):
                filiere = "Management"
            else:
                filiere = _filiere_for_speciality(spec)

            # 3. Clean fields
            last_name = item.last_name.strip().upper()
            first_name = item.first_name.strip().title()
            birth_place = item.birth_place.strip().title()
            nationality = (item.nationality or "Gabonaise").strip().title() or "Gabonaise"
            gender = _normalize_gender_value(item.gender)
            mention = _normalize_mention_value(item.mention)
            matricule_in = (item.matricule or "").strip().upper()

            if not last_name or not first_name or not birth_place:
                raise ValueError("Champs obligatoires manquants (nom, prénom ou ville de naissance).")

            # 4. Find existing student (avoid clobbering a different student with a duplicate PV matricule)
            student = None
            matricule_conflict = False
            if matricule_in:
                cand_m = db.query(Student).filter(Student.matricule == matricule_in).first()
                if cand_m:
                    if (
                        _normalize_key(cand_m.last_name) == _normalize_key(last_name)
                        and cand_m.birth_date == item.birth_date
                    ):
                        student = cand_m
                    else:
                        matricule_conflict = True
            if not student:
                candidates = db.query(Student).filter(Student.birth_date == item.birth_date).all()
                for cand in candidates:
                    if (
                        _normalize_key(cand.last_name) == _normalize_key(last_name)
                        and _normalize_key(cand.first_name) == _normalize_key(first_name)
                    ):
                        student = cand
                        break

            if student:
                student.last_name = last_name
                student.first_name = first_name
                student.birth_date = item.birth_date
                student.birth_place = birth_place
                student.nationality = nationality
                if gender:
                    student.gender = gender
                if item.cin_number:
                    student.cin_number = item.cin_number.strip()
                if item.email:
                    student.email = item.email.strip()
                if item.phone:
                    student.phone = item.phone.strip()
                student.updated_at = datetime.utcnow()
                updated_students_count += 1
            else:
                if matricule_in and not matricule_conflict:
                    matricule = matricule_in
                elif matricule_in and matricule_conflict:
                    suffix_num = 2
                    while db.query(Student.id).filter(Student.matricule == f"{matricule_in}-{suffix_num}").first() is not None:
                        suffix_num += 1
                    matricule = f"{matricule_in}-{suffix_num}"
                else:
                    matricule = _gen_matricule(db, spec.code)
                student = Student(
                    id=str(uuid.uuid4()),
                    matricule=matricule,
                    last_name=last_name,
                    first_name=first_name,
                    birth_date=item.birth_date,
                    birth_place=birth_place,
                    nationality=nationality,
                    gender=gender,
                    cin_number=item.cin_number.strip() if item.cin_number else None,
                    email=item.email.strip() if item.email else None,
                    phone=item.phone.strip() if item.phone else None,
                    speciality_id=spec.id,
                    created_by=current_user.id,
                )
                db.add(student)
                db.flush()
                created_students_count += 1

            # 5. Create diploma with matched template (preserving exact serial_number when provided)
            requested_serial = (item.serial_number or "").strip().upper()
            if (
                requested_serial
                and db.query(Diploma.id).filter(Diploma.serial_number == requested_serial).first() is None
            ):
                serial = requested_serial
            else:
                serial = _gen_diploma_serial(db)
            option_name = (item.option or item.speciality or filiere or spec.name).strip()
            obt_date = item.obtention_date or default_obt_date
            acad_year = (item.academic_year or default_acad_year).strip().replace(" ", "")[:9]

            diploma = Diploma(
                id=str(uuid.uuid4()),
                serial_number=serial,
                student_id=student.id,
                speciality_id=spec.id,
                filiere=filiere,
                option_name=option_name,
                template_id=template.id,
                mention=mention,
                gpa_score=item.gpa,
                obtention_date=obt_date,
                academic_year=acad_year,
                status=DiplomaStatus.BROUILLON,
                created_by=current_user.id,
            )
            db.add(diploma)
            db.flush()

            if body.generate_pdfs:
                diploma.student = student
                diploma.speciality = spec
                diploma.template = template
                _generate_diploma_artifacts(diploma, db)
                pdf_generated_count += 1

            if body.auto_validate and diploma.status in (
                DiplomaStatus.BROUILLON,
                DiplomaStatus.EN_VALIDATION,
            ):
                diploma.status = DiplomaStatus.VALIDE
                diploma.validated_at = datetime.utcnow()
                diploma.validated_by = current_user.id

            db.add(AuditLog(
                id=str(uuid.uuid4()),
                user_id=current_user.id,
                action="IMPORT_CREATE_DIPLOMA",
                table_name="diplomas",
                record_id=diploma.id,
                new_values=json.dumps({
                    "serial_number": serial,
                    "student_id": student.id,
                    "diploma_type": template.level.value,
                    "filiere": filiere,
                    "mention": mention.value,
                }, ensure_ascii=False),
            ))
            res_student_name = f"{student.last_name} {student.first_name}"
            res_matricule = student.matricule
            res_template_name = template.name
            res_diploma_id = diploma.id
            db.commit()
            created_count += 1
            results.append(schemas.DiplomaImportItemResult(
                index=idx,
                status="created",
                student_name=res_student_name,
                matricule=res_matricule,
                diploma_type=res_template_name,
                serial_number=serial,
                diploma_id=res_diploma_id,
                message="Diplôme créé avec succès",
            ))
        except Exception as exc:
            db.rollback()
            error_count += 1
            results.append(schemas.DiplomaImportItemResult(
                index=idx,
                status="error",
                student_name=student_label,
                diploma_type=item.diploma_type,
                message=str(exc),
            ))

    return schemas.DiplomaImportResponse(
        total=len(body.records),
        created_count=created_count,
        error_count=error_count,
        created_students_count=created_students_count,
        updated_students_count=updated_students_count,
        pdf_generated_count=pdf_generated_count,
        results=results,
    )


@app.get("/api/v1/diplomas/promotions", tags=["Diplômes"])
def list_promotion_waves(
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    """Retourne les vagues de promotion groupées par année d'obtention et par année académique."""
    diplomas = db.query(Diploma).all()
    by_obtention_year: dict[str, dict] = {}
    by_academic_year: dict[str, dict] = {}
    filieres_set: set[str] = set()

    for d in diplomas:
        lvl = (
            d.template.level.value
            if d.template and hasattr(d.template.level, "value")
            else str(d.template.level) if d.template else "AUTRES"
        )
        bucket_key = lvl if lvl in ("DUT", "LICENCE", "MASTER") else "AUTRES"

        fil = (d.filiere or "").strip()
        if fil:
            filieres_set.add(fil)

        if d.obtention_date:
            yr = str(d.obtention_date.year)
            entry = by_obtention_year.setdefault(
                yr,
                {"year": int(yr), "total": 0, "DUT": 0, "LICENCE": 0, "MASTER": 0, "AUTRES": 0},
            )
            entry["total"] += 1
            entry[bucket_key] += 1

        acad = (d.academic_year or "").strip()
        if acad:
            entry_a = by_academic_year.setdefault(
                acad,
                {"academic_year": acad, "total": 0, "DUT": 0, "LICENCE": 0, "MASTER": 0, "AUTRES": 0},
            )
            entry_a["total"] += 1
            entry_a[bucket_key] += 1

    return {
        "total_diplomas": len(diplomas),
        "filieres": sorted(filieres_set, key=lambda s: s.lower()),
        "by_obtention_year": sorted(
            by_obtention_year.values(),
            key=lambda x: x["year"],
            reverse=True,
        ),
        "by_academic_year": sorted(
            by_academic_year.values(),
            key=lambda x: x["academic_year"],
            reverse=True,
        ),
    }


@app.post("/api/v1/diplomas/bulk-pdf", tags=["Diplômes"])
def bulk_download_diplomas(
    body: schemas.BulkDiplomaPDFRequest,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE
    )),
    db: Session = Depends(get_db),
):
    """
    Génère (si besoin ou si force_regenerate=True) et télécharge en un seul bloc
    plusieurs diplômes par vague de promotion :
    - mode="zip"         : archive ZIP de PDF individuels (Année / Type / Filière)
    - mode="merged"      : un seul PDF multi-pages prêt à imprimer
    - mode="grouped_zip" : archive ZIP contenant un PDF fusionné par promotion et par type
    """
    query = db.query(Diploma)
    if body.diploma_ids:
        query = query.filter(Diploma.id.in_(body.diploma_ids))
    if body.academic_year:
        query = query.filter(Diploma.academic_year == body.academic_year.strip())
    if body.obtention_year:
        query = query.filter(extract("year", Diploma.obtention_date) == body.obtention_year)
    if body.filiere:
        query = query.filter(Diploma.filiere.ilike(f"%{body.filiere.strip()}%"))
    if body.template_id:
        query = query.filter(Diploma.template_id == body.template_id)
    if body.status:
        query = query.filter(Diploma.status == body.status.strip().upper())
    if body.level:
        raw_level = body.level.strip().upper()
        if raw_level == "AUTRES":
            query = query.join(DiplomaTemplate, Diploma.template_id == DiplomaTemplate.id).filter(
                DiplomaTemplate.level.notin_([
                    DiplomaLevel.DUT,
                    DiplomaLevel.LICENCE,
                    DiplomaLevel.MASTER,
                ])
            )
        else:
            resolved_level = _resolve_diploma_level(body.level)
            if not resolved_level:
                raise HTTPException(400, f"Type de diplôme invalide : {body.level}")
            query = query.join(DiplomaTemplate, Diploma.template_id == DiplomaTemplate.id).filter(
                DiplomaTemplate.level == resolved_level
            )

    diplomas = query.order_by(Diploma.obtention_date.asc(), Diploma.created_at.asc()).all()
    if not diplomas:
        raise HTTPException(404, "Aucun diplôme trouvé pour la vague de promotion sélectionnée.")

    pdf_entries = []
    generated_since_commit = 0
    for diploma in diplomas:
        if (
            body.force_regenerate
            or not diploma.pdf_path
            or not os.path.exists(diploma.pdf_path)
            or not _qr_uses_current_domain(diploma)
        ):
            try:
                _generate_diploma_artifacts(diploma, db)
                generated_since_commit += 1
                if generated_since_commit >= 25:
                    db.commit()
                    generated_since_commit = 0
            except HTTPException:
                raise
            except Exception as exc:
                db.rollback()
                raise HTTPException(
                    500,
                    f"Erreur lors de la génération du PDF {diploma.serial_number} : {exc}",
                )
        pdf_entries.append(diploma)
    db.commit()

    level_order = {"DUT": 0, "LICENCE": 1, "MASTER": 2}

    def _diploma_level_str(d: Diploma) -> str:
        return (
            d.template.level.value
            if d.template and hasattr(d.template.level, "value")
            else str(d.template.level) if d.template else "AUTRES"
        )

    def _sort_key(d: Diploma):
        yr = d.obtention_date.year if d.obtention_date else 0
        lvl = _diploma_level_str(d)
        fil = (d.filiere or "").lower()
        ln = (d.student.last_name if d.student else "").lower()
        fn = (d.student.first_name if d.student else "").lower()
        return (yr, level_order.get(lvl, 3), lvl, fil, ln, fn, d.serial_number or "")

    pdf_entries.sort(key=_sort_key)

    mode = (body.mode or "zip").lower()
    if body.obtention_year:
        label_parts = [f"Promotion_{body.obtention_year}"]
    elif body.academic_year:
        label_parts = [f"Annee_{body.academic_year}"]
    else:
        label_parts = ["Toutes_Promotions"]
    if body.level:
        label_parts.append(body.level.upper())
    suffix_label = _safe_filename("_".join(label_parts), 45)

    if mode == "merged":
        from pypdf import PdfWriter

        writer = PdfWriter()
        for diploma in pdf_entries:
            if diploma.pdf_path and os.path.exists(diploma.pdf_path):
                writer.append(diploma.pdf_path)
        buf = io.BytesIO()
        writer.write(buf)
        writer.close()
        return Response(
            content=buf.getvalue(),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="IST_Diplomes_{suffix_label}.pdf"',
            },
        )

    if mode == "grouped_zip":
        from pypdf import PdfWriter

        grouped: dict[tuple[str, str], list[Diploma]] = {}
        for diploma in pdf_entries:
            if not diploma.pdf_path or not os.path.exists(diploma.pdf_path):
                continue
            if diploma.obtention_date:
                year_label = f"Promotion_{diploma.obtention_date.year}"
            elif body.academic_year:
                year_label = f"Annee_{_safe_filename(body.academic_year, 20)}"
            else:
                year_label = "Sans_Annee"
            lvl = _diploma_level_str(diploma)
            group_label = lvl if lvl in ("DUT", "LICENCE", "MASTER") else "AUTRES"
            grouped.setdefault((year_label, group_label), []).append(diploma)

        single_year = len({k[0] for k in grouped}) == 1
        sorted_keys = sorted(
            grouped.keys(),
            key=lambda k: (k[0], level_order.get(k[1], 3), k[1]),
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            for year_label, group_label in sorted_keys:
                writer = PdfWriter()
                try:
                    for diploma in grouped[(year_label, group_label)]:
                        writer.append(diploma.pdf_path)
                    pdf_buf = io.BytesIO()
                    writer.write(pdf_buf)
                finally:
                    writer.close()
                pdf_filename = f"IST_Diplomes_{year_label}_{group_label}.pdf"
                arc_name = pdf_filename if single_year else f"{year_label}/{pdf_filename}"
                archive.writestr(arc_name, pdf_buf.getvalue())
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="IST_Diplomes_{suffix_label}_PDF_Par_Groupe.zip"',
            },
        )

    if mode == "zip":
        buf = io.BytesIO()
        used_names = set()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            for diploma in pdf_entries:
                if not diploma.pdf_path or not os.path.exists(diploma.pdf_path):
                    continue
                year_dir = (
                    f"Promotion_{diploma.obtention_date.year}"
                    if diploma.obtention_date
                    else "Sans_Annee"
                )
                tpl_dir = _safe_filename(
                    diploma.template.level.value if diploma.template else "DIPLOME", 25
                )
                fil_dir = _safe_filename(diploma.filiere or "General", 45)
                student_part = _safe_filename(
                    f"{diploma.student.last_name}_{diploma.student.first_name}"
                    if diploma.student else diploma.serial_number,
                    50,
                )
                mat_part = _safe_filename(
                    diploma.student.matricule if diploma.student else diploma.serial_number,
                    25,
                )
                arc_name = f"{year_dir}/{tpl_dir}/{fil_dir}/{mat_part}_{student_part}.pdf"
                counter = 2
                while arc_name in used_names:
                    arc_name = f"{year_dir}/{tpl_dir}/{fil_dir}/{mat_part}_{student_part}_{counter}.pdf"
                    counter += 1
                used_names.add(arc_name)
                archive.write(diploma.pdf_path, arcname=arc_name)
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="IST_Diplomes_{suffix_label}.zip"',
            },
        )

    raise HTTPException(400, "Mode invalide. Utilisez 'zip', 'merged' ou 'grouped_zip'.")


@app.post(
    "/api/v1/diplomas/validate-all",
    response_model=schemas.BulkValidateDiplomasResponse,
    tags=["Diplômes"],
)
def validate_all_diplomas(
    body: schemas.BulkValidateDiplomasRequest = Body(default_factory=schemas.BulkValidateDiplomasRequest),
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.VALIDATEUR
    )),
    db: Session = Depends(get_db),
):
    """Valide en une seule opération l'ensemble des diplômes (ou un sous-ensemble filtré par type/IDs)."""
    query = db.query(Diploma)
    if body.diploma_ids:
        query = query.filter(Diploma.id.in_(body.diploma_ids))
    if body.level:
        query = query.join(DiplomaTemplate, Diploma.template_id == DiplomaTemplate.id).filter(
            DiplomaTemplate.level == body.level
        )

    diplomas = query.all()
    if not diplomas:
        scope = f" du type {body.level.value}" if body.level else ""
        return schemas.BulkValidateDiplomasResponse(
            validated_count=0,
            skipped_count=0,
            total_checked=0,
            diploma_ids=[],
            message=f"Aucun diplôme{scope} trouvé à valider.",
        )

    now = datetime.utcnow()
    validated_ids: List[str] = []
    skipped_count = 0
    eligible_statuses = (DiplomaStatus.BROUILLON, DiplomaStatus.EN_VALIDATION)

    for diploma in diplomas:
        if body.only_unvalidated and diploma.status not in eligible_statuses:
            skipped_count += 1
            continue
        if not body.only_unvalidated and diploma.status in (DiplomaStatus.IMPRIME, DiplomaStatus.REMIS):
            skipped_count += 1
            continue
        diploma.status = DiplomaStatus.VALIDE
        diploma.validated_at = now
        diploma.validated_by = current_user.id
        validated_ids.append(diploma.id)

    if validated_ids:
        db.add(AuditLog(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            action="BULK_VALIDATE_DIPLOMAS",
            table_name="diplomas",
            record_id=None,
            new_values=json.dumps({
                "validated_count": len(validated_ids),
                "skipped_count": skipped_count,
                "level": body.level.value if body.level else None,
            }, ensure_ascii=False),
        ))
        db.commit()

    scope = f" ({body.level.value})" if body.level else ""
    if validated_ids:
        message = (
            f"{len(validated_ids)} diplôme(s){scope} validé(s) avec succès."
            + (f" {skipped_count} ignoré(s) (déjà validé/imprimé/remis/rejeté)." if skipped_count else "")
        )
    else:
        message = f"Aucun diplôme en attente de validation{scope} ({skipped_count} déjà traité(s))."

    return schemas.BulkValidateDiplomasResponse(
        validated_count=len(validated_ids),
        skipped_count=skipped_count,
        total_checked=len(diplomas),
        diploma_ids=validated_ids,
        message=message,
    )


@app.get("/api/v1/diplomas/{diploma_id}", response_model=schemas.DiplomaDetail, tags=["Diplômes"])
def get_diploma(
    diploma_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    d = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not d:
        raise HTTPException(404, "Diplôme introuvable")
    return d


@app.post("/api/v1/diplomas", response_model=schemas.DiplomaOut, status_code=201, tags=["Diplômes"])
def create_diploma(
    body: schemas.DiplomaCreate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    # Validate FK
    student  = db.query(Student).filter(Student.id == body.student_id).first()
    spec     = db.query(Speciality).filter(Speciality.id == body.speciality_id).first()
    template = db.query(DiplomaTemplate).filter(DiplomaTemplate.id == body.template_id).first()
    if not student:  raise HTTPException(400, "Étudiant introuvable")
    if not spec:     raise HTTPException(400, "Spécialité introuvable")
    if not template: raise HTTPException(400, "Modèle de diplôme (template) introuvable")

    serial = _gen_diploma_serial(db)
    diploma = Diploma(
        id=str(uuid.uuid4()),
        serial_number=serial,
        created_by=current_user.id,
        **body.model_dump(),
    )
    try:
        db.add(diploma)
        db.add(AuditLog(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            action="CREATE_DIPLOMA",
            table_name="diplomas",
            record_id=diploma.id,
            new_values=json.dumps({
                "serial_number": diploma.serial_number,
                "student_id": diploma.student_id,
                "speciality_id": diploma.speciality_id,
                "template_id": diploma.template_id,
            }, ensure_ascii=False),
        ))
        db.commit()
        db.refresh(diploma)
        out = schemas.DiplomaOut.model_validate(diploma).model_dump()
        out["student_name"] = f"{student.last_name.upper()} {student.first_name}"
        out["speciality_name"] = spec.name
        return out
    except Exception as e:
        db.rollback()
        raise HTTPException(400, f"Erreur lors de la création du diplôme: {str(e)}")


@app.put("/api/v1/diplomas/{diploma_id}", response_model=schemas.DiplomaOut, tags=["Diplômes"])
def update_diploma(
    diploma_id: str,
    body: schemas.DiplomaUpdate,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")
    if diploma.status == DiplomaStatus.IMPRIME and current_user.role not in (
        UserRole.SUPER_ADMIN, UserRole.ADMIN
    ):
        raise HTTPException(403, "Diplôme déjà imprimé — modification refusée")
    values = body.model_dump(exclude_none=True, exclude={"student_updates"})
    if "speciality_id" in values and not db.query(Speciality.id).filter(Speciality.id == values["speciality_id"]).first():
        raise HTTPException(400, "Spécialité introuvable")
    if "template_id" in values and not db.query(DiplomaTemplate.id).filter(DiplomaTemplate.id == values["template_id"]).first():
        raise HTTPException(400, "Modèle de diplôme introuvable")
    student_updates = body.student_updates
    for field, value in values.items():
        setattr(diploma, field, value)
    if student_updates:
        for field, value in student_updates.model_dump(exclude_none=True).items():
            setattr(diploma.student, field, value)
        diploma.student.updated_at = datetime.utcnow()

    # Changes must not leave an older PDF available for download.
    if values or student_updates:
        affected_diplomas = (
            db.query(Diploma).filter(Diploma.student_id == diploma.student_id).all()
            if student_updates
            else [diploma]
        )
        for affected_diploma in affected_diplomas:
            _remove_file_if_exists(affected_diploma.pdf_path)
            _remove_file_if_exists(affected_diploma.qrcode_path)
            affected_diploma.pdf_path = None
            affected_diploma.qrcode_path = None
            affected_diploma.qrcode_data_encrypted = None
    try:
        db.commit()
        db.refresh(diploma)
        return _diploma_to_out(diploma)
    except Exception as e:
        db.rollback()
        raise HTTPException(400, f"Erreur lors de la modification du diplôme: {str(e)}")


@app.post("/api/v1/diplomas/{diploma_id}/validate", response_model=schemas.DiplomaOut, tags=["Diplômes"])
def validate_diploma(
    diploma_id: str,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.VALIDATEUR)),
    db: Session = Depends(get_db),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")
    diploma.status = DiplomaStatus.VALIDE
    diploma.validated_at = datetime.utcnow()
    diploma.validated_by = current_user.id
    db.commit()
    db.refresh(diploma)
    return _diploma_to_out(diploma)


@app.post("/api/v1/diplomas/{diploma_id}/generate-pdf", tags=["Diplômes"])
def generate_pdf(
    diploma_id: str,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.SCOLARITE)),
    db: Session = Depends(get_db),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")

    _generate_diploma_artifacts(diploma, db)
    db.commit()

    return {
        "message": "PDF généré avec succès",
        "pdf_url": f"/media/pdfs/{diploma.serial_number}.pdf",
        "qrcode_url": f"/media/qrcodes/{diploma.id}_qr.png",
    }


@app.get("/api/v1/diplomas/{diploma_id}/pdf", tags=["Diplômes"])
def download_pdf(
    diploma_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")
    if not diploma.pdf_path or not Path(diploma.pdf_path).exists():
        _generate_diploma_artifacts(diploma, db)
        db.commit()
    return FileResponse(
        diploma.pdf_path,
        media_type="application/pdf",
        filename=f"Diplome_{diploma.serial_number}.pdf",
    )


@app.post("/api/v1/diplomas/{diploma_id}/mark-printed", response_model=schemas.DiplomaOut, tags=["Diplômes"])
def mark_printed(
    diploma_id: str,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")
    diploma.status     = DiplomaStatus.IMPRIME
    diploma.printed_at = datetime.utcnow()
    db.commit()
    db.refresh(diploma)
    return _diploma_to_out(diploma)


@app.post("/api/v1/diplomas/{diploma_id}/mark-remis", response_model=schemas.DiplomaOut, tags=["Diplômes"])
def mark_remis(
    diploma_id: str,
    current_user: User = Depends(_require_role(
        UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")
    diploma.status   = DiplomaStatus.REMIS
    diploma.remis_at = datetime.utcnow()
    db.commit()
    db.refresh(diploma)
    return _diploma_to_out(diploma)


@app.delete("/api/v1/diplomas/{diploma_id}", tags=["Diplômes"])
def delete_diploma(
    diploma_id: str,
    body: schemas.DiplomaDeleteRequest = Body(...),
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe incorrect. Suppression refusée."
        )

    diploma = db.query(Diploma).filter(Diploma.id == diploma_id).first()
    if not diploma:
        raise HTTPException(404, "Diplôme introuvable")

    # Clean up PDF and QR code files if they exist on disk
    if diploma.pdf_path and os.path.exists(diploma.pdf_path):
        try: os.remove(diploma.pdf_path)
        except Exception: pass

    if diploma.qrcode_path and os.path.exists(diploma.qrcode_path):
        try: os.remove(diploma.qrcode_path)
        except Exception: pass

    # Clean up scans referencing this diploma
    db.query(QRCodeScan).filter(QRCodeScan.diploma_id == diploma_id).delete(synchronize_session=False)

    # Audit log
    db.add(AuditLog(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        action="DELETE_DIPLOMA",
        table_name="diplomas",
        record_id=diploma_id,
        old_values=f"Serial: {diploma.serial_number}, Student: {diploma.student_id}",
    ))

    db.delete(diploma)
    db.commit()
    return {"message": "Diplôme supprimé avec succès"}



# ══════════════════════════════════════════════════════════════════════════════
#  QR CODE VERIFICATION (public) — PDF de vérification au scan du QR
# ══════════════════════════════════════════════════════════════════════════════

def _render_verify_gate_html(
    serial_number: str,
    t: str = "",
    error_message: Optional[str] = None,
    prefill_matricule: str = "",
    status_code: int = 200,
) -> HTMLResponse:
    safe_serial = html.escape(serial_number)
    safe_t = html.escape(t or "")
    safe_mat = html.escape(prefill_matricule or "")
    err_block = (
        f'<div class="err">{html.escape(error_message)}</div>'
        if error_message
        else ""
    )
    gate_html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vérification IST</title>
<style>body{{font-family:Arial,sans-serif;background:#f4f6f8;margin:0;padding:16px}}.gate{{max-width:420px;margin:10vh auto;background:white;padding:28px;border-radius:10px;box-shadow:0 4px 18px #ccd}}.err{{background:#fdecea;color:#b83227;border:1px solid #f5c6c2;padding:10px 12px;border-radius:6px;margin-bottom:14px;font-size:14px}}label{{display:block;margin-bottom:6px;font-weight:bold}}input{{width:100%;box-sizing:border-box;padding:10px;margin-bottom:14px;border:1px solid #c6d0dc;border-radius:6px;font-size:15px}}button{{background:#123;color:white;border:0;padding:11px 18px;border-radius:6px;font-size:15px;cursor:pointer;width:100%}}.hint{{color:#5c6f86;font-size:13px;margin-top:0}}</style></head>
<body><form class="gate" method="get" action="/verify/{safe_serial}"><h2>Accès sécurisé au certificat</h2><p class="hint">Diplôme N° <strong>{safe_serial}</strong> — saisissez le matricule de l’étudiant.</p>{err_block}<input type="hidden" name="t" value="{safe_t}"><label for="matricule">Matricule</label><input id="matricule" name="matricule" value="{safe_mat}" placeholder="Ex : 001/2010" autocomplete="off" autofocus required><button type="submit">Consulter</button></form></body></html>"""
    return HTMLResponse(gate_html, status_code=status_code)


@app.get("/verify/{serial_number}", tags=["Verification"])
def verify_diploma_pdf(
    serial_number: str,
    matricule: Optional[str] = None,
    t: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Verification QR code — le matricule déverrouille le certificat."""
    if not matricule or not matricule.strip():
        return _render_verify_gate_html(serial_number, t=t or "")

    diploma = db.query(Diploma).filter(Diploma.serial_number == serial_number).first()
    if not diploma or not diploma.student:
        return _render_verify_gate_html(
            serial_number,
            t=t or "",
            error_message="Aucun diplôme enregistré sous ce numéro de série.",
            prefill_matricule=matricule.strip(),
            status_code=404,
        )
    if not _matricule_matches(matricule, diploma.student.matricule):
        return _render_verify_gate_html(
            serial_number,
            t=t or "",
            error_message="Matricule incorrect pour ce diplôme. Vérifiez le format (ex: 001/2010) et réessayez.",
            prefill_matricule=matricule.strip(),
            status_code=403,
        )

    if t:
        try:
            payload = decrypt_data(t)
            if isinstance(payload, dict) and payload.get("serial") and payload.get("serial") != serial_number:
                raise HTTPException(403, "Jeton QR invalide")
        except HTTPException:
            raise
        except Exception:
            # Tolérer un jeton chiffré par une autre clé Fernet (ex: EXE local vs Render)
            # puisque le couple (serial_number, matricule) a déjà été authentifié en base.
            pass

    # Chemins des assets IST
    logo_candidates = [
        ASSETS_DIR / "logos" / "IST_logo.jpg",
        ASSETS_DIR / "logos" / "ist_logo.png",
        ASSETS_DIR / "IST_logo.jpg",
        BASE_DIR.parent / "IST_logo.jpg",
    ]
    flag_candidates = [
        ASSETS_DIR / "flags" / "Logo_Gabon.png",
        ASSETS_DIR / "Logo_Gabon.png",
        BASE_DIR.parent / "Logo_Gabon.png",
    ]
    logo_path = next((str(p) for p in logo_candidates if p.exists()), None)
    flag_path = next((str(p) for p in flag_candidates if p.exists()), None)

    if not diploma:
        # Log tentative
        pdf_bytes = generate_verification_pdf(
            valid=False,
            serial_number=serial_number,
            logo_path=logo_path,
            flag_path=flag_path,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="verification_{serial_number}.pdf"'},
        )

    student  = diploma.student
    spec     = diploma.speciality
    template = diploma.template

    # Enregistrer le scan
    scan = QRCodeScan(
        id=str(uuid.uuid4()),
        diploma_id=diploma.id,
        scan_result="VALID",
    )
    db.add(scan)
    db.commit()

    pdf_bytes = generate_verification_pdf(
        diploma=diploma,
        student=student,
        speciality=spec,
        template=template,
        valid=True,
        serial_number=serial_number,
        logo_path=logo_path,
        flag_path=flag_path,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="verification_{serial_number}.pdf"'},
    )


def _ensure_qr_and_payload(diploma: Diploma, db: Session) -> tuple[str, dict]:
    """Assure que le QR code et son contenu chiffré existent et incluent sexe & matricule."""
    student = diploma.student
    spec = diploma.speciality
    template = diploma.template
    qr_payload = build_qrcode_payload(student, diploma, spec, template)

    stored_payload = None
    if diploma.qrcode_data_encrypted:
        try:
            decoded = decrypt_data(diploma.qrcode_data_encrypted)
            if isinstance(decoded, dict):
                stored_payload = decoded
        except Exception:
            stored_payload = None

    needs_refresh = (
        not diploma.qrcode_path
        or not os.path.exists(diploma.qrcode_path)
        or not stored_payload
        or not stored_payload.get("matricule")
        or not stored_payload.get("sexe")
        or not str(stored_payload.get("verify_url") or "").startswith(VERIFY_BASE_URL)
    )
    if needs_refresh:
        encrypted = encrypt_data(qr_payload)
        qr_path = str(MEDIA_DIR / "qrcodes" / f"{diploma.id}_qr.png")
        generate_qrcode(qr_payload, qr_path, token=encrypted)
        diploma.qrcode_path = qr_path
        diploma.qrcode_data_encrypted = encrypted
        db.flush()
        active_payload = qr_payload
    else:
        active_payload = stored_payload

    return diploma.qrcode_path, active_payload


def _lookup_student_qr_data(matricule: str, db: Session) -> dict:
    cleaned = _clean_matricule(matricule)
    if not cleaned:
        raise HTTPException(400, "Veuillez saisir votre matricule.")

    all_students = db.query(Student).all()
    student = next(
        (
            s for s in all_students
            if _clean_matricule(s.matricule) == cleaned
        ),
        None,
    )
    if not student:
        relaxed_target = _matricule_relaxed_key(cleaned)
        if relaxed_target:
            relaxed_matches = [
                s for s in all_students
                if _matricule_relaxed_key(s.matricule) == relaxed_target
            ]
            if len(relaxed_matches) == 1:
                student = relaxed_matches[0]
    if not student:
        return {
            "found": False,
            "valid": False,
            "message": f"Aucun étudiant trouvé avec le matricule « {matricule.strip()} ».",
            "diplomas": [],
        }

    diplomas = (
        db.query(Diploma)
        .filter(Diploma.student_id == student.id)
        .order_by(Diploma.obtention_date.desc(), Diploma.created_at.desc())
        .all()
    )
    if not diplomas:
        return {
            "found": True,
            "valid": True,
            "student": {
                "matricule": student.matricule,
                "name": f"{student.last_name.upper()} {student.first_name}",
                "gender": student.gender or "Non renseigné",
                "sexe": student.gender or "Non renseigné",
            },
            "message": "Étudiant trouvé, mais aucun diplôme n'est encore enregistré.",
            "diplomas": [],
        }

    items = []
    for diploma in diplomas:
        qr_path, qr_payload = _ensure_qr_and_payload(diploma, db)
        qr_base64 = None
        if qr_path and os.path.exists(qr_path):
            with open(qr_path, "rb") as f:
                qr_base64 = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")

        db.add(QRCodeScan(
            id=str(uuid.uuid4()),
            diploma_id=diploma.id,
            scan_result="PORTAL",
        ))

        spec = diploma.speciality
        template = diploma.template
        gender_display = (
            qr_payload.get("sexe")
            or (qr_payload.get("student") or {}).get("gender")
            or student.gender
            or "Non renseigné"
        )
        items.append({
            "id": diploma.id,
            "serial_number": diploma.serial_number,
            "status": diploma.status.value if hasattr(diploma.status, "value") else str(diploma.status),
            "valid": diploma.status != DiplomaStatus.REJETE,
            "matricule": student.matricule,
            "student_name": f"{student.last_name.upper()} {student.first_name}",
            "gender": gender_display,
            "sexe": gender_display,
            "birth_date": str(student.birth_date),
            "birth_place": student.birth_place,
            "nationality": student.nationality or "Gabonaise",
            "level": template.level.value if template else "",
            "template_name": template.name if template else "",
            "full_title": template.full_title if template else "",
            "filiere": diploma.filiere or _filiere_for_speciality(spec),
            "speciality": diploma.option_name or (spec.name if spec else ""),
            "mention": diploma.mention.value if hasattr(diploma.mention, "value") else str(diploma.mention),
            "gpa_score": diploma.gpa_score,
            "obtention_date": str(diploma.obtention_date),
            "academic_year": diploma.academic_year,
            "institution": "Institut Supérieur des Technologies (IST)",
            "qrcode_url": f"/media/qrcodes/{diploma.id}_qr.png",
            "qrcode_data_url": qr_base64,
            "verify_pdf_url": f"/verify/{quote(diploma.serial_number, safe='')}?matricule={quote(student.matricule, safe='')}",
            "qr_payload": qr_payload,
        })
    db.commit()

    return {
        "found": True,
        "valid": True,
        "student": {
            "matricule": student.matricule,
            "name": f"{student.last_name.upper()} {student.first_name}",
            "gender": items[0]["gender"],
            "sexe": items[0]["sexe"],
            "birth_date": str(student.birth_date),
            "birth_place": student.birth_place,
            "nationality": student.nationality or "Gabonaise",
        },
        "diplomas": items,
    }


@app.get("/api/v1/student-portal", tags=["Verification"])
def student_portal_query(matricule: str, db: Session = Depends(get_db)):
    """Portail étudiant : retourne le QR code et toutes les informations inscrites à partir du matricule."""
    return _lookup_student_qr_data(matricule, db)


@app.get("/api/v1/verify/by-matricule/{matricule:path}", tags=["Verification"])
def student_portal_path(matricule: str, db: Session = Depends(get_db)):
    """Alias d'accès au portail étudiant par matricule dans l'URL."""
    return _lookup_student_qr_data(matricule, db)


@app.get("/etudiant", response_class=HTMLResponse, tags=["Verification"])
@app.get("/verification-etudiant", response_class=HTMLResponse, tags=["Verification"])
def student_portal_page():
    """Page web permettant à chaque étudiant d'ouvrir son QR code via son matricule."""
    page_html = """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>IST — Portail Étudiant : QR Code &amp; Authenticité</title>
  <style>
    :root {
      --navy: #0f2544;
      --navy-mid: #1a3a66;
      --gold: #c8a951;
      --gold-light: #e7d18c;
      --bg: #f3f6fa;
      --card: #ffffff;
      --text: #142235;
      --muted: #5c6f86;
      --ok: #1f8a52;
      --ok-bg: #e7f7ee;
      --err: #b83227;
      --err-bg: #fdecea;
      --border: #d8e2ee;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
      background: linear-gradient(180deg, #0a1b33 0, #0a1b33 210px, var(--bg) 210px);
      color: var(--text);
      min-height: 100vh;
    }
    .wrap {
      max-width: 920px;
      margin: 0 auto;
      padding: 28px 18px 48px;
    }
    header {
      text-align: center;
      color: #fff;
      margin-bottom: 24px;
    }
    .badge-ist {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 58px;
      height: 58px;
      border-radius: 50%;
      border: 2px solid var(--gold);
      background: rgba(200, 169, 81, 0.14);
      color: var(--gold-light);
      font-weight: 800;
      letter-spacing: 1px;
      margin-bottom: 10px;
    }
    header h1 {
      margin: 0;
      font-size: 1.75rem;
      letter-spacing: 0.3px;
    }
    header p {
      margin: 8px auto 0;
      max-width: 620px;
      color: #cdd9e8;
      font-size: 0.96rem;
    }
    .search-card {
      background: var(--card);
      border-radius: 14px;
      padding: 22px;
      box-shadow: 0 12px 32px rgba(10, 27, 51, 0.12);
      border: 1px solid var(--border);
      margin-bottom: 22px;
    }
    .search-form {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }
    .search-form label {
      width: 100%;
      font-weight: 600;
      font-size: 0.92rem;
      color: var(--navy);
      margin-bottom: 2px;
    }
    .search-form input {
      flex: 1 1 260px;
      padding: 13px 15px;
      border-radius: 9px;
      border: 1.5px solid var(--border);
      font-size: 1rem;
      outline: none;
      transition: border-color .15s;
    }
    .search-form input:focus {
      border-color: var(--gold);
    }
    .btn {
      padding: 13px 22px;
      border: none;
      border-radius: 9px;
      background: var(--navy);
      color: #fff;
      font-weight: 700;
      font-size: 0.95rem;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      transition: background .15s;
    }
    .btn:hover { background: var(--navy-mid); }
    .btn-gold {
      background: var(--gold);
      color: #162233;
    }
    .btn-gold:hover { background: #b89840; }
    .btn-outline {
      background: transparent;
      color: var(--navy);
      border: 1.5px solid var(--navy);
    }
    .btn-outline:hover { background: #eef3f9; }
    .alert {
      padding: 16px 18px;
      border-radius: 10px;
      font-weight: 600;
      margin-bottom: 16px;
    }
    .alert-err { background: var(--err-bg); color: var(--err); border: 1px solid #f5c6c2; }
    .alert-info { background: #edf3fb; color: var(--navy); border: 1px solid var(--border); }
    .diploma-card {
      background: var(--card);
      border-radius: 14px;
      border: 1px solid var(--border);
      box-shadow: 0 8px 24px rgba(10, 27, 51, 0.08);
      overflow: hidden;
      margin-bottom: 20px;
    }
    .card-top {
      background: var(--navy);
      color: #fff;
      padding: 14px 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      border-bottom: 3px solid var(--gold);
    }
    .card-top .title { font-weight: 700; font-size: 1.05rem; }
    .status-pill {
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 700;
      letter-spacing: 0.4px;
    }
    .status-ok { background: var(--ok-bg); color: var(--ok); }
    .status-ko { background: var(--err-bg); color: var(--err); }
    .card-body {
      display: grid;
      grid-template-columns: 220px 1fr;
      gap: 22px;
      padding: 22px;
      align-items: start;
    }
    @media (max-width: 720px) {
      .card-body { grid-template-columns: 1fr; }
    }
    .qr-box {
      text-align: center;
      padding: 14px;
      background: #fafbfd;
      border: 1.5px solid var(--gold);
      border-radius: 12px;
    }
    .qr-box img {
      width: 184px;
      height: 184px;
      object-fit: contain;
      display: block;
      margin: 0 auto 10px;
      background: #fff;
      padding: 6px;
      border-radius: 6px;
    }
    .qr-caption {
      font-size: 0.78rem;
      color: var(--muted);
      margin: 0 0 10px;
    }
    .info-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px 16px;
    }
    @media (max-width: 520px) {
      .info-grid { grid-template-columns: 1fr; }
    }
    .field {
      background: #f7f9fc;
      border: 1px solid #e6edf5;
      border-radius: 8px;
      padding: 9px 12px;
    }
    .field .lbl {
      font-size: 0.74rem;
      text-transform: uppercase;
      color: var(--muted);
      letter-spacing: 0.35px;
      margin-bottom: 2px;
    }
    .field .val {
      font-weight: 700;
      font-size: 0.94rem;
      color: var(--text);
      word-break: break-word;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 16px;
    }
    details {
      margin-top: 16px;
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 10px 14px;
      background: #fbfcfe;
    }
    summary {
      cursor: pointer;
      font-weight: 600;
      color: var(--navy);
      font-size: 0.9rem;
    }
    pre {
      margin: 10px 0 0;
      padding: 12px;
      background: #0d1f36;
      color: #dbe8f8;
      border-radius: 8px;
      overflow-x: auto;
      font-size: 0.8rem;
      line-height: 1.45;
    }
    footer {
      text-align: center;
      color: var(--muted);
      font-size: 0.82rem;
      margin-top: 26px;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="badge-ist">IST</div>
      <h1>Portail Étudiant — QR Code &amp; Authenticité</h1>
      <p>
        Saisissez votre matricule pour ouvrir votre QR code officiel, consulter
        toutes les informations inscrites à l'intérieur (dont le sexe et le matricule)
        et vérifier l'authenticité de votre diplôme.
      </p>
    </header>

    <section class="search-card">
      <form id="lookup-form" class="search-form">
        <label for="matricule-input">Votre numéro de matricule</label>
        <input
          id="matricule-input"
          name="matricule"
          placeholder="Ex : 001/2010 ou IST-2026-INFO-00001"
          autocomplete="off"
          required
        />
        <button class="btn btn-gold" type="submit">Ouvrir mon QR Code</button>
      </form>
    </section>

    <section id="output" aria-live="polite"></section>

    <footer>Institut Supérieur des Technologies (IST) — Vérification officielle des diplômes</footer>
  </div>

  <script>
    const MENTION_LABELS = {
      PASSABLE: "Passable",
      ASSEZ_BIEN: "Assez Bien",
      BIEN: "Bien",
      TRES_BIEN: "Très Bien",
      FELICITATIONS: "Félicitations du Jury"
    };

    function esc(v) {
      return String(v ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;");
    }

    function fieldHtml(label, value) {
      return `<div class="field"><div class="lbl">${esc(label)}</div><div class="val">${esc(value || "—")}</div></div>`;
    }

    async function lookup(matricule) {
      const out = document.getElementById("output");
      out.innerHTML = `<div class="alert alert-info">Recherche de votre dossier en cours…</div>`;
      try {
        const res = await fetch(`/api/v1/student-portal?matricule=${encodeURIComponent(matricule)}`);
        const data = await res.json();
        if (!res.ok) {
          out.innerHTML = `<div class="alert alert-err">${esc(data.detail || "Erreur lors de la recherche.")}</div>`;
          return;
        }
        if (!data.found) {
          out.innerHTML = `<div class="alert alert-err">${esc(data.message || "Matricule introuvable.")}</div>`;
          return;
        }
        if (!data.diplomas || data.diplomas.length === 0) {
          out.innerHTML = `<div class="alert alert-info">${esc(data.message || "Aucun diplôme enregistré pour ce matricule.")}</div>`;
          return;
        }

        out.innerHTML = data.diplomas.map((d) => {
          const qrSrc = d.qrcode_data_url || d.qrcode_url;
          const badgeCls = d.valid ? "status-ok" : "status-ko";
          const badgeTxt = d.valid ? "✔ AUTHENTIQUE" : "✘ REJETÉ";
          const mention = MENTION_LABELS[d.mention] || d.mention || "—";
          const rawJson = JSON.stringify(d.qr_payload || {}, null, 2);
          return `
            <article class="diploma-card">
              <div class="card-top">
                <div class="title">${esc(d.full_title || d.template_name || d.level)}</div>
                <span class="status-pill ${badgeCls}">${badgeTxt} • ${esc(d.status)}</span>
              </div>
              <div class="card-body">
                <div class="qr-box">
                  <img src="${esc(qrSrc)}" alt="QR Code du diplôme ${esc(d.serial_number)}" />
                  <p class="qr-caption">QR Code officiel<br/>N° ${esc(d.serial_number)}</p>
                  <a class="btn btn-outline" style="width:100%;font-size:0.84rem;padding:9px 10px"
                     href="${esc(qrSrc)}" download="QR_${esc(d.serial_number)}.png">
                    Télécharger le QR
                  </a>
                </div>
                <div>
                  <div class="info-grid">
                    ${fieldHtml("Nom et prénom(s)", d.student_name)}
                    ${fieldHtml("Matricule", d.matricule)}
                    ${fieldHtml("Sexe", d.sexe || d.gender)}
                    ${fieldHtml("Date de naissance", d.birth_date)}
                    ${fieldHtml("Lieu de naissance", d.birth_place)}
                    ${fieldHtml("Nationalité", d.nationality)}
                    ${fieldHtml("Type de diplôme", d.level)}
                    ${fieldHtml("Filière", d.filiere)}
                    ${fieldHtml("Spécialité", d.speciality)}
                    ${fieldHtml("Mention", mention)}
                    ${fieldHtml("Année académique", d.academic_year)}
                    ${fieldHtml("Date d'obtention", d.obtention_date)}
                    ${fieldHtml("N° de série", d.serial_number)}
                    ${fieldHtml("Moyenne", d.gpa_score != null ? d.gpa_score + " / 20" : "—")}
                  </div>
                  <div class="actions">
                    <a class="btn" href="${esc(d.verify_pdf_url)}" target="_blank" rel="noopener">
                      Ouvrir l'attestation PDF officielle
                    </a>
                  </div>
                  <details>
                    <summary>Voir toutes les données brutes contenues dans le QR code</summary>
                    <pre>${esc(rawJson)}</pre>
                  </details>
                </div>
              </div>
            </article>`;
        }).join("");
      } catch (err) {
        out.innerHTML = `<div class="alert alert-err">Impossible de contacter le serveur : ${esc(err.message)}</div>`;
      }
    }

    document.getElementById("lookup-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const val = document.getElementById("matricule-input").value.trim();
      if (val) lookup(val);
    });

    const params = new URLSearchParams(window.location.search);
    const initialMat = params.get("matricule");
    if (initialMat) {
      document.getElementById("matricule-input").value = initialMat;
      lookup(initialMat);
    }
  </script>
</body>
</html>"""
    return HTMLResponse(page_html)


@app.get("/api/v1/verify/{serial_number}", tags=["Verification"])
def verify_diploma_json(
    serial_number: str,
    matricule: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """JSON API for diploma verification, protected by the student matricule."""
    diploma = db.query(Diploma).filter(Diploma.serial_number == serial_number).first()
    if not diploma:
        return JSONResponse({"valid": False, "message": "Diplôme non trouvé dans la base de données"})

    student = diploma.student
    if not (matricule or "").strip():
        return JSONResponse(
            {"valid": False, "message": "Le matricule de l'étudiant est requis."},
            status_code=400,
        )
    if not _matricule_matches(matricule, student.matricule):
        return JSONResponse(
            {"valid": False, "message": "Matricule incorrect."},
            status_code=403,
        )
    spec     = diploma.speciality
    template = diploma.template

    _, qr_payload = _ensure_qr_and_payload(diploma, db)

    scan = QRCodeScan(
        id=str(uuid.uuid4()),
        diploma_id=diploma.id,
        scan_result="VALID",
    )
    db.add(scan)
    db.commit()

    # Build photo URL if available
    photo_url = None
    if student.photo_path and os.path.exists(student.photo_path):
        photo_filename = Path(student.photo_path).name
        photo_url = f"/media/photos/{photo_filename}"

    gender_val = qr_payload.get("sexe") or getattr(student, "gender", None) or "Non renseigné"

    return {
        "valid": True,
        "diploma": {
            "serial_number": diploma.serial_number,
            "status": diploma.status.value,
            "matricule": student.matricule,
            "student_name": f"{student.last_name} {student.first_name}",
            "gender": gender_val,
            "sexe": gender_val,
            "birth_date": str(student.birth_date),
            "birth_place": student.birth_place,
            "nationality": student.nationality or "Gabonaise",
            "student_photo_url": photo_url,
            "filiere": diploma.filiere or _filiere_for_speciality(spec),
            "speciality": diploma.option_name or (spec.name if spec else ""),
            "level": template.level.value if template else "",
            "mention": diploma.mention.value,
            "gpa_score": diploma.gpa_score,
            "obtention_date": str(diploma.obtention_date),
            "academic_year": diploma.academic_year,
            "institution": "Institut Supérieur des Technologies (IST)",
            "qrcode_url": f"/media/qrcodes/{diploma.id}_qr.png",
        },
        "qr_payload": qr_payload,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/dashboard", response_model=schemas.DashboardStats, tags=["Dashboard"])
def dashboard(
    db: Session = Depends(get_db),
    _: User = Depends(_get_current_user),
):
    from sqlalchemy import func
    total_students = db.query(func.count(Student.id)).scalar() or 0
    total_diplomas = db.query(func.count(Diploma.id)).scalar() or 0

    def count_status(s):
        return db.query(func.count(Diploma.id)).filter(Diploma.status == s).scalar() or 0

    return schemas.DashboardStats(
        total_students=total_students,
        total_diplomas=total_diplomas,
        diplomas_brouillon=count_status(DiplomaStatus.BROUILLON),
        diplomas_valides=count_status(DiplomaStatus.VALIDE),
        diplomas_imprimes=count_status(DiplomaStatus.IMPRIME),
        diplomas_remis=count_status(DiplomaStatus.REMIS),
        recent_students=db.query(Student).order_by(Student.created_at.desc()).limit(5).all(),
        recent_diplomas=db.query(Diploma).order_by(Diploma.created_at.desc()).limit(5).all(),
    )


# ══════════════════════════════════════════════════════════════════════════════
#  ADMIN — BASE DE DONNÉES CLOUD (SUPABASE / POSTGRESQL)
# ══════════════════════════════════════════════════════════════════════════════

def _validate_db_url_scheme(raw_url: str) -> str:
    url = str(raw_url or "").strip()
    if not url:
        raise HTTPException(400, "L'URL de la base de données Supabase est obligatoire.")
    if not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://", "sqlite:///")):
        raise HTTPException(
            400,
            "Format d'URL invalide. Utilisez une URI PostgreSQL Supabase commençant par postgresql:// ou postgres://.",
        )
    return normalize_database_url(url)


@app.get("/api/v1/admin/database/status", tags=["Admin BDD"])
def get_database_status(
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Retourne l'état de la base active, les compteurs et la configuration Supabase (masquée)."""
    saved = load_saved_supabase_config()
    saved_url = str(saved.get("db_url") or "").strip()
    counts = {
        "users": db.query(func.count(User.id)).scalar() or 0,
        "specialities": db.query(func.count(Speciality.id)).scalar() or 0,
        "diploma_templates": db.query(func.count(DiplomaTemplate.id)).scalar() or 0,
        "students": db.query(func.count(Student.id)).scalar() or 0,
        "diplomas": db.query(func.count(Diploma.id)).scalar() or 0,
    }
    return {
        "backend": DATABASE_BACKEND,
        "active_url_masked": mask_database_url(DATABASE_URL),
        "env_override": DB_ENV_OVERRIDE,
        "counts": counts,
        "supabase_config": {
            "enabled": bool(saved.get("enabled", False)),
            "db_url_masked": mask_database_url(saved_url),
            "has_db_url": bool(saved_url),
            "supabase_url": str(saved.get("supabase_url") or os.getenv("SUPABASE_URL") or ""),
            "storage_bucket": str(saved.get("storage_bucket") or os.getenv("SUPABASE_STORAGE_BUCKET") or "ist-media"),
            "has_anon_key": bool(saved.get("anon_key") or os.getenv("SUPABASE_ANON_KEY")),
            "has_service_role_key": bool(saved.get("service_role_key") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")),
        },
    }


@app.post("/api/v1/admin/database/test", tags=["Admin BDD"])
def test_supabase_connection(
    body: schemas.SupabaseTestInput,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
):
    """Teste la connectivité vers une base PostgreSQL Supabase sans modifier la base active."""
    normalized = _validate_db_url_scheme(body.db_url)
    test_engine = None
    t0 = time.perf_counter()
    try:
        test_engine = build_engine_for_url(normalized)
        with test_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version_str = "SQLite"
            if "postgresql" in normalized:
                version_row = conn.execute(text("SELECT version()")).scalar()
                version_str = str(version_row or "PostgreSQL").split(",")[0]
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        existing_tables = sorted(inspect(test_engine).get_table_names())
        return {
            "ok": True,
            "backend": detect_database_backend(normalized),
            "url_masked": mask_database_url(normalized),
            "version": version_str,
            "latency_ms": latency_ms,
            "existing_tables": existing_tables,
        }
    except Exception as exc:
        raise HTTPException(
            400,
            f"Connexion impossible à Supabase / PostgreSQL : {exc}",
        )
    finally:
        if test_engine is not None:
            test_engine.dispose()


@app.put("/api/v1/admin/database/config", tags=["Admin BDD"])
def save_supabase_config(
    body: schemas.SupabaseConfigInput,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Enregistre la configuration Supabase de façon persistante (protégée par mot de passe admin)."""
    if not body.password or not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe administrateur incorrect.",
        )

    existing = load_saved_supabase_config()
    raw_db_url = body.db_url.strip() or str(existing.get("db_url") or "").strip()
    normalized = _validate_db_url_scheme(raw_db_url)

    data = {
        "db_url": normalized,
        "supabase_url": (body.supabase_url or "").strip(),
        "anon_key": (body.anon_key or "").strip() or str(existing.get("anon_key") or ""),
        "service_role_key": (body.service_role_key or "").strip() or str(existing.get("service_role_key") or ""),
        "storage_bucket": (body.storage_bucket or "ist-media").strip() or "ist-media",
        "enabled": bool(body.enabled),
        "updated_at": datetime.utcnow().isoformat(),
    }
    cfg_path = supabase_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Audit log sans jamais stocker de mot de passe ou de clé secrète
    db.add(AuditLog(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        action="UPDATE_SUPABASE_CONFIG",
        table_name="system_config",
        record_id="supabase",
        new_values=json.dumps({
            "backend": detect_database_backend(normalized),
            "supabase_url": data["supabase_url"],
            "storage_bucket": data["storage_bucket"],
            "enabled": data["enabled"],
        }, ensure_ascii=False),
    ))
    db.commit()

    return {
        "saved": True,
        "active_on_restart": True,
        "db_url_masked": mask_database_url(normalized),
        "env_override": DB_ENV_OVERRIDE,
        "message": (
            "Configuration Supabase enregistrée. Elle sera active au prochain redémarrage du serveur."
            + (" (Attention : une variable d'environnement DATABASE_URL/SUPABASE_DB_URL est prioritaire.)" if DB_ENV_OVERRIDE else "")
        ),
    }


@app.post("/api/v1/admin/database/migrate-to-supabase", tags=["Admin BDD"])
def migrate_database_to_supabase(
    body: schemas.SupabaseConfigInput,
    current_user: User = Depends(_require_role(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Migre toutes les tables de la base active vers une base cloud Supabase / PostgreSQL
    de façon idempotente (merge par clé primaire, sans écraser la base source).
    """
    if not body.password or not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mot de passe administrateur incorrect.",
        )

    existing = load_saved_supabase_config()
    raw_db_url = body.db_url.strip() or str(existing.get("db_url") or "").strip()
    target_url = _validate_db_url_scheme(raw_db_url)
    if target_url == DATABASE_URL:
        raise HTTPException(400, "La base cible est identique à la base active.")

    migration_order = (
        User,
        Speciality,
        DiplomaTemplate,
        Student,
        Diploma,
        QRCodeScan,
        AuditLog,
    )
    target_engine = None
    target_db = None
    migrated_counts: dict[str, int] = {}

    try:
        target_engine = build_engine_for_url(target_url)
        Base.metadata.create_all(bind=target_engine)
        TargetSession = sessionmaker(autocommit=False, autoflush=False, bind=target_engine)
        target_db = TargetSession()

        for model in migration_order:
            table_name = model.__tablename__
            rows = db.query(model).all()
            cols = [col.name for col in model.__table__.columns]
            for obj in rows:
                row_data = {col: getattr(obj, col) for col in cols}
                target_db.merge(model(**row_data))
            target_db.commit()
            migrated_counts[table_name] = len(rows)

        total_records = sum(migrated_counts.values())
        db.add(AuditLog(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            action="MIGRATE_TO_SUPABASE",
            table_name="system_config",
            record_id="supabase",
            new_values=json.dumps({
                "target_backend": detect_database_backend(target_url),
                "migrated_counts": migrated_counts,
                "total_records": total_records,
            }, ensure_ascii=False),
        ))
        db.commit()

        return {
            "ok": True,
            "message": f"Migration vers Supabase terminée ({total_records} enregistrement(s) copié(s)).",
            "target_url_masked": mask_database_url(target_url),
            "migrated_counts": migrated_counts,
            "total_records": total_records,
        }
    except HTTPException:
        raise
    except Exception as exc:
        if target_db is not None:
            target_db.rollback()
        raise HTTPException(
            500,
            f"Échec de la migration vers Supabase : {exc}",
        )
    finally:
        if target_db is not None:
            target_db.close()
        if target_engine is not None:
            target_engine.dispose()


# ── Health check ───────────────────────────────────────────────────────────────
HEALTH_PAYLOAD = {"status": "ok", "app": "IST Diploma Management API", "version": "1.0.0"}


@app.get("/", tags=["Health"])
def root():
    return HEALTH_PAYLOAD


@app.get("/api/v1/health", tags=["Health"])
def health():
    return {
        **HEALTH_PAYLOAD,
        "public_url": VERIFY_BASE_URL,
        "database": "postgresql" if "postgresql" in DATABASE_URL else "sqlite",
        "database_backend": DATABASE_BACKEND,
        "vercel": bool(os.getenv("VERCEL")),
    }


# ── Site web public (page de vérification) servi à la racine du domaine ───────────
# En production (ist-ga.com), WEB_DIST_DIR pointe vers le build Vite du dossier
# web/. La racine "/" affiche alors la page de vérification au lieu du JSON de santé.
_web_dist_env = os.environ.get("WEB_DIST_DIR")
WEB_DIST_DIR = Path(_web_dist_env) if _web_dist_env else None

if WEB_DIST_DIR and (WEB_DIST_DIR / "index.html").exists():
    app.router.routes = [
        route for route in app.router.routes
        if not (getattr(route, "path", None) == "/" and getattr(route, "name", "") == "root")
    ]
    app.mount("/", StaticFiles(directory=str(WEB_DIST_DIR), html=True), name="web")
