import os
import google.generativeai as genai

_api_key = os.environ.get("GEMINI_API_KEY")
if _api_key:
    genai.configure(api_key=_api_key)


def get_ai_config() -> tuple[str, float]:
    """Return (model_name, temperature) based on AI_TIER env var."""
    if os.environ.get("AI_TIER", "trial") == "pro":
        return "gemini-1.5-pro", 0.2
    return "gemini-1.5-flash", 0.7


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
