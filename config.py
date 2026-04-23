"""
config.py - Constantes globales de l'agent SQL.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5-20251001"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "7860"))
EXCEL_DIR = os.getenv("EXCEL_DIR") or os.getenv("EXPORT_DIR", "exports")
DB_PATH = os.getenv("DB_PATH", "db.sqlite3")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")

Path(EXCEL_DIR).mkdir(parents=True, exist_ok=True)
Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
