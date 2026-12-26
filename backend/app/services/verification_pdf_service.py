"""
PDF de vérification de diplôme — généré à la lecture du QR code.
Produit un document A4 compact avec :
  • En-tête IST officiel
  • Photo de l'étudiant (si disponible)
  • Informations complètes de l'étudiant et du diplôme
  • Cachet AUTHENTIQUE / NON TROUVÉ
  • N° de série en monospace
  • Date/heure de la vérification
"""
import os
import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm, mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

# ── Couleurs IST ──────────────────────────────────────────────────────────────
NAVY        = colors.HexColor("#1E3A5F")
GOLD        = colors.HexColor("#C8A951")
GREEN_OK    = colors.HexColor("#27AE60")
RED_KO      = colors.HexColor("#C0392B")
LIGHT_GRAY  = colors.HexColor("#F5F7FA")
MID_GRAY    = colors.HexColor("#8BA3BE")
DARK_TEXT   = colors.HexColor("#1A2A3A")
WHITE       = colors.white

MENTION_LABELS = {
    "PASSABLE":      "Passable",
    "ASSEZ_BIEN":    "Assez Bien",
    "BIEN":          "Bien",
    "TRES_BIEN":     "Très Bien",
    "FELICITATIONS": "Félicitations du Jury",
}

MONTH_FR = {
    1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
    5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre",
}


def _enum_value(v) -> str:
    """
    Normalize a value that may be a Python/SQLAlchemy Enum instance, or a raw
    string like "DiplomaLevel.LICENCE" / "Mention.BIEN", into its plain value
    (e.g. "LICENCE" / "BIEN"). Identical helper in pdf_service.py and
    qrcode_service.py — keeps mention/level/status rendering consistent
    across the QR payload, the diploma PDF, and this verification PDF.
    """
    if v is None:
        return ""
    val = v.value if hasattr(v, "value") else str(v)
    if "." in val:
        val = val.split(".")[-1]
    return val.strip()


def _date_fr(d) -> str:
    if not d:
        return "—"
    try:
        return f"{d.day} {MONTH_FR[d.month]} {d.year}"
    except Exception:
        return str(d)


def generate_verification_pdf(
    diploma=None,
    student=None,
    speciality=None,
    template=None,
    valid: bool = True,
    serial_number: str = "",
    logo_path: str | None = None,
    flag_path: str | None = None,
) -> bytes:
    """
    Génère le PDF de vérification en mémoire et retourne les bytes.
    Si valid=False, retourne un document d'erreur.
    """
    buf = io.BytesIO()
    page_w, page_h = A4
    c = canvas.Canvas(buf, pagesize=A4)

    # ── Fond blanc ────────────────────────────────────────────────────────────
    c.setFillColor(WHITE)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    # ── Bordure supérieure dorée ──────────────────────────────────────────────
    c.setFillColor(GOLD)
    c.rect(0, page_h - 0.6 * cm, page_w, 0.6 * cm, fill=1, stroke=0)
    c.setFillColor(NAVY)
    c.rect(0, page_h - 1.0 * cm, page_w, 0.4 * cm, fill=1, stroke=0)

    # ── En-tête ───────────────────────────────────────────────────────────────
    header_y = page_h - 1.0 * cm
    header_h = 3.4 * cm
    c.setFillColor(NAVY)
    c.rect(0, header_y - header_h, page_w, header_h, fill=1, stroke=0)

    # Logo IST (si disponible)
    logo_x = 1.5 * cm
    if logo_path and os.path.exists(logo_path):
        try:
            c.drawImage(ImageReader(logo_path),
                        logo_x, header_y - header_h + 0.3 * cm,
                        width=2.2 * cm, height=2.2 * cm,
                        preserveAspectRatio=True, mask="auto")
        except Exception:
            pass

    # Drapeau (si disponible)
    if flag_path and os.path.exists(flag_path):
        try:
            c.drawImage(ImageReader(flag_path),
                        page_w - 3.0 * cm, header_y - header_h + 0.3 * cm,
                        width=2.0 * cm, height=1.4 * cm,
                        preserveAspectRatio=True, mask="auto")
        except Exception:
            pass

    # Texte en-tête
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(page_w / 2, header_y - 1.1 * cm,
                        "RÉPUBLIQUE GABONAISE")
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(page_w / 2, header_y - 1.9 * cm,
                        "INSTITUT SUPÉRIEUR DES TECHNOLOGIES")
    c.setFillColor(GOLD)
    c.setFont("Helvetica", 8)
    c.drawCentredString(page_w / 2, header_y - 2.55 * cm,
                        "SYSTÈME DE VÉRIFICATION NUMÉRIQUE DES DIPLÔMES")

    # ── Bandeau de statut ─────────────────────────────────────────────────────
    status_y = page_h - 1.0 * cm - header_h
    status_h = 1.4 * cm
    status_color = GREEN_OK if valid else RED_KO
    status_label = "✔  DIPLÔME AUTHENTIQUE ET VALIDE" if valid else "✘  DIPLÔME NON TROUVÉ DANS LA BASE"

    c.setFillColor(status_color)
    c.rect(0, status_y - status_h, page_w, status_h, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(page_w / 2, status_y - 0.95 * cm, status_label)

    if not valid:
        # Document simplifié pour diplôme non trouvé
        c.setFillColor(DARK_TEXT)
        c.setFont("Helvetica", 11)
        c.drawCentredString(page_w / 2, page_h / 2 + 1 * cm,
                            f"N° de série consulté : {serial_number}")
        c.setFont("Helvetica", 9)
        c.setFillColor(MID_GRAY)
        c.drawCentredString(page_w / 2, page_h / 2,
                            "Ce numéro de série ne correspond à aucun diplôme enregistré à l'IST.")
        now = datetime.utcnow().strftime("%d/%m/%Y à %H:%M UTC")
        c.drawCentredString(page_w / 2, page_h / 2 - 0.8 * cm,
                            f"Vérification effectuée le {now}")
        c.save()
        return buf.getvalue()

    # ── Zone principale ───────────────────────────────────────────────────────
    content_top = status_y - status_h - 0.5 * cm
    margin = 1.8 * cm

    # Photo de l'étudiant (si disponible)
    photo_size = 3.5 * cm
    photo_x = page_w - margin - photo_size
    photo_y = content_top - photo_size

    if student and student.photo_path and os.path.exists(student.photo_path):
        try:
            # Cadre photo
            c.setStrokeColor(NAVY)
            c.setLineWidth(1.5)
            c.setFillColor(LIGHT_GRAY)
            c.rect(photo_x - 2, photo_y - 2,
                   photo_size + 4, photo_size + 4, fill=1, stroke=1)
            c.drawImage(ImageReader(student.photo_path),
                        photo_x, photo_y,
                        width=photo_size, height=photo_size,
                        preserveAspectRatio=True, mask="auto")
        except Exception:
            pass

    # ── Nom de l'étudiant ─────────────────────────────────────────────────────
    name_str = f"{student.last_name.upper()} {student.first_name}" if student else "—"
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(margin, content_top - 0.8 * cm, name_str)

    matricule_str = student.matricule if student else "—"
    c.setFillColor(MID_GRAY)
    c.setFont("Helvetica", 9)
    c.drawString(margin, content_top - 1.35 * cm, f"Matricule : {matricule_str}")

    # Séparateur
    sep_y = content_top - 1.7 * cm
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.line(margin, sep_y, page_w - margin, sep_y)

    # ── Section Diplôme ───────────────────────────────────────────────────────
    def section_title(y, text):
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(margin, y, text.upper())
        c.setStrokeColor(NAVY)
        c.setLineWidth(0.5)
        c.line(margin, y - 2, page_w - margin, y - 2)

    def row(y, label, value, bold_value=False):
        c.setFillColor(MID_GRAY)
        c.setFont("Helvetica", 8.5)
        c.drawString(margin, y, label)
        c.setFillColor(DARK_TEXT)
        if bold_value:
            c.setFont("Helvetica-Bold", 8.5)
        else:
            c.setFont("Helvetica", 8.5)
        c.drawString(margin + 5 * cm, y, str(value) if value else "—")

    y = sep_y - 0.6 * cm
    section_title(y, "Informations du Diplôme")
    y -= 0.55 * cm

    level_val = _enum_value(template.level) if template else "—"
    full_title = template.full_title if template else "—"
    filiere = getattr(diploma, "filiere", None) if diploma else None
    if not filiere:
        dept = (getattr(speciality, "department", "") or "").lower()
        code = (getattr(speciality, "code", "") or "").upper()
        filiere = (
            "Management"
            if "management" in dept or code in {"MGE", "GFC", "MKT", "GRH", "MPR"}
            else "Informatique"
        )
    spec_name = (
        getattr(diploma, "option_name", None)
        or (speciality.name if speciality else "—")
    )
    mention_val = _enum_value(diploma.mention) if diploma else "—"
    mention_label = MENTION_LABELS.get(mention_val, mention_val) if diploma else "—"
    gpa = f"{diploma.gpa_score:.2f} / 20" if diploma and diploma.gpa_score is not None else "—"
    acad_year = diploma.academic_year if diploma else "—"
    obtention = _date_fr(diploma.obtention_date) if diploma else "—"
    serial = diploma.serial_number if diploma else serial_number

    row(y, "Intitulé du diplôme", full_title)
    y -= 0.5 * cm
    row(y, "Niveau", level_val)
    y -= 0.5 * cm
    row(y, "Filière", filiere)
    y -= 0.5 * cm
    row(y, "Spécialité", spec_name)
    y -= 0.5 * cm
    row(y, "Mention", mention_label, bold_value=True)
    y -= 0.5 * cm
    row(y, "Note finale", gpa)
    y -= 0.5 * cm
    row(y, "Année académique", acad_year)
    y -= 0.5 * cm
    row(y, "Date d'obtention", obtention)

    # ── Section Étudiant ──────────────────────────────────────────────────────
    y -= 0.7 * cm
    section_title(y, "Informations de l'Étudiant")
    y -= 0.55 * cm

    birth_date  = _date_fr(student.birth_date) if student else "—"
    birth_place = student.birth_place if student else "—"
    nationality = student.nationality if student else "—"
    gender_val  = getattr(student, "gender", None) if student else None

    row(y, "Date de naissance", birth_date)
    y -= 0.5 * cm
    row(y, "Lieu de naissance", birth_place)
    y -= 0.5 * cm
    row(y, "Nationalité", nationality)
    y -= 0.5 * cm
    row(y, "Sexe", gender_val or "Non renseigné", bold_value=True)
    y -= 0.5 * cm
    row(y, "Matricule", matricule_str, bold_value=True)

    # ── Section Sécurité ──────────────────────────────────────────────────────
    y -= 0.7 * cm
    section_title(y, "Informations de Sécurité")
    y -= 0.55 * cm

    row(y, "N° de série", serial)
    y -= 0.5 * cm
    status_val = _enum_value(diploma.status) if diploma else "—"
    row(y, "Statut", status_val)

    # ── Pied de page ──────────────────────────────────────────────────────────
    footer_h = 1.4 * cm
    c.setFillColor(NAVY)
    c.rect(0, 0, page_w, footer_h, fill=1, stroke=0)

    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 7)
    now = datetime.utcnow().strftime("%d/%m/%Y à %H:%M UTC")
    c.drawCentredString(page_w / 2, footer_h - 0.5 * cm,
                        f"Vérification effectuée le {now}  •  Institut Supérieur des Technologies (IST)  •  Document officiel")

    # Trait or en bas de footer
    c.setStrokeColor(GOLD)
    c.setLineWidth(2)
    c.line(0, footer_h, page_w, footer_h)

    c.save()
    return buf.getvalue()