import uuid
import enum
from datetime import datetime, date
from sqlalchemy import (
    Column, String, DateTime, Date, Enum, Float,
    ForeignKey, Text, Boolean, Integer
)
from sqlalchemy.orm import relationship
from app.database import Base


def gen_uuid():
    return str(uuid.uuid4())


# ─── Enums ───────────────────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN       = "ADMIN"
    SCOLARITE   = "SCOLARITE"
    VALIDATEUR  = "VALIDATEUR"
    LECTEUR     = "LECTEUR"


class DiplomaStatus(str, enum.Enum):
    BROUILLON     = "BROUILLON"
    EN_VALIDATION = "EN_VALIDATION"
    VALIDE        = "VALIDE"
    IMPRIME       = "IMPRIME"
    REMIS         = "REMIS"
    REJETE        = "REJETE"


class Mention(str, enum.Enum):
    PASSABLE         = "PASSABLE"
    ASSEZ_BIEN       = "ASSEZ_BIEN"
    BIEN             = "BIEN"
    TRES_BIEN        = "TRES_BIEN"
    FELICITATIONS    = "FELICITATIONS"


class DiplomaLevel(str, enum.Enum):
    LICENCE   = "LICENCE"
    MASTER    = "MASTER"
    DOCTORAT  = "DOCTORAT"
    DUT       = "DUT"
    BTS       = "BTS"
    INGENIEUR = "INGENIEUR"
    MANAGEMENT = "MANAGEMENT"


# ─── Models ───────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id            = Column(String, primary_key=True, default=gen_uuid)
    email         = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    first_name    = Column(String(100), nullable=False)
    last_name     = Column(String(100), nullable=False)
    role          = Column(Enum(UserRole), default=UserRole.LECTEUR, nullable=False)
    is_active     = Column(Boolean, default=True, nullable=False)
    created_at    = Column(DateTime, default=datetime.utcnow)
    last_login    = Column(DateTime, nullable=True)

    created_students = relationship("Student", back_populates="creator", foreign_keys="Student.created_by")
    created_diplomas = relationship("Diploma", back_populates="creator", foreign_keys="Diploma.created_by")


class Speciality(Base):
    __tablename__ = "specialities"

    id         = Column(String, primary_key=True, default=gen_uuid)
    code       = Column(String(20), unique=True, nullable=False)
    name       = Column(String(200), nullable=False)
    department = Column(String(200), nullable=True)
    is_active  = Column(Boolean, default=True)

    students = relationship("Student", back_populates="speciality")
    diplomas = relationship("Diploma", back_populates="speciality")


class Student(Base):
    __tablename__ = "students"

    id            = Column(String, primary_key=True, default=gen_uuid)
    matricule     = Column(String(30), unique=True, nullable=False, index=True)
    last_name     = Column(String(100), nullable=False)
    first_name    = Column(String(100), nullable=False)
    birth_date    = Column(Date, nullable=False)
    birth_place   = Column(String(200), nullable=False)
    nationality   = Column(String(100), default="Gabonaise")
    gender        = Column(String(20), nullable=True)
    cin_number    = Column(String(50), nullable=True)
    photo_path    = Column(Text, nullable=True)
    signature_path= Column(Text, nullable=True)
    biometric_signature_path = Column(Text, nullable=True)
    physical_signature_path = Column(Text, nullable=True)
    email         = Column(String(255), nullable=True)
    phone         = Column(String(20), nullable=True)
    speciality_id = Column(String, ForeignKey("specialities.id"), nullable=False)
    created_at    = Column(DateTime, default=datetime.utcnow)
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by    = Column(String, ForeignKey("users.id"), nullable=True)

    speciality = relationship("Speciality", back_populates="students")
    creator    = relationship("User", back_populates="created_students", foreign_keys=[created_by])
    diplomas   = relationship("Diploma", back_populates="student")


class DiplomaTemplate(Base):
    __tablename__ = "diploma_templates"

    id             = Column(String, primary_key=True, default=gen_uuid)
    name           = Column(String(200), nullable=False)
    level          = Column(Enum(DiplomaLevel), nullable=False)
    full_title     = Column(String(500), nullable=False)
    description    = Column(Text, nullable=True)
    layout_config  = Column(Text, nullable=True)   # JSON stored as text
    is_active      = Column(Boolean, default=True)
    created_at     = Column(DateTime, default=datetime.utcnow)

    diplomas = relationship("Diploma", back_populates="template")


class Diploma(Base):
    __tablename__ = "diplomas"

    id                    = Column(String, primary_key=True, default=gen_uuid)
    serial_number         = Column(String(50), unique=True, nullable=False, index=True)
    student_id            = Column(String, ForeignKey("students.id"), nullable=False)
    speciality_id         = Column(String, ForeignKey("specialities.id"), nullable=False)
    filiere               = Column(String(200), nullable=True)
    option_name           = Column(String(200), nullable=True)
    template_id           = Column(String, ForeignKey("diploma_templates.id"), nullable=False)
    mention               = Column(Enum(Mention), nullable=False)
    gpa_score             = Column(Float, nullable=True)
    obtention_date        = Column(Date, nullable=False)
    academic_year         = Column(String(9), nullable=False)
    status                = Column(Enum(DiplomaStatus), default=DiplomaStatus.BROUILLON)
    pdf_path              = Column(Text, nullable=True)
    qrcode_path           = Column(Text, nullable=True)
    qrcode_data_encrypted = Column(Text, nullable=True)
    notes                 = Column(Text, nullable=True)
    created_at            = Column(DateTime, default=datetime.utcnow)
    validated_at          = Column(DateTime, nullable=True)
    printed_at            = Column(DateTime, nullable=True)
    remis_at              = Column(DateTime, nullable=True)
    validated_by          = Column(String, ForeignKey("users.id"), nullable=True)
    created_by            = Column(String, ForeignKey("users.id"), nullable=True)

    student    = relationship("Student", back_populates="diplomas")
    speciality = relationship("Speciality", back_populates="diplomas")
    template   = relationship("DiplomaTemplate", back_populates="diplomas")
    creator    = relationship("User", back_populates="created_diplomas", foreign_keys=[created_by])
    scans      = relationship("QRCodeScan", back_populates="diploma")


class QRCodeScan(Base):
    __tablename__ = "qrcode_scans"

    id         = Column(String, primary_key=True, default=gen_uuid)
    diploma_id = Column(String, ForeignKey("diplomas.id"), nullable=False)
    scanned_at = Column(DateTime, default=datetime.utcnow)
    scanner_ip = Column(String(45), nullable=True)
    scan_result= Column(String(20), nullable=True)
    location   = Column(String(200), nullable=True)

    diploma = relationship("Diploma", back_populates="scans")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id         = Column(String, primary_key=True, default=gen_uuid)
    user_id    = Column(String, ForeignKey("users.id"), nullable=True)
    action     = Column(String(100), nullable=False)
    table_name = Column(String(100), nullable=True)
    record_id  = Column(String, nullable=True)
    old_values = Column(Text, nullable=True)
    new_values = Column(Text, nullable=True)
    timestamp  = Column(DateTime, default=datetime.utcnow)
    ip_address = Column(String(45), nullable=True)
