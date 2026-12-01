// Quick lot check for Austin: the HOME rules for two- and three-unit lots in SF-1, SF-2 and SF-3.
// A pure function, window.aduLotCheck(input) -> result, drives the form on the page.
// Agents may call it directly or read rules.json. Overlays, neighbourhood plans, deed
// restrictions and the Subchapter F floor-area caps are not modelled here.
//
// input: { zone: 'SF-1'|'SF-2'|'SF-3'|'other', lot_sqft, existing_footprint_sqft,
//          existing_paving_sqft, unit_footprint_sqft, alley_at_rear: bool, protected_tree: bool }
// result: { jurisdiction, basis, checked, input, eligible, findings: [{key, label, value, detail}],
//           flags: [{level: 'note'|'warn'|'stop', message}], disclaimer }
(function () {
  function n(v) { var x = parseFloat(v); return isNaN(x) ? null : x; }
  function fmtN(x, unit) { if (x === null || x === undefined || isNaN(x)) return '—'; var s = Math.round(x).toLocaleString('en-US'); return unit ? s + ' ' + unit : s; }

  function aduLotCheck(input) {
    var zone = ['SF-1', 'SF-2', 'SF-3'].indexOf(input.zone) >= 0 ? input.zone : 'other';
    var lot = n(input.lot_sqft), existing = n(input.existing_footprint_sqft) || 0, paving = n(input.existing_paving_sqft) || 0, unit = n(input.unit_footprint_sqft);
    var alley = !!input.alley_at_rear, tree = !!input.protected_tree;
    var f = [], flags = [], eligible = true;
    var base = { jurisdiction: 'City of Austin, Texas (inside the city limits)', basis: 'the City of Austin\'s HOME amendments and Code Interpretation CI2026-0002', checked: '2026-11-18',
      input: { zone: zone, lot_sqft: lot, existing_footprint_sqft: existing, existing_paving_sqft: paving, unit_footprint_sqft: unit, alley_at_rear: alley, protected_tree: tree },
      disclaimer: 'An overlay, a neighbourhood plan, a deed restriction or the Subchapter F floor-area caps can change the answer. Confirm with a residential zoning appointment before you spend on design.' };

    if (!lot) {
      base.eligible = null; base.findings = []; base.flags = [{ level: 'stop', message: 'Lot area is needed. It is on the county appraisal record and on the city\'s Property Profile.' }];
      return base;
    }

    if (zone === 'other') {
      f.push({ key: 'units', label: 'Units', value: 'Depends on the district', detail: 'the HOME two- and three-unit rules apply only in SF-1, SF-2 and SF-3. Other districts have their own rules; the city\'s residential zoning staff can say what yours allows.' });
      eligible = false;
    } else if (lot >= 5750) {
      f.push({ key: 'units', label: 'Units', value: 'Up to three', detail: 'the house included, attached or detached in any combination, under HOME Phase 1.' });
    } else if (lot >= 1800) {
      f.push({ key: 'units', label: 'Units', value: 'One home only', detail: 'a lot under 5,750 sq ft qualifies for the small-lot rules, which allow a single dwelling unit, so no ADU under HOME. Some neighbourhood plans keep an older secondary-apartment option; ask before you give up.' });
      eligible = false;
    } else {
      f.push({ key: 'units', label: 'Units', value: 'None added', detail: 'a lot under 1,800 sq ft is below the small-lot minimum.' });
      eligible = false;
    }

    var bcMax = lot * 0.40, icMax = lot * 0.45;
    var bcLeft = bcMax - existing, icLeft = icMax - existing - paving;
    f.push({ key: 'building_cover', label: 'Building cover', value: fmtN(bcMax, 'sq ft') + ' allowed', detail: '40% of the lot. With ' + fmtN(existing, 'sq ft') + ' built, ' + fmtN(Math.max(bcLeft, 0), 'sq ft') + ' is left for a new footprint.', numbers: { max_sqft: bcMax, remaining_sqft: bcLeft } });
    f.push({ key: 'impervious_cover', label: 'Impervious cover', value: fmtN(icMax, 'sq ft') + ' allowed', detail: '45% of the lot. After buildings and paving, ' + fmtN(Math.max(icLeft, 0), 'sq ft') + ' is left for the unit, its walk and any new drive.', numbers: { max_sqft: icMax, remaining_sqft: icLeft } });
    if (unit) {
      if (unit > bcLeft) flags.push({ level: 'stop', message: 'A ' + fmtN(unit, 'sq ft') + ' footprint is over the building cover left (' + fmtN(Math.max(bcLeft, 0), 'sq ft') + '). A second story or a smaller footprint brings it under.' });
      else if (unit > icLeft) flags.push({ level: 'warn', message: 'The footprint fits the building cover, but the unit plus a walkway is close to the impervious cover limit (' + fmtN(Math.max(icLeft, 0), 'sq ft') + ' left). Permeable paving or removing old concrete can help.' });
      else flags.push({ level: 'note', message: 'A ' + fmtN(unit, 'sq ft') + ' footprint fits inside both cover limits with ' + fmtN(bcLeft - unit, 'sq ft') + ' of building cover to spare.' });
    }

    f.push({ key: 'setbacks', label: 'Setbacks', value: '15 ft front; rear ' + (alley ? '5 ft at the alley' : 'the district\'s, 10 ft in SF-1 to SF-3') + '; sides the district\'s, 5 ft', detail: 'inside the Subchapter F boundary, floor area is also capped by ratio for the site and each unit.', numbers: { front_ft: 15, rear_ft: alley ? 5 : 10, side_ft: 5 } });
    f.push({ key: 'height', label: 'Height', value: 'The base district\'s limit', detail: 'the 32-ft Subchapter F cap is for a lot with one house, not two or three units.' });
    f.push({ key: 'parking', label: 'Parking', value: 'None required', detail: 'if you add a space, front-yard paving is capped at 40% and a garage cannot sit in front of the house.' });

    var reviews = ['Austin Water service plan verification before the application, with a stamped plot plan', 'an address for the new unit from Address Management Services', 'an Austin Energy service planning application if the unit gets its own meter'];
    if (tree) reviews.push('a tree review, since cut and fill inside the half critical root zone of a 19-inch tree is limited to 4 inches');
    f.push({ key: 'reviews', label: 'Reviews the unit adds', value: reviews.length + ' before or with the application', detail: reviews.join('; ') + '.', items: reviews });
    if (tree) flags.push({ level: 'warn', message: 'A protected tree can decide where the unit goes. Its half critical root zone needs to be on the plot plan before the design is fixed.' });

    base.eligible = eligible; base.findings = f; base.flags = flags;
    return base;
  }
  window.aduLotCheck = aduLotCheck;

  // Page wiring: live results as you type, meters, and the 3D scene.
  var form = document.getElementById('lotcheck');
  var out = document.getElementById('result');
  if (!form || !out) return;
  function val(name) { var el = form.elements[name]; return el ? el.value : ''; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function render() {
    var r = aduLotCheck({ zone: val('zone'), lot_sqft: val('lot'), existing_footprint_sqft: val('existing'), existing_paving_sqft: val('paving'), unit_footprint_sqft: val('unit'), alley_at_rear: form.elements['alley'].checked, protected_tree: form.elements['tree'].checked });
    var html;
    if (r.eligible === null) {
      html = '<h3>Your lot, under the HOME rules</h3><p class="empty">' + esc(r.flags[0].message) + '</p>';
    } else {
      var unit = r.input.unit_footprint_sqft;
      html = '<h3>' + (r.eligible ? 'Your lot, under the HOME rules' : 'What this lot allows') + '</h3><div class="rows">';
      r.findings.forEach(function (x) {
        var meter = '';
        if (x.numbers && x.numbers.max_sqft) {
          var used = x.numbers.max_sqft - x.numbers.remaining_sqft + (unit || 0);
          meter = '<div class="meter"><i class="' + (used > x.numbers.max_sqft ? 'over' : '') + '" style="width:' + Math.min(100, used / x.numbers.max_sqft * 100).toFixed(0) + '%"></i></div>';
        }
        html += '<div class="row"><div class="k">' + esc(x.label) + '</div><div class="v"><b>' + esc(x.value) + '</b><span>' + esc(x.detail || '') + '</span>' + meter + '</div></div>';
      });
      html += '</div>';
      r.flags.forEach(function (x) { html += '<div class="flag ' + x.level + '">' + esc(x.message) + '</div>'; });
      html += '<p><a class="btn small" href="start.html">Check this lot in full</a></p>';
      html += '<p class="fine">Based on ' + esc(r.basis) + ', inside the city limits. ' + esc(r.disclaimer) + '</p>';
    }
    html += '<script type="application/json" class="lot-check-result">' + JSON.stringify(r).replace(/</g, '\\u003c') + '<\/script>';
    out.innerHTML = html;
    var over = r.flags.some(function (x) { return x.level === 'stop' && /footprint/.test(x.message); }) || r.eligible === false;
    if (window.aduScene) window.aduScene.update({ lot_sqft: r.input.lot_sqft, unit_sqft: r.input.unit_footprint_sqft, over: over });
  }
  var timer;
  form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(render, 250); });
  form.addEventListener('submit', function (e) { e.preventDefault(); render(); out.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); });
})();
