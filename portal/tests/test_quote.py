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


def test_austin_setbacks_and_front_yard(client):
    """The rear, street side and front-yard rules in drawkit/permit/rules/austin_tx.json (25-2-773(B)(3), (B)(4), (C)(2))."""
    base = {**AUSTIN_QUOTE, 'alley': False}
    def allow(**extra): return client.post('/quote', json={**base, **extra}).json()['allowance']
    def finding(a, key): return next(f for f in a['findings'] if f['key'] == key)

    a = allow()   # nothing said about the lot behind: the district's 10 ft, and the finding says when 5 ft applies
    assert a['numbers']['rear_ft'] == 10 and '5 ft' in finding(a, 'setbacks')['detail']
    assert a['numbers']['street_side_ft'] is None and 'street side' not in finding(a, 'setbacks')['value']
    for behind, rear in [('one_or_two_units', 5), ('multifamily_or_commercial', 5), ('alley', 5), ('three_units', 10), ('park_or_special', 10)]:
        assert allow(rear_neighbour=behind)['numbers']['rear_ft'] == rear, behind
    assert allow(alley=True, rear_neighbour='three_units')['numbers']['rear_ft'] == 5    # an alley at the rear qualifies on its own
    assert client.post('/quote', json={**base, 'rear_neighbour': 'somewhere'}).status_code == 422

    c = allow(corner_lot=True)
    assert c['numbers']['street_side_ft'] == 10 and '10 ft street side' in finding(c, 'setbacks')['value']
    assert 'Level 1' in finding(c, 'setbacks')['detail']

    assert 'whether or not you add parking' in finding(a, 'impervious_cover')['detail']    # front yard 40%, parking or not
    assert 'four spaces' in finding(a, 'parking')['detail'] and 'if a space is added' not in finding(a, 'parking')['detail']
