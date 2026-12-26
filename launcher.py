"""
IST Diploma Management — Unified Launcher
Démarre le serveur FastAPI en arrière-plan, puis l'interface CustomTkinter.
Compatible avec PyInstaller (frozen) et l'exécution directe (développement).
"""
import multiprocessing
import sys
import os
import time
import socket
import shutil
import traceback
import json
from urllib.request import urlopen
from ctypes import windll
from pathlib import Path


# ══════════════════════════════════════════════════════════════════════════════
#  Helpers de chemins — PyInstaller vs. développement
# ══════════════════════════════════════════════════════════════════════════════

def get_base_dir() -> Path:
    """Répertoire de l'exécutable (.exe) ou du projet (dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def get_bundle_dir() -> Path:
    """Répertoire d'extraction PyInstaller (_MEIPASS) ou racine du projet."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """
    Répertoire de données INSCRIPTIBLE de l'application.
    - Frozen : %APPDATA%\\IST_Diplomes
    - Dev    : dossier du projet
    """
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA", Path.home()))
        data = base / "IST_Diplomes"
    else:
        data = get_base_dir()
    data.mkdir(parents=True, exist_ok=True)
    return data


def get_log_path() -> Path:
    """Chemin du journal de démarrage, utilisable aussi depuis l'EXE."""
    return get_data_dir() / "server.log"


# ══════════════════════════════════════════════════════════════════════════════
#  Serveur FastAPI (processus séparé)
# ══════════════════════════════════════════════════════════════════════════════

def _server_process():
    """Fonction exécutée dans le sous-processus du serveur."""
    try:
        bundle_dir = get_bundle_dir()
        data_dir = get_data_dir()

        backend_dir = bundle_dir / "backend"
        db_path = data_dir / "ist_diplomes.db"
        media_dir = data_dir / "media"

        default_db = backend_dir / "ist_diplomes.db"
        if not db_path.exists():
            if not default_db.exists():
                raise FileNotFoundError(
                    f"Base de données modèle introuvable : {default_db}"
                )
            shutil.copy2(default_db, db_path)

        for sub in ("photos", "signatures", "pdfs", "qrcodes"):
            (media_dir / sub).mkdir(parents=True, exist_ok=True)

        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        os.environ["MEDIA_DIR"] = str(media_dir)
        os.environ["BACKEND_DIR"] = str(backend_dir)

        backend_str = str(backend_dir)
        if backend_str not in sys.path:
            sys.path.insert(0, backend_str)

        import uvicorn
        uvicorn.run(
            "app.main:app",
            host="127.0.0.1",
            port=8000,
            reload=False,
            app_dir=backend_str,
            log_config=None,
            log_level="warning",
        )
    except Exception:
        with get_log_path().open("a", encoding="utf-8") as log:
            log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n")
            traceback.print_exc(file=log)
        raise


def _wait_for_server(
    server_proc: multiprocessing.Process,
    host: str = "127.0.0.1",
    port: int = 8000,
    timeout: int = 40,
) -> bool:
    """Attend que le serveur accepte les connexions TCP."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not server_proc.is_alive():
            return False
        try:
            with socket.create_connection((host, port), timeout=1):
                time.sleep(0.2)
                return server_proc.is_alive()
        except OSError:
            time.sleep(0.4)
    return False


def _is_ist_server(
    host: str = "127.0.0.1",
    port: int = 8000,
) -> bool:
    """Vérifie qu'un serveur IST est déjà actif sur le port."""
    try:
        with urlopen(
            f"http://{host}:{port}/openapi.json",
            timeout=1.5,
        ) as response:
            schema = json.loads(response.read().decode("utf-8"))
        return schema.get("info", {}).get("title") == "IST Diploma Management API"
    except Exception:
        return False


# ══════════════════════════════════════════════════════════════════════════════
#  Interface Desktop (CustomTkinter)
# ══════════════════════════════════════════════════════════════════════════════

def _launch_desktop():
    """Importe et lance l'interface CustomTkinter."""
    bundle_dir  = get_bundle_dir()
    desktop_dir = bundle_dir / "desktop"
    desktop_str = str(desktop_dir)

    if desktop_str not in sys.path:
        sys.path.insert(0, desktop_str)

    # Le main.py du desktop utilise Path(__file__).parent pour les assets ;
    # on force le répertoire de travail pour que les chemins relatifs fonctionnent.
    os.chdir(desktop_str)

    import main as desktop_main  # noqa: PLC0415
    desktop_main.launch_login()


def _show_error(message: str):
    """Affiche une erreur même lorsque l'EXE est lancé sans console."""
    windll.user32.MessageBoxW(
        0,
        message,
        "IST Diplômes - Erreur de démarrage",
        0x10,
    )


# ══════════════════════════════════════════════════════════════════════════════
#  Point d'entrée
# ══════════════════════════════════════════════════════════════════════════════

def _wants_remote_server() -> bool:
    """Retourne True si l'utilisateur a configuré un serveur distant (ex: https://ist-ga.com)."""
    env_api = os.getenv("API_BASE", "").strip()
    if env_api:
        return not env_api.startswith(("http://127.0.0.1", "http://localhost"))
    cfg_path = get_data_dir() / "desktop_config.json"
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            val = str(data.get("api_base") or "").strip()
            if val:
                return not val.startswith(("http://127.0.0.1", "http://localhost"))
        except Exception:
            pass
    return False


def main() -> int:
    # OBLIGATOIRE pour PyInstaller multiprocessing sur Windows
    multiprocessing.freeze_support()

    server_proc = multiprocessing.Process(target=_server_process, daemon=True)
    owns_server = False
    try:
        if _wants_remote_server() or _is_ist_server():
            server_proc = None
        else:
            owns_server = True
            server_proc.start()
            if not _wait_for_server(server_proc):
                raise RuntimeError(
                    "Le serveur API n'a pas démarré dans le délai imparti.\n"
                    f"Consultez le journal : {get_log_path()}"
                )
        _launch_desktop()
    except Exception as exc:
        _show_error(
            "Impossible de démarrer IST Diplômes.\n\n"
            f"{exc}\n\n"
            f"Journal : {get_log_path()}"
        )
        return 1
    finally:
        if owns_server and server_proc is not None:
            if server_proc.is_alive():
                server_proc.terminate()
            server_proc.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
