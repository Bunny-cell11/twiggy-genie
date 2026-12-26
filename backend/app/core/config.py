import os
from pathlib import Path
from dotenv import load_dotenv
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
# Load existing local secrets first.
load_dotenv(BACKEND_DIR / ".env")
# Load Neon variables from the project root.
# This lets Neon DATABASE_URL take precedence over local SQLite.
load_dotenv(PROJECT_ROOT / ".env.local", override=True)
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if os.getenv("VERCEL") == "1":
        raise RuntimeError("SECRET_KEY must be configured in production.")
    SECRET_KEY = "twiggy-genie-local-development-secret-change-before-deployment"
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
