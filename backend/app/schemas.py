from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, field_validator
from app.models import UserRole, DiplomaStatus, Mention, DiplomaLevel


# ─── Auth ────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str
    full_name: str


# ─── User ────────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    email: str
    password: str
    first_name: str
    last_name: str
    role: UserRole = UserRole.LECTEUR


class UserOut(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    role: UserRole
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None


class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None



# ─── Speciality ──────────────────────────────────────────────────────────────

class SpecialityCreate(BaseModel):
    code: str
    name: str
    department: Optional[str] = None


class SpecialityUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    department: Optional[str] = None


class SpecialityOut(BaseModel):
    id: str
    code: str
    name: str
    department: Optional[str]
    is_active: bool

    model_config = {"from_attributes": True}


# ─── Student ─────────────────────────────────────────────────────────────────

class StudentCreate(BaseModel):
    last_name: str
    first_name: str
    birth_date: date
    birth_place: str
    nationality: str = "Gabonaise"
    gender: Optional[str] = None
    matricule: Optional[str] = None
    cin_number: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    speciality_id: str

    @field_validator("birth_date", mode="before")
    @classmethod
    def parse_birth_date(cls, v):
        if v is None or v == "":
            raise ValueError("La date de naissance est obligatoire")
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            raise ValueError("Format de date invalide. Utilisez JJ/MM/AAAA (ex: 15/05/2001) ou AAAA-MM-JJ.")
        return v


class StudentUpdate(BaseModel):
    matricule: Optional[str] = None
    last_name: Optional[str] = None
    first_name: Optional[str] = None
    birth_date: Optional[date] = None
    birth_place: Optional[str] = None
    nationality: Optional[str] = None
    gender: Optional[str] = None
    cin_number: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    speciality_id: Optional[str] = None

    @field_validator("birth_date", mode="before")
    @classmethod
    def parse_birth_date(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            raise ValueError("Format de date invalide. Utilisez JJ/MM/AAAA (ex: 15/05/2001) ou AAAA-MM-JJ.")
        return v


class StudentOut(BaseModel):
    id: str
    matricule: str
    last_name: str
    first_name: str
    birth_date: date
    birth_place: str
    nationality: str
    gender: Optional[str]
    cin_number: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    speciality_id: str
    photo_path: Optional[str]
    signature_path: Optional[str]
    biometric_signature_path: Optional[str]
    physical_signature_path: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class StudentDetail(StudentOut):
    speciality: Optional[SpecialityOut] = None
    diplomas: List = []

    model_config = {"from_attributes": True}


# ─── Diploma Template ────────────────────────────────────────────────────────

class TemplateCreate(BaseModel):
    name: str
    level: DiplomaLevel
    full_title: str
    description: Optional[str] = None


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    full_title: Optional[str] = None
    description: Optional[str] = None
    layout_config: Optional[dict] = None


class SignatoriesUpdate(BaseModel):
    director_title: Optional[str] = None
    director_name: str
    minister_title: Optional[str] = None
    minister_subtitle: Optional[str] = None
    minister_name: str


class TemplateOut(BaseModel):
    id: str
    name: str
    level: DiplomaLevel
    full_title: str
    description: Optional[str]
    layout_config: Optional[str]
    is_active: bool

    model_config = {"from_attributes": True}


# ─── Diploma ─────────────────────────────────────────────────────────────────

class DiplomaCreate(BaseModel):
    student_id: str
    speciality_id: str
    filiere: str = "Informatique"
    option_name: Optional[str] = None
    template_id: str
    mention: Mention
    gpa_score: Optional[float] = None
    obtention_date: date
    academic_year: str
    notes: Optional[str] = None

    @field_validator("filiere")
    @classmethod
    def validate_filiere(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("La filière est obligatoire.")
        if len(value) > 200:
            raise ValueError("La filière ne doit pas dépasser 200 caractères.")
        return value

    @field_validator("obtention_date", mode="before")
    @classmethod
    def parse_obtention_date(cls, v):
        if v is None or v == "":
            raise ValueError("La date d'obtention est obligatoire")
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            raise ValueError("Format de date d'obtention invalide. Utilisez JJ/MM/AAAA ou AAAA-MM-JJ.")
        return v

    @field_validator("gpa_score", mode="before")
    @classmethod
    def parse_gpa_score(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            v = v.strip().replace(",", ".")
            if not v:
                return None
            try:
                return float(v)
            except ValueError:
                raise ValueError("La note / GPA doit être un nombre valide (ex: 15.5 ou 15,5).")
        return v


class DiplomaUpdate(BaseModel):
    speciality_id: Optional[str] = None
    filiere: Optional[str] = None
    option_name: Optional[str] = None
    template_id: Optional[str] = None
    mention: Optional[Mention] = None
    gpa_score: Optional[float] = None
    obtention_date: Optional[date] = None
    academic_year: Optional[str] = None
    notes: Optional[str] = None
    student_updates: Optional[StudentUpdate] = None

    @field_validator("filiere")
    @classmethod
    def validate_filiere(cls, value):
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("La filière ne peut pas être vide.")
        if len(value) > 200:
            raise ValueError("La filière ne doit pas dépasser 200 caractères.")
        return value

    @field_validator("obtention_date", mode="before")
    @classmethod
    def parse_obtention_date(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            raise ValueError("Format de date d'obtention invalide. Utilisez JJ/MM/AAAA ou AAAA-MM-JJ.")
        return v

    @field_validator("gpa_score", mode="before")
    @classmethod
    def parse_gpa_score(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            v = v.strip().replace(",", ".")
            if not v:
                return None
            try:
                return float(v)
            except ValueError:
                raise ValueError("La note / GPA doit être un nombre valide (ex: 15.5 ou 15,5).")
        return v


class DiplomaOut(BaseModel):
    id: str
    serial_number: str
    student_id: str
    speciality_id: str
    filiere: Optional[str]
    option_name: Optional[str]
    template_id: str
    mention: Mention
    gpa_score: Optional[float]
    obtention_date: date
    academic_year: str
    status: DiplomaStatus
    pdf_path: Optional[str]
    qrcode_path: Optional[str]
    notes: Optional[str]
    created_at: datetime
    validated_at: Optional[datetime]
    printed_at: Optional[datetime]
    student_name: Optional[str] = None
    speciality_name: Optional[str] = None
    template_name: Optional[str] = None
    template_level: Optional[str] = None

    model_config = {"from_attributes": True}


class DiplomaDetail(DiplomaOut):
    student: Optional[StudentOut] = None
    speciality: Optional[SpecialityOut] = None
    template: Optional[TemplateOut] = None

    model_config = {"from_attributes": True}


class DiplomaHistoryRequest(BaseModel):
    password: str


class DiplomaHistoryOut(BaseModel):
    id: str
    serial_number: str
    student_name: str
    speciality_name: str
    template_name: str
    status: DiplomaStatus
    created_at: datetime
    created_by_name: Optional[str] = None


class DiplomaDeleteRequest(BaseModel):
    password: str


class BackupRequest(BaseModel):
    password: str


class SupabaseTestInput(BaseModel):
    db_url: str


class SupabaseConfigInput(BaseModel):
    db_url: str
    supabase_url: Optional[str] = None
    anon_key: Optional[str] = None
    service_role_key: Optional[str] = None
    storage_bucket: Optional[str] = "ist-media"
    enabled: bool = True
    password: Optional[str] = None


class DiplomaImportItem(BaseModel):
    serial_number: Optional[str] = None
    last_name: str
    first_name: str
    gender: Optional[str] = None
    birth_date: date
    birth_place: str
    nationality: Optional[str] = "Gabonaise"
    mention: Optional[str] = "PASSABLE"
    diploma_type: str
    matricule: Optional[str] = None
    speciality: Optional[str] = None
    filiere: Optional[str] = None
    option: Optional[str] = None
    obtention_date: Optional[date] = None
    academic_year: Optional[str] = None
    gpa: Optional[float] = None
    cin_number: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None

    @field_validator("birth_date", mode="before")
    @classmethod
    def parse_import_birth_date(cls, v):
        if v is None or v == "":
            raise ValueError("La date de naissance est obligatoire")
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            raise ValueError(f"Format de date de naissance invalide : {v}")
        return v

    @field_validator("obtention_date", mode="before")
    @classmethod
    def parse_import_obtention_date(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            return None
        return v

    @field_validator("gpa", mode="before")
    @classmethod
    def parse_import_gpa(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            v = v.strip().replace(",", ".")
            if not v:
                return None
            try:
                return float(v)
            except ValueError:
                return None
        return v


class DiplomaImportRequest(BaseModel):
    records: List[DiplomaImportItem]
    default_speciality_id: Optional[str] = None
    default_filiere: Optional[str] = None
    default_obtention_date: Optional[date] = None
    default_academic_year: Optional[str] = None
    generate_pdfs: bool = False
    auto_validate: bool = False

    @field_validator("default_obtention_date", mode="before")
    @classmethod
    def parse_default_obt_date(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, date):
            return v
        if isinstance(v, str):
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
            return None
        return v


class DiplomaImportItemResult(BaseModel):
    index: int
    status: str  # "created" | "error"
    student_name: Optional[str] = None
    matricule: Optional[str] = None
    diploma_type: Optional[str] = None
    serial_number: Optional[str] = None
    diploma_id: Optional[str] = None
    message: Optional[str] = None


class DiplomaImportResponse(BaseModel):
    total: int
    created_count: int
    error_count: int
    created_students_count: int
    updated_students_count: int
    pdf_generated_count: int = 0
    results: List[DiplomaImportItemResult]


class BulkValidateDiplomasRequest(BaseModel):
    diploma_ids: Optional[List[str]] = None
    level: Optional[DiplomaLevel] = None
    only_unvalidated: bool = True


class BulkValidateDiplomasResponse(BaseModel):
    validated_count: int
    skipped_count: int
    total_checked: int
    diploma_ids: List[str]
    message: str


class BulkDiplomaPDFRequest(BaseModel):
    diploma_ids: Optional[List[str]] = None
    academic_year: Optional[str] = None
    obtention_year: Optional[int] = None
    filiere: Optional[str] = None
    template_id: Optional[str] = None
    level: Optional[str] = None
    status: Optional[str] = None
    mode: str = "zip"  # "zip" | "merged" | "grouped_zip"
    force_regenerate: bool = False



# ─── Dashboard ───────────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_students: int
    total_diplomas: int
    diplomas_brouillon: int
    diplomas_valides: int
    diplomas_imprimes: int
    diplomas_remis: int
    recent_students: List[StudentOut]
    recent_diplomas: List[DiplomaOut]
