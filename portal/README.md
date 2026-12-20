# Portal: quote, order, draw

A FastAPI service that puts the `drawkit` permit engine behind a web form. Design and reasoning are in [ARCHITECTURE.md](ARCHITECTURE.md).

- **Engine 1, quote:** `POST /quote` returns what the lot allows, the scope, and a deterministic price from `pricing.json`.
- **Engine 2, draw:** when an order is paid, the worker builds `answers.json`, runs `permit.py check` and `draw`, then `run.py`, and stores the PDF/DXF set for your review.

## Run it locally

```bash
pip install -r portal/requirements.txt          # from the repository root
cd portal
export ADMIN_TOKEN=dev ALLOW_DRAFT_RULES=1 WORKER_IN_PROCESS=1 DEBUG=1
uvicorn app.main:app --reload
```

Open http://localhost:8000/portal and run a quote. `DEBUG=1` also serves the API docs at `/docs`. `ALLOW_DRAFT_RULES=1` lets the worker draw before you have approved the Austin rules; never set it in production.

Tests (they run the real engine once, about 5 seconds):

```bash
cd portal && python -m pytest tests -q
```

## Before the first real order

1. **Approve the city's rules.** `drawkit/permit/rules/austin_tx.json` was checked against LDC 25-2-773, the City's code interpretations CI2026-0001/0002 and the residential permit application, and approved on 2026-12-18. After any edit, check the changed rule against its source, paste the quote, then
   `python permit.py review drawkit/permit/rules/austin_tx.json --approve all --by "Your Name"`. The worker refuses draft rules unless `ALLOW_DRAFT_RULES=1`.
2. **Set the prices** in `portal/pricing.json`. Every number there is a placeholder.
3. **Env vars** from `.env.example`: `ADMIN_TOKEN`, `ALLOWED_ORIGINS`, `PUBLIC_URL`. Optional: Stripe (card deposits), Anthropic (reads uploaded surveys into the measurement fields), Resend (email), R2 (uploads off the instance).

## Deploy

`render.yaml` at the repository root defines the `adu-portal` service (Docker, 1 GB disk, worker in-process). In Render: New → Blueprint → this repo, branch `portal`. Then:

- Add `api.secondunitaustin.com` as its custom domain and the CNAME at Cloudflare.
- Stripe → Developers → Webhooks → endpoint `https://api.secondunitaustin.com/webhooks/stripe`, event `checkout.session.completed`; paste the signing secret into `STRIPE_WEBHOOK_SECRET`.
- Link the site: a "Get a quote" link to `https://api.secondunitaustin.com/portal`, or copy `app/static/portal.html` into the site and set `API` at the top of its script.

The same image runs anywhere Docker does (`docker build -f portal/Dockerfile .` from the root).

## Operating it

Everything you do is under `/admin` with `Authorization: Bearer $ADMIN_TOKEN`:

| | |
|---|---|
| `GET /admin/orders?status=drawn` | what is waiting for your review |
| `GET /admin/orders/{id}` | the order with its events, files, quote and check table |
| `GET /admin/orders/{id}/set` | download the zip (PDF set, DXF per sheet, answers.json, check.json) |
| `POST /admin/orders/{id}/deliver` | release it; the customer can download and gets an email |
| `POST /admin/orders/{id}/requeue` | run the worker again after you or the customer fix something |
| `POST /admin/orders/{id}/mark-paid` | when the deposit came by invoice instead of Stripe |
| `GET /admin/rules/austin_tx` | how many rules are approved |

Order states: `draft → awaiting_payment → paid → running → drawn | needs_review | needs_info | failed → delivered`. `needs_info` requeues itself when the customer saves the missing measurements.

## Layout

```
portal/
  ARCHITECTURE.md     the design
  pricing.json        the price table (yours to set)
  app/
    main.py           routes
    quote.py          Engine 1: QuoteRequest -> allowance + scope + price
    lotcheck.py       the lot rules in Python (same arithmetic as the sites' check.js)
    pipeline.py       Engine 2: Intake -> answers.json -> permit check/draw -> run.py -> zip
    worker.py         claims paid orders and runs the pipeline
    db.py             SQLite: quotes, orders, files, events
    security.py       order tokens, admin auth, rate limit, upload sniffing
    storage.py        disk or S3/R2 blobs
    payments.py       Stripe Checkout + webhook signature
    extract.py        optional: Claude reads uploads into Intake fields
    notify.py         optional: Resend email
    static/portal.html  the customer page
  worker.py           run the worker as its own process
  tests/              pytest, including a full order through the engine
  Dockerfile
```
