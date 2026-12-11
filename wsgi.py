"""PythonAnywhere WSGI entry point."""
import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

if not os.environ.get("SECRET_KEY", "").strip():
    raise RuntimeError("Set SECRET_KEY in the project .env before starting Polynova.")

from app import app as application
from seed import seed_catalog

application.config["DEBUG"] = False
with application.app_context():
    seed_catalog()
