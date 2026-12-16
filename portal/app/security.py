"""Tokens, admin auth, rate limiting, upload sniffing."""
import hashlib, hmac, secrets, time, threading
from fastapi import Header, HTTPException, Query, Request
from . import config


# ---- order access tokens: random, only the hash is stored
def new_token():
    return secrets.token_urlsafe(32)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def check_token(order, token):
    if not order or not token: return False
    return hmac.compare_digest(order['token_hash'], token_hash(token))


def order_token(request: Request, t: str = Query(default=''), x_order_token: str = Header(default='')):
    return t or x_order_token


# ---- admin
def require_admin(authorization: str = Header(default=''), token: str = Query(default='')):
    given = token or authorization.replace('Bearer ', '', 1).strip()
    if not config.ADMIN_TOKEN or not given or not hmac.compare_digest(given, config.ADMIN_TOKEN):
        raise HTTPException(401, 'admin token required')
    return True


# ---- per-IP token bucket
class RateLimiter:
    def __init__(self):
        self.buckets = {}; self.lock = threading.Lock()

    def allow(self, key, rate_per_min, burst=None):
        burst = burst or rate_per_min
        with self.lock:
            now = time.monotonic(); tokens, last = self.buckets.get(key, (burst, now))
            tokens = min(burst, tokens + (now - last) * rate_per_min / 60)
            if tokens < 1:
                self.buckets[key] = (tokens, now); return False
            self.buckets[key] = (tokens - 1, now)
            if len(self.buckets) > 10000:   # keep memory bounded
                for k in list(self.buckets)[:5000]: self.buckets.pop(k, None)
            return True


limiter = RateLimiter()


def client_ip(request: Request):
    fwd = request.headers.get('cf-connecting-ip') or request.headers.get('x-forwarded-for', '')
    return (fwd.split(',')[0].strip() if fwd else None) or (request.client.host if request.client else '?')


def rate_limit(name, per_min):
    def dep(request: Request):
        if not limiter.allow(f'{name}:{client_ip(request)}', per_min):
            raise HTTPException(429, 'too many requests; try again in a minute')
    return dep


# ---- uploads: decide the type from the bytes, not the name
MAGIC = [
    (b'%PDF-', 'application/pdf', '.pdf'),
    (b'\xff\xd8\xff', 'image/jpeg', '.jpg'),
    (b'\x89PNG\r\n\x1a\n', 'image/png', '.png'),
]


def sniff(head: bytes):
    for sig, ctype, ext in MAGIC:
        if head.startswith(sig): return ctype, ext
    if len(head) >= 12 and head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'mif1', b'msf1', b'heif'):
        return 'image/heic', '.heic'
    return None, None
