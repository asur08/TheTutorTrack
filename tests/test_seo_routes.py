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
        "https://thetutortrack.com/login",
        "https://thetutortrack.com/signup",
        "https://thetutortrack.com/privacy",
        "https://thetutortrack.com/terms",
        "https://thetutortrack.com/refund",
    ]
    for url in expected_pages:
        assert f"<loc>{url}</loc>" in content
        assert "<lastmod>" in content
        assert "<changefreq>" in content
        assert "<priority>" in content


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
    assert 'How does the 30-day trial work?' in pricing_html
    
    # Contact page schema
    resp_contact = client.get('/contact')
    assert resp_contact.status_code == 200
    contact_html = resp_contact.data.decode('utf-8')
    assert '"@type": "BreadcrumbList"' in contact_html
