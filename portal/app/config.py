"""Settings, all from the environment. See portal/.env.example."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]           # repository root (holds drawkit/, run.py, permit.py)
PORTAL = ROOT / 'portal'


def _bool(name, default=False):
    return os.environ.get(name, '1' if default else '0').strip().lower() in ('1', 'true', 'yes', 'on')


DEBUG = _bool('DEBUG')
DATA_DIR = Path(os.environ.get('DATA_DIR', str(PORTAL / 'data'))).resolve()
DB_PATH = Path(os.environ.get('DB_PATH', str(DATA_DIR / 'portal.db'))).resolve()
PRICING_PATH = Path(os.environ.get('PRICING_PATH', str(PORTAL / 'pricing.json'))).resolve()

ALLOWED_ORIGINS = [o.strip() for o in os.environ.get('ALLOWED_ORIGINS', 'http://localhost:8000,http://127.0.0.1:8000').split(',') if o.strip()]
ADMIN_TOKEN = os.environ.get('ADMIN_TOKEN', '')
PUBLIC_URL = os.environ.get('PUBLIC_URL', 'http://localhost:8000').rstrip('/')     # where this API is reachable
SITE_URL = os.environ.get('SITE_URL', PUBLIC_URL).rstrip('/')                         # where the portal page lives

# Uploads
MAX_UPLOAD_BYTES = int(os.environ.get('MAX_UPLOAD_BYTES', 25 * 1024 * 1024))
MAX_FILES_PER_ORDER = int(os.environ.get('MAX_FILES_PER_ORDER', 12))

# Storage: local disk by default; S3-compatible (Cloudflare R2, AWS) when S3_BUCKET is set
S3_BUCKET = os.environ.get('S3_BUCKET', '')
S3_ENDPOINT = os.environ.get('S3_ENDPOINT', '')
S3_ACCESS_KEY = os.environ.get('S3_ACCESS_KEY', '')
S3_SECRET_KEY = os.environ.get('S3_SECRET_KEY', '')
S3_REGION = os.environ.get('S3_REGION', 'auto')

# Payments (optional)
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET', '')

# Extraction (optional)
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
ANTHROPIC_MODEL = os.environ.get('ANTHROPIC_MODEL', 'claude-sonnet-4-5')

# Email (optional)
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
FROM_EMAIL = os.environ.get('FROM_EMAIL', 'onboarding@resend.dev')
NOTIFY_EMAIL = os.environ.get('NOTIFY_EMAIL', '')

# Engine
ALLOW_DRAFT_RULES = _bool('ALLOW_DRAFT_RULES')       # draw on rules nobody has approved (development only)
WORKER_IN_PROCESS = _bool('WORKER_IN_PROCESS')       # run the worker as a thread inside the API
WORKER_POLL_SECONDS = float(os.environ.get('WORKER_POLL_SECONDS', 5))
RUN_TIMEOUT_SECONDS = int(os.environ.get('RUN_TIMEOUT_SECONDS', 300))

JURISDICTIONS = {
    'austin_tx': {
        'name': 'Austin, Texas',
        'engine_rules': ROOT / 'drawkit' / 'permit' / 'rules' / 'austin_tx.json',
        'site': 'https://www.secondunitaustin.com/',
        'zones': ['SF-1', 'SF-2', 'SF-3', 'other'],
    },
    'claremont_ca': {
        'name': 'Claremont, California',
        'engine_rules': ROOT / 'drawkit' / 'permit' / 'rules' / 'claremont_ca.json',
        'site': 'https://www.casitapermit.com/',
        'zones': ['RS', 'other'],
    },
}
