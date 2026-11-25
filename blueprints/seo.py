"""
SEO Blueprint for TutorTrack AI.
Serves search crawler endpoints (/robots.txt and /sitemap.xml) to maximize
search visibility, eliminate crawl 404s, and protect authenticated routes.
"""
from datetime import datetime, timezone
from flask import Blueprint, Response, request

bp = Blueprint('seo', __name__)

BASE_URL = "https://thetutortrack.com"

# Public indexable routes with crawl frequency and relative SEO priority
PUBLIC_PAGES = [
    {"loc": "/", "changefreq": "weekly", "priority": "1.0"},
    {"loc": "/pricing", "changefreq": "weekly", "priority": "0.9"},
    {"loc": "/contact", "changefreq": "monthly", "priority": "0.8"},
    {"loc": "/support", "changefreq": "monthly", "priority": "0.7"},
    {"loc": "/login", "changefreq": "monthly", "priority": "0.7"},
    {"loc": "/signup", "changefreq": "monthly", "priority": "0.7"},
    {"loc": "/privacy", "changefreq": "yearly", "priority": "0.5"},
    {"loc": "/terms", "changefreq": "yearly", "priority": "0.5"},
    {"loc": "/refund", "changefreq": "yearly", "priority": "0.5"},
]


@bp.route('/robots.txt', methods=['GET'])
def robots_txt():
    """Serve robots.txt allowing public pages and disallowing private app workspaces."""
    robots_content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /static/\n"
        "Disallow: /dashboard\n"
        "Disallow: /teacher/\n"
        "Disallow: /student/\n"
        "Disallow: /parent/\n"
        "Disallow: /institute/\n"
        "Disallow: /batch/\n"
        "Disallow: /class/\n"
        "Disallow: /session/\n"
        "Disallow: /ledger\n"
        "Disallow: /settings\n"
        "Disallow: /api/\n"
        "Disallow: /auth/google\n"
        "Disallow: /portal/p/\n"
        "Disallow: /reset-password/\n"
        "Disallow: /billing\n"
        "\n"
        f"Sitemap: {BASE_URL}/sitemap.xml\n"
    )
    resp = Response(robots_content, mimetype="text/plain")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@bp.route('/sitemap.xml', methods=['GET'])
def sitemap_xml():
    """Generate dynamic XML sitemap conforming to sitemaps.org protocol."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    
    for page in PUBLIC_PAGES:
        url = f"{BASE_URL}{page['loc']}"
        xml_lines.append("  <url>")
        xml_lines.append(f"    <loc>{url}</loc>")
        xml_lines.append(f"    <lastmod>{today}</lastmod>")
        xml_lines.append(f"    <changefreq>{page['changefreq']}</changefreq>")
        xml_lines.append(f"    <priority>{page['priority']}</priority>")
        xml_lines.append("  </url>")
        
    xml_lines.append("</urlset>")
    
    sitemap_content = "\n".join(xml_lines)
    resp = Response(sitemap_content, mimetype="application/xml")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp
