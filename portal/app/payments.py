"""Stripe Checkout for the deposit, and webhook verification. Uses Stripe's REST API directly (no SDK).

When STRIPE_SECRET_KEY is empty the portal runs in manual mode: the customer sees "we will invoice you" and you mark
the order paid from /admin. Nothing else changes."""
import hmac, hashlib, json, time
import httpx
from . import config

API = 'https://api.stripe.com/v1'


def configured():
    return bool(config.STRIPE_SECRET_KEY)


def create_checkout(order, quote):
    """Returns (session_id, url). Amount is the deposit in cents."""
    data = {
        'mode': 'payment',
        'client_reference_id': order['id'],
        'customer_email': order['email'],
        'success_url': f"{config.SITE_URL}/portal?order={order['id']}&paid=1",
        'cancel_url': f"{config.SITE_URL}/portal?order={order['id']}",
        'line_items[0][quantity]': '1',
        'line_items[0][price_data][currency]': quote['result']['price']['currency'],
        'line_items[0][price_data][unit_amount]': str(order['amount_cents']),
        'line_items[0][price_data][product_data][name]': f"Deposit: ADU permit drawing set, {order['address']}",
        'metadata[order_id]': order['id'],
        'payment_intent_data[metadata][order_id]': order['id'],
    }
    r = httpx.post(f'{API}/checkout/sessions', data=data, auth=(config.STRIPE_SECRET_KEY, ''), timeout=20)
    r.raise_for_status(); s = r.json()
    return s['id'], s['url']


def verify_signature(payload: bytes, header: str, tolerance=300):
    """Stripe's scheme: Stripe-Signature: t=<ts>,v1=<hex>; signed string is "<ts>.<payload>"."""
    if not config.STRIPE_WEBHOOK_SECRET or not header: return False
    parts = dict(p.split('=', 1) for p in header.split(',') if '=' in p)
    ts = parts.get('t'); sigs = [v for k, v in (p.split('=', 1) for p in header.split(',') if '=' in p) if k == 'v1']
    if not ts or not sigs: return False
    try:
        if abs(time.time() - int(ts)) > tolerance: return False
    except ValueError:
        return False
    expected = hmac.new(config.STRIPE_WEBHOOK_SECRET.encode(), f'{ts}.'.encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in sigs)


def parse_event(payload: bytes):
    return json.loads(payload)
