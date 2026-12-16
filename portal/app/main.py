"""The portal API. See portal/ARCHITECTURE.md for the whole picture and portal/README.md to run it."""
import hashlib, json, os, tempfile, threading
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File, Form, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse, RedirectResponse
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from . import config, db, security, quote as quote_engine, pipeline, storage, payments, extract, notify

@asynccontextmanager
async def lifespan(app):
    db.init()
    if config.WORKER_IN_PROCESS:
        from . import worker
        threading.Thread(target=worker.loop, kwargs={'name': 'in-process'}, daemon=True).start()
    yield


app = FastAPI(title='ADU permit portal', version='0.1', lifespan=lifespan, docs_url='/docs' if config.DEBUG else None, redoc_url=None, openapi_url='/openapi.json' if config.DEBUG else None)
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS, allow_methods=['GET', 'POST', 'PUT', 'OPTIONS'], allow_headers=['*'], max_age=600)
STATIC = os.path.join(os.path.dirname(__file__), 'static')


@app.middleware('http')
async def _headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers['X-Content-Type-Options'] = 'nosniff'; resp.headers['Referrer-Policy'] = 'no-referrer'
    resp.headers['Cache-Control'] = 'no-store'
    return resp


def public_order(o, include_quote=True):
    """What the customer may see. No hashes, no worker names, no stderr."""
    out = {k: o.get(k) for k in ('id', 'status', 'name', 'email', 'phone', 'address', 'intake', 'suggested_intake', 'amount_cents', 'created', 'updated', 'paid_at', 'drawn_at', 'delivered_at')}
    out['files'] = [{k: f[k] for k in ('id', 'kind', 'name', 'content_type', 'size', 'created')} for f in db.list_files(o['id'])]
    out['missing'] = pipeline.missing(pipeline.Intake.model_validate(o.get('intake') or {}))
    cr = o.get('check_result') or {}
    out['check'] = cr.get('check'); out['reason'] = cr.get('reason'); out['error'] = cr.get('error') if o['status'] == 'failed' else None
    out['set_available'] = o['status'] in ('drawn', 'needs_review', 'delivered') and bool(o.get('set_key'))
    out['payment'] = 'stripe' if payments.configured() else 'manual'
    if include_quote:
        q = db.get_quote(o['quote_id']); out['quote'] = {'id': q['id'], 'request': q['request'], 'result': q['result']}
    return out


def load_order(oid, token):
    o = db.get_order(oid)
    if not o or not security.check_token(o, token): raise HTTPException(404, 'order not found')
    return o


# ---------------------------------------------------------------- public
@app.get('/health')
def health():
    return {'ok': True, 'stripe': payments.configured(), 'extraction': extract.configured(), 'storage': 's3' if config.S3_BUCKET else 'disk'}


@app.get('/')
def root():
    return RedirectResponse('/portal')


@app.get('/portal')
def portal_page():
    return FileResponse(os.path.join(STATIC, 'portal.html'), media_type='text/html')


@app.get('/jurisdictions')
def jurisdictions():
    return {k: {'name': v['name'], 'zones': v['zones'], 'site': v['site']} for k, v in config.JURISDICTIONS.items()}


@app.post('/quote', dependencies=[Depends(security.rate_limit('quote', 30))])
def make_quote(req: quote_engine.QuoteRequest):
    result = quote_engine.build(req)
    qid = db.insert_quote(req.jurisdiction, req.model_dump(), result)
    return {'id': qid, **result}


@app.get('/quote/{qid}')
def read_quote(qid: str):
    q = db.get_quote(qid)
    if not q: raise HTTPException(404, 'quote not found')
    return {'id': q['id'], 'request': q['request'], **q['result']}


class NewOrder(BaseModel):
    model_config = ConfigDict(extra='forbid')
    quote_id: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(default='', max_length=40)
    address: str = Field(min_length=5, max_length=200)
    consent: bool
    company: str = Field(default='', max_length=0)   # honeypot


@app.post('/orders', dependencies=[Depends(security.rate_limit('orders', 10))])
def create_order(body: NewOrder):
    q = db.get_quote(body.quote_id)
    if not q: raise HTTPException(404, 'quote not found')
    if not q['result']['can_order']: raise HTTPException(400, 'this lot does not qualify under the rules we draw to; see the quote flags')
    if not body.consent: raise HTTPException(400, 'consent is required')
    token = security.new_token()
    oid = db.insert_order(body.quote_id, body.name.strip(), body.email, body.phone.strip(), body.address.strip(), security.token_hash(token), int(q['result']['price']['deposit'] * 100))
    o = db.get_order(oid); notify.on_created(o, token)
    return {'id': oid, 'token': token, 'link': notify.order_link(oid, token), 'order': public_order(o)}


@app.get('/orders/{oid}')
def read_order(oid: str, token: str = Depends(security.order_token)):
    return public_order(load_order(oid, token))


@app.put('/orders/{oid}/intake')
def put_intake(oid: str, intake: pipeline.Intake, token: str = Depends(security.order_token)):
    o = load_order(oid, token)
    if o['status'] in ('running', 'delivered'): raise HTTPException(409, f"order is {o['status']}")
    db.update_order(oid, actor='customer', event='intake_updated', intake=intake.model_dump(exclude_none=True))
    if o['status'] == 'needs_info' and not pipeline.missing(intake):
        db.update_order(oid, actor='system', event='requeued', detail='measurements complete', status='paid')
    return public_order(db.get_order(oid))


KINDS = ('survey', 'plat', 'appraisal', 'photo', 'plan', 'other')


@app.post('/orders/{oid}/files', dependencies=[Depends(security.rate_limit('upload', 20))])
async def upload(oid: str, file: UploadFile = File(...), kind: str = Form(default='other'), token: str = Depends(security.order_token)):
    o = load_order(oid, token)
    if kind not in KINDS: raise HTTPException(400, f'kind must be one of {KINDS}')
    if len(db.list_files(oid)) >= config.MAX_FILES_PER_ORDER: raise HTTPException(400, 'file limit reached for this order')
    h = hashlib.sha256(); size = 0
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        head = await file.read(32); ctype, ext = security.sniff(head)
        if not ctype: raise HTTPException(415, 'only PDF, JPEG, PNG or HEIC files are accepted')
        tmp.write(head); h.update(head); size += len(head)
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > config.MAX_UPLOAD_BYTES:
                tmp.close(); os.unlink(tmp.name); raise HTTPException(413, f'file is over {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB')
            tmp.write(chunk); h.update(chunk)
    fid = db.new_id('f'); key = f'uploads/{oid}/{fid}{ext}'
    storage.put(key, tmp.name); os.unlink(tmp.name)
    name = (file.filename or 'file')[:120]
    with db.connect() as c:  # reuse the generated id so the key and the row agree
        c.execute('INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?)', (fid, oid, kind, name, key, ctype, size, h.hexdigest(), db.now()))
        c.execute('INSERT INTO events (order_id, at, actor, type, detail) VALUES (?,?,?,?,?)', (oid, db.now(), 'customer', 'file_uploaded', f'{kind}: {name} ({size} bytes)'))
    return {'id': fid, 'kind': kind, 'name': name, 'content_type': ctype, 'size': size}


@app.get('/orders/{oid}/files/{fid}')
def download(oid: str, fid: str, token: str = Depends(security.order_token)):
    load_order(oid, token); f = db.get_file(oid, fid)
    if not f: raise HTTPException(404, 'file not found')
    return StreamingResponse(storage.open_stream(f['key']), media_type=f['content_type'], headers={'Content-Disposition': f'inline; filename="{f["id"]}"'})


@app.post('/orders/{oid}/extract', dependencies=[Depends(security.rate_limit('extract', 6))])
def run_extract(oid: str, token: str = Depends(security.order_token)):
    o = load_order(oid, token)
    if not extract.configured(): raise HTTPException(501, 'document reading is not enabled; fill the measurements in by hand')
    files = db.list_files(oid)
    if not files: raise HTTPException(400, 'upload a survey, plat or appraisal record first')
    res = extract.propose(o, db.get_quote(o['quote_id']), files)
    if res.get('ok'):
        db.update_order(oid, actor='system', event='intake_proposed', detail=f"confidence {res.get('confidence')}", suggested_intake=res)
    return res


@app.post('/orders/{oid}/checkout', dependencies=[Depends(security.rate_limit('checkout', 10))])
def checkout(oid: str, token: str = Depends(security.order_token)):
    o = load_order(oid, token)
    if o['status'] not in ('draft', 'awaiting_payment'): raise HTTPException(409, f"order is {o['status']}")
    if not payments.configured():
        db.update_order(oid, actor='customer', event='invoice_requested', status='awaiting_payment')
        return {'mode': 'manual', 'message': 'We will email an invoice for the deposit. Drawing starts when it is paid.'}
    sid, url = payments.create_checkout(o, db.get_quote(o['quote_id']))
    db.update_order(oid, actor='customer', event='checkout_started', detail=sid, status='awaiting_payment', stripe_session_id=sid)
    return {'mode': 'stripe', 'url': url}


@app.get('/orders/{oid}/set')
def download_set(oid: str, token: str = Depends(security.order_token), pdf: int = 0):
    o = load_order(oid, token)
    if o['status'] != 'delivered' or not o.get('set_key'): raise HTTPException(404, 'the set has not been released yet')
    key = f"sets/{oid}/set.pdf" if pdf and storage.exists(f'sets/{oid}/set.pdf') else o['set_key']
    media = 'application/pdf' if key.endswith('.pdf') else 'application/zip'
    return StreamingResponse(storage.open_stream(key), media_type=media, headers={'Content-Disposition': f'attachment; filename="{oid}_{"set.pdf" if key.endswith(".pdf") else "set.zip"}"'})


# ---------------------------------------------------------------- Stripe
@app.post('/webhooks/stripe')
async def stripe_webhook(request: Request, stripe_signature: str = Header(default='')):
    payload = await request.body()
    if not payments.verify_signature(payload, stripe_signature): raise HTTPException(400, 'bad signature')
    ev = payments.parse_event(payload)
    if ev.get('type') == 'checkout.session.completed':
        s = ev['data']['object']; oid = (s.get('metadata') or {}).get('order_id') or s.get('client_reference_id')
        o = db.get_order(oid) if oid else None
        if not o: return {'ok': True, 'ignored': 'unknown order'}
        if s.get('payment_status') != 'paid': return {'ok': True, 'ignored': 'not paid'}
        if int(s.get('amount_total') or 0) != o['amount_cents']:
            db.update_order(oid, actor='stripe', event='amount_mismatch', detail=f"{s.get('amount_total')} vs {o['amount_cents']}"); return {'ok': True, 'ignored': 'amount mismatch'}
        if o['status'] in ('draft', 'awaiting_payment'):
            db.update_order(oid, actor='stripe', event='paid', detail=s.get('id'), status='paid', paid_at=db.now(), stripe_session_id=s.get('id'))
            notify.on_paid(db.get_order(oid))
    return {'ok': True}


# ---------------------------------------------------------------- admin
adm = [Depends(security.require_admin)]


@app.get('/admin/orders', dependencies=adm)
def admin_orders(status: Optional[str] = None):
    return [{k: o.get(k) for k in ('id', 'status', 'name', 'email', 'address', 'amount_cents', 'created', 'updated', 'paid_at', 'drawn_at')} for o in db.list_orders(status)]


@app.get('/admin/orders/{oid}', dependencies=adm)
def admin_order(oid: str):
    o = db.get_order(oid)
    if not o: raise HTTPException(404)
    o.pop('token_hash', None); o['events'] = db.events(oid); o['files'] = db.list_files(oid); o['quote'] = db.get_quote(o['quote_id'])
    return o


@app.post('/admin/orders/{oid}/mark-paid', dependencies=adm)
def admin_mark_paid(oid: str):
    o = db.get_order(oid)
    if not o: raise HTTPException(404)
    if o['status'] not in ('draft', 'awaiting_payment'): raise HTTPException(409, f"order is {o['status']}")
    db.update_order(oid, actor='admin', event='paid', detail='manual', status='paid', paid_at=db.now())
    return {'ok': True}


@app.post('/admin/orders/{oid}/requeue', dependencies=adm)
def admin_requeue(oid: str):
    o = db.get_order(oid)
    if not o: raise HTTPException(404)
    if o['status'] not in ('needs_review', 'needs_info', 'failed', 'drawn'): raise HTTPException(409, f"order is {o['status']}")
    db.update_order(oid, actor='admin', event='requeued', status='paid', error=None)
    return {'ok': True}


@app.post('/admin/orders/{oid}/deliver', dependencies=adm)
def admin_deliver(oid: str):
    o = db.get_order(oid)
    if not o: raise HTTPException(404)
    if o['status'] not in ('drawn', 'needs_review') or not o.get('set_key'): raise HTTPException(409, 'nothing drawn to deliver')
    db.update_order(oid, actor='admin', event='delivered', status='delivered', delivered_at=db.now()); notify.on_delivered(o)
    return {'ok': True}


@app.get('/admin/orders/{oid}/set', dependencies=adm)
def admin_set(oid: str):
    o = db.get_order(oid)
    if not o or not o.get('set_key'): raise HTTPException(404)
    return StreamingResponse(storage.open_stream(o['set_key']), media_type='application/zip', headers={'Content-Disposition': f'attachment; filename="{oid}_set.zip"'})


@app.get('/admin/rules/{jurisdiction}', dependencies=adm)
def admin_rules(jurisdiction: str):
    if jurisdiction not in config.JURISDICTIONS: raise HTTPException(404)
    return pipeline.rules_status(jurisdiction)
