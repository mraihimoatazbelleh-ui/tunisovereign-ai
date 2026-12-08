
"""LLM provider for TuniSovereign.

Groq is preferred when GROQ_API_KEY is configured.
Ollama is used when its URL is configured.
A deterministic fallback is always available.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
DEFAULT_OLLAMA_MODEL = "llama3.2"
REQUEST_TIMEOUT = 8


def _load_env_file():
    """Load local .env values without overriding existing environment variables."""
    env_path = Path(__file__).resolve().parent.parent / ".env"

    if not env_path.is_file():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key:
            os.environ.setdefault(key, value)


def _build_prompt(deterministic_text):
    return (
        "You are the explanation component of TuniSovereign, "
        "an agricultural water-management decision support system.\n"
        "Rewrite the following explanation in clear, concise English.\n"
        "Preserve every number, status, technical fact and decision exactly.\n"
        "Do not invent information, change recommendations, or make new decisions.\n"
        "Return only the rewritten explanation.\n\n"
        f"Explanation:\n{deterministic_text}"
    )


def _post_json(url, payload, headers=None):
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            **(headers or {}),
        },
        method="POST",
    )

    with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def _call_groq(prompt):
    api_key = os.getenv("GROQ_API_KEY", "").strip()

    if not api_key or api_key == "gsk_your_free_groq_api_key_here":
        return None

    result = _post_json(
        GROQ_API_URL,
        {
            "model": os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Rewrite explanations faithfully. "
                        "Never invent or modify facts."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 400,
        },
        {"Authorization": f"Bearer {api_key}"},
    )

    content = result["choices"][0]["message"]["content"].strip()
    return content or None


def _call_ollama(prompt):
    base_url = (
        os.getenv("OLLAMA_URL")
        or os.getenv("OLLAMA_BASE_URL")
        or ""
    ).strip().rstrip("/")

    if not base_url:
        return None

    model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)

    result = _post_json(
        f"{base_url}/api/generate",
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
        },
    )

    content = result.get("response", "").strip()
    return content or None


def generate_explanation(deterministic_text):
    """Return (explanation, provider_name).

    Provider order: Groq -> Ollama -> deterministic fallback.
    Network and provider errors never block the agent.
    """
    _load_env_file()
    prompt = _build_prompt(deterministic_text)

    try:
        result = _call_groq(prompt)
        if result:
            return result, "Groq"
    except Exception:
        pass

    try:
        result = _call_ollama(prompt)
        if result:
            return result, "Ollama"
    except Exception:
        pass

    return deterministic_text, "fallback"
