"""Hybrid RAG engine: SQLite FTS5 + NumPy vector similarity + SENA pedagogical prompts."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.llm_client import LLMUnavailableError, llm_client
from app.models import Document, DocumentChunk, GeneratedArtifact, QueryCitation, QueryLog
from app.pdf_processor import parse_pdf_bytes
from app.schemas import (
    CitationOut,
    DocumentOut,
    DocumentUploadResponse,
    RagExecuteRequest,
    RagExecuteResponse,
    RouteIntentResponse,
    SuggestedAction,
)

SPANISH_STOPWORDS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al",
    "a", "en", "con", "por", "para", "sin", "sobre", "entre", "hacia", "desde",
    "y", "o", "u", "e", "que", "cual", "cuales", "como", "cuando", "donde",
    "se", "su", "sus", "mi", "mis", "tu", "tus", "es", "son", "ser", "esta",
    "estan", "este", "esta", "estos", "estas", "ese", "esa", "esos", "esas",
    "necesito", "quiero", "dame", "genera", "generar", "crear", "hacer", "ayuda",
    "porfa", "favor", "puedes", "puede", "sobre", "acerca", "me", "nos", "le",
}


@dataclass
class RetrievedChunk:
    chunk: DocumentChunk
    document: Document
    score: float


def _build_fts5_query(user_prompt: str) -> str:
    """Build a safe, Spanish-friendly FTS5 MATCH expression."""
    tokens = re.findall(r"[0-9A-Za-zÁÉÍÓÚáéíóúÑñÜü\-]{2,}", user_prompt)
    cleaned: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        low = tok.lower()
        if low in SPANISH_STOPWORDS and not any(ch.isdigit() for ch in low):
            continue
        if low not in seen:
            seen.add(low)
            # Quote tokens containing hyphens (e.g. GFPI-F-135) for FTS5 safety
            if "-" in tok:
                cleaned.append(f'"{tok}"')
            else:
                cleaned.append(f"{tok}*")
    if not cleaned:
        fallback = re.findall(r"[0-9A-Za-zÁÉÍÓÚáéíóúÑñÜü]{2,}", user_prompt)
        cleaned = [f"{t}*" for t in fallback[:6]]
    return " OR ".join(cleaned[:14])


def ingest_pdf_bytes(
    db: Session,
    pdf_bytes: bytes,
    filename: str,
    doc_type: str | None = None,
    program_code: str | None = None,
    version_label: str | None = None,
) -> DocumentUploadResponse:
    """Parse, deduplicate, index into SQLite + FTS5, and embed chunks if Gemini is configured."""
    parsed = parse_pdf_bytes(
        pdf_bytes=pdf_bytes,
        filename=filename,
        doc_type=doc_type,
        program_code=program_code,
        version_label=version_label,
    )

    existing = db.scalar(select(Document).where(Document.sha256_hash == parsed.sha256_hash))
    if existing is not None:
        chunks_count = db.scalar(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == existing.id)
        ) or 0
        doc_out = DocumentOut.model_validate(existing).model_copy(
            update={"chunks_count": int(chunks_count)}
        )
        return DocumentUploadResponse(
            document=doc_out,
            duplicate=True,
            embedded_chunks=0,
            message=f"El documento '{existing.filename}' ya estaba indexado (SHA-256 idéntico).",
        )

    if not parsed.chunks:
        raise ValueError(
            "No se pudo extraer texto del PDF. Verifica que no sea un PDF escaneado como imagen sin OCR."
        )

    doc_row = Document(
        filename=parsed.filename,
        doc_type=parsed.doc_type,
        program_code=parsed.program_code,
        version_label=parsed.version_label,
        page_count=parsed.page_count,
        sha256_hash=parsed.sha256_hash,
        status="INDEXED",
    )
    db.add(doc_row)
    db.flush()

    embeddings = llm_client.embed_texts([c.content for c in parsed.chunks])
    embedded_count = 0
    emb_model = settings.gemini_embedding_model if embeddings is not None else None

    for idx, ch in enumerate(parsed.chunks):
        blob = None
        if embeddings is not None:
            blob = embeddings[idx].astype(np.float32).tobytes()
            embedded_count += 1
        db.add(
            DocumentChunk(
                document_id=doc_row.id,
                vector_id=f"doc{doc_row.id}_p{ch.page_number}_{uuid.uuid4().hex[:8]}",
                page_number=ch.page_number,
                section_type=ch.section_type,
                section_title=ch.section_title,
                content=ch.content,
                token_count=ch.token_count,
                embedding_blob=blob,
                embedding_model=emb_model if blob is not None else None,
            )
        )

    db.commit()
    db.refresh(doc_row)

    doc_out = DocumentOut.model_validate(doc_row).model_copy(
        update={"chunks_count": len(parsed.chunks)}
    )
    mode_msg = (
        f"con {embedded_count} embeddings vectoriales + índice FTS5."
        if embedded_count > 0
        else "en índice local FTS5 (sin embeddings aún; añade tu API Key de Gemini para búsqueda semántica)."
    )
    return DocumentUploadResponse(
        document=doc_out,
        duplicate=False,
        embedded_chunks=embedded_count,
        message=f"Documento indexado ({len(parsed.chunks)} fragmentos, {parsed.page_count} páginas) {mode_msg}",
    )


def backfill_missing_embeddings(db: Session) -> int:
    """Compute Gemini embeddings for chunks that were indexed while offline."""
    if not settings.has_gemini_key:
        return 0
    rows = db.scalars(
        select(DocumentChunk).where(DocumentChunk.embedding_blob.is_(None))
    ).all()
    if not rows:
        return 0
    embeddings = llm_client.embed_texts([r.content for r in rows])
    if embeddings is None:
        return 0
    for row, vec in zip(rows, embeddings):
        row.embedding_blob = vec.astype(np.float32).tobytes()
        row.embedding_model = settings.gemini_embedding_model
    db.commit()
    return len(rows)


def retrieve_chunks(
    db: Session,
    query_text: str,
    top_k: int = 6,
    document_id: int | None = None,
    expand_curricular_window: bool = True,
) -> list[RetrievedChunk]:
    """Hybrid retrieval combining SQLite FTS5 (BM25), NumPy cosine similarity (RRF),
    and SENA curricular window expansion (Competency -> RAP -> Conocimientos -> Criterios)."""
    rrf_scores: dict[int, float] = {}
    rrf_k = 60.0

    # 1. Lexical retrieval via SQLite FTS5
    fts_expr = _build_fts5_query(query_text)
    query_terms = [
        t.lower()
        for t in re.findall(r"[0-9A-Za-zÁÉÍÓÚáéíóúÑñÜü]{3,}", query_text)
        if t.lower() not in SPANISH_STOPWORDS
    ]
    if fts_expr:
        sql = """
            SELECT dc.id AS chunk_id, dc.content AS content, bm25(document_chunks_fts) AS bm25_score
            FROM document_chunks_fts
            JOIN document_chunks dc ON dc.id = document_chunks_fts.rowid
            WHERE document_chunks_fts MATCH :q
        """
        params: dict[str, Any] = {"q": fts_expr, "lim": max(top_k * 4, 24)}
        if document_id is not None:
            sql += " AND dc.document_id = :doc_id"
            params["doc_id"] = document_id
        sql += " ORDER BY bm25_score ASC LIMIT :lim"

        try:
            fts_rows = db.execute(text(sql), params).fetchall()
            min_term_hits = 2 if len(set(query_terms)) >= 3 else 1
            rank = 0
            for row in fts_rows:
                low_content = (row.content or "").lower()
                hits = sum(1 for term in set(query_terms) if term[:5] in low_content)
                if hits < min_term_hits:
                    continue
                rank += 1
                cid = int(row.chunk_id)
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
        except Exception:  # noqa: BLE001
            pass

    # 2. Vector retrieval via NumPy cosine similarity (when Gemini embeddings exist)
    q_vecs = llm_client.embed_texts([query_text]) if settings.has_gemini_key else None
    if q_vecs is not None:
        q_vec = q_vecs[0]
        stmt = select(DocumentChunk.id, DocumentChunk.embedding_blob).where(
            DocumentChunk.embedding_blob.is_not(None)
        )
        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)
        vec_rows = db.execute(stmt).fetchall()
        scored_vecs: list[tuple[int, float]] = []
        for cid, blob in vec_rows:
            arr = np.frombuffer(blob, dtype=np.float32)
            if arr.shape == q_vec.shape:
                sim = float(np.dot(arr, q_vec))
                if sim >= 0.35:
                    scored_vecs.append((int(cid), sim))
        scored_vecs.sort(key=lambda item: item[1], reverse=True)
        for rank, (cid, _sim) in enumerate(scored_vecs[: max(top_k * 3, 18)], start=1):
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.15 / (rrf_k + rank))

    if not rrf_scores:
        return []

    ranked_ids = [
        cid for cid, _ in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
    ]
    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.id.in_(ranked_ids))
    ).all()
    by_id = {ch.id: (ch, doc) for ch, doc in rows}

    max_score = max(rrf_scores[cid] for cid in ranked_ids) or 1.0
    results: list[RetrievedChunk] = []
    seen_ids: set[int] = set()
    for cid in ranked_ids:
        if cid in by_id:
            ch, doc = by_id[cid]
            norm_score = round(min(1.0, rrf_scores[cid] / max_score), 4)
            results.append(RetrievedChunk(chunk=ch, document=doc, score=norm_score))
            seen_ids.add(cid)

    # 3. SENA Curricular Window Expansion:
    # In SENA Diseños Curriculares, a Competency starts on page P, its RAPs are on P..P+1,
    # and its Conocimientos + Criterios de Evaluación span P..P+2. Pull adjacent sibling chunks
    # around the top anchor so the LLM receives the complete Competency + RAP + Criteria block.
    if expand_curricular_window and results:
        anchor = results[0]
        anchor_doc = anchor.document
        anchor_chunk = anchor.chunk
        if anchor_doc.doc_type in {"PROGRAM", "PROJECT", "GUIDELINE"}:
            neighbor_rows = db.scalars(
                select(DocumentChunk)
                .where(
                    DocumentChunk.document_id == anchor_doc.id,
                    DocumentChunk.id >= anchor_chunk.id,
                    DocumentChunk.id <= anchor_chunk.id + 18,
                    DocumentChunk.page_number >= anchor_chunk.page_number,
                    DocumentChunk.page_number <= anchor_chunk.page_number + 3,
                )
                .order_by(DocumentChunk.id.asc())
            ).all()

            seen_criteria = False
            added = 0
            for nch in neighbor_rows:
                if nch.id in seen_ids:
                    if nch.section_type == "CRITERIA" and nch.id > anchor_chunk.id:
                        seen_criteria = True
                    continue
                # Stop once we cross into the next Competency after having collected Criteria
                if seen_criteria and nch.section_type == "COMPETENCY":
                    break
                if nch.section_type in {"COMPETENCY", "RAP", "CRITERIA", "GUIDELINE", "PROJECT"}:
                    if nch.section_type == "CRITERIA":
                        seen_criteria = True
                    results.append(
                        RetrievedChunk(chunk=nch, document=anchor_doc, score=0.72)
                    )
                    seen_ids.add(nch.id)
                    added += 1
                    if added >= 14:
                        break

    return results


def _build_action_cards(primary_intent: str) -> list[SuggestedAction]:
    """Return ordered GOV.CO-style action cards covering the full 4-stage curricular workflow."""
    cards: dict[str, SuggestedAction] = {
        "DRAFT_PROJECT_FORMATIVO": SuggestedAction(
            action_id="DRAFT_PROJECT_FORMATIVO",
            label="Formular Proyecto Formativo 2026 (.xlsx)",
            description="Genera las 8 secciones del Proyecto Formativo con fases, actividades, competencias, RAPs y presupuesto en Excel.",
            requires_llm=True,
        ),
        "BUILD_RAP_MATRIX": SuggestedAction(
            action_id="BUILD_RAP_MATRIX",
            label="Planeación Pedagógica GFPI-F-134 V04 (.xlsx)",
            description="Construye la matriz oficial de 16 columnas (Saberes de Saber, Proceso, Criterios, Horas Directas/Indep., Evidencias) en Excel.",
            requires_llm=True,
        ),
        "DRAFT_GFPI_F135": SuggestedAction(
            action_id="DRAFT_GFPI_F135",
            label="Guía de Aprendizaje GFPI-F-135 V04 (.docx)",
            description="Redacta las 8 secciones oficiales de la guía (3.1 a 3.4, tabla de evaluación, glosario y bibliografía) lista en Word.",
            requires_llm=True,
        ),
        "BUILD_CHECKLIST": SuggestedAction(
            action_id="BUILD_CHECKLIST",
            label="Rúbrica / Lista de Chequeo (.docx)",
            description="Diseña el instrumento de evaluación directamente desde los Criterios de Evaluación literales del RAP en Word.",
            requires_llm=True,
        ),
        "CONSULT_CRITERIA": SuggestedAction(
            action_id="CONSULT_CRITERIA",
            label="Consultar RAP, Saberes y Criterios exactos",
            description="Extrae Conocimientos de Proceso, Conocimientos del Saber y Criterios de Evaluación literales con página exacta.",
            requires_llm=True,
        ),
        "LOCAL_SEARCH": SuggestedAction(
            action_id="LOCAL_SEARCH",
            label="Buscar citas directas en PDFs (100 % local)",
            description="Muestra los fragmentos exactos del PDF al instante con SQLite FTS5 sin consumir cuota API.",
            requires_llm=False,
        ),
    }

    order_map = {
        "PROJECT_FORMATIVO": [
            "DRAFT_PROJECT_FORMATIVO",
            "BUILD_RAP_MATRIX",
            "DRAFT_GFPI_F135",
            "CONSULT_CRITERIA",
        ],
        "MATRIX_RAP": [
            "BUILD_RAP_MATRIX",
            "DRAFT_GFPI_F135",
            "DRAFT_PROJECT_FORMATIVO",
            "CONSULT_CRITERIA",
        ],
        "DRAFT_ACTIVITY": [
            "DRAFT_GFPI_F135",
            "BUILD_RAP_MATRIX",
            "BUILD_CHECKLIST",
            "CONSULT_CRITERIA",
        ],
        "CHECKLIST": [
            "BUILD_CHECKLIST",
            "CONSULT_CRITERIA",
            "DRAFT_GFPI_F135",
            "BUILD_RAP_MATRIX",
        ],
        "SEARCH": [
            "CONSULT_CRITERIA",
            "DRAFT_GFPI_F135",
            "BUILD_RAP_MATRIX",
            "LOCAL_SEARCH",
        ],
    }
    return [cards[k] for k in order_map.get(primary_intent, order_map["SEARCH"])]


def route_intent(db: Session, user_prompt: str) -> RouteIntentResponse:
    """Classify the instructor's request into the 4-stage curricular workflow."""
    low = user_prompt.lower()

    if any(k in low for k in ("proyecto formativo", "formular proyecto", "presupuesto del proyecto")):
        intent = "PROJECT_FORMATIVO"
        summary = "Detecté que deseas formular el Proyecto Formativo (8 secciones + Fases/RAPs exportable a Excel .xlsx)."
    elif any(k in low for k in ("lista de chequeo", "checklist", "rúbrica", "rubrica", "instrumento de evalua")):
        intent = "CHECKLIST"
        summary = "Detecté que necesitas una rúbrica o lista de chequeo trazada a los Criterios de Evaluación literales."
    elif any(k in low for k in ("matriz", "planeación pedagógica", "planeacion pedagogica", "gfpi-f-134", "f-134", "f-018")):
        intent = "MATRIX_RAP"
        summary = "Detecté que deseas construir la Planeación Pedagógica GFPI-F-134 V04 (16 columnas exportable a Excel .xlsx)."
    elif any(k in low for k in ("guía", "guia", "actividad de aprendizaje", "gfpi-f-135", "f-135", "reflexión inicial", "apropiación", "transferencia")):
        intent = "DRAFT_ACTIVITY"
        summary = "Detecté que deseas redactar una Guía de Aprendizaje GFPI-F-135 V04 completa (exportable a Word .docx)."
    else:
        intent = "SEARCH"
        summary = "Detecté una consulta curricular. Elige qué entregable oficial deseas generar o consultar."

    qlog = QueryLog(
        user_prompt=user_prompt,
        detected_intent=intent,
        llm_provider="local_router",
        llm_model="sena_heuristic_v1",
        latency_ms=1,
    )
    db.add(qlog)
    db.commit()
    db.refresh(qlog)

    return RouteIntentResponse(
        query_id=qlog.id,
        detected_intent=intent,  # type: ignore[arg-type]
        summary=summary,
        suggested_actions=_build_action_cards(intent),
        provider_used="local_router",
    )


def _format_context_block(retrieved: list[RetrievedChunk]) -> str:
    blocks: list[str] = []
    for i, item in enumerate(retrieved, start=1):
        blocks.append(
            f"--- FRAGMENTO #{i} | DOC: {item.document.filename} | "
            f"PROGRAMA: {item.document.program_code or 'N/A'} | "
            f"PÁGINA: {item.chunk.page_number} | "
            f"SECCIÓN: {item.chunk.section_type} ({item.chunk.section_title or 'General'}) ---\n"
            f"{item.chunk.content}"
        )
    return "\n\n".join(blocks)


def _build_system_and_user_prompts(
    action_id: str,
    user_prompt: str,
    context_block: str,
    project_name: str | None,
    project_phase: str | None,
    project_activity: str | None,
    instructor_name: str | None,
    competency_name: str | None = None,
    rap_text: str | None = None,
) -> tuple[str, str, str]:
    """Return (system_prompt, user_message, artifact_type)."""
    common_rules = (
        "Eres GEMA, un instructor pedagogo experto con 30 años de experiencia en Formación Profesional Integral (FPI) "
        "(normativa GFPI-G-012 V3, GFPI-G-046, Proyecto Formativo 2026, GFPI-F-134 V04 y GFPI-F-135 V04).\n"
        "REGLAS ESTRICTAS DE AUDITORÍA CURRICULAR Y DISEÑO PEDAGÓGICO:\n"
        "1. DATOS NORMATIVOS LITERALES: La Competencia, el Código y Denominación del Programa, los Resultados de "
        "Aprendizaje (RAP), los Conocimientos de Proceso (4.6.1), los Conocimientos del Saber (4.6.2) y los Criterios "
        "de Evaluación (4.7) DEBEN extraerse TEXTUALMENTE de los FRAGMENTOS proporcionados, adjuntando su cita "
        "[Doc: <nombre>, Pág. <número>]. Nunca inventes RAPs ni Criterios de Evaluación.\n"
        "2. MANEJO DE DISEÑOS ANTIGUOS O TRANSVERSALES SIN ETIQUETA RAP: En muchos diseños curriculares antiguos o "
        "competencias transversales, las secciones 4.6.1 (Conocimientos de Proceso), 4.6.2 (Conocimientos del Saber) "
        "y 4.7 (Criterios de Evaluación) NO traen marcado explícitamente 'RAP 1' o 'RAP 2'. Cuando el instructor "
        "seleccione un RAP específico y las secciones vengan en bloque general, DEBES identificar y extraer "
        "textualmente los conocimientos de proceso, conocimientos del saber (temática) y criterios de evaluación que "
        "corresponden semánticamente a ese RAP.\n"
        "3. CALIDAD PEDAGÓGICA REAL DE AULA: Diseña actividades concretas, motivadoras y listas para ejecutar en "
        "ambiente de formación, cumpliendo estrictamente el formato solicitado.\n"
        "4. CUÁNDO ABSTENERSE: Devuelve `\"abstained\": true` ÚNICAMENTE si la competencia, programa o temática "
        "solicitada NO tiene relación con ninguno de los fragmentos recuperados. Si sí aparecen, genera el borrador "
        "completo con `\"abstained\": false`.\n"
        "5. Responde SIEMPRE en español profesional y claro, devolviendo exclusivamente un objeto JSON válido."
    )

    project_ctx = ""
    if any([project_name, project_phase, project_activity, instructor_name, competency_name, rap_text]):
        project_ctx = (
            "\nCONTEXTO CURRICULAR Y DEL PROYECTO INDICADO POR EL INSTRUCTOR:\n"
            f"- Competencia seleccionada: {competency_name or 'Detectar de la solicitud y los fragmentos'}\n"
            f"- Resultado de Aprendizaje (RAP) seleccionado: {rap_text or 'Detectar de la solicitud y los fragmentos'}\n"
            f"- Nombre del Proyecto Formativo: {project_name or 'Proponer acorde al programa'}\n"
            f"- Fase del proyecto: {project_phase or 'Análisis / Planeación / Ejecución / Evaluación según corresponda'}\n"
            f"- Actividad de proyecto: {project_activity or 'Proponer acorde al programa'}\n"
            f"- Nombre del Instructor (Autor): {instructor_name or ''}\n"
        )

    if action_id == "DRAFT_GFPI_F135":
        schema_hint = (
            "Devuelve JSON estricto con la estructura oficial GFPI-F-135 V04:\n"
            '{\n'
            '  "abstained": false,\n'
            '  "formato": "GFPI-F-135 V04",\n'
            '  "title": "Guía de Aprendizaje: ...",\n'
            '  "identificacion": {\n'
            '    "programa": "...",\n'
            '    "codigo_programa": "...",\n'
            '    "nombre_proyecto": "...",\n'
            '    "fase_proyecto": "...",\n'
            '    "actividad_proyecto": "...",\n'
            '    "competencia": "...",\n'
            '    "raps_literales": ["RAP ... [Doc: ..., Pág. ...]"],\n'
            '    "duracion_horas": "XX horas"\n'
            '  },\n'
            '  "presentacion": "Texto motivador de 5 a 9 renglones dirigido al aprendiz...",\n'
            '  "descripcion_actividades": "Párrafo introductorio motivador que presenta los retos de la guía...",\n'
            '  "reflexion_inicial": {\n'
            '    "codigo": "3.1.1",\n'
            '    "titulo": "Verbo en infinitivo + Objeto + Condición...",\n'
            '    "descripcion": "Descripción rica y concreta de la situación problémica o dinámica lúdica + pregunta reflexiva...",\n'
            '    "ambiente_requerido": "Ambiente especializado / convencional...",\n'
            '    "estrategias_didacticas": "Foro de discusión / Estudio de caso / Dinámica...",\n'
            '    "materiales_formacion": "Computadores, televisor, marcadores...",\n'
            '    "material_apoyo": "Recurso o lectura sugerida...",\n'
            '    "duracion_horas": "X horas"\n'
            '  },\n'
            '  "contextualizacion": {\n'
            '    "codigo": "3.2.1",\n'
            '    "titulo": "Verbo en infinitivo + Objeto + Condición...",\n'
            '    "descripcion": "Actividad de diagnóstico de saberes previos consecuente con 3.1...",\n'
            '    "ambiente_requerido": "...",\n'
            '    "estrategias_didacticas": "Lluvia de ideas / Clase guiada / Socialización...",\n'
            '    "materiales_formacion": "...",\n'
            '    "material_apoyo": "...",\n'
            '    "duracion_horas": "X horas"\n'
            '  },\n'
            '  "apropiacion": [\n'
            '    {\n'
            '      "codigo": "3.3.1",\n'
            '      "nombre_evidencia": "EVIDENCIA 1: ...",\n'
            '      "dominio": "Cognitivo | Procedimental | Valorativo-Actitudinal",\n'
            '      "titulo": "Verbo en infinitivo + Objeto + Condición...",\n'
            '      "descripcion": "Consigna detallada paso a paso para el aprendiz...",\n'
            '      "entregable": "Descripción exacta del archivo/producto a entregar en el portafolio...",\n'
            '      "criterio_evaluacion_literal": "Texto literal del PDF [Doc: ..., Pág. ...]",\n'
            '      "ambiente_requerido": "...",\n'
            '      "estrategias_didacticas": "...",\n'
            '      "materiales_formacion": "...",\n'
            '      "material_apoyo": "...",\n'
            '      "evidencias_aprendizaje": "EVIDENCIA DE CONOCIMIENTO/DESEMPEÑO: ...",\n'
            '      "instrumentos_evaluacion": "Cuestionario / Lista de chequeo / Rúbrica",\n'
            '      "duracion_horas": "X horas",\n'
            '      "cita": "[Doc: ..., Pág. ...]"\n'
            '    }\n'
            '  ],\n'
            '  "transferencia": [\n'
            '    {\n'
            '      "codigo": "3.4.1",\n'
            '      "nombre_evidencia": "EVIDENCIA FINAL: ...",\n'
            '      "titulo": "Verbo en infinitivo + Objeto + Condición aplicada al proyecto formativo...",\n'
            '      "descripcion": "Instrucción concreta para transferir lo aprendido al proyecto formativo...",\n'
            '      "entregable": "Entregable concreto del proyecto formativo...",\n'
            '      "criterio_evaluacion_literal": "Texto literal del PDF [Doc: ..., Pág. ...]",\n'
            '      "ambiente_requerido": "...",\n'
            '      "estrategias_didacticas": "Aprendizaje Basado en Proyectos (ABP)",\n'
            '      "materiales_formacion": "...",\n'
            '      "material_apoyo": "...",\n'
            '      "evidencias_aprendizaje": "EVIDENCIA DE PRODUCTO: ...",\n'
            '      "instrumentos_evaluacion": "Lista de chequeo / Rúbrica",\n'
            '      "duracion_horas": "X horas",\n'
            '      "cita": "[Doc: ..., Pág. ...]"\n'
            '    }\n'
            '  ],\n'
            '  "evaluacion": [\n'
            '    {\n'
            '      "fase_proyecto": "...",\n'
            '      "actividad_proyecto": "...",\n'
            '      "actividad_aprendizaje": "...",\n'
            '      "tipo_evidencia": "EVIDENCIA DE CONOCIMIENTO | EVIDENCIA DE DESEMPEÑO | EVIDENCIA DE PRODUCTO",\n'
            '      "evidencia": "Nombre exacto de la evidencia",\n'
            '      "forma_entrega": "Digital (LMS)",\n'
            '      "criterio_evaluacion_literal": "Criterio textual del PDF [Doc: ..., Pág. ...]",\n'
            '      "tecnica_instrumento": "Técnica: ... / Instrumento: ...",\n'
            '      "cita": "[Doc: ..., Pág. ...]"\n'
            '    }\n'
            '  ],\n'
            '  "glosario": [\n'
            '    {"termino": "...", "definicion": "..."}\n'
            '  ],\n'
            '  "referentes_bibliograficos": ["Referencia en formato APA..."],\n'
            '  "control_documento": {\n'
            '    "nombre": "...",\n'
            '    "cargo": "Instructor",\n'
            '    "dependencia": "Formación Profesional Integral",\n'
            '    "fecha": "2026"\n'
            '  },\n'
            '  "resumen_markdown": "Resumen ejecutivo de la guía generada."\n'
            '}'
        )
        artifact_type = "GFPI_F135_ACTIVITY"
    elif action_id == "DRAFT_PROJECT_FORMATIVO":
        schema_hint = (
            "Devuelve JSON estricto con las 8 secciones del Formato Proyecto Formativo 2026:\n"
            '{\n'
            '  "abstained": false,\n'
            '  "formato": "PROYECTO FORMATIVO 2026",\n'
            '  "title": "Proyecto Formativo: ...",\n'
            '  "informacion_basica": {\n'
            '    "nombre_proyecto": "...", "regional": "...", "centro_formacion": "...",\n'
            '    "tiempo_meses": 9, "palabras_clave": "...",\n'
            '    "planteamiento_problema": "...", "justificacion": "...",\n'
            '    "objetivo_general": "...", "objetivos_especificos": ["...", "..."]\n'
            '  },\n'
            '  "alcance": {\n'
            '    "beneficiarios": "...", "impacto_social": "...", "impacto_economico": "...",\n'
            '    "impacto_ambiental": "...", "impacto_tecnologico": "...",\n'
            '    "riesgos": ["Riesgo / Alternativa..."],\n'
            '    "productos_por_fase": ["Fase Análisis: ...", "Fase Planeación: ...", "Fase Ejecución: ...", "Fase Evaluación: ..."]\n'
            '  },\n'
            '  "innovacion": {"ambiente_requerido": "...", "num_instructores": 4, "num_aprendices": 30},\n'
            '  "programa_formacion": {"codigo": "...", "version": "...", "nombre": "..."},\n'
            '  "fases_proyecto": [\n'
            '    {"fase": "ANÁLISIS|PLANEACIÓN|EJECUCIÓN|EVALUACIÓN", "actividad_proyecto": "...",\n'
            '     "duracion_horas": "XX horas", "modalidad": "PRESENCIAL", "competencia": "...",\n'
            '     "rap_literal": "...", "recursos": "...", "cita": "[Doc: ..., Pág. ...]"}\n'
            '  ],\n'
            '  "presupuesto": [\n'
            '    {"tipo_recurso": "MATERIALES DEVOLUTIVOS|CONSUMIBLES", "rubro": "INSUMOS PARA EXPLOTACIÓN DE CENTROS",\n'
            '     "descripcion": "...", "cantidad": 30, "valor_unitario": 0}\n'
            '  ],\n'
            '  "resumen_markdown": "..."\n'
            '}'
        )
        artifact_type = "PROJECT_FORMATIVO"
    elif action_id == "BUILD_RAP_MATRIX":
        schema_hint = (
            "Devuelve JSON estricto con las 16 columnas oficiales de Planeación Pedagógica GFPI-F-134 V04:\n"
            '{\n'
            '  "abstained": false,\n'
            '  "formato": "GFPI-F-134 V04",\n'
            '  "title": "Planeación Pedagógica GFPI-F-134: ...",\n'
            '  "encabezado": {\n'
            '    "programa": "...", "codigo_programa": "...", "modalidad": "PRESENCIAL",\n'
            '    "nombre_proyecto": "...", "codigo_proyecto": "", "instructor": "..."\n'
            '  },\n'
            '  "filas": [\n'
            '    {\n'
            '      "fase": "ANÁLISIS|PLANEACIÓN|EJECUCIÓN|EVALUACIÓN",\n'
            '      "actividad_proyecto": "...",\n'
            '      "competencia": "...",\n'
            '      "rap_literal": "RAP textual del PDF [Doc: ..., Pág. ...]",\n'
            '      "saberes_saber": "Conocimientos del Saber (4.6.2) exactos del PDF correspondientes a este RAP",\n'
            '      "saberes_proceso": "Conocimientos de Proceso (4.6.1) exactos del PDF correspondientes a este RAP",\n'
            '      "criterio_evaluacion_literal": "Criterios de Evaluación (4.7) textuales del PDF [Doc: ..., Pág. ...]",\n'
            '      "actividad_aprendizaje": "1. Verbo en infinitivo + Objeto + Condición...\\n2. ...",\n'
            '      "horas_directas": 48,\n'
            '      "horas_independientes": 12,\n'
            '      "evidencia_descripcion": "EVIDENCIA DE CONOCIMIENTO: ...\\nEVIDENCIA DE DESEMPEÑO: ...\\nEVIDENCIA DE PRODUCTO: ...",\n'
            '      "estrategia_didactica": "Técnicas activas + Instrumentos (Cuestionario, Lista de chequeo, Rúbrica)",\n'
            '      "ambiente": "Ambiente especializado / Sala de sistemas",\n'
            '      "materiales": "Computadores, marcadores, televisor...",\n'
            '      "instructor_responsable": "...",\n'
            '      "observaciones": "Ninguna",\n'
            '      "cita": "[Doc: ..., Pág. ...]"\n'
            '    }\n'
            '  ],\n'
            '  "resumen_markdown": "..."\n'
            '}'
        )
        artifact_type = "GFPI_F134_MATRIX"
    elif action_id == "BUILD_CHECKLIST":
        schema_hint = (
            'Devuelve JSON con estas claves exactas:\n'
            '{"abstained": false, "title": "...", "programa": "...", "rap_literal": "...", '
            '"items": [{"numero": 1, "criterio_evaluacion_literal": "...", '
            '"indicador_verificable": "...", "tipo_evidencia": "Conocimiento|Desempeño|Producto", '
            '"cita": "[Doc: ..., Pág. ...]"}], "resumen_markdown": "..."}'
        )
        artifact_type = "CHECKLIST"
    else:
        schema_hint = (
            'Devuelve JSON con estas claves exactas:\n'
            '{"abstained": false, "title": "...", "respuesta_directa": "...", '
            '"hallazgos_clave": [{"tipo": "COMPETENCIA|RAP|CRITERIO|LINEAMIENTO", "texto_literal": "...", '
            '"cita": "[Doc: ..., Pág. ...]"}], "resumen_markdown": "..."}'
        )
        artifact_type = "CONSULTATION"

    user_msg = (
        f"SOLICITUD DEL INSTRUCTOR:\n{user_prompt}\n"
        f"{project_ctx}\n"
        f"FRAGMENTOS RECUPERADOS DE LOS PDFs:\n{context_block}\n\n"
        f"FORMATO DE SALIDA OBLIGATORIO:\n{schema_hint}"
    )
    return common_rules, user_msg, artifact_type


def execute_rag(db: Session, req: RagExecuteRequest) -> RagExecuteResponse:
    """Execute hybrid retrieval, generate cited pedagogical output, and persist audit trail."""
    t0 = time.perf_counter()

    qlog: QueryLog | None = None
    if req.query_id is not None:
        qlog = db.get(QueryLog, req.query_id)

    user_prompt = (req.user_prompt or (qlog.user_prompt if qlog else "")).strip()
    if not user_prompt:
        raise ValueError("Debes proporcionar 'user_prompt' o un 'query_id' válido.")

    if qlog is None:
        qlog = QueryLog(user_prompt=user_prompt, detected_intent="SEARCH")
        db.add(qlog)
        db.flush()

    qlog.selected_action = req.action_id

    search_query = " ".join(
        p for p in (req.competency_name, req.rap_text, user_prompt) if p
    ).strip()

    retrieved = retrieve_chunks(
        db=db,
        query_text=search_query,
        top_k=req.top_k,
        document_id=req.document_id,
    )

    citations_out: list[CitationOut] = []
    # Clear previous citations if re-running same query_id
    db.query(QueryCitation).filter(QueryCitation.query_id == qlog.id).delete()

    for rank, item in enumerate(retrieved, start=1):
        db.add(
            QueryCitation(
                query_id=qlog.id,
                chunk_id=item.chunk.id,
                rank_order=rank,
                similarity_score=item.score,
            )
        )
        citations_out.append(
            CitationOut(
                chunk_id=item.chunk.id,
                document_id=item.document.id,
                filename=item.document.filename,
                program_code=item.document.program_code,
                page_number=item.chunk.page_number,
                section_type=item.chunk.section_type,
                section_title=item.chunk.section_title,
                excerpt=item.chunk.content[:420],
                similarity_score=item.score,
                rank_order=rank,
            )
        )

    # Abstention when no PDF evidence exists
    if not retrieved:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        qlog.llm_provider = "local_abstention"
        qlog.llm_model = "none"
        qlog.latency_ms = latency_ms
        db.commit()
        msg = (
            "No se encontró evidencia suficiente en los PDFs indexados para responder esta consulta. "
            "Sube el Diseño Curricular o lineamiento GFPI correspondiente e inténtalo de nuevo."
        )
        return RagExecuteResponse(
            query_id=qlog.id,
            artifact_id=None,
            action_id=req.action_id,
            title="Sin evidencia suficiente en los PDFs cargados",
            answer_markdown=msg,
            structured_payload={"abstained": True, "reason": msg},
            citations=[],
            abstained=True,
            provider_used="local_abstention",
            model_used="none",
            latency_ms=latency_ms,
        )

    # Mode 1: 100% local FTS5 search (no LLM API needed)
    if req.action_id == "LOCAL_SEARCH" or not settings.has_any_llm_key:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        qlog.llm_provider = "local_fts5"
        qlog.llm_model = "sqlite_fts5"
        qlog.latency_ms = latency_ms

        lines = [
            f"### Resultados exactos encontrados en los PDFs ({len(citations_out)} fragmentos)\n"
        ]
        if not settings.has_any_llm_key and req.action_id != "LOCAL_SEARCH":
            lines.append(
                "> *Modo local activo (sin API Key de Gemini/Groq configurada). "
                "Configura tu API Key gratuita para generar borradores GFPI-F-135/F-134 completos.*\n"
            )
        for c in citations_out:
            lines.append(
                f"- **[Doc: {c.filename}, Pág. {c.page_number}]** *({c.section_type} — {c.section_title or 'General'})*\n"
                f"  {c.excerpt}\n"
            )
        answer_md = "\n".join(lines)
        payload = {
            "abstained": False,
            "mode": "local_fts5",
            "matches": [c.model_dump() for c in citations_out],
        }
        artifact = GeneratedArtifact(
            query_id=qlog.id,
            artifact_type="CONSULTATION",
            title=f"Búsqueda local: {user_prompt[:120]}",
            payload_json=json.dumps(payload, ensure_ascii=False),
        )
        db.add(artifact)
        db.commit()
        db.refresh(artifact)

        return RagExecuteResponse(
            query_id=qlog.id,
            artifact_id=artifact.id,
            action_id=req.action_id,
            title=artifact.title,
            answer_markdown=answer_md,
            structured_payload=payload,
            citations=citations_out,
            abstained=False,
            provider_used="local_fts5",
            model_used="sqlite_fts5",
            latency_ms=latency_ms,
        )

    # Mode 2: Full RAG generation with Gemini (primary) + Groq (fallback)
    context_block = _format_context_block(retrieved)
    sys_prompt, user_msg, artifact_type = _build_system_and_user_prompts(
        action_id=req.action_id,
        user_prompt=user_prompt,
        context_block=context_block,
        project_name=req.project_name,
        project_phase=req.project_phase,
        project_activity=req.project_activity,
        instructor_name=req.instructor_name,
        competency_name=req.competency_name,
        rap_text=req.rap_text,
    )

    try:
        payload, llm_res = llm_client.generate_json(
            system_prompt=sys_prompt,
            user_prompt=user_msg,
        )
    except LLMUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001
        # If JSON parsing failed, fall back to plain text generation once
        llm_res = llm_client.generate(
            system_prompt=sys_prompt,
            user_prompt=user_msg,
            json_mode=False,
        )
        payload = {
            "abstained": False,
            "title": f"Resultado GEMA ({req.action_id})",
            "resumen_markdown": llm_res.text,
            "parse_note": str(exc),
        }

    latency_ms = int((time.perf_counter() - t0) * 1000)
    qlog.llm_provider = llm_res.provider
    qlog.llm_model = llm_res.model
    qlog.latency_ms = latency_ms

    abstained = bool(payload.get("abstained", False))
    title = str(payload.get("title") or f"{artifact_type}: {user_prompt[:100]}")[:200]
    answer_md = str(
        payload.get("resumen_markdown")
        or payload.get("respuesta_directa")
        or json.dumps(payload, ensure_ascii=False, indent=2)
    )

    artifact = GeneratedArtifact(
        query_id=qlog.id,
        artifact_type=artifact_type,
        title=title,
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)

    return RagExecuteResponse(
        query_id=qlog.id,
        artifact_id=artifact.id,
        action_id=req.action_id,
        title=title,
        answer_markdown=answer_md,
        structured_payload=payload,
        citations=citations_out,
        abstained=abstained,
        provider_used=llm_res.provider,
        model_used=llm_res.model,
        latency_ms=latency_ms,
    )
