"""Email through Resend. Silent no-op when RESEND_API_KEY is empty; every call returns whether it sent."""
import httpx
from . import config


def send(to, subject, text, reply_to=None):
    if not (config.RESEND_API_KEY and to): return False
    body = {'from': f'Second Unit <{config.FROM_EMAIL}>', 'to': [to] if isinstance(to, str) else to, 'subject': subject, 'text': text}
    if reply_to: body['reply_to'] = reply_to
    try:
        r = httpx.post('https://api.resend.com/emails', json=body, timeout=10, headers={'Authorization': 'Bearer ' + config.RESEND_API_KEY})
        return r.status_code < 300
    except httpx.HTTPError:
        return False


def order_link(order_id, token):
    return f'{config.SITE_URL}/portal?order={order_id}&t={token}'


def on_created(order, token):
    link = order_link(order['id'], token)
    send(order['email'], 'Your ADU drawing set order', f"Thanks {order['name']}.\n\nYour order link (keep it; it is your key):\n{link}\n\nNext: upload your survey or plat and confirm the measurements, then pay the deposit.")
    send(config.NOTIFY_EMAIL, f"New order {order['id']}: {order['address']}", f"{order['name']} <{order['email']}>\n{order['address']}\nDeposit ${order['amount_cents'] / 100:,.2f}", reply_to=order['email'])


def on_paid(order):
    send(config.NOTIFY_EMAIL, f"Paid: {order['id']} {order['address']}", 'The worker will draw it now.')


def on_finished(order, status, result):
    if status == 'drawn':
        send(config.NOTIFY_EMAIL, f"Drawn, ready for your review: {order['id']}", f"{order['address']}\nSheets: {', '.join(result.get('sheets', []))}\nRelease it from /admin/orders/{order['id']}/deliver.")
    elif status == 'needs_review':
        send(config.NOTIFY_EMAIL, f"Needs review: {order['id']}", f"{order['address']}\n{result.get('reason', '')}")
    elif status == 'needs_info':
        send(order['email'], 'We need a few more measurements', 'Open your order link and fill in: ' + ', '.join(result.get('missing', [])))
    elif status == 'failed':
        send(config.NOTIFY_EMAIL, f"FAILED: {order['id']}", result.get('error', ''))


def on_delivered(order):
    # the portal keeps only the hash of the token, so the link in the first email is the one that works
    send(order['email'], 'Your ADU drawing set is ready', 'Download it from your order page, using the link in your first email from us.\n\nThe balance is due before the set is used for an application.')
