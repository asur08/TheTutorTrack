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
import os
import time
from typing import Generator, Optional

logger = logging.getLogger(__name__)

# --- Resilience tuning (env-overridable) -----------------------------------
# Per-model retry count for transient errors (503/429). Total worst case is
# bounded well under gunicorn's 120s timeout: 2 models x 2 attempts x 30s cap.
MAX_RETRIES_PER_MODEL = int(os.environ.get("GEMINI_MAX_RETRIES", "2"))
RETRY_BASE_DELAY_SECONDS = float(os.environ.get("GEMINI_RETRY_BASE_DELAY", "1.0"))
REQUEST_TIMEOUT_MS = int(os.environ.get("GEMINI_REQUEST_TIMEOUT_MS", "30000"))
# Models tried after the resolved primary model fails all retries.
FALLBACK_MODELS = [
    m.strip()
    for m in os.environ.get("GEMINI_FALLBACK_MODELS", "gemini-2.0-flash").split(",")
    if m.strip()
]


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class AIUnavailableError(RuntimeError):
    """gemini_client not configured (GEMINI_API_KEY missing)."""


class InsufficientCreditsError(ValueError):
    """User lacks enough AI credits for the requested operation."""


class AIResponseError(RuntimeError):
    """Gemini returned a blocked, empty, or otherwise unusable response."""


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
    default_model: Optional[str],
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

    if not default_model:
        from app.config import GEMINI_MODEL
        default_model = GEMINI_MODEL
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


def _reserve_credits(user, credits: int) -> bool:
    """Atomically take *credits* from the user before calling the AI (SEC-M5).

    A single UPDATE ... WHERE ai_credits >= credits means parallel requests can
    no longer each pass the balance check and overspend. Returns True when
    credits were reserved (so they can be refunded if the AI call fails).
    ai_credits of NULL means an unlimited plan and is left alone.
    """
    if credits <= 0 or user is None or getattr(user, "id", None) is None:
        return False
    if user.ai_credits is None:
        return False
    from sqlalchemy import update
    from app.extensions import db
    from app.models.user import User
    result = db.session.execute(
        update(User)
        .where(User.id == user.id, User.ai_credits >= credits)
        .values(ai_credits=User.ai_credits - credits)
        .execution_options(synchronize_session="fetch")
    )
    if not result.rowcount:
        raise InsufficientCreditsError(
            "You have used all your AI credits. "
            "Please upgrade your plan to continue using AI features."
        )
    return True


def _refund_credits(user, credits: int) -> None:
    from sqlalchemy import update
    from app.extensions import db
    from app.models.user import User
    try:
        db.session.execute(
            update(User).where(User.id == user.id)
            .values(ai_credits=User.ai_credits + credits)
            .execution_options(synchronize_session="fetch")
        )
    except Exception:  # pragma: no cover - refund is best effort
        db.session.rollback()


def _deduct_credits(user, credits: int) -> None:
    """
    Subtract credits from user.ai_credits in-place (best-effort).

    Caller must safe_commit() to persist. Does not raise on failure.
    """
    if credits <= 0 or user is None:
        return
    if user.ai_credits is not None:
        user.ai_credits = max(0, user.ai_credits - credits)


def _is_transient_error(exc: Exception) -> bool:
    """Detect overload/quota/timeout errors worth retrying or falling back on.

    The google-genai SDK does not expose structured error codes reliably,
    so keyword-match the message.
    """
    msg = str(exc).lower()
    return any(
        kw in msg
        for kw in (
            "503", "429", "500", "unavailable", "resource_exhausted",
            "overloaded", "too many requests", "quota", "deadline",
            "timeout", "timed out", "internal error",
        )
    )


def _extract_text(response) -> str:
    """Validate a Gemini response and return its text.

    Raises AIResponseError when the prompt or response was blocked by
    safety filters or the model returned no usable candidates —
    `response.text` is None in those cases and `.strip()` would raise
    an opaque AttributeError.
    """
    text = getattr(response, "text", None)
    if text:
        return text.strip()

    feedback = getattr(response, "prompt_feedback", None)
    block_reason = getattr(feedback, "block_reason", None)
    if block_reason:
        raise AIResponseError(f"Prompt blocked by safety filter: {block_reason}")

    candidates = getattr(response, "candidates", None) or []
    finish_reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    raise AIResponseError(
        f"Gemini returned empty response (finish_reason={finish_reason})"
    )


def _model_chain(primary: str) -> list[str]:
    """Primary model first, then configured fallbacks (deduplicated)."""
    return [primary] + [m for m in FALLBACK_MODELS if m != primary]


def _generate_with_resilience(client, *, model: str, prompt: str, config,
                              deadline: Optional[float] = None) -> str:
    """generate_content with per-model retries and a model fallback chain.

    Transient failures (503/429/timeouts) retry with backoff, then move to
    the next model. Safety blocks raise AIResponseError immediately —
    another model will not unblock filtered content.
    """
    last_error: Optional[Exception] = None
    for candidate_model in _model_chain(model):
        for attempt in range(MAX_RETRIES_PER_MODEL):
            # B5: a caller with a time budget (a web request that must answer
            # before the server's 45s limit) gets no new attempt once it is
            # spent, instead of retrying and falling back for minutes.
            if deadline is not None and time.monotonic() >= deadline:
                raise AIResponseError(
                    f"Gemini time budget spent. Last error: {last_error}"
                )
            try:
                response = client.models.generate_content(
                    model=candidate_model,
                    contents=prompt,
                    config=config,
                )
                return _extract_text(response)
            except AIResponseError as exc:
                block = "blocked by safety filter" in str(exc)
                logger.warning(
                    "Gemini unusable response from %s (attempt %d): %s",
                    candidate_model, attempt + 1, exc,
                )
                if block:
                    raise
                last_error = exc
                break  # empty response: try next model, don't re-spend retries
            except ValueError:
                # Deterministic caller error (e.g. GeminiPromptTooLarge from the
                # app-level guard) — retrying or switching models cannot help.
                raise
            except Exception as exc:
                last_error = exc
                if _is_transient_error(exc) and attempt < MAX_RETRIES_PER_MODEL - 1:
                    delay = RETRY_BASE_DELAY_SECONDS * (2 ** attempt)
                    logger.warning(
                        "Gemini transient error on %s (attempt %d), retrying in %.1fs: %s",
                        candidate_model, attempt + 1, delay, exc,
                    )
                    time.sleep(delay)
                    continue
                logger.warning(
                    "Gemini error on %s (attempt %d), moving to next model: %s",
                    candidate_model, attempt + 1, exc,
                )
                break
    raise AIResponseError(f"All Gemini models failed. Last error: {last_error}")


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
    default_model: Optional[str] = None,
    default_temp: float = 0.4,
    deadline: Optional[float] = None,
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
        deadline:           time.monotonic() value after which no new attempt
                            starts; each attempt's timeout is cut to fit.

    Returns:
        Stripped response text.

    Raises:
        AIUnavailableError:      gemini_client not initialised.
        InsufficientCreditsError: user lacks required credits.
        Exception:               Gemini API errors propagate for caller to log.
    """
    import google.genai.types as genai_types
    from app.gemini import check_prompt_size, default_safety_settings

    check_prompt_size(prompt)  # replaces the old client monkeypatch (S12)
    _check_credits(user, credits)
    client = _get_client()
    reserved = _reserve_credits(user, credits)

    model, temp = _resolve_model_and_temp(
        user, model_override, temperature,
        default_model=default_model,
        default_temp=default_temp,
    )

    timeout_ms = REQUEST_TIMEOUT_MS
    if deadline is not None:
        timeout_ms = max(1000, min(timeout_ms, int((deadline - time.monotonic()) * 1000)))
    config_kwargs: dict = {
        "temperature": temp,
        "http_options": genai_types.HttpOptions(timeout=timeout_ms),
        "safety_settings": default_safety_settings(),
    }
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction
    if response_mime_type:
        config_kwargs["response_mime_type"] = response_mime_type
    if max_output_tokens:
        config_kwargs["max_output_tokens"] = max_output_tokens

    try:
        text = _generate_with_resilience(
            client,
            model=model,
            prompt=prompt,
            config=genai_types.GenerateContentConfig(**config_kwargs),
            deadline=deadline,
        )
    except Exception:
        if reserved:
            _refund_credits(user, credits)
        raise
    if not reserved:
        _deduct_credits(user, credits)
    return text


# ---------------------------------------------------------------------------
# Public API — streaming
# ---------------------------------------------------------------------------

def stream_gemini(
    prompt: str,
    *,
    model: Optional[str] = None,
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

    from app.gemini import check_prompt_size, default_safety_settings

    check_prompt_size(prompt)
    config_kwargs: dict = {
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "http_options": genai_types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
        "safety_settings": default_safety_settings(),
    }
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction

    if not model:
        from app.config import GEMINI_MODEL
        model = GEMINI_MODEL
    response_stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=genai_types.GenerateContentConfig(**config_kwargs),
    )
    for chunk in response_stream:
        if chunk.text:
            yield chunk.text
