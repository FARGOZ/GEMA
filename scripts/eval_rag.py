"""RAG quality evaluation harness (Recall@3, Recall@5, citation rate, abstention control)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import SessionLocal, init_db
from app.rag_engine import execute_rag, retrieve_chunks
from app.schemas import RagExecuteRequest

# Customize these benchmark pairs after loading your public SENA PDFs into data/docs/
IN_DOMAIN_QUERIES: list[tuple[str, str]] = [
    ("criterios de evaluación base de datos modelo relacional", "CRITERIO"),
    ("resultados de aprendizaje competencia", "RAP"),
    ("guía de aprendizaje momentos reflexión apropiación transferencia", "GFPI"),
]

OUT_OF_DOMAIN_QUERIES: list[str] = [
    "receta de bandeja paisa con chicharrón y aguacate",
    "alineación titular de la selección en el mundial 1994",
    "distancia orbital entre saturno y neptuno en kilómetros",
]


def run_eval() -> None:
    init_db()
    db = SessionLocal()
    try:
        hit_at_3 = 0
        hit_at_5 = 0
        cited_ok = 0
        latencies: list[int] = []

        print("=== GEMA RAG Evaluation ===")
        for prompt, expected_kw in IN_DOMAIN_QUERIES:
            t0 = time.perf_counter()
            chunks = retrieve_chunks(db, prompt, top_k=5)
            latencies.append(int((time.perf_counter() - t0) * 1000))

            texts = [c.chunk.content.upper() for c in chunks]
            if any(expected_kw.upper() in t for t in texts[:3]):
                hit_at_3 += 1
            if any(expected_kw.upper() in t for t in texts[:5]):
                hit_at_5 += 1
            if chunks:
                cited_ok += 1

        abstentions = 0
        for prompt in OUT_OF_DOMAIN_QUERIES:
            res = execute_rag(
                db,
                RagExecuteRequest(user_prompt=prompt, action_id="LOCAL_SEARCH"),
            )
            if res.abstained:
                abstentions += 1

        total_in = max(1, len(IN_DOMAIN_QUERIES))
        total_out = max(1, len(OUT_OF_DOMAIN_QUERIES))
        avg_ms = sum(latencies) / max(1, len(latencies))

        print(f"Recall@3:         {hit_at_3}/{total_in} ({100 * hit_at_3 / total_in:.1f}%)")
        print(f"Recall@5:         {hit_at_5}/{total_in} ({100 * hit_at_5 / total_in:.1f}%)")
        print(f"Citation Rate:    {cited_ok}/{total_in} ({100 * cited_ok / total_in:.1f}%)")
        print(f"Abstention Ctrl:  {abstentions}/{total_out} ({100 * abstentions / total_out:.1f}%)")
        print(f"Avg Retrieval:    {avg_ms:.1f} ms")
    finally:
        db.close()


if __name__ == "__main__":
    run_eval()
