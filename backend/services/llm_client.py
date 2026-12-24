"""
Unified LLM Client supporting multiple OpenAI-compatible providers with graceful fallback:
1. Groq (free, high performance): GROQ_API_KEY
2. Google Gemini: GEMINI_API_KEY
3. OpenRouter / OpenAI: OPENROUTER_API_KEY, OPENAI_API_KEY
4. HuggingFace Router: HUGGINGFACEHUB_API_TOKEN
"""
import os
import threading
import time
import requests
from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
load_dotenv(_ENV_PATH)

_PROVIDERS = (
    ("Groq", "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "GROQ_MODEL", "llama-3.3-70b-versatile"),
    ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    ("OpenRouter", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
    ("OpenAI", "https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-4o-mini"),
    ("HuggingFace", "https://router.huggingface.co/v1/chat/completions", "HUGGINGFACEHUB_API_TOKEN", "MATCHER_REPO_ID", "meta-llama/Llama-3.1-8B-Instruct"),
)

_GEMINI_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
)

# Short cooldown cache so models returning 404/429/503 or timeouts are skipped temporarily.
_COOLDOWN_SECONDS = 300
_cooldown_lock = threading.Lock()
_model_cooldowns: dict[tuple[str, str], float] = {}


def _is_in_cooldown(provider: str, model: str) -> bool:
    now = time.monotonic()
    with _cooldown_lock:
        until = _model_cooldowns.get((provider, model), 0.0)
        return now < until


def _mark_cooldown(provider: str, model: str, seconds: int = _COOLDOWN_SECONDS) -> None:
    with _cooldown_lock:
        _model_cooldowns[(provider, model)] = time.monotonic() + seconds


def _is_configured(value: str | None) -> bool:
    """Return True if an API key env var is non-empty and not a template placeholder."""
    return bool(value and value.strip() and not value.strip().startswith("your_"))


def _post_chat_completion(
    name: str,
    url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    timeout: int = 30,
) -> tuple[str | None, int | None]:
    """Send a chat completion request to an OpenAI-compatible endpoint."""
    try:
        print(f"[LLM Client] Calling {name} ({model})...")
        effective_max_tokens = max(max_tokens, 4096) if name == "Gemini" else max_tokens
        res = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "max_tokens": effective_max_tokens,
                "temperature": temperature,
            },
            timeout=timeout,
        )
        if res.status_code == 200:
            data = res.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content")
            if isinstance(content, str) and content.strip():
                return content, 200
            print(f"[LLM Client] {name} ({model}) returned empty content.")
            return None, 200
        print(f"[LLM Client] {name} ({model}) returned {res.status_code}: {res.text[:200]}")
        return None, res.status_code
    except Exception as exc:
        print(f"[LLM Client] {name} ({model}) error: {exc}")
        return None, None


def call_llm(
    messages: list[dict],
    max_tokens: int = 1500,
    temperature: float = 0.2,
    *,
    model_override: str | None = None,
    timeout: int = 20,
) -> str | None:
    """
    Attempt to call available LLM providers in order of priority:
    Groq -> Gemini -> OpenRouter -> OpenAI -> HuggingFace.

    @param messages: List of {'role': str, 'content': str} dicts.
    @param max_tokens: Maximum tokens in response.
    @param temperature: Sampling temperature.
    @param model_override: Optional preferred model name (used for Gemini).
    @param timeout: Per-attempt HTTP timeout in seconds.
    @returns: Response string, or None if all providers fail or none configured.
    """
    if os.getenv("RENDER") != "true" and os.path.exists(_ENV_PATH):
        load_dotenv(_ENV_PATH, override=True)

    for name, url, key_env, model_env, default_model in _PROVIDERS:
        api_key = os.getenv(key_env)
        if not _is_configured(api_key):
            continue
        preferred = model_override if (name == "Gemini" and model_override) else None
        primary_model = (preferred or os.getenv(model_env) or default_model).strip()
        candidate_models = (
            [primary_model] + [m for m in _GEMINI_FALLBACK_MODELS if m != primary_model]
            if name == "Gemini"
            else [primary_model]
        )
        # Skip cooled-down models unless every candidate is currently cooled down.
        active_models = [m for m in candidate_models if not _is_in_cooldown(name, m)] or candidate_models
        for model in active_models:
            result, status_code = _post_chat_completion(
                name=name,
                url=url,
                api_key=api_key,
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
            if result is not None:
                return result
            if status_code in (None, 404, 429, 503):
                _mark_cooldown(name, model)
            if status_code not in (None, 200, 404, 429, 503):
                break

    return None


def embed_texts_gemini(texts: list[str], batch_size: int = 50) -> list[list[float]] | None:
    """
    Generate vector embeddings via Gemini's OpenAI-compatible embeddings endpoint.

    @param texts: List of input strings to embed.
    @param batch_size: Maximum inputs per HTTP request.
    @returns: List of embedding vectors matching `texts`, or None if unavailable/failed.
    """
    if not texts:
        return []

    if os.getenv("RENDER") != "true" and os.path.exists(_ENV_PATH):
        load_dotenv(_ENV_PATH, override=True)

    api_key = os.getenv("GEMINI_API_KEY")
    if not _is_configured(api_key):
        return None

    model = (os.getenv("GEMINI_EMBEDDINGS_MODEL") or "gemini-embedding-001").strip()
    all_vectors: list[list[float]] = []

    try:
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            res = requests.post(
                "https://generativelanguage.googleapis.com/v1beta/openai/embeddings",
                headers={
                    "Authorization": f"Bearer {api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json={"model": model, "input": batch},
                timeout=60,
            )
            if res.status_code != 200:
                print(f"[LLM Client] Gemini embeddings returned {res.status_code}: {res.text[:200]}")
                return None
            items = sorted(res.json().get("data", []), key=lambda d: d.get("index", 0))
            if len(items) != len(batch):
                print("[LLM Client] Gemini embeddings returned mismatched vector count.")
                return None
            all_vectors.extend(item["embedding"] for item in items)
        return all_vectors
    except Exception as exc:
        print(f"[LLM Client] Gemini embeddings error: {exc}")
        return None
