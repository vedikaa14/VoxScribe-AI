from pathlib import Path

BACKEND_APP_DIR = (
    Path(__file__).resolve().parents[2] / "backend" / "app"
)

if BACKEND_APP_DIR.is_dir():
    backend_app_path = str(BACKEND_APP_DIR)
    if backend_app_path not in __path__:
        __path__.append(backend_app_path)
