import os
import json
import base64
import hashlib
import qrcode
from datetime import datetime
from io import BytesIO
from cryptography.fernet import Fernet
from urllib.parse import quote

def _enum_value(v) -> str:
    """Normalize an Enum instance or raw string like 'Mention.BIEN' to its plain value."""
    if v is None:
        return ""
    val = v.value if hasattr(v, "value") else str(v)
    if "." in val:
        val = val.split(".")[-1]
    return val.strip()


def _load_or_create_fernet_key() -> bytes:
    """Load FERNET_KEY from env, or persist one in MEDIA_DIR (or /tmp on Vercel)."""
    env_key = os.getenv("FERNET_KEY")
    if env_key:
        return env_key.encode() if isinstance(env_key, str) else env_key

    import tempfile
    from pathlib import Path
    if os.environ.get("MEDIA_DIR"):
        base_dir = Path(os.environ["MEDIA_DIR"])
    elif os.environ.get("VERCEL"):
        base_dir = Path(tempfile.gettempdir()) / "ist_media"
    else:
        base_dir = Path(__file__).resolve().parent.parent.parent
    key_file = base_dir / ".fernet_key"
    try:
        if key_file.exists():
            stored = key_file.read_bytes().strip()
            if stored:
                return stored
        key = Fernet.generate_key()
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_bytes(key)
        return key
    except OSError:
        return Fernet.generate_key()


_FERNET_KEY = _load_or_create_fernet_key()
_fernet = Fernet(_FERNET_KEY)


# ── Server base URL for verification (configurable) ─────────────────────────
# En production : https://ist-ga.com (variable d'environnement VERIFY_BASE_URL).
_default_verify_url = "https://ist-ga.com" if os.getenv("VERCEL") else "http://127.0.0.1:8000"
VERIFY_BASE_URL = os.getenv("VERIFY_BASE_URL", _default_verify_url).strip().rstrip("/")


def encrypt_data(data: dict) -> str:
    """Encrypt a dict to a base64 Fernet token string."""
    json_bytes = json.dumps(
        data,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    encrypted = _fernet.encrypt(json_bytes)
    return encrypted.decode("utf-8")


def decrypt_data(token: str) -> dict:
    """Decrypt a Fernet token string back to a dict."""
    decrypted = _fernet.decrypt(token.encode("utf-8"))
    return json.loads(decrypted.decode("utf-8"))


def hash_file(path: str) -> str:
    """Return SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_qr_image(text: str, error_correction):
    qr = qrcode.QRCode(
        version=None,
        error_correction=error_correction,
        box_size=10,
        border=4,
    )
    qr.add_data(text)
    qr.make(fit=True)
    return qr.make_image(fill_color="#0A1F3F", back_color="white").convert("RGB")


def generate_qrcode(
    data: dict,
    output_path: str,
    logo_path: str | None = None,
    token: str | None = None,
) -> str:
    """
    Generate a plain QR code PNG that encodes a verification URL.
    The QR code is simple — NO logo, NO photo embedded.
    Automatically falls back to lower error correction or a compact token
    if the payload exceeds QR Version 40 capacity.
    """
    serial = data.get("serial", "unknown")
    base_url = f"{VERIFY_BASE_URL}/verify/{serial}"

    candidates = []
    if token:
        candidates.append((f"{base_url}?t={quote(token, safe='')}", qrcode.constants.ERROR_CORRECT_M))
        candidates.append((f"{base_url}?t={quote(token, safe='')}", qrcode.constants.ERROR_CORRECT_L))
        # Compact token fallback (keep essential verification fields: serial, matricule, sexe, student, diploma)
        compact_data = {
            "v": data.get("v", "1.1"),
            "serial": serial,
            "matricule": data.get("matricule"),
            "sexe": data.get("sexe"),
            "student": data.get("student"),
            "diploma": {
                k: v for k, v in (data.get("diploma") or {}).items()
                if k != "full_title" and v is not None
            },
        }
        compact_token = encrypt_data(compact_data)
        candidates.append((f"{base_url}?t={quote(compact_token, safe='')}", qrcode.constants.ERROR_CORRECT_L))
    candidates.append((base_url, qrcode.constants.ERROR_CORRECT_M))

    img = None
    last_exc = None
    for url_text, ec in candidates:
        try:
            img = _build_qr_image(url_text, ec)
            break
        except (ValueError, qrcode.exceptions.DataOverflowError) as exc:
            last_exc = exc
            continue

    if img is None:
        raise last_exc or ValueError("Impossible de générer le QR code.")

    # Write PNG to output_path
    parent_dir = os.path.dirname(output_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    img.save(output_path)
    return output_path


def _filiere_from_speciality(speciality) -> str:
    if not speciality:
        return "Informatique"
    dept = (getattr(speciality, "department", "") or "").lower()
    code = (getattr(speciality, "code", "") or "").upper()
    return (
        "Management"
        if "management" in dept or code in {"MGE", "GFC", "MKT", "GRH", "MPR"}
        else "Informatique"
    )


def _normalize_gender_label(raw_gender) -> str:
    val = _enum_value(raw_gender).strip()
    low = val.lower()
    if low in {"m", "h", "homme", "masculin", "male", "mr"}:
        return "Masculin"
    if low in {"f", "femme", "feminin", "féminin", "female", "mme", "mlle"}:
        return "Féminin"
    return val or "Non renseigné"


def build_qrcode_payload(student, diploma, speciality, template) -> dict:
    """Build the structured payload dict to encode in the QR code."""
    gender_label = _normalize_gender_label(getattr(student, "gender", None))
    matricule_val = (getattr(student, "matricule", None) or "").strip()
    return {
        "v": "1.1",
        "issuer": "IST",
        "serial": diploma.serial_number,
        "matricule": matricule_val,
        "sexe": gender_label,
        "certificate": {
            "kind": "ACTE_DE_REUSSITE",
            "document": "Certificat de validation de formation",
            "status": "VALID",
        },
        "student": {
            "matricule": matricule_val,
            "name": f"{student.last_name} {student.first_name}",
            "birth_date": str(student.birth_date),
            "birth_place": student.birth_place,
            "nationality": student.nationality,
            "gender": gender_label,
            "sexe": gender_label,
        },
        "diploma": {
            "type": _enum_value(template.level) if template else "LICENCE",
            "full_title": template.full_title if template else "",
            "filiere": getattr(diploma, "filiere", None) or _filiere_from_speciality(speciality),
            "speciality": getattr(diploma, "option_name", None) or (
                speciality.name if speciality else ""
            ),
            "mention": _enum_value(diploma.mention),
            "score": diploma.gpa_score,
            "obtention_date": str(diploma.obtention_date),
            "academic_year": diploma.academic_year,
        },
        "biometric": {
            "signature_hash": (
                hash_file(student.biometric_signature_path)
                if getattr(student, "biometric_signature_path", None)
                and os.path.exists(student.biometric_signature_path)
                else None
            ),
            "photo_hash": (
                hash_file(student.photo_path)
                if student.photo_path and os.path.exists(student.photo_path)
                else None
            ),
        },
        "physical_signature": {
            "signature_hash": (
                hash_file(student.physical_signature_path)
                if getattr(student, "physical_signature_path", None)
                and os.path.exists(student.physical_signature_path)
                else (
                    hash_file(student.signature_path)
                    if getattr(student, "signature_path", None)
                    and os.path.exists(student.signature_path)
                    else None
                )
            ),
        },
        "verify_url": f"{VERIFY_BASE_URL}/verify/{diploma.serial_number}",
        "issued_at": datetime.utcnow().isoformat() + "Z",
    }
