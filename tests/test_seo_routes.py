"""
Unit and integration tests for technical SEO, sitemap.xml, robots.txt,
canonical tags, meta descriptions, heading structure, and JSON-LD schema.
"""
import re


def test_robots_txt(client):
    """Verify /robots.txt serves valid directives for search crawlers."""
    resp = client.get('/robots.txt')
    assert resp.status_code == 200
    assert 'text/plain' in resp.content_type
    content = resp.data.decode('utf-8')
    assert 'User-agent: *' in content
    assert 'Allow: /' in content
    assert 'Disallow: /dashboard' in content
    assert 'Disallow: /teacher/' in content
    assert 'Disallow: /api/' in content
    assert 'Sitemap: https://thetutortrack.com/sitemap.xml' in content


def test_sitemap_xml(client):
    """Verify /sitemap.xml generates a valid XML sitemap with all public routes."""
    resp = client.get('/sitemap.xml')
    assert resp.status_code == 200
    assert 'xml' in resp.content_type
    content = resp.data.decode('utf-8')
    assert '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' in content
    
    expected_pages = [
        "https://thetutortrack.com/",
        "https://thetutortrack.com/pricing",
        "https://thetutortrack.com/contact",
        "https://thetutortrack.com/support",
        "https://thetutortrack.com/privacy",
        "https://thetutortrack.com/terms",
        "https://thetutortrack.com/refund",
    ]
    for url in expected_pages:
        assert f"<loc>{url}</loc>" in content
    assert "<changefreq>" in content
    assert "<priority>" in content
    # Forms, not pages people search for.
    assert "<loc>https://thetutortrack.com/login</loc>" not in content
    assert "<loc>https://thetutortrack.com/signup</loc>" not in content
    # A date that always reads "today" teaches Google to ignore it.
    assert "<lastmod>" not in content


def test_public_pages_canonical_and_meta(client):
    """Verify all public indexable pages render canonical links and meta descriptions."""
    routes_to_test = [
        '/',
        '/pricing',
        '/login',
        '/signup',
        '/contact',
        '/privacy',
        '/terms',
        '/refund',
    ]
    
    for route in routes_to_test:
        resp = client.get(route)
        assert resp.status_code == 200, f"Route {route} failed with status {resp.status_code}"
        html = resp.data.decode('utf-8')
        
        # Check canonical tag
        expected_canonical = f'https://thetutortrack.com{route}'
        assert '<link rel="canonical"' in html, f"Missing canonical tag on {route}"
        assert expected_canonical in html, f"Expected canonical URL {expected_canonical} missing on {route}"
        
        # Check meta description
        assert '<meta name="description"' in html, f"Missing meta description on {route}"
        
        # Check that page is server-rendered with content (SSR)
        assert len(html) > 500, f"HTML payload on {route} is suspiciously small for SSR"


def test_public_pages_single_h1(client):
    """Ensure exactly one <h1> heading per public page for SEO semantics."""
    routes_to_test = [
        '/',
        '/pricing',
        '/login',
        '/signup',
        '/contact',
        '/privacy',
        '/terms',
        '/refund',
    ]
    
    for route in routes_to_test:
        resp = client.get(route)
        assert resp.status_code == 200
        html = resp.data.decode('utf-8')
        h1_matches = re.findall(r'<h1\b[^>]*>', html, flags=re.IGNORECASE)
        assert len(h1_matches) == 1, f"Expected exactly 1 <h1> on {route}, got {len(h1_matches)}"


def test_json_ld_schemas(client):
    """Verify structured data schemas (FAQPage, BreadcrumbList, Organization) are rendered."""
    # Landing page schema
    resp_home = client.get('/')
    assert resp_home.status_code == 200
    home_html = resp_home.data.decode('utf-8')
    assert '"@type": "Organization"' in home_html
    assert '"@type": "FAQPage"' in home_html
    assert '"@type": "SoftwareApplication"' in home_html
    
    # Pricing page schema
    resp_pricing = client.get('/pricing')
    assert resp_pricing.status_code == 200
    pricing_html = resp_pricing.data.decode('utf-8')
    assert '"@type": "BreadcrumbList"' in pricing_html
    assert '"@type": "FAQPage"' in pricing_html
    from app.free_period import free_offer
    assert free_offer()['question'] in pricing_html
    
    # Contact page schema
    resp_contact = client.get('/contact')
    assert resp_contact.status_code == 200
    contact_html = resp_contact.data.decode('utf-8')
    assert '"@type": "BreadcrumbList"' in contact_html


def test_landing_title_and_single_description(client):
    """The home page names what tutors search for and has one description."""
    html = client.get('/').data.decode('utf-8')
    title = re.search(r'<title>(.*?)</title>', html, flags=re.S).group(1)
    assert 'Tuition Management App' in title
    assert len(title) <= 65
    assert html.count('<meta name="description"') == 1
    h1 = re.search(r'<h1\b[^>]*>(.*?)</h1>', html, flags=re.S).group(1)
    assert 'Tuition management app' in h1


def test_landing_faq_schema_matches_visible_questions(client):
    """Every question in the FAQPage JSON-LD is also shown on the page."""
    import json

    html = client.get('/').data.decode('utf-8')
    blocks = re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, flags=re.S)
    graph = json.loads(blocks[0])['@graph']
    faq = next(item for item in graph if item['@type'] == 'FAQPage')
    visible = re.sub(r'<script\b.*?</script>', '', html, flags=re.S)
    assert faq['mainEntity'], 'FAQPage has no questions'
    for q in faq['mainEntity']:
        assert f"<summary>{q['name']}</summary>" in visible


def test_landing_schema_uses_main_address(client):
    html = client.get('/').data.decode('utf-8')
    assert 'www.thetutortrack.com' not in html


def test_share_image_is_a_real_wide_picture(client):
    """Shared links show a 1200x630 picture, not the square logo."""
    import struct

    html = client.get('/').data.decode('utf-8')
    assert 'property="og:image" content="https://thetutortrack.com/static/images/og-share.png"' in html
    resp = client.get('/static/images/og-share.png')
    assert resp.status_code == 200
    data = resp.data
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    width, height = struct.unpack('>II', data[16:24])
    assert (width, height) == (1200, 630)


def test_www_public_pages_redirect_to_main_address(client):
    resp = client.get('/pricing?ref=abc', base_url='https://www.thetutortrack.com')
    assert resp.status_code == 301
    assert resp.headers['Location'] == 'https://thetutortrack.com/pricing?ref=abc'
    resp = client.get('/', base_url='https://www.thetutortrack.com')
    assert resp.status_code == 301
    assert resp.headers['Location'] == 'https://thetutortrack.com/'


def test_www_keeps_sign_in_and_posts(client):
    """Sign-in, the app and form posts are not moved off www."""
    resp = client.get('/login', base_url='https://www.thetutortrack.com')
    assert resp.status_code != 301
    resp = client.post('/pricing', base_url='https://www.thetutortrack.com')
    assert resp.status_code != 301
    resp = client.get('/pricing')
    assert resp.status_code == 200


def test_landing_icon_subset_covers_every_icon(client):
    """The landing page loads the small icon file; it must hold every icon used."""
    import os

    html = client.get('/').data.decode('utf-8')
    assert 'js/vendor/lucide-landing.min.js' in html
    assert 'js/vendor/lucide.min.js' not in html
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, 'static/js/vendor/lucide-landing.min.js'), encoding='utf-8') as fh:
        subset = fh.read()
    used = set(re.findall(r'data-lucide="([^"]+)"', html))
    with open(os.path.join(root, 'static/js/landing.js'), encoding='utf-8') as fh:
        used |= set(re.findall(r'data-lucide="([^"]+)"', fh.read()))
    assert used, 'expected icons on the landing page'
    for name in used:
        pascal = ''.join(part.capitalize() for part in name.split('-'))
        assert f'"{pascal}":' in subset, f'icon {name} missing from lucide-landing.min.js'


def test_public_pages_use_self_hosted_fonts(client):
    for route in ('/', '/pricing', '/contact', '/privacy'):
        html = client.get(route).data.decode('utf-8')
        assert 'fonts.googleapis.com/css2' not in html, route
        assert 'fonts/public-site.css' in html, route
