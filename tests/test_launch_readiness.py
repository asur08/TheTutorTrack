"""
Launch-readiness tests covering:
- Google Search Console verification meta tag config & rendering
- OG URL / OG image & favicon / PWA icon asset integrity
- Public-page internal links and static asset references (no 404s/500s)
- PostHog conversion event queuing, single-drain rendering, and student DPDP isolation
"""
import json
import os
import re


PUBLIC_ROUTES = [
    "/",
    "/pricing",
    "/contact",
    "/support",
    "/login",
    "/signup",
    "/privacy",
    "/terms",
    "/refund",
]


def test_google_site_verification_meta_tag(client, app):
    """GOOGLE_SITE_VERIFICATION renders meta tag on public/auth templates when configured."""
    app.config["GOOGLE_SITE_VERIFICATION"] = None
    for route in ("/", "/login"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert b'name="google-site-verification"' not in resp.data

    app.config["GOOGLE_SITE_VERIFICATION"] = "gsc-test-verification-token-123"
    try:
        for route in ("/", "/login"):
            resp = client.get(route)
            assert resp.status_code == 200
            html = resp.data.decode("utf-8")
            assert '<meta name="google-site-verification" content="gsc-test-verification-token-123"/>' in html
    finally:
        app.config["GOOGLE_SITE_VERIFICATION"] = None


def test_required_seo_and_pwa_icons_exist_and_serve(client):
    """Favicon, manifest icons, and OG/offline icons exist on disk and return HTTP 200."""
    required_files = [
        "static/favicon.ico",
        "static/images/icon-192x192.webp",
        "static/images/icon-512x512.webp",
        "static/images/logo_v9_orange.png",
    ]
    for path in required_files:
        assert os.path.exists(path), f"Missing required static asset: {path}"
        resp = client.get(f"/{path}")
        assert resp.status_code == 200, f"GET /{path} returned {resp.status_code}"

    manifest_resp = client.get("/static/manifest.json")
    assert manifest_resp.status_code == 200
    manifest = json.loads(manifest_resp.data.decode("utf-8"))
    for icon in manifest.get("icons", []):
        src = icon.get("src", "")
        if src.startswith("/"):
            assert client.get(src).status_code == 200, f"Manifest icon {src} failed"


def test_dashboard_og_url_matches_canonical_domain(client, db):
    """Authenticated base.html pages must emit non-www canonical og:url and valid og:image."""
    from werkzeug.security import generate_password_hash
    from app import User

    teacher = User(
        username="og_check_teacher@test.com",
        password_hash=generate_password_hash("StrongPass!123"),
        role="teacher",
        is_verified=True,
        is_approved=True,
        has_completed_profile_onboarding=True,
    )
    db.session.add(teacher)
    db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(teacher.id)

    resp = client.get("/teacher/dashboard")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'property="og:url" content="https://thetutortrack.com/teacher/dashboard"' in html
    assert "https://www.thetutortrack.com" not in html
    assert 'property="og:image" content="https://thetutortrack.com/static/images/icon-512x512.webp"' in html


def test_public_pages_internal_links_and_assets_no_broken_targets(client):
    """All internal <a href> and <img src> targets on public pages must resolve cleanly."""
    href_re = re.compile(r'<a\b[^>]*\bhref=["\']([^"\']+)["\']', re.IGNORECASE)
    src_re = re.compile(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)

    checked_paths: dict[str, int] = {}

    for route in PUBLIC_ROUTES:
        resp = client.get(route)
        assert resp.status_code == 200, f"Public route {route} returned {resp.status_code}"
        html = resp.data.decode("utf-8")

        targets = href_re.findall(html) + src_re.findall(html)
        for target in targets:
            if not target.startswith("/") or target.startswith("//"):
                continue
            # Strip fragment for HTTP check
            path_only = target.split("#", 1)[0] or "/"
            if path_only not in checked_paths:
                r = client.get(path_only, follow_redirects=False)
                checked_paths[path_only] = r.status_code
            status = checked_paths[path_only]
            assert status < 400, f"Broken internal reference {target!r} found on {route} (HTTP {status})"


def test_posthog_conversion_queue_and_dpdp_isolation(client, db, app):
    """PostHog conversion events queue across redirects, drain once, and never load on student portal."""
    from werkzeug.security import generate_password_hash
    from app import User

    app.config["POSTHOG_KEY"] = "phc_test_key_for_ci"
    try:
        # 1. Signup -> Verify queues signup_started & signup_completed and drains on login render
        signup_resp = client.post(
            "/signup",
            data={
                "username": "conv_teacher@test.com",
                "password": "ValidPassword123!",
                "role": "teacher",
                "display_name": "Conversion Teacher",
            },
            follow_redirects=False,
        )
        assert signup_resp.status_code == 302
        verify_location = signup_resp.headers["Location"]
        verify_resp = client.get(verify_location)
        assert verify_resp.status_code == 200
        verify_html = verify_resp.data.decode("utf-8")
        assert '"signup_started"' in verify_html

        # Second render should NOT re-emit drained event
        verify_resp_2 = client.get(verify_location)
        assert '"signup_started"' not in verify_resp_2.data.decode("utf-8")

        teacher = User.query.filter_by(username="conv_teacher@test.com").first()
        assert teacher is not None

        otp_resp = client.post(
            f"/verify/{teacher.id}",
            data={"otp": teacher.otp_code},
            follow_redirects=True,
        )
        assert otp_resp.status_code == 200
        otp_html = otp_resp.data.decode("utf-8")
        assert '"signup_completed"' in otp_html

        # 2. Student portal (base_student.html) must NOT render PostHog script (DPDP compliance)
        student = User(
            username="dpdp_student@test.com",
            password_hash=generate_password_hash("StrongPass!123"),
            role="student",
            is_verified=True,
            is_approved=True,
        )
        db.session.add(student)
        db.session.commit()
        student_client = app.test_client()
        login_resp = student_client.post(
            "/login",
            data={"username": "dpdp_student@test.com", "password": "StrongPass!123"},
            follow_redirects=False,
        )
        assert login_resp.status_code == 302

        student_resp = student_client.get("/student-dashboard", follow_redirects=False)
        assert student_resp.status_code == 200
        assert b"posthog.init(" not in student_resp.data
    finally:
        app.config["POSTHOG_KEY"] = None


def test_favicon_is_lightweight_and_stale_public_robots_removed(client):
    """GET /favicon.ico serves compact ICO (not 5MB logo_v7.png) and stale public/robots.txt is gone."""
    assert not os.path.exists("public/robots.txt")
    resp = client.get("/favicon.ico")
    assert resp.status_code == 200
    assert "image/" in resp.content_type
    assert len(resp.data) < 50_000, f"/favicon.ico payload too large: {len(resp.data)} bytes"


def test_social_same_as_and_posthog_csp(client, app):
    """SOCIAL_SAME_AS populates JSON-LD sameAs and footer links; CSP connect-src allows us-assets.i.posthog.com."""
    app.config["SOCIAL_SAME_AS"] = (
        "https://www.linkedin.com/company/thetutortrack, "
        "https://www.instagram.com/thetutortrack"
    )
    try:
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.data.decode("utf-8")
        assert "https://www.linkedin.com/company/thetutortrack" in html
        assert "https://www.instagram.com/thetutortrack" in html
        csp = resp.headers.get("Content-Security-Policy", "")
        assert "https://us-assets.i.posthog.com" in csp
    finally:
        app.config["SOCIAL_SAME_AS"] = None
