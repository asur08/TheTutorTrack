"""
S12: Gemini prompt length cap.
"""
import pytest


def test_gemini_cap_constant_set(app):
    import app as a
    assert isinstance(a.GEMINI_PROMPT_MAX_CHARS, int)
    assert 1000 <= a.GEMINI_PROMPT_MAX_CHARS <= 200000


def test_gemini_helper_rejects_oversized_prompt(app):
    import app as a
    if a.gemini_client is None:
        pytest.skip('Gemini client not configured in test env')

    big = 'x' * (a.GEMINI_PROMPT_MAX_CHARS + 1)
    with pytest.raises(a.GeminiPromptTooLarge):
        a.gemini_generate(big)


def test_ai_service_rejects_oversized(app):
    # The client monkeypatch was replaced by an explicit cap check in
    # services.ai_service (the canonical call path) — see app/gemini.py.
    import app as a
    from services.ai_service import call_gemini

    big = 'x' * (a.GEMINI_PROMPT_MAX_CHARS + 1)
    with pytest.raises(a.GeminiPromptTooLarge):
        call_gemini(None, big)
