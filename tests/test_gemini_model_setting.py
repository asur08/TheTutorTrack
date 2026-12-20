"""One setting picks the Gemini model everywhere (audit point 17)."""
import pathlib
import re


def test_resolution_uses_the_setting(monkeypatch):
    import app.config as cfg
    from services.ai_service import _resolve_model_and_temp

    monkeypatch.setattr(cfg, "GEMINI_MODEL", "gemini-test-model")
    model, _ = _resolve_model_and_temp(None, None, None, default_model=None, default_temp=0.4)
    assert model == "gemini-test-model"


def test_helpers_config_uses_the_setting(monkeypatch):
    import app.config as cfg
    from app.helpers import get_ai_service_config

    monkeypatch.setattr(cfg, "GEMINI_MODEL", "gemini-test-model")
    assert get_ai_service_config(object())[0] == "gemini-test-model"


def test_no_hard_coded_models_in_app_code():
    root = pathlib.Path(__file__).resolve().parents[1]
    offenders = []
    for folder in ("app", "blueprints", "services", "utils"):
        for f in (root / folder).rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            for m in re.finditer(r"[\"']gemini-\d[^\"']*[\"']", text):
                if f.name == "config.py" or "FALLBACK" in text[max(0, m.start() - 80):m.start()]:
                    continue
                offenders.append(f"{f.relative_to(root)}: {m.group(0)}")
    assert not offenders, offenders
