"""Pydantic v2 request/response contracts for the GEMA REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# --- Health & Setup ---


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    database_ready: bool
    documents_count: int
    chunks_count: int
    embedded_chunks_count: int
    has_gemini_key: bool
    has_groq_key: bool
    llm_ready: bool


class SetupKeyRequest(BaseModel):
    gemini_api_key: str | None = Field(default=None, description="Google AI Studio API Key")
    groq_api_key: str | None = Field(default=None, description="Groq Free Tier API Key")


class SetupKeyResponse(BaseModel):
    saved: bool
    has_gemini_key: bool
    has_groq_key: bool
    message: str


# --- Documents ---


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    doc_type: str
    program_code: str | None = None
    version_label: str | None = None
    page_count: int
    sha256_hash: str
    status: str
    chunks_count: int = 0
    created_at: datetime


class DocumentUploadResponse(BaseModel):
    document: DocumentOut
    duplicate: bool = False
    embedded_chunks: int = 0
    message: str


# --- Intent Routing (GOV.CO Search-First) ---


ActionId = Literal[
    "CONSULT_CRITERIA",
    "DRAFT_PROJECT_FORMATIVO",
    "BUILD_RAP_MATRIX",
    "DRAFT_GFPI_F135",
    "BUILD_CHECKLIST",
    "LOCAL_SEARCH",
]


class SuggestedAction(BaseModel):
    action_id: ActionId
    label: str
    description: str
    requires_llm: bool = True


class RouteIntentRequest(BaseModel):
    user_prompt: str = Field(..., min_length=3, max_length=2000)


class RouteIntentResponse(BaseModel):
    query_id: int
    detected_intent: Literal["SEARCH", "PROJECT_FORMATIVO", "MATRIX_RAP", "DRAFT_ACTIVITY", "CHECKLIST"]
    summary: str
    suggested_actions: list[SuggestedAction]
    provider_used: str


# --- RAG Execution & Citations ---


class RagExecuteRequest(BaseModel):
    query_id: int | None = None
    user_prompt: str | None = Field(default=None, min_length=3, max_length=2000)
    action_id: ActionId = "CONSULT_CRITERIA"
    document_id: int | None = Field(
        default=None, description="Optional filter to restrict search to a single PDF/program"
    )
    competency_name: str | None = Field(
        default=None, description="Optional selected Competency from the Diseño Curricular"
    )
    rap_text: str | None = Field(
        default=None, description="Optional selected Resultado de Aprendizaje (RAP)"
    )
    project_name: str | None = Field(
        default=None,
        description="Optional Nombre del Proyecto Formativo for GFPI-F-135 Section 1",
    )
    project_phase: str | None = Field(
        default=None,
        description="Optional SENA Proyecto Formativo phase (Análisis, Planeación, Ejecución, Evaluación)",
    )
    project_activity: str | None = Field(
        default=None,
        description="Optional Actividad de Proyecto from the Proyecto Formativo",
    )
    instructor_name: str | None = Field(
        default=None,
        description="Optional instructor name for GFPI-F-135 Section 7 (Control del Documento)",
    )
    top_k: int = Field(default=6, ge=1, le=15)


class CitationOut(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    program_code: str | None = None
    page_number: int
    section_type: str
    section_title: str | None = None
    excerpt: str
    similarity_score: float
    rank_order: int


class RagExecuteResponse(BaseModel):
    query_id: int
    artifact_id: int | None = None
    action_id: str
    title: str
    answer_markdown: str
    structured_payload: dict[str, Any]
    citations: list[CitationOut]
    abstained: bool = False
    provider_used: str
    model_used: str
    latency_ms: int


# --- Artifacts & Feedback ---


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query_id: int
    artifact_type: str
    title: str
    payload: dict[str, Any]
    instructor_rating: int | None = None
    instructor_notes: str | None = None
    created_at: datetime


class ArtifactFeedbackRequest(BaseModel):
    instructor_rating: Literal[0, 1] | None = None
    instructor_notes: str | None = Field(default=None, max_length=2000)
