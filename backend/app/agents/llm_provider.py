"""Configurable LLM provider abstraction supporting local Ollama (Qwen3.5 4B/2B fallback).

Never exposes Ollama directly to the frontend. Never uses LLM as source of truth
for monetary numbers. Gracefully reports offline status when Ollama is unreachable
so the deterministic multi-agent tool workflow remains 100% usable.
"""
from typing import Any, Dict, Optional
import httpx
from app.core.config import get_settings

settings = get_settings()


class LLMProviderStatus:
    def __init__(self, available: bool, mode: str, model: Optional[str], detail: str):
        self.available = available
        self.mode = mode  # "ollama_llm" or "deterministic_fallback"
        self.model = model
        self.detail = detail

    def to_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "mode": self.mode,
            "model": self.model,
            "base_url": settings.OLLAMA_BASE_URL,
            "detail": self.detail,
        }


def probe_ollama_status(timeout_s: float = 1.5) -> LLMProviderStatus:
    if not settings.ENABLE_LLM:
        return LLMProviderStatus(
            available=False,
            mode="deterministic_fallback",
            model=None,
            detail="LLM disabled via configuration (ENABLE_LLM=false). Running deterministic tool orchestration.",
        )
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags")
            if resp.status_code != 200:
                return LLMProviderStatus(
                    available=False,
                    mode="deterministic_fallback",
                    model=None,
                    detail=f"Ollama responded with HTTP {resp.status_code}. Falling back to deterministic orchestration.",
                )
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            if settings.OLLAMA_PRIMARY_MODEL in models:
                return LLMProviderStatus(True, "ollama_llm", settings.OLLAMA_PRIMARY_MODEL, "Ollama online with primary model.")
            if settings.OLLAMA_FALLBACK_MODEL in models:
                return LLMProviderStatus(True, "ollama_llm", settings.OLLAMA_FALLBACK_MODEL, "Ollama online with fallback 2B model.")
            if models:
                return LLMProviderStatus(True, "ollama_llm", models[0], f"Ollama online with available model {models[0]}.")
            return LLMProviderStatus(
                available=False,
                mode="deterministic_fallback",
                model=None,
                detail="Ollama reachable, but no models are pulled yet (expected qwen3.5:4b or qwen3.5:2b).",
            )
    except Exception as exc:
        return LLMProviderStatus(
            available=False,
            mode="deterministic_fallback",
            model=None,
            detail=f"Ollama unavailable at {settings.OLLAMA_BASE_URL} ({type(exc).__name__}). Running verified deterministic multi-agent orchestration.",
        )


def generate_llm_explanation(prompt: str, model: Optional[str] = None) -> Optional[str]:
    """Ask local Ollama for a concise qualitative treasury explanation ONLY.
    Never called for financial calculations. Returns None safely on failure.
    """
    status = probe_ollama_status(timeout_s=1.0)
    if not status.available or not status.model:
        return None
    chosen = model or status.model
    try:
        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            base_url=settings.OLLAMA_BASE_URL,
            model=chosen,
            temperature=0.1,
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
        msg = llm.invoke(prompt)
        text = str(getattr(msg, "content", "")).strip()
        return text if text else None
    except Exception:
        return None
