"""Engine 1, part one: what the lot allows. The same arithmetic as the sites' check.js, in Python.

Each function takes a dict and returns {'eligible': bool|None, 'findings': [...], 'flags': [...], 'numbers': {...}}.
A finding is {key, label, value, detail}; a flag is {level: note|warn|stop, message}."""


def _n(v):
    try: return float(v) if v is not None else None
    except (TypeError, ValueError): return None


def _k(x, unit=''):
    return f'{round(x):,}' + (f' {unit}' if unit else '')


# What is behind the rear lot line sets the rear setback (LDC 25-2-773(B)(3), Code Interpretation CI2026-0002).
# The same keys as rear_neighbour in the Austin site's check.js. 'unknown' (or nothing) keeps the district's 10 ft.
REAR_5 = {'alley': 'the rear lot line is on an alley',
          'one_or_two_units': 'the lot behind holds a house, a duplex or two homes',
          'multifamily_or_commercial': 'the lot behind holds apartments or a commercial or industrial use'}
REAR_10 = {'three_units': 'a lot behind with three homes does not count',
           'park_or_special': 'a park or other special-purpose district behind does not count'}


def austin(q):
    zone = q.get('zone') if q.get('zone') in ('SF-1', 'SF-2', 'SF-3') else 'other'
    lot = _n(q.get('lot_sqft')); existing = _n(q.get('existing_footprint_sqft')) or 0; paving = _n(q.get('existing_paving_sqft')) or 0
    unit = _n(q.get('unit_sqft')); alley = bool(q.get('alley')); tree = bool(q.get('protected_tree')); corner = bool(q.get('corner_lot'))
    behind = 'alley' if alley else (q.get('rear_neighbour') or 'unknown')
    stories = int(q.get('stories') or 1); footprint = unit / stories if unit else None
    f, flags, eligible = [], [], True
    if not lot:
        return {'eligible': None, 'findings': [], 'flags': [{'level': 'stop', 'message': 'Lot area is needed.'}], 'numbers': {}}
    if zone == 'other':
        f.append({'key': 'units', 'label': 'Units', 'value': 'Depends on the district', 'detail': 'the HOME two- and three-unit rules apply only in SF-1, SF-2 and SF-3.'}); eligible = False
    elif lot >= 5750:
        f.append({'key': 'units', 'label': 'Units', 'value': 'Up to three', 'detail': 'the house included, attached or detached in any combination, under HOME Phase 1.'})
    elif lot >= 1800:
        f.append({'key': 'units', 'label': 'Units', 'value': 'One home only', 'detail': 'a lot under 5,750 sq ft qualifies for the small-lot rules, which allow a single dwelling unit.'}); eligible = False
    else:
        f.append({'key': 'units', 'label': 'Units', 'value': 'None added', 'detail': 'a lot under 1,800 sq ft is below the small-lot minimum.'}); eligible = False
    bc_max, ic_max = lot * 0.40, lot * 0.45
    bc_left, ic_left = bc_max - existing, ic_max - existing - paving
    f.append({'key': 'building_cover', 'label': 'Building cover', 'value': _k(bc_max, 'sq ft') + ' allowed', 'detail': f'40% of the lot. With {_k(existing, "sq ft")} built, {_k(max(bc_left, 0), "sq ft")} is left for a new footprint.'})
    front_yard = 'Separately, impervious cover in the front yard may be at most 40% of the yard, whether or not you add parking.'
    f.append({'key': 'impervious_cover', 'label': 'Impervious cover', 'value': _k(ic_max, 'sq ft') + ' allowed', 'detail': f'45% of the lot. After buildings and paving, {_k(max(ic_left, 0), "sq ft")} is left. {front_yard}'})
    if footprint:
        if footprint > bc_left: flags.append({'level': 'stop', 'message': f'A {_k(footprint, "sq ft")} footprint is over the building cover left ({_k(max(bc_left, 0), "sq ft")}). A second story or a smaller footprint brings it under.'})
        elif footprint > ic_left: flags.append({'level': 'warn', 'message': f'The footprint fits the building cover but is close to the impervious cover limit ({_k(max(ic_left, 0), "sq ft")} left).'})
        else: flags.append({'level': 'note', 'message': f'A {_k(footprint, "sq ft")} footprint fits inside both cover limits with {_k(bc_left - footprint, "sq ft")} of building cover to spare.'})
    if behind in REAR_5: rear, why = 5, f'Rear 5 ft because {REAR_5[behind]}.'
    elif behind in REAR_10: rear, why = 10, f"Rear 10 ft, the district's: {REAR_10[behind]}."
    else: rear, why = 10, ("Rear 10 ft, the district's, unless the lot qualifies for 5 ft: it does if the rear lot line is on an alley, or the lot behind holds "
                           'a house, a duplex, two homes, apartments, or a commercial or industrial use (not three homes or a park).')
    if corner: why += ' Street side 10 ft from the property line; on a Level 1 street, the greater of 5 ft from the line or 10 ft from the curb, so 10 ft from the line always works.'
    sides = '5 ft interior side; 10 ft street side' if corner else '5 ft sides'
    f.append({'key': 'setbacks', 'label': 'Setbacks', 'value': f'15 ft front; {rear} ft rear; {sides}', 'detail': why + ' Inside the Subchapter F boundary, floor area is also capped by ratio.'})
    f.append({'key': 'parking', 'label': 'Parking', 'value': 'None required', 'detail': 'at most four spaces may be in the front yard (on a corner lot, the front and street side yards together), and a garage or carport cannot sit in front of the house.'})
    reviews = ['Austin Water service plan verification', 'an address for the new unit', 'an Austin Energy service application if the unit gets its own meter']
    if tree:
        reviews.append('a tree review (cut and fill inside the half critical root zone of a 19-inch tree is limited to 4 inches)')
        flags.append({'level': 'warn', 'message': 'A protected tree can decide where the unit goes; its half critical root zone goes on the plot plan before the design is fixed.'})
    f.append({'key': 'reviews', 'label': 'Reviews the unit adds', 'value': f'{len(reviews)} before or with the application', 'detail': '; '.join(reviews) + '.'})
    return {'eligible': eligible, 'findings': f, 'flags': flags,
            'numbers': {'building_cover_max_sqft': bc_max, 'building_cover_left_sqft': bc_left, 'impervious_max_sqft': ic_max, 'impervious_left_sqft': ic_left,
                        'front_ft': 15, 'rear_ft': rear, 'side_ft': 5, 'street_side_ft': 10 if corner else None, 'footprint_sqft': footprint}}


def california(q):
    """The state floor (Gov. Code 66310-66342); a city's ordinance can allow more."""
    kind = q.get('kind') if q.get('kind') in ('detached', 'attached', 'conversion') else 'detached'
    lot = _n(q.get('lot_sqft')); house = _n(q.get('existing_sqft')) or 0; unit = _n(q.get('unit_sqft'))
    stories = int(q.get('stories') or 1); transit = bool(q.get('near_transit'))
    f, flags = [], []
    if not lot:
        return {'eligible': None, 'findings': [], 'flags': [{'level': 'stop', 'message': 'Lot area is needed.'}], 'numbers': {}}
    f.append({'key': 'units', 'label': 'Units you can add', 'value': 'Up to three', 'detail': 'one converted, one new detached, and one junior ADU inside the house.'})
    cap = None
    if kind == 'detached':
        f.append({'key': 'size', 'label': 'Guaranteed size', 'value': '800 sq ft by right', 'detail': 'and up to 1,200 sq ft unless the city caps it lower.'})
        if unit and unit > 1200: flags.append({'level': 'warn', 'message': f'{_k(unit, "sq ft")} is over the 1,200 sq ft the state guarantees for a detached unit; only the city ordinance can allow more.'})
        f.append({'key': 'setbacks', 'label': 'Setbacks', 'value': '4 ft', 'detail': 'at the side and rear lot lines, at most.'})
        h = 18 if transit else 16
        f.append({'key': 'height', 'label': 'Height', 'value': f'{h} ft', 'detail': 'plus 2 ft to match the roof pitch of the house.'})
    elif kind == 'attached':
        cap = max(800, min(1200, house * 0.5)) if house else None
        f.append({'key': 'size', 'label': 'Guaranteed size', 'value': _k(cap, 'sq ft') if cap else '800 to 1,200 sq ft', 'detail': 'half of the house floor area, never below 800.'})
        if unit and cap and unit > cap: flags.append({'level': 'warn', 'message': f'{_k(unit, "sq ft")} is over the {_k(cap, "sq ft")} the state guarantees for an attached unit on this house.'})
        f.append({'key': 'setbacks', 'label': 'Setbacks', 'value': '4 ft', 'detail': 'at the side and rear lot lines, at most.'})
        f.append({'key': 'height', 'label': 'Height', 'value': '25 ft', 'detail': 'or the height limit for the house if that is lower.'})
    else:
        f.append({'key': 'size', 'label': 'Guaranteed size', 'value': 'The existing structure', 'detail': 'plus up to 150 sq ft for a door or stairs.'})
        f.append({'key': 'setbacks', 'label': 'Setbacks', 'value': 'As built', 'detail': 'a converted garage or shed keeps the setbacks it has today.'})
        f.append({'key': 'height', 'label': 'Height', 'value': 'As built', 'detail': ''})
    f.append({'key': 'parking', 'label': 'Parking', 'value': 'None' if (kind == 'conversion' or transit) else 'At most one space', 'detail': '§ 66322.'})
    if unit:
        if unit <= 750: f.append({'key': 'impact_fees', 'label': 'Impact fees', 'value': 'None', 'detail': 'units of 750 sq ft or less are exempt (§ 66311.5).'})
        else:
            f.append({'key': 'impact_fees', 'label': 'Impact fees', 'value': 'Proportional', 'detail': 'charged in proportion to the house above 750 sq ft (§ 66311.5).'})
            flags.append({'level': 'warn', 'message': 'Trimming the unit to 750 sq ft removes impact fees entirely; worth pricing both ways.'})
    f.append({'key': 'review', 'label': 'Review', 'value': '60 days', 'detail': 'from a complete application, at staff level.'})
    return {'eligible': True, 'findings': f, 'flags': flags,
            'numbers': {'side_rear_ft': 4 if kind != 'conversion' else None, 'size_cap_sqft': cap, 'footprint_sqft': (unit / stories) if unit else None}}


CHECKS = {'austin_tx': austin, 'claremont_ca': california}
