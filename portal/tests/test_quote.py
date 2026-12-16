from conftest import AUSTIN_QUOTE


def test_austin_quote_numbers(client):
    r = client.post('/quote', json=AUSTIN_QUOTE); assert r.status_code == 200, r.text
    q = r.json(); a = q['allowance']
    assert a['eligible'] is True
    assert a['numbers']['building_cover_max_sqft'] == 3200 and a['numbers']['rear_ft'] == 5
    assert q['can_order'] and q['price']['total'] == 1800 + round(560 * 0.9)
    assert q['price']['deposit'] == round(q['price']['total'] * 0.5)
    assert any(t['key'] == 'survey' for t in q['scope']['third_party'])   # no survey -> survey is a pass-through


def test_small_lot_cannot_order(client):
    q = client.post('/quote', json={**AUSTIN_QUOTE, 'lot_sqft': 4000}).json()
    assert q['allowance']['eligible'] is False and q['can_order'] is False
    r = client.post('/orders', json={'quote_id': q['id'], 'name': 'A', 'email': 'a@example.com', 'address': '1 Main St, Austin', 'consent': True})
    assert r.status_code == 400


def test_footprint_over_cover_is_a_stop(client):
    q = client.post('/quote', json={**AUSTIN_QUOTE, 'existing_footprint_sqft': 2700, 'unit_sqft': 900}).json()
    assert any(f['level'] == 'stop' for f in q['allowance']['flags']) and not q['can_order']
    q2 = client.post('/quote', json={**AUSTIN_QUOTE, 'existing_footprint_sqft': 2700, 'unit_sqft': 900, 'stories': 2}).json()
    assert q2['can_order']     # the same area on two floors halves the footprint


def test_california_quote(client):
    q = client.post('/quote', json={'jurisdiction': 'claremont_ca', 'lot_sqft': 9000, 'existing_sqft': 1500, 'unit_sqft': 800, 'kind': 'attached'}).json()
    assert q['allowance']['numbers']['size_cap_sqft'] == 800
    assert any(t['key'] == 'energy_calcs' for t in q['scope']['third_party'])
    assert any(l['key'] == 'attached' for l in q['price']['lines'])


def test_quote_validation(client):
    assert client.post('/quote', json={**AUSTIN_QUOTE, 'lot_sqft': 10}).status_code == 422
    assert client.post('/quote', json={**AUSTIN_QUOTE, 'unexpected': 1}).status_code == 422
    assert client.post('/quote', json={**AUSTIN_QUOTE, 'company': 'bot'}).status_code == 422   # honeypot
    assert client.post('/quote', json={'jurisdiction': 'nowhere', 'lot_sqft': 5000, 'unit_sqft': 500}).status_code == 422


def test_quote_is_deterministic(client):
    a = client.post('/quote', json=AUSTIN_QUOTE).json(); b = client.post('/quote', json=AUSTIN_QUOTE).json()
    assert a['fingerprint'] == b['fingerprint'] and a['price'] == b['price'] and a['id'] != b['id']
