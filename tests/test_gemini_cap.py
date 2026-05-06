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


def test_gemini_monkeypatch_rejects_oversized(app):
    import app as a
    if a.gemini_client is None:
        pytest.skip('Gemini client not configured in test env')

    big = 'x' * (a.GEMINI_PROMPT_MAX_CHARS + 1)
    with pytest.raises(a.GeminiPromptTooLarge):
        a.gemini_client.models.generate_content(
            model='gemini-2.0-flash',
            contents=big,
        )
