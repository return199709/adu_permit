import hmac, hashlib, json, time, io
from conftest import ADMIN, INTAKE, make_order
from app import worker, config


def test_order_requires_token(client):
    q, r = make_order(client)
    oid, tok = r['id'], r['token']
    assert client.get(f'/orders/{oid}').status_code == 404
    assert client.get(f'/orders/{oid}', params={'t': 'wrong'}).status_code == 404
    o = client.get(f'/orders/{oid}', headers={'X-Order-Token': tok}).json()
    assert o['status'] == 'draft' and 'token_hash' not in o and o['quote']['id'] == q['id']
    assert o['amount_cents'] == q['price']['deposit'] * 100


def test_intake_validation_and_missing(client):
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    o = client.get(f"/orders/{r['id']}", headers=h).json(); assert 'lot width' in o['missing']
    assert client.put(f"/orders/{r['id']}/intake", json={'lot_width_ft': -5}, headers=h).status_code == 422
    assert client.put(f"/orders/{r['id']}/intake", json={'bogus': 1}, headers=h).status_code == 422
    o = client.put(f"/orders/{r['id']}/intake", json=INTAKE, headers=h).json(); assert o['missing'] == []


def test_upload_sniffs_type_and_limits(client):
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    pdf = b'%PDF-1.4\n%fake\n' + b'0' * 100
    up = client.post(f"/orders/{r['id']}/files", data={'kind': 'survey'}, files={'file': ('lot.pdf', pdf, 'application/pdf')}, headers=h)
    assert up.status_code == 200 and up.json()['content_type'] == 'application/pdf'
    bad = client.post(f"/orders/{r['id']}/files", data={'kind': 'survey'}, files={'file': ('x.pdf', b'<html>not a pdf', 'application/pdf')}, headers=h)
    assert bad.status_code == 415
    assert client.post(f"/orders/{r['id']}/files", data={'kind': 'nope'}, files={'file': ('a.pdf', pdf)}, headers=h).status_code == 400
    fid = up.json()['id']
    d = client.get(f"/orders/{r['id']}/files/{fid}", headers=h); assert d.status_code == 200 and d.content == pdf
    assert client.get(f"/orders/{r['id']}/files/{fid}").status_code == 404
    assert client.post(f"/orders/{r['id']}/extract", headers=h).status_code == 501   # no API key in tests


def test_manual_checkout_then_admin_marks_paid(client):
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    c = client.post(f"/orders/{r['id']}/checkout", headers=h).json(); assert c['mode'] == 'manual'
    assert client.get(f"/orders/{r['id']}", headers=h).json()['status'] == 'awaiting_payment'
    assert client.post(f"/admin/orders/{r['id']}/mark-paid").status_code == 401
    assert client.post(f"/admin/orders/{r['id']}/mark-paid", headers=ADMIN).status_code == 200
    assert client.get(f"/orders/{r['id']}", headers=h).json()['status'] == 'paid'


def _signed(payload: bytes):
    ts = str(int(time.time())); sig = hmac.new(config.STRIPE_WEBHOOK_SECRET.encode(), f'{ts}.'.encode() + payload, hashlib.sha256).hexdigest()
    return {'Stripe-Signature': f't={ts},v1={sig}', 'Content-Type': 'application/json'}


def test_stripe_webhook(client):
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    body = json.dumps({'type': 'checkout.session.completed', 'data': {'object': {'id': 'cs_test', 'payment_status': 'paid', 'amount_total': r['order']['amount_cents'], 'metadata': {'order_id': r['id']}}}}).encode()
    assert client.post('/webhooks/stripe', content=body, headers={'Stripe-Signature': 't=1,v1=bad'}).status_code == 400
    wrong = json.dumps({'type': 'checkout.session.completed', 'data': {'object': {'id': 'cs_x', 'payment_status': 'paid', 'amount_total': 1, 'metadata': {'order_id': r['id']}}}}).encode()
    client.post('/webhooks/stripe', content=wrong, headers=_signed(wrong))
    assert client.get(f"/orders/{r['id']}", headers=h).json()['status'] == 'draft'      # amount mismatch: not marked paid
    assert client.post('/webhooks/stripe', content=body, headers=_signed(body)).status_code == 200
    assert client.get(f"/orders/{r['id']}", headers=h).json()['status'] == 'paid'


def drain():
    while worker.once('test') is not None: pass


def test_worker_needs_info_then_draws_and_delivers(client):
    drain()   # orders left paid by earlier tests go first (the queue is FIFO)
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    client.post(f"/admin/orders/{r['id']}/mark-paid", headers=ADMIN)
    assert worker.once('test') == 'needs_info'
    o = client.get(f"/orders/{r['id']}", headers=h).json(); assert o['status'] == 'needs_info' and o['missing']
    # measurements arrive: the order requeues itself
    o = client.put(f"/orders/{r['id']}/intake", json=INTAKE, headers=h).json(); assert o['status'] == 'paid'
    status = worker.once('test'); assert status in ('drawn', 'needs_review'), status
    o = client.get(f"/orders/{r['id']}", headers=h).json()
    assert o['set_available'] and o['check'] and all(row['status'] != 'OVER' for row in o['check'])
    assert client.get(f"/orders/{r['id']}/set", headers=h).status_code == 404     # not released yet
    a = client.get(f"/admin/orders/{r['id']}", headers=ADMIN).json(); assert a['events'][-1]['type'] in ('drawn', 'needs_review')
    assert client.post(f"/admin/orders/{r['id']}/deliver", headers=ADMIN).status_code == 200
    z = client.get(f"/orders/{r['id']}/set", headers=h); assert z.status_code == 200 and z.headers['content-type'] == 'application/zip'
    import zipfile; names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert any(n.endswith('_Permit_Set.pdf') for n in names) and 'check.json' in names
    p = client.get(f"/orders/{r['id']}/set", params={'pdf': 1}, headers=h); assert p.status_code == 200 and p.content[:4] == b'%PDF'


def test_worker_flags_a_setback_violation(client):
    drain()
    q, r = make_order(client); h = {'X-Order-Token': r['token']}
    client.post(f"/admin/orders/{r['id']}/mark-paid", headers=ADMIN)
    client.put(f"/orders/{r['id']}/intake", json={**INTAKE, 'unit': {'x': 1, 'y': 95, 'w': 28, 'd': 20}}, headers=h)   # 1 ft from the west line
    assert worker.once('test') == 'needs_review'
    o = client.get(f"/orders/{r['id']}", headers=h).json()
    assert any(row['status'] == 'OVER' and 'interior_side' in row['rule'] for row in o['check'])


def test_admin_rules_status(client):
    assert client.get('/admin/rules/austin_tx').status_code == 401
    s = client.get('/admin/rules/austin_tx', headers=ADMIN).json(); assert s['exists'] and s['rules'] >= 6
