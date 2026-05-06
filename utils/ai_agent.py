import os
import google.genai as genai

_api_key = os.environ.get("GEMINI_API_KEY")
if _api_key:
    genai.configure(api_key=_api_key)


def get_ai_config() -> tuple[str, float]:
    """Return (model_name, temperature) based on AI_TIER env var."""
    return "gemini-2.5-flash", 0.7


def draft_parent_update(
    student_name: str,
    exam_name: str,
    score: float,
    total_marks: int,
    topic: str,
) -> str:
    """Return a drafted parent message for the given score, or '' on failure."""
    if not _api_key:
        return ""

    # HIGH [S12]: Add input length validation to prevent prompt injection or cost spikes
    student_name = (student_name or "Student")[:50]
    exam_name = (exam_name or "Assessment")[:100]
    topic = (topic or "General")[:100]

    prompt = (
        f"You are an empathetic tuition assistant. A student named {student_name} scored "
        f"{score}/{total_marks} in a {topic} test called {exam_name}. "
        f"If the score is below 60%, draft a supportive message for the parent suggesting a "
        f"10-minute feedback call. If the score is high, draft a congratulatory note. "
        f"Keep it under 50 words. Format: Plain Text."
    )

    model_name, temperature = get_ai_config()
    try:
        model = genai.GenerativeModel(
            model_name,
            generation_config={"temperature": temperature},
        )
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception:
        return ""
