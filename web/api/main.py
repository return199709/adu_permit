"""Lot-check intake API.

POST /submit        accepts the start-page form (JSON or form-encoded), stores it, emails a copy if
                    RESEND_API_KEY + NOTIFY_EMAIL are set, and returns {"ok": true, "id": ...}.
GET  /submissions   lists stored submissions; needs the ADMIN_TOKEN as ?token= or a Bearer header.
GET  /health        liveness check for Render.

Storage is SQLite at DB_PATH (default ./data/submissions.db). On Render's free tier the disk is
ephemeral, so attach a persistent disk (see render.yaml) or rely on the email copy.

Environment variables:
  ALLOWED_ORIGINS   comma-separated site origins allowed to post, e.g. https://www.casitapermit.com
  ADMIN_TOKEN       required to read /submissions
  RESEND_API_KEY    optional; when set with NOTIFY_EMAIL, each submission is emailed via resend.com
  NOTIFY_EMAIL      where to send the copy
  FROM_EMAIL        sender address verified in Resend (default: onboarding@resend.dev)
  DB_PATH           SQLite file path
"""
import json, os, sqlite3, secrets, datetime, urllib.request
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

DB_PATH = os.environ.get('DB_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'submissions.db'))
ORIGINS = [o.strip() for o in os.environ.get('ALLOWED_ORIGINS', '*').split(',') if o.strip()]
ADMIN_TOKEN = os.environ.get('ADMIN_TOKEN', '')
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
NOTIFY_EMAIL = os.environ.get('NOTIFY_EMAIL', '')
FROM_EMAIL = os.environ.get('FROM_EMAIL', 'onboarding@resend.dev')
FIELDS = ['name', 'email', 'phone', 'city', 'address', 'project', 'lot', 'unit', 'notes', 'site']

app = FastAPI(title='Lot check intake', docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=['POST', 'GET', 'OPTIONS'], allow_headers=['*'])


def db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.execute('CREATE TABLE IF NOT EXISTS submissions (id TEXT PRIMARY KEY, received TEXT, site TEXT, data TEXT)')
    return c


def send_email(sub):
    if not (RESEND_API_KEY and NOTIFY_EMAIL):
        return False
    lines = ['%s: %s' % (k, sub.get(k, '')) for k in FIELDS if sub.get(k)]
    body = json.dumps({'from': 'Lot check <%s>' % FROM_EMAIL, 'to': [NOTIFY_EMAIL], 'reply_to': sub.get('email') or None,
                       'subject': 'Lot check: %s, %s' % (sub.get('address', '?'), sub.get('city', '')),
                       'text': '\n'.join(lines) + '\n\nid %s, received %s' % (sub['id'], sub['received'])}).encode()
    req = urllib.request.Request('https://api.resend.com/emails', data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + RESEND_API_KEY, 'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception:
        return False


@app.get('/health')
def health():
    return {'ok': True}


@app.post('/submit')
async def submit(request: Request):
    ctype = request.headers.get('content-type', '')
    if 'application/json' in ctype:
        raw = await request.json()
    else:
        raw = dict((await request.form()).items())
    if raw.get('company'):  # honeypot
        return {'ok': True, 'id': 'ignored'}
    sub = {k: str(raw.get(k, '')).strip()[:2000] for k in FIELDS}
    if not sub['email'] or not sub['address']:
        raise HTTPException(400, 'email and address are required')
    sub['id'] = secrets.token_hex(6)
    sub['received'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    sub['origin'] = request.headers.get('origin', '')
    with db() as c:
        c.execute('INSERT INTO submissions VALUES (?,?,?,?)', (sub['id'], sub['received'], sub['site'], json.dumps(sub)))
    emailed = send_email(sub)
    if 'application/json' not in ctype and 'text/html' in request.headers.get('accept', ''):
        back = request.headers.get('referer', '/')
        return JSONResponse({'ok': True, 'id': sub['id'], 'emailed': emailed, 'back': back})
    return {'ok': True, 'id': sub['id'], 'emailed': emailed}


@app.get('/submissions')
def submissions(token: str = '', authorization: str = Header(default='')):
    given = token or authorization.replace('Bearer ', '')
    if not ADMIN_TOKEN or not secrets.compare_digest(given, ADMIN_TOKEN):
        raise HTTPException(401, 'token required')
    with db() as c:
        rows = c.execute('SELECT data FROM submissions ORDER BY received DESC LIMIT 500').fetchall()
    return [json.loads(r[0]) for r in rows]
