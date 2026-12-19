"""Unit and integration tests for GEMA API, SENA PDF parser, FTS5 retrieval, and abstention."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import create_gema_engine, get_db, init_db
from app.main import app


def _make_sample_sena_pdf() -> bytes:
    """Create a realistic 2-page SENA Diseño Curricular PDF in memory."""
    doc = pymupdf.open()

    page1 = doc.new_page()
    page1.insert_text(
        (50, 60),
        (
            "SERVICIO NACIONAL DE APRENDIZAJE SENA\n"
            "DISEÑO CURRICULAR - ANÁLISIS Y DESARROLLO DE SOFTWARE (ADSO)\n"
            "Código del Programa: 228118\n"
            "Versión: 1\n\n"
            "COMPETENCIA: 220501096 - DESARROLLAR LA SOLUCIÓN DE SOFTWARE DE ACUERDO CON EL DISEÑO.\n\n"
            "RESULTADOS DE APRENDIZAJE\n"
            "RAP 1: Planear actividades de construcción del software de acuerdo con el diseño establecido.\n"
            "RAP 2: Construir la base de datos para el sistema de información a partir del modelo relacional.\n"
        ),
        fontsize=11,
    )

    page2 = doc.new_page()
    page2.insert_text(
        (50, 60),
        (
            "CRITERIOS DE EVALUACIÓN\n"
            "- Diseña el modelo entidad relación cumpliendo reglas de normalización hasta tercera forma normal.\n"
            "- Implementa scripts DDL y DML en SQL garantizando integridad referencial y llaves foráneas.\n"
            "- Documenta las evidencias de producto según los lineamientos de la guía GFPI-F-135.\n\n"
            "CONOCIMIENTOS DE PROCESO\n"
            "- Normalizar tablas relacionales y validar integridad de datos en motores SQL.\n"
        ),
        fontsize=11,
    )

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def client(tmp_path: Path):
    test_db_path = tmp_path / "test_gema.db"
    test_engine = create_gema_engine(test_db_path)
    init_db(test_engine)
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database_ready"] is True
    assert data["documents_count"] == 0


def test_upload_deduplication_and_local_rag_flow(client: TestClient) -> None:
    pdf_bytes = _make_sample_sena_pdf()

    # 1. Upload SENA PDF
    up1 = client.post(
        "/api/v1/documents/upload",
        files={"file": ("ADSO_228118_V1.pdf", pdf_bytes, "application/pdf")},
    )
    assert up1.status_code == 200, up1.text
    d1 = up1.json()
    assert d1["duplicate"] is False
    assert d1["document"]["page_count"] == 2
    assert d1["document"]["program_code"] == "228118"
    assert d1["document"]["chunks_count"] >= 2
    doc_id = d1["document"]["id"]

    # 2. Duplicate SHA-256 upload must not re-insert
    up2 = client.post(
        "/api/v1/documents/upload",
        files={"file": ("ADSO_228118_V1.pdf", pdf_bytes, "application/pdf")},
    )
    assert up2.status_code == 200
    assert up2.json()["duplicate"] is True

    # 3. Intent router classifies GFPI-F-135 activity request
    route = client.post(
        "/api/v1/route-intent",
        json={"user_prompt": "Necesito una actividad de aprendizaje GFPI-F-135 para bases de datos SQL"},
    )
    assert route.status_code == 200
    rdata = route.json()
    assert rdata["detected_intent"] == "DRAFT_ACTIVITY"
    assert len(rdata["suggested_actions"]) >= 3
    query_id = rdata["query_id"]

    # 4. Execute 100% local FTS5 search and verify exact page citation
    rag = client.post(
        "/api/v1/rag/execute",
        json={
            "query_id": query_id,
            "action_id": "LOCAL_SEARCH",
            "document_id": doc_id,
        },
    )
    assert rag.status_code == 200, rag.text
    rag_data = rag.json()
    assert rag_data["abstained"] is False
    assert len(rag_data["citations"]) >= 1
    assert any(c["filename"] == "ADSO_228118_V1.pdf" for c in rag_data["citations"])
    artifact_id = rag_data["artifact_id"]
    assert artifact_id is not None

    # 5. Out-of-domain query must abstain cleanly
    abstain = client.post(
        "/api/v1/rag/execute",
        json={
            "user_prompt": "Receta tradicional de paella valenciana con azafrán y mariscos",
            "action_id": "LOCAL_SEARCH",
        },
    )
    assert abstain.status_code == 200
    assert abstain.json()["abstained"] is True
    assert abstain.json()["citations"] == []

    # 6. Feedback update on generated artifact
    fb = client.patch(
        f"/api/v1/artifacts/{artifact_id}/feedback",
        json={"instructor_rating": 1, "instructor_notes": "Citas exactas verificadas."},
    )
    assert fb.status_code == 200
    assert fb.json()["instructor_rating"] == 1
    assert fb.json()["instructor_notes"] == "Citas exactas verificadas."

    # 7. Delete document cascades cleanly
    del_resp = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_resp.status_code == 200
    assert client.get("/api/v1/documents").json() == []


def test_rejects_non_curricular_pdf(client: TestClient) -> None:
    """Uploading an unrelated PDF (e.g. invoice or letter) must fail with HTTP 422."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (50, 60),
        (
            "FACTURA DE VENTA No. 004512\n"
            "Cliente: Comercializadora Ejemplo S.A.S.\n"
            "Detalle: Compra de 5 sillas ergonómicas y 2 escritorios de oficina.\n"
            "Subtotal: $2.500.000\nIVA 19%: $475.000\nTotal a pagar: $2.975.000\n"
        ),
        fontsize=11,
    )
    invoice_bytes = doc.tobytes()
    doc.close()

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("factura_oficina.pdf", invoice_bytes, "application/pdf")},
    )
    assert resp.status_code == 422
    assert "Diseño Curricular válido" in resp.json()["detail"]
    assert client.get("/api/v1/documents").json() == []
