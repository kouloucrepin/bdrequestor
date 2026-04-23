"""
api.py - API FastAPI pour l'agent SQL LangGraph.

Lancement local:
    uvicorn api:app --reload --port 8000

Endpoints:
    POST /ask
    GET  /health
    GET  /download
"""
import os
import sys
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

AGENT_DIR = os.path.join(os.path.dirname(__file__), "agent_sql")
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from agent import ask as agent_ask
from config import DB_PATH, EXCEL_DIR, UPLOAD_DIR


app = FastAPI(
    title="Agent SQL LangGraph",
    description="Interroge une base SQLite en langage naturel.",
    version="1.0.0",
)


class AskRequest(BaseModel):
    question: str
    db_path: Optional[str] = None
    verbose: Optional[bool] = False

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "question": "repartition des appels par prestataire",
                    "db_path": "/data/ma_base.sqlite3",
                    "verbose": False,
                },
                {
                    "question": "/sql liste des apprenants par region",
                    "verbose": False,
                },
            ]
        }
    }


class AskResponse(BaseModel):
    question: str
    commentaire: str
    sql_utilise: list[str]
    donnees: dict
    nb_resultats: int
    fichier: Optional[str]
    branche: str


ALLOWED_DB_SUFFIXES = {".db", ".sqlite", ".sqlite3"}


def _safe_export_path(filename_or_path: str) -> Path:
    export_dir = Path(EXCEL_DIR).resolve()
    filename = Path(filename_or_path).name
    candidate = (export_dir / filename).resolve()
    if candidate.parent != export_dir:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide.")
    return candidate


def _store_uploaded_db(db_file: UploadFile) -> Path:
    suffix = Path(db_file.filename or "").suffix.lower()
    if suffix not in ALLOWED_DB_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail="Le fichier doit etre une base SQLite (.db, .sqlite, .sqlite3).",
        )

    upload_dir = Path(UPLOAD_DIR).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / f"{uuid.uuid4().hex}{suffix}"

    try:
        with target.open("wb") as handle:
            while True:
                chunk = db_file.file.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
    except Exception as exc:
        if target.exists():
            target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Echec de l'upload de la base: {exc}") from exc

    return target


def _normalize_result(result: dict) -> dict:
    if result.get("fichier"):
        result["fichier"] = Path(result["fichier"]).name
    return result


def _run_agent(question: str, verbose: bool, db_path: str) -> dict:
    if not question.strip():
        raise HTTPException(status_code=400, detail="La question ne peut pas etre vide.")
    if not os.path.exists(db_path):
        raise HTTPException(
            status_code=404,
            detail="Base de donnees introuvable sur le serveur.",
        )

    try:
        result = agent_ask(
            question=question,
            verbose=verbose,
            db_path=db_path,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return _normalize_result(result)


@app.get("/health", tags=["Infra"])
def health():
    """Verifie que l'API est operationnelle."""
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse, tags=["Agent"])
def ask(payload: AskRequest):
    """
    Pose une question en langage naturel a l'agent SQL.

    - question: question libre. Prefixez /sql pour inclure le SQL.
    - db_path: chemin local optionnel vers la base SQLite sur le serveur.
    - verbose: affiche la trace complete dans les logs serveur si True.
    """
    resolved_db_path = payload.db_path or DB_PATH
    return _run_agent(payload.question, bool(payload.verbose), resolved_db_path)


@app.post("/ask-upload", response_model=AskResponse, tags=["Agent"])
def ask_upload(
    question: str = Form(...),
    db_file: UploadFile = File(...),
    verbose: bool = Form(False),
):
    """
    Pose une question en envoyant une base SQLite depuis le client.

    Ce endpoint est adapte aux appels distants quand la base n'est pas deja
    presente sur le serveur Hugging Face.
    """
    uploaded_path = _store_uploaded_db(db_file)
    try:
        return _run_agent(question, verbose, str(uploaded_path))
    finally:
        uploaded_path.unlink(missing_ok=True)
        db_file.file.close()


@app.get("/download", tags=["Agent"])
def download(filepath: str):
    """
    Telecharge un fichier Excel genere par l'agent.

    - filepath: nom du fichier retourne par /ask.
    """
    if not filepath:
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    safe_path = _safe_export_path(filepath)
    if not safe_path.exists():
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    if safe_path.suffix.lower() != ".xlsx":
        raise HTTPException(
            status_code=400,
            detail="Seuls les fichiers .xlsx sont telechargeables.",
        )

    return FileResponse(
        path=safe_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=safe_path.name,
    )
