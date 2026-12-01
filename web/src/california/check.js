// Quick lot check for California: the state floor in Government Code 66310-66342.
// A pure function, window.aduLotCheck(input) -> result, drives the form on the page.
// Agents may call it directly or read rules.json; the function knows nothing about a
// particular city's ordinance, which can allow more, and overlays can change the answer.
//
// input: { use: 'sfr'|'mf', kind: 'detached'|'attached'|'conversion', lot_sqft, house_sqft,
//          unit_sqft, bedrooms: 0|1|2, near_transit: bool }
// result: { jurisdiction, basis, checked, input, findings: [{key, label, value, detail}],
//           flags: [{level: 'note'|'warn'|'stop', message}], disclaimer }
(function () {
  function n(v) { var x = parseFloat(v); return isNaN(x) ? null : x; }
  function fmtN(x, unit) { if (x === null || x === undefined || isNaN(x)) return '—'; var s = Math.round(x).toLocaleString('en-US'); return unit ? s + ' ' + unit : s; }

  function aduLotCheck(input) {
    var use = input.use === 'mf' ? 'mf' : 'sfr';
    var kind = ['detached', 'attached', 'conversion'].indexOf(input.kind) >= 0 ? input.kind : 'detached';
    var lot = n(input.lot_sqft), house = n(input.house_sqft), unit = n(input.unit_sqft);
    var beds = parseInt(input.bedrooms, 10) || 0;
    var transit = !!input.near_transit;
    var f = [], flags = [];

    if (use === 'sfr') {
      f.push({ key: 'units', label: 'Units you can add', value: 'Up to three', detail: 'one unit converted from existing space, one new detached unit, and one junior ADU inside the house (Gov. Code § 66323).' });
    } else {
      f.push({ key: 'units', label: 'Units you can add', value: 'Conversions plus up to eight detached', detail: 'converted units up to a quarter of the existing unit count (at least one), and detached units up to the number of units already on the lot, capped at eight (§ 66323).' });
    }

    var cityFloor = beds >= 2 ? 1000 : 850;
    var bedLabel = beds >= 2 ? 'two-bedroom' : (beds === 1 ? 'one-bedroom' : 'studio');
    if (kind === 'detached') {
      f.push({ key: 'size', label: 'Guaranteed size', value: '800 sq ft by right', detail: 'and up to 1,200 sq ft unless your city caps it lower. The city cannot cap a ' + bedLabel + ' below ' + fmtN(cityFloor, 'sq ft') + ' (§ 66321).' });
      if (unit && unit > 1200) flags.push({ level: 'warn', message: fmtN(unit, 'sq ft') + ' is over the 1,200 sq ft the state guarantees for a detached unit. Only your city\'s ordinance can allow more.' });
    } else if (kind === 'attached') {
      var half = house ? house * 0.5 : null;
      var cap = half ? Math.min(1200, Math.max(800, half)) : null;
      f.push({ key: 'size', label: 'Guaranteed size', value: cap ? fmtN(cap, 'sq ft') : '800 to 1,200 sq ft', detail: 'half of the house\'s floor area' + (half ? ' (' + fmtN(half, 'sq ft') + ')' : '') + ', never less than 800 and never required above 1,200 (§ 66321).' });
      if (unit && cap && unit > cap) flags.push({ level: 'warn', message: fmtN(unit, 'sq ft') + ' is over the ' + fmtN(cap, 'sq ft') + ' the state guarantees for an attached unit on a ' + fmtN(house, 'sq ft') + ' house.' });
    } else {
      f.push({ key: 'size', label: 'Guaranteed size', value: 'The existing structure', detail: 'plus up to 150 sq ft added for a door or stairs. Size limits for a conversion follow the walls that are already there (§ 66323).' });
    }
    if (unit && lot) {
      f.push({ key: 'lot_share', label: 'Share of the lot', value: (unit / lot * 100).toFixed(1) + '%', detail: 'of ' + fmtN(lot, 'sq ft') + '. Lot coverage cannot be used to block an 800 sq ft unit; above that your city\'s coverage limit can apply.' });
    }

    if (kind === 'conversion') {
      f.push({ key: 'setbacks', label: 'Setbacks', value: 'As built', detail: 'a converted garage or shed keeps the setbacks it has today.' });
      f.push({ key: 'height', label: 'Height', value: 'As built', detail: 'a new unit built in the same footprint can match the existing height and setbacks.' });
    } else {
      f.push({ key: 'setbacks', label: 'Setbacks', value: '4 ft', detail: 'at the side and rear lot lines, at most. The front setback is your city\'s, but it cannot be used to stop an 800 sq ft unit (§ 66321).' });
      if (kind === 'attached') {
        f.push({ key: 'height', label: 'Height', value: '25 ft', detail: 'or the height limit for the house if that is lower.' });
      } else {
        var h = (transit || use === 'mf') ? 18 : 16;
        f.push({ key: 'height', label: 'Height', value: h + ' ft', detail: (transit ? 'because of the transit stop, ' : (use === 'mf' ? 'on a multifamily lot, ' : '')) + 'plus 2 ft to match the roof pitch of the house. Your city may allow more.' });
      }
    }

    if (kind === 'conversion') {
      f.push({ key: 'parking', label: 'Parking', value: 'None', detail: 'can be required for a conversion, and the garage spaces you lose do not have to be replaced (§ 66322).' });
    } else if (transit) {
      f.push({ key: 'parking', label: 'Parking', value: 'None', detail: 'can be required within a half-mile walk of transit (§ 66322).' });
    } else {
      f.push({ key: 'parking', label: 'Parking', value: 'At most one space', detail: 'and none if the lot is in a historic district, has permit parking the unit cannot get, or is within a block of car share (§ 66322).' });
    }

    if (unit && unit <= 750) {
      f.push({ key: 'impact_fees', label: 'Impact fees', value: 'None', detail: 'units of 750 sq ft of interior space or less are exempt' + (unit < 500 ? ', and under 500 sq ft school fees are not triggered either' : '') + ' (§ 66311.5).' });
    } else if (unit) {
      f.push({ key: 'impact_fees', label: 'Impact fees', value: 'Proportional', detail: 'above 750 sq ft, impact fees are charged in proportion to the house\'s floor area, not at a flat rate (§ 66311.5).' });
      flags.push({ level: 'warn', message: 'Trimming the unit to 750 sq ft removes impact fees entirely; worth pricing both ways.' });
    } else {
      f.push({ key: 'impact_fees', label: 'Impact fees', value: 'None at 750 sq ft or less', detail: 'proportional above (§ 66311.5).' });
    }
    f.push({ key: 'review', label: 'Review', value: '60 days', detail: 'from a complete application, at staff level. The city has 15 business days to say whether the application is complete, and a complete one not acted on in 60 days is deemed approved (§ 66317).' });

    if (use === 'sfr' && kind === 'conversion' && unit && unit <= 500) {
      flags.push({ level: 'note', message: 'At ' + fmtN(unit, 'sq ft') + ' inside the house this could also be a junior ADU, which skips impact fees and can share a bathroom but then requires the owner to live on the lot.' });
    }

    return {
      jurisdiction: 'California (statewide floor)',
      basis: 'Government Code §§ 66310–66342 as summarised in HCD\'s April 2026 fact sheet',
      checked: '2026-11-18',
      input: { use: use, kind: kind, lot_sqft: lot, house_sqft: house, unit_sqft: unit, bedrooms: beds, near_transit: transit },
      findings: f,
      flags: flags,
      disclaimer: 'Your city\'s ordinance, the coastal zone, a historic district or a very high fire hazard area can change the answer. Confirm with your planning counter before you spend on design.'
    };
  }
  window.aduLotCheck = aduLotCheck;

  // Page wiring: live results as you type, meters, and the 3D scene.
  var form = document.getElementById('lotcheck');
  var out = document.getElementById('result');
  if (!form || !out) return;
  function val(name) { var el = form.elements[name]; return el ? el.value : ''; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function render() {
    var r = aduLotCheck({ use: val('use'), kind: val('kind'), lot_sqft: val('lot'), house_sqft: val('house'), unit_sqft: val('unit'), bedrooms: val('beds'), near_transit: form.elements['transit'].checked });
    var unit = r.input.unit_sqft, lot = r.input.lot_sqft;
    var over = r.flags.some(function (x) { return x.level === 'warn' && /over the/.test(x.message); });
    var html = '<h3>Your lot, under the state floor</h3><div class="rows">';
    r.findings.forEach(function (x) {
      var meter = '';
      if (x.key === 'size' && unit && r.input.kind !== 'conversion') { var cap = 1200; meter = '<div class="meter"><i class="' + (unit > cap ? 'over' : '') + '" style="width:' + Math.min(100, unit / cap * 100).toFixed(0) + '%"></i></div>'; }
      if (x.key === 'lot_share' && unit && lot) { meter = '<div class="meter"><i style="width:' + Math.min(100, unit / lot * 250).toFixed(0) + '%"></i></div>'; }
      html += '<div class="row"><div class="k">' + esc(x.label) + '</div><div class="v"><b>' + esc(x.value) + '</b><span>' + esc(x.detail || '') + '</span>' + meter + '</div></div>';
    });
    html += '</div>';
    r.flags.forEach(function (x) { html += '<div class="flag ' + x.level + '">' + esc(x.message) + '</div>'; });
    html += '<p><a class="btn small" href="start.html">Check this lot against my city\'s rules</a></p>';
    html += '<p class="fine">Based on ' + esc(r.basis) + '. ' + esc(r.disclaimer) + '</p>';
    html += '<script type="application/json" class="lot-check-result">' + JSON.stringify(r).replace(/</g, '\\u003c') + '<\/script>';
    out.innerHTML = html;
    if (window.aduScene) window.aduScene.update({ lot_sqft: lot, unit_sqft: unit, over: over });
  }
  var timer;
  form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(render, 250); });
  form.addEventListener('submit', function (e) { e.preventDefault(); render(); out.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); });
})();
