"""LLM and Embeddings client: Gemini API (primary) + Groq API (automatic fallback)."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
import numpy as np

from app.config import GEMINI_FALLBACK_MODELS, settings


class LLMUnavailableError(RuntimeError):
    """Raised when neither Gemini nor Groq can fulfill a generation request."""


@dataclass
class LLMGenerationResult:
    text: str
    provider: str  # gemini | groq
    model: str
    latency_ms: int


def _extract_json_block(raw: str) -> dict[str, Any]:
    """Parse JSON safely even if wrapped in markdown code fences."""
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class LLMClient:
    """Unified client supporting Gemini Free Tier (primary) and Groq Free Tier (fallback)."""

    def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        temperature: float = 0.2,
    ) -> LLMGenerationResult:
        from google import genai

        client = genai.Client(api_key=settings.gemini_api_key)
        candidate_models = list(
            dict.fromkeys([settings.gemini_model, *GEMINI_FALLBACK_MODELS])
        )
        last_exc: Exception | None = None

        for model_name in candidate_models:
            t0 = time.perf_counter()
            kwargs: dict[str, Any] = {
                "model": model_name,
                "input": user_prompt,
                "system_instruction": system_prompt,
                "generation_config": {"temperature": temperature},
                "store": False,
            }
            if json_mode:
                kwargs["response_format"] = {
                    "type": "text",
                    "mime_type": "application/json",
                }
            try:
                interaction = client.interactions.create(**kwargs)
                text = (interaction.output_text or "").strip()
                if not text:
                    raise RuntimeError(f"Gemini ({model_name}) returned an empty response.")
                latency_ms = int((time.perf_counter() - t0) * 1000)
                return LLMGenerationResult(
                    text=text,
                    provider="gemini",
                    model=model_name,
                    latency_ms=latency_ms,
                )
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue

        raise RuntimeError(str(last_exc) if last_exc else "Gemini call failed.")

    def _call_groq(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        temperature: float = 0.2,
    ) -> LLMGenerationResult:
        t0 = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {settings.groq_api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": settings.groq_model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("Groq returned no choices.")
        text = (choices[0].get("message", {}).get("content") or "").strip()
        if not text:
            raise RuntimeError("Groq returned empty content.")
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return LLMGenerationResult(
            text=text,
            provider="groq",
            model=settings.groq_model,
            latency_ms=latency_ms,
        )

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        temperature: float = 0.2,
    ) -> LLMGenerationResult:
        """Generate text with automatic Gemini -> Groq fallback."""
        errors: list[str] = []

        if settings.has_gemini_key:
            try:
                return self._call_gemini(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_mode=json_mode,
                    temperature=temperature,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Gemini: {exc}")

        if settings.has_groq_key:
            try:
                return self._call_groq(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_mode=json_mode,
                    temperature=temperature,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Groq: {exc}")

        if not errors:
            raise LLMUnavailableError(
                "No hay ninguna API Key configurada (Gemini o Groq). Configúrala en el panel inicial."
            )
        raise LLMUnavailableError(" | ".join(errors))

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
    ) -> tuple[dict[str, Any], LLMGenerationResult]:
        """Generate and parse a JSON object from the active LLM."""
        res = self.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_mode=True,
            temperature=temperature,
        )
        parsed = _extract_json_block(res.text)
        return parsed, res

    def embed_texts(self, texts: list[str]) -> list[np.ndarray] | None:
        """Generate normalized float32 embeddings using Gemini Embeddings API.

        Returns None gracefully if Gemini key is absent or API call fails so
        GEMA can seamlessly rely on SQLite FTS5 lexical retrieval.
        """
        if not texts or not settings.has_gemini_key:
            return None

        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key)
            vectors: list[np.ndarray] = []
            batch_size = 50
            for start in range(0, len(texts), batch_size):
                batch = texts[start : start + batch_size]
                response = client.models.embed_content(
                    model=settings.gemini_embedding_model,
                    contents=batch,
                )
                for emb in response.embeddings:
                    arr = np.asarray(emb.values, dtype=np.float32)
                    norm = float(np.linalg.norm(arr))
                    if norm > 0:
                        arr = arr / norm
                    vectors.append(arr)
            if len(vectors) != len(texts):
                return None
            return vectors
        except Exception:  # noqa: BLE001
            return None


llm_client = LLMClient()
