"""
IST Diploma Management — Desktop Application
CustomTkinter UI — Full-featured diploma management system
"""
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import requests
import json
import mimetypes
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageTk, ImageDraw
import io
import base64
import webbrowser
from document_import import (
    DIPLOMA_TYPE_LABELS,
    normalize_diploma_type,
    normalize_text,
    parse_document,
    parse_documents,
)

# ── Config ───────────────────────────────────────────────────────────────────
LOCAL_API_BASE = "http://127.0.0.1:8000/api/v1"
ONLINE_API_BASE = "https://ist-ga.com/api/v1"
APP_DIR = (
    Path(sys._MEIPASS) / "desktop"
    if getattr(sys, "frozen", False)
    else Path(__file__).parent
)


def _desktop_config_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA", Path.home())) / "IST_Diplomes"
    else:
        base = Path(__file__).parent
    base.mkdir(parents=True, exist_ok=True)
    return base / "desktop_config.json"


def _load_saved_api_base() -> str:
    env_val = os.getenv("API_BASE")
    if env_val:
        return env_val.strip().rstrip("/")
    cfg_path = _desktop_config_path()
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            val = str(data.get("api_base") or "").strip().rstrip("/")
            if val:
                return val
        except Exception:
            pass
    return LOCAL_API_BASE


def _save_api_base(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    if not cleaned.endswith("/api/v1"):
        cleaned = cleaned + "/api/v1"
    try:
        _desktop_config_path().write_text(
            json.dumps({"api_base": cleaned}, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
    return cleaned


API_BASE = _load_saved_api_base()

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# IST Color Palette
COLORS = {
    "primary":    "#1E3A5F",
    "secondary":  "#C8A951",
    "accent":     "#2E86AB",
    "bg_dark":    "#0F1E30",
    "bg_mid":     "#162840",
    "bg_card":    "#1A3352",
    "text":       "#E8EFF7",
    "text_muted": "#8BA3BE",
    "success":    "#27AE60",
    "warning":    "#F39C12",
    "error":      "#E74C3C",
    "border":     "#2A4A6B",
}

MENTIONS = ["PASSABLE", "ASSEZ_BIEN", "BIEN", "TRES_BIEN", "FELICITATIONS"]
MENTION_LABELS = {
    "PASSABLE":      "Passable",
    "ASSEZ_BIEN":    "Assez Bien",
    "BIEN":          "Bien",
    "TRES_BIEN":     "Très Bien",
    "FELICITATIONS": "Félicitations du Jury",
}
STATUS_COLORS = {
    "BROUILLON":     "#8BA3BE",
    "EN_VALIDATION": "#F39C12",
    "VALIDE":        "#27AE60",
    "IMPRIME":       "#2E86AB",
    "REMIS":         "#C8A951",
    "REJETE":        "#E74C3C",
}


def _filiere_for_speciality(speciality: dict) -> str:
    department = str(speciality.get("department") or "").lower()
    code = str(speciality.get("code") or "").upper()
    return (
        "Management"
        if "management" in department or code in {"MGE", "GFC", "MKT", "GRH", "MPR"}
        else "Informatique"
    )


def _filiere_for_student(student: dict, specialities: list) -> str:
    speciality = next(
        (item for item in specialities if item.get("id") == student.get("speciality_id")),
        {},
    )
    return _filiere_for_speciality(speciality)


# ══════════════════════════════════════════════════════════════════════════════
#  API CLIENT
# ══════════════════════════════════════════════════════════════════════════════

class APIClient:
    def __init__(self):
        self.token: str | None = None
        self.user_info: dict   = {}
        self.session = requests.Session()
        self.base_url: str = API_BASE
        self.set_base_url(API_BASE, persist=False)

    def set_base_url(self, url: str, persist: bool = True) -> str:
        cleaned = (url or LOCAL_API_BASE).strip().rstrip("/")
        if not cleaned.endswith("/api/v1"):
            cleaned = cleaned + "/api/v1"
        self.base_url = cleaned
        self.session.trust_env = not cleaned.startswith(("http://127.0.0.1", "http://localhost"))
        if persist:
            _save_api_base(cleaned)
        return cleaned

    def server_root(self) -> str:
        return self.base_url.replace("/api/v1", "").rstrip("/")

    def _headers(self):
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def login(self, email: str, password: str) -> dict:
        r = self.session.post(f"{self.base_url}/auth/login",
                              json={"email": email, "password": password}, timeout=12)
        r.raise_for_status()
        data = r.json()
        self.token     = data["access_token"]
        self.user_info = data
        return data



    def _raise_for_status(self, r):
        """Raise RuntimeError with the backend's detail message if available."""
        if not r.ok:
            try:
                body = r.json()
                detail = body.get("detail", "")
                if isinstance(detail, list):
                    # Pydantic validation errors
                    msgs = []
                    for err in detail:
                        loc = " → ".join(str(l) for l in err.get("loc", []))
                        msg = err.get("msg", "")
                        msgs.append(f"{loc}: {msg}" if loc else msg)
                    detail = "\n".join(msgs)
                if detail:
                    raise RuntimeError(f"Erreur {r.status_code}: {detail}")
            except (ValueError, AttributeError):
                pass
            r.raise_for_status()

    def get(self, path: str, params: dict | None = None) -> dict | list:
        r = self.session.get(f"{self.base_url}{path}", headers=self._headers(), params=params, timeout=15)
        self._raise_for_status(r)
        return r.json()

    def post(self, path: str, data: dict, timeout: int = 15) -> dict:
        r = self.session.post(f"{self.base_url}{path}", headers=self._headers(),
                              json=data, timeout=timeout)
        self._raise_for_status(r)
        return r.json()

    def put(self, path: str, data: dict) -> dict:
        r = self.session.put(f"{self.base_url}{path}", headers=self._headers(),
                             json=data, timeout=15)
        self._raise_for_status(r)
        return r.json()

    def delete(self, path: str, data: dict | None = None) -> dict:
        r = self.session.delete(f"{self.base_url}{path}", headers=self._headers(),
                                json=data, timeout=15)
        self._raise_for_status(r)
        return r.json()


    def upload_file(self, path: str, field: str, filepath: str) -> dict:
        mime_type = mimetypes.guess_type(filepath)[0] or "application/octet-stream"
        with open(filepath, "rb") as f:
            files = {field: (os.path.basename(filepath), f, mime_type)}
            headers = {}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            r = self.session.post(f"{self.base_url}{path}", headers=headers, files=files, timeout=30)
        self._raise_for_status(r)
        return r.json()

    def download_pdf(self, diploma_id: str, save_path: str) -> str:
        r = self.session.get(f"{self.base_url}/diplomas/{diploma_id}/pdf",
                             headers=self._headers(), stream=True, timeout=(15, 120))
        self._raise_for_status(r)
        with open(save_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        return save_path

    def download_bulk_pdf(self, payload: dict, save_path: str) -> str:
        r = self.session.post(
            f"{self.base_url}/diplomas/bulk-pdf",
            headers=self._headers(),
            json=payload,
            stream=True,
            timeout=(20, 600),
        )
        self._raise_for_status(r)
        with open(save_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        return save_path

    def download_backup(
        self,
        export_format: str,
        password: str,
        save_path: str,
    ) -> str:
        r = self.session.post(
            f"{self.base_url}/backups/{export_format}",
            headers=self._headers(),
            json={"password": password},
            stream=True,
            timeout=60,
        )
        self._raise_for_status(r)
        with open(save_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        return save_path


api = APIClient()


# ══════════════════════════════════════════════════════════════════════════════
#  HELPER WIDGETS
# ══════════════════════════════════════════════════════════════════════════════

class IST_Label(ctk.CTkLabel):
    def __init__(self, master, text, size=13, bold=False, color=None, **kw):
        font = ctk.CTkFont(family="Segoe UI", size=size,
                           weight="bold" if bold else "normal")
        super().__init__(master, text=text, font=font,
                         text_color=color or COLORS["text"], **kw)


class IST_Button(ctk.CTkButton):
    def __init__(self, master, text, command=None, variant="primary", width=160, **kw):
        bg = {
            "primary":   COLORS["primary"],
            "secondary": COLORS["secondary"],
            "success":   COLORS["success"],
            "danger":    COLORS["error"],
            "accent":    COLORS["accent"],
        }.get(variant, COLORS["primary"])
        hover = {
            "primary":   "#2A4F80",
            "secondary": "#D4B86A",
            "success":   "#2ECC71",
            "danger":    "#C0392B",
            "accent":    "#3BA0CC",
        }.get(variant, "#2A4F80")
        super().__init__(
            master, text=text, command=command,
            fg_color=bg, hover_color=hover,
            corner_radius=8, width=width,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            **kw,
        )


class StatusBadge(ctk.CTkLabel):
    def __init__(self, master, status: str, **kw):
        label = status.replace("_", " ")
        color = STATUS_COLORS.get(status, COLORS["text_muted"])
        super().__init__(
            master, text=f"  {label}  ",
            fg_color=color, text_color="white",
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            **kw,
        )


class IST_Card(ctk.CTkFrame):
    def __init__(self, master, **kw):
        super().__init__(
            master,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
            **kw,
        )


class PasswordInputDialog(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        title="🔒 Sécurité — Confirmation Required",
        prompt="Veuillez entrer votre mot de passe pour autoriser cette suppression :",
        button_text="✔ Valider & Supprimer",
    ):
        super().__init__(master)
        self.title(title)
        self.geometry("440x230")
        self.resizable(False, False)
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])
        self.result = None

        IST_Label(self, "🔒  Authentification Sécurisée", size=16, bold=True).pack(padx=20, pady=(20, 5), anchor="w")
        IST_Label(self, prompt, size=11, color=COLORS["text_muted"], wraplength=400).pack(padx=20, pady=(0, 15), anchor="w")

        self.entry = ctk.CTkEntry(self, show="*", placeholder_text="Votre mot de passe...",
                                  fg_color=COLORS["bg_mid"], border_color=COLORS["border"],
                                  text_color=COLORS["text"], height=38)
        self.entry.pack(fill="x", padx=20, pady=5)
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda e: self._ok())

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=15)
        IST_Button(btn_frame, "✖ Annuler", command=self.destroy, variant="danger", width=120).pack(side="left")
        IST_Button(btn_frame, button_text, command=self._ok, variant="success", width=160).pack(side="right")

    def _ok(self):
        val = self.entry.get().strip()
        if val:
            self.result = val
            self.destroy()

    def get_password(self):
        self.master.wait_window(self)
        return self.result


class IST_Entry(ctk.CTkEntry):

    def __init__(self, master, placeholder="", **kw):
        super().__init__(
            master,
            placeholder_text=placeholder,
            fg_color=COLORS["bg_dark"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            placeholder_text_color=COLORS["text_muted"],
            corner_radius=8,
            **kw,
        )


class IST_Combobox(ctk.CTkComboBox):
    def __init__(self, master, values=None, **kw):
        super().__init__(
            master,
            values=values or [],
            fg_color=COLORS["bg_dark"],
            border_color=COLORS["border"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["accent"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["bg_card"],
            dropdown_text_color=COLORS["text"],
            dropdown_hover_color=COLORS["primary"],
            corner_radius=8,
            **kw,
        )


# ══════════════════════════════════════════════════════════════════════════════
#  LOGIN SCREEN
# ══════════════════════════════════════════════════════════════════════════════

class LoginScreen(ctk.CTk):
    def __init__(self, on_success):
        super().__init__()
        self.on_success  = on_success
        self.title("IST — Système de Gestion des Diplômes")
        self.geometry("520x740")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()

    def _build(self):
        # Logo / branding
        logo_frame = ctk.CTkFrame(self, fg_color="transparent")
        logo_frame.pack(pady=(40, 8))

        _logo_path = APP_DIR / "assets" / "ist_logo.png"
        try:
            _pil = Image.open(_logo_path).convert("RGBA")
            _ctk_logo = ctk.CTkImage(light_image=_pil, dark_image=_pil, size=(140, 120))
            ctk.CTkLabel(logo_frame, image=_ctk_logo, text="",
                         fg_color="transparent").pack()
        except Exception:
            # Fallback drawn monogram
            canvas = tk.Canvas(logo_frame, width=120, height=120,
                               bg=COLORS["bg_dark"], highlightthickness=0)
            canvas.pack()
            canvas.create_oval(5, 5, 115, 115, fill=COLORS["primary"],
                               outline=COLORS["secondary"], width=3)
            canvas.create_text(60, 55, text="IST", fill=COLORS["secondary"],
                               font=("Segoe UI", 28, "bold"))

        IST_Label(self, "Système de Gestion des Diplômes",
                  size=16, bold=True, color=COLORS["text"]).pack(pady=(8, 2))
        IST_Label(self, "Institut Supérieur de Technologie",
                  size=11, color=COLORS["text_muted"]).pack(pady=(0, 28))

        # Login card
        card = IST_Card(self)
        card.pack(padx=60, fill="x")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=30, pady=30, fill="x")

        IST_Label(inner, "Connexion", size=18, bold=True).pack(anchor="w", pady=(0, 14))

        IST_Label(inner, "Serveur", size=11, color=COLORS["text_muted"]).pack(anchor="w")
        server_choices = [
            "Local (127.0.0.1:8000)",
            "En ligne (https://ist-ga.com)",
        ]
        self.server_combo = IST_Combobox(
            inner,
            values=server_choices,
            width=380,
            command=self._on_server_selected,
        )
        self.server_combo.set(
            server_choices[1] if "ist-ga.com" in api.base_url else server_choices[0]
        )
        self.server_combo.pack(fill="x", pady=(4, 12))

        IST_Label(inner, "Adresse Email", size=11, color=COLORS["text_muted"]).pack(anchor="w")
        self.email_entry = IST_Entry(inner, placeholder="admin@ist.edu", width=380)
        self.email_entry.pack(fill="x", pady=(4, 12))
        self.email_entry.insert(0, "admin@ist.edu")

        IST_Label(inner, "Mot de passe", size=11, color=COLORS["text_muted"]).pack(anchor="w")
        self.pass_entry = IST_Entry(inner, placeholder="••••••••", show="•", width=380)
        self.pass_entry.pack(fill="x", pady=(4, 20))
        self.pass_entry.insert(0, "Admin@IST2026")

        self.error_lbl = IST_Label(inner, "", size=11, color=COLORS["error"])
        self.error_lbl.pack(pady=(0, 8))

        self.login_btn = IST_Button(inner, "Se connecter", command=self._login,
                                    variant="primary", width=380)
        self.login_btn.pack(fill="x")

        self.pass_entry.bind("<Return>", lambda e: self._login())

        IST_Label(self, "© 2026 IST — Tous droits réservés",
                  size=9, color=COLORS["text_muted"]).pack(side="bottom", pady=15)

    def _on_server_selected(self, choice: str):
        if "ist-ga.com" in choice:
            api.set_base_url(ONLINE_API_BASE)
        else:
            api.set_base_url(LOCAL_API_BASE)

    def _login(self):
        email = self.email_entry.get().strip()
        passwd = self.pass_entry.get()
        if not email or not passwd:
            self.error_lbl.configure(text="Veuillez remplir tous les champs")
            return

        self.login_btn.configure(state="disabled", text="Connexion en cours...")
        self.error_lbl.configure(text="")

        def do_login():
            try:
                api.login(email, passwd)
                self.after(0, lambda: (self.destroy(), self.on_success()))
            except requests.exceptions.ConnectionError:
                self.after(0, lambda: self._show_error(
                    "Impossible de se connecter au serveur. Vérifiez que le backend est démarré."))
            except requests.exceptions.HTTPError:
                self.after(0, lambda: self._show_error("Identifiants incorrects"))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda m=err_msg: self._show_error(f"Erreur: {m}"))

        threading.Thread(target=do_login, daemon=True).start()

    def _show_error(self, msg):
        self.error_lbl.configure(text=msg)
        self.login_btn.configure(state="normal", text="Se connecter")


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN APPLICATION WINDOW
# ══════════════════════════════════════════════════════════════════════════════

class MainApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("IST — Gestion des Diplômes Universitaires")
        self.geometry("1400x880")
        self.minsize(1100, 700)
        self.configure(fg_color=COLORS["bg_dark"])

        self._specialities = []
        self._templates    = []
        self._current_page = None

        self._load_resources()
        self._build_ui()
        self._load_meta()

    def _load_resources(self):
        """Pre-load specialities and templates."""
        try:
            self._specialities = api.get("/specialities")
            self._templates    = api.get("/templates")
        except Exception:
            pass

    def _build_ui(self):
        # ── Sidebar ──────────────────────────────────────────────────────────
        self.sidebar = ctk.CTkFrame(
            self, width=240,
            fg_color=COLORS["bg_mid"],
            corner_radius=0,
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Sidebar header
        hdr = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        hdr.pack(fill="x", padx=15, pady=(18, 8))

        _logo_path = APP_DIR / "assets" / "ist_logo.png"
        try:
            _pil = Image.open(_logo_path).convert("RGBA")
            _ctk_logo = ctk.CTkImage(light_image=_pil, dark_image=_pil, size=(72, 62))
            ctk.CTkLabel(hdr, image=_ctk_logo, text="",
                         fg_color="transparent").pack()
        except Exception:
            canvas = tk.Canvas(hdr, width=60, height=60,
                               bg=COLORS["bg_mid"], highlightthickness=0)
            canvas.pack()
            canvas.create_oval(2, 2, 58, 58, fill=COLORS["primary"],
                               outline=COLORS["secondary"], width=2)
            canvas.create_text(30, 30, text="IST", fill=COLORS["secondary"],
                               font=("Segoe UI", 13, "bold"))

        IST_Label(self.sidebar, "IST Diplômes", size=14, bold=True).pack(pady=(4, 2))
        self.user_label = IST_Label(self.sidebar, f"Connecté : {api.user_info.get('full_name','Admin')}",
                                    size=9, color=COLORS["text_muted"])
        self.user_label.pack()


        ctk.CTkFrame(self.sidebar, height=1, fg_color=COLORS["border"]).pack(
            fill="x", padx=15, pady=15)

        # Nav items
        self.nav_buttons = {}
        nav_items = [
            ("🏠", "Tableau de Bord",   "dashboard"),
            ("👨‍🎓", "Étudiants",          "students"),
            ("🎓", "Diplômes",           "diplomas"),
            ("🔍", "Vérification QR",    "verify"),
            ("⚙️", "Configuration",      "config"),
        ]
        for icon, label, key in nav_items:
            btn = ctk.CTkButton(
                self.sidebar,
                text=f"  {icon}  {label}",
                anchor="w",
                fg_color="transparent",
                hover_color=COLORS["bg_card"],
                text_color=COLORS["text"],
                font=ctk.CTkFont(family="Segoe UI", size=13),
                height=44,
                corner_radius=8,
                command=lambda k=key: self._navigate(k),
            )
            btn.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[key] = btn

        # Bottom logout
        ctk.CTkFrame(self.sidebar, height=1, fg_color=COLORS["border"]).pack(
            fill="x", padx=15, pady=10, side="bottom")
        ctk.CTkButton(
            self.sidebar, text="  🚪  Déconnexion", anchor="w",
            fg_color="transparent", hover_color=COLORS["error"],
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            height=40, corner_radius=8,
            command=self._logout,
        ).pack(fill="x", padx=10, pady=(0, 20), side="bottom")

        # ── Main content area ─────────────────────────────────────────────────
        self.content = ctk.CTkFrame(self, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)

        # Navigate to dashboard by default
        self._navigate("dashboard")

    def _load_meta(self):
        threading.Thread(target=self._refresh_resources, daemon=True).start()

    def _refresh_resources(self):
        try:
            self._specialities = api.get("/specialities")
            self._templates    = api.get("/templates")
        except Exception:
            pass

    def _navigate(self, page: str):
        # Highlight active nav
        for key, btn in self.nav_buttons.items():
            btn.configure(
                fg_color=COLORS["primary"] if key == page else "transparent",
                text_color="white" if key == page else COLORS["text"],
            )

        # Clear content
        for w in self.content.winfo_children():
            w.destroy()

        self._current_page = page
        pages = {
            "dashboard": DashboardPage,
            "students":  StudentsPage,
            "diplomas":  DiplomasPage,
            "verify":    VerifyPage,
            "config":    ConfigPage,
        }
        PageClass = pages.get(page, DashboardPage)
        PageClass(self.content, self).pack(fill="both", expand=True)

    def _logout(self):
        if messagebox.askyesno("Déconnexion", "Voulez-vous vous déconnecter ?"):
            api.token = None
            self.destroy()
            launch_login()


# ══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD PAGE
# ══════════════════════════════════════════════════════════════════════════════

class DashboardPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app: MainApp):
        super().__init__(master, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.app = app
        self._build()

    def _build(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=30, pady=(25, 10))
        IST_Label(hdr, "🏠  Tableau de Bord", size=22, bold=True).pack(side="left")
        IST_Button(hdr, "↻  Actualiser", command=self._refresh,
                   variant="accent", width=130).pack(side="right")

        self.stats_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.stats_frame.pack(fill="x", padx=30, pady=(10, 20))

        self.recent_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.recent_frame.pack(fill="both", expand=True, padx=30)

        self._refresh()

    def _refresh(self):
        threading.Thread(target=self._load_data, daemon=True).start()

    def _load_data(self):
        try:
            data = api.get("/dashboard")
            self.after(0, lambda: self._render(data))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda m=err_msg: self._show_error(m))

    def _render(self, data: dict):
        for w in self.stats_frame.winfo_children(): w.destroy()
        for w in self.recent_frame.winfo_children(): w.destroy()

        # ── KPI cards ─────────────────────────────────────────────────────────
        kpis = [
            ("👨‍🎓", "Étudiants",   data["total_students"],   COLORS["accent"]),
            ("🎓", "Diplômes",     data["total_diplomas"],   COLORS["primary"]),
            ("✅", "Validés",      data["diplomas_valides"],  COLORS["success"]),
            ("🖨️", "Imprimés",    data["diplomas_imprimes"], COLORS["secondary"]),
            ("📦", "Remis",       data["diplomas_remis"],    COLORS["warning"]),
            ("📝", "Brouillons",   data["diplomas_brouillon"],COLORS["text_muted"]),
        ]
        for col, (icon, label, value, color) in enumerate(kpis):
            card = IST_Card(self.stats_frame)
            card.grid(row=0, column=col, padx=8, pady=8, sticky="ew")
            self.stats_frame.columnconfigure(col, weight=1)

            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(padx=18, pady=16)

            IST_Label(inner, icon, size=28).pack()
            IST_Label(inner, str(value), size=30, bold=True, color=color).pack()
            IST_Label(inner, label, size=11, color=COLORS["text_muted"]).pack()

        # ── Recent students ────────────────────────────────────────────────────
        left = IST_Card(self.recent_frame)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        IST_Label(left, "👨‍🎓  Derniers Étudiants Inscrits", size=14, bold=True).pack(
            anchor="w", padx=15, pady=(12, 8))

        headers = ["Matricule", "Nom Complet", "Date inscription"]
        h_frame = ctk.CTkFrame(left, fg_color=COLORS["bg_mid"])
        h_frame.pack(fill="x", padx=10, pady=(0, 4))
        for h in headers:
            IST_Label(h_frame, h, size=10, bold=True, color=COLORS["text_muted"]).pack(
                side="left", padx=12, pady=6, expand=True)

        for s in data.get("recent_students", []):
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=2)
            IST_Label(row, s.get("matricule",""), size=10).pack(side="left", padx=12, expand=True)
            name = f"{s.get('last_name','')} {s.get('first_name','')}"
            IST_Label(row, name, size=10).pack(side="left", padx=12, expand=True)
            IST_Label(row, s.get("created_at","")[:10], size=10,
                      color=COLORS["text_muted"]).pack(side="left", padx=12, expand=True)

        # ── Recent diplomas ────────────────────────────────────────────────────
        right = IST_Card(self.recent_frame)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        IST_Label(right, "🎓  Derniers Diplômes", size=14, bold=True).pack(
            anchor="w", padx=15, pady=(12, 8))

        for d in data.get("recent_diplomas", []):
            row = IST_Card(right)
            row.pack(fill="x", padx=10, pady=4)
            r_inner = ctk.CTkFrame(row, fg_color="transparent")
            r_inner.pack(fill="x", padx=12, pady=8)
            IST_Label(r_inner, d.get("serial_number",""), size=10, bold=True).pack(side="left")
            status = d.get("status","")
            StatusBadge(r_inner, status).pack(side="right")

    def _show_error(self, msg):
        for w in self.stats_frame.winfo_children(): w.destroy()
        IST_Label(self.stats_frame,
                  f"⚠️  Erreur de connexion au serveur: {msg}\n\nVérifiez que le serveur ({api.server_root()}) est accessible.",
                  size=12, color=COLORS["error"]).pack(padx=20, pady=40)


# ══════════════════════════════════════════════════════════════════════════════
#  STUDENTS PAGE
# ══════════════════════════════════════════════════════════════════════════════

class StudentsPage(ctk.CTkFrame):
    def __init__(self, master, app: MainApp):
        super().__init__(master, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.app = app
        self._students: list = []
        self._build()

    def _build(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=30, pady=(25, 10))
        IST_Label(hdr, "👨‍🎓  Gestion des Étudiants", size=22, bold=True).pack(side="left")

        btns = ctk.CTkFrame(hdr, fg_color="transparent")
        btns.pack(side="right")
        IST_Button(btns, "↻  Actualiser", command=self._load,
                   variant="accent", width=130).pack(side="left", padx=4)
        IST_Button(btns, "➕  Ajouter Étudiant", command=self._open_add,
                   variant="success", width=180).pack(side="left", padx=4)

        # Search bar
        search_frame = IST_Card(self)
        search_frame.pack(fill="x", padx=30, pady=(0, 15))
        s_inner = ctk.CTkFrame(search_frame, fg_color="transparent")
        s_inner.pack(fill="x", padx=15, pady=12)

        IST_Label(s_inner, "🔍", size=16).pack(side="left", padx=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace("w", lambda *a: self._filter())
        entry = IST_Entry(s_inner, placeholder="Rechercher par nom, prénom, matricule...",
                          textvariable=self.search_var)
        entry.pack(side="left", fill="x", expand=True)

        # Table
        table_card = IST_Card(self)
        table_card.pack(fill="both", expand=True, padx=30, pady=(0, 20))

        # Column headers
        col_specs = [
            ("Matricule", 155, "w"),
            ("Nom", 145, "w"),
            ("Prénom", 145, "w"),
            ("Spécialité", 210, "w"),
            ("Date inscription", 125, "w"),
            ("Actions", 120, "e"),
        ]
        h_frame = ctk.CTkFrame(table_card, fg_color=COLORS["bg_mid"])
        h_frame.pack(fill="x", padx=1, pady=(1, 0))
        for col_idx, (col, min_w, anchor) in enumerate(col_specs):
            h_frame.columnconfigure(col_idx, weight=1 if col_idx == 3 else 0, minsize=min_w)
            IST_Label(h_frame, col, size=11, bold=True,
                      color=COLORS["text_muted"], anchor=anchor).grid(
                row=0, column=col_idx, padx=10, pady=10, sticky="ew")

        # Scrollable rows
        self.rows_frame = ctk.CTkScrollableFrame(
            table_card, fg_color="transparent", corner_radius=0)
        self.rows_frame.pack(fill="both", expand=True, padx=1, pady=1)

        self._load()

    def _load(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            data = api.get("/students", params={"limit": 200})
            self._students = data
            self.after(0, self._render)
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda m=err_msg: messagebox.showerror("Erreur", m))

    def _filter(self):
        q = self.search_var.get().lower()
        filtered = [s for s in self._students if
                    q in s.get("last_name","").lower() or
                    q in s.get("first_name","").lower() or
                    q in s.get("matricule","").lower()] if q else self._students
        self._render_rows(filtered)

    def _render(self):
        self._render_rows(self._students)

    def _render_rows(self, students):
        for w in self.rows_frame.winfo_children(): w.destroy()

        spec_map = {s["id"]: s["name"] for s in self.app._specialities}
        col_widths = [155, 145, 145, 210, 125, 120]

        for i, s in enumerate(students):
            row_bg = COLORS["bg_card"] if i % 2 == 0 else COLORS["bg_mid"]
            row = ctk.CTkFrame(self.rows_frame, fg_color=row_bg, corner_radius=0, height=44)
            row.pack(fill="x")
            for col_idx, min_w in enumerate(col_widths):
                row.columnconfigure(col_idx, weight=1 if col_idx == 3 else 0, minsize=min_w)

            IST_Label(row, s.get("matricule",""), size=10,
                      color=COLORS["secondary"], anchor="w").grid(row=0, column=0, padx=10, pady=8, sticky="ew")
            IST_Label(row, s.get("last_name","").upper(), size=11,
                      bold=True, anchor="w").grid(row=0, column=1, padx=10, pady=8, sticky="ew")
            IST_Label(row, s.get("first_name",""), size=11, anchor="w").grid(row=0, column=2, padx=10, pady=8, sticky="ew")
            spec_name = spec_map.get(s.get("speciality_id",""), "—")
            IST_Label(row, spec_name, size=10,
                      color=COLORS["text_muted"], anchor="w").grid(row=0, column=3, padx=10, pady=8, sticky="ew")
            IST_Label(row, s.get("created_at","")[:10], size=10,
                      color=COLORS["text_muted"], anchor="w").grid(row=0, column=4, padx=10, pady=8, sticky="ew")

            # Action buttons
            acts = ctk.CTkFrame(row, fg_color="transparent")
            acts.grid(row=0, column=5, padx=10, pady=6, sticky="e")
            ctk.CTkButton(acts, text="✏️", width=32, height=28,
                          fg_color=COLORS["accent"], hover_color="#3BA0CC",
                          corner_radius=6, font=ctk.CTkFont(size=13),
                          command=lambda sid=s["id"]: self._open_edit(sid),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="🎓", width=32, height=28,
                          fg_color=COLORS["success"], hover_color="#2ECC71",
                          corner_radius=6, font=ctk.CTkFont(size=13),
                          command=lambda sid=s["id"]: self._create_diploma(sid),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="🗑️", width=32, height=28,
                          fg_color=COLORS["error"], hover_color="#C0392B",
                          corner_radius=6, font=ctk.CTkFont(size=13),
                          command=lambda sid=s["id"]: self._delete(sid),
                          ).pack(side="left", padx=2)

        if not students:
            IST_Label(self.rows_frame,
                      "Aucun étudiant trouvé. Cliquez sur '➕ Ajouter Étudiant' pour commencer.",
                      size=13, color=COLORS["text_muted"]).pack(pady=50)

    def _open_add(self):
        StudentFormDialog(self, self.app, on_save=self._load)

    def _open_edit(self, student_id: str):
        try:
            s = api.get(f"/students/{student_id}")
            StudentFormDialog(self, self.app, student=s, on_save=self._load)
        except Exception as e:
            messagebox.showerror("Erreur", str(e))

    def _delete(self, student_id: str):
        if messagebox.askyesno("Confirmation",
                               "Supprimer cet étudiant ? (ses diplômes et fichiers associés seront définitivement supprimés)"):
            dlg = PasswordInputDialog(
                self,
                title="🔒 Confirmation — Suppression Étudiant",
                prompt="Entrez votre mot de passe administrateur pour confirmer la suppression :"
            )
            pwd = dlg.get_password()
            if pwd:
                try:
                    api.delete(f"/students/{student_id}", data={"password": pwd})
                    self._load()
                    messagebox.showinfo("Succès", "Étudiant et diplômes associés supprimés avec succès !")
                except Exception as e:
                    messagebox.showerror("Erreur de suppression", str(e))


    def _create_diploma(self, student_id: str):
        try:
            s = api.get(f"/students/{student_id}")
            DiplomaFormDialog(self, self.app, student=s, on_save=lambda: None)
        except Exception as e:
            messagebox.showerror("Erreur", str(e))


# ══════════════════════════════════════════════════════════════════════════════
#  STUDENT FORM DIALOG
# ══════════════════════════════════════════════════════════════════════════════

class StudentFormDialog(ctk.CTkToplevel):
    def __init__(self, master, app: MainApp, student=None, on_save=None):
        super().__init__(master)
        self.app         = app
        self.student     = student
        self.on_save     = on_save
        self.photo_path  = None
        self.sig_path    = None
        self.physical_sig_path = None

        # Direct PIL buffer for signature drawing (avoids Ghostscript requirement)
        self._has_drawn_sig = False
        self._has_canvas_drawing = False
        self._sig_image = Image.new("RGB", (280, 120), "white")
        self._sig_draw = ImageDraw.Draw(self._sig_image)
        self._last_sig_x = None
        self._last_sig_y = None

        # Ensure specialities are loaded
        if not getattr(self.app, "_specialities", None):
            try:
                self.app._specialities = api.get("/specialities")
            except Exception:
                pass

        is_edit = student is not None
        self.title("✏️  Modifier Étudiant" if is_edit else "➕  Ajouter un Étudiant")
        self.geometry("720x780")
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()
        if is_edit:
            self._populate()

    def _build(self):
        IST_Label(self, "Informations de l'Étudiant", size=18, bold=True).pack(
            padx=30, pady=(20, 15), anchor="w")

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20)

        # Fields
        self.last_name  = IST_Entry(scroll, placeholder="Nom de famille *")
        self.first_name = IST_Entry(scroll, placeholder="Prénom(s) *")
        self.gender_combo = IST_Combobox(scroll, values=["Non précisé", "Masculin", "Féminin"])
        self.gender_combo.set("Non précisé")
        self.birth_date = IST_Entry(scroll, placeholder="ex: 15/05/2001 ou 2001-05-15 *")
        self.birth_place= IST_Entry(scroll, placeholder="Ville de naissance *")
        self.nationality= IST_Entry(scroll, placeholder="Nationalité (défaut: Gabonaise)")
        self.cin        = IST_Entry(scroll, placeholder="Numéro CNI (carte nationale)")
        self.email      = IST_Entry(scroll, placeholder="Email")
        self.phone      = IST_Entry(scroll, placeholder="Téléphone")

        spec_names = [s["name"] for s in getattr(self.app, "_specialities", [])]
        self.spec_combo = IST_Combobox(scroll, values=spec_names)
        if spec_names:
            self.spec_combo.set(spec_names[0])
        else:
            self.spec_combo.set("Aucune spécialité disponible")

        # Layout in card
        card = IST_Card(scroll)
        card.pack(fill="x", pady=(0, 10))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=15)

        def add_field(label, widget):
            r = ctk.CTkFrame(inner, fg_color="transparent")
            r.pack(fill="x", pady=5)
            IST_Label(r, label, size=10, color=COLORS["text_muted"]).pack(anchor="w")
            widget.pack(fill="x", pady=(2, 0))

        add_field("Nom de famille *", self.last_name)
        add_field("Prénom(s) *", self.first_name)
        add_field("Sexe", self.gender_combo)
        add_field("Date de naissance * (JJ/MM/AAAA ou AAAA-MM-JJ)", self.birth_date)
        add_field("Lieu de naissance *", self.birth_place)
        add_field("Nationalité", self.nationality)
        add_field("Numéro CNI", self.cin)
        add_field("Email", self.email)
        add_field("Téléphone", self.phone)
        add_field("Spécialité de l'étudiant *", self.spec_combo)

        # Photo & Signature
        media_card = IST_Card(scroll)
        media_card.pack(fill="x", pady=(0, 10))
        m_inner = ctk.CTkFrame(media_card, fg_color="transparent")
        m_inner.pack(fill="x", padx=20, pady=15)

        IST_Label(m_inner, "Photo & Signature (Optionnels)", size=14, bold=True).pack(anchor="w", pady=(0, 10))

        media_row = ctk.CTkFrame(m_inner, fg_color="transparent")
        media_row.pack(fill="x")

        # Photo
        photo_frame = ctk.CTkFrame(media_row, fg_color="transparent")
        photo_frame.pack(side="left", expand=True, fill="x", padx=(0, 10))
        IST_Label(photo_frame, "Photo d'identité", size=10,
                  color=COLORS["text_muted"]).pack(anchor="w")
        self.photo_preview = ctk.CTkLabel(
            photo_frame, text="Aucune photo\nsélectionnée",
            width=120, height=140,
            fg_color=COLORS["bg_mid"],
            corner_radius=8, text_color=COLORS["text_muted"],
        )
        self.photo_preview.pack(pady=5)
        IST_Button(photo_frame, "📁  Choisir Photo",
                   command=self._pick_photo, variant="accent", width=150).pack()

        # Signature biométrique
        sig_frame = ctk.CTkFrame(media_row, fg_color="transparent")
        sig_frame.pack(side="left", expand=True, fill="x", padx=(10, 0))
        IST_Label(sig_frame, "Signature biométrique (dessiner ou importer)", size=10,
                  color=COLORS["text_muted"]).pack(anchor="w")

        self.sig_canvas = tk.Canvas(
            sig_frame, width=280, height=120,
            bg="white", cursor="pencil",
            relief="flat", highlightthickness=2,
            highlightbackground=COLORS["border"],
        )
        self.sig_canvas.pack(pady=5)
        self.sig_canvas.bind("<B1-Motion>", self._draw_sig)
        self.sig_canvas.bind("<ButtonPress-1>", self._start_sig)

        sig_btns = ctk.CTkFrame(sig_frame, fg_color="transparent")
        sig_btns.pack()
        IST_Button(sig_btns, "🗑️  Effacer", command=self._clear_sig,
                   variant="danger", width=80).pack(side="left", padx=2)
        IST_Button(sig_btns, "📁  Importer", command=self._pick_sig_file,
                   variant="accent", width=95).pack(side="left", padx=2)
        IST_Button(sig_btns, "💾  Sauver sig.", command=self._save_sig,
                   variant="success", width=95).pack(side="left", padx=2)

        # Signature physique
        physical_frame = ctk.CTkFrame(media_row, fg_color="transparent")
        physical_frame.pack(side="left", expand=True, fill="x", padx=(10, 0))
        IST_Label(
            physical_frame,
            "Signature physique (image scannée)",
            size=10,
            color=COLORS["text_muted"],
        ).pack(anchor="w")
        self.physical_sig_preview = ctk.CTkLabel(
            physical_frame,
            text="Aucune signature\nphysique",
            width=180,
            height=120,
            fg_color=COLORS["bg_mid"],
            corner_radius=8,
            text_color=COLORS["text_muted"],
        )
        self.physical_sig_preview.pack(pady=5)
        IST_Button(
            physical_frame,
            "📁  Importer la signature physique",
            command=self._pick_physical_sig_file,
            variant="accent",
            width=210,
        ).pack()

        # Action buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=30, pady=15)
        IST_Button(btn_frame, "✖  Annuler", command=self.destroy,
                   variant="danger", width=140).pack(side="left")
        IST_Button(btn_frame, "💾  Enregistrer", command=self._save,
                   variant="success", width=200).pack(side="right")

    def _populate(self):
        s = self.student
        birth = s.get("birth_date", "")
        if birth:
            try:
                # Format to DD/MM/YYYY for user convenience
                birth_dt = datetime.strptime(str(birth)[:10], "%Y-%m-%d")
                birth = birth_dt.strftime("%d/%m/%Y")
            except Exception:
                birth = str(birth)

        entries = [
            (self.last_name, s.get("last_name","")),
            (self.first_name, s.get("first_name","")),
            (self.birth_date, birth),
            (self.birth_place, s.get("birth_place","")),
            (self.nationality, s.get("nationality","") or "Gabonaise"),
            (self.cin, s.get("cin_number","") or ""),
            (self.email, s.get("email","") or ""),
            (self.phone, s.get("phone","") or ""),
        ]
        for widget, val in entries:
            widget.delete(0, "end")
            if val:
                widget.insert(0, str(val))

        gender_raw = str(s.get("gender") or "").strip().lower()
        if gender_raw in {"m", "h", "homme", "masculin", "male"}:
            self.gender_combo.set("Masculin")
        elif gender_raw in {"f", "femme", "feminin", "female"}:
            self.gender_combo.set("Féminin")
        else:
            self.gender_combo.set("Non précisé")

        spec_map = {s2["id"]: s2["name"] for s2 in getattr(self.app, "_specialities", [])}
        spec_name = spec_map.get(s.get("speciality_id",""), "")
        if spec_name:
            self.spec_combo.set(spec_name)

    def _pick_photo(self):
        path = filedialog.askopenfilename(
            title="Choisir une photo d'identité",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.webp")],
        )
        if path:
            self.photo_path = path
            try:
                img = Image.open(path).resize((120, 140))
                self.photo_preview.configure(
                    image=ctk.CTkImage(img, size=(120, 140)), text="")
            except Exception as e:
                messagebox.showerror("Erreur photo", f"Impossible d'ouvrir l'image: {e}")

    def _start_sig(self, event):
        self._last_sig_x = event.x
        self._last_sig_y = event.y

    def _draw_sig(self, event):
        if self._last_sig_x is not None and self._last_sig_y is not None:
            self.sig_canvas.create_line(
                self._last_sig_x, self._last_sig_y, event.x, event.y,
                width=2.5, fill="#1E3A5F", capstyle="round", joinstyle="round",
            )
            self._sig_draw.line(
                [self._last_sig_x, self._last_sig_y, event.x, event.y],
                fill="#1E3A5F", width=3,
            )
            self._has_drawn_sig = True
            self._has_canvas_drawing = True
        self._last_sig_x = event.x
        self._last_sig_y = event.y

    def _clear_sig(self):
        self.sig_canvas.delete("all")
        self.sig_path = None
        self._has_drawn_sig = False
        self._has_canvas_drawing = False
        self._sig_image = Image.new("RGB", (280, 120), "white")
        self._sig_draw = ImageDraw.Draw(self._sig_image)
        self._last_sig_x = None
        self._last_sig_y = None

    def _pick_sig_file(self):
        path = filedialog.askopenfilename(
            title="Importer une image de signature",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp")],
        )
        if path:
            self.sig_path = path
            self._has_canvas_drawing = False
            try:
                img = Image.open(path).resize((280, 120))
                self._sig_tk = ImageTk.PhotoImage(img)
                self.sig_canvas.delete("all")
                self.sig_canvas.create_image(140, 60, image=self._sig_tk)
                self._has_drawn_sig = True
            except Exception as e:
                messagebox.showerror("Erreur", f"Impossible de charger la signature: {e}")

    def _pick_physical_sig_file(self):
        path = filedialog.askopenfilename(
            title="Importer la signature physique",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp")],
        )
        if not path:
            return
        try:
            img = Image.open(path)
            preview = img.copy().resize((180, 120))
            self.physical_sig_path = path
            self.physical_sig_preview.configure(
                image=ctk.CTkImage(preview, size=(180, 120)),
                text="",
            )
        except Exception as e:
            messagebox.showerror(
                "Erreur",
                f"Impossible d'ouvrir la signature physique: {e}",
            )

    def _save_sig(self):
        """Export drawn signature to a PNG file."""
        if not self._has_canvas_drawing and not self.sig_path:
            messagebox.showinfo("Signature", "Veuillez d'abord dessiner ou importer une signature.")
            return
        if self._has_canvas_drawing:
            import tempfile
            try:
                sig_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                sig_file.close()
                self._sig_image.save(sig_file.name, "PNG")
                self.sig_path = sig_file.name
                messagebox.showinfo("Succès", "Signature sauvegardée !")
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur signature: {e}")
        else:
            messagebox.showinfo("Succès", "Signature prête.")

    def _save(self):
        last_name   = self.last_name.get().strip()
        first_name  = self.first_name.get().strip()
        gender_val  = self.gender_combo.get().strip()
        gender      = None if gender_val in ("", "Non précisé") else gender_val
        birth_date  = self.birth_date.get().strip()
        birth_place = self.birth_place.get().strip()
        nationality = self.nationality.get().strip() or "Gabonaise"
        cin         = self.cin.get().strip() or None
        email       = self.email.get().strip() or None
        phone       = self.phone.get().strip() or None
        spec_name   = self.spec_combo.get().strip()

        if not all([last_name, first_name, birth_date, birth_place, spec_name]):
            messagebox.showwarning("Champs requis", "Veuillez remplir tous les champs obligatoires (*)")
            return

        # Parse and normalize birth date
        def _parse_date(s):
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
                except ValueError:
                    pass
            return None

        normalized_birth_date = _parse_date(birth_date)
        if not normalized_birth_date:
            messagebox.showwarning(
                "Date invalide",
                "Format de date de naissance incorrect.\nExemples acceptés : 15/05/2001 ou 2001-05-15"
            )
            return

        spec_map = {s["name"]: s["id"] for s in getattr(self.app, "_specialities", [])}
        spec_id  = spec_map.get(spec_name)
        if not spec_id:
            messagebox.showerror(
                "Spécialité introuvable",
                "Veuillez sélectionner une spécialité valide.\nSi la liste est vide, assurez-vous que le serveur backend est démarré."
            )
            return

        # Auto-export signature if drawn on canvas and not yet saved
        if self._has_canvas_drawing and not self.sig_path:
            import tempfile
            try:
                sig_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                sig_file.close()
                self._sig_image.save(sig_file.name, "PNG")
                self.sig_path = sig_file.name
            except Exception:
                pass

        payload = {
            "last_name": last_name,
            "first_name": first_name,
            "gender": gender,
            "birth_date": normalized_birth_date,
            "birth_place": birth_place,
            "nationality": nationality,
            "cin_number": cin,
            "email": email,
            "phone": phone,
            "speciality_id": spec_id,
        }

        def do_save():
            try:
                if self.student:
                    result = api.put(f"/students/{self.student['id']}", payload)
                    student_id = self.student["id"]
                else:
                    result = api.post("/students", payload)
                    student_id = result["id"]

                if self.photo_path and os.path.exists(self.photo_path):
                    try:
                        api.upload_file(f"/students/{student_id}/photo", "file", self.photo_path)
                    except Exception as pe:
                        print(f"Erreur upload photo: {pe}")
                if self.sig_path and os.path.exists(self.sig_path):
                    try:
                        api.upload_file(
                            f"/students/{student_id}/biometric-signature",
                            "file",
                            self.sig_path,
                        )
                    except Exception as se:
                        print(f"Erreur upload signature biométrique: {se}")
                if self.physical_sig_path and os.path.exists(self.physical_sig_path):
                    try:
                        api.upload_file(
                            f"/students/{student_id}/signature",
                            "file",
                            self.physical_sig_path,
                        )
                    except Exception as se:
                        print(f"Erreur upload signature physique: {se}")

                self.after(0, lambda: (
                    messagebox.showinfo("Succès", "Étudiant enregistré avec succès !"),
                    self.destroy(),
                    self.on_save() if self.on_save else None,
                ))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror("Erreur d'enregistrement", str(err)))

        threading.Thread(target=do_save, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  DIPLOMAS PAGE
# ══════════════════════════════════════════════════════════════════════════════

class DiplomasPage(ctk.CTkFrame):
    PAGE_SIZE = 50
    FILTER_TYPES = ["Tous", "DUT", "LICENCE", "MASTER", "DOCTORAT", "BTS", "INGENIEUR", "MANAGEMENT"]
    FILTER_STATUSES = ["Tous", "BROUILLON", "EN_VALIDATION", "VALIDE", "IMPRIME", "REMIS", "REJETE"]

    def __init__(self, master, app: MainApp):
        super().__init__(master, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.app = app
        self._diplomas: list = []
        self._current_page: int = 0
        self._build()

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=30, pady=(25, 8))
        IST_Label(hdr, "🎓  Gestion des Diplômes", size=22, bold=True).pack(side="left")

        btns = ctk.CTkFrame(hdr, fg_color="transparent")
        btns.pack(side="right")
        self._status_lbl = IST_Label(btns, "", size=11, color=COLORS["warning"])
        self._status_lbl.pack(side="left", padx=10)
        IST_Button(btns, "↻  Actualiser", command=self._load,
                   variant="accent", width=120).pack(side="left", padx=4)
        IST_Button(btns, "📥  Importer JSON / PDF / Excel", command=self._open_import,
                   variant="secondary", width=230).pack(side="left", padx=4)
        IST_Button(btns, "➕  Nouveau Diplôme", command=self._open_create,
                   variant="success", width=170).pack(side="left", padx=4)

        # Toolbar: filters + group import + validate all
        toolbar = IST_Card(self)
        toolbar.pack(fill="x", padx=30, pady=(0, 8))
        tb_row = ctk.CTkFrame(toolbar, fg_color="transparent")
        tb_row.pack(fill="x", padx=14, pady=8)

        IST_Label(tb_row, "Type :", size=11, color=COLORS["text_muted"]).pack(side="left")
        self._type_filter = IST_Combobox(
            tb_row,
            values=self.FILTER_TYPES,
            width=135,
            command=lambda _v: self._on_filter_change(),
        )
        self._type_filter.set("Tous")
        self._type_filter.pack(side="left", padx=(6, 14))

        IST_Label(tb_row, "Statut :", size=11, color=COLORS["text_muted"]).pack(side="left")
        self._status_filter = IST_Combobox(
            tb_row,
            values=self.FILTER_STATUSES,
            width=145,
            command=lambda _v: self._on_filter_change(),
        )
        self._status_filter.set("Tous")
        self._status_filter.pack(side="left", padx=(6, 14))

        self._count_lbl = IST_Label(tb_row, "", size=11, color=COLORS["secondary"], bold=True)
        self._count_lbl.pack(side="left", padx=4)

        self._validate_all_btn = IST_Button(
            tb_row,
            "✅  Valider tout",
            command=self._validate_all,
            variant="success",
            width=165,
        )
        self._validate_all_btn.pack(side="right", padx=(4, 0))

        IST_Button(
            tb_row,
            "📦  Par promotion",
            command=self._open_promotion_download,
            variant="primary",
            width=155,
        ).pack(side="right", padx=4)

        IST_Button(
            tb_row,
            "📚  Import par groupe",
            command=self._open_grouped_import,
            variant="accent",
            width=175,
        ).pack(side="right", padx=4)

        # Table
        table_card = IST_Card(self)
        table_card.pack(fill="both", expand=True, padx=30, pady=(4, 10))

        col_specs = [
            ("N° Série", 145, "w"),
            ("Étudiant", 180, "w"),
            ("Type / Filière / Spécialité", 210, "w"),
            ("Mention", 120, "w"),
            ("Statut", 100, "w"),
            ("Date", 95, "w"),
            ("Actions", 320, "e"),
        ]
        h_frame = ctk.CTkFrame(table_card, fg_color=COLORS["bg_mid"])
        h_frame.pack(fill="x", padx=1, pady=(1, 0))
        for col_idx, (label, min_w, anchor) in enumerate(col_specs):
            h_frame.columnconfigure(col_idx, weight=1 if col_idx == 2 else 0, minsize=min_w)
            IST_Label(h_frame, label, size=11, bold=True,
                      color=COLORS["text_muted"], anchor=anchor).grid(
                row=0, column=col_idx, padx=8, pady=10, sticky="ew")

        self.rows_frame = ctk.CTkScrollableFrame(
            table_card, fg_color="transparent", corner_radius=0)
        self.rows_frame.pack(fill="both", expand=True, padx=1, pady=1)

        # Pagination bar (shown only when filtered list > PAGE_SIZE)
        self._pager_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._prev_btn = IST_Button(
            self._pager_frame, "◀  Précédent", command=self._prev_page, variant="primary", width=120
        )
        self._prev_btn.pack(side="left", padx=4)
        self._page_lbl = IST_Label(self._pager_frame, "", size=11, color=COLORS["text_muted"])
        self._page_lbl.pack(side="left", padx=12)
        self._next_btn = IST_Button(
            self._pager_frame, "Suivant  ▶", command=self._next_page, variant="primary", width=120
        )
        self._next_btn.pack(side="left", padx=4)

        self._load()

    def _load(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            data = api.get("/diplomas", params={"limit": 2000})
            self._diplomas = data
            self.after(0, self._render)
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda m=err_msg: messagebox.showerror("Erreur", m))

    def _open_import(self):
        DocumentImportDialog(self, self.app, on_complete=self._load)

    def _open_grouped_import(self):
        GroupedDiplomaImportDialog(self, self.app, on_complete=self._load)

    def _open_promotion_download(self):
        PromotionDownloadDialog(self, self.app)

    def _on_filter_change(self):
        self._current_page = 0
        self._render()

    def _prev_page(self):
        if self._current_page > 0:
            self._current_page -= 1
            self._render()

    def _next_page(self):
        filtered = self._filtered_diplomas()
        total_pages = max(1, (len(filtered) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self._current_page < total_pages - 1:
            self._current_page += 1
            self._render()

    def _diploma_level(self, diploma: dict) -> str:
        level = str(diploma.get("template_level") or "").strip().upper()
        if level:
            return level
        tpl_id = diploma.get("template_id")
        for tpl in getattr(self.app, "_templates", []) or []:
            if tpl.get("id") == tpl_id:
                return str(tpl.get("level") or "").strip().upper()
        return ""

    def _filtered_diplomas(self) -> list:
        selected_type = self._type_filter.get().strip().upper() if hasattr(self, "_type_filter") else "TOUS"
        selected_status = self._status_filter.get().strip().upper() if hasattr(self, "_status_filter") else "TOUS"
        items = self._diplomas
        if selected_type and selected_type != "TOUS":
            items = [d for d in items if self._diploma_level(d) == selected_type]
        if selected_status and selected_status != "TOUS":
            items = [d for d in items if str(d.get("status") or "").upper() == selected_status]
        return items

    def _open_create(self):
        DiplomaFormDialog(self, self.app, on_save=self._load)

    def _open_edit(self, diploma: dict):
        try:
            detail = api.get(f"/diplomas/{diploma['id']}")
            DiplomaFormDialog(
                self,
                self.app,
                student=detail.get("student"),
                diploma=detail,
                on_save=self._load,
            )
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de charger le diplôme :\n{e}")

    def _review_before_action(self, diploma_id: str, action):
        try:
            detail = api.get(f"/diplomas/{diploma_id}")
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de charger le diplôme :\n{e}")
            return

        def continue_action():
            self._load()
            action(diploma_id)

        DiplomaFormDialog(
            self,
            self.app,
            student=detail.get("student"),
            diploma=detail,
            on_save=continue_action,
        )

    def _render(self):
        for w in self.rows_frame.winfo_children(): w.destroy()

        selected_type = self._type_filter.get().strip().upper() if hasattr(self, "_type_filter") else "TOUS"
        filtered = self._filtered_diplomas()
        pending_count = sum(
            1 for d in filtered
            if str(d.get("status") or "").upper() in ("BROUILLON", "EN_VALIDATION")
        )
        if hasattr(self, "_count_lbl"):
            self._count_lbl.configure(
                text=f"{len(filtered)} diplôme(s) • {pending_count} en attente"
            )
        if hasattr(self, "_validate_all_btn"):
            if selected_type and selected_type != "TOUS":
                self._validate_all_btn.configure(text=f"✅  Valider tout ({selected_type})")
            else:
                self._validate_all_btn.configure(text="✅  Valider tout")

        total_pages = max(1, (len(filtered) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self._current_page >= total_pages:
            self._current_page = total_pages - 1
        start = self._current_page * self.PAGE_SIZE
        page_items = filtered[start : start + self.PAGE_SIZE]

        col_widths = [145, 180, 210, 120, 100, 95, 320]
        for i, d in enumerate(page_items):
            row_bg = COLORS["bg_card"] if i % 2 == 0 else COLORS["bg_mid"]
            row = ctk.CTkFrame(self.rows_frame, fg_color=row_bg, corner_radius=0, height=50)
            row.pack(fill="x")
            for col_idx, min_w in enumerate(col_widths):
                row.columnconfigure(col_idx, weight=1 if col_idx == 2 else 0, minsize=min_w)

            IST_Label(row, d.get("serial_number",""), size=10,
                      color=COLORS["secondary"], bold=True, anchor="w").grid(row=0, column=0, padx=8, pady=10, sticky="ew")

            student_name = d.get("student_name") or d.get("student_id","")[:8]+"..."
            IST_Label(row, student_name, size=10, anchor="w").grid(row=0, column=1, padx=8, pady=10, sticky="ew")

            level_tag = self._diploma_level(d)
            prefix = f"[{level_tag}] " if level_tag else ""
            spec_name = (
                f"{prefix}{d.get('filiere') or 'Informatique'} / "
                f"{d.get('option_name') or d.get('speciality_name') or '—'}"
            )
            IST_Label(row, spec_name, size=10,
                      color=COLORS["text_muted"], anchor="w").grid(row=0, column=2, padx=8, pady=10, sticky="ew")

            mention = MENTION_LABELS.get(d.get("mention",""), d.get("mention",""))
            IST_Label(row, mention, size=10, anchor="w").grid(row=0, column=3, padx=8, pady=10, sticky="ew")

            status = d.get("status","")
            StatusBadge(row, status).grid(row=0, column=4, padx=8, pady=10, sticky="w")

            obt_date = str(d.get("obtention_date",""))[:10]
            IST_Label(row, obt_date, size=10,
                      color=COLORS["text_muted"], anchor="w").grid(row=0, column=5, padx=8, pady=10, sticky="ew")

            acts = ctk.CTkFrame(row, fg_color="transparent")
            acts.grid(row=0, column=6, padx=8, pady=8, sticky="e")
            ctk.CTkButton(acts, text="✏️", width=34, height=28,
                          fg_color=COLORS["accent"], hover_color="#3BA0CC",
                          corner_radius=6, font=ctk.CTkFont(size=12),
                          command=lambda dip=d: self._open_edit(dip),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="📄 PDF", width=60, height=28,
                          fg_color=COLORS["primary"], corner_radius=6,
                          font=ctk.CTkFont(size=10),
                          command=lambda did=d["id"]: self._review_before_action(did, self._gen_pdf),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="👁️ Aperçu", width=75, height=28,
                          fg_color=COLORS["accent"], corner_radius=6,
                          font=ctk.CTkFont(size=10),
                          command=lambda did=d["id"]: self._review_before_action(did, self._preview_diploma),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="🖨️ Impr.", width=60, height=28,
                          fg_color=COLORS["success"], corner_radius=6,
                          font=ctk.CTkFont(size=10),
                          command=lambda did=d["id"]: self._review_before_action(did, self._print_diploma),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="✅ Valider", width=70, height=28,
                          fg_color=COLORS["secondary"], corner_radius=6,
                          font=ctk.CTkFont(size=10),
                          command=lambda did=d["id"]: self._validate(did),
                          ).pack(side="left", padx=2)
            ctk.CTkButton(acts, text="🗑️", width=34, height=28,
                          fg_color=COLORS["error"], hover_color="#C0392B",
                          corner_radius=6, font=ctk.CTkFont(size=12),
                          command=lambda did=d["id"]: self._delete_diploma(did),
                          ).pack(side="left", padx=2)

        if not filtered:
            msg = (
                "Aucun diplôme ne correspond aux filtres sélectionnés."
                if self._diplomas
                else "Aucun diplôme créé. Cliquez sur '➕ Nouveau Diplôme' ou sur 🎓 dans l'onglet Étudiants."
            )
            IST_Label(self.rows_frame, msg, size=13, color=COLORS["text_muted"]).pack(pady=50)

        if hasattr(self, "_pager_frame"):
            if len(filtered) > self.PAGE_SIZE:
                self._page_lbl.configure(
                    text=f"Page {self._current_page + 1} / {total_pages}  ({len(filtered)} diplômes)"
                )
                self._prev_btn.configure(state="normal" if self._current_page > 0 else "disabled")
                self._next_btn.configure(state="normal" if self._current_page < total_pages - 1 else "disabled")
                self._pager_frame.pack(pady=(0, 14))
            else:
                self._pager_frame.pack_forget()

    def _delete_diploma(self, diploma_id: str):
        if messagebox.askyesno("Confirmation", "Supprimer ce diplôme et ses fichiers associés (PDF/QR Code) ?"):
            dlg = PasswordInputDialog(
                self,
                title="🔒 Confirmation — Suppression Diplôme",
                prompt="Entrez votre mot de passe administrateur pour autoriser la suppression du diplôme :"
            )
            pwd = dlg.get_password()
            if pwd:
                try:
                    api.delete(f"/diplomas/{diploma_id}", data={"password": pwd})
                    self._load()
                    messagebox.showinfo("Succès", "Diplôme et fichiers associés supprimés avec succès !")
                except Exception as e:
                    messagebox.showerror("Erreur de suppression", str(e))


    def _gen_pdf(self, diploma_id: str):
        """Generate PDF then prompt the user to save/open it."""
        def do():
            try:
                self.after(0, lambda: self._set_status("Génération du PDF en cours…"))
                r = api.post(f"/diplomas/{diploma_id}/generate-pdf", {}, timeout=120)
                self.after(0, lambda: self._offer_open_pdf(r, diploma_id))
            except Exception as e:
                self.after(0, lambda err=e: (
                    self._set_status(""),
                    messagebox.showerror("Erreur génération PDF", str(err)),
                ))
        threading.Thread(target=do, daemon=True).start()

    def _preview_diploma(self, diploma_id: str):
        """Generate and open a temporary PDF before any printing."""
        def do():
            import tempfile
            tmp_path = None
            try:
                self.after(0, lambda: self._set_status("Préparation de l'aperçu…"))
                api.post(f"/diplomas/{diploma_id}/generate-pdf", {}, timeout=120)
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                    tmp_path = tmp.name
                api.download_pdf(diploma_id, tmp_path)
                self.after(0, lambda: (
                    self._set_status(""),
                    os.startfile(tmp_path) if os.name == "nt" else None,
                ))
            except Exception as e:
                self.after(0, lambda err=e: (
                    self._set_status(""),
                    messagebox.showerror("Erreur aperçu", str(err)),
                ))

        threading.Thread(target=do, daemon=True).start()

    def _offer_open_pdf(self, r: dict, diploma_id: str):
        self._set_status("")
        msg = r.get("message", "PDF généré avec succès")
        if messagebox.askyesno("PDF Généré ✅", f"{msg}\n\nVoulez-vous enregistrer et ouvrir le PDF ?"):
            save = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF", "*.pdf")],
                title="Enregistrer le diplôme PDF",
            )
            if save:
                def download():
                    try:
                        self.after(0, lambda: self._set_status("Téléchargement du PDF…"))
                        api.download_pdf(diploma_id, save)
                        self.after(0, lambda: (
                            self._set_status(""),
                            messagebox.showinfo("Succès", f"PDF enregistré :\n{save}"),
                            os.startfile(save) if os.name == "nt" else None,
                        ))
                    except Exception as e:
                        self.after(0, lambda err=e: (
                            self._set_status(""),
                            messagebox.showerror("Erreur téléchargement", str(err)),
                        ))
                threading.Thread(target=download, daemon=True).start()
        self._load()

    def _print_diploma(self, diploma_id: str):
        """Generate PDF, save to a temp file, send to printer, then mark as printed."""
        def do():
            import tempfile
            tmp_path = None
            try:
                self.after(0, lambda: self._set_status("Génération du PDF pour impression…"))
                api.post(f"/diplomas/{diploma_id}/generate-pdf", {}, timeout=120)

                # Create a temp file and CLOSE it before writing (Windows requires this)
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                    tmp_path = tmp.name

                self.after(0, lambda: self._set_status("Téléchargement du PDF…"))
                api.download_pdf(diploma_id, tmp_path)

                self.after(0, lambda: self._set_status(""))
                self.after(0, lambda p=tmp_path: self._do_print(p, diploma_id))

            except Exception as e:
                self.after(0, lambda err=e: (
                    self._set_status(""),
                    messagebox.showerror("Erreur impression", str(err)),
                ))
        threading.Thread(target=do, daemon=True).start()

    def _do_print(self, pdf_path: str, diploma_id: str):
        """Open print dialog; mark as printed only if user confirms."""
        try:
            if messagebox.askyesno(
                "Aperçu avant impression",
                "Voulez-vous ouvrir le diplôme pour le vérifier avant impression ?",
            ):
                os.startfile(pdf_path) if os.name == "nt" else None
                if not messagebox.askyesno(
                    "Impression",
                    "Le diplôme est ouvert. Voulez-vous l'imprimer maintenant ?",
                ):
                    return

            if os.name == "nt":
                import subprocess
                # Use ShellExecute 'print' verb — opens Acrobat/Edge print dialog
                os.startfile(pdf_path, "print")
            else:
                subprocess.Popen(["lp", pdf_path])

            # Mark as printed after launching print dialog
            def mark():
                try:
                    api.post(f"/diplomas/{diploma_id}/mark-printed", {})
                    self.after(0, self._load)
                except Exception:
                    self.after(0, self._load)
            threading.Thread(target=mark, daemon=True).start()
            messagebox.showinfo("Impression", "✅ Document envoyé à l'imprimante !\nLe statut du diplôme a été mis à jour.")
        except Exception as e:
            messagebox.showerror("Erreur impression", f"Impossible d'imprimer :\n{e}")

    def _set_status(self, msg: str):
        """Show/hide a status label in the header area."""
        if not hasattr(self, "_status_lbl"):
            return
        self._status_lbl.configure(text=msg)

    def _validate(self, diploma_id: str):
        if messagebox.askyesno("Validation", "Valider ce diplôme ?"):
            try:
                api.post(f"/diplomas/{diploma_id}/validate", {})
                self._load()
                messagebox.showinfo("Succès", "Diplôme validé !")
            except Exception as e:
                messagebox.showerror("Erreur", str(e))

    def _validate_all(self):
        selected_type = self._type_filter.get().strip().upper() if hasattr(self, "_type_filter") else "TOUS"
        level_param = selected_type if selected_type and selected_type != "TOUS" else None
        scope_label = f"tous les diplômes du groupe {level_param}" if level_param else "l'ensemble des diplômes"
        pending_count = sum(
            1 for d in self._diplomas
            if str(d.get("status") or "").upper() in ("BROUILLON", "EN_VALIDATION")
            and (not level_param or self._diploma_level(d) == level_param)
        )
        if pending_count == 0:
            messagebox.showinfo(
                "Validation groupée",
                f"Aucun diplôme en attente de validation pour {scope_label}.",
            )
            return
        if not messagebox.askyesno(
            "Validation groupée",
            f"Voulez-vous valider {scope_label} en attente ({pending_count} diplôme(s)) ?\n\n"
            "Les diplômes déjà validés, imprimés, remis ou rejetés ne seront pas modifiés.",
        ):
            return

        payload = {"only_unvalidated": True}
        if level_param:
            payload["level"] = level_param

        self._validate_all_btn.configure(state="disabled")
        self._set_status("Validation groupée en cours…")

        def worker():
            try:
                res = api.post("/diplomas/validate-all", payload, timeout=60)
                self.after(0, lambda r=res: (
                    self._set_status(""),
                    self._validate_all_btn.configure(state="normal"),
                    self._load(),
                    messagebox.showinfo("Validation groupée ✅", r.get("message", "Validation terminée.")),
                ))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: (
                    self._set_status(""),
                    self._validate_all_btn.configure(state="normal"),
                    messagebox.showerror("Erreur de validation groupée", m),
                ))

        threading.Thread(target=worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  DOCUMENT / JSON BATCH IMPORT DIALOG
# ══════════════════════════════════════════════════════════════════════════════

class DocumentImportDialog(ctk.CTkToplevel):
    """
    Décompresse et analyse un fichier JSON (.json, .zip, .gz), PDF, Word ou Excel,
    affiche les champs extraits (nom, prénom, sexe, date/ville de naissance,
    nationalité, mention, type de diplôme) puis crée automatiquement les diplômes
    correspondant au type de diplôme détecté.
    """

    def __init__(self, master, app: MainApp, on_complete=None):
        super().__init__(master)
        self.app = app
        self.on_complete = on_complete
        self._records: list = []
        self._file_path: str | None = None

        if not getattr(self.app, "_specialities", None):
            try:
                self.app._specialities = api.get("/specialities")
            except Exception:
                pass
        if not getattr(self.app, "_templates", None):
            try:
                self.app._templates = api.get("/templates")
            except Exception:
                pass

        self.title("📥  Importation Automatique de Diplômes (JSON / PDF / Excel)")
        self.geometry("1040x700")
        self.minsize(820, 560)
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()

    def _build(self):
        IST_Label(
            self,
            "📥  Importation et Création Automatique des Diplômes",
            size=19,
            bold=True,
        ).pack(padx=25, pady=(18, 4), anchor="w")
        IST_Label(
            self,
            "Importez un fichier JSON (.json, .zip, .gz), Excel (.xlsx), PDF ou Word (.docx). "
            "Les champs extraits (nom, prénom, sexe, date/ville de naissance, nationalité, mention, "
            "type de diplôme) servent à créer automatiquement chaque diplôme.",
            size=11,
            color=COLORS["text_muted"],
            wraplength=980,
            justify="left",
        ).pack(padx=25, pady=(0, 12), anchor="w")

        # File picker bar
        pick_card = IST_Card(self)
        pick_card.pack(fill="x", padx=25, pady=(0, 10))
        p_row = ctk.CTkFrame(pick_card, fg_color="transparent")
        p_row.pack(fill="x", padx=15, pady=12)

        IST_Button(
            p_row,
            "📂  Choisir un fichier",
            command=self._choose_file,
            variant="accent",
            width=190,
        ).pack(side="left")
        self.file_lbl = IST_Label(
            p_row,
            "Aucun fichier sélectionné",
            size=11,
            color=COLORS["text_muted"],
        )
        self.file_lbl.pack(side="left", padx=14)
        self.count_lbl = IST_Label(
            p_row,
            "",
            size=11,
            bold=True,
            color=COLORS["secondary"],
        )
        self.count_lbl.pack(side="right")

        # Default options bar
        opts_card = IST_Card(self)
        opts_card.pack(fill="x", padx=25, pady=(0, 10))
        o_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        o_row.pack(fill="x", padx=15, pady=10)

        spec_names = [s["name"] for s in getattr(self.app, "_specialities", [])]
        IST_Label(o_row, "Spécialité par défaut :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_spec = IST_Combobox(o_row, values=spec_names, width=220)
        if spec_names:
            self.default_spec.set(spec_names[0])
        self.default_spec.pack(side="left", padx=(6, 16))

        IST_Label(o_row, "Filière :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_filiere = IST_Combobox(o_row, values=["Auto", "Informatique", "Management"], width=130)
        self.default_filiere.set("Auto")
        self.default_filiere.pack(side="left", padx=(6, 16))

        IST_Label(o_row, "Date obtention :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_date = IST_Entry(o_row, placeholder="JJ/MM/AAAA", width=110)
        self.default_date.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.default_date.pack(side="left", padx=(6, 16))

        IST_Label(o_row, "Année :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_year = IST_Entry(o_row, placeholder="2025-2026", width=100)
        cur_y = datetime.now().year
        self.default_year.insert(0, f"{cur_y - 1}-{cur_y}")
        self.default_year.pack(side="left", padx=(6, 0))

        # Preview table
        table_card = IST_Card(self)
        table_card.pack(fill="both", expand=True, padx=25, pady=(0, 12))

        headers = [
            ("#", 35),
            ("Nom", 125),
            ("Prénom(s)", 130),
            ("Sexe", 80),
            ("Date naiss.", 95),
            ("Ville naiss.", 120),
            ("Nationalité", 100),
            ("Mention", 110),
            ("Type de diplôme", 140),
        ]
        h_frame = ctk.CTkFrame(table_card, fg_color=COLORS["bg_mid"])
        h_frame.pack(fill="x", padx=1, pady=(1, 0))
        for col_idx, (title, min_w) in enumerate(headers):
            h_frame.columnconfigure(col_idx, weight=1 if col_idx in (1, 2, 5, 8) else 0, minsize=min_w)
            IST_Label(h_frame, title, size=10, bold=True, color=COLORS["text_muted"], anchor="w").grid(
                row=0, column=col_idx, padx=6, pady=8, sticky="ew"
            )

        self.preview_rows = ctk.CTkScrollableFrame(table_card, fg_color="transparent", corner_radius=0)
        self.preview_rows.pack(fill="both", expand=True, padx=1, pady=1)

        IST_Label(
            self.preview_rows,
            "Sélectionnez un fichier pour prévisualiser les éléments extraits.",
            size=12,
            color=COLORS["text_muted"],
        ).pack(pady=40)

        # Bottom buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=25, pady=(0, 18))
        IST_Button(btn_frame, "✖  Fermer", command=self.destroy, variant="danger", width=130).pack(side="left")
        self.import_btn = IST_Button(
            btn_frame,
            "🎓  Créer les Diplômes",
            command=self._run_import,
            variant="success",
            width=220,
        )
        self.import_btn.configure(state="disabled")
        self.import_btn.pack(side="right")

    def _choose_file(self):
        path = filedialog.askopenfilename(
            title="Choisir un fichier JSON, Archive ZIP/GZ, Excel, PDF ou Word",
            filetypes=[
                ("Tous formats supportés", "*.json *.zip *.gz *.xlsx *.xls *.pdf *.docx"),
                ("Fichiers JSON", "*.json"),
                ("Archives JSON compressées", "*.zip *.gz"),
                ("Excel", "*.xlsx *.xls"),
                ("PDF", "*.pdf"),
                ("Word", "*.docx"),
            ],
        )
        if not path:
            return

        try:
            records = parse_documents(path)
        except Exception as exc:
            messagebox.showerror("Lecture impossible", str(exc))
            return

        self._file_path = path
        self._records = records
        self.file_lbl.configure(text=os.path.basename(path), text_color=COLORS["text"])
        self.count_lbl.configure(text=f"{len(records)} enregistrement(s) trouvé(s)")
        self._render_preview()

        has_valid = any(
            r.get("last_name") and r.get("first_name") and r.get("birth_date")
            and r.get("birth_place") and r.get("diploma_type")
            for r in records
        )
        self.import_btn.configure(state="normal" if has_valid else "disabled")

    def _render_preview(self):
        for w in self.preview_rows.winfo_children():
            w.destroy()

        col_widths = [35, 125, 130, 80, 95, 120, 100, 110, 140]
        for idx, rec in enumerate(self._records, start=1):
            row_bg = COLORS["bg_card"] if idx % 2 == 1 else COLORS["bg_mid"]
            row = ctk.CTkFrame(self.preview_rows, fg_color=row_bg, corner_radius=0)
            row.pack(fill="x")
            for col_idx, min_w in enumerate(col_widths):
                row.columnconfigure(col_idx, weight=1 if col_idx in (1, 2, 5, 8) else 0, minsize=min_w)

            raw_type = rec.get("diploma_type", "")
            norm_type = normalize_diploma_type(raw_type)
            type_label = DIPLOMA_TYPE_LABELS.get(norm_type, raw_type or "⚠ Manquant")
            mention_label = MENTION_LABELS.get(rec.get("mention", ""), rec.get("mention") or "Passable")

            missing = not all([
                rec.get("last_name"),
                rec.get("first_name"),
                rec.get("birth_date"),
                rec.get("birth_place"),
                rec.get("diploma_type"),
            ])
            type_color = COLORS["success"] if norm_type in DIPLOMA_TYPE_LABELS else COLORS["error"]

            values = [
                (str(idx), COLORS["text_muted"]),
                (rec.get("last_name") or "⚠ Manquant", COLORS["error"] if not rec.get("last_name") else COLORS["text"]),
                (rec.get("first_name") or "⚠ Manquant", COLORS["error"] if not rec.get("first_name") else COLORS["text"]),
                (rec.get("gender") or "—", COLORS["text"]),
                (rec.get("birth_date") or "⚠ Manquant", COLORS["error"] if not rec.get("birth_date") else COLORS["text"]),
                (rec.get("birth_place") or "⚠ Manquant", COLORS["error"] if not rec.get("birth_place") else COLORS["text"]),
                (rec.get("nationality") or "Gabonaise", COLORS["text"]),
                (mention_label, COLORS["secondary"]),
                (type_label, type_color if not missing else COLORS["warning"]),
            ]
            for col_idx, (val, color) in enumerate(values):
                IST_Label(row, val, size=10, color=color, anchor="w").grid(
                    row=0, column=col_idx, padx=6, pady=6, sticky="ew"
                )

    def _run_import(self):
        if not self._records:
            return

        spec_map = {s["name"]: s["id"] for s in getattr(self.app, "_specialities", [])}
        default_spec_id = spec_map.get(self.default_spec.get().strip())
        if not default_spec_id:
            messagebox.showwarning("Spécialité requise", "Veuillez sélectionner une spécialité par défaut.")
            return

        default_filiere = self.default_filiere.get().strip()
        if default_filiere == "Auto":
            default_filiere = None

        date_str = self.default_date.get().strip()
        acad_year = self.default_year.get().strip() or None

        payload_records = []
        for rec in self._records:
            payload_records.append({
                "last_name": rec.get("last_name") or "",
                "first_name": rec.get("first_name") or "",
                "gender": rec.get("gender"),
                "birth_date": rec.get("birth_date") or "",
                "birth_place": rec.get("birth_place") or "",
                "nationality": rec.get("nationality") or "Gabonaise",
                "mention": rec.get("mention") or "PASSABLE",
                "diploma_type": rec.get("diploma_type") or "",
                "matricule": rec.get("matricule"),
                "speciality": rec.get("speciality"),
                "filiere": rec.get("filiere"),
                "option": rec.get("option"),
                "obtention_date": rec.get("obtention_date"),
                "academic_year": rec.get("academic_year"),
                "gpa": rec.get("gpa"),
                "cin_number": rec.get("cin_number"),
                "email": rec.get("email"),
                "phone": rec.get("phone"),
            })

        body = {
            "records": payload_records,
            "default_speciality_id": default_spec_id,
            "default_filiere": default_filiere,
            "default_obtention_date": date_str or None,
            "default_academic_year": acad_year,
        }

        self.import_btn.configure(state="disabled", text="Création en cours…")

        def worker():
            try:
                res = api.post("/diplomas/import-records", body, timeout=60)
                self.after(0, lambda r=res: self._show_result(r))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: (
                    self.import_btn.configure(state="normal", text="🎓  Créer les Diplômes"),
                    messagebox.showerror("Erreur d'importation", m),
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _show_result(self, res: dict):
        created = res.get("created_count", 0)
        errors = res.get("error_count", 0)
        lines = [
            f"Total analysé : {res.get('total', 0)}",
            f"Diplômes créés : {created}",
            f"Étudiants créés : {res.get('created_students_count', 0)}",
            f"Étudiants mis à jour : {res.get('updated_students_count', 0)}",
            f"Erreurs : {errors}",
        ]
        created_serials = [
            f"• {r.get('student_name')} — {r.get('diploma_type')} ({r.get('serial_number')})"
            for r in res.get("results", [])[:12]
            if r.get("status") == "created"
        ]
        if created_serials:
            lines.append("\nDiplômes créés :")
            lines.extend(created_serials)
        error_lines = [
            f"• Ligne {r.get('index')} ({r.get('student_name')}): {r.get('message')}"
            for r in res.get("results", [])[:8]
            if r.get("status") == "error"
        ]
        if error_lines:
            lines.append("\nDétails des erreurs :")
            lines.extend(error_lines)

        if self.on_complete:
            self.on_complete()

        messagebox.showinfo("Résultat de l'importation", "\n".join(lines))
        if created > 0 and errors == 0:
            self.destroy()
        else:
            self.import_btn.configure(state="normal", text="🎓  Créer les Diplômes")


# ══════════════════════════════════════════════════════════════════════════════
#  GROUPED DIPLOMA IMPORT DIALOG (DUT / LICENCE / MASTER)
# ══════════════════════════════════════════════════════════════════════════════

class GroupedDiplomaImportDialog(ctk.CTkToplevel):
    """
    Importe plusieurs fichiers (ou tout un dossier) et regroupe automatiquement
    les diplômes par type : DUT, LICENCE, MASTER (plus Autres si présents).
    Permet d'importer un groupe précis ou l'ensemble des groupes en séquence,
    sans remplacer la fenêtre d'importation simple existante.
    """

    MAIN_GROUPS = ("DUT", "LICENCE", "MASTER")
    OTHER_GROUP = "AUTRES"
    SUPPORTED_EXTS = (".json", ".zip", ".gz", ".xlsx", ".xls", ".pdf", ".docx")
    MAX_PREVIEW_ROWS = 150
    CHUNK_SIZE = 100

    GROUP_COLORS = {
        "DUT": "#2E86AB",
        "LICENCE": "#27AE60",
        "MASTER": "#C8A951",
        "AUTRES": "#8BA3BE",
    }

    def __init__(self, master, app: MainApp, on_complete=None):
        super().__init__(master)
        self.app = app
        self.on_complete = on_complete
        self._groups: dict[str, list[dict]] = {
            "DUT": [],
            "LICENCE": [],
            "MASTER": [],
            "AUTRES": [],
        }
        self._is_importing = False
        self._loaded_files: list[str] = []
        self._tab_frames: dict[str, dict] = {}
        self._badge_labels: dict[str, IST_Label] = {}
        self._active_tab_key: str = "DUT"

        if not getattr(self.app, "_specialities", None):
            try:
                self.app._specialities = api.get("/specialities")
            except Exception:
                pass
        if not getattr(self.app, "_templates", None):
            try:
                self.app._templates = api.get("/templates")
            except Exception:
                pass

        self.title("📚  Importation par Groupe (DUT / LICENCE / MASTER)")
        self.geometry("1140x760")
        self.minsize(920, 620)
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()

    def _build(self):
        # Header
        IST_Label(
            self,
            "📚  Importation Groupée des Diplômes par Type (DUT / LICENCE / MASTER)",
            size=19,
            bold=True,
        ).pack(padx=25, pady=(16, 3), anchor="w")
        IST_Label(
            self,
            "Sélectionnez un ou plusieurs fichiers (ou un dossier complet). Les diplômes sont automatiquement "
            "répartis dans les groupes DUT, LICENCE et MASTER. Vous pouvez aussi ajouter des fichiers "
            "directement dans un groupe précis puis importer un groupe ou tous les groupes.",
            size=11,
            color=COLORS["text_muted"],
            wraplength=1080,
            justify="left",
        ).pack(padx=25, pady=(0, 10), anchor="w")

        # Global file picker + summary badges
        top_card = IST_Card(self)
        top_card.pack(fill="x", padx=25, pady=(0, 8))
        top_row = ctk.CTkFrame(top_card, fg_color="transparent")
        top_row.pack(fill="x", padx=14, pady=10)

        IST_Button(
            top_row,
            "📂  Ajouter fichiers (Auto)",
            command=lambda: self._add_files(force_group=None),
            variant="accent",
            width=205,
        ).pack(side="left", padx=(0, 6))
        IST_Button(
            top_row,
            "📁  Charger un dossier",
            command=self._add_folder,
            variant="primary",
            width=175,
        ).pack(side="left", padx=4)
        IST_Button(
            top_row,
            "🗑️  Tout vider",
            command=self._clear_all,
            variant="danger",
            width=120,
        ).pack(side="left", padx=4)

        badges_frame = ctk.CTkFrame(top_row, fg_color="transparent")
        badges_frame.pack(side="right")
        for g_key in ("DUT", "LICENCE", "MASTER", "AUTRES"):
            lbl = ctk.CTkLabel(
                badges_frame,
                text=f"  {g_key}: 0  ",
                fg_color=self.GROUP_COLORS[g_key],
                text_color="#FFFFFF",
                corner_radius=12,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
                height=24,
            )
            lbl.pack(side="left", padx=3)
            self._badge_labels[g_key] = lbl

        # Shared defaults + options
        opts_card = IST_Card(self)
        opts_card.pack(fill="x", padx=25, pady=(0, 8))
        o_row1 = ctk.CTkFrame(opts_card, fg_color="transparent")
        o_row1.pack(fill="x", padx=14, pady=(10, 4))

        spec_names = [s["name"] for s in getattr(self.app, "_specialities", [])]
        IST_Label(o_row1, "Spécialité défaut :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_spec = IST_Combobox(o_row1, values=spec_names, width=215)
        if spec_names:
            self.default_spec.set(spec_names[0])
        self.default_spec.pack(side="left", padx=(6, 14))

        IST_Label(o_row1, "Filière :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_filiere = IST_Combobox(o_row1, values=["Auto", "Informatique", "Management"], width=125)
        self.default_filiere.set("Auto")
        self.default_filiere.pack(side="left", padx=(6, 14))

        IST_Label(o_row1, "Date obtention :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_date = IST_Entry(o_row1, placeholder="JJ/MM/AAAA", width=110)
        self.default_date.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.default_date.pack(side="left", padx=(6, 14))

        IST_Label(o_row1, "Année :", size=10, color=COLORS["text_muted"]).pack(side="left")
        self.default_year = IST_Entry(o_row1, placeholder="2025-2026", width=100)
        cur_y = datetime.now().year
        self.default_year.insert(0, f"{cur_y - 1}-{cur_y}")
        self.default_year.pack(side="left", padx=(6, 0))

        o_row2 = ctk.CTkFrame(opts_card, fg_color="transparent")
        o_row2.pack(fill="x", padx=14, pady=(2, 10))
        self.auto_validate_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            o_row2,
            text="Valider automatiquement les diplômes après importation",
            variable=self.auto_validate_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text"],
            checkbox_width=18,
            checkbox_height=18,
        ).pack(side="left", padx=(0, 22))
        self.generate_pdfs_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            o_row2,
            text="Générer aussi les fichiers PDF (plus lent)",
            variable=self.generate_pdfs_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text"],
            checkbox_width=18,
            checkbox_height=18,
        ).pack(side="left")
        self._files_info_lbl = IST_Label(o_row2, "", size=10, color=COLORS["text_muted"])
        self._files_info_lbl.pack(side="right")

        # Group tabs (DUT / LICENCE / MASTER / AUTRES)
        self.tabview = ctk.CTkTabview(
            self,
            fg_color=COLORS["bg_card"],
            segmented_button_fg_color=COLORS["bg_mid"],
            segmented_button_selected_color=COLORS["primary"],
            segmented_button_unselected_color=COLORS["bg_mid"],
            command=self._on_tab_changed,
        )
        self.tabview.pack(fill="both", expand=True, padx=25, pady=(0, 10))

        for g_key in ("DUT", "LICENCE", "MASTER", "AUTRES"):
            tab = self.tabview.add(g_key)
            self._build_group_tab(tab, g_key)

        self.tabview.set("DUT")

        # Footer buttons
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=25, pady=(0, 16))
        IST_Button(footer, "✖  Fermer", command=self.destroy, variant="danger", width=130).pack(side="left")

        self._progress_lbl = IST_Label(footer, "", size=11, color=COLORS["warning"])
        self._progress_lbl.pack(side="left", padx=16)

        self._import_all_btn = IST_Button(
            footer,
            "🚀  Importer tous les groupes (DUT / LICENCE / MASTER)",
            command=lambda: self._start_import(list(self.MAIN_GROUPS) + [self.OTHER_GROUP]),
            variant="success",
            width=360,
        )
        self._import_all_btn.configure(state="disabled")
        self._import_all_btn.pack(side="right")

        self._refresh_ui()

    def _build_group_tab(self, tab, g_key: str):
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(6, 8))

        if g_key in self.MAIN_GROUPS:
            IST_Button(
                bar,
                f"📂  Ajouter fichiers {g_key}",
                command=lambda k=g_key: self._add_files(force_group=k),
                variant="accent",
                width=195,
            ).pack(side="left", padx=(0, 6))
        else:
            IST_Label(bar, "Déplacer vers :", size=10, color=COLORS["text_muted"]).pack(side="left")
            move_combo = IST_Combobox(bar, values=list(self.MAIN_GROUPS), width=120)
            move_combo.set("LICENCE")
            move_combo.pack(side="left", padx=(6, 6))
            IST_Button(
                bar,
                "↪  Déplacer tout",
                command=lambda c=move_combo: self._move_other_group(c.get().strip().upper()),
                variant="primary",
                width=135,
            ).pack(side="left", padx=(0, 10))

        IST_Button(
            bar,
            f"🗑️  Vider {g_key}",
            command=lambda k=g_key: self._clear_group(k),
            variant="danger",
            width=125,
        ).pack(side="left", padx=4)

        count_lbl = IST_Label(bar, "0 diplôme(s)", size=11, bold=True, color=self.GROUP_COLORS[g_key])
        count_lbl.pack(side="left", padx=14)

        import_btn = IST_Button(
            bar,
            f"📥  Importer {g_key} (0)",
            command=lambda k=g_key: self._start_import([k]),
            variant="success",
            width=205,
        )
        import_btn.configure(state="disabled")
        import_btn.pack(side="right")

        # Table header
        headers = [
            ("#", 35),
            ("Fichier source", 145),
            ("Nom", 125),
            ("Prénom(s)", 130),
            ("Date naiss.", 95),
            ("Ville", 110),
            ("Filière / Option", 160),
            ("Mention", 100),
            ("Type", 105),
        ]
        h_frame = ctk.CTkFrame(tab, fg_color=COLORS["bg_mid"])
        h_frame.pack(fill="x", padx=10, pady=(0, 0))
        for col_idx, (title, min_w) in enumerate(headers):
            h_frame.columnconfigure(col_idx, weight=1 if col_idx in (2, 3, 6) else 0, minsize=min_w)
            IST_Label(h_frame, title, size=10, bold=True, color=COLORS["text_muted"], anchor="w").grid(
                row=0, column=col_idx, padx=5, pady=7, sticky="ew"
            )

        rows_frame = ctk.CTkScrollableFrame(tab, fg_color="transparent", corner_radius=0)
        rows_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        self._tab_frames[g_key] = {
            "count_lbl": count_lbl,
            "import_btn": import_btn,
            "rows_frame": rows_frame,
        }

    def _on_tab_changed(self):
        self._active_tab_key = self.tabview.get()

    def _classify_record(self, rec: dict, force_group: str | None) -> str:
        if force_group in self.MAIN_GROUPS:
            return force_group
        norm_type = normalize_diploma_type(rec.get("diploma_type", ""))
        if norm_type in self.MAIN_GROUPS:
            return norm_type
        return self.OTHER_GROUP

    def _ingest_paths(self, paths: list[str], force_group: str | None = None):
        if not paths:
            return
        added_counts = {"DUT": 0, "LICENCE": 0, "MASTER": 0, "AUTRES": 0}
        failed_files = []

        for path in paths:
            fname = os.path.basename(path)
            try:
                records = parse_documents(path)
            except Exception as exc:
                failed_files.append(f"• {fname} : {exc}")
                continue

            if not records:
                failed_files.append(f"• {fname} : Aucun enregistrement trouvé")
                continue

            if fname not in self._loaded_files:
                self._loaded_files.append(fname)

            for raw_rec in records:
                rec = dict(raw_rec)
                rec["_source_file"] = fname
                group = self._classify_record(rec, force_group)
                if force_group in self.MAIN_GROUPS:
                    rec["diploma_type"] = force_group
                elif not rec.get("diploma_type") and group in self.MAIN_GROUPS:
                    rec["diploma_type"] = group
                self._groups[group].append(rec)
                added_counts[group] += 1

        self._refresh_ui()

        total_added = sum(added_counts.values())
        msg_lines = [f"{total_added} enregistrement(s) chargé(s) :"]
        for g_key in ("DUT", "LICENCE", "MASTER", "AUTRES"):
            if added_counts[g_key]:
                msg_lines.append(f"  • {g_key} : {added_counts[g_key]}")
        if failed_files:
            msg_lines.append(f"\nFichiers ignorés ({len(failed_files)}) :")
            msg_lines.extend(failed_files[:8])
            if len(failed_files) > 8:
                msg_lines.append(f"  ... et {len(failed_files) - 8} autre(s)")

        if total_added == 0 and failed_files:
            messagebox.showwarning("Aucun diplôme extrait", "\n".join(msg_lines))
        elif failed_files:
            messagebox.showinfo("Chargement partiel", "\n".join(msg_lines))

    def _add_files(self, force_group: str | None = None):
        if self._is_importing:
            return
        label = f"pour le groupe {force_group}" if force_group else "(tous types)"
        paths = filedialog.askopenfilenames(
            title=f"Choisir un ou plusieurs fichiers {label}",
            filetypes=[
                ("Tous formats supportés", "*.json *.zip *.gz *.xlsx *.xls *.pdf *.docx"),
                ("Word", "*.docx"),
                ("PDF", "*.pdf"),
                ("Excel", "*.xlsx *.xls"),
                ("Fichiers JSON", "*.json"),
                ("Archives JSON compressées", "*.zip *.gz"),
            ],
        )
        if paths:
            self._ingest_paths(list(paths), force_group=force_group)

    def _add_folder(self):
        if self._is_importing:
            return
        folder = filedialog.askdirectory(title="Choisir un dossier contenant les fichiers de diplômes")
        if not folder:
            return
        root = Path(folder)
        candidates = [
            p for p in sorted(root.rglob("*"))
            if p.is_file() and p.suffix.lower() in self.SUPPORTED_EXTS
        ]
        if not candidates:
            messagebox.showwarning("Dossier vide", "Aucun fichier supporté trouvé dans ce dossier.")
            return

        # Avoid duplicate imports when both .docx and .pdf exist with the same stem
        docx_stems = {(p.parent, p.stem.lower()) for p in candidates if p.suffix.lower() == ".docx"}
        selected = []
        skipped_pdf_dupes = 0
        for p in candidates:
            if p.suffix.lower() == ".pdf" and (p.parent, p.stem.lower()) in docx_stems:
                skipped_pdf_dupes += 1
                continue
            selected.append(str(p))

        self._ingest_paths(selected, force_group=None)
        if skipped_pdf_dupes:
            self._progress_lbl.configure(
                text=f"{skipped_pdf_dupes} doublon(s) PDF ignoré(s) (version Word .docx utilisée)."
            )

    def _move_other_group(self, target_group: str):
        if self._is_importing or target_group not in self.MAIN_GROUPS:
            return
        items = self._groups[self.OTHER_GROUP]
        if not items:
            return
        for rec in items:
            rec["diploma_type"] = target_group
            self._groups[target_group].append(rec)
        self._groups[self.OTHER_GROUP] = []
        self._refresh_ui()
        self.tabview.set(target_group)

    def _clear_group(self, g_key: str):
        if self._is_importing:
            return
        self._groups[g_key] = []
        self._refresh_ui()

    def _clear_all(self):
        if self._is_importing:
            return
        for k in self._groups:
            self._groups[k] = []
        self._loaded_files = []
        self._progress_lbl.configure(text="")
        self._refresh_ui()

    def _is_record_valid(self, rec: dict) -> bool:
        return bool(
            rec.get("last_name")
            and rec.get("first_name")
            and rec.get("birth_date")
            and rec.get("birth_place")
            and rec.get("diploma_type")
        )

    def _refresh_ui(self):
        total_records = 0
        total_valid = 0
        for g_key in ("DUT", "LICENCE", "MASTER", "AUTRES"):
            recs = self._groups[g_key]
            n = len(recs)
            n_valid = sum(1 for r in recs if self._is_record_valid(r))
            total_records += n
            total_valid += n_valid
            self._badge_labels[g_key].configure(text=f"  {g_key}: {n}  ")

            tf = self._tab_frames[g_key]
            tf["count_lbl"].configure(text=f"{n} diplôme(s) • {n_valid} prêt(s)")
            tf["import_btn"].configure(
                text=f"📥  Importer {g_key} ({n})",
                state="normal" if (n_valid > 0 and not self._is_importing) else "disabled",
            )
            self._render_group_rows(g_key, recs, tf["rows_frame"])

        self._files_info_lbl.configure(
            text=f"{len(self._loaded_files)} fichier(s) • {total_records} total" if total_records else ""
        )
        self._import_all_btn.configure(
            text=f"🚀  Importer tous les groupes ({total_valid})" if total_valid else "🚀  Importer tous les groupes (DUT / LICENCE / MASTER)",
            state="normal" if (total_valid > 0 and not self._is_importing) else "disabled",
        )

    def _render_group_rows(self, g_key: str, recs: list[dict], container):
        for w in container.winfo_children():
            w.destroy()

        if not recs:
            hint = (
                f"Aucun diplôme {g_key}. Cliquez sur '📂 Ajouter fichiers {g_key}' ou 'Ajouter fichiers (Auto)'."
                if g_key in self.MAIN_GROUPS
                else "Aucun autre type de diplôme détecté."
            )
            IST_Label(container, hint, size=12, color=COLORS["text_muted"]).pack(pady=40)
            return

        col_widths = [35, 145, 125, 130, 95, 110, 160, 100, 105]
        for idx, rec in enumerate(recs[: self.MAX_PREVIEW_ROWS], start=1):
            row_bg = COLORS["bg_card"] if idx % 2 == 1 else COLORS["bg_mid"]
            row = ctk.CTkFrame(container, fg_color=row_bg, corner_radius=0)
            row.pack(fill="x")
            for col_idx, min_w in enumerate(col_widths):
                row.columnconfigure(col_idx, weight=1 if col_idx in (2, 3, 6) else 0, minsize=min_w)

            raw_type = rec.get("diploma_type", "")
            norm_type = normalize_diploma_type(raw_type)
            type_label = DIPLOMA_TYPE_LABELS.get(norm_type, raw_type or "⚠ Manquant")
            mention_label = MENTION_LABELS.get(rec.get("mention", ""), rec.get("mention") or "Passable")
            fil_opt = " / ".join(x for x in (rec.get("filiere"), rec.get("option") or rec.get("speciality")) if x) or "—"
            type_color = self.GROUP_COLORS.get(norm_type, COLORS["warning"]) if norm_type in DIPLOMA_TYPE_LABELS else COLORS["error"]

            vals = [
                (str(idx), COLORS["text_muted"]),
                (rec.get("_source_file", "—"), COLORS["text_muted"]),
                (rec.get("last_name") or "⚠ Manquant", COLORS["text"] if rec.get("last_name") else COLORS["error"]),
                (rec.get("first_name") or "⚠ Manquant", COLORS["text"] if rec.get("first_name") else COLORS["error"]),
                (rec.get("birth_date") or "⚠ Manquant", COLORS["text"] if rec.get("birth_date") else COLORS["error"]),
                (rec.get("birth_place") or "⚠ Manquant", COLORS["text"] if rec.get("birth_place") else COLORS["error"]),
                (fil_opt, COLORS["text_muted"]),
                (mention_label, COLORS["secondary"]),
                (type_label, type_color),
            ]
            for col_idx, (val, color) in enumerate(vals):
                IST_Label(row, val, size=10, color=color, anchor="w").grid(
                    row=0, column=col_idx, padx=5, pady=5, sticky="ew"
                )

        if len(recs) > self.MAX_PREVIEW_ROWS:
            IST_Label(
                container,
                f"… et {len(recs) - self.MAX_PREVIEW_ROWS} autre(s) enregistrement(s) dans le groupe {g_key} "
                "(tous seront importés).",
                size=11,
                color=COLORS["secondary"],
            ).pack(pady=10)

    def _build_payload_item(self, rec: dict, fallback_type: str | None) -> dict:
        dip_type = rec.get("diploma_type") or fallback_type or ""
        return {
            "last_name": rec.get("last_name") or "",
            "first_name": rec.get("first_name") or "",
            "gender": rec.get("gender"),
            "birth_date": rec.get("birth_date") or "",
            "birth_place": rec.get("birth_place") or "",
            "nationality": rec.get("nationality") or "Gabonaise",
            "mention": rec.get("mention") or "PASSABLE",
            "diploma_type": dip_type,
            "matricule": rec.get("matricule"),
            "speciality": rec.get("speciality"),
            "filiere": rec.get("filiere"),
            "option": rec.get("option"),
            "obtention_date": rec.get("obtention_date"),
            "academic_year": rec.get("academic_year"),
            "gpa": rec.get("gpa"),
            "cin_number": rec.get("cin_number"),
            "email": rec.get("email"),
            "phone": rec.get("phone"),
        }

    def _start_import(self, target_groups: list[str]):
        if self._is_importing:
            return
        groups_to_run = [g for g in target_groups if self._groups.get(g)]
        if not groups_to_run:
            messagebox.showinfo("Importation par groupe", "Aucun diplôme à importer dans la sélection.")
            return

        spec_map = {s["name"]: s["id"] for s in getattr(self.app, "_specialities", [])}
        default_spec_id = spec_map.get(self.default_spec.get().strip())
        if not default_spec_id:
            messagebox.showwarning("Spécialité requise", "Veuillez sélectionner une spécialité par défaut.")
            return

        default_filiere = self.default_filiere.get().strip()
        if default_filiere == "Auto":
            default_filiere = None
        date_str = self.default_date.get().strip() or None
        acad_year = self.default_year.get().strip() or None
        auto_validate = bool(self.auto_validate_var.get())
        generate_pdfs = bool(self.generate_pdfs_var.get())

        total_items = sum(len(self._groups[g]) for g in groups_to_run)
        scope_text = ", ".join(f"{g} ({len(self._groups[g])})" for g in groups_to_run)
        if not messagebox.askyesno(
            "Confirmer l'importation par groupe",
            f"Importer {total_items} diplôme(s) dans les groupes suivants ?\n\n{scope_text}",
        ):
            return

        self._is_importing = True
        self._import_all_btn.configure(state="disabled")
        for g_key in self._tab_frames:
            self._tab_frames[g_key]["import_btn"].configure(state="disabled")

        # Snapshot records before spawning worker thread
        snapshot = {g: [dict(r) for r in self._groups[g]] for g in groups_to_run}

        def worker():
            summary = []
            try:
                for g_key in groups_to_run:
                    recs = snapshot[g_key]
                    g_created = 0
                    g_errors = 0
                    g_new_st = 0
                    g_upd_st = 0
                    g_pdfs = 0
                    g_err_samples = []

                    for start in range(0, len(recs), self.CHUNK_SIZE):
                        chunk = recs[start : start + self.CHUNK_SIZE]
                        done_so_far = start + len(chunk)
                        self.after(
                            0,
                            lambda k=g_key, d=done_so_far, t=len(recs): self._progress_lbl.configure(
                                text=f"Importation du groupe {k} ({d}/{t})…"
                            ),
                        )
                        body = {
                            "records": [
                                self._build_payload_item(r, g_key if g_key in self.MAIN_GROUPS else None)
                                for r in chunk
                            ],
                            "default_speciality_id": default_spec_id,
                            "default_filiere": default_filiere,
                            "default_obtention_date": date_str,
                            "default_academic_year": acad_year,
                            "generate_pdfs": generate_pdfs,
                            "auto_validate": auto_validate,
                        }
                        res = api.post("/diplomas/import-records", body, timeout=180)
                        g_created += res.get("created_count", 0)
                        g_errors += res.get("error_count", 0)
                        g_new_st += res.get("created_students_count", 0)
                        g_upd_st += res.get("updated_students_count", 0)
                        g_pdfs += res.get("pdf_generated_count", 0)
                        for item_res in res.get("results", []):
                            if item_res.get("status") == "error" and len(g_err_samples) < 4:
                                g_err_samples.append(
                                    f"  • {item_res.get('student_name')}: {item_res.get('message')}"
                                )

                    summary.append({
                        "group": g_key,
                        "total": len(recs),
                        "created": g_created,
                        "errors": g_errors,
                        "new_students": g_new_st,
                        "updated_students": g_upd_st,
                        "pdfs": g_pdfs,
                        "error_samples": g_err_samples,
                    })

                self.after(0, lambda s=summary: self._finish_import(s))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: (
                    setattr(self, "_is_importing", False),
                    self._progress_lbl.configure(text=""),
                    self._refresh_ui(),
                    messagebox.showerror("Erreur d'importation par groupe", m),
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_import(self, summary: list[dict]):
        self._is_importing = False
        self._progress_lbl.configure(text="Importation terminée.")

        lines = ["Résultat de l'importation par groupe :\n"]
        total_created = 0
        total_errors = 0
        for item in summary:
            total_created += item["created"]
            total_errors += item["errors"]
            lines.append(
                f"• {item['group']} : {item['created']}/{item['total']} créé(s), "
                f"{item['errors']} erreur(s) "
                f"(étudiants créés: {item['new_students']}, mis à jour: {item['updated_students']})"
            )
            if item["pdfs"]:
                lines.append(f"  PDF générés : {item['pdfs']}")
            if item["error_samples"]:
                lines.extend(item["error_samples"])
            if item["errors"] == 0 and item["created"] > 0:
                self._groups[item["group"]] = []

        if self.on_complete:
            self.on_complete()

        self._refresh_ui()
        messagebox.showinfo("Importation par groupe terminée", "\n".join(lines))

        all_empty = all(not v for v in self._groups.values())
        if all_empty and total_created > 0 and total_errors == 0:
            self.destroy()


# ══════════════════════════════════════════════════════════════════════════════
#  PROMOTION WAVE DOWNLOAD DIALOG
# ══════════════════════════════════════════════════════════════════════════════

class PromotionDownloadDialog(ctk.CTkToplevel):
    """
    Télécharge les diplômes par vague de promotion (année d'obtention ou
    année académique) en archive ZIP classée ou en PDF unique fusionné.
    """

    LEVEL_OPTIONS = ["Tous", "DUT", "LICENCE", "MASTER", "DOCTORAT", "BTS", "INGENIEUR", "MANAGEMENT"]

    def __init__(self, master, app: MainApp):
        super().__init__(master)
        self.app = app
        self._data: dict = {"by_obtention_year": [], "by_academic_year": [], "total_diplomas": 0}
        self._busy = False

        self.title("📦  Télécharger les Diplômes par Vague de Promotion")
        self.geometry("920x640")
        self.minsize(780, 520)
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()
        self._load_waves()

    def _build(self):
        IST_Label(
            self,
            "📦  Téléchargement par Vague de Promotion",
            size=19,
            bold=True,
        ).pack(padx=25, pady=(18, 4), anchor="w")
        IST_Label(
            self,
            "Téléchargez les diplômes regroupés par année d'obtention (ou année académique) "
            "pour faciliter la remise aux étudiants. Les archives ZIP sont classées automatiquement "
            "par Promotion / Type (DUT, LICENCE, MASTER) / Filière.",
            size=11,
            color=COLORS["text_muted"],
            wraplength=860,
            justify="left",
        ).pack(padx=25, pady=(0, 12), anchor="w")

        # Options card
        opts = IST_Card(self)
        opts.pack(fill="x", padx=25, pady=(0, 10))
        o1 = ctk.CTkFrame(opts, fg_color="transparent")
        o1.pack(fill="x", padx=16, pady=(12, 6))

        IST_Label(o1, "Regrouper par :", size=11, color=COLORS["text_muted"]).pack(side="left")
        self._group_mode = IST_Combobox(
            o1,
            values=["Année d'obtention", "Année académique"],
            width=170,
            command=lambda _v: self._render_waves(),
        )
        self._group_mode.set("Année d'obtention")
        self._group_mode.pack(side="left", padx=(6, 18))

        IST_Label(o1, "Filtrer par type :", size=11, color=COLORS["text_muted"]).pack(side="left")
        self._level_filter = IST_Combobox(o1, values=self.LEVEL_OPTIONS, width=140)
        self._level_filter.set("Tous")
        self._level_filter.pack(side="left", padx=(6, 18))

        self._status_lbl = IST_Label(o1, "Chargement…", size=11, color=COLORS["warning"])
        self._status_lbl.pack(side="right")

        o2 = ctk.CTkFrame(opts, fg_color="transparent")
        o2.pack(fill="x", padx=16, pady=(2, 12))
        self._regen_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            o2,
            text="Régénérer tous les PDF et QR codes avec la dernière mise en page avant téléchargement",
            variable=self._regen_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text"],
            checkbox_width=18,
            checkbox_height=18,
        ).pack(side="left")

        # Table of waves
        card = IST_Card(self)
        card.pack(fill="both", expand=True, padx=25, pady=(0, 12))
        headers = [
            ("Vague de promotion", 190, "w"),
            ("Total", 70, "center"),
            ("DUT", 65, "center"),
            ("LICENCE", 75, "center"),
            ("MASTER", 75, "center"),
            ("Autres", 70, "center"),
            ("Télécharger", 240, "e"),
        ]
        hf = ctk.CTkFrame(card, fg_color=COLORS["bg_mid"])
        hf.pack(fill="x", padx=1, pady=(1, 0))
        for col_idx, (title, min_w, anchor) in enumerate(headers):
            hf.columnconfigure(col_idx, weight=1 if col_idx == 0 else 0, minsize=min_w)
            IST_Label(hf, title, size=11, bold=True, color=COLORS["text_muted"], anchor=anchor).grid(
                row=0, column=col_idx, padx=8, pady=9, sticky="ew"
            )

        self._rows_frame = ctk.CTkScrollableFrame(card, fg_color="transparent", corner_radius=0)
        self._rows_frame.pack(fill="both", expand=True, padx=1, pady=1)

        # Footer
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=25, pady=(0, 16))
        IST_Button(footer, "✖  Fermer", command=self.destroy, variant="danger", width=120).pack(side="left")
        IST_Button(
            footer,
            "↻  Actualiser",
            command=self._load_waves,
            variant="accent",
            width=125,
        ).pack(side="left", padx=8)
        IST_Button(
            footer,
            "📄  Tout en PDF fusionné",
            command=lambda: self._download(mode="merged"),
            variant="primary",
            width=200,
        ).pack(side="right", padx=(6, 0))
        IST_Button(
            footer,
            "📦  Tout en ZIP par promotion",
            command=lambda: self._download(mode="zip"),
            variant="success",
            width=225,
        ).pack(side="right", padx=4)

    def _load_waves(self):
        self._status_lbl.configure(text="Chargement…", text_color=COLORS["warning"])

        def worker():
            try:
                data = api.get("/diplomas/promotions")
                self._data = data
                self.after(0, self._render_waves)
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: (
                    self._status_lbl.configure(text="Erreur", text_color=COLORS["error"]),
                    messagebox.showerror("Erreur", m),
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _render_waves(self):
        for w in self._rows_frame.winfo_children():
            w.destroy()

        by_obt = self._group_mode.get() == "Année d'obtention"
        items = self._data.get("by_obtention_year" if by_obt else "by_academic_year", [])
        self._status_lbl.configure(
            text=f"{len(items)} vague(s) • {self._data.get('total_diplomas', 0)} diplôme(s)",
            text_color=COLORS["secondary"],
        )

        if not items:
            IST_Label(
                self._rows_frame,
                "Aucun diplôme enregistré pour le moment.",
                size=12,
                color=COLORS["text_muted"],
            ).pack(pady=40)
            return

        col_widths = [190, 70, 65, 75, 75, 70, 240]
        for idx, item in enumerate(items):
            bg = COLORS["bg_card"] if idx % 2 == 0 else COLORS["bg_mid"]
            row = ctk.CTkFrame(self._rows_frame, fg_color=bg, corner_radius=0)
            row.pack(fill="x")
            for col_idx, min_w in enumerate(col_widths):
                row.columnconfigure(col_idx, weight=1 if col_idx == 0 else 0, minsize=min_w)

            label = (
                f"🎓  Promotion {item['year']}"
                if by_obt
                else f"🎓  Année {item['academic_year']}"
            )
            wave_kwargs = (
                {"obtention_year": item["year"]}
                if by_obt
                else {"academic_year": item["academic_year"]}
            )

            IST_Label(row, label, size=11, bold=True, anchor="w").grid(
                row=0, column=0, padx=8, pady=9, sticky="ew"
            )
            IST_Label(row, str(item["total"]), size=11, bold=True, color=COLORS["secondary"], anchor="center").grid(
                row=0, column=1, padx=6, pady=9
            )
            IST_Label(row, str(item["DUT"]), size=11, anchor="center").grid(row=0, column=2, padx=6, pady=9)
            IST_Label(row, str(item["LICENCE"]), size=11, anchor="center").grid(row=0, column=3, padx=6, pady=9)
            IST_Label(row, str(item["MASTER"]), size=11, anchor="center").grid(row=0, column=4, padx=6, pady=9)
            IST_Label(row, str(item["AUTRES"]), size=11, color=COLORS["text_muted"], anchor="center").grid(
                row=0, column=5, padx=6, pady=9
            )

            acts = ctk.CTkFrame(row, fg_color="transparent")
            acts.grid(row=0, column=6, padx=8, pady=6, sticky="e")
            ctk.CTkButton(
                acts,
                text="📦 ZIP",
                width=90,
                height=28,
                fg_color=COLORS["success"],
                hover_color="#2ECC71",
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda kw=wave_kwargs: self._download(mode="zip", **kw),
            ).pack(side="left", padx=3)
            ctk.CTkButton(
                acts,
                text="📄 PDF",
                width=90,
                height=28,
                fg_color=COLORS["accent"],
                hover_color="#3BA0CC",
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda kw=wave_kwargs: self._download(mode="merged", **kw),
            ).pack(side="left", padx=3)

    def _download(
        self,
        mode: str = "zip",
        obtention_year: int | None = None,
        academic_year: str | None = None,
    ):
        if self._busy:
            return
        selected_level = self._level_filter.get().strip().upper()
        level_param = selected_level if selected_level and selected_level != "TOUS" else None

        if obtention_year:
            base_name = f"IST_Diplomes_Promotion_{obtention_year}"
        elif academic_year:
            base_name = f"IST_Diplomes_Annee_{academic_year}"
        else:
            base_name = "IST_Diplomes_Toutes_Promotions"
        if level_param:
            base_name += f"_{level_param}"

        ext = ".zip" if mode == "zip" else ".pdf"
        ft = [("Archive ZIP", "*.zip")] if mode == "zip" else [("Document PDF", "*.pdf")]
        save_path = filedialog.asksaveasfilename(
            initialfile=f"{base_name}{ext}",
            defaultextension=ext,
            filetypes=ft,
            title="Enregistrer la vague de diplômes",
        )
        if not save_path:
            return

        payload = {
            "mode": mode,
            "force_regenerate": bool(self._regen_var.get()),
        }
        if obtention_year:
            payload["obtention_year"] = obtention_year
        if academic_year:
            payload["academic_year"] = academic_year
        if level_param:
            payload["level"] = level_param

        self._busy = True
        self._status_lbl.configure(
            text="Préparation et téléchargement en cours…",
            text_color=COLORS["warning"],
        )

        def worker():
            try:
                api.download_bulk_pdf(payload, save_path)
                self.after(0, lambda p=save_path: (
                    setattr(self, "_busy", False),
                    self._status_lbl.configure(text="Téléchargement terminé ✅", text_color=COLORS["success"]),
                    messagebox.showinfo("Succès", f"Vague de diplômes enregistrée :\n{p}"),
                    os.startfile(os.path.dirname(p)) if os.name == "nt" else None,
                ))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: (
                    setattr(self, "_busy", False),
                    self._status_lbl.configure(text="Erreur", text_color=COLORS["error"]),
                    messagebox.showerror("Erreur de téléchargement", m),
                ))

        threading.Thread(target=worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  DIPLOMA FORM DIALOG
# ══════════════════════════════════════════════════════════════════════════════

class DiplomaFormDialog(ctk.CTkToplevel):
    def __init__(self, master, app: MainApp, student: dict = None, diploma: dict = None, on_save=None):
        super().__init__(master)
        self.app     = app
        self.student = student
        self.diploma = diploma
        self.on_save = on_save

        # Ensure resources are available
        if not getattr(self.app, "_templates", None):
            try: self.app._templates = api.get("/templates")
            except Exception: pass
        if not getattr(self.app, "_specialities", None):
            try: self.app._specialities = api.get("/specialities")
            except Exception: pass

        self._students_list = []
        if not self.student and not self.diploma:
            try:
                self._students_list = api.get("/students", params={"limit": 500})
            except Exception:
                self._students_list = []

        is_edit = diploma is not None
        title_name = ""
        if student:
            title_name = f"{student.get('last_name','').upper()} {student.get('first_name','')}"
        elif diploma:
            title_name = diploma.get("student_name") or diploma.get("serial_number","")

        self.title(f"✏️  Modifier Diplôme — {title_name}" if is_edit else (f"🎓  Nouveau Diplôme — {title_name}" if title_name else "🎓  Nouveau Diplôme"))
        self.geometry("680x750")
        self.minsize(560, 620)
        self.grab_set()
        self.configure(fg_color=COLORS["bg_dark"])

        self._build()
        if is_edit:
            self._populate()

    def _build(self):
        is_edit = self.diploma is not None
        title_text = "Modifier les Informations du Diplôme" if is_edit else "Créer un Nouveau Diplôme"
        IST_Label(self, title_text, size=18, bold=True).pack(
            padx=30, pady=(20, 10), anchor="w")

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20)

        card = IST_Card(scroll)
        card.pack(fill="x", pady=(0, 10))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=15)

        if not is_edit and not self.student:
            IST_Button(
                inner,
                "📥  Importer JSON / PDF / Word / Excel",
                command=self._import_document,
                variant="accent",
                width=290,
            ).pack(anchor="w", pady=(0, 12))

        def field(label, widget):
            r = ctk.CTkFrame(inner, fg_color="transparent")
            r.pack(fill="x", pady=6)
            IST_Label(r, label, size=11, color=COLORS["text_muted"]).pack(anchor="w")
            widget.pack(fill="x", pady=(3, 0))

        # 1. Student selection
        if self.student:
            student_info = f"{self.student.get('last_name','').upper()} {self.student.get('first_name','')} (Matricule: {self.student.get('matricule','—')})"
            lbl = IST_Label(inner, student_info, size=13, bold=True, color=COLORS["secondary"])
            field("Étudiant concerné :", lbl)
        elif self.diploma:
            student_info = self.diploma.get("student_name") or self.diploma.get("student_id","")
            serial = self.diploma.get("serial_number","")
            lbl = IST_Label(inner, f"{student_info} — N° Série: {serial}", size=13, bold=True, color=COLORS["secondary"])
            field("Étudiant / N° Série :", lbl)
        else:
            student_names = [
                f"{s['last_name'].upper()} {s['first_name']} ({s.get('matricule','')})"
                for s in self._students_list
            ]
            self.student_combo = IST_Combobox(inner, values=student_names)
            if student_names:
                self.student_combo.set(student_names[0])
            else:
                self.student_combo.set("Aucun étudiant disponible — Veuillez d'abord en ajouter un")
            field("Sélectionner l'Étudiant *", self.student_combo)
            self.student_combo.configure(command=self._on_student_changed)

        # 2. Template
        template_names = [t["name"] for t in getattr(self.app, "_templates", [])]
        self.template_combo = IST_Combobox(inner, values=template_names)
        if template_names:
            self.template_combo.set(template_names[0])
        else:
            self.template_combo.set("Aucun modèle disponible")
        field("Type de Diplôme / Modèle *", self.template_combo)

        # 3. Filière and speciality
        self.filiere_combo = IST_Combobox(
            inner,
            values=["Informatique", "Management"],
        )
        selected_student = self.student
        if not selected_student and self.diploma:
            selected_student = self.diploma.get("student")
        if not selected_student and self._students_list:
            selected_student = self._students_list[0]
        initial_filiere = (
            self.diploma.get("filiere")
            if self.diploma
            else _filiere_for_student(
                selected_student or {},
                getattr(self.app, "_specialities", []),
            )
        )
        self.filiere_combo.set(
            initial_filiere
            if initial_filiere in {"Informatique", "Management"}
            else "Informatique"
        )
        field("Filière *", self.filiere_combo)

        self.specialty_entry = IST_Entry(
            inner,
            placeholder="Ex. Génie logiciel, Gestion financière",
        )
        if not is_edit and selected_student:
            student_speciality = next(
                (
                    item
                    for item in getattr(self.app, "_specialities", [])
                    if item.get("id") == selected_student.get("speciality_id")
                ),
                None,
            )
            if student_speciality:
                self.specialty_entry.insert(0, student_speciality.get("name", ""))
        field("Spécialité *", self.specialty_entry)

        if is_edit and selected_student:
            IST_Label(inner, "Informations de l'étudiant figurant sur le diplôme",
                      size=12, bold=True, color=COLORS["secondary"]).pack(
                          anchor="w", pady=(14, 4)
                      )
            self.student_last_name = IST_Entry(inner, placeholder="Nom")
            self.student_first_name = IST_Entry(inner, placeholder="Prénom(s)")
            self.student_matricule = IST_Entry(inner, placeholder="Matricule")
            self.student_birth_date = IST_Entry(inner, placeholder="JJ/MM/AAAA")
            self.student_birth_place = IST_Entry(inner, placeholder="Lieu de naissance")
            self.student_gender = IST_Entry(inner, placeholder="Genre (ex. M / F)")
            self.student_nationality = IST_Entry(inner, placeholder="Nationalité")
            field("Nom de famille *", self.student_last_name)
            field("Prénom(s) *", self.student_first_name)
            field("Matricule *", self.student_matricule)
            field("Date de naissance * (JJ/MM/AAAA)", self.student_birth_date)
            field("Lieu de naissance *", self.student_birth_place)
            field("Genre", self.student_gender)
            field("Nationalité", self.student_nationality)

        # 5. Mention
        mention_labels = list(MENTION_LABELS.values())
        self.mention_combo = IST_Combobox(inner, values=mention_labels)
        self.mention_combo.set("Très Bien")
        field("Mention *", self.mention_combo)

        # 6. GPA
        self.gpa = IST_Entry(inner, placeholder="Ex: 16.50 ou 16,50 (sur 20)")
        field("Note / GPA (sur 20)", self.gpa)

        # 7. Date
        self.date_entry = IST_Entry(inner, placeholder="ex: 15/06/2026 ou 2026-06-15 *")
        self.date_entry.insert(0, datetime.now().strftime("%d/%m/%Y"))
        field("Date d'obtention * (JJ/MM/AAAA ou AAAA-MM-JJ)", self.date_entry)

        # 8. Academic year
        self.acad_year = IST_Entry(inner, placeholder="Ex: 2025-2026 *")
        current_year = datetime.now().year
        self.acad_year.insert(0, f"{current_year-1}-{current_year}")
        field("Année académique *", self.acad_year)

        # 9. Notes
        self.notes = ctk.CTkTextbox(inner, height=70,
                                    fg_color=COLORS["bg_dark"],
                                    border_color=COLORS["border"],
                                    text_color=COLORS["text"])
        field("Notes / Observations", self.notes)

        # Bottom action buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=30, pady=15)
        IST_Button(btn_frame, "✖  Annuler", command=self.destroy,
                   variant="danger", width=140).pack(side="left")
        save_btn_text = "💾  Enregistrer Modifications" if is_edit else "🎓  Créer le Diplôme"
        IST_Button(btn_frame, save_btn_text, command=self._save,
                   variant="success", width=220).pack(side="right")

    def _import_document(self):
        path = filedialog.askopenfilename(
            title="Importer les informations du diplôme",
            filetypes=[
                ("Documents", "*.json *.zip *.gz *.pdf *.docx *.xls *.xlsx"),
                ("JSON", "*.json"),
                ("Archives JSON", "*.zip *.gz"),
                ("PDF", "*.pdf"),
                ("Word", "*.docx"),
                ("Excel", "*.xls *.xlsx"),
            ],
        )
        if not path:
            return

        try:
            records = parse_documents(path)
        except Exception as exc:
            messagebox.showerror("Import impossible", str(exc))
            return

        if len(records) > 1:
            messagebox.showinfo(
                "Import multiple détecté",
                f"{len(records)} enregistrements ont été trouvés dans ce fichier.\n"
                "Utilisez le bouton « 📥 Importer JSON / PDF / Excel » sur la page Diplômes "
                "pour tous les créer d'un coup. Le premier enregistrement va être chargé ici.",
            )

        imported = records[0]
        required = [
            "last_name",
            "first_name",
            "birth_date",
            "birth_place",
        ]
        missing = [field for field in required if not imported.get(field)]
        if missing:
            messagebox.showwarning(
                "Informations manquantes",
                "Le document doit contenir au minimum : nom, prénom, date de naissance "
                "et ville de naissance.",
            )
            return

        specialities = getattr(self.app, "_specialities", [])
        spec_names = [s["name"] for s in specialities]
        spec_match = ""
        if imported.get("speciality"):
            spec_match = next(
                (
                    name
                    for name in spec_names
                    if normalize_text(name) == normalize_text(imported["speciality"])
                ),
                "",
            )
        if not spec_match:
            spec_match = spec_names[0] if spec_names else ""
        if not spec_match:
            messagebox.showwarning(
                "Spécialité introuvable",
                "Aucune spécialité disponible dans la configuration.",
            )
            return

        spec_map = {s["name"]: s["id"] for s in specialities}
        payload = {
            "last_name": imported["last_name"],
            "first_name": imported["first_name"],
            "birth_date": imported["birth_date"],
            "birth_place": imported["birth_place"],
            "nationality": imported.get("nationality", "Gabonaise"),
            "gender": imported.get("gender"),
            "speciality_id": spec_map[spec_match],
        }
        if imported.get("matricule"):
            payload["matricule"] = imported["matricule"]

        def do_import():
            try:
                student = None
                if imported.get("matricule"):
                    existing = api.get(
                        "/students",
                        params={"q": imported["matricule"], "limit": 100},
                    )
                    student = next(
                        (
                            item
                            for item in existing
                            if item.get("matricule", "").upper()
                            == imported["matricule"].upper()
                        ),
                        None,
                    )
                if student:
                    update_payload = {
                        key: value
                        for key, value in payload.items()
                        if key != "matricule"
                    }
                    student = api.put(
                        f"/students/{student['id']}",
                        update_payload,
                    )
                else:
                    student = api.post("/students", payload)

                mention_key = imported.get("mention") or "PASSABLE"
                mention_label = MENTION_LABELS.get(
                    mention_key,
                    mention_key,
                )

                # Sélection automatique du modèle selon le type de diplôme
                matched_template_name = None
                raw_type = imported.get("diploma_type")
                if raw_type:
                    norm_level = normalize_diploma_type(raw_type)
                    for tpl in getattr(self.app, "_templates", []):
                        if (
                            str(tpl.get("level", "")).upper() == norm_level
                            or normalize_text(tpl.get("name", "")) == normalize_text(raw_type)
                        ):
                            matched_template_name = tpl["name"]
                            break

                def apply():
                    self.student = student
                    self._students_list = [student]
                    if hasattr(self, "student_combo"):
                        display = (
                            f"{student['last_name'].upper()} "
                            f"{student['first_name']} "
                            f"({student.get('matricule', '')})"
                        )
                        self.student_combo.configure(values=[display])
                        self.student_combo.set(display)
                    if matched_template_name:
                        self.template_combo.set(matched_template_name)
                    filiere_val = imported.get("filiere")
                    if filiere_val in {"Informatique", "Management"}:
                        self.filiere_combo.set(filiere_val)
                    elif matched_template_name and "management" in matched_template_name.lower():
                        self.filiere_combo.set("Management")
                    else:
                        self.filiere_combo.set(
                            _filiere_for_student(
                                student,
                                specialities,
                            )
                        )
                    self.specialty_entry.delete(0, "end")
                    self.specialty_entry.insert(
                        0,
                        imported.get("option") or imported.get("speciality") or spec_match,
                    )
                    self.mention_combo.set(mention_label)
                    if imported.get("gpa"):
                        self.gpa.delete(0, "end")
                        self.gpa.insert(0, str(imported["gpa"]).replace(",", "."))
                    if imported.get("obtention_date"):
                        obt = imported["obtention_date"]
                        try:
                            obt = datetime.strptime(obt, "%Y-%m-%d").strftime("%d/%m/%Y")
                        except ValueError:
                            pass
                        self.date_entry.delete(0, "end")
                        self.date_entry.insert(0, obt)
                    if imported.get("academic_year"):
                        self.acad_year.delete(0, "end")
                        self.acad_year.insert(0, imported["academic_year"])
                    messagebox.showinfo(
                        "Import réussi",
                        "Les informations ont été importées, le type de diplôme a été "
                        "sélectionné automatiquement et l'étudiant a été créé ou mis à jour.",
                    )

                self.after(0, apply)
            except Exception as exc:
                err_msg = str(exc)
                self.after(
                    0,
                    lambda m=err_msg: messagebox.showerror(
                        "Import impossible",
                        m,
                    ),
                )

        threading.Thread(target=do_import, daemon=True).start()

    def _on_student_changed(self, choice):
        if not choice or not self._students_list:
            return
        values = self.student_combo.cget("values")
        if choice in values:
            idx = values.index(choice)
            st = self._students_list[idx]
            specialities = getattr(self.app, "_specialities", [])
            spec = next(
                (item for item in specialities if item.get("id") == st.get("speciality_id")),
                None,
            )
            self.filiere_combo.set(_filiere_for_student(st, specialities))
            if spec and not self.specialty_entry.get().strip():
                self.specialty_entry.insert(0, spec.get("name", ""))

    def _populate(self):
        d = self.diploma
        # Template
        template_map = {t["id"]: t["name"] for t in getattr(self.app, "_templates", [])}
        tpl_name = template_map.get(d.get("template_id",""), "")
        if tpl_name:
            self.template_combo.set(tpl_name)

        # Filière and speciality
        spec_map = {s["id"]: s["name"] for s in getattr(self.app, "_specialities", [])}
        sp_name = spec_map.get(d.get("speciality_id",""), "")
        self.filiere_combo.set(
            d.get("filiere")
            or _filiere_for_student(
                d.get("student") or {},
                getattr(self.app, "_specialities", []),
            )
        )
        specialty_name = d.get("option_name") or sp_name
        if specialty_name:
            self.specialty_entry.insert(0, str(specialty_name))

        student = d.get("student") or self.student or {}
        student_fields = (
            ("student_last_name", "last_name"),
            ("student_first_name", "first_name"),
            ("student_matricule", "matricule"),
            ("student_birth_place", "birth_place"),
            ("student_gender", "gender"),
            ("student_nationality", "nationality"),
        )
        for field_name, key in student_fields:
            widget = getattr(self, field_name, None)
            if widget:
                widget.insert(0, str(student.get(key) or ""))
        birth_date = str(student.get("birth_date") or "")[:10]
        if birth_date and hasattr(self, "student_birth_date"):
            try:
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                pass
            self.student_birth_date.insert(0, birth_date)

        # Mention
        mention_val = d.get("mention", "")
        mention_text = MENTION_LABELS.get(mention_val, mention_val)
        if mention_text:
            self.mention_combo.set(mention_text)

        # GPA
        if d.get("gpa_score") is not None:
            self.gpa.delete(0, "end")
            self.gpa.insert(0, str(d.get("gpa_score")))

        # Date
        obt_date = str(d.get("obtention_date",""))[:10]
        if obt_date:
            try:
                obt_dt = datetime.strptime(obt_date, "%Y-%m-%d")
                obt_date = obt_dt.strftime("%d/%m/%Y")
            except Exception:
                pass
            self.date_entry.delete(0, "end")
            self.date_entry.insert(0, obt_date)

        # Academic year
        if d.get("academic_year"):
            self.acad_year.delete(0, "end")
            self.acad_year.insert(0, str(d.get("academic_year")))

        # Notes
        if d.get("notes"):
            self.notes.delete("1.0", "end")
            self.notes.insert("1.0", str(d.get("notes")))

    def _save(self):
        # 1. Resolve the student and preserve the existing speciality FK.
        student_id = None
        if self.student:
            student_id = self.student.get("id")
        elif self.diploma:
            student_id = self.diploma.get("student_id")
        elif self._students_list and hasattr(self, "student_combo"):
            values = self.student_combo.cget("values")
            chosen = self.student_combo.get()
            if chosen in values:
                idx = values.index(chosen)
                student_id = self._students_list[idx]["id"]

        student_record = self.student or (
            self.diploma.get("student") if self.diploma else None
        )
        if not student_record and self._students_list and hasattr(self, "student_combo"):
            values = self.student_combo.cget("values")
            chosen = self.student_combo.get()
            if chosen in values:
                student_record = self._students_list[values.index(chosen)]

        if not student_id and not self.diploma:
            messagebox.showwarning("Étudiant requis", "Veuillez sélectionner un étudiant valide.")
            return

        template_name = self.template_combo.get().strip()
        filiere       = self.filiere_combo.get().strip()
        specialty_name = self.specialty_entry.get().strip()
        mention_label = self.mention_combo.get().strip()
        date_val      = self.date_entry.get().strip()
        acad_year     = self.acad_year.get().strip().replace(" ", "")
        gpa_str       = self.gpa.get().strip()
        notes         = self.notes.get("1.0", "end").strip() or None

        if not all([
            template_name,
            filiere,
            specialty_name,
            mention_label,
            date_val,
            acad_year,
        ]):
            messagebox.showwarning("Champs requis", "Veuillez remplir tous les champs obligatoires (*)")
            return

        # 2. Parse GPA safely
        gpa = None
        if gpa_str:
            try:
                gpa = float(gpa_str.replace(",", "."))
            except ValueError:
                messagebox.showwarning("Note invalide", "Veuillez entrer une note valide (ex: 15.5 ou 15,5).")
                return

        # 3. Parse date safely
        def _parse_date(s):
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y"):
                try:
                    return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
                except ValueError:
                    pass
            return None

        normalized_date = _parse_date(date_val)
        if not normalized_date:
            messagebox.showwarning(
                "Date invalide",
                "Format de date incorrect.\nExemples acceptés : 15/06/2026 ou 2026-06-15"
            )
            return

        student_updates = None
        if self.diploma:
            student_birth_date = _parse_date(
                self.student_birth_date.get().strip()
            )
            student_updates = {
                "last_name": self.student_last_name.get().strip(),
                "first_name": self.student_first_name.get().strip(),
                "matricule": self.student_matricule.get().strip(),
                "birth_date": student_birth_date,
                "birth_place": self.student_birth_place.get().strip(),
                "gender": self.student_gender.get().strip(),
                "nationality": self.student_nationality.get().strip(),
            }
            if not all(
                student_updates[key]
                for key in (
                    "last_name",
                    "first_name",
                    "matricule",
                    "birth_date",
                    "birth_place",
                )
            ):
                messagebox.showwarning(
                    "Informations requises",
                    "Complétez le nom, le prénom, le matricule, la date et le lieu de naissance.",
                )
                return

        template_map = {t["name"]: t["id"] for t in getattr(self.app, "_templates", [])}
        rev_mention  = {v: k for k, v in MENTION_LABELS.items()}

        template_id = template_map.get(template_name)
        spec_id = (
            self.diploma.get("speciality_id")
            if self.diploma
            else (student_record or {}).get("speciality_id")
        )
        mention     = rev_mention.get(mention_label, "BIEN")

        if not template_id:
            messagebox.showerror("Erreur", "Modèle de diplôme introuvable ou non sélectionné.")
            return
        if not spec_id:
            messagebox.showerror(
                "Erreur",
                "La filière de l'étudiant est introuvable. Vérifiez sa fiche.",
            )
            return

        if self.diploma:
            payload = {
                "speciality_id": spec_id,
                "filiere": filiere,
                "option_name": specialty_name,
                "template_id": template_id,
                "mention": mention,
                "gpa_score": gpa,
                "obtention_date": normalized_date,
                "academic_year": acad_year,
                "notes": notes,
                "student_updates": student_updates,
            }
        else:
            payload = {
                "student_id": student_id,
                "speciality_id": spec_id,
                "filiere": filiere,
                "option_name": specialty_name,
                "template_id": template_id,
                "mention": mention,
                "gpa_score": gpa,
                "obtention_date": normalized_date,
                "academic_year": acad_year,
                "notes": notes,
            }

        def do():
            try:
                if self.diploma:
                    api.put(f"/diplomas/{self.diploma['id']}", payload)
                    msg = "Diplôme mis à jour avec succès !"
                else:
                    result = api.post("/diplomas", payload)
                    msg = (
                        f"Diplôme créé avec succès !\nN° Série: {result.get('serial_number','')}\n\n"
                        "Vous pouvez maintenant générer le PDF officiel avec QR code."
                    )

                self.after(0, lambda: (
                    messagebox.showinfo("Succès", msg),
                    self.destroy(),
                    self.on_save() if self.on_save else None,
                ))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror("Erreur d'enregistrement", str(err)))

        threading.Thread(target=do, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  VERIFY PAGE
# ══════════════════════════════════════════════════════════════════════════════

class VerifyPage(ctk.CTkFrame):
    def __init__(self, master, app: MainApp):
        super().__init__(master, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.app = app
        self._qr_images: list = []
        self._build()

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=30, pady=(25, 14))
        IST_Label(hdr, "🔍  Vérification d'Authenticité & Portail Étudiant", size=22, bold=True).pack(side="left")

        portal_url = api.server_root() + "/etudiant"
        IST_Button(
            hdr,
            "🎓  Ouvrir la page web étudiant",
            command=lambda u=portal_url: webbrowser.open(u),
            variant="secondary",
            width=250,
        ).pack(side="right")

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=30, pady=(0, 18))

        # Quick student lookup by matricule (opens QR Code + all info inside)
        mat_card = IST_Card(scroll)
        mat_card.pack(padx=30, pady=(0, 14), fill="x")
        mi = ctk.CTkFrame(mat_card, fg_color="transparent")
        mi.pack(fill="x", padx=25, pady=18)
        IST_Label(
            mi,
            "📲  Accès étudiant rapide : ouvrir le QR code par matricule",
            size=14,
            bold=True,
        ).pack(anchor="w", pady=(0, 6))
        IST_Label(
            mi,
            f"Lien public partageable avec les étudiants : {portal_url}",
            size=10,
            color=COLORS["text_muted"],
        ).pack(anchor="w", pady=(0, 10))
        mrow = ctk.CTkFrame(mi, fg_color="transparent")
        mrow.pack(fill="x")
        self.portal_mat_entry = IST_Entry(mrow, placeholder="Matricule (ex: 001/2010 ou IST-2026-INFO-00001)")
        self.portal_mat_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        IST_Button(
            mrow,
            "📲  Afficher mon QR Code",
            command=self._lookup_by_matricule,
            variant="accent",
            width=220,
        ).pack(side="left")
        self.portal_mat_entry.bind("<Return>", lambda _e: self._lookup_by_matricule())

        # Standard verification by serial + matricule
        card = IST_Card(scroll)
        card.pack(padx=30, pady=(0, 14), fill="x")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=25, pady=20)

        IST_Label(inner, "Vérification par N° de série et matricule :", size=14, bold=True).pack(
            anchor="w", pady=(0, 10)
        )
        IST_Label(inner, "Numéro de série du diplôme :", size=11, color=COLORS["text_muted"]).pack(anchor="w")
        self.serial_entry = IST_Entry(inner, placeholder="Ex: DIP-IST-2026-00001")
        self.serial_entry.pack(fill="x", pady=(2, 10))
        IST_Label(inner, "Matricule étudiant :", size=11, color=COLORS["text_muted"]).pack(anchor="w")
        self.matricule_entry = IST_Entry(inner, placeholder="Ex: 001/2010")
        self.matricule_entry.pack(fill="x", pady=(2, 14))
        IST_Button(inner, "🔍  Vérifier l'Authenticité", command=self._verify,
                   variant="primary", width=260).pack()
        self.serial_entry.bind("<Return>", lambda e: self._verify())
        self.matricule_entry.bind("<Return>", lambda e: self._verify())

        self.result_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        self.result_frame.pack(fill="both", expand=True, padx=30, pady=10)

    def _lookup_by_matricule(self):
        matricule = self.portal_mat_entry.get().strip()
        if not matricule:
            for w in self.result_frame.winfo_children(): w.destroy()
            IST_Label(
                self.result_frame,
                "Veuillez saisir un matricule étudiant.",
                size=12,
                color=COLORS["error"],
            ).pack(pady=10)
            return

        for w in self.result_frame.winfo_children(): w.destroy()
        IST_Label(self.result_frame, "Recherche du QR Code et du diplôme...",
                  size=13, color=COLORS["text_muted"]).pack(pady=24)

        def do():
            try:
                r = api.get("/student-portal", params={"matricule": matricule})
                self.after(0, lambda res=r: self._show_portal_result(res))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda m=err_msg: self._show_error(m))

        threading.Thread(target=do, daemon=True).start()

    def _show_portal_result(self, data: dict):
        for w in self.result_frame.winfo_children(): w.destroy()
        self._qr_images.clear()

        if not data.get("found"):
            card = IST_Card(self.result_frame)
            card.pack(fill="x", pady=8)
            IST_Label(card, f"❌  {data.get('message', 'Matricule introuvable')}",
                      size=14, bold=True, color=COLORS["error"]).pack(padx=20, pady=24)
            return

        diplomas = data.get("diplomas", [])
        if not diplomas:
            card = IST_Card(self.result_frame)
            card.pack(fill="x", pady=8)
            IST_Label(card, data.get("message", "Aucun diplôme enregistré."),
                      size=13, color=COLORS["text_muted"]).pack(padx=20, pady=24)
            return

        for d in diplomas:
            card = IST_Card(self.result_frame)
            card.pack(fill="x", pady=8)
            body = ctk.CTkFrame(card, fg_color="transparent")
            body.pack(fill="x", padx=22, pady=18)

            # QR image on left
            qr_col = ctk.CTkFrame(body, fg_color=COLORS["bg_mid"], corner_radius=10)
            qr_col.pack(side="left", padx=(0, 22), pady=4)
            qr_data_url = d.get("qrcode_data_url") or ""
            if qr_data_url.startswith("data:image/png;base64,"):
                try:
                    raw = base64.b64decode(qr_data_url.split(",", 1)[1])
                    pil_img = Image.open(io.BytesIO(raw)).convert("RGB")
                    ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(170, 170))
                    self._qr_images.append(ctk_img)
                    ctk.CTkLabel(qr_col, image=ctk_img, text="").pack(padx=12, pady=(12, 4))
                except Exception:
                    IST_Label(qr_col, "QR indisponible", size=10, color=COLORS["text_muted"]).pack(padx=20, pady=40)
            IST_Label(qr_col, d.get("serial_number", ""), size=10, bold=True,
                      color=COLORS["secondary"]).pack(padx=12, pady=(0, 10))

            # Details on right
            info_col = ctk.CTkFrame(body, fg_color="transparent")
            info_col.pack(side="left", fill="both", expand=True)
            status_color = COLORS["success"] if d.get("valid") else COLORS["error"]
            status_title = "✅  DIPLÔME AUTHENTIQUE" if d.get("valid") else "❌  DIPLÔME REJETÉ"
            IST_Label(info_col, status_title, size=16, bold=True, color=status_color).pack(anchor="w", pady=(0, 8))

            info = [
                ("Étudiant",       d.get("student_name", "")),
                ("Matricule",      d.get("matricule", "")),
                ("Sexe",           d.get("sexe") or d.get("gender") or "Non renseigné"),
                ("Né(e) le",       f"{d.get('birth_date', '')} à {d.get('birth_place', '')}"),
                ("Nationalité",    d.get("nationality", "")),
                ("Type",           d.get("level", "")),
                ("Filière",        d.get("filiere", "")),
                ("Spécialité",     d.get("speciality", "")),
                ("Mention",        MENTION_LABELS.get(d.get("mention", ""), d.get("mention", ""))),
                ("Année acad.",    d.get("academic_year", "")),
                ("Date obtention", d.get("obtention_date", "")),
                ("Statut",         d.get("status", "")),
            ]
            for label, value in info:
                row = ctk.CTkFrame(info_col, fg_color="transparent")
                row.pack(fill="x", pady=1)
                IST_Label(row, f"{label} :", size=11, bold=True, color=COLORS["text_muted"]).pack(side="left", padx=(0, 8))
                IST_Label(row, str(value), size=11).pack(side="left")

            pdf_rel = d.get("verify_pdf_url", "")
            if pdf_rel:
                full_pdf_url = api.server_root() + pdf_rel
                IST_Button(
                    info_col,
                    "📄  Ouvrir l'attestation PDF officielle",
                    command=lambda u=full_pdf_url: webbrowser.open(u),
                    variant="primary",
                    width=250,
                ).pack(anchor="w", pady=(10, 0))

    def _verify(self):
        serial = self.serial_entry.get().strip()
        matricule = self.matricule_entry.get().strip()
        if not serial or not matricule:
            for w in self.result_frame.winfo_children(): w.destroy()
            IST_Label(
                self.result_frame,
                "Veuillez saisir le numéro de série et le matricule.",
                size=12,
                color=COLORS["error"],
            ).pack(pady=10)
            return

        for w in self.result_frame.winfo_children(): w.destroy()
        IST_Label(self.result_frame, "Vérification en cours...",
                  size=13, color=COLORS["text_muted"]).pack(pady=30)

        def do():
            try:
                r = api.get(f"/verify/{serial}", params={"matricule": matricule})
                self.after(0, lambda res=r: self._show_result(res))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda m=err_msg: self._show_error(m))

        threading.Thread(target=do, daemon=True).start()

    def _show_result(self, data: dict):
        for w in self.result_frame.winfo_children(): w.destroy()

        if data.get("valid"):
            d = data["diploma"]
            card = IST_Card(self.result_frame)
            card.pack(fill="x", pady=10)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=25, pady=20)

            IST_Label(inner, "✅  DIPLÔME AUTHENTIQUE", size=20, bold=True,
                      color=COLORS["success"]).pack(pady=(0, 15))

            info = [
                ("Étudiant",       d.get("student_name","")),
                ("Matricule",      d.get("matricule","")),
                ("Sexe",           d.get("sexe") or d.get("gender") or "Non renseigné"),
                ("N° Série",       d.get("serial_number","")),
                ("Niveau",         d.get("level","")),
                ("Filière",        d.get("filiere","")),
                ("Spécialité",     d.get("speciality","")),
                ("Mention",        MENTION_LABELS.get(d.get("mention",""), d.get("mention",""))),
                ("Date obtention", d.get("obtention_date","")),
                ("Année acad.",    d.get("academic_year","")),
                ("Institution",    d.get("institution","")),
                ("Statut",         d.get("status","")),
            ]
            for label, value in info:
                row = ctk.CTkFrame(inner, fg_color="transparent")
                row.pack(fill="x", pady=3)
                IST_Label(row, f"{label} :", size=11, bold=True,
                          color=COLORS["text_muted"]).pack(side="left", padx=(0, 10))
                IST_Label(row, value, size=11).pack(side="left")
        else:
            card = IST_Card(self.result_frame)
            card.pack(fill="x", pady=10)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=25, pady=30)
            IST_Label(inner, "❌  DIPLÔME NON TROUVÉ", size=20, bold=True,
                      color=COLORS["error"]).pack()
            IST_Label(inner, data.get("message", "Ce diplôme n'existe pas dans notre base de données"),
                      size=12, color=COLORS["text_muted"]).pack(pady=10)

    def _show_error(self, msg):
        for w in self.result_frame.winfo_children(): w.destroy()
        IST_Label(self.result_frame, f"Erreur: {msg}", size=12, color=COLORS["error"]).pack(pady=30)


# ══════════════════════════════════════════════════════════════════════════════
#  CONFIG PAGE
# ══════════════════════════════════════════════════════════════════════════════

class ConfigPage(ctk.CTkFrame):
    def __init__(self, master, app: MainApp):
        super().__init__(master, fg_color=COLORS["bg_dark"], corner_radius=0)
        self.app = app
        self._build()

    def _build(self):
        IST_Label(self, "⚙️  Configuration du Système", size=22, bold=True).pack(
            padx=30, pady=(25, 20), anchor="w")

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=30, pady=(0, 20))

        # 👤 Profil Administrateur & Identifiants
        prof_card = IST_Card(scroll)
        prof_card.pack(fill="x", pady=(0, 15))
        hp = ctk.CTkFrame(prof_card, fg_color="transparent")
        hp.pack(fill="x", padx=20, pady=15)
        IST_Label(hp, "👤  Profil & Identifiants Administrateur", size=14, bold=True).pack(anchor="w")

        p_inner = ctk.CTkFrame(prof_card, fg_color="transparent")
        p_inner.pack(fill="x", padx=20, pady=(0, 15))

        def pfield(label, widget):
            r = ctk.CTkFrame(p_inner, fg_color="transparent")
            r.pack(fill="x", pady=4)
            IST_Label(r, label, size=11, color=COLORS["text_muted"]).pack(anchor="w")
            widget.pack(fill="x", pady=(2, 0))

        self.prof_fname = IST_Entry(p_inner, placeholder="Prénom")
        self.prof_lname = IST_Entry(p_inner, placeholder="Nom")
        self.prof_email = IST_Entry(p_inner, placeholder="Adresse Email (identifiant de connexion)")
        self.prof_new_pass = IST_Entry(p_inner, placeholder="Nouveau mot de passe (optionnel)", show="*")
        self.prof_cur_pass = IST_Entry(p_inner, placeholder="Mot de passe actuel (requis si changement de passe)", show="*")

        pfield("Prénom :", self.prof_fname)
        pfield("Nom de famille :", self.prof_lname)
        pfield("Adresse Email (identifiant de connexion à chaque session) :", self.prof_email)
        pfield("Nouveau mot de passe (laisser vide si inchangé) :", self.prof_new_pass)
        pfield("Mot de passe actuel (requis pour modifier le mot de passe) :", self.prof_cur_pass)

        IST_Button(p_inner, "💾  Enregistrer le Profil & Identifiants",
                   command=self._save_profile, variant="success", width=280).pack(pady=(12, 5))

        self._load_profile_data()

        # 🖋️ Signataires Officiels (Directeur Général & Ministre)
        sig_card = IST_Card(scroll)
        sig_card.pack(fill="x", pady=(0, 15))
        hs = ctk.CTkFrame(sig_card, fg_color="transparent")
        hs.pack(fill="x", padx=20, pady=15)
        IST_Label(hs, "🖋️  Signataires Officiels (Directeur Général & Ministre)", size=14, bold=True).pack(
            side="left", anchor="w"
        )
        IST_Label(
            hs,
            "Appliqué automatiquement à tous les modèles de diplômes",
            size=10,
            color=COLORS["text_muted"],
        ).pack(side="right")

        s_inner = ctk.CTkFrame(sig_card, fg_color="transparent")
        s_inner.pack(fill="x", padx=20, pady=(0, 15))

        def sfield(label, widget):
            r = ctk.CTkFrame(s_inner, fg_color="transparent")
            r.pack(fill="x", pady=3)
            IST_Label(r, label, size=11, color=COLORS["text_muted"]).pack(anchor="w")
            widget.pack(fill="x", pady=(2, 0))

        self.sig_dir_title = IST_Entry(s_inner, placeholder="Le Directeur Général de l'IST")
        self.sig_dir_name = IST_Entry(s_inner, placeholder="Pr. Jean Paul MAMBOUNDOU")
        self.sig_min_title = IST_Entry(s_inner, placeholder="Le Ministre de l'Enseignement Supérieur")
        self.sig_min_subtitle = IST_Entry(s_inner, placeholder="et de la Recherche Scientifique")
        self.sig_min_name = IST_Entry(s_inner, placeholder="Pr. Charles Edgar MOMBO")

        sfield("Titre du Directeur Général :", self.sig_dir_title)
        sfield("Nom du Directeur Général :", self.sig_dir_name)
        sfield("Titre du Ministre :", self.sig_min_title)
        sfield("Complément du titre du Ministre :", self.sig_min_subtitle)
        sfield("Nom du Ministre :", self.sig_min_name)

        IST_Button(
            s_inner,
            "💾  Enregistrer sur tous les diplômes",
            command=self._save_signatories,
            variant="success",
            width=280,
        ).pack(pady=(12, 4))

        self._load_signatories()

        # API Status
        api_card = IST_Card(scroll)
        api_card.pack(fill="x", pady=(0, 15))
        h = ctk.CTkFrame(api_card, fg_color="transparent")
        h.pack(fill="x", padx=20, pady=15)
        IST_Label(h, "🌐  Connexion API", size=14, bold=True).pack(anchor="w")

        row = ctk.CTkFrame(api_card, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(0, 8))
        IST_Label(row, "URL Backend :", size=11).pack(side="left")
        self.api_entry = IST_Entry(row)
        self.api_entry.insert(0, api.base_url)
        self.api_entry.pack(side="left", fill="x", expand=True, padx=10)
        IST_Button(row, "🔌  Appliquer & Tester", command=self._test_api,
                   variant="accent", width=165).pack(side="left")

        preset_row = ctk.CTkFrame(api_card, fg_color="transparent")
        preset_row.pack(fill="x", padx=20, pady=(0, 6))
        IST_Button(
            preset_row,
            "🌍  En ligne (https://ist-ga.com)",
            command=lambda: self._use_api_preset(ONLINE_API_BASE),
            variant="primary",
            width=230,
        ).pack(side="left", padx=(0, 8))
        IST_Button(
            preset_row,
            "💻  Local (127.0.0.1:8000)",
            command=lambda: self._use_api_preset(LOCAL_API_BASE),
            variant="secondary",
            width=200,
        ).pack(side="left")

        self.api_status = IST_Label(api_card, "", size=11)
        self.api_status.pack(padx=20, pady=(0, 10))

        # Diploma template management
        templates_card = IST_Card(scroll)
        templates_card.pack(fill="x", pady=(0, 15))
        ht = ctk.CTkFrame(templates_card, fg_color="transparent")
        ht.pack(fill="x", padx=20, pady=15)
        IST_Label(ht, "📜  Contenu des Diplômes", size=14, bold=True).pack(
            side="left", anchor="w"
        )
        IST_Label(
            ht,
            "Textes, lois et signataires modifiables par la Scolarité",
            size=10,
            color=COLORS["text_muted"],
        ).pack(side="right")

        self.template_list_frame = ctk.CTkFrame(
            templates_card, fg_color="transparent"
        )
        self.template_list_frame.pack(fill="x", padx=20, pady=(0, 15))
        self._refresh_templates()

        # Data backup
        backup_card = IST_Card(scroll)
        backup_card.pack(fill="x", pady=(0, 15))
        bh = ctk.CTkFrame(backup_card, fg_color="transparent")
        bh.pack(fill="x", padx=20, pady=15)
        IST_Label(bh, "💾  Sauvegarde des données", size=14, bold=True).pack(
            side="left", anchor="w"
        )
        IST_Button(
            bh,
            "🔒  Créer une sauvegarde",
            command=self._backup_data,
            variant="success",
            width=220,
        ).pack(side="right")

        # Diploma creation history
        history_card = IST_Card(scroll)
        history_card.pack(fill="x", pady=(0, 15))
        hh = ctk.CTkFrame(history_card, fg_color="transparent")
        hh.pack(fill="x", padx=20, pady=15)
        IST_Label(hh, "🕘  Historique des créations", size=14, bold=True).pack(
            side="left", anchor="w"
        )
        IST_Button(
            hh,
            "🔒  Consulter avec mot de passe",
            command=self._show_history,
            variant="accent",
            width=240,
        ).pack(side="right")

        # Specialities management
        spec_card = IST_Card(scroll)
        spec_card.pack(fill="x", pady=(0, 15))
        h2 = ctk.CTkFrame(spec_card, fg_color="transparent")
        h2.pack(fill="x", padx=20, pady=15)
        IST_Label(h2, "📚  Filières et spécialités", size=14, bold=True).pack(side="left", anchor="w")
        IST_Button(h2, "🏢  Ajouter les spécialités Management",
                   command=self._add_management_specs,
                   variant="accent", width=250).pack(side="right", padx=(5, 0))
        IST_Button(h2, "➕  Ajouter", command=self._add_spec,
                   variant="success", width=120).pack(side="right")

        self.spec_list_frame = ctk.CTkFrame(spec_card, fg_color="transparent")
        self.spec_list_frame.pack(fill="x", padx=20, pady=(0, 15))
        self._refresh_specs()

        # Users management
        users_card = IST_Card(scroll)
        users_card.pack(fill="x", pady=(0, 15))
        h3 = ctk.CTkFrame(users_card, fg_color="transparent")
        h3.pack(fill="x", padx=20, pady=15)
        IST_Label(h3, "👥  Utilisateurs", size=14, bold=True).pack(side="left", anchor="w")

        try:
            users = api.get("/users")
            for u in users:
                r = ctk.CTkFrame(users_card, fg_color=COLORS["bg_mid"], corner_radius=8)
                r.pack(fill="x", padx=15, pady=3)
                ri = ctk.CTkFrame(r, fg_color="transparent")
                ri.pack(fill="x", padx=12, pady=6)
                IST_Label(ri, f"{u['first_name']} {u['last_name']}", size=11, bold=True).pack(side="left")
                IST_Label(ri, u['email'], size=10, color=COLORS["text_muted"]).pack(side="left", padx=10)
                IST_Label(ri, u['role'], size=10, color=COLORS["secondary"]).pack(side="right")
        except Exception:
            IST_Label(users_card, "Accès restreint aux administrateurs",
                      size=11, color=COLORS["text_muted"]).pack(padx=20, pady=10)

        users_card.pack(fill="x", pady=(0, 15))

        # Info
        info_card = IST_Card(scroll)
        info_card.pack(fill="x", pady=(0, 15))
        h4 = ctk.CTkFrame(info_card, fg_color="transparent")
        h4.pack(fill="x", padx=20, pady=15)
        IST_Label(h4, "ℹ️  À propos", size=14, bold=True).pack(anchor="w")
        infos = [
            ("Logiciel", "IST Diploma Management System"),
            ("Version",  "1.0.0"),
            ("Auteur",   "Institut Supérieur des Technologies"),
            ("Serveur",  api.server_root()),
        ]
        for k, v in infos:
            r = ctk.CTkFrame(info_card, fg_color="transparent")
            r.pack(fill="x", padx=20, pady=2)
            IST_Label(r, f"{k} :", size=11, bold=True, color=COLORS["text_muted"]).pack(side="left")
            IST_Label(r, v, size=11).pack(side="left", padx=8)

        IST_Button(info_card, "🌐  Ouvrir le site / portail web",
                   command=lambda: webbrowser.open(api.server_root()),
                   variant="accent", width=260).pack(padx=20, pady=(5, 15))

    def _load_signatories(self):
        def do():
            try:
                data = api.get("/templates/signatories")
                def apply():
                    for widget, key in (
                        (self.sig_dir_title, "director_title"),
                        (self.sig_dir_name, "director_name"),
                        (self.sig_min_title, "minister_title"),
                        (self.sig_min_subtitle, "minister_subtitle"),
                        (self.sig_min_name, "minister_name"),
                    ):
                        widget.delete(0, "end")
                        widget.insert(0, str(data.get(key) or ""))
                self.after(0, apply)
            except Exception:
                pass
        threading.Thread(target=do, daemon=True).start()

    def _save_signatories(self):
        dir_name = self.sig_dir_name.get().strip()
        min_name = self.sig_min_name.get().strip()
        if not dir_name or not min_name:
            messagebox.showwarning(
                "Champs requis",
                "Veuillez renseigner le nom du Directeur Général et celui du Ministre.",
            )
            return

        payload = {
            "director_title": self.sig_dir_title.get().strip() or "Le Directeur Général de l'IST",
            "director_name": dir_name,
            "minister_title": self.sig_min_title.get().strip() or "Le Ministre de l'Enseignement Supérieur",
            "minister_subtitle": self.sig_min_subtitle.get().strip(),
            "minister_name": min_name,
        }

        def do():
            try:
                res = api.put("/templates/signatories", payload)
                self.app._templates = api.get("/templates")
                self.after(0, lambda r=res: (
                    self._refresh_templates(),
                    messagebox.showinfo("Succès", r.get("message", "Signataires enregistrés !")),
                ))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: messagebox.showerror("Erreur", m))

        threading.Thread(target=do, daemon=True).start()

    def _use_api_preset(self, url: str):
        saved = api.set_base_url(url)
        self.api_entry.delete(0, "end")
        self.api_entry.insert(0, saved)
        self._test_api()

    def _test_api(self):
        target_url = self.api_entry.get().strip().rstrip("/") or api.base_url
        saved = api.set_base_url(target_url)
        health_url = f"{saved}/health"

        def do():
            try:
                api.session.get(health_url, timeout=8).raise_for_status()
                self.after(0, lambda u=saved: self.api_status.configure(
                    text=f"✅  Connecté à {u}", text_color=COLORS["success"]))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda m=err_msg: self.api_status.configure(
                    text=f"❌  Hors ligne: {m}", text_color=COLORS["error"]))
        threading.Thread(target=do, daemon=True).start()

    def _refresh_specs(self):
        for w in self.spec_list_frame.winfo_children(): w.destroy()
        for s in self.app._specialities:
            r = ctk.CTkFrame(self.spec_list_frame, fg_color=COLORS["bg_mid"], corner_radius=8)
            r.pack(fill="x", pady=2)
            ri = ctk.CTkFrame(r, fg_color="transparent")
            ri.pack(fill="x", padx=10, pady=5)
            IST_Label(ri, f"[{s['code']}] {s['name']}", size=11, bold=True).pack(side="left")
            IST_Label(
                ri,
                f"(Filière : {_filiere_for_speciality(s)})",
                size=10,
                color=COLORS["text_muted"],
            ).pack(side="left", padx=10)

            ctk.CTkButton(ri, text="✏️ Modifier", width=95, height=26,
                          fg_color=COLORS["accent"], hover_color="#246D91",
                          corner_radius=6, font=ctk.CTkFont(size=10, weight="bold"),
                          command=lambda spec=s: self._edit_spec(spec),
                          ).pack(side="right", padx=(5, 0))

            ctk.CTkButton(ri, text="🗑️ Supprimer", width=95, height=26,
                          fg_color=COLORS["error"], hover_color="#C0392B",
                          corner_radius=6, font=ctk.CTkFont(size=10, weight="bold"),
                          command=lambda spec_id=s["id"], spec_name=s["name"]: self._delete_spec(spec_id, spec_name),
                          ).pack(side="right")

    def _refresh_templates(self):
        for w in self.template_list_frame.winfo_children():
            w.destroy()

        templates = getattr(self.app, "_templates", [])
        if not templates:
            IST_Label(
                self.template_list_frame,
                "Aucun modèle disponible",
                size=11,
                color=COLORS["text_muted"],
            ).pack(pady=10)
            return

        for template in templates:
            r = ctk.CTkFrame(
                self.template_list_frame,
                fg_color=COLORS["bg_mid"],
                corner_radius=8,
            )
            r.pack(fill="x", pady=2)
            ri = ctk.CTkFrame(r, fg_color="transparent")
            ri.pack(fill="x", padx=10, pady=5)
            IST_Label(
                ri,
                f"{template['name']} — {template['level']}",
                size=11,
                bold=True,
            ).pack(side="left")
            IST_Button(
                ri,
                "✏️  Modifier le contenu",
                command=lambda tpl=template: self._edit_template(tpl),
                variant="accent",
                width=170,
            ).pack(side="right")

    def _show_history(self):
        dlg = PasswordInputDialog(
            self,
            title="🔒 Historique — Authentification",
            prompt="Entrez votre mot de passe administrateur pour consulter l'historique des créations :",
            button_text="✔ Consulter",
        )
        password = dlg.get_password()
        if not password:
            return

        def fetch():
            try:
                records = api.post("/diplomas/history", {"password": password})
                self.after(0, lambda: self._display_history(records))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror(
                    "Accès refusé", str(err)
                ))

        threading.Thread(target=fetch, daemon=True).start()

    def _backup_data(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Sauvegarde sécurisée")
        dialog.geometry("460x300")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg_dark"])

        IST_Label(
            dialog,
            "🔒  Sauvegarde des données",
            size=17,
            bold=True,
        ).pack(padx=20, pady=(20, 5), anchor="w")
        IST_Label(
            dialog,
            "Entrez votre mot de passe administrateur, puis choisissez le format.",
            size=11,
            color=COLORS["text_muted"],
            wraplength=400,
        ).pack(padx=20, pady=(0, 15), anchor="w")

        password_entry = ctk.CTkEntry(
            dialog,
            show="*",
            placeholder_text="Mot de passe administrateur",
            fg_color=COLORS["bg_mid"],
            border_color=COLORS["border"],
            height=38,
        )
        password_entry.pack(fill="x", padx=20, pady=(0, 20))

        def create(export_format):
            password = password_entry.get().strip()
            if not password:
                messagebox.showwarning(
                    "Mot de passe requis",
                    "Veuillez saisir votre mot de passe administrateur.",
                )
                return

            extensions = {
                "excel": ("Fichier Excel", "*.xlsx"),
                "json": ("Fichier JSON", "*.json"),
                "db": ("Base SQLite", "*.db"),
            }
            label, pattern = extensions[export_format]
            save = filedialog.asksaveasfilename(
                defaultextension=pattern.replace("*", ""),
                filetypes=[(label, pattern)],
                title=f"Enregistrer la sauvegarde {export_format.upper()}",
            )
            if not save:
                return

            def run():
                try:
                    api.download_backup(export_format, password, save)
                    self.after(0, lambda: (
                        dialog.destroy(),
                        messagebox.showinfo(
                            "Sauvegarde créée",
                            f"Sauvegarde enregistrée :\n{save}",
                        ),
                    ))
                except Exception as e:
                    self.after(0, lambda err=e: messagebox.showerror(
                        "Erreur de sauvegarde", str(err)
                    ))

            threading.Thread(target=run, daemon=True).start()

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=10)
        IST_Button(
            buttons,
            "📊  Excel",
            command=lambda: create("excel"),
            variant="accent",
            width=120,
        ).pack(side="left", padx=4)
        IST_Button(
            buttons,
            "🗄️  Base BDD",
            command=lambda: create("db"),
            variant="accent",
            width=120,
        ).pack(side="left", padx=4)
        IST_Button(
            buttons,
            "{ }  JSON",
            command=lambda: create("json"),
            variant="accent",
            width=120,
        ).pack(side="left", padx=4)

    def _display_history(self, records):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Historique des créations de diplômes")
        dialog.geometry("980x680")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg_dark"])

        IST_Label(
            dialog,
            "🕘  Historique des créations de diplômes",
            size=18,
            bold=True,
        ).pack(padx=20, pady=(20, 10), anchor="w")

        scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        if not records:
            IST_Label(
                scroll,
                "Aucun diplôme créé.",
                size=12,
                color=COLORS["text_muted"],
            ).pack(pady=30)
            return

        for record in records:
            row = ctk.CTkFrame(scroll, fg_color=COLORS["bg_mid"], corner_radius=8)
            row.pack(fill="x", pady=4)
            IST_Label(
                row,
                record.get("serial_number", ""),
                size=11,
                bold=True,
                color=COLORS["secondary"],
            ).pack(side="left", padx=12, pady=10)
            IST_Label(
                row,
                record.get("student_name", ""),
                size=11,
                bold=True,
            ).pack(side="left", padx=8)
            IST_Label(
                row,
                record.get("speciality_name", ""),
                size=10,
                color=COLORS["text_muted"],
            ).pack(side="left", padx=8)
            IST_Label(
                row,
                record.get("template_name", ""),
                size=10,
            ).pack(side="left", padx=8)
            IST_Label(
                row,
                str(record.get("created_at", ""))[:19].replace("T", " "),
                size=10,
                color=COLORS["text_muted"],
            ).pack(side="right", padx=12)

    def _edit_template(self, template):
        dialog = ctk.CTkToplevel(self)
        dialog.title(f"Modifier le diplôme — {template['name']}")
        dialog.geometry("760x760")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg_dark"])

        scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20, pady=20)
        IST_Label(
            scroll,
            f"Contenu du modèle {template['name']}",
            size=16,
            bold=True,
        ).pack(pady=(0, 15))

        def field(label, widget):
            IST_Label(scroll, label, size=11, color=COLORS["text_muted"]).pack(
                anchor="w", pady=(8, 2)
            )
            widget.pack(fill="x")

        name_entry = IST_Entry(scroll)
        name_entry.insert(0, template.get("name", ""))
        field("Nom du modèle :", name_entry)

        full_title_entry = IST_Entry(scroll)
        full_title_entry.insert(0, template.get("full_title", ""))
        field("Intitulé officiel :", full_title_entry)

        try:
            config = json.loads(template.get("layout_config") or "{}")
            if not isinstance(config, dict):
                config = {}
        except (TypeError, ValueError):
            config = {}

        title_entry = IST_Entry(scroll)
        title_entry.insert(0, config.get("title", ""))
        field("Titre affiché sur le diplôme :", title_entry)

        jury_text = ctk.CTkTextbox(scroll, height=65)
        jury_text.insert("1.0", config.get("jury_text", ""))
        field("Texte du jury :", jury_text)

        legal_text = ctk.CTkTextbox(scroll, height=210)
        legal_text.insert("1.0", config.get("legal_text", ""))
        field("Lois / textes réglementaires (un texte par ligne) :", legal_text)

        body_text = ctk.CTkTextbox(scroll, height=90)
        body_text.insert("1.0", config.get("body_text", ""))
        field("Texte de délivrance :", body_text)

        issue_place = IST_Entry(scroll)
        issue_place.insert(0, config.get("issue_place", "Libreville"))
        field("Lieu de délivrance :", issue_place)

        qr_label = IST_Entry(scroll)
        qr_label.insert(0, config.get("qr_label", "Scannez pour vérifier"))
        field("Texte sous le QR Code :", qr_label)

        footer_text = ctk.CTkTextbox(scroll, height=65)
        footer_text.insert("1.0", config.get("footer_text", ""))
        field("Texte du pied de page :", footer_text)

        director_title = IST_Entry(scroll)
        director_title.insert(
            0,
            config.get("director_title", "Le Directeur Général de l'IST"),
        )
        field("Titre du directeur général :", director_title)

        director_name = IST_Entry(scroll)
        director_name.insert(
            0,
            config.get("director_name", "Pr. Jean Paul MAMBOUNDOU"),
        )
        field("Nom du directeur général (préfixe Pr.) :", director_name)

        minister_title = IST_Entry(scroll)
        minister_title.insert(
            0,
            config.get(
                "minister_title",
                "Le Ministre de l'Enseignement Supérieur",
            ),
        )
        field("Titre du ministre :", minister_title)

        minister_subtitle = IST_Entry(scroll)
        minister_subtitle.insert(
            0,
            config.get(
                "minister_subtitle",
                "et de la Recherche Scientifique",
            ),
        )
        field("Complément du titre du ministre :", minister_subtitle)

        minister_name = IST_Entry(scroll)
        minister_name.insert(
            0,
            config.get("minister_name", "Pr. Charles Edgar MOMBO"),
        )
        field("Nom du ministre (préfixe Pr.) :", minister_name)

        def save():
            payload_config = dict(config)
            payload_config.update({
                "title": title_entry.get().strip(),
                "jury_text": jury_text.get("1.0", "end").strip(),
                "legal_text": legal_text.get("1.0", "end").strip(),
                "body_text": body_text.get("1.0", "end").strip(),
                "issue_place": issue_place.get().strip(),
                "qr_label": qr_label.get().strip(),
                "footer_text": footer_text.get("1.0", "end").strip(),
                "director_title": director_title.get().strip(),
                "director_name": director_name.get().strip(),
                "minister_title": minister_title.get().strip(),
                "minister_subtitle": minister_subtitle.get().strip(),
                "minister_name": minister_name.get().strip(),
            })
            payload = {
                "name": name_entry.get().strip(),
                "full_title": full_title_entry.get().strip(),
                "layout_config": payload_config,
            }

            def run():
                try:
                    api.put(f"/templates/{template['id']}", payload)
                    self.app._templates = api.get("/templates")
                    self.after(0, lambda: (
                        self._refresh_templates(),
                        dialog.destroy(),
                        messagebox.showinfo(
                            "Succès",
                            "Le contenu du diplôme a été enregistré.",
                        ),
                    ))
                except Exception as e:
                    self.after(0, lambda err=e: messagebox.showerror(
                        "Erreur de sauvegarde", str(err)
                    ))

            threading.Thread(target=run, daemon=True).start()

        IST_Button(
            scroll,
            "💾  Enregistrer le contenu",
            command=save,
            variant="success",
            width=250,
        ).pack(pady=20)

    def _delete_spec(self, spec_id: str, spec_name: str):
        if messagebox.askyesno("Confirmation", f"Voulez-vous vraiment supprimer/désactiver la filière :\n'{spec_name}' ?"):
            def do():
                try:
                    res = api.delete(f"/specialities/{spec_id}")
                    self.app._specialities = api.get("/specialities")
                    self.after(0, lambda: (
                        self._refresh_specs(),
                        messagebox.showinfo("Succès", res.get("message", "Filière supprimée avec succès !"))
                    ))
                except Exception as e:
                    self.after(0, lambda err=e: messagebox.showerror("Erreur de suppression", str(err)))
            threading.Thread(target=do, daemon=True).start()

    def _add_spec(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("➕ Nouvelle spécialité")
        dialog.geometry("420x360")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg_dark"])

        IST_Label(dialog, "Nouvelle spécialité", size=16, bold=True).pack(padx=20, pady=20)
        code = IST_Entry(dialog, placeholder="Code (ex. INFO, MGE)")
        code.pack(fill="x", padx=20, pady=5)
        name = IST_Entry(dialog, placeholder="Nom de la spécialité")
        name.pack(fill="x", padx=20, pady=5)
        dept = IST_Combobox(dialog, values=["Informatique", "Management"])
        dept.set("Informatique")
        dept.pack(fill="x", padx=20, pady=5)

        def do_save():
            c_val = code.get().strip().upper()
            n_val = name.get().strip()
            d_val = dept.get().strip() or None
            if not c_val or not n_val:
                messagebox.showwarning("Champs requis", "Le code et le nom complet sont obligatoires.")
                return

            def run():
                try:
                    api.post("/specialities", {
                        "code": c_val,
                        "name": n_val,
                        "department": d_val,
                    })
                    self.app._specialities = api.get("/specialities")
                    self.after(0, lambda: (
                        self._refresh_specs(),
                        dialog.destroy(),
                        messagebox.showinfo("Succès", f"Spécialité [{c_val}] {n_val} ajoutée avec succès !"),
                    ))
                except Exception as e:
                    self.after(0, lambda err=e: messagebox.showerror("Erreur d'ajout", str(err)))

            threading.Thread(target=run, daemon=True).start()

        IST_Button(dialog, "💾  Enregistrer la spécialité", command=do_save,
                   variant="success", width=220).pack(pady=20)

    def _add_management_specs(self):
        definitions = [
            ("MGE", "Management des Entreprises"),
            ("GFC", "Gestion Financière et Comptable"),
            ("MKT", "Marketing et Communication"),
            ("GRH", "Gestion des Ressources Humaines"),
            ("MPR", "Management de Projets"),
        ]

        def run():
            created = []
            existing = []
            try:
                existing_codes = {
                    item["code"].upper()
                    for item in self.app._specialities
                }
                for code, name in definitions:
                    if code in existing_codes:
                        existing.append(name)
                        continue
                    api.post("/specialities", {
                        "code": code,
                        "name": name,
                        "department": "Management",
                    })
                    created.append(name)
                    existing_codes.add(code)

                self.app._specialities = api.get("/specialities")
                message = ""
                if created:
                    message += (
                        f"{len(created)} spécialité(s) Management ajoutée(s) :\n"
                        + "\n".join(f"• {name}" for name in created)
                    )
                if existing:
                    if message:
                        message += "\n\n"
                    message += (
                        "Déjà présentes :\n"
                        + "\n".join(f"• {name}" for name in existing)
                    )
                self.after(0, lambda: (
                    self._refresh_specs(),
                    messagebox.showinfo("Spécialités Management", message),
                ))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror(
                    "Erreur d'ajout",
                    str(err),
                ))

        threading.Thread(target=run, daemon=True).start()

    def _edit_spec(self, spec):
        dialog = ctk.CTkToplevel(self)
        dialog.title("✏️ Modifier la spécialité")
        dialog.geometry("420x360")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg_dark"])

        IST_Label(dialog, "Modifier la spécialité", size=16, bold=True).pack(
            padx=20, pady=20
        )
        code = IST_Entry(dialog, placeholder="Code")
        code.insert(0, spec.get("code", ""))
        code.pack(fill="x", padx=20, pady=5)
        name = IST_Entry(dialog, placeholder="Nom de la spécialité")
        name.insert(0, spec.get("name", ""))
        name.pack(fill="x", padx=20, pady=5)
        dept = IST_Combobox(dialog, values=["Informatique", "Management"])
        dept.set(_filiere_for_speciality(spec))
        dept.pack(fill="x", padx=20, pady=5)

        def save():
            payload = {
                "code": code.get().strip().upper(),
                "name": name.get().strip(),
                "department": dept.get().strip(),
            }
            if not payload["code"] or not payload["name"]:
                messagebox.showwarning(
                    "Champs requis",
                    "Le code et le nom complet sont obligatoires.",
                )
                return

            def run():
                try:
                    api.put(f"/specialities/{spec['id']}", payload)
                    self.app._specialities = api.get("/specialities")
                    self.after(0, lambda: (
                        self._refresh_specs(),
                        dialog.destroy(),
                        messagebox.showinfo(
                            "Succès",
                            "La spécialité a été modifiée avec succès.",
                        ),
                    ))
                except Exception as e:
                    self.after(0, lambda err=e: messagebox.showerror(
                        "Erreur de modification", str(err)
                    ))

            threading.Thread(target=run, daemon=True).start()

        IST_Button(
            dialog,
            "💾  Enregistrer les modifications",
            command=save,
            variant="success",
            width=250,
        ).pack(pady=20)


    def _load_profile_data(self):
        def fetch():
            try:
                user = api.get("/auth/me")
                self.after(0, lambda: (
                    self.prof_fname.delete(0, "end"), self.prof_fname.insert(0, user.get("first_name", "")),
                    self.prof_lname.delete(0, "end"), self.prof_lname.insert(0, user.get("last_name", "")),
                    self.prof_email.delete(0, "end"), self.prof_email.insert(0, user.get("email", "")),
                ))
            except Exception:
                pass
        threading.Thread(target=fetch, daemon=True).start()

    def _save_profile(self):
        fname = self.prof_fname.get().strip()
        lname = self.prof_lname.get().strip()
        email = self.prof_email.get().strip()
        new_pass = self.prof_new_pass.get().strip()
        cur_pass = self.prof_cur_pass.get().strip()

        if not fname or not lname or not email:
            messagebox.showwarning("Champs requis", "Le nom, le prénom et l'adresse email sont obligatoires.")
            return

        payload = {
            "first_name": fname,
            "last_name": lname,
            "email": email,
        }
        if new_pass:
            if not cur_pass:
                messagebox.showwarning("Mot de passe actuel requis", "Veuillez saisir votre mot de passe actuel pour valider la modification du mot de passe.")
                return
            payload["new_password"] = new_pass
            payload["current_password"] = cur_pass

        def do():
            try:
                u = api.put("/auth/me", payload)
                full_name = f"{u['first_name']} {u['last_name']}"
                api.user_info["full_name"] = full_name
                self.after(0, lambda: (
                    self.app.user_label.configure(text=f"Connecté : {full_name}"),
                    self.prof_new_pass.delete(0, "end"),
                    self.prof_cur_pass.delete(0, "end"),
                    messagebox.showinfo(
                        "Profil mis à jour ✅",
                        f"Profil enregistré avec succès !\n\nInformations mises à jour :\n- Nom : {full_name}\n- Email : {u['email']}\n\nÀ chaque nouvelle connexion, vous devrez utiliser ces nouveaux identifiants."
                    )
                ))
            except Exception as e:
                self.after(0, lambda err=e: messagebox.showerror("Erreur de sauvegarde", str(err)))

        threading.Thread(target=do, daemon=True).start()



# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def launch_main():
    app = MainApp()
    app.mainloop()


def launch_login():
    login = LoginScreen(on_success=launch_main)
    login.mainloop()


if __name__ == "__main__":
    launch_login()
