"""
AI Service — single entry point for all Gemini API calls.

Consolidates direct gemini_client calls previously scattered across:
  - blueprints/api.py          (ai_insight, assistant_query)
  - blueprints/parent.py       (parent_dashboard narrative)
  - blueprints/teacher_api.py  (dispatch_monthly_reports narrative)
  - blueprints/teacher_content.py (generate_ai_quiz, generate_ai_questions,
                                    regenerate_single_question)

All credit checking and deduction happen here. Routes call safe_commit()
after this module deducts credits so the deduction is committed with their
own transaction (avoids a separate commit inside the service).
"""
from __future__ import annotations

import logging
from typing import Generator, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class AIUnavailableError(RuntimeError):
    """gemini_client not configured (GEMINI_API_KEY missing)."""


class InsufficientCreditsError(ValueError):
    """User lacks enough AI credits for the requested operation."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_client():
    """Return app-level gemini_client or raise AIUnavailableError."""
    from app import gemini_client  # imported lazily to avoid circular import
    if gemini_client is None:
        raise AIUnavailableError(
            "AI not configured. Set GEMINI_API_KEY to enable AI features."
        )
    return gemini_client


def _resolve_model_and_temp(
    user,
    model_override: Optional[str],
    temperature_override: Optional[float],
    default_model: str,
    default_temp: float,
) -> tuple[str, float]:
    """
    Resolve model and temperature with this priority:
    1. Explicit caller overrides
    2. Per-user config via get_ai_service_config(user)
    3. Supplied defaults
    """
    cfg_model: Optional[str] = None
    cfg_temp: Optional[float] = None

    if user is not None:
        try:
            from app import get_ai_service_config
            cfg_model, cfg_temp = get_ai_service_config(user)
        except Exception:
            pass

    model = model_override or cfg_model or default_model
    temp = (
        temperature_override
        if temperature_override is not None
        else (cfg_temp if cfg_temp is not None else default_temp)
    )
    return model, temp


def _check_credits(user, credits: int) -> None:
    """Raise InsufficientCreditsError if user has fewer credits than required."""
    if credits <= 0 or user is None:
        return
    if user.ai_credits is not None and user.ai_credits < credits:
        raise InsufficientCreditsError(
            "You have used all your AI credits. "
            "Please upgrade your plan to continue using AI features."
        )


def _deduct_credits(user, credits: int) -> None:
    """
    Subtract credits from user.ai_credits in-place (best-effort).

    Caller must safe_commit() to persist. Does not raise on failure.
    """
    if credits <= 0 or user is None:
        return
    if user.ai_credits is not None:
        user.ai_credits = max(0, user.ai_credits - credits)


# ---------------------------------------------------------------------------
# Public API — non-streaming
# ---------------------------------------------------------------------------

def call_gemini(
    user,
    prompt: str,
    *,
    credits: int = 0,
    model_override: Optional[str] = None,
    temperature: Optional[float] = None,
    system_instruction: Optional[str] = None,
    response_mime_type: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    default_model: str = "gemini-2.5-flash",
    default_temp: float = 0.4,
) -> str:
    """
    Make a single non-streaming Gemini call.

    Args:
        user:               Flask-Login user. Pass None to skip per-user config
                            and credit logic (e.g. background jobs).
        prompt:             Content prompt sent to the model.
        credits:            Credits to check before and deduct after success.
                            0 = no credit logic.
        model_override:     Force a specific model, bypassing get_ai_service_config.
        temperature:        Override temperature from per-user config.
        system_instruction: Optional system prompt / persona.
        response_mime_type: e.g. "application/json" for structured JSON output.
        max_output_tokens:  Cap output length.
        default_model:      Fallback model if get_ai_service_config returns None.
        default_temp:       Fallback temperature.

    Returns:
        Stripped response text.

    Raises:
        AIUnavailableError:      gemini_client not initialised.
        InsufficientCreditsError: user lacks required credits.
        Exception:               Gemini API errors propagate for caller to log.
    """
    import google.genai.types as genai_types

    _check_credits(user, credits)
    client = _get_client()

    model, temp = _resolve_model_and_temp(
        user, model_override, temperature,
        default_model=default_model,
        default_temp=default_temp,
    )

    config_kwargs: dict = {"temperature": temp}
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction
    if response_mime_type:
        config_kwargs["response_mime_type"] = response_mime_type
    if max_output_tokens:
        config_kwargs["max_output_tokens"] = max_output_tokens

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=genai_types.GenerateContentConfig(**config_kwargs),
    )

    text = response.text.strip()
    _deduct_credits(user, credits)
    return text


# ---------------------------------------------------------------------------
# Public API — streaming
# ---------------------------------------------------------------------------

def stream_gemini(
    prompt: str,
    *,
    model: str = "gemini-2.5-flash",
    temperature: float = 0.5,
    system_instruction: Optional[str] = None,
    max_output_tokens: int = 600,
) -> Generator[str, None, None]:
    """
    Streaming Gemini call for real-time text output (platform assistant).

    No user arg, no credit deduction — chat/assistant flows only.

    Args:
        prompt:             Content prompt.
        model:              Gemini model identifier.
        temperature:        Sampling temperature.
        system_instruction: Optional system prompt.
        max_output_tokens:  Cap output length.

    Yields:
        Text chunks as they arrive from the API.

    Raises:
        AIUnavailableError: gemini_client not initialised.
        Exception:          Gemini API errors propagate for caller to log.
    """
    import google.genai.types as genai_types

    client = _get_client()

    config_kwargs: dict = {
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
    }
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction

    response_stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=genai_types.GenerateContentConfig(**config_kwargs),
    )
    for chunk in response_stream:
        if chunk.text:
            yield chunk.text
