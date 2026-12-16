"""The worker: claim paid orders one at a time and run Engine 2 on each.

Run it as its own process (python worker.py) or as a thread inside the API (WORKER_IN_PROCESS=1).
Claiming is a single atomic UPDATE, so several workers can share one database."""
import logging, socket, time
from . import config, db, pipeline, notify

log = logging.getLogger('portal.worker')


def process(order, name='worker'):
    quote = db.get_quote(order['quote_id'])
    intake = pipeline.Intake.model_validate(order.get('intake') or {})
    status, result = pipeline.run(order, quote, intake)
    fields = {'status': status, 'check_result': result}
    if status in ('drawn', 'needs_review') and result.get('set_key'): fields['set_key'] = result['set_key']; fields['drawn_at'] = db.now()
    if status == 'failed': fields['error'] = result.get('error')
    db.update_order(order['id'], actor='system', event=status, detail=result.get('reason') or result.get('error') or ', '.join(result.get('missing', [])) or None, **fields)
    notify.on_finished(db.get_order(order['id']), status, result)
    log.info('%s %s -> %s (%s)', name, order['id'], status, result.get('reason') or result.get('error') or '')
    return status


def once(name='worker'):
    """Process one order if there is one. Returns its status, or None when the queue is empty."""
    order = db.claim_next_paid(name)
    if not order: return None
    try:
        return process(order, name)
    except Exception as e:   # never let one order kill the loop
        log.exception('%s crashed on %s', name, order['id'])
        db.update_order(order['id'], actor='system', event='failed', detail=str(e), status='failed', error=f'{type(e).__name__}: {e}')
        return 'failed'


def loop(name=None, poll=None):
    name = name or socket.gethostname(); poll = poll or config.WORKER_POLL_SECONDS
    db.init(); log.info('%s polling every %ss', name, poll)
    while True:
        if once(name) is None: time.sleep(poll)
