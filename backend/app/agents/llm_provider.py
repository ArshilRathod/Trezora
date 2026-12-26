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
    if settings.GEMINI_API_KEY.strip():
        return LLMProviderStatus(
            available=True,
            mode="gemini_llm",
            model=settings.GEMINI_MODEL,
            detail=f"Hosted Gemini API configured ({settings.GEMINI_MODEL}). API key kept server-side only.",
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
    """Ask hosted Gemini API (or local Ollama fallback) for a concise qualitative
    treasury explanation ONLY. Never called for financial calculations.
    Returns None safely on failure.
    """
    status = probe_ollama_status(timeout_s=1.0)
    if not status.available or not status.model:
        return None
    if status.mode == "gemini_llm" and settings.GEMINI_API_KEY.strip():
        candidates_models = [model or settings.GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
        seen = set()
        models_to_try = [m for m in candidates_models if m and not (m in seen or seen.add(m))]
        api_key = settings.GEMINI_API_KEY.strip()
        for chosen_model in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent"
            try:
                with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
                    resp = client.post(
                        url,
                        params={"key": api_key},
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.1},
                        },
                    )
                    if resp.status_code == 404:
                        print(f"[TREZORA LLM] Gemini model '{chosen_model}' returned 404, trying fallback...")
                        continue
                    if resp.status_code != 200:
                        print(f"[TREZORA LLM] Gemini '{chosen_model}' HTTP {resp.status_code}: {resp.text[:200]}")
                        return None
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        return None
                    parts = candidates[0].get("content", {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return text
            except Exception as exc:
                print(f"[TREZORA LLM] Gemini '{chosen_model}' error: {type(exc).__name__}: {exc}")
                return None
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
