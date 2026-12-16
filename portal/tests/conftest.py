import os, sys, tempfile, pathlib
# isolated data dir and known secrets before the app reads its config
_tmp = tempfile.mkdtemp(prefix='portal_test_')
os.environ.update({'DATA_DIR': _tmp, 'DB_PATH': os.path.join(_tmp, 'test.db'), 'ADMIN_TOKEN': 'test-admin-token',
                   'ALLOW_DRAFT_RULES': '1', 'STRIPE_SECRET_KEY': '', 'STRIPE_WEBHOOK_SECRET': 'whsec_test', 'ANTHROPIC_API_KEY': '', 'RESEND_API_KEY': ''})
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient
from app import main, db


@pytest.fixture(scope='session')
def client():
    db.init()
    with TestClient(main.app) as c:
        yield c


ADMIN = {'Authorization': 'Bearer test-admin-token'}

AUSTIN_QUOTE = {'jurisdiction': 'austin_tx', 'zone': 'SF-3', 'lot_sqft': 8000, 'existing_footprint_sqft': 1600, 'existing_paving_sqft': 500,
                'unit_sqft': 560, 'kind': 'detached', 'stories': 1, 'alley': True}

INTAKE = {'lot_width_ft': 60, 'lot_depth_ft': 133.3, 'front': 'north', 'house': {'x': 12, 'y': 25, 'w': 36, 'd': 44},
          'unit': {'x': 20, 'y': 95, 'w': 28, 'd': 20}, 'unit_height_ft': 16}


def make_order(client, quote=AUSTIN_QUOTE):
    q = client.post('/quote', json=quote).json()
    r = client.post('/orders', json={'quote_id': q['id'], 'name': 'Test Owner', 'email': 'owner@example.com', 'address': '1200 Example St, Austin, TX 78704', 'consent': True}).json()
    return q, r
