"""SQLite storage for quotes, orders, files and the audit trail.

One connection per call, WAL mode, plain SQL. Moving to Postgres means changing connect() and the
placeholder style; the queries are deliberately simple."""
import json, sqlite3, secrets, datetime, threading
from . import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS quotes (
  id TEXT PRIMARY KEY, jurisdiction TEXT NOT NULL, request TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY, quote_id TEXT NOT NULL REFERENCES quotes(id), status TEXT NOT NULL,
  name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT, address TEXT NOT NULL,
  intake TEXT NOT NULL DEFAULT '{}', suggested_intake TEXT,
  token_hash TEXT NOT NULL, amount_cents INTEGER NOT NULL, stripe_session_id TEXT,
  set_key TEXT, check_result TEXT, error TEXT, worker TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL, paid_at TEXT, drawn_at TEXT, delivered_at TEXT);
CREATE INDEX IF NOT EXISTS orders_status ON orders(status, created);
CREATE TABLE IF NOT EXISTS files (
  id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id), kind TEXT NOT NULL, name TEXT NOT NULL,
  key TEXT NOT NULL, content_type TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
  type TEXT NOT NULL, detail TEXT);
CREATE INDEX IF NOT EXISTS events_order ON events(order_id, id);
"""

STATES = ('draft', 'awaiting_payment', 'paid', 'running', 'drawn', 'needs_review', 'needs_info', 'failed', 'delivered')


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def new_id(prefix):
    return prefix + '_' + secrets.token_hex(8)


def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(config.DB_PATH), timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=30000')
    return c


def init():
    with connect() as c:
        c.executescript(SCHEMA)


def _row(r, json_cols=()):
    if r is None: return None
    d = dict(r)
    for k in json_cols:
        if d.get(k) is not None and isinstance(d[k], str):
            try: d[k] = json.loads(d[k])
            except ValueError: pass
    return d


# ---- quotes
def insert_quote(jurisdiction, request, result):
    qid = new_id('q')
    with connect() as c:
        c.execute('INSERT INTO quotes VALUES (?,?,?,?,?)', (qid, jurisdiction, json.dumps(request), json.dumps(result), now()))
    return qid


def get_quote(qid):
    with connect() as c:
        return _row(c.execute('SELECT * FROM quotes WHERE id=?', (qid,)).fetchone(), ('request', 'result'))


# ---- orders
ORDER_JSON = ('intake', 'suggested_intake', 'check_result')


def insert_order(quote_id, name, email, phone, address, token_hash, amount_cents, intake=None):
    oid = new_id('ord'); t = now()
    with connect() as c:
        c.execute('INSERT INTO orders (id, quote_id, status, name, email, phone, address, intake, token_hash, amount_cents, created, updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                  (oid, quote_id, 'draft', name, email, phone, address, json.dumps(intake or {}), token_hash, amount_cents, t, t))
        c.execute('INSERT INTO events (order_id, at, actor, type, detail) VALUES (?,?,?,?,?)', (oid, t, 'customer', 'created', None))
    return oid


def get_order(oid):
    with connect() as c:
        return _row(c.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone(), ORDER_JSON)


def list_orders(status=None, limit=200):
    with connect() as c:
        if status: rows = c.execute('SELECT * FROM orders WHERE status=? ORDER BY created DESC LIMIT ?', (status, limit)).fetchall()
        else: rows = c.execute('SELECT * FROM orders ORDER BY created DESC LIMIT ?', (limit,)).fetchall()
    return [_row(r, ORDER_JSON) for r in rows]


def update_order(oid, actor='system', event=None, detail=None, **fields):
    """Set columns on an order and record an event. JSON columns are serialised here."""
    cols, vals = [], []
    for k, v in fields.items():
        if k in ORDER_JSON and v is not None and not isinstance(v, str): v = json.dumps(v)
        cols.append(f'{k}=?'); vals.append(v)
    cols.append('updated=?'); vals.append(now()); vals.append(oid)
    with connect() as c:
        c.execute(f'UPDATE orders SET {", ".join(cols)} WHERE id=?', vals)
        if event: c.execute('INSERT INTO events (order_id, at, actor, type, detail) VALUES (?,?,?,?,?)', (oid, now(), actor, event, detail))


def claim_next_paid(worker):
    """Atomically move one paid order to running and return it, or None."""
    with _lock, connect() as c:
        c.execute('BEGIN IMMEDIATE')
        r = c.execute("SELECT id FROM orders WHERE status='paid' ORDER BY paid_at, created LIMIT 1").fetchone()
        if not r:
            c.execute('COMMIT'); return None
        c.execute("UPDATE orders SET status='running', worker=?, updated=? WHERE id=? AND status='paid'", (worker, now(), r['id']))
        c.execute('INSERT INTO events (order_id, at, actor, type, detail) VALUES (?,?,?,?,?)', (r['id'], now(), 'system', 'running', worker))
        c.execute('COMMIT')
        return get_order(r['id'])


def find_order_by_session(session_id):
    with connect() as c:
        return _row(c.execute('SELECT * FROM orders WHERE stripe_session_id=?', (session_id,)).fetchone(), ORDER_JSON)


# ---- files
def insert_file(order_id, kind, name, key, content_type, size, sha256):
    fid = new_id('f')
    with connect() as c:
        c.execute('INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?)', (fid, order_id, kind, name, key, content_type, size, sha256, now()))
        c.execute('INSERT INTO events (order_id, at, actor, type, detail) VALUES (?,?,?,?,?)', (order_id, now(), 'customer', 'file_uploaded', f'{kind}: {name} ({size} bytes)'))
    return fid


def list_files(order_id):
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT * FROM files WHERE order_id=? ORDER BY created', (order_id,)).fetchall()]


def get_file(order_id, fid):
    with connect() as c:
        r = c.execute('SELECT * FROM files WHERE order_id=? AND id=?', (order_id, fid)).fetchone()
    return dict(r) if r else None


def events(order_id):
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT at, actor, type, detail FROM events WHERE order_id=? ORDER BY id', (order_id,)).fetchall()]
