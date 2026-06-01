"""Gemini AI client initialization, prompt guard, and helpers."""

from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt length cap — prevents a malicious user from crafting a 100 KB prompt
# that drains billing credits in a single request.
# ---------------------------------------------------------------------------
GEMINI_PROMPT_MAX_CHARS: int = int(
    os.environ.get("GEMINI_PROMPT_MAX_CHARS", "20000")
)


class GeminiPromptTooLarge(ValueError):
    """Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS."""


# ---------------------------------------------------------------------------
# Client singleton
# ---------------------------------------------------------------------------
GEMINI_API_KEY: str | None = os.environ.get("GEMINI_API_KEY") or os.environ.get(
    "GOOGLE_API_KEY"
)

gemini_client = None

if GEMINI_API_KEY:
    try:
        from google import genai

        gemini_client = genai.Client(api_key=GEMINI_API_KEY)

        # Monkey-patch generate_content so EVERY call site — including ones
        # we forgot to migrate to gemini_generate() — hits the cap.
        _orig_generate_content = gemini_client.models.generate_content

        def _guarded_generate_content(*args, **kwargs):
            contents = kwargs.get("contents")
            if contents is None and len(args) >= 2:
                contents = args[1]  # (model, contents, ...)
            size = 0
            if contents is not None:
                if isinstance(contents, str):
                    size = len(contents)
                else:
                    try:
                        size = len(repr(contents))
                    except Exception:
                        size = 0
            if size > GEMINI_PROMPT_MAX_CHARS:
                raise GeminiPromptTooLarge(
                    f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
                )
            return _orig_generate_content(*args, **kwargs)

        gemini_client.models.generate_content = _guarded_generate_content
    except Exception as exc:
        log.warning("Failed to initialise Gemini client: %s", exc)
        gemini_client = None


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def _gemini_prompt_len(contents) -> int:
    """Best-effort character count for a Gemini ``contents`` argument."""
    if contents is None:
        return 0
    if isinstance(contents, str):
        return len(contents)
    try:
        return len(repr(contents))
    except Exception:
        return 0


def gemini_generate(contents, *, model: str = "gemini-3.0-flash", **kwargs):
    """Single chokepoint for Gemini calls.

    Raises ``GeminiPromptTooLarge`` if the rough size of *contents* exceeds
    ``GEMINI_PROMPT_MAX_CHARS``.
    """
    if not gemini_client:
        raise RuntimeError(
            "Gemini client not configured (missing GEMINI_API_KEY)"
        )
    size = _gemini_prompt_len(contents)
    if size > GEMINI_PROMPT_MAX_CHARS:
        raise GeminiPromptTooLarge(
            f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
        )
    return gemini_client.models.generate_content(
        model=model, contents=contents, **kwargs
    )


def get_ai_service_config(user) -> tuple[str, float]:
    """Return ``(model_name, temperature)`` based on user tier."""
    return "gemini-3.0-flash", 0.4
