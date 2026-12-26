# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec — IST Diploma Management
Génère un EXE autonome IST_Diplomes.exe, sans dossier _internal.
"""

import sys
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

# ── Chemins racine ─────────────────────────────────────────────────────────────
ROOT       = Path(SPECPATH)          # dossier contenant ce .spec
BACKEND    = ROOT / "backend"
DESKTOP    = ROOT / "desktop"
ICON_PATH  = str(ROOT / "icon.ico")

# ── Données supplémentaires (assets, thèmes, DB template) ─────────────────────
added_datas = [
    # Backend complet
    (str(BACKEND / "app"),    "backend/app"),
    (str(BACKEND / "assets"), "backend/assets"),
    (str(BACKEND / "ist_diplomes.db"), "backend"),   # DB template (copié au 1er lancement)
    # Desktop complet
    (str(DESKTOP / "assets"), "desktop/assets"),
]

# Les chemins sont détectés depuis l'environnement Python courant.
# Cela rend le build indépendant du nom d'utilisateur et du chemin d'installation.
added_datas += collect_data_files("customtkinter")
added_datas += collect_data_files(
    "reportlab",
    includes=["fonts/*", "graphics/*"],
)

# ── Imports cachés nécessaires ─────────────────────────────────────────────────
hidden_imports = [
    # Desktop UI loaded dynamically by launcher.py
    "main",
    "document_import",
    # FastAPI / Uvicorn / Starlette
    "uvicorn",
    "uvicorn.main",
    "uvicorn.config",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "fastapi",
    "fastapi.middleware.cors",
    "fastapi.staticfiles",
    "fastapi.responses",
    "starlette",
    "starlette.middleware",
    "starlette.middleware.cors",
    "starlette.staticfiles",
    "anyio",
    "anyio._backends._asyncio",
    "h11",
    "httptools",
    # SQLAlchemy
    "sqlalchemy",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.pool",
    # Pydantic / Jose
    "pydantic",
    "pydantic.v1",
    "jose",
    "jose.jwt",
    # Passlib / bcrypt
    "passlib",
    "passlib.handlers",
    "passlib.handlers.bcrypt",
    "bcrypt",
    # Multipart
    "multipart",
    "python_multipart",
    # ReportLab
    "reportlab",
    "reportlab.platypus",
    "reportlab.lib",
    "reportlab.lib.pagesizes",
    "reportlab.lib.styles",
    "reportlab.lib.units",
    "reportlab.pdfgen",
    "reportlab.pdfgen.canvas",
    # Document import
    "pypdf",
    "docx",
    "openpyxl",
    # QRCode / Pillow
    "qrcode",
    "qrcode.image.pil",
    "PIL",
    "PIL._imagingtk",
    "PIL.Image",
    "PIL.ImageTk",
    # Cryptography
    "cryptography",
    "cryptography.fernet",
    "cryptography.hazmat",
    "cryptography.hazmat.primitives",
    "cryptography.hazmat.backends",
    # CustomTkinter / Tkinter
    "customtkinter",
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
    # App modules (backend)
    "app",
    "app.main",
    "app.models",
    "app.schemas",
    "app.security",
    "app.database",
    "app.services",
    "app.services.pdf_service",
    "app.services.qrcode_service",
    "app.services.verification_pdf_service",
]

# ── Analyse ────────────────────────────────────────────────────────────────────
a = Analysis(
    [str(ROOT / "launcher.py")],
    pathex=[str(ROOT), str(BACKEND), str(DESKTOP)],
    binaries=[],
    datas=added_datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib", "numpy", "pandas", "scipy",
        "IPython", "jupyter", "notebook",
        "test", "tests", "unittest",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

# ── Exécutable ─────────────────────────────────────────────────────────────────
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="IST_Diplomes",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON_PATH,
)
