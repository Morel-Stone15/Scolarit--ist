import gzip
import json
import re
import unicodedata
import zipfile
from datetime import date, datetime
from pathlib import Path


FIELD_ALIASES = {
    "last_name": (
        "nom de famille",
        "noms de famille",
        "noms",
        "nom",
        "lastname",
        "last name",
        "surname",
        "family name",
    ),
    "first_name": (
        "prenoms",
        "prenom",
        "firstname",
        "first name",
        "given name",
        "given names",
    ),
    "full_name": (
        "noms et prenoms",
        "nom et prenoms",
        "nom et prenom",
        "noms prenoms",
        "nom prenoms",
        "nom prenom",
        "nom complet",
        "fullname",
        "full name",
        "student name",
        "identite",
    ),
    "gender": ("sexe", "genre", "gender", "sex"),
    "birth_date": (
        "date de naissance",
        "date naissance",
        "birth date",
        "birthdate",
        "date of birth",
        "dob",
        "ne le",
        "nee le",
    ),
    "birth_place": (
        "ville de naissance",
        "lieu de naissance",
        "ville naissance",
        "lieu naissance",
        "birth place",
        "birthplace",
        "place of birth",
        "city of birth",
        "ne a",
        "nee a",
    ),
    "nationality": ("nationalite", "citoyennete", "nationality", "citizenship"),
    "mention": (
        "mention du jury",
        "mention",
        "honors",
        "honours",
        "appreciation",
    ),
    "diploma_type": (
        "type de diplome",
        "type diplome",
        "nature du diplome",
        "intitule du diplome",
        "diploma type",
        "diploma level",
        "diplome",
        "niveau du diplome",
        "niveau",
        "degree",
        "level",
        "template",
        "modele",
    ),
    "matricule": (
        "numero de matricule",
        "no matricule",
        "n matricule",
        "matricule",
        "student id",
    ),
    "speciality": ("specialite", "speciality", "specialty", "specialisation", "major"),
    "filiere": ("filiere", "departement", "department", "track", "branch"),
    "option": ("option de diplome", "option", "parcours"),
    "obtention_date": (
        "date d obtention",
        "date obtention",
        "date de deliberation",
        "date deliberation",
        "date de delivrance",
        "obtention date",
        "graduation date",
        "issue date",
    ),
    "academic_year": (
        "annee academique",
        "annee scolaire",
        "academic year",
        "promotion",
    ),
    "gpa": ("moyenne generale", "moyenne", "note finale", "note", "gpa score", "gpa", "score"),
    "cin_number": ("numero cni", "cni", "cin", "cin number", "numero identite"),
    "email": ("email", "e mail", "adresse email", "mail", "courriel"),
    "phone": ("telephone", "tel", "phone", "mobile"),
}

FRENCH_MONTHS = {
    "janvier": 1,
    "janv": 1,
    "fevrier": 2,
    "fevr": 2,
    "mars": 3,
    "avril": 4,
    "avr": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "juil": 7,
    "aout": 8,
    "septembre": 9,
    "sept": 9,
    "octobre": 10,
    "oct": 10,
    "novembre": 11,
    "nov": 11,
    "decembre": 12,
    "dec": 12,
}

MENTION_LABELS = {
    "PASSABLE": "Passable",
    "ASSEZ_BIEN": "Assez Bien",
    "BIEN": "Bien",
    "TRES_BIEN": "Très Bien",
    "FELICITATIONS": "Félicitations du Jury",
}

DIPLOMA_TYPE_LABELS = {
    "DUT": "DUT",
    "LICENCE": "Licence",
    "MASTER": "Master Professionnel",
    "DOCTORAT": "Doctorat",
    "BTS": "BTS",
    "INGENIEUR": "Ingénieur",
    "MANAGEMENT": "Management",
}

# Clés connues pouvant encapsuler une liste de diplômes / étudiants dans un JSON
COLLECTION_KEYS = (
    "records",
    "data",
    "items",
    "results",
    "diplomas",
    "diplomes",
    "students",
    "etudiants",
    "laureats",
    "graduates",
    "candidats",
    "entries",
    "liste",
    "list",
)

# Sous-objets imbriqués à aplatir dans un enregistrement JSON
NESTED_OBJECT_KEYS = (
    "student",
    "etudiant",
    "identity",
    "identite",
    "person",
    "personne",
    "candidate",
    "candidat",
    "diploma",
    "diplome",
    "degree",
    "academic",
    "details",
)


def _normalize(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("’", "'").replace("`", "'")
    # Remplace les séparateurs camelCase par des espaces
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _normalize_with_map(value: str):
    normalized = []
    source_indexes = []
    pending_space = False
    for index, char in enumerate(value):
        decomposed = unicodedata.normalize("NFKD", char)
        cleaned = "".join(item for item in decomposed if not unicodedata.combining(item))
        cleaned = cleaned.replace("’", " ").replace("'", " ").lower()
        if cleaned.isspace():
            pending_space = bool(normalized)
            continue
        if pending_space:
            normalized.append(" ")
            source_indexes.append(index)
            pending_space = False
        for item in cleaned:
            normalized.append(item)
            source_indexes.append(index)
    return "".join(normalized), source_indexes


def normalize_text(value) -> str:
    return _normalize(value)


def normalize_gender(value) -> str:
    raw = str(value or "").strip().replace("�", "é")
    if not raw:
        return ""
    norm = _normalize(raw)
    if norm in {"m", "h", "homme", "masculin", "male", "garcon", "mr"}:
        return "Masculin"
    if norm in {"f", "femme", "feminin", "female", "fille", "mme", "mlle"}:
        return "Féminin"
    return raw


def normalize_mention(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    norm = _normalize(raw)
    aliases = {
        "passable": "PASSABLE",
        "pas": "PASSABLE",
        "p": "PASSABLE",
        "assez bien": "ASSEZ_BIEN",
        "asez bien": "ASSEZ_BIEN",
        "ab": "ASSEZ_BIEN",
        "bien": "BIEN",
        "b": "BIEN",
        "tres bien": "TRES_BIEN",
        "tb": "TRES_BIEN",
        "felicitations du jury": "FELICITATIONS",
        "felicitations": "FELICITATIONS",
        "f": "FELICITATIONS",
    }
    return aliases.get(norm, raw)


def normalize_diploma_type(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    norm = _normalize(raw)
    direct = {
        "dut": "DUT",
        "diplome universitaire de technologie": "DUT",
        "diplome universitaire technologie": "DUT",
        "licence": "LICENCE",
        "licence pro": "LICENCE",
        "licence professionnelle": "LICENCE",
        "diplome de licence": "LICENCE",
        "diplome national de licence": "LICENCE",
        "bachelor": "LICENCE",
        "bac 3": "LICENCE",
        "l3": "LICENCE",
        "master": "MASTER",
        "master pro": "MASTER",
        "master professionnel": "MASTER",
        "diplome de master": "MASTER",
        "diplome national de master": "MASTER",
        "diplome de master professionnel": "MASTER",
        "bac 5": "MASTER",
        "m2": "MASTER",
        "doctorat": "DOCTORAT",
        "diplome de doctorat": "DOCTORAT",
        "diplome national de doctorat": "DOCTORAT",
        "phd": "DOCTORAT",
        "these": "DOCTORAT",
        "bts": "BTS",
        "brevet de technicien superieur": "BTS",
        "bac 2": "BTS",
        "ingenieur": "INGENIEUR",
        "diplome d ingenieur": "INGENIEUR",
        "diplome ingenieur": "INGENIEUR",
        "ingenieur d etat": "INGENIEUR",
        "management": "MANAGEMENT",
        "diplome de management": "MANAGEMENT",
        "mba": "MANAGEMENT",
    }
    if norm in direct:
        return direct[norm]
    if "doctorat" in norm or "phd" in norm:
        return "DOCTORAT"
    if "ingenieur" in norm:
        return "INGENIEUR"
    if "management" in norm or "mba" in norm:
        return "MANAGEMENT"
    if "master" in norm:
        return "MASTER"
    if "licence" in norm or "bachelor" in norm:
        return "LICENCE"
    if "dut" in norm or "universitaire de technologie" in norm:
        return "DUT"
    if "bts" in norm or "technicien superieur" in norm:
        return "BTS"
    return raw


def normalize_date(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    if not text:
        return ""
    # Supprime l'heure éventuelle dans une date ISO (ex: 2001-05-15T00:00:00)
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})[T ]", text)
    if iso_match:
        return iso_match.group(1)

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Format français texte (ex: "15 mai 2001" ou "1er janvier 2000")
    norm = _normalize(text)
    fr_match = re.match(r"^(\d{1,2})(?:er)?\s+([a-z]+)\s+(\d{4})$", norm)
    if fr_match:
        day = int(fr_match.group(1))
        month = FRENCH_MONTHS.get(fr_match.group(2))
        year = int(fr_match.group(3))
        if month:
            try:
                return date(year, month, day).strftime("%Y-%m-%d")
            except ValueError:
                pass
    return text


def _clean_text_value(value) -> str:
    if value is None:
        return ""
    text = str(value).replace("\ufffd", "é").strip()
    return re.sub(r"\s+", " ", text)


def _title(value) -> str:
    text = _clean_text_value(value)
    return text.title() if text else ""


def _split_full_name(full_name: str):
    parts = _clean_text_value(full_name).split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    # Si un ou plusieurs mots en début sont en MAJUSCULES, on les prend comme nom
    upper_count = 0
    for word in parts:
        if word.isupper() and len(word) > 1:
            upper_count += 1
        else:
            break
    if 0 < upper_count < len(parts):
        return " ".join(parts[:upper_count]), " ".join(parts[upper_count:])
    return parts[0], " ".join(parts[1:])


def _build_alias_lookup() -> dict:
    lookup = {}
    for canonical, aliases in FIELD_ALIASES.items():
        lookup[_normalize(canonical)] = canonical
        for alias in aliases:
            lookup[_normalize(alias)] = canonical
    return lookup


_ALIAS_LOOKUP = _build_alias_lookup()


def _finalize_record(raw: dict) -> dict:
    result = {}

    last_name = _clean_text_value(raw.get("last_name"))
    first_name = _clean_text_value(raw.get("first_name"))
    full_name = _clean_text_value(raw.get("full_name"))
    if full_name:
        if _normalize(last_name) == _normalize(full_name):
            last_name = ""
        if _normalize(first_name) == _normalize(full_name):
            first_name = ""
    if (not last_name or not first_name) and full_name:
        split_last, split_first = _split_full_name(full_name)
        if not last_name:
            last_name = split_last
        if not first_name:
            first_name = split_first

    if last_name:
        result["last_name"] = last_name.upper()
    if first_name:
        result["first_name"] = _title(first_name)

    gender = normalize_gender(raw.get("gender"))
    if gender:
        result["gender"] = gender

    birth_date = normalize_date(raw.get("birth_date"))
    if birth_date:
        result["birth_date"] = birth_date

    birth_place = _title(raw.get("birth_place"))
    if birth_place:
        result["birth_place"] = birth_place

    nationality = _title(raw.get("nationality"))
    if nationality:
        result["nationality"] = nationality

    mention = normalize_mention(raw.get("mention"))
    if mention:
        result["mention"] = mention

    diploma_type = normalize_diploma_type(raw.get("diploma_type"))
    if diploma_type:
        result["diploma_type"] = diploma_type

    matricule = _clean_text_value(raw.get("matricule"))
    if matricule:
        result["matricule"] = matricule.upper()

    speciality = _title(raw.get("speciality"))
    if speciality:
        result["speciality"] = speciality

    filiere = _clean_text_value(raw.get("filiere"))
    if filiere:
        result["filiere"] = _clean_text_value(filiere)

    option = _title(raw.get("option"))
    if option:
        result["option"] = option

    obtention_date = normalize_date(raw.get("obtention_date"))
    if obtention_date:
        result["obtention_date"] = obtention_date

    academic_year = _clean_text_value(raw.get("academic_year")).replace(" ", "")
    if academic_year:
        result["academic_year"] = academic_year

    gpa = _clean_text_value(raw.get("gpa"))
    if gpa:
        result["gpa"] = gpa.replace(",", ".")

    for optional_key in ("cin_number", "email", "phone"):
        val = _clean_text_value(raw.get(optional_key))
        if val:
            result[optional_key] = val

    return result


def _flatten_json_record(obj: dict) -> dict:
    """Extrait les champs connus d'un objet JSON, y compris les sous-objets imbriqués."""
    extracted = {}

    def ingest_dict(mapping: dict):
        for key, value in mapping.items():
            if value is None:
                continue
            if isinstance(value, dict):
                norm_k = _normalize(key)
                if norm_k in NESTED_OBJECT_KEYS or norm_k not in _ALIAS_LOOKUP:
                    ingest_dict(value)
                continue
            if isinstance(value, list):
                continue
            norm_k = _normalize(key)
            canonical = _ALIAS_LOOKUP.get(norm_k)
            if canonical and canonical not in extracted:
                val_str = str(value).strip()
                if val_str:
                    extracted[canonical] = value

    # D'abord les champs de premier niveau
    for key, value in obj.items():
        if value is None or isinstance(value, (dict, list)):
            continue
        canonical = _ALIAS_LOOKUP.get(_normalize(key))
        if canonical and canonical not in extracted:
            val_str = str(value).strip()
            if val_str:
                extracted[canonical] = value

    # Puis les sous-objets imbriqués (student, diploma, etc.)
    for key, value in obj.items():
        if isinstance(value, dict):
            norm_parent = _normalize(key)
            ingest_dict(value)
            # Format QR/API: {"diploma": {"type": "LICENCE"}}
            if norm_parent in {"diploma", "diplome", "degree"} and "diploma_type" not in extracted:
                for sub_k, sub_v in value.items():
                    if _normalize(sub_k) == "type" and sub_v is not None and str(sub_v).strip():
                        extracted["diploma_type"] = sub_v
                        break

    return _finalize_record(extracted)


def _extract_from_ist_backup_tables(tables: dict) -> list:
    """Décompresse un export JSON de sauvegarde IST (`{\"tables\": {...}}`)."""
    students = {
        row["id"]: row
        for row in tables.get("students", [])
        if isinstance(row, dict) and row.get("id")
    }
    specs = {
        row["id"]: row
        for row in tables.get("specialities", [])
        if isinstance(row, dict) and row.get("id")
    }
    templates = {
        row["id"]: row
        for row in tables.get("diploma_templates", [])
        if isinstance(row, dict) and row.get("id")
    }
    diplomas = tables.get("diplomas", [])
    records = []

    if isinstance(diplomas, list) and diplomas:
        for dip in diplomas:
            if not isinstance(dip, dict):
                continue
            st = students.get(dip.get("student_id"), {})
            sp = specs.get(dip.get("speciality_id"), {})
            tpl = templates.get(dip.get("template_id"), {})
            merged = {
                "last_name": st.get("last_name"),
                "first_name": st.get("first_name"),
                "gender": st.get("gender"),
                "birth_date": st.get("birth_date"),
                "birth_place": st.get("birth_place"),
                "nationality": st.get("nationality"),
                "matricule": st.get("matricule"),
                "cin_number": st.get("cin_number"),
                "email": st.get("email"),
                "phone": st.get("phone"),
                "speciality": sp.get("name"),
                "filiere": dip.get("filiere"),
                "option": dip.get("option_name"),
                "mention": dip.get("mention"),
                "diploma_type": tpl.get("level") or tpl.get("name"),
                "obtention_date": dip.get("obtention_date"),
                "academic_year": dip.get("academic_year"),
                "gpa": dip.get("gpa_score"),
            }
            rec = _finalize_record(merged)
            if rec:
                records.append(rec)
    elif students:
        for st in students.values():
            sp = specs.get(st.get("speciality_id"), {})
            rec = _finalize_record({
                "last_name": st.get("last_name"),
                "first_name": st.get("first_name"),
                "gender": st.get("gender"),
                "birth_date": st.get("birth_date"),
                "birth_place": st.get("birth_place"),
                "nationality": st.get("nationality"),
                "matricule": st.get("matricule"),
                "speciality": sp.get("name"),
                "cin_number": st.get("cin_number"),
                "email": st.get("email"),
                "phone": st.get("phone"),
            })
            if rec:
                records.append(rec)
    return records


def _has_useful_identity(record: dict) -> bool:
    return bool(
        record.get("last_name")
        or record.get("first_name")
        or record.get("diploma_type")
        or record.get("matricule")
    )


def parse_json_payload(data) -> list:
    """
    Décompresse / déplie n'importe quelle structure JSON en une liste
    d'enregistrements normalisés prêts à créer des diplômes.
    """
    if isinstance(data, list):
        records = []
        for item in data:
            if isinstance(item, dict):
                rec = _flatten_json_record(item)
                if _has_useful_identity(rec):
                    records.append(rec)
            elif isinstance(item, list):
                records.extend(parse_json_payload(item))
        return records

    if isinstance(data, dict):
        # Format de sauvegarde IST: {"tables": {"students": [...], "diplomas": [...]}}
        if isinstance(data.get("tables"), dict):
            backup_records = _extract_from_ist_backup_tables(data["tables"])
            if backup_records:
                return backup_records

        # Essaye d'abord de voir si l'objet est directement un enregistrement
        direct = _flatten_json_record(data)
        if direct.get("last_name") and (
            direct.get("birth_date") or direct.get("diploma_type") or direct.get("mention")
        ):
            return [direct]

        # Sinon cherche une collection connue
        for key, value in data.items():
            if _normalize(key) in COLLECTION_KEYS and isinstance(value, list):
                found = parse_json_payload(value)
                if found:
                    return found

        # Dernier recours : toute liste contenant des dicts
        for value in data.values():
            if isinstance(value, list) and value and any(isinstance(x, dict) for x in value):
                found = parse_json_payload(value)
                if found:
                    return found

        # Ou un sous-objet unique
        for value in data.values():
            if isinstance(value, dict):
                found = parse_json_payload(value)
                if found:
                    return found

        return [direct] if _has_useful_identity(direct) else []

    return []


def _decode_json_bytes(raw: bytes):
    last_error = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            return json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            last_error = exc
    raise ValueError(f"Fichier JSON invalide ou encodage non supporté : {last_error}")


def _parse_json_file(path: Path) -> list:
    data = _decode_json_bytes(path.read_bytes())
    records = parse_json_payload(data)
    if not records:
        raise ValueError("Le fichier JSON ne contient aucun enregistrement exploitable.")
    return records


def _parse_gzip_json(path: Path) -> list:
    raw = gzip.decompress(path.read_bytes())
    data = _decode_json_bytes(raw)
    records = parse_json_payload(data)
    if not records:
        raise ValueError("L'archive GZ ne contient aucun enregistrement JSON exploitable.")
    return records


def _parse_zip_json(path: Path) -> list:
    records = []
    with zipfile.ZipFile(path, "r") as archive:
        json_names = [
            name
            for name in archive.namelist()
            if name.lower().endswith(".json") and not name.startswith("__MACOSX/")
        ]
        if not json_names:
            raise ValueError("L'archive ZIP ne contient aucun fichier .json.")
        for name in json_names:
            raw = archive.read(name)
            data = _decode_json_bytes(raw)
            records.extend(parse_json_payload(data))
    if not records:
        raise ValueError("Aucun enregistrement exploitable trouvé dans les fichiers JSON du ZIP.")
    return records


def _parse_excel(path: Path) -> list:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        records = []
        text_parts = []

        for sheet in workbook.worksheets:
            rows = [
                ["" if cell is None else cell for cell in row]
                for row in sheet.iter_rows(values_only=True)
            ]
            # Détecter une ligne d'en-tête tabulaire (au moins 2 colonnes connues)
            header_idx = None
            header_map = {}
            for idx, row in enumerate(rows[:10]):
                candidate = {}
                for col_idx, cell in enumerate(row):
                    norm = _normalize(cell)
                    canonical = _ALIAS_LOOKUP.get(norm)
                    if canonical and col_idx not in candidate:
                        candidate[col_idx] = canonical
                if len(candidate) >= 2:
                    header_idx = idx
                    header_map = candidate
                    break

            if header_idx is not None:
                for row in rows[header_idx + 1 :]:
                    if not any(str(cell).strip() for cell in row):
                        continue
                    raw = {}
                    for col_idx, canonical in header_map.items():
                        if col_idx < len(row):
                            val = row[col_idx]
                            if val is not None and str(val).strip() != "":
                                raw[canonical] = val
                    rec = _finalize_record(raw)
                    if _has_useful_identity(rec):
                        records.append(rec)
            else:
                for row in rows:
                    text_parts.append(" | ".join("" if v is None else str(v) for v in row))

        if records:
            return records

        flat_text = "\n".join(text_parts)
        parsed = _parse_free_text(flat_text)
        return [parsed] if parsed else []
    finally:
        workbook.close()


def _extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if suffix == ".docx":
        from docx import Document

        document = Document(str(path))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)

    raise ValueError(
        "Format non pris en charge. Utilisez JSON, ZIP/GZ (JSON), PDF, Word (.docx) ou Excel."
    )


def _field_value(text: str, aliases) -> str:
    if not text:
        return ""
    normalized, source_indexes = _normalize_with_map(text)
    if not normalized or not source_indexes:
        return ""
    alias_pattern = "|".join(
        re.escape(_normalize(alias))
        for alias in sorted(aliases, key=len, reverse=True)
    )
    all_aliases = {
        alias
        for field_aliases in FIELD_ALIASES.values()
        for alias in field_aliases
    }
    next_alias_pattern = "|".join(
        re.escape(_normalize(alias))
        for alias in sorted(all_aliases, key=len, reverse=True)
    )
    next_label = rf"(?:\s+)(?:{next_alias_pattern})\s*[:=|\-]"
    pattern = re.compile(
        rf"(?:^|(?<=\s))(?:{alias_pattern})\s*[:=|\-]\s*"
        rf"(.*?)(?=(?:{next_label})|$)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(normalized)
    if not match or match.start(1) >= match.end(1):
        return ""
    end_idx = match.end(1) - 1
    if match.start(1) >= len(source_indexes) or end_idx >= len(source_indexes):
        return ""
    start = source_indexes[match.start(1)]
    end = source_indexes[end_idx] + 1
    return text[start:end].strip(" \n\r\t|;:,")


def _parse_free_text(text: str) -> dict:
    if not text or not text.strip():
        raise ValueError("Le document ne contient aucun texte exploitable.")

    raw = {
        field: _field_value(text, aliases)
        for field, aliases in FIELD_ALIASES.items()
    }
    return _finalize_record(raw)


_FR_MONTH_PATTERN = (
    r"(?:janvier|janv\.?|f[eé]vrier|f[eé]vr\.?|mars|avril|avr\.?|mai|juin|"
    r"juillet|juil\.?|ao[uû]t|septembre|sept\.?|octobre|oct\.?|"
    r"novembre|nov\.?|d[eé]cembre|d[eé]c\.?)"
)

_PV_DATE_RE = re.compile(
    rf"\b(\d{{1,2}})\s*({_FR_MONTH_PATTERN})\s*(\d{{4}})\b",
    re.IGNORECASE,
)

_PV_HEADER_DIPLOMA_RE = re.compile(
    r"au\s+dipl[oô]me\s+(?:de\s+|d['’]\s*)?(.+)$",
    re.IGNORECASE,
)

_PV_FILIERE_RE = re.compile(
    r"^\s*fili[eè]re\s*[:\-]?\s+(.+)$",
    re.IGNORECASE,
)

_PV_OPTION_RE = re.compile(
    r"^\s*(?:option|sp[eé]cialit[eé])\s*[:\-]?\s+(.+)$",
    re.IGNORECASE,
)

_PV_SESSION_RE = re.compile(
    rf"session\s+du\s+(\d{{1,2}}(?:er)?\s+{_FR_MONTH_PATTERN}\s+\d{{4}})(?:\s*\(\s*(\d{{4}}\s*[-/]\s*\d{{4}})\s*\))?",
    re.IGNORECASE,
)

_PV_NOISE_RE = re.compile(
    r"^(?:page\s+\d+\s+sur\s+\d+|minist[eè]re\s+de|et\s+de\s+la\s+recherche|"
    r"scientifique|et\s+du\s+transfert|institut\s+sup[eé]rieur|complexe\s+universitaire|"
    r"bo[iî]te\s+postale|direction\s+g[eé]n[eé]rale|service\s+de\s+la\s+scolarit|"
    r"le\s+directeur|le\s+pr[eé]sident|fait\s+[aà]\s+libreville|[-_–—.\s]+$|\d*[èe]me\s+promotion$|"
    r"nos?\s+noms\s+et\s+pr[eé]noms)",
    re.IGNORECASE,
)

_PV_ROW_START_RE = re.compile(r"^\s*(\d{1,3})\s+(.+)$")

_PV_DECISION_MENTION_MAT_RE = re.compile(
    r"\s+(M|F|H|Masculin|F[eé]minin)\s+"
    r"(?:(Admis[e]?|Ajourn[eé]e?|Refus[eé]e?|Absent[e]?)\s+)?"
    r"(F[eé]licitations(?:\s+du\s+jury)?|Tr[eè]s[\s\-]+Bien|As+ez[\s\-]+Bien|Bien|Passable|Pas)"
    r"\s+([A-Za-z0-9\-/:\s]{3,25})$",
    re.IGNORECASE,
)

_PV_SKIP_DECISION_RE = re.compile(r"^(?:ajourn|refus|absent)", re.IGNORECASE)


def _split_pv_name(full_name: str):
    """Sépare 'BOUCKA MALEKI Hance Junior' en ('BOUCKA MALEKI', 'Hance Junior')."""
    text = _clean_text_value(full_name)
    if not text:
        return "", ""
    parts = text.split()
    if len(parts) == 1:
        return parts[0].upper(), ""
    upper_count = 0
    for idx, word in enumerate(parts):
        letters = re.sub(r"[^A-Za-zÀ-ÖØ-öø-ÿ]", "", word)
        if letters and letters == letters.upper() and len(letters) >= 2:
            upper_count = idx + 1
        elif letters and letters == letters.upper() and len(letters) == 1 and idx > 0:
            upper_count = idx + 1
        else:
            break
    if 0 < upper_count < len(parts):
        return " ".join(parts[:upper_count]).upper(), " ".join(parts[upper_count:])
    if upper_count == len(parts) and len(parts) >= 2:
        return " ".join(parts[:-1]).upper(), parts[-1]
    return parts[0].upper(), " ".join(parts[1:])


def _clean_pv_matricule(raw: str) -> str:
    text = _clean_text_value(raw)
    text = re.sub(r"\s*[:/]\s*", "/", text)
    text = re.sub(r"\s+", "", text)
    return text.upper()


def _clean_pv_place(raw: str) -> str:
    # Rejoins les césures PDF du type "Koulamouto u" -> "Koulamoutou"
    text = _clean_text_value(raw)
    text = re.sub(r"([a-zA-ZÀ-ÿ]{4,})\s+([a-zà-ÿ])$", r"\1\2", text)
    return text.title()


def _update_pv_context(line: str, ctx: dict) -> bool:
    """Met à jour le contexte de section PV (type diplôme, filière, option, session).
    Retourne True si la ligne était une ligne d'en-tête PV."""
    clean = _clean_text_value(line)
    if not clean:
        return False

    matched = False
    dip_m = _PV_HEADER_DIPLOMA_RE.search(clean)
    if dip_m:
        raw_dip = dip_m.group(1)
        dip_type = normalize_diploma_type(raw_dip)
        if dip_type in DIPLOMA_TYPE_LABELS:
            ctx["diploma_type"] = dip_type
            ctx["option"] = ""  # Réinitialise l'option à chaque nouveau PV
            matched = True

    if "proces verbal" in _normalize(clean):
        ctx["in_pv"] = True
        matched = True

    fil_m = _PV_FILIERE_RE.match(clean)
    if fil_m and len(clean) < 160:
        ctx["filiere"] = _clean_text_value(fil_m.group(1))
        ctx["option"] = ""
        matched = True

    opt_m = _PV_OPTION_RE.match(clean)
    if opt_m and len(clean) < 160:
        ctx["option"] = _clean_text_value(opt_m.group(1))
        matched = True

    ses_m = _PV_SESSION_RE.search(clean)
    if ses_m:
        parsed_date = normalize_date(ses_m.group(1))
        if re.match(r"^\d{4}-\d{2}-\d{2}$", parsed_date):
            ctx["obtention_date"] = parsed_date
            year = int(parsed_date[:4])
            ctx["academic_year"] = f"{year - 1}-{year}"
        if ses_m.group(2):
            ctx["academic_year"] = re.sub(r"\s+", "", ses_m.group(2).replace("/", "-"))
        matched = True

    return matched


def _parse_pv_row_text(row_text: str, ctx: dict):
    """Parse une ligne PV aplatie (PDF) ancrée sur date française + sexe + mention."""
    text = _clean_text_value(row_text)
    num_m = _PV_ROW_START_RE.match(text)
    if not num_m:
        return None
    body = num_m.group(2).strip()

    date_m = _PV_DATE_RE.search(body)
    if not date_m:
        return None

    full_name = body[:date_m.start()].strip(" -|")
    if not full_name:
        return None

    birth_date = normalize_date(date_m.group(0))
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", birth_date):
        return None

    after_date = body[date_m.end():].strip()
    tail_m = _PV_DECISION_MENTION_MAT_RE.search(after_date)
    if not tail_m:
        return None

    gender = normalize_gender(tail_m.group(1))
    decision = (tail_m.group(2) or "").strip()
    if decision and _PV_SKIP_DECISION_RE.match(decision):
        return None
    mention = normalize_mention(tail_m.group(3))
    matricule = _clean_pv_matricule(tail_m.group(4))

    place_and_nat = after_date[:tail_m.start()].strip()
    # Dernier mot = nationalité (généralement "Gabonaise", "Congolaise", "Ivoirienne"...)
    pn_parts = place_and_nat.split()
    if len(pn_parts) >= 2:
        nationality = pn_parts[-1].title()
        birth_place = _clean_pv_place(" ".join(pn_parts[:-1]))
    elif len(pn_parts) == 1:
        birth_place = _clean_pv_place(pn_parts[0])
        nationality = "Gabonaise"
    else:
        return None

    last_name, first_name = _split_pv_name(full_name)
    if not last_name:
        return None

    raw = {
        "last_name": last_name,
        "first_name": first_name,
        "gender": gender,
        "birth_date": birth_date,
        "birth_place": birth_place,
        "nationality": nationality,
        "mention": mention,
        "diploma_type": ctx.get("diploma_type", ""),
        "matricule": matricule,
        "filiere": ctx.get("filiere", ""),
        "option": ctx.get("option", ""),
        "speciality": ctx.get("option", "") or ctx.get("filiere", ""),
        "obtention_date": ctx.get("obtention_date", ""),
        "academic_year": ctx.get("academic_year", ""),
    }
    return _finalize_record(raw)


def _is_pv_row_complete(text: str) -> bool:
    if not _PV_DATE_RE.search(text):
        return False
    return bool(_PV_DECISION_MENTION_MAT_RE.search(text))


def _parse_pv_pdf(path: Path) -> list:
    """Extrait tous les étudiants/diplômes d'un PDF Procès-Verbal IST multi-pages."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    ctx = {
        "in_pv": False,
        "diploma_type": "",
        "filiere": "",
        "option": "",
        "obtention_date": "",
        "academic_year": "",
    }
    records = []
    current_row = ""

    def flush_row():
        nonlocal current_row
        if not current_row:
            return
        rec = _parse_pv_row_text(current_row, ctx)
        if rec and rec.get("diploma_type") and rec.get("birth_date"):
            records.append(rec)
        current_row = ""

    for page in reader.pages:
        text = page.extract_text() or ""
        for raw_line in text.splitlines():
            line = re.sub(r"\s+", " ", raw_line).strip()
            if not line:
                continue

            # Détecter un nouvel en-tête de section PV
            if _update_pv_context(line, ctx):
                flush_row()
                continue

            if _PV_NOISE_RE.match(line):
                flush_row()
                continue

            # Nouvelle ligne numérotée dans le tableau
            if _PV_ROW_START_RE.match(line) and ctx.get("diploma_type"):
                # Ne pas confondre une date ("04 AVRIL 1984") ou une continuation ("13 OCTOBRE")
                # avec un nouveau numéro de ligne !
                if re.match(rf"^\d{{1,2}}\s+{_FR_MONTH_PATTERN}\b", line, re.IGNORECASE):
                    if current_row:
                        current_row = f"{current_row} {line}"
                    continue
                first_tok = line.split()[0]
                if len(first_tok) <= 3 and int(first_tok) <= 500:
                    flush_row()
                    current_row = line
                    continue

            # Continuation d'une cellule coupée sur plusieurs lignes
            if current_row:
                # Rejoins un mot coupé en fin de ligne ("Koulamouto" + "u")
                if re.search(r"[a-zA-ZÀ-ÿ]$", current_row) and re.match(r"^[a-zà-ÿ]{1,2}$", line):
                    current_row = f"{current_row}{line}"
                else:
                    current_row = f"{current_row} {line}"

    flush_row()
    return records if ctx.get("in_pv") or len(records) >= 2 else []


def _parse_pv_docx(path: Path) -> list:
    """Extrait tous les étudiants/diplômes d'un DOCX Procès-Verbal IST en lisant paragraphes et tableaux dans l'ordre."""
    from docx import Document
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    ctx = {
        "in_pv": False,
        "diploma_type": "",
        "filiere": "",
        "option": "",
        "obtention_date": "",
        "academic_year": "",
    }
    records = []

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            text = _clean_text_value(para.text)
            if text:
                _update_pv_context(text, ctx)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            if not table.rows:
                continue
            header_cells = [_normalize(c.text) for c in table.rows[0].cells]
            col_map = {}
            for idx, h in enumerate(header_cells):
                if "nom" in h and "prenom" in h:
                    col_map["full_name"] = idx
                elif h in ("noms", "nom"):
                    col_map["last_name"] = idx
                elif "prenom" in h:
                    col_map["first_name"] = idx
                elif "date" in h and "naiss" in h:
                    col_map["birth_date"] = idx
                elif ("lieu" in h or "ville" in h) and "naiss" in h:
                    col_map["birth_place"] = idx
                elif "national" in h:
                    col_map["nationality"] = idx
                elif "sexe" in h or "genre" in h:
                    col_map["gender"] = idx
                elif "decision" in h:
                    col_map["decision"] = idx
                elif "mention" in h:
                    col_map["mention"] = idx
                elif "matricule" in h:
                    col_map["matricule"] = idx

            if "birth_date" not in col_map or ("full_name" not in col_map and "last_name" not in col_map):
                continue

            for row in table.rows[1:]:
                cells = [_clean_text_value(c.text) for c in row.cells]
                if not any(cells):
                    continue
                if "decision" in col_map and col_map["decision"] < len(cells):
                    if _PV_SKIP_DECISION_RE.match(cells[col_map["decision"]]):
                        continue

                def cell(key):
                    idx = col_map.get(key)
                    return cells[idx] if idx is not None and idx < len(cells) else ""

                raw_full = cell("full_name")
                last_name, first_name = (
                    _split_pv_name(raw_full) if raw_full else (cell("last_name").upper(), cell("first_name"))
                )
                birth_date = normalize_date(cell("birth_date"))
                if not last_name or not re.match(r"^\d{4}-\d{2}-\d{2}$", birth_date):
                    continue

                rec = _finalize_record({
                    "last_name": last_name,
                    "first_name": first_name,
                    "gender": cell("gender"),
                    "birth_date": birth_date,
                    "birth_place": _clean_pv_place(cell("birth_place")),
                    "nationality": cell("nationality") or "Gabonaise",
                    "mention": cell("mention"),
                    "diploma_type": ctx.get("diploma_type", ""),
                    "matricule": _clean_pv_matricule(cell("matricule")),
                    "filiere": ctx.get("filiere", ""),
                    "option": ctx.get("option", ""),
                    "speciality": ctx.get("option", "") or ctx.get("filiere", ""),
                    "obtention_date": ctx.get("obtention_date", ""),
                    "academic_year": ctx.get("academic_year", ""),
                })
                if rec.get("diploma_type"):
                    records.append(rec)

    return records if ctx.get("in_pv") or len(records) >= 2 else []


def parse_documents(path) -> list:
    """
    Extrait un ou plusieurs enregistrements depuis un fichier :
    - JSON (.json)
    - Archive compressée contenant du JSON (.zip, .gz, .json.gz)
    - Excel (.xls, .xlsx) — tableau multi-lignes ou fiche clé/valeur
    - PDF (.pdf)
    - Word (.docx)
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".json":
        return _parse_json_file(file_path)
    if suffix == ".gz":
        return _parse_gzip_json(file_path)
    if suffix == ".zip":
        return _parse_zip_json(file_path)
    if suffix in (".xls", ".xlsx"):
        records = _parse_excel(file_path)
        if not records:
            raise ValueError("Le fichier Excel ne contient aucune donnée exploitable.")
        return records
    if suffix in (".pdf", ".docx"):
        if suffix == ".docx":
            pv_records = _parse_pv_docx(file_path)
            if pv_records:
                return pv_records
        else:
            pv_records = _parse_pv_pdf(file_path)
            if pv_records:
                return pv_records
        text = _extract_text(file_path)
        record = _parse_free_text(text)
        if not _has_useful_identity(record):
            raise ValueError("Aucun champ exploitable trouvé dans le document.")
        return [record]

    raise ValueError(
        "Format non pris en charge. Utilisez JSON (.json, .zip, .gz), PDF, Word (.docx) ou Excel (.xlsx)."
    )


def parse_document(path) -> dict:
    """Compatibilité ascendante : retourne le premier enregistrement extrait."""
    records = parse_documents(path)
    return records[0] if records else {}
