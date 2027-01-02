"""The business-profile script sends the right Meta calls (no network)."""
import importlib.util
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        "wbp", os.path.join(ROOT, "scripts", "whatsapp_business_profile.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def wbp(monkeypatch):
    monkeypatch.setenv("PHONE_NUMBER_ID", "1580831861771523")
    monkeypatch.setenv("META_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("META_API_VERSION", "v22.0")
    mod = _load()
    calls = []

    def fake_call(method, url, token, body=None, headers=None, auth="Bearer"):
        calls.append({"method": method, "url": url, "body": body, "headers": headers, "auth": auth})
        if "/uploads?" in url:
            return {"id": "upload:abc"}
        if "upload:abc" in url:
            return {"h": "HANDLE123"}
        return {"success": True}

    monkeypatch.setattr(mod, "_call", fake_call)
    return mod, calls


def test_profile_uploads_logo_then_sets_profile(wbp):
    mod, calls = wbp
    mod.main(["profile", "--app-id", "1530357729223369"])
    assert "/1530357729223369/uploads?" in calls[0]["url"]
    assert "file_type=image%2Fpng" in calls[0]["url"]
    assert calls[1]["auth"] == "OAuth" and calls[1]["headers"] == {"file_offset": "0"}
    assert isinstance(calls[1]["body"], bytes) and len(calls[1]["body"]) > 1000
    profile = calls[2]
    assert profile["url"].endswith("/1580831861771523/whatsapp_business_profile")
    assert profile["body"]["profile_picture_handle"] == "HANDLE123"
    assert profile["body"]["vertical"] == "EDU"
    assert len(profile["body"]["about"]) <= 139
    assert len(profile["body"]["description"]) <= 512


def test_request_name_and_register(wbp):
    mod, calls = wbp
    mod.main(["request-name", "TheTutorTrack"])
    assert calls[0]["url"].endswith("/1580831861771523?new_display_name=TheTutorTrack")
    mod.main(["register", "--pin", "123456"])
    assert calls[1]["url"].endswith("/1580831861771523/register")
    assert calls[1]["body"] == {"messaging_product": "whatsapp", "pin": "123456"}
    json.dumps(calls[1]["body"])


def test_profile_needs_app_id(wbp):
    mod, _ = wbp
    with pytest.raises(SystemExit):
        mod.main(["profile", "--app-id", ""])
