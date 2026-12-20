
def test_csp_header_directives_and_unpkg(client):
    """Verify that the Content-Security-Policy header is configured correctly and whitelists unpkg.com."""
    r = client.get('/pricing')
    assert r.status_code == 200

    csp = r.headers.get('Content-Security-Policy')
    assert csp is not None, "Content-Security-Policy header is missing!"

    # Parse CSP directives
    # Format of CSP: "directive1 value1 value2; directive2 value1 value2"
    directives = {}
    for part in csp.split(';'):
        part = part.strip()
        if not part:
            continue
        tokens = part.split()
        if len(tokens) >= 1:
            directive_name = tokens[0]
            directive_values = tokens[1:]
            directives[directive_name] = [v.strip("'\"") for v in directive_values]

    # Assert that Content-Security-Policy contains important directives
    assert 'default-src' in directives
    assert 'script-src' in directives
    assert 'style-src' in directives
    assert 'connect-src' in directives

    # Assert that unpkg.com is properly whitelisted across sources
    # SEC-M6: scripts only from the pinned lucide path, not all of unpkg
    assert 'https://unpkg.com/lucide@0.321.0/' in directives['script-src']
    assert 'https://unpkg.com' not in directives['script-src']
    assert 'https://unpkg.com' in directives['style-src']
    assert 'https://unpkg.com' in directives['font-src']
    assert 'https://unpkg.com' in directives['connect-src']
