"""Appel d'un modèle par une API compatible OpenAI (Groq, Google AI Studio, OpenRouter, Ollama, vLLM...)."""
from __future__ import annotations

import httpx

from .config import Settings


class LLMError(Exception):
    """Erreur du fournisseur de modèle."""


class LLMQuotaError(LLMError):
    """Quota gratuit atteint (erreur 429)."""

    def __init__(self, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def chat(messages: list[dict], settings: Settings) -> str:
    if settings.llm_provider == "mock":
        return _mock_answer(messages)
    if not settings.llm_api_key and "localhost" not in settings.llm_base_url:
        raise LLMError("Aucune clé LLM_API_KEY n'est configurée.")

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    payload: dict = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": settings.temperature,
        "max_tokens": settings.max_tokens,
    }
    if settings.llm_reasoning_effort:
        payload["reasoning_effort"] = settings.llm_reasoning_effort

    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=90)
    except httpx.HTTPError as exc:
        raise LLMError(f"Fournisseur injoignable : {exc}") from exc

    if response.status_code == 429:
        raise LLMQuotaError("Quota du fournisseur atteint.", response.headers.get("retry-after"))
    if response.status_code >= 400:
        raise LLMError(f"Erreur {response.status_code} du fournisseur : {response.text[:300]}")

    data = response.json()
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"Réponse inattendue du fournisseur : {str(data)[:300]}") from exc
    if not content.strip():
        raise LLMError("Réponse vide : augmentez LLM_MAX_TOKENS ou baissez LLM_REASONING_EFFORT.")
    return content.strip()


def _mock_answer(messages: list[dict]) -> str:
    """Réponse simulée pour les tests : elle cite le premier extrait reçu."""
    user = messages[-1]["content"]
    first_line = next((line for line in user.splitlines() if line.startswith("[1]")), "[1]")
    return f"(Réponse simulée, mode test.) Indice : relis l'extrait {first_line.split(']')[0]}]. Que dit-il sur ta question ?"
