"""Optional: read the customer's survey, plat, appraisal record or photos and propose Intake fields.

Calls the Anthropic Messages API with the documents attached and a tool whose schema is the Intake model, so the
answer is structured. Every field comes back with a confidence; the customer confirms before anything is drawn.
Without ANTHROPIC_API_KEY this module reports itself unavailable."""
import base64, json, tempfile
import httpx
from . import config, storage, pipeline

API = 'https://api.anthropic.com/v1/messages'

TOOL = {
    'name': 'propose_intake',
    'description': 'Record the lot and building measurements found in the documents, in feet, as the Intake schema asks for them. '
                   'Coordinates are feet from the north-west corner of the lot: x east, y south. Leave a field out when the documents do not show it.',
    'input_schema': {'type': 'object', 'properties': {
        'intake': pipeline.Intake.model_json_schema(),
        'confidence': {'type': 'object', 'additionalProperties': {'type': 'number', 'minimum': 0, 'maximum': 1}, 'description': 'per top-level Intake field'},
        'evidence': {'type': 'object', 'additionalProperties': {'type': 'string'}, 'description': 'per field: which document and where'},
        'questions': {'type': 'array', 'items': {'type': 'string'}, 'description': 'what the documents did not settle'}},
        'required': ['intake', 'confidence', 'questions']},
}


def configured():
    return bool(config.ANTHROPIC_API_KEY)


def _block(f, data: bytes):
    b64 = base64.b64encode(data).decode()
    if f['content_type'] == 'application/pdf':
        return {'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': b64}, 'title': f['name']}
    if f['content_type'] in ('image/jpeg', 'image/png'):
        return {'type': 'image', 'source': {'type': 'base64', 'media_type': f['content_type'], 'data': b64}}
    return None   # HEIC is not accepted by the API; the customer is told to upload a JPEG


def propose(order, quote, files):
    blocks, skipped = [], []
    for f in files:
        if f['size'] > 20 * 1024 * 1024: skipped.append(f['name']); continue
        data = storage.open_stream(f['key']).read()
        b = _block(f, data)
        if b: blocks.append(b)
        else: skipped.append(f['name'])
    if not blocks: return {'ok': False, 'error': 'no readable documents (PDF, JPEG or PNG)', 'skipped': skipped}
    req = quote['request']
    blocks.append({'type': 'text', 'text':
        f"These documents belong to a homeowner at {order['address']} ({config.JURISDICTIONS[req['jurisdiction']]['name']}) who wants a "
        f"{req['kind']} accessory dwelling unit of about {req['unit_sqft']:,.0f} sq ft; the lot is about {req['lot_sqft']:,.0f} sq ft. "
        'Fill the Intake from what the documents actually show: lot width and depth along the property lines, which line is the street front, '
        'the existing house as a rectangle measured from the north and west property lines, and the proposed unit if a sketch shows one. '
        'Do not guess numbers that are not on the page; leave them out and list a question instead.'})
    body = {'model': config.ANTHROPIC_MODEL, 'max_tokens': 2000, 'tools': [TOOL], 'tool_choice': {'type': 'tool', 'name': 'propose_intake'},
            'messages': [{'role': 'user', 'content': blocks}]}
    r = httpx.post(API, json=body, timeout=120, headers={'x-api-key': config.ANTHROPIC_API_KEY, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    if r.status_code != 200: return {'ok': False, 'error': f'extraction service returned {r.status_code}', 'skipped': skipped}
    use = next((c for c in r.json().get('content', []) if c.get('type') == 'tool_use'), None)
    if not use: return {'ok': False, 'error': 'no structured answer', 'skipped': skipped}
    inp = use['input']
    try:
        intake = pipeline.Intake.model_validate(inp.get('intake', {}))
    except Exception as e:
        return {'ok': False, 'error': f'proposed intake did not validate: {e}', 'raw': inp.get('intake'), 'skipped': skipped}
    return {'ok': True, 'intake': intake.model_dump(exclude_none=True), 'confidence': inp.get('confidence', {}), 'evidence': inp.get('evidence', {}),
            'questions': inp.get('questions', []), 'still_missing': pipeline.missing(intake), 'skipped': skipped}
