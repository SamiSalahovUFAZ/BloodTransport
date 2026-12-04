"""WSGI entry point for a host with a persistent account directory."""

import os
import sys
from pathlib import Path

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project))

if "DATABASE_PATH" not in os.environ:
    storage = Path.home() / ".local" / "share" / "bloodtransport"
    storage.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.environ["DATABASE_PATH"] = str(storage / "transport.sqlite3")

os.environ.setdefault("SESSION_COOKIE_SECURE", "1")

from src.app import app  # noqa: E402

mount = os.environ.get("BLOODTRANSPORT_URL_PREFIX", "").rstrip("/")


def application(environ, start_response):
    if mount and not environ.get("SCRIPT_NAME"):
        path = environ.get("PATH_INFO", "")
        if path == mount or path.startswith(mount + "/"):
            environ["PATH_INFO"] = path[len(mount):] or "/"
        environ["SCRIPT_NAME"] = mount
    return app(environ, start_response)
