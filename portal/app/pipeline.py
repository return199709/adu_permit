"""Engine 2: from an order to a drawing set.

answers.json (drawkit.permit's input) is built from the quote request, the customer's measurements (Intake) and
the address. Then: permit check -> permit draw -> run.py, in a per-order folder, as a subprocess with a timeout.
The result is a zip in storage and a status: drawn (every rule OK), needs_review (a rule is OVER, or the rule file
has unapproved rules), needs_info (measurements missing) or failed (the engine raised)."""
import io, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict
from . import config, storage

Side = Literal['north', 'east', 'south', 'west']
OPP = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east'}


class Rect(BaseModel):
    model_config = ConfigDict(extra='forbid')
    x: float = Field(ge=0, le=2000, description='feet from the west property line')
    y: float = Field(ge=0, le=2000, description='feet from the north property line')
    w: float = Field(gt=0, le=500)
    d: float = Field(gt=0, le=500)
    plate_ft: float = Field(default=9, gt=6, le=20)


class OtherArea(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(max_length=60)
    sf: float = Field(ge=0, le=20000)
    counts_as: Literal['living', 'garage', 'covered_patio', 'accessory'] = 'accessory'
    footprint: bool = True


class Opening(BaseModel):
    model_config = ConfigDict(extra='forbid')
    wall: Side
    type: Literal['door', 'window']
    offset: float = Field(ge=0, le=500)
    width: float = Field(gt=0, le=20)


class Point(BaseModel):
    model_config = ConfigDict(extra='forbid')
    x: float
    y: float


class Intake(BaseModel):
    """Measurements for Engine 2. Everything the cover, site and floor sheets need."""
    model_config = ConfigDict(extra='forbid')
    lot_width_ft: Optional[float] = Field(default=None, gt=10, le=2000)
    lot_depth_ft: Optional[float] = Field(default=None, gt=10, le=2000)
    front: Side = 'north'
    street_side: Optional[Side] = None
    corner_radius_ft: float = Field(default=0, ge=0, le=50)
    streets: dict[str, str] = Field(default_factory=dict)
    house: Optional[Rect] = None
    garage: Optional[Rect] = None
    other_areas: list[OtherArea] = Field(default_factory=list)
    second_floor_sf: float = Field(default=0, ge=0, le=20000)
    unit: Optional[Rect] = None
    unit_height_ft: Optional[float] = Field(default=None, gt=7, le=45)
    openings: list[Opening] = Field(default_factory=list)
    sewer_poc: Optional[Point] = None
    notes: str = Field(default='', max_length=2000)


REQUIRED = {'lot_width_ft': 'lot width', 'lot_depth_ft': 'lot depth', 'house': 'existing house position and size', 'unit': 'new unit position and size', 'unit_height_ft': 'height of the new unit'}


def missing(intake: Intake):
    return [label for field, label in REQUIRED.items() if getattr(intake, field) in (None, {}, [])]


def default_openings(house: Rect, unit: Rect):
    """A door on the wall that faces the house, a window on each other wall."""
    hx, hy = house.x + house.w / 2, house.y + house.d / 2
    ux, uy = unit.x + unit.w / 2, unit.y + unit.d / 2
    dx, dy = hx - ux, hy - uy
    facing = ('east' if dx > 0 else 'west') if abs(dx) > abs(dy) else ('south' if dy > 0 else 'north')
    out = [{'wall': facing, 'type': 'door', 'offset': 3, 'width': 3}]
    for wall in ('north', 'east', 'south', 'west'):
        if wall == facing: continue
        length = unit.w if wall in ('north', 'south') else unit.d
        if length >= 8: out.append({'wall': wall, 'type': 'window', 'offset': round(length / 2 - 2, 1), 'width': 4})
    return out


def answers_from(order, quote, intake: Intake):
    req = quote['request']; j = config.JURISDICTIONS[req['jurisdiction']]
    lot_area = float(req['lot_sqft'])
    wings = [{'name': 'House', **intake.house.model_dump(), 'counts_as': 'living'}]
    if intake.garage: wings.append({'name': 'Garage', **intake.garage.model_dump(), 'counts_as': 'garage'})
    unit = intake.unit
    openings = [o.model_dump() for o in intake.openings] or default_openings(intake.house, unit)
    name = f"{order['address'].split(',')[0].strip()} ADU"
    return {
        'project': {'name': name, 'address': [order['address'], j['name']], 'type': 'adu', 'zone': req.get('zone', ''),
                    'scope': f"New {req['kind']} {'two-story ' if req['stories'] == 2 else ''}accessory dwelling unit of {req['unit_sqft']:,.0f} square feet.",
                    'order_id': order['id']},
        'lot': {'width_ft': intake.lot_width_ft, 'depth_ft': intake.lot_depth_ft, 'area_sf': lot_area, 'corner_radius_ft': intake.corner_radius_ft,
                'front': intake.front, 'street_side': intake.street_side, 'streets': intake.streets},
        'existing': {'wings': wings, 'other_areas': [o.model_dump() for o in intake.other_areas], 'second_floor_sf': intake.second_floor_sf},
        'new': {'name': 'ADU', 'x': unit.x, 'y': unit.y, 'w': unit.w, 'd': unit.d, 'plate_ft': unit.plate_ft, 'height_ft': intake.unit_height_ft,
                'counts_as': 'living', 'openings': openings, 'rooms': [{'name': 'STUDIO', 'x': round(unit.w / 2, 1), 'y': round(unit.d / 2, 1)}]},
        'utilities': {'sewer_poc': intake.sewer_poc.model_dump() if intake.sewer_poc else None},
    }


def rules_status(jurisdiction):
    """How many engine rules the city has, and how many a person has approved."""
    sys.path.insert(0, str(config.ROOT))
    from drawkit.permit import schema
    path = config.JURISDICTIONS[jurisdiction]['engine_rules']
    if not path.exists(): return {'path': str(path), 'exists': False, 'rules': 0, 'reviewed': 0}
    r = schema.load(str(path))
    return {'path': str(path), 'exists': True, 'rules': len(r['rules']), 'reviewed': sum(1 for x in r['rules'] if x['reviewed']),
            'ids': [(x['id'], bool(x['reviewed'])) for x in r['rules']]}


def run(order, quote, intake: Intake, allow_draft=None):
    """Returns (status, result dict). Side effects: the set is stored under sets/<order>/."""
    allow_draft = config.ALLOW_DRAFT_RULES if allow_draft is None else allow_draft
    miss = missing(intake)
    if miss: return 'needs_info', {'missing': miss}
    jur = quote['request']['jurisdiction']; rs = rules_status(jur)
    if not rs['exists']: return 'failed', {'error': f'no engine rule file for {jur}'}
    if rs['reviewed'] == 0 and not allow_draft:
        return 'needs_review', {'reason': 'no approved rules', 'rules': rs, 'fix': f'python permit.py review {rs["path"]} --approve all --by "Your Name"'}

    sys.path.insert(0, str(config.ROOT))
    from drawkit.permit import check, generate, schema
    answers = answers_from(order, quote, intake)
    work = Path(tempfile.mkdtemp(prefix='order_')); proj = work / 'project'
    try:
        apath = work / 'answers.json'; json.dump(answers, open(apath, 'w'), indent=2)
        res = check.run(answers, schema.load(str(rs['path'])), allow_draft)
        rows = [{'rule': r[0], 'limit': r[1], 'proposed': r[2], 'status': r[3], 'note': r[4]} for r in res['rows']]
        over = [r for r in rows if r['status'] == 'OVER']; exc = [r for r in rows if r['status'] == 'NEEDS EXCEPTION']
        generate.draw(str(apath), str(rs['path']), str(proj), allow_draft)
        env = dict(os.environ, PYTHONPATH=str(config.ROOT))
        p = subprocess.run([sys.executable, str(config.ROOT / 'run.py'), str(proj)], cwd=str(config.ROOT), env=env,
                           capture_output=True, text=True, timeout=config.RUN_TIMEOUT_SECONDS)
        if p.returncode: return 'failed', {'error': 'run.py failed', 'stderr': p.stderr[-4000:], 'check': rows}
        out = proj / 'output'; pdfs = sorted(out.glob('*.pdf')); set_pdf = next((x for x in pdfs if x.name.endswith('_Permit_Set.pdf')), None)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.iterdir()): z.write(f, f.name)
            z.writestr('answers.json', json.dumps(answers, indent=2)); z.writestr('check.json', json.dumps(rows, indent=2))
        key = f"sets/{order['id']}/set.zip"; storage.put_bytes(key, buf.getvalue())
        if set_pdf: storage.put(f"sets/{order['id']}/set.pdf", set_pdf)
        result = {'check': rows, 'missing_answers': res['missing'], 'skipped_rules': res['skipped'], 'sheets': [x.name for x in pdfs],
                  'set_key': key, 'set_pdf': bool(set_pdf), 'build': p.stdout[-2000:]}
        if over: result['reason'] = f'{len(over)} rule(s) over the limit'; return 'needs_review', result
        if exc: result['reason'] = f'{len(exc)} rule(s) need an exception'; return 'needs_review', result
        if res['skipped']: result['reason'] = f"{res['skipped']} draft rule(s) not applied"; return 'needs_review', result
        return 'drawn', result
    except subprocess.TimeoutExpired:
        return 'failed', {'error': f'run.py exceeded {config.RUN_TIMEOUT_SECONDS}s'}
    except Exception as e:  # the engine raised; keep the message, not the traceback, for the customer
        return 'failed', {'error': f'{type(e).__name__}: {e}'}
    finally:
        shutil.rmtree(work, ignore_errors=True)
