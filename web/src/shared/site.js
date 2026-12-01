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
      var api = intake.getAttribute('data-endpoint');
      if (!api || !window.fetch) return; // no endpoint configured: let the browser post the form
      e.preventDefault();
      var btn = intake.querySelector('button[type=submit]'); if (btn) btn.disabled = true;
      var data = {}; new FormData(intake).forEach(function (v, k) { data[k] = v; });
      fetch(api, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(data) })
        .then(function (r) { return r.json().then(function (j) { if (!r.ok || j.success === false) throw new Error(j.message || r.status); return j; }); })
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

  // Slideshow for the key numbers: auto-advance, pause on hover, dots, arrows, keyboard.
  document.querySelectorAll('.slides').forEach(function (sl) {
    var slides = sl.querySelectorAll('.slide'), dots = sl.querySelectorAll('.dot'), i = 0, timer, dur = 5200;
    sl.style.setProperty('--dur', dur + 'ms');
    function show(n) {
      var prev = i; i = (n + slides.length) % slides.length;
      slides.forEach(function (s, j) {
        s.classList.remove('leaving');
        if (j === i) s.setAttribute('data-active', ''); else { if (j === prev && prev !== i) s.classList.add('leaving'); s.removeAttribute('data-active'); }
      });
      dots.forEach(function (d, j) { if (j === i) d.setAttribute('aria-current', 'true'); else d.removeAttribute('aria-current'); });
      var n2 = slides[i].querySelector('[data-count]'); if (n2) countUp(n2);
      restart();
    }
    function restart() { clearInterval(timer); if (!reduce) timer = setInterval(function () { show(i + 1); }, dur); }
    dots.forEach(function (d, j) { d.addEventListener('click', function () { show(j); }); });
    var prevB = sl.querySelector('.prev'), nextB = sl.querySelector('.next');
    if (prevB) prevB.addEventListener('click', function () { show(i - 1); });
    if (nextB) nextB.addEventListener('click', function () { show(i + 1); });
    sl.addEventListener('mouseenter', function () { sl.classList.add('paused'); clearInterval(timer); });
    sl.addEventListener('mouseleave', function () { sl.classList.remove('paused'); restart(); });
    sl.addEventListener('keydown', function (e) { if (e.key === 'ArrowRight') show(i + 1); if (e.key === 'ArrowLeft') show(i - 1); });
    slides.forEach(function (s) { s.querySelectorAll('[data-count]').forEach(function (el) { if (cio) cio.unobserve(el); }); });
    // Start as soon as any part of it is on screen; show the first slide right away if observers are unavailable.
    if ('IntersectionObserver' in window) {
      var started = false;
      var sio = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting && !started) { started = true; show(0); sio.disconnect(); } }); }, { threshold: 0.1 });
      sio.observe(sl);
    } else { show(0); }
  });

  // Every text element rises in as it scrolls into view.
  (function () {
    var sel = 'h1, h2, h3, h4, p, li, dt, dd, summary, .field, .float, .sheet-card, .rule-card, .btn, .proof, .byline, .sources, caption, tr';
    var skip = '.hero .load, .result, .pane, .slide, .site-nav, .site-foot, .side, .mock';
    var els = Array.prototype.slice.call(document.querySelectorAll('main ' + sel.split(', ').join(', main ')));
    els = els.filter(function (el) { return !el.closest(skip) && !el.querySelector(sel.replace(/, /g, ',')); });
    els.forEach(function (el) {
      var idx = (el.parentNode.__tcount = (el.parentNode.__tcount || 0) + 1) - 1;
      el.classList.add('t'); el.style.setProperty('--i', Math.min(idx, 8));
    });
    if (reduce || !('IntersectionObserver' in window)) { els.forEach(function (el) { el.classList.add('in'); }); return; }
    var tio = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); tio.unobserve(e.target); } }); }, { rootMargin: '0px 0px -8% 0px' });
    els.forEach(function (el) { tio.observe(el); });
  })();

  window.fmt = function (n, unit) { if (n === null || n === undefined || isNaN(n)) return '—'; var s = Math.round(n).toLocaleString('en-US'); return unit ? s + ' ' + unit : s; };
})();
