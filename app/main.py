"""GEMA FastAPI single-process application serving REST API + GOV.CO-style UI."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import __version__
from app.config import DOCS_DIR, STATIC_DIR, ensure_directories, settings
from app.database import SessionLocal, get_db, init_db
from app.docx_exporter import generate_artifact_docx_bytes
from app.llm_client import LLMUnavailableError
from app.models import Document, DocumentChunk, GeneratedArtifact
from app.pdf_processor import extract_competencies_from_chunks
from app.rag_engine import (
    backfill_missing_embeddings,
    execute_rag,
    ingest_pdf_bytes,
    route_intent,
)
from app.xlsx_exporter import (
    generate_gfpi_f134_xlsx_bytes,
    generate_proyecto_formativo_xlsx_bytes,
)
from app.schemas import (
    ArtifactFeedbackRequest,
    ArtifactOut,
    DocumentOut,
    DocumentUploadResponse,
    HealthResponse,
    RagExecuteRequest,
    RagExecuteResponse,
    RouteIntentRequest,
    RouteIntentResponse,
    SetupKeyRequest,
    SetupKeyResponse,
)

logger = logging.getLogger("gema")


def _auto_index_bundled_docs() -> None:
    """Automatically index any public SENA PDFs placed inside data/docs/."""
    if not DOCS_DIR.exists():
        return
    pdf_files = sorted(DOCS_DIR.glob("*.pdf"))
    if not pdf_files:
        return
    db = SessionLocal()
    try:
        for pdf_path in pdf_files:
            try:
                ingest_pdf_bytes(db=db, pdf_bytes=pdf_path.read_bytes(), filename=pdf_path.name)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not auto-index %s: %s", pdf_path.name, exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    _auto_index_bundled_docs()
    yield


app = FastAPI(
    title="GEMA — Asistente Curricular RAG para Instructores SENA",
    version=__version__,
    description="Gestión, Estructura y Metodología de Aprendizaje (FPI SENA).",
    lifespan=lifespan,
)

ensure_directories()
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI index.html not found.")
    return FileResponse(str(index_path))


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon() -> FileResponse:
    ico_path = STATIC_DIR / "favicon.ico"
    if not ico_path.exists():
        raise HTTPException(status_code=404, detail="favicon.ico not found.")
    return FileResponse(str(ico_path), media_type="image/x-icon")


@app.get("/api/v1/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings.reload()
    docs_count = db.scalar(select(func.count(Document.id))) or 0
    chunks_count = db.scalar(select(func.count(DocumentChunk.id))) or 0
    embedded_count = (
        db.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.embedding_blob.is_not(None)
            )
        )
        or 0
    )
    return HealthResponse(
        status="ok",
        version=__version__,
        database_ready=True,
        documents_count=int(docs_count),
        chunks_count=int(chunks_count),
        embedded_chunks_count=int(embedded_count),
        has_gemini_key=settings.has_gemini_key,
        has_groq_key=settings.has_groq_key,
        llm_ready=settings.has_any_llm_key,
    )


@app.post("/api/v1/setup-key", response_model=SetupKeyResponse)
def setup_api_key(
    payload: SetupKeyRequest, db: Session = Depends(get_db)
) -> SetupKeyResponse:
    if payload.gemini_api_key is None and payload.groq_api_key is None:
        raise HTTPException(
            status_code=400,
            detail="Envía al menos 'gemini_api_key' o 'groq_api_key'.",
        )
    settings.save_keys(
        gemini_api_key=payload.gemini_api_key,
        groq_api_key=payload.groq_api_key,
    )
    embedded_now = 0
    if settings.has_gemini_key:
        embedded_now = backfill_missing_embeddings(db)

    extra = (
        f" Se generaron embeddings vectoriales para {embedded_now} fragmentos previos."
        if embedded_now > 0
        else ""
    )
    return SetupKeyResponse(
        saved=True,
        has_gemini_key=settings.has_gemini_key,
        has_groq_key=settings.has_groq_key,
        message=f"Claves guardadas localmente en .env (nunca se suben ni se guardan en SQLite).{extra}",
    )


@app.post("/api/v1/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str | None = Form(default=None),
    program_code: str | None = Form(default=None),
    version_label: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo se admiten archivos PDF (.pdf).")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="El archivo PDF está vacío.")
    if len(pdf_bytes) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El PDF supera el límite de 50 MB.")

    try:
        return ingest_pdf_bytes(
            db=db,
            pdf_bytes=pdf_bytes,
            filename=file.filename,
            doc_type=doc_type or None,
            program_code=program_code or None,
            version_label=version_label or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error procesando PDF: {exc}") from exc


@app.get("/api/v1/documents", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db)) -> list[DocumentOut]:
    rows = db.execute(
        select(Document, func.count(DocumentChunk.id))
        .outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id)
        .group_by(Document.id)
        .order_by(Document.created_at.desc())
    ).all()
    return [
        DocumentOut.model_validate(doc).model_copy(update={"chunks_count": int(cnt)})
        for doc, cnt in rows
    ]


@app.get("/api/v1/documents/{doc_id}/structure")
def get_document_structure(doc_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    """Extract Competencies and RAPs from an indexed Diseño Curricular PDF."""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    rows = db.execute(
        select(DocumentChunk.page_number, DocumentChunk.content)
        .where(DocumentChunk.document_id == doc_id)
        .order_by(DocumentChunk.id.asc())
    ).all()
    competencies = extract_competencies_from_chunks([(int(p), str(c)) for p, c in rows])
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "program_code": doc.program_code,
        "competencies": competencies,
    }


@app.delete("/api/v1/documents/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    filename = doc.filename
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": doc_id, "filename": filename}


@app.post("/api/v1/route-intent", response_model=RouteIntentResponse)
def api_route_intent(
    req: RouteIntentRequest, db: Session = Depends(get_db)
) -> RouteIntentResponse:
    return route_intent(db=db, user_prompt=req.user_prompt)


@app.post("/api/v1/rag/execute", response_model=RagExecuteResponse)
def api_rag_execute(
    req: RagExecuteRequest, db: Session = Depends(get_db)
) -> RagExecuteResponse:
    try:
        return execute_rag(db=db, req=req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error en motor RAG: {exc}") from exc


@app.get("/api/v1/artifacts", response_model=list[ArtifactOut])
def list_artifacts(limit: int = 30, db: Session = Depends(get_db)) -> list[ArtifactOut]:
    rows = db.scalars(
        select(GeneratedArtifact)
        .order_by(GeneratedArtifact.created_at.desc())
        .limit(min(max(limit, 1), 100))
    ).all()
    results: list[ArtifactOut] = []
    for art in rows:
        try:
            parsed_payload = json.loads(art.payload_json)
        except Exception:  # noqa: BLE001
            parsed_payload = {"raw": art.payload_json}
        results.append(
            ArtifactOut(
                id=art.id,
                query_id=art.query_id,
                artifact_type=art.artifact_type,
                title=art.title,
                payload=parsed_payload,
                instructor_rating=art.instructor_rating,
                instructor_notes=art.instructor_notes,
                created_at=art.created_at,
            )
        )
    return results


@app.patch("/api/v1/artifacts/{artifact_id}/feedback", response_model=ArtifactOut)
def update_artifact_feedback(
    artifact_id: int,
    req: ArtifactFeedbackRequest,
    db: Session = Depends(get_db),
) -> ArtifactOut:
    art = db.get(GeneratedArtifact, artifact_id)
    if art is None:
        raise HTTPException(status_code=404, detail="Borrador no encontrado.")
    if req.instructor_rating is not None:
        art.instructor_rating = req.instructor_rating
    if req.instructor_notes is not None:
        art.instructor_notes = req.instructor_notes.strip()
    db.commit()
    db.refresh(art)
    try:
        parsed_payload = json.loads(art.payload_json)
    except Exception:  # noqa: BLE001
        parsed_payload = {"raw": art.payload_json}
    return ArtifactOut(
        id=art.id,
        query_id=art.query_id,
        artifact_type=art.artifact_type,
        title=art.title,
        payload=parsed_payload,
        instructor_rating=art.instructor_rating,
        instructor_notes=art.instructor_notes,
        created_at=art.created_at,
    )


@app.get("/api/v1/artifacts/{artifact_id}/docx")
def download_artifact_docx(
    artifact_id: int, db: Session = Depends(get_db)
) -> Response:
    art = db.get(GeneratedArtifact, artifact_id)
    if art is None:
        raise HTTPException(status_code=404, detail="Borrador no encontrado.")
    try:
        parsed_payload = json.loads(art.payload_json)
    except Exception:  # noqa: BLE001
        parsed_payload = {"resumen_markdown": art.payload_json}

    docx_bytes = generate_artifact_docx_bytes(
        artifact_type=art.artifact_type,
        title=art.title,
        payload=parsed_payload,
    )
    safe_name = f"GEMA_{art.artifact_type}_{art.id}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@app.get("/api/v1/artifacts/{artifact_id}/xlsx")
def download_artifact_xlsx(
    artifact_id: int, db: Session = Depends(get_db)
) -> Response:
    art = db.get(GeneratedArtifact, artifact_id)
    if art is None:
        raise HTTPException(status_code=404, detail="Borrador no encontrado.")
    try:
        parsed_payload = json.loads(art.payload_json)
    except Exception:  # noqa: BLE001
        parsed_payload = {}

    if art.artifact_type == "PROJECT_FORMATIVO" or parsed_payload.get("fases_proyecto"):
        xlsx_bytes = generate_proyecto_formativo_xlsx_bytes(parsed_payload)
        safe_name = f"GEMA_Proyecto_Formativo_{art.id}.xlsx"
    else:
        xlsx_bytes = generate_gfpi_f134_xlsx_bytes(parsed_payload)
        safe_name = f"GEMA_GFPI_F134_V04_{art.id}.xlsx"

    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
