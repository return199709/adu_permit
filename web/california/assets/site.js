// Shared behaviour: header, menu, reveal, count-up, 3D tilt, guide scroll-spy, stepper, hero bar.
(function () {
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = window.matchMedia('(pointer: fine)').matches;

  // Header shadow on scroll.
  var head = document.querySelector('.site-head');
  function onScroll() { if (head) head.classList.toggle('scrolled', window.scrollY > 8); }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  // Mobile menu.
  var toggle = document.querySelector('.menu-toggle'), nav = document.querySelector('.site-nav');
  if (toggle && nav) {
    toggle.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  // Reveal on scroll (only elements that opt in with .reveal).
  var io = 'IntersectionObserver' in window ? new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, { rootMargin: '0px 0px -10% 0px' }) : null;
  document.querySelectorAll('.reveal').forEach(function (el) { if (io && !reduce) io.observe(el); else el.classList.add('in'); });

  // Count-up numbers: <span class="n" data-count="800" data-suffix=" sq ft">.
  function countUp(el) {
    var end = parseFloat(el.getAttribute('data-count')), dec = (el.getAttribute('data-count').split('.')[1] || '').length;
    var suffix = el.querySelector('small'); var sfx = suffix ? suffix.outerHTML : '';
    if (reduce) { el.innerHTML = end.toLocaleString('en-US', { minimumFractionDigits: dec }) + sfx; return; }
    var t0 = null, dur = 1100;
    function step(t) {
      if (!t0) t0 = t; var p = Math.min(1, (t - t0) / dur); p = 1 - Math.pow(1 - p, 3);
      el.innerHTML = (end * p).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) + sfx;
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  var cio = 'IntersectionObserver' in window ? new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { countUp(e.target); cio.unobserve(e.target); } });
  }, { threshold: .6 }) : null;
  document.querySelectorAll('[data-count]').forEach(function (el) { if (cio) cio.observe(el); else countUp(el); });

  // 3D stage: tilt with the pointer.
  var stage = document.querySelector('.stage'), tilt = stage && stage.querySelector('.tilt');
  if (stage && tilt && fine && !reduce) {
    stage.addEventListener('pointermove', function (e) {
      var r = stage.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
      tilt.style.transform = 'rotateX(' + (-y * 8).toFixed(2) + 'deg) rotateY(' + (x * 10).toFixed(2) + 'deg)';
    });
    stage.addEventListener('pointerleave', function () { tilt.style.transform = ''; });
  }
  // Scene API used by the lot check: resize the unit block in proportion to the lot.
  window.aduScene = {
    update: function (o) {
      var adu = document.querySelector('.block.adu'); if (!adu) return;
      var lot = o.lot_sqft || 6500, unit = o.unit_sqft || 800;
      var share = Math.max(.04, Math.min(.42, unit / lot));           // footprint share of the slab
      var slabArea = 440 * 340, area = slabArea * share * .9;
      var w = Math.round(Math.sqrt(area * 1.5)), d = Math.round(area / w);
      adu.style.setProperty('--w', Math.min(w, 300) + 'px'); adu.style.setProperty('--d', Math.min(d, 150) + 'px');
      adu.classList.toggle('over', !!o.over);
      var tag = adu.querySelector('.tag'); if (tag) tag.textContent = (unit ? Math.round(unit).toLocaleString('en-US') + ' sq ft' : 'New unit') + (o.over ? ' · over' : '');
    }
  };

  // Hero bar: carry the number into the lot check and scroll there.
  var bar = document.querySelector('form.bar');
  if (bar) {
    bar.addEventListener('submit', function (e) {
      e.preventDefault();
      var v = bar.querySelector('input').value, target = document.getElementById(bar.getAttribute('data-target') || 'lot');
      if (target && v) { target.value = v; target.dispatchEvent(new Event('input', { bubbles: true })); }
      var sec = document.getElementById('check'); if (sec) sec.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      if (target) setTimeout(function () { target.focus({ preventScroll: true }); }, 600);
    });
  }

  // Guide: reading progress, anchors on headings, scroll-spy for the side TOC.
  var article = document.querySelector('.article');
  if (article) {
    var bar2 = document.createElement('div'); bar2.className = 'progress'; document.body.appendChild(bar2);
    function prog() { var h = document.documentElement; var p = h.scrollTop / (h.scrollHeight - h.clientHeight); bar2.style.width = (p * 100).toFixed(2) + '%'; }
    window.addEventListener('scroll', prog, { passive: true }); prog();
    var links = document.querySelectorAll('.side a[href^="#"]');
    if (links.length && 'IntersectionObserver' in window) {
      var map = {}; links.forEach(function (l) { map[l.getAttribute('href').slice(1)] = l; });
      var sio = new IntersectionObserver(function (es) {
        es.forEach(function (e) { if (e.isIntersecting) { links.forEach(function (l) { l.classList.remove('active'); }); var l = map[e.target.id]; if (l) l.classList.add('active'); } });
      }, { rootMargin: '-20% 0px -70% 0px' });
      article.querySelectorAll('section[id]').forEach(function (s) { sio.observe(s); });
    }
  }

  // Stepper tabs.
  document.querySelectorAll('.stepper').forEach(function (st) {
    var tabs = st.querySelectorAll('.tab'), panes = st.querySelectorAll('.pane');
    function show(i) {
      tabs.forEach(function (t, j) { t.setAttribute('aria-selected', i === j ? 'true' : 'false'); t.tabIndex = i === j ? 0 : -1; });
      panes.forEach(function (p, j) { if (i === j) p.setAttribute('data-active', ''); else p.removeAttribute('data-active'); });
    }
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { show(i); });
      t.addEventListener('keydown', function (e) { if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { show((i + 1) % tabs.length); tabs[(i + 1) % tabs.length].focus(); } if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { show((i - 1 + tabs.length) % tabs.length); tabs[(i - 1 + tabs.length) % tabs.length].focus(); } });
    });
    show(0);
  });

  // Intake form: post as JSON to the API and confirm in place.
  var intake = document.querySelector('.intake form');
  if (intake) {
    var sent = intake.querySelector('.sent');
    intake.addEventListener('submit', function (e) {
      var api = intake.getAttribute('data-api');
      if (!api || !window.fetch) return; // no API configured: let the browser post the form
      e.preventDefault();
      var btn = intake.querySelector('button[type=submit]'); if (btn) btn.disabled = true;
      var data = {}; new FormData(intake).forEach(function (v, k) { data[k] = v; });
      fetch(api.replace(/\/$/, '') + '/submit', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function () {
          intake.querySelectorAll('.field, button').forEach(function (el) { el.style.display = 'none'; });
          if (sent) { sent.style.display = 'block'; sent.innerHTML = '<b>Sent.</b> We look up the lot and reply to ' + (data.email || 'you') + ' within two working days.'; }
        })
        .catch(function () {
          if (btn) btn.disabled = false;
          if (sent) { sent.style.display = 'block'; sent.textContent = 'That did not send. Email the same details to ' + (intake.getAttribute('data-email') || 'us') + ' and we will take it from there.'; }
        });
    });
  }

  window.fmt = function (n, unit) { if (n === null || n === undefined || isNaN(n)) return '—'; var s = Math.round(n).toLocaleString('en-US'); return unit ? s + ' ' + unit : s; };
})();
