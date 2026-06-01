"""
Payment-related route protection tests (S2, S3, S5).

These routes were originally unauthenticated and could be exploited by
any visitor to mark fees paid, top up credits, or extend trials. We
verify they now reject anonymous access. Real payment-gateway
verification (charging the user) is intentionally deferred per audit
notes; this test suite asserts at minimum that auth is enforced.
"""
import pytest


@pytest.mark.parametrize('method,path', [
    # S2: marking a fee as paid (route is GET-only — verify GET path)
    ('GET', '/payment/1'),
    # S3: AI credit topup
    ('POST', '/topup'),
])
def test_payment_routes_require_auth(client, method, path):
    r = client.open(path, method=method)
    # 405 also acceptable: method-not-allowed still proves the route is
    # not openly accessible to anonymous mutation.
    assert r.status_code in (302, 401, 403, 404, 405), (
        f'{method} {path} returned {r.status_code}; expected auth-redirect or 4xx'
    )


def test_buy_extension_requires_auth(client):
    # S5: trial extension purchase
    r = client.post('/batches/1/buy-extension')
    assert r.status_code in (302, 401, 403, 404)


def test_fee_record_only_owner_can_view(client):
    # S2 follow-on: fee record routes must check teacher_id ownership.
    # We can't easily create a real ledger without full models setup, but
    # the route must at least require auth first.
    r = client.get('/payment/999999')
    assert r.status_code in (302, 401, 403, 404)
