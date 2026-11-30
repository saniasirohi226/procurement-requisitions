import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Add a real value to .env or the host's environment variables.")

# Neon gives "postgresql://..."; SQLAlchemy needs the driver named in the URL
SQLALCHEMY_DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY or SECRET_KEY == "change-me":
    raise RuntimeError("SECRET_KEY is not set. Add a real value to .env or the host's environment variables.")

# CORS origins configuration: comma-separated list of origins, defaulting to localhost:5173
raw_cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
CORS_ORIGINS = [
    origin.strip()
    for origin in raw_cors_origins.split(",")
    if origin.strip() and origin.strip() != "*"
]
if not CORS_ORIGINS:
    CORS_ORIGINS = ["http://localhost:5173"]

