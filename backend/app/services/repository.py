"""SQLAlchemy-backed repository (SQLite locally, PostgreSQL when configured)."""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text


_engines = {}


def _database_url() -> str:
    configured = os.getenv("DATABASE_URL")
    if configured:
        return configured
    path = Path(os.getenv("PROCUREIQ_DB_PATH", str(Path(__file__).resolve().parents[2] / "data" / "procureiq.sqlite3")))
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


def _engine():
    url = _database_url()
    if url not in _engines:
        options = {"pool_pre_ping": True}
        if url.startswith("sqlite:"):
            options["connect_args"] = {"check_same_thread": False, "timeout": 10}
        _engines[url] = create_engine(url, **options)
    return _engines[url]


@contextmanager
def _connection():
    with _engine().begin() as connection:
        yield connection


def init_db() -> None:
    statements = [
        """CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, quotation_json TEXT,
            evidence_json TEXT, financial_json TEXT, extraction_json TEXT
        )""",
        "CREATE TABLE IF NOT EXISTS comparisons (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, result_json TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS analyses (id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL, result_json TEXT NOT NULL)",
    ]
    with _connection() as db:
        for statement in statements:
            db.execute(text(statement))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value):
    return json.dumps(value, ensure_ascii=False) if value is not None else None


def save_document(filename: str, status: str, *, quotation=None, evidence=None, financial=None, extraction=None, document_id=None):
    document_id = document_id or str(uuid4())
    with _connection() as db:
        db.execute(text("""INSERT INTO documents
            (id, filename, status, created_at, quotation_json, evidence_json, financial_json, extraction_json)
            VALUES (:id, :filename, :status, :created_at, :quotation, :evidence, :financial, :extraction)"""), {
            "id": document_id, "filename": filename, "status": status, "created_at": _now(),
            "quotation": _json(quotation), "evidence": _json(evidence),
            "financial": _json(financial), "extraction": _json(extraction),
        })
    return document_id


def _quotation_field(raw, field):
    if not raw:
        return None
    try:
        value = json.loads(raw).get(field)
        return value.get("value") if value else None
    except (ValueError, AttributeError, TypeError):
        return None


def list_documents():
    with _connection() as db:
        rows = db.execute(text("SELECT id, filename, status, created_at, quotation_json FROM documents ORDER BY created_at DESC")).mappings().all()
    return [{
        "document_id": row["id"], "filename": row["filename"], "status": row["status"],
        "created_at": row["created_at"],
        "quotation_number": _quotation_field(row["quotation_json"], "quotation_number"),
        "vendor_name": _quotation_field(row["quotation_json"], "vendor_name"),
    } for row in rows]


def get_document(document_id: str):
    with _connection() as db:
        row = db.execute(text("SELECT * FROM documents WHERE id = :id"), {"id": document_id}).mappings().first()
    if row is None:
        return None
    return {
        "document_id": row["id"], "filename": row["filename"], "status": row["status"],
        "created_at": row["created_at"],
        "quotation": json.loads(row["quotation_json"]) if row["quotation_json"] else None,
        "evidence_validation": json.loads(row["evidence_json"]) if row["evidence_json"] else None,
        "financial_validation": json.loads(row["financial_json"]) if row["financial_json"] else None,
        "extraction": json.loads(row["extraction_json"]) if row["extraction_json"] else None,
    }


def delete_document(document_id: str) -> bool:
    with _connection() as db:
        result = db.execute(text("DELETE FROM documents WHERE id = :id"), {"id": document_id})
    return result.rowcount > 0


def save_result(table: str, result: dict, result_id: str | None = None):
    if table not in {"comparisons", "analyses"}:
        raise ValueError("Invalid repository table.")
    result_id = result_id or result.get("comparison_id") or result.get("analysis_id") or str(uuid4())
    with _connection() as db:
        if table == "comparisons":
            db.execute(text("INSERT INTO comparisons (id, created_at, result_json) VALUES (:id, :created, :result)"),
                       {"id": result_id, "created": _now(), "result": _json(result)})
        else:
            db.execute(text("INSERT INTO analyses (id, kind, created_at, result_json) VALUES (:id, :kind, :created, :result)"),
                       {"id": result_id, "kind": result.get("kind", "analysis"), "created": _now(), "result": _json(result)})
    return result_id


def get_result(table: str, result_id: str):
    if table not in {"comparisons", "analyses"}:
        raise ValueError("Invalid repository table.")
    with _connection() as db:
        row = db.execute(text(f"SELECT result_json FROM {table} WHERE id = :id"), {"id": result_id}).first()
    return json.loads(row[0]) if row else None


def list_results(table: str):
    if table not in {"comparisons", "analyses"}:
        raise ValueError("Invalid repository table.")
    with _connection() as db:
        rows = db.execute(text(f"SELECT id, created_at, result_json FROM {table} ORDER BY created_at DESC")).mappings().all()
    return [{"id": row["id"], "created_at": row["created_at"], **json.loads(row["result_json"])} for row in rows]
