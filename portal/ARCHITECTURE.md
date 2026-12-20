# Portal architecture

The portal turns the `drawkit` permit engine into a service: a homeowner gets a quote in two minutes, pays a deposit, and the first drawing set is produced without anyone at a terminal. Two engines, one small Python service.

## The two engines

| | Engine 1: Quote | Engine 2: Draw |
|---|---|---|
| Trigger | Customer submits lot + project numbers (and optionally uploads documents) | An order becomes `paid` |
| Input | `QuoteRequest`: jurisdiction, zone, lot area, existing footprint, unit size, attached/detached, stories, corner lot, alley, what is behind the rear lot line (Austin), protected tree | The order's `intake` (lot geometry, existing house, new unit) |
| Logic | `lotcheck.py` (the same rules as the site's lot check, in Python) + `pricing.json` (a deterministic price table) | `drawkit.permit.check` → `drawkit.permit.generate.draw` → `run.py` |
| Output | Allowance findings, flags, scope (sheets and third-party items), price with line items, deposit | A merged PDF set + DXF per sheet, zipped and stored; status `drawn` or `needs_review` |
| Human in the loop | None | Rule files are approved once per city (`permit.py review`). The output set is reviewed by you before delivery; nothing is sent to a plan reviewer automatically |

Uploads feed Engine 1 through an optional extraction step: Claude reads the survey, plat or appraisal record and proposes the intake fields with a confidence per field. The customer confirms them. Extraction pre-fills; it never bills or draws on its own.

## Why one Python service, not serverless

`drawkit` depends on reportlab, ezdxf and shapely, which do not run on Cloudflare Workers or Pages Functions. The static sites stay on Cloudflare Pages; the portal is one container with two processes:

```
                 ┌──────────────────────────── Cloudflare Pages ──────────────┐
  browser ─────▶ │ secondunitaustin.com  (static site + /portal page)          │
                 └─────────────────────────────┬──────────────────────────────┘
                                               │ fetch (CORS allow-listed)
                 ┌─────────────────────────────▼──────────────────────────────┐
                 │  portal  (one container, Render / Fly / any VPS)            │
                 │                                                             │
                 │  api  (FastAPI + uvicorn)            worker (poll loop)     │
                 │   /quote        Engine 1              claims `paid` orders  │
                 │   /orders       lifecycle             builds answers.json   │
                 │   /orders/{id}/files  uploads         permit check → draw   │
                 │   /orders/{id}/extract  Claude        run.py → zip set      │
                 │   /orders/{id}/checkout  Stripe       marks drawn/needs_review
                 │   /webhooks/stripe                    emails both parties   │
                 │   /admin/*      you                                          │
                 │         └──────────── SQLite (orders, quotes, files, events) │
                 │                       DATA_DIR  or  S3/R2 (uploads, sets)   │
                 └─────────────────────────────────────────────────────────────┘
                           │ optional               │ optional          │ optional
                       Stripe API              Anthropic API         Resend (email)
```

`WORKER_IN_PROCESS=1` runs the worker as a thread inside the API process, so the whole thing fits one $7/month instance. Split it into two processes when volume justifies it; nothing changes but the start command.

## Data model (SQLite, `portal/app/db.py`)

- `quotes` — id, jurisdiction, request JSON, result JSON, created. Immutable; an order points at one.
- `orders` — id, quote_id, status, customer (name, email, phone), address, intake JSON, access_token_hash, stripe_session_id, amount_cents, set_key (storage key of the zip), check_result JSON, error, timestamps.
- `files` — id, order_id, kind (survey | plat | appraisal | photo | other), original name, storage key, content type, size, sha256, created.
- `events` — order_id, at, actor (customer | system | admin | stripe), type, detail. The audit trail.

Order states: `draft → awaiting_payment → paid → running → drawn | needs_review | needs_info | failed → delivered`. The worker claims with a single `UPDATE ... WHERE status='paid'` so two workers never take one order.

SQLite is enough for hundreds of orders a month. The SQL is plain and the repository layer is 150 lines, so moving to Postgres is a connection-string change plus `?`→`%s`.

## API surface (`portal/app/main.py`)

Public (rate-limited, CORS allow-list, honeypot field):
- `POST /quote` → quote id + findings + price
- `POST /orders` (quote id + contact) → order id + access token (shown once, also in the magic link)
- `GET /orders/{id}` (token) → status, quote, intake, files, set download link when drawn
- `PUT /orders/{id}/intake` (token) → measurements for Engine 2
- `POST /orders/{id}/files` (token, multipart) → stored file; `GET /orders/{id}/files/{fid}`
- `POST /orders/{id}/extract` (token) → suggested intake from the uploaded documents (501 when no Anthropic key)
- `POST /orders/{id}/checkout` (token) → Stripe Checkout URL for the deposit (or `manual` when Stripe is not configured)
- `GET /orders/{id}/set` (token) → the zipped drawing set once drawn
- `POST /webhooks/stripe` → verified by signature; marks paid; queues

Admin (bearer `ADMIN_TOKEN`):
- `GET /admin/orders`, `GET /admin/orders/{id}`
- `POST /admin/orders/{id}/mark-paid` (manual invoices), `/requeue`, `/deliver`
- `GET /admin/rules/{jurisdiction}` → which engine rules are approved; the worker refuses draft rules unless `ALLOW_DRAFT_RULES=1`

`GET /health` for the host. OpenAPI docs at `/docs` only when `DEBUG=1`.

## Security

- **No accounts, no passwords.** Each order has a 32-byte random access token. Only its SHA-256 is stored; the token is returned once and lives in the customer's link. Comparison is constant-time.
- **Admin** is a single bearer token from the environment, compared constant-time. Rotate by changing the env var.
- **Input** is validated by Pydantic with bounds (lot 500–500 000 sq ft, unit 100–3 000, names ≤ 120 chars). Unknown fields are rejected.
- **Uploads**: PDF, JPEG, PNG and HEIC only, by magic bytes not by extension; 25 MB per file, 12 files per order; random storage names; never served under the original name; never executed or rendered server-side except by the extraction step, which sends them to the Anthropic API as documents.
- **Rate limits**: token bucket per IP in memory (`/quote` 30/min, `/orders` 10/min, uploads 20/min). Put Cloudflare in front for anything stronger.
- **Stripe**: webhook signature verified (`t=`/`v1=` HMAC-SHA256 with the endpoint secret, 5-minute tolerance). Amount in the webhook is checked against the order; a mismatch is logged and the order is not marked paid.
- **Engine isolation**: `run.py` runs as a subprocess with a timeout, in a per-order working folder, with no network needed. The intake is data; nothing from a customer is imported as code.
- **Secrets** come from the environment only (`.env.example` lists them). Nothing is logged that contains a token, key or email body.
- **CORS**: `ALLOWED_ORIGINS` is the two site origins. The admin routes are not CORS-exposed at all.

## Deployment

- `portal/Dockerfile` builds the engine and the portal into one image. `render.yaml` gains a `portal` web service with a 1 GB persistent disk at `DATA_DIR`. The same image runs on Fly.io or a VPS.
- Storage: `DATA_DIR` on the disk by default; set `S3_BUCKET` (+ endpoint and keys) to use Cloudflare R2, which keeps uploads and sets off the instance and makes the instance disposable.
- The Cloudflare Pages site talks to the portal at `PORTAL_URL`; put the API on `api.secondunitaustin.com` (a CNAME to the host) so cookies and CORS are simple.

## What stays manual, on purpose

1. **Approving a city's rules** (`python permit.py review drawkit/permit/rules/austin_tx.json --approve all --by "Your Name"`). Once per city, not per order.
2. **Reviewing the output set** before it goes to the customer (`/admin/orders/{id}/deliver`). The worker produces; you release.
3. **Stamped items.** Structural and energy sheets are priced as pass-throughs to a licensed engineer. The portal tracks them; it does not pretend to produce them.

## Costs at launch

Host $7/month (one instance, in-process worker), domain $11/year, Stripe 2.9% + 30¢ per payment, Anthropic extraction about 1–3¢ per document, Resend free tier for email, R2 free under 10 GB. Everything else in this folder is free.
