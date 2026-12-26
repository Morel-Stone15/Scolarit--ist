"""
PDF Diploma Generator — ReportLab — PREMIUM DESIGN (PAYSAGE / LANDSCAPE)
Produces a high-resolution A4 LANDSCAPE PDF diploma with:
  • Triple decorative border (gold/navy/gold) with ornamental corners
  • IST logo & national flag (larger, more prominent)
  • Student data, speciality, mention in premium typography
  • Decorative separators, ornaments, and security micro-patterns
  • QR code (bottom-center) — plain, no photo
  • Student signature zones (left & right, outer edges)
  • Official seal placeholder
  • NO student photo on the diploma
"""
import os
import json
import math
import re
import unicodedata
from datetime import date, datetime
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm, mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image as RLImage,
    Table, TableStyle, HRFlowable,
)
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

import io

# Mention display names (French)
MENTION_LABELS = {
    "PASSABLE":      "Passable",
    "ASSEZ_BIEN":    "Assez Bien",
    "BIEN":          "Bien",
    "TRES_BIEN":     "Très Bien",
    "FELICITATIONS": "Félicitations du Jury",
}

MONTH_FR = {
    1: "Janvier", 2: "Février",  3: "Mars",     4: "Avril",
    5: "Mai",     6: "Juin",     7: "Juillet",   8: "Août",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre",
}


LEVEL_PROFILES = {
    "DUT": {
        "title": "DIPLÔME UNIVERSITAIRE DE TECHNOLOGIE",
        "primary": colors.HexColor("#006B50"),
        "dark": colors.HexColor("#004D3A"),
        "mid": colors.HexColor("#1F7A63"),
        "gold": colors.HexColor("#C8A951"),
        "gold_dark": colors.HexColor("#A8882A"),
        "gold_light": colors.HexColor("#E8D48B"),
    },
    "LICENCE": {
        "title": "DIPLÔME DE LICENCE",
        "primary": colors.HexColor("#1D3F78"),
        "dark": colors.HexColor("#102A52"),
        "mid": colors.HexColor("#2E5794"),
        "gold": colors.HexColor("#C8A951"),
        "gold_dark": colors.HexColor("#A8882A"),
        "gold_light": colors.HexColor("#E8D48B"),
    },
    "MASTER": {
        "title": "DIPLÔME DE MASTER PROFESSIONNEL",
        "primary": colors.HexColor("#7A1F2B"),
        "dark": colors.HexColor("#54111A"),
        "mid": colors.HexColor("#963E4A"),
        "gold": colors.HexColor("#C8A951"),
        "gold_dark": colors.HexColor("#A8882A"),
        "gold_light": colors.HexColor("#E8D48B"),
    },
    "MANAGEMENT": {
        "title": "DIPLÔME DE MANAGEMENT",
        "primary": colors.HexColor("#4F2D7F"),
        "dark": colors.HexColor("#351B5A"),
        "mid": colors.HexColor("#6F4A91"),
        "gold": colors.HexColor("#C8A951"),
        "gold_dark": colors.HexColor("#A8882A"),
        "gold_light": colors.HexColor("#E8D48B"),
    },
}


DEFAULT_LEGAL_TEXT = (
    "1. Vu la loi n° 16/66 du 9 août 1966 portant organisation générale de "
    "l'Enseignement en République Gabonaise.\n"
    "2. Vu la loi n° 21/2000 du 10 janvier 2001 déterminant les principes "
    "fondamentaux de l'Enseignement Supérieur en République Gabonaise.\n"
    "3. Vu le décret n° 00168/PR/MESRS du 12 février 1988 portant attribution "
    "et organisation du Ministère de l'Enseignement Supérieur et de la Recherche "
    "Scientifique, ensemble des textes modificatifs subséquents.\n"
    "4. Vu le décret n° 0340/PR/MENESTFPCJS du 28 février 2013 portant "
    "application du système Licence-Master-Doctorat dans les universités et les "
    "établissements d'enseignement supérieur en République Gabonaise."
)


def _enum_value(v) -> str:
    """
    Normalize a value that may be a Python/SQLAlchemy Enum instance, or a raw
    string like "DiplomaLevel.LICENCE" / "Mention.BIEN", into its plain value
    (e.g. "LICENCE" / "BIEN"). Identical helper in qrcode_service.py and
    verification_pdf_service.py — keeps mention/level/status rendering
    consistent across the QR payload, the diploma PDF, and the verification PDF.
    """
    if v is None:
        return ""
    val = v.value if hasattr(v, "value") else str(v)
    if "." in val:
        val = val.split(".")[-1]
    return val.strip()


def format_date_fr(d) -> str:
    if not d:
        return ""
    if isinstance(d, str):
        d = d.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
            try:
                d = datetime.strptime(d, fmt).date()
                break
            except ValueError:
                continue
    if hasattr(d, "day") and hasattr(d, "month") and hasattr(d, "year"):
        return f"{d.day} {MONTH_FR.get(d.month, '')} {d.year}"
    return str(d)


def _civil_title(gender) -> str:
    normalized = _enum_value(gender).lower()
    if normalized in {"m", "h", "homme", "masculin", "male"}:
        return "M."
    if normalized in {"f", "femme", "feminin", "female"}:
        return "Mme/Mlle"
    return "M./Mme/Mlle"


def _born_label(gender) -> str:
    normalized = _enum_value(gender).lower()
    if normalized in {"m", "h", "homme", "masculin", "male"}:
        return "né"
    if normalized in {"f", "femme", "feminin", "female"}:
        return "née"
    return "né(e)"


def _draw_safe_image(c, path: str | None, x, y, width, height, **kwargs) -> bool:
    if not path or not os.path.exists(path):
        return False
    try:
        c.drawImage(path, x, y, width=width, height=height, **kwargs)
        return True
    except Exception:
        return False
def _professor_name(name: str) -> str:
    name = _clean_pdf_text(name)
    if not name:
        return ""
    return name if name.lower().startswith("pr.") else f"Pr. {name}"


def _clean_pdf_text(value) -> str:
    text = str(value or "")

    def repair_mojibake(match):
        try:
            return match.group(0).encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return match.group(0)

    text = re.sub(r"Ã.|Â.|â..|ðŸ..", repair_mojibake, text)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    text = "".join(
        char for char in text
        if char in "\n\t" or not unicodedata.category(char).startswith("C")
    )
    text = text.encode("cp1252", "ignore").decode("cp1252")
    return re.sub(r"[ \t]+", " ", text).strip()


# ── Premium Color Palette ────────────────────────────────────────────────────
GOLD_PRIMARY   = colors.HexColor("#C8A951")
GOLD_DARK      = colors.HexColor("#A8882A")
GOLD_LIGHT     = colors.HexColor("#E8D48B")
NAVY_PRIMARY   = colors.HexColor("#0A1F3F")
NAVY_DARK      = colors.HexColor("#061428")
NAVY_MID       = colors.HexColor("#1A3A6A")
CREAM_BG       = colors.HexColor("#FBF8EF")
TEXT_DARK       = colors.black
TEXT_MID        = colors.black
TEXT_LIGHT      = colors.black
BORDER_GOLD     = colors.HexColor("#D4AF37")
BORDER_LIGHT    = colors.HexColor("#E8D48B")
SEAL_RED        = colors.HexColor("#8B0000")


DEFAULT_LEVEL_PROFILE = {
    "title": "DIPLÔME",
    "primary": NAVY_PRIMARY,
    "dark": NAVY_DARK,
    "mid": NAVY_MID,
    "gold": BORDER_GOLD,
    "gold_dark": GOLD_DARK,
    "gold_light": GOLD_LIGHT,
}


def _template_layout(template) -> dict:
    """Lit la configuration JSON du modèle, avec des valeurs sûres par défaut."""
    raw = getattr(template, "layout_config", None)
    if not raw:
        return {}
    try:
        config = json.loads(raw) if isinstance(raw, str) else raw
        return config if isinstance(config, dict) else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def _draw_wrapped_text(
    c,
    text: str,
    x: float,
    y: float,
    max_width: float,
    font_name: str,
    font_size: float,
    leading: float,
    align: str = "center",
) -> float:
    """Dessine un texte multi-lignes et retourne la dernière ligne."""
    paragraphs = _clean_pdf_text(text).split("\n")
    c.setFont(font_name, font_size)
    line_y = y
    last_y = y
    has_drawn_line = False
    for paragraph_index, paragraph in enumerate(paragraphs):
        words = paragraph.split()
        if not words:
            if paragraph_index < len(paragraphs) - 1:
                line_y -= 0.14 * cm
            continue

        lines = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and c.stringWidth(candidate, font_name, font_size) > max_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)

        if has_drawn_line:
            line_y -= 0.18 * cm
        for line in lines:
            if align == "left":
                c.drawString(x, line_y, line)
            elif align == "right":
                c.drawRightString(x, line_y, line)
            else:
                c.drawCentredString(x, line_y, line)
            last_y = line_y
            line_y -= leading
            has_drawn_line = True
    return last_y


def _draw_guilloche_border(c, page_w, page_h, palette=None):
    """Draw a narrow, uniform woven-thread border."""
    c.saveState()
    palette = palette or DEFAULT_LEVEL_PROFILE

    outer = 0.55 * cm
    inner = 1.05 * cm
    band_w = inner - outer

    # Fine outer and inner framing lines.
    c.setStrokeColor(palette["gold"])
    c.setLineWidth(0.8)
    c.rect(outer, outer, page_w - 2 * outer, page_h - 2 * outer)
    c.setStrokeColor(palette["gold_light"])
    c.setLineWidth(0.5)
    c.rect(inner, inner, page_w - 2 * inner, page_h - 2 * inner)

    def clip_band(x, y, width, height):
        path = c.beginPath()
        path.rect(x, y, width, height)
        c.clipPath(path, stroke=0, fill=0)

    # Horizontal bands.
    for y, height in (
        (outer, band_w),
        (page_h - inner, band_w),
    ):
        c.saveState()
        clip_band(outer, y, page_w - 2 * outer, height)
        c.setLineWidth(0.45)
        for offset in range(-int(band_w), int(page_w), 4):
            c.setStrokeColor(
                palette["gold"] if (offset // 3) % 2 == 0 else palette["primary"]
            )
            c.line(outer + offset, y, outer + offset + band_w, y + height)
            c.line(outer + offset, y + height,
                   outer + offset + band_w, y)
        c.restoreState()

    # Vertical bands.
    for x, width in (
        (outer, band_w),
        (page_w - inner, band_w),
    ):
        c.saveState()
        clip_band(x, outer, width, page_h - 2 * outer)
        c.setLineWidth(0.45)
        for offset in range(-int(band_w), int(page_h), 4):
            c.setStrokeColor(
                palette["gold"] if (offset // 3) % 2 == 0 else palette["primary"]
            )
            c.line(x, outer + offset, x + width, outer + offset + band_w)
            c.line(x + width, outer + offset,
                   x, outer + offset + band_w)
        c.restoreState()

    c.restoreState()


def _draw_decorative_separator(
    c, y, page_w, width_cm=14, style="ornate", palette=None
):
    """Draw a decorative horizontal separator."""
    palette = palette or DEFAULT_LEVEL_PROFILE
    c.saveState()
    half_w = width_cm * cm / 2
    center_x = page_w / 2

    if style == "ornate":
        c.setFillColor(palette["gold"])
        c.setStrokeColor(palette["gold"])
        diamond_size = 4
        p = c.beginPath()
        p.moveTo(center_x, y - diamond_size)
        p.lineTo(center_x + diamond_size, y)
        p.lineTo(center_x, y + diamond_size)
        p.lineTo(center_x - diamond_size, y)
        p.close()
        c.drawPath(p, fill=1, stroke=0)

        c.setStrokeColor(palette["gold"])
        c.setLineWidth(1.5)
        c.line(center_x - diamond_size - 3, y, center_x - half_w, y)
        c.line(center_x + diamond_size + 3, y, center_x + half_w, y)

        c.circle(center_x - half_w, y, 2, fill=1, stroke=0)
        c.circle(center_x + half_w, y, 2, fill=1, stroke=0)

        for offset in [15, 25]:
            c.circle(center_x - offset, y, 1.2, fill=1, stroke=0)
            c.circle(center_x + offset, y, 1.2, fill=1, stroke=0)

    elif style == "double":
        c.setStrokeColor(palette["gold"])
        c.setLineWidth(1)
        c.line(center_x - half_w, y + 1.5, center_x + half_w, y + 1.5)
        c.line(center_x - half_w, y - 1.5, center_x + half_w, y - 1.5)

    elif style == "simple":
        c.setStrokeColor(palette["gold"])
        c.setLineWidth(1.5)
        c.line(center_x - half_w, y, center_x + half_w, y)

    c.restoreState()


def _draw_security_rosette(c, cx, cy, radius=1.2*cm):
    """Draw a subtle security rosette pattern."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#E8E0C8"))
    c.setLineWidth(0.3)

    steps = 36
    for i in range(steps):
        angle = (2 * math.pi * i) / steps
        inner_r = radius * 0.3
        outer_r = radius

        x1 = cx + inner_r * math.cos(angle)
        y1 = cy + inner_r * math.sin(angle)
        x2 = cx + outer_r * math.cos(angle + 0.15)
        y2 = cy + outer_r * math.sin(angle + 0.15)
        c.line(x1, y1, x2, y2)

    c.setStrokeColor(colors.HexColor("#DDD5B8"))
    c.setLineWidth(0.5)
    c.circle(cx, cy, radius * 0.3, fill=0, stroke=1)
    c.circle(cx, cy, radius, fill=0, stroke=1)

    c.restoreState()


def _draw_level_background(c, page_w, page_h, palette):
    """Fond crème inspiré des modèles, sans marque « spécimen »."""
    c.saveState()
    c.setFillColor(CREAM_BG)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    c.setStrokeColor(colors.HexColor("#E9E2D2"))
    c.setLineWidth(0.35)
    for offset in range(4, 42, 4):
        c.line(offset * mm, 0, offset * mm, page_h)
        c.line(page_w - offset * mm, 0, page_w - offset * mm, page_h)
    c.restoreState()


def _draw_title_banner(c, center_x, center_y, width, height, text, palette):
    """Bandeau officiel distinctif pour chaque niveau."""
    c.saveState()
    text = _clean_pdf_text(text)
    tail = 0.55 * cm
    c.setFillColor(palette["gold"])
    c.setStrokeColor(palette["gold"])
    c.setLineWidth(1.2)
    c.roundRect(center_x - width / 2, center_y - height / 2,
                width, height, 3, fill=1, stroke=1)

    c.setFillColor(palette["gold_dark"])
    c.setStrokeColor(palette["gold"])
    c.line(center_x - width / 2, center_y,
           center_x - width / 2 - tail, center_y)
    c.line(center_x + width / 2, center_y,
           center_x + width / 2 + tail, center_y)

    font_size = 19
    while font_size > 14 and c.stringWidth(text, "Times-Bold", font_size) > width - 1.2 * cm:
        font_size -= 1
    c.setFillColor(colors.black)
    c.setFont("Times-Bold", font_size)
    c.drawCentredString(center_x, center_y - font_size * 0.35, text)
    c.restoreState()


def generate_diploma_pdf(
    student,
    diploma,
    speciality,
    template,
    qrcode_path: str | None,
    output_path: str,
    assets_dir: str | None = None,
) -> str:
    """
    Generate the premium diploma PDF (A4 landscape) and save it to output_path.
    Returns the output_path.
    """
    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    assets = assets_dir or os.path.join(os.path.dirname(__file__), "..", "..", "assets")
    logo_path  = os.path.join(assets, "logos",  "IST_logo.jpg")
    if not os.path.exists(logo_path):
        logo_path = os.path.join(assets, "logos", "ist_logo.png")
    flag_path  = os.path.join(assets, "flags",  "Logo_Gabon.png")
    seal_path  = os.path.join(assets, "seals",  "Logo_Gabon.png")
    bg_path    = os.path.join(assets, "backgrounds", "diploma_bg.png")

    # ── PAYSAGE : A4 tourné (842 x 595 pt) ────────────────────────────────────
    page_w, page_h = landscape(A4)

    # ── Level label extraction (handles both Enum instances and raw strings) ─
    clean_level = _enum_value(template.level).upper()
    layout = _template_layout(template)
    profile = LEVEL_PROFILES.get(clean_level, DEFAULT_LEVEL_PROFILE)
    if clean_level == "INGENIEUR":
        diploma_title =         "DIPLÔME D'INGÉNIEUR"
    elif clean_level in LEVEL_PROFILES:
        diploma_title = profile["title"]
    else:
        diploma_title = f"DIPLÔME DE {clean_level}"
    diploma_title = layout.get("title", diploma_title)
    jury_text = layout.get(
        "jury_text",
        "Vu le procès-verbal de validation des résultats du",
    )
    body_text = layout.get(
        "body_text",
        "Atteste que",
    )
    issue_place = layout.get("issue_place", "Libreville")
    qr_label = layout.get("qr_label", "Scannez pour vérifier")
    footer_text = layout.get(
        "footer_text",
        "En foi de quoi, le présent diplôme lui est établi "
        "pour servir et valoir ce que de droit.",
    )
    legal_text = layout.get(
        "legal_text",
        DEFAULT_LEGAL_TEXT,
    )
    director_title = layout.get(
        "director_title",
        "Le Directeur Général de l'IST",
    )
    director_name = layout.get(
        "director_name",
        "Pr. Jean Paul MAMBOUNDOU",
    )
    minister_title = layout.get(
        "minister_title",
        "Le Ministre de l'Enseignement Supérieur",
    )
    minister_subtitle = layout.get(
        "minister_subtitle",
        "et de la Recherche Scientifique",
    )
    minister_name = layout.get(
        "minister_name",
        "Pr. Charles Edgar MOMBO",
    )
    director_name = _professor_name(director_name)
    minister_name = _professor_name(minister_name)
    diploma_title = _clean_pdf_text(diploma_title)
    jury_text = _clean_pdf_text(jury_text)
    body_text = _clean_pdf_text(body_text)
    issue_place = _clean_pdf_text(issue_place)
    qr_label = _clean_pdf_text(qr_label)
    footer_text = _clean_pdf_text(footer_text)
    legal_text = _clean_pdf_text(legal_text)
    director_title = _clean_pdf_text(director_title)
    minister_title = _clean_pdf_text(minister_title)
    minister_subtitle = _clean_pdf_text(minister_subtitle)

    # ── Build with low-level canvas for full control ──────────────────────────
    c = canvas.Canvas(output_path, pagesize=landscape(A4))
    _s_last = (getattr(student, "last_name", None) or "").strip()
    _s_first = (getattr(student, "first_name", None) or "").strip()
    _spec_label = getattr(speciality, "name", None) or "—"
    c.setTitle(_clean_pdf_text(f"Diplôme - {_s_last} {_s_first}"))
    c.setAuthor("IST - Institut Supérieur des Technologies")
    c.setSubject(_clean_pdf_text(f"{diploma_title} en {_spec_label}"))

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 1: BACKGROUND
    # ══════════════════════════════════════════════════════════════════════════
    if os.path.exists(bg_path):
        c.drawImage(bg_path, 0, 0, page_w, page_h, preserveAspectRatio=False)
    else:
        _draw_level_background(c, page_w, page_h, profile)

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 2: SECURITY ROSETTES
    # ══════════════════════════════════════════════════════════════════════════
    _draw_security_rosette(c, 3 * cm, 3 * cm, radius=1.3 * cm)
    _draw_security_rosette(c, page_w - 3 * cm, 3 * cm, radius=1.3 * cm)
    _draw_security_rosette(c, page_w / 2, page_h / 2, radius=3.2 * cm)

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 3: DECORATIVE BORDERS
    # ══════════════════════════════════════════════════════════════════════════
    _draw_guilloche_border(c, page_w, page_h, profile)

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 4: HEADER — EMBLEM OF GABON, IST LOGO & STATE TITLE
    #  (vertical rhythm compressed to fit the shorter landscape height)
    # ══════════════════════════════════════════════════════════════════════════
    logo_target_h = 2.15 * cm
    header_top = page_h - 1.8 * cm
    logo_y = header_top - logo_target_h

    logo_w = 2.45 * cm
    _draw_safe_image(c, logo_path, 2.2 * cm, logo_y, width=logo_w, height=logo_target_h,
                     preserveAspectRatio=True, anchor="c", mask="auto")

    flag_w = 2.95 * cm
    _draw_safe_image(c, flag_path, page_w - 2.2 * cm - flag_w, logo_y,
                     width=flag_w, height=logo_target_h,
                     preserveAspectRatio=True, anchor="c", mask="auto")

    y_text = header_top - 0.25 * cm
    c.setFillColor(TEXT_DARK)
    c.setFont("Times-Bold", 12.5)
    c.drawCentredString(page_w / 2, y_text, "RÉPUBLIQUE GABONAISE")

    y_text -= 0.42 * cm
    c.setFont("Times-Italic", 9.5)
    c.setFillColor(colors.black)
    c.drawCentredString(page_w / 2, y_text, "Union — Travail — Justice")

    y_text -= 0.48 * cm
    c.setFillColor(colors.black)
    c.setFont("Times-Roman", 8.5)
    c.drawCentredString(
        page_w / 2,
        y_text,
        "MINISTÈRE DE L'ENSEIGNEMENT SUPÉRIEUR ET DE LA RECHERCHE",
    )
    y_text -= 0.36 * cm
    c.drawCentredString(page_w / 2, y_text, "SCIENTIFIQUE")

    y_sep1 = logo_y - 0.25 * cm
    _draw_decorative_separator(
        c, y_sep1, page_w, width_cm=11, style="ornate", palette=profile
    )

    y_ist = y_sep1 - 0.55 * cm
    c.setFillColor(TEXT_DARK)
    c.setFont("Times-Bold", 15)
    c.drawCentredString(page_w / 2, y_ist, "INSTITUT SUPÉRIEUR DE TECHNOLOGIE")

    y_ist -= 0.36 * cm
    c.setFont("Times-Bold", 10.5)
    c.setFillColor(colors.black)
    c.drawCentredString(page_w / 2, y_ist, "— I.S.T —")

    y_sep2 = y_ist - 0.38 * cm
    _draw_decorative_separator(
        c, y_sep2, page_w, width_cm=15, style="double", palette=profile
    )

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 5: DIPLOMA TITLE & SPECIALITY
    # ══════════════════════════════════════════════════════════════════════════
    y_title = y_sep2 - 0.92 * cm

    _draw_title_banner(
        c,
        page_w / 2,
        y_title,
        20.5 * cm,
        1.20 * cm,
        diploma_title,
        profile,
    )

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 6: BODY — STUDENT INFO & FORMULA (wide landscape rhythm)
    # ══════════════════════════════════════════════════════════════════════════
    body_max_w = 25.4 * cm
    y_jury = y_title - 1.05 * cm
    c.setFillColor(colors.black)
    legal_last_y = y_jury
    if legal_text:
        legal_last_y = _draw_wrapped_text(
            c,
            legal_text,
            page_w / 2,
            y_jury,
            body_max_w,
            "Times-Italic",
            8.1,
            0.37 * cm,
        )
    else:
        c.setFont("Times-Italic", 8.8)
        c.drawCentredString(page_w / 2, y_jury, jury_text)

    y_validation = legal_last_y - 0.68 * cm
    c.setFillColor(TEXT_DARK)
    _draw_wrapped_text(
        c,
        f"{jury_text} {format_date_fr(diploma.obtention_date)}",
        page_w / 2,
        y_validation,
        body_max_w,
        "Times-Italic",
        10.2,
        0.42 * cm,
    )

    y_attestation = y_validation - 0.72 * cm
    c.setFillColor(colors.black)
    full_name = _clean_pdf_text(f"{(getattr(student, 'last_name', None) or '').upper()} {getattr(student, 'first_name', None) or ''}")
    birth_str = format_date_fr(student.birth_date)
    civil_title = _civil_title(getattr(student, "gender", None))
    born_label = _born_label(getattr(student, "gender", None))
    attestation_line = (
        f"{body_text} {civil_title} {full_name}, {born_label} le {birth_str} "
        f"à {_clean_pdf_text(student.birth_place)},"
    )
    attest_font_size = 14
    while (
        attest_font_size > 11
        and c.stringWidth(attestation_line, "Times-Bold", attest_font_size) > body_max_w
    ):
        attest_font_size -= 0.5
    attestation_last_y = _draw_wrapped_text(
        c,
        attestation_line,
        page_w / 2,
        y_attestation,
        body_max_w,
        "Times-Bold",
        attest_font_size,
        0.50 * cm,
    )

    y_diploma = attestation_last_y - 0.70 * cm
    c.setFillColor(colors.black)
    upper_title = diploma_title.upper()
    if upper_title.startswith(("DIPLÔME", "DIPLOME", "BREVET", "CERTIFICAT", "MASTER", "LICENCE", "DOCTORAT", "DUT", "BTS")):
        obtained_line = f"a obtenu le {diploma_title}"
    else:
        obtained_line = f"a obtenu le diplôme de {diploma_title}"
    obt_font_size = 14
    while (
        obt_font_size > 10.5
        and c.stringWidth(obtained_line, "Times-Bold", obt_font_size) > body_max_w
    ):
        obt_font_size -= 0.5
    c.setFont("Times-Bold", obt_font_size)
    c.drawCentredString(
        page_w / 2,
        y_diploma,
        obtained_line,
    )

    y_details = y_diploma - 0.78 * cm
    mention_key = _enum_value(diploma.mention)
    mention_label = _clean_pdf_text(MENTION_LABELS.get(mention_key, mention_key))
    spec_dept = (getattr(speciality, "department", "") or "").lower()
    spec_code = (getattr(speciality, "code", "") or "").upper()
    filiere = _clean_pdf_text(getattr(diploma, "filiere", None) or (
        "Management"
        if "management" in spec_dept or spec_code in {"MGE", "GFC", "MKT", "GRH", "MPR"}
        else "Informatique"
    ))
    specialty_name = _clean_pdf_text(
        getattr(diploma, "option_name", None)
        or getattr(speciality, "name", None)
        or "—"
    )
    c.setFillColor(colors.black)
    details_last_y = _draw_wrapped_text(
        c,
        f"Filière : {filiere}    |    Spécialité : {specialty_name}",
        page_w / 2,
        y_details,
        body_max_w,
        "Times-Roman",
        10.8,
        0.44 * cm,
    )
    c.setFillColor(colors.black)
    details_last_y = _draw_wrapped_text(
        c,
        f"Mention : {mention_label}",
        page_w / 2,
        details_last_y - 0.50 * cm,
        body_max_w,
        "Times-Bold",
        10.5,
        0.42 * cm,
    )
    nationality = _clean_pdf_text(getattr(student, "nationality", None) or "—")
    gender = _clean_pdf_text(getattr(student, "gender", None) or "—")
    c.setFillColor(colors.black)
    details_last_y = _draw_wrapped_text(
        c,
        f"Nationalité : {nationality}    |    Sexe : {gender}",
        page_w / 2,
        details_last_y - 0.48 * cm,
        body_max_w,
        "Times-Roman",
        9.8,
        0.40 * cm,
    )
    c.setFillColor(colors.black)
    details_last_y = _draw_wrapped_text(
        c,
        f"Année académique : {_clean_pdf_text(diploma.academic_year)}    |    "
        f"Matricule : {_clean_pdf_text(student.matricule)}",
        page_w / 2,
        details_last_y - 0.48 * cm,
        body_max_w,
        "Times-Roman",
        9.8,
        0.40 * cm,
    )

    y_issue = max(details_last_y - 0.62 * cm, 5.70 * cm)
    c.setFillColor(colors.black)
    c.setFont("Times-Italic", 9.8)
    c.drawCentredString(
        page_w / 2,
        y_issue,
        f"Fait à {issue_place}, le {format_date_fr(diploma.obtention_date)}",
    )
    c.setFillColor(colors.black)
    c.setFont("Times-Italic", 8.8)
    c.drawCentredString(page_w / 2, y_issue - 0.45 * cm, footer_text)

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 7: SIGNATURE ZONES + QR CODE
    #  Impétrant (left) — QR Code (between Impétrant & DG) — DG (center) — Ministre (right)
    # ══════════════════════════════════════════════════════════════════════════
    y_sigs = 4.55 * cm
    impetrant_sig_w = 5.6 * cm
    x_impetrant = 1.6 * cm

    qr_size = 2.35 * cm
    qr_x = 7.90 * cm
    qr_y = 2.05 * cm

    dir_sig_w = 6.8 * cm
    x_dir = 11.05 * cm

    min_sig_w = 8.0 * cm
    x_min = page_w - 1.6 * cm - min_sig_w

    c.setFillColor(colors.black)
    c.setFont("Times-Bold", 9.5)
    c.drawCentredString(
        x_impetrant + impetrant_sig_w / 2,
        y_sigs,
        "Signature de l'impétrant",
    )

    c.setFont("Times-Bold", 9.5)
    c.drawCentredString(x_dir + dir_sig_w / 2, y_sigs, director_title)
    c.setFont("Times-Bold", 10)
    c.drawCentredString(
        x_dir + dir_sig_w / 2,
        y_sigs - 0.56 * cm,
        director_name,
    )

    c.setFont("Times-Bold", 9)
    c.drawCentredString(x_min + min_sig_w / 2, y_sigs, minister_title)
    c.setFont("Times-Bold", 8.5)
    c.drawCentredString(
        x_min + min_sig_w / 2,
        y_sigs - 0.34 * cm,
        minister_subtitle,
    )
    c.setFont("Times-Bold", 10)
    c.drawCentredString(
        x_min + min_sig_w / 2,
        y_sigs - 0.70 * cm,
        minister_name,
    )

    biometric_path = getattr(student, "biometric_signature_path", None)
    physical_path = getattr(student, "physical_signature_path", None)
    if not physical_path:
        physical_path = getattr(student, "signature_path", None)

    for index, signature_path in enumerate((biometric_path, physical_path)):
        box_x = x_impetrant + index * impetrant_sig_w / 2
        box_w = impetrant_sig_w / 2
        _draw_safe_image(
            c,
            signature_path,
            box_x + 0.10 * cm,
            y_sigs - 1.55 * cm,
            width=box_w - 0.20 * cm,
            height=0.95 * cm,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )

    # ══════════════════════════════════════════════════════════════════════════
    #  LAYER 8: QR CODE — next to impétrant and Directeur Général
    # ══════════════════════════════════════════════════════════════════════════
    if qrcode_path and os.path.exists(qrcode_path):
        pad = 2.5
        c.setStrokeColor(profile["gold"])
        c.setLineWidth(1.2)
        c.rect(qr_x - pad, qr_y - pad,
               qr_size + 2 * pad, qr_size + 2 * pad)
        _draw_safe_image(c, qrcode_path, qr_x, qr_y, qr_size, qr_size)
    else:
        c.setFillColor(colors.lightgrey)
        c.rect(qr_x, qr_y, qr_size, qr_size, fill=1)
        c.setFillColor(colors.black)
        c.setFont("Times-Roman", 6)
        c.drawCentredString(qr_x + qr_size / 2, qr_y + qr_size / 2, "QR Code")

    c.setFillColor(colors.black)
    c.setFont("Times-Roman", 7.8)
    c.drawCentredString(qr_x + qr_size / 2, qr_y - 0.36 * cm, qr_label)

    c.save()
    return output_path