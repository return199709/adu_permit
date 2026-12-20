"""Engine 1: allowance + scope + price, deterministic, from a QuoteRequest and pricing.json."""
import json, hashlib
from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict
from . import config, lotcheck


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    jurisdiction: Literal['austin_tx', 'claremont_ca']
    zone: str = Field(default='other', max_length=16)
    lot_sqft: float = Field(ge=500, le=500_000)
    existing_footprint_sqft: float = Field(default=0, ge=0, le=50_000)
    existing_paving_sqft: float = Field(default=0, ge=0, le=50_000)
    existing_sqft: float = Field(default=0, ge=0, le=50_000, description='floor area of the house (California attached cap)')
    unit_sqft: float = Field(ge=100, le=3_000)
    kind: Literal['detached', 'attached', 'conversion'] = 'detached'
    stories: Literal[1, 2] = 1
    corner_lot: bool = False
    alley: bool = False
    rear_neighbour: Literal['unknown', 'alley', 'one_or_two_units', 'multifamily_or_commercial', 'three_units', 'park_or_special'] = Field(
        default='unknown', description='Austin: what is behind the rear lot line; sets a 5 or 10 ft rear setback (see lotcheck.REAR_5)')
    protected_tree: bool = False
    near_transit: bool = False
    has_survey: bool = False
    rush: bool = False
    company: str = Field(default='', max_length=0, description='honeypot; must stay empty')


_pricing = None


def pricing():
    global _pricing
    if _pricing is None:
        _pricing = json.load(open(config.PRICING_PATH))
    return _pricing


def build(req: QuoteRequest):
    p = pricing(); j = p['jurisdictions'][req.jurisdiction]
    allow = lotcheck.CHECKS[req.jurisdiction](req.model_dump())

    lines = [{'key': 'base', 'label': f'Permit drawing set, {config.JURISDICTIONS[req.jurisdiction]["name"]}', 'amount': j['base']},
             {'key': 'area', 'label': f'{req.unit_sqft:,.0f} sq ft at ${j["per_sqft"]:.2f}/sq ft', 'amount': round(req.unit_sqft * j['per_sqft'])}]
    adders = p['adders']
    if req.kind == 'attached': lines.append({'key': 'attached', **adders['attached']})
    if req.kind == 'conversion': lines.append({'key': 'conversion', **adders['conversion']})
    if req.stories == 2: lines.append({'key': 'second_story', **adders['second_story']})
    if req.corner_lot: lines.append({'key': 'corner_lot', **adders['corner_lot']})
    if req.protected_tree: lines.append({'key': 'protected_tree', **adders['protected_tree']})
    if req.rush: lines.append({'key': 'rush', **adders['rush']})
    total = sum(x['amount'] for x in lines)
    deposit = round(total * p['deposit_fraction'])

    third = []
    for key in j.get('pass_through', []):
        pt = p['pass_through'][key]
        if pt.get('always') or (key == 'survey' and not req.has_survey) or (pt.get('when') == 'protected_tree' and req.protected_tree):
            third.append({'key': key, 'label': pt['label'], 'estimate': pt['estimate']})

    stop = any(f['level'] == 'stop' for f in allow['flags']) or allow['eligible'] is False
    return {
        'jurisdiction': req.jurisdiction, 'jurisdiction_name': config.JURISDICTIONS[req.jurisdiction]['name'],
        'allowance': allow,
        'can_order': not stop,
        'scope': {'sheets': j['sheets'], 'third_party': third,
                  'note': 'The set is a first permit drawing set a plan reviewer can read. Stamped structural and energy sheets come from the engineers listed, at their prices.'},
        'price': {'currency': p['currency'], 'lines': lines, 'total': total, 'deposit': deposit, 'balance': total - deposit,
                  'third_party_estimate': sum(x['estimate'] for x in third)},
        'fingerprint': hashlib.sha256(json.dumps(req.model_dump(), sort_keys=True).encode()).hexdigest()[:16],
    }
