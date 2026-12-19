"""SENA-aware PDF extraction and structured curricular chunking using PyMuPDF."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

import pymupdf


@dataclass
class ExtractedChunk:
    page_number: int
    section_type: str  # COMPETENCY | RAP | CRITERIA | GUIDELINE | PROJECT | GENERAL
    section_title: str
    content: str
    token_count: int


@dataclass
class ParsedDocument:
    filename: str
    sha256_hash: str
    page_count: int
    doc_type: str
    program_code: str | None
    version_label: str | None
    chunks: list[ExtractedChunk]


# Patterns matching standard SENA SOFIA Plus Diseños Curriculares & GFPI documents
SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "COMPETENCY",
        re.compile(
            r"(?i)^(?:\d+(?:\.\d+)*\.?\s*)?"
            r"(?:COMPETENCIA\s+A\s+DESARROLLAR|DENOMINACI[ÓO]N\s+DE\s+LA\s+COMPETENCIA|"
            r"4\.1\s+NORMA\s+DE\s+COMPETENCIA|4\.3\s+NOMBRE\s+DE\s+LA\s+COMPETENCIA|"
            r"C[ÓO]DIGO\s+DE\s+LA?\s+COMPETENCIA)\b.*"
        ),
    ),
    (
        "RAP",
        re.compile(
            r"(?i)^(?:\d+(?:\.\d+)*\.?\s*)?"
            r"(?:RESULTADOS?\s+DE\s+APRENDIZAJE(?:\s+A\s+ALCANZAR)?)\b.*"
        ),
    ),
    (
        "CRITERIA",
        re.compile(
            r"(?i)^(?:\d+(?:\.\d+)*\.?\s*)?"
            r"(?:CRITERIOS?\s+DE\s+EVALUACI[ÓO]N)\b.*"
        ),
    ),
    (
        "PROJECT",
        re.compile(
            r"(?i)^(?:\d+(?:\.\d+)*\.?\s*)?"
            r"(?:PROYECTO\s+FORMATIVO|ACTIVIDAD(?:ES)?\s+DE\s+PROYECTO|"
            r"FASE\s+DEL\s+PROYECTO)\b.*"
        ),
    ),
    (
        "GUIDELINE",
        re.compile(
            r"(?i)^(?:\d+(?:\.\d+)*\.?\s*)?"
            r"(?:CONOCIMIENTOS?\s+DE\s+(?:SABER|PROCESO|CONCEPTOS)|4\.6\s+CONOCIMIENTOS|"
            r"PERFIL\s+(?:DEL\s+INSTRUCTOR|DE\s+EGRESO|T[ÉE]CNICO)|"
            r"PLANEACI[ÓO]N\s+PEDAG[ÓO]GICA|GU[ÍI]A\s+DE\s+APRENDIZAJE|"
            r"REFLEXI[ÓO]N\s+INICIAL|CONTEXTUALIZACI[ÓO]N|"
            r"APROPIACI[ÓO]N\s+DEL\s+CONOCIMIENTO|TRANSFERENCIA\s+DEL\s+CONOCIMIENTO|"
            r"ACTIVIDADES?\s+DE\s+EVALUACI[ÓO]N|ETAPA\s+PRODUCTIVA|"
            r"AMBIENTES?\s+DE\s+APRENDIZAJE|ESTRATEGIAS?\s+METODOL[ÓO]GICAS?)\b.*"
        ),
    ),
]

NOISE_LINE_PATTERNS = [
    re.compile(r"(?i)^p[áa]gina\s+\d+\s+de\s+\d+$"),
    re.compile(r"(?i)^servicio\s+nacional\s+de\s+aprendizaje\s*-?\s*sena$"),
    re.compile(r"(?i)^sistema\s+integrado\s+de\s+gesti[óo]n.*$"),
    re.compile(r"(?i)^procedimiento\s+ejecuci[óo]n\s+de\s+la\s+formaci[óo]n.*$"),
    re.compile(r"(?i)^l[íi]nea\s+tecnol[óo]gica\s*:.*$"),
    re.compile(r"(?i)^red\s+tecnol[óo]gica\s*:.*$"),
    re.compile(r"(?i)^red\s+de\s+conocimiento\s*:.*$"),
    re.compile(r"^\d{2}/\d{2}/\d{2}\s+\d{2}:\d{2}$"),
    re.compile(r"^\d+\s*/\s*\d+$"),
]


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def estimate_tokens(text: str) -> int:
    # Fast Spanish approximation (~4 chars per token)
    return max(1, len(text) // 4)


def _clean_page_lines(raw_text: str) -> list[str]:
    cleaned: list[str] = []
    for line in raw_text.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if not s:
            continue
        if any(pat.match(s) for pat in NOISE_LINE_PATTERNS):
            continue
        cleaned.append(s)
    return cleaned


def _extract_page_text_ordered(page: pymupdf.Page) -> str:
    """Extract text respecting visual top-to-bottom, left-to-right block order."""
    blocks = page.get_text("blocks")
    if not blocks:
        return page.get_text("text") or ""
    # Sort blocks by rounded vertical band (12pt tolerance) then horizontal x0
    text_blocks = [b for b in blocks if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()]
    text_blocks.sort(key=lambda b: (round(b[1] / 12.0), b[0]))
    return "\n".join(b[4].strip() for b in text_blocks)


def _detect_metadata(
    filename: str,
    sample_text: str,
    doc_type_override: str | None = None,
    program_code_override: str | None = None,
    version_override: str | None = None,
) -> tuple[str, str | None, str | None]:
    upper_name = filename.upper()
    upper_sample = sample_text.upper()

    if doc_type_override:
        doc_type = doc_type_override.upper()
    elif "GFPI-G-" in upper_name or "GFPI-G-" in upper_sample or "GUÍA DE DESARROLLO CURRICULAR" in upper_sample or "GUIA DE DESARROLLO CURRICULAR" in upper_sample:
        doc_type = "GUIDELINE"
    elif any(tag in upper_name or tag in upper_sample for tag in ("GFPI-F-134", "GFPI-F-135", "GFPI-F-023", "GFPI-F-018")):
        doc_type = "FORMAT_TEMPLATE"
    elif "PROYECTO FORMATIVO" in upper_sample and "DISEÑO CURRICULAR" not in upper_sample:
        doc_type = "PROJECT"
    else:
        doc_type = "PROGRAM"

    program_code = program_code_override
    if not program_code:
        m = re.search(
            r"(?i)c[óo]digo\s+(?:del\s+)?programa\s*[:\-]?\s*([A-Z0-9\-]{4,15})",
            sample_text,
        )
        if m:
            program_code = m.group(1).strip()
        else:
            m_gfpi = re.search(r"(GFPI-[GF]-\d{3})", upper_name + " " + upper_sample)
            if m_gfpi:
                program_code = m_gfpi.group(1)

    version_label = version_override
    if not version_label:
        m_ver = re.search(r"(?i)versi[óo]n\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)", sample_text)
        if m_ver:
            version_label = f"V{m_ver.group(1)}"
        else:
            m_v = re.search(r"\b(V\d{1,3})\b", upper_name)
            if m_v:
                version_label = m_v.group(1)

    return doc_type, program_code, version_label


def _classify_heading(line: str) -> tuple[str, str] | None:
    if len(line) > 160:
        return None
    for sec_type, pat in SECTION_PATTERNS:
        if pat.match(line):
            return sec_type, line[:240]
    return None


def _split_long_block(text: str, max_chars: int = 1200, overlap: int = 160) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    parts: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + max_chars)
        if end < n:
            # Prefer splitting on newline or sentence boundary
            split_at = max(
                text.rfind("\n", start + max_chars // 2, end),
                text.rfind(". ", start + max_chars // 2, end),
                text.rfind("; ", start + max_chars // 2, end),
            )
            if split_at > start:
                end = split_at + 1
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return parts


def validate_diseno_curricular(full_text: str, filename: str) -> None:
    """Strictly validate that an uploaded PDF is a Diseño Curricular (titulada or complementaria).

    Raises ValueError with a clear Spanish message if the PDF is scanned/empty,
    is a non-curricular file (invoice, CV, book, etc.), or is a filled Guía de Aprendizaje.
    """
    normalized = re.sub(r"\s+", " ", full_text or "").strip()
    if len(normalized) < 120:
        raise ValueError(
            f"El archivo '{filename}' no contiene texto seleccionable suficiente "
            "(posible PDF escaneado como imagen sin OCR). Sube el PDF oficial del Diseño Curricular."
        )

    upper = normalized.upper()

    # Reject filled Guías de Aprendizaje (GFPI-F-135) uploaded by mistake instead of Diseño Curricular
    is_guia_format = (
        ("FORMATO GUÍA DE APRENDIZAJE" in upper or "FORMATO GUIA DE APRENDIZAJE" in upper)
        and "CONTENIDOS CURRICULARES DE LA COMPETENCIA" not in upper
        and "INFORMACION BÁSICA DEL PROGRAMA" not in upper
        and "INFORMACIÓN BÁSICA DEL PROGRAMA" not in upper
    )
    if is_guia_format:
        raise ValueError(
            f"El archivo '{filename}' parece ser una Guía de Aprendizaje (GFPI-F-135), no un Diseño Curricular. "
            "Sube el PDF del Diseño Curricular del programa para extraer Competencias, RAP y Criterios."
        )

    has_competency = bool(
        re.search(
            r"\b(?:COMPETENCIA|NORMA\s+DE\s+COMPETENCIA|DENOMINACI[ÓO]N\s+DEL\s+PROGRAMA|"
            r"C[ÓO]DIGO\s+(?:DEL\s+)?PROGRAMA)\b",
            upper,
        )
    )
    has_rap = bool(re.search(r"\bRESULTADOS?\s+DE\s+APRENDIZAJE\b", upper))
    has_criteria_or_knowledge = bool(
        re.search(
            r"\b(?:CRITERIOS?\s+DE\s+EVALUACI[ÓO]N|CONOCIMIENTOS?\s+DE\s+(?:PROCESO|SABER|CONCEPTOS)|"
            r"CONOCIMIENTOS?\s+DEL\s+SABER)\b",
            upper,
        )
    )

    missing: list[str] = []
    if not has_competency:
        missing.append("Competencias / Programa")
    if not has_rap:
        missing.append("Resultados de Aprendizaje (RAP)")
    if not has_criteria_or_knowledge:
        missing.append("Criterios de Evaluación o Conocimientos de Proceso/Saber")

    if missing:
        raise ValueError(
            f"El archivo '{filename}' no parece ser un Diseño Curricular válido "
            f"(faltan secciones obligatorias: {', '.join(missing)}). "
            "Verifica que estás subiendo el PDF oficial del Diseño Curricular."
        )


def parse_pdf_bytes(
    pdf_bytes: bytes,
    filename: str,
    doc_type: str | None = None,
    program_code: str | None = None,
    version_label: str | None = None,
    max_chunk_chars: int = 1200,
) -> ParsedDocument:
    """Parse a SENA Diseño Curricular PDF into section-aware chunks preserving exact page numbers."""
    sha256 = compute_sha256(pdf_bytes)

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        sample_pages: list[str] = []
        all_pages_text: list[str] = []
        raw_pages: list[tuple[int, list[str]]] = []

        for idx in range(page_count):
            page_num = idx + 1
            text = _extract_page_text_ordered(doc[idx])
            all_pages_text.append(text)
            if idx < 3:
                sample_pages.append(text)
            lines = _clean_page_lines(text)
            if lines:
                raw_pages.append((page_num, lines))

    validate_diseno_curricular("\n".join(all_pages_text), filename=filename)

    detected_type, detected_code, detected_version = _detect_metadata(
        filename=filename,
        sample_text="\n".join(sample_pages),
        doc_type_override=doc_type,
        program_code_override=program_code,
        version_override=version_label,
    )

    chunks: list[ExtractedChunk] = []
    current_type = "GENERAL"
    current_title = "General"
    active_competency = ""

    for page_num, lines in raw_pages:
        buffer: list[str] = []

        def _flush_buffer() -> None:
            if not buffer:
                return
            body = "\n".join(buffer).strip()
            buffer.clear()
            if len(body) < 20:
                return
            prefix = ""
            if active_competency and current_type in {"RAP", "CRITERIA"} and active_competency not in body:
                prefix = f"[Contexto: {active_competency}]\n"
            for piece in _split_long_block(body, max_chars=max_chunk_chars):
                full_text = f"{prefix}{piece}".strip()
                chunks.append(
                    ExtractedChunk(
                        page_number=page_num,
                        section_type=current_type,
                        section_title=current_title,
                        content=full_text,
                        token_count=estimate_tokens(full_text),
                    )
                )

        for line in lines:
            heading = _classify_heading(line)
            if heading is not None:
                # Only flush if buffer already has meaningful body (> 90 chars)
                if sum(len(x) for x in buffer) >= 90:
                    _flush_buffer()
                current_type, current_title = heading
                if current_type == "COMPETENCY" and len(line) > 15:
                    active_competency = current_title[:160]
                buffer.append(line)
            else:
                buffer.append(line)

        _flush_buffer()

    return ParsedDocument(
        filename=filename,
        sha256_hash=sha256,
        page_count=page_count,
        doc_type=detected_type,
        program_code=detected_code,
        version_label=detected_version,
        chunks=chunks,
    )


def extract_competencies_from_chunks(
    chunks: list[tuple[int, str]],
) -> list[dict[str, object]]:
    """Extract structured list of Competencies and their RAPs from ordered (page_number, content) chunks.

    Works for both modern SENA Diseños Curriculares (with RAP 1 / RA1 labels)
    and legacy/transversal competencies (without RAP prefixes).
    """
    if not chunks:
        return []

    parts: list[str] = []
    for page_num, content in chunks:
        # Remove synthetic context prefixes if present
        clean = re.sub(r"^\[Contexto:[^\]]*\]\s*", "", content or "")
        parts.append(f"\n[[PAGE:{page_num}]]\n{clean}")
    full_text = "\n".join(parts)

    # Split into competency blocks at "4. CONTENIDOS CURRICULARES DE LA COMPETENCIA" or "4.2 CÓDIGO NORMA"
    split_pat = re.compile(
        r"(?i)(?=4\.\s*CONTENIDOS\s+CURRICULARES\s+DE\s+LA\s+COMPETENCIA|"
        r"4\.1\s+NORMA\s*/\s*UNIDAD\s+DE)"
    )
    raw_blocks = split_pat.split(full_text)

    competencies: list[dict[str, object]] = []
    seen_codes: set[str] = set()

    for block in raw_blocks:
        if "4.5 RESULTADOS DE APRENDIZAJE" not in block.upper():
            continue

        m_page = re.search(r"\[\[PAGE:(\d+)\]\]", block)
        start_page = int(m_page.group(1)) if m_page else 1

        clean_block = re.sub(r"\[\[PAGE:\d+\]\]", "", block)
        clean_block = re.sub(r"\r", "", clean_block)

        # Competency code (usually 9 digits like 220501096)
        m_code = re.search(r"\b(\d{8,10})\b", clean_block[:900])
        code = m_code.group(1) if m_code else ""
        if code == "999999999":
            continue  # Skip empty Etapa Práctica placeholder

        # Competency name from 4.3 NOMBRE DE LA COMPETENCIA ... before 4.4 / 4.5
        name = ""
        m_name = re.search(
            r"(?is)4\.3\s+NOMBRE\s+DE\s+LA\s+COMPETENCIA\s*(.*?)\s*(?:4\.4\s+DURACI|4\.5\s+RESULTADOS)",
            clean_block,
        )
        if m_name:
            name = re.sub(r"\s+", " ", m_name.group(1)).strip()
            name = re.sub(r"(?i)^COMPETENCIA\s*", "", name).strip()
        if not name:
            m_norma = re.search(
                r"(?is)4\.1\s+NORMA\s*/\s*UNIDAD\s+DE\s+COMPETENCIA\s*(.*?)\s*4\.2",
                clean_block,
            )
            if m_norma:
                name = re.sub(r"\s+", " ", m_norma.group(1)).strip()
        if not name:
            continue

        # Hours
        m_hrs = re.search(r"(?i)(\d+\s*horas)", clean_block[:1200])
        hours = m_hrs.group(1) if m_hrs else ""

        # Extract RAPs between "4.5 RESULTADOS DE APRENDIZAJE" and "4.6 CONOCIMIENTOS"
        raps: list[str] = []
        m_raps = re.search(
            r"(?is)4\.5\s+RESULTADOS\s+DE\s+APRENDIZAJE\s*(?:DENOMINACI[ÓO]N)?\s*(.*?)\s*(?:4\.6\s+CONOCIMIENTOS|4\.6\.1)",
            clean_block,
        )
        if m_raps:
            rap_raw = m_raps.group(1).strip()
            rap_lines = [
                re.sub(r"\s+", " ", ln).strip()
                for ln in rap_raw.splitlines()
                if ln.strip()
                and not re.match(r"(?i)^(denominaci[óo]n|4\.4|duraci[óo]n|\d+\s*horas|aprendizaje\s*\(horas\))$", ln.strip())
            ]
            # Merge wrapped continuation lines that belong to the same RAP
            merged: list[str] = []
            rap_start_pat = re.compile(r"(?i)^(?:RAP\s*\d+|RA\s*\d+|R\d+|0?\d+\s*[-.)])\b")
            for ln in rap_lines:
                if merged and not rap_start_pat.match(ln) and not merged[-1].endswith("."):
                    merged[-1] = f"{merged[-1]} {ln}"
                else:
                    merged.append(ln)
            raps = [r for r in merged if len(r) >= 12]

        key = code or name[:50].upper()
        if key in seen_codes:
            continue
        seen_codes.add(key)

        competencies.append(
            {
                "code": code,
                "name": name,
                "hours": hours,
                "start_page": start_page,
                "raps": raps,
            }
        )

    return competencies
