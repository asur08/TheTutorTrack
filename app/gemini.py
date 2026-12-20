"""Gemini client construction and shared guard-rails.

Single home for the prompt-size cap and default safety settings (previously
duplicated three times in app/__init__.py and enforced via a monkeypatch on
client.models.generate_content). services/ai_service.py — the canonical call
path — applies both; gemini_generate() remains as a thin compat shim for
legacy callers and tests.
"""
import os

GEMINI_PROMPT_MAX_CHARS = int(os.environ.get('GEMINI_PROMPT_MAX_CHARS', '20000'))


class GeminiPromptTooLarge(ValueError):
    """Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS."""


def _gemini_prompt_len(contents) -> int:
    if contents is None:
        return 0
    if isinstance(contents, str):
        return len(contents)
    try:
        return len(repr(contents))
    except Exception:
        return 0


def check_prompt_size(contents) -> None:
    """Raise GeminiPromptTooLarge if contents exceed the configured cap."""
    size = _gemini_prompt_len(contents)
    if size > GEMINI_PROMPT_MAX_CHARS:
        raise GeminiPromptTooLarge(
            f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
        )


def default_safety_settings():
    """The one definition of our Gemini safety thresholds (S12)."""
    from google.genai import types as genai_types
    return [
        genai_types.SafetySetting(category=cat, threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE)
        for cat in (
            genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
        )
    ]


def apply_safety_settings(config):
    """Ensure safety settings are present on a GenerateContentConfig/dict.

    Returns the config (possibly a new one when None was passed).
    """
    from google.genai import types as genai_types
    if config is None:
        return genai_types.GenerateContentConfig(safety_settings=default_safety_settings())
    if isinstance(config, dict):
        config.setdefault('safety_settings', default_safety_settings())
        return config
    if hasattr(config, 'safety_settings') and not config.safety_settings:
        config.safety_settings = default_safety_settings()
    return config


def init_gemini_client(app) -> None:
    """Create the shared google-genai client on app.extensions (no monkeypatch)."""
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not gemini_key:
        return
    import google.genai as genai
    from app import extensions
    extensions.gemini_client = genai.Client(api_key=gemini_key)


def gemini_generate(contents, *, model: str | None = None, **kwargs):
    """Legacy direct-call shim: prompt cap + safety settings, then generate.

    New code should use services.ai_service.call_gemini (credits, retries,
    fallback, timeout). Kept for tests and any stragglers.
    """
    from app.extensions import gemini_client
    if not gemini_client:
        raise RuntimeError("Gemini client not configured (missing GEMINI_API_KEY)")
    if not model:
        from app.config import GEMINI_MODEL
        model = GEMINI_MODEL
    check_prompt_size(contents)
    kwargs['config'] = apply_safety_settings(kwargs.get('config'))
    return gemini_client.models.generate_content(
        model=model, contents=contents, **kwargs
    )
