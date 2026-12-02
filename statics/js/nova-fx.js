/* NOVA · FX layer — progressive enhancement only (no content or behaviour of the shop is changed).
   Scroll progress bar, cursor glow, staggered reveal, card tilt + spotlight, hero parallax,
   ticker marquee, magnetic CTAs. Everything is skipped under prefers-reduced-motion. */
(function () {
  'use strict';
  var doc = document;
  var $ = function (s, r) { return (r || doc).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || doc).querySelectorAll(s)); };
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  var raf = window.requestAnimationFrame || function (f) { return setTimeout(f, 16); };

  /* ---- Heart pop (feedback on click, harmless if the form then reloads) ---- */
  doc.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.nv-heart button, .wishlist-button');
    if (!b) return;
    b.classList.remove('nvx-pop'); void b.offsetWidth; b.classList.add('nvx-pop');
  });

  if (reduce) return;

  /* ---- Scroll progress (RTL: grows from the right) ---- */
  var bar = doc.createElement('div');
  bar.className = 'nvx-progress';
  bar.setAttribute('aria-hidden', 'true');
  doc.body.appendChild(bar);
  var ticking = false;
  function progress() {
    ticking = false;
    var h = doc.documentElement.scrollHeight - window.innerHeight;
    var p = h > 0 ? Math.min(1, Math.max(0, (window.pageYOffset || 0) / h)) : 0;
    bar.style.transform = 'scaleX(' + p + ')';
  }
  window.addEventListener('scroll', function () { if (!ticking) { ticking = true; raf(progress); } }, { passive: true });
  window.addEventListener('resize', progress);
  progress();

  /* ---- Cursor glow (desktop only) ---- */
  if (fine) {
    var glow = doc.createElement('div');
    glow.className = 'nvx-cursor';
    glow.setAttribute('aria-hidden', 'true');
    doc.body.appendChild(glow);
    var gx = 0, gy = 0, gt = 0;
    window.addEventListener('pointermove', function (e) {
      gx = e.clientX; gy = e.clientY;
      if (!gt) { gt = raf(function () { gt = 0; glow.style.transform = 'translate3d(' + gx + 'px,' + gy + 'px,0)'; glow.classList.add('on'); }); }
    }, { passive: true });
    doc.addEventListener('mouseleave', function () { glow.classList.remove('on'); });
  }

  /* ---- Staggered reveal on scroll ---- */
  // The older section-level reveal in nova-ux.js is neutralised so the two don't stack.
  $$('.nv-reveal').forEach(function (el) { el.classList.add('in'); });
  var selectors = [
    '.nv-sec-head', '.nv-stats', '.nv-cattile', '.nv-aud', '.nv-banner', '.nv-brand-chip',
    '.nv-trust2 > *', '.nv-why-intro', '.nv-why-grid > div', '.nv-steps li', '.nv-faq details',
    '.nv-grid > .nv-card', '.product-grid > .product-card', '.nv-rail-track > *',
    '.cart-item', '.cart-summary', '.checkout-card', '.checkout-side', '.order-card',
    '.detail-points > div', '.spec-card', '.reviews-box', '.page-heading', '.cat-head',
    '.category-header', '.filter-card', '.account-card', '.footer-grid > div'
  ];
  if ('IntersectionObserver' in window) {
    var seen = [];
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add('in');
        io.unobserve(en.target);
      });
    }, { rootMargin: '0px 0px -6% 0px', threshold: 0.04 });
    $$(selectors.join(',')).forEach(function (el) {
      if (seen.indexOf(el) > -1 || el.closest('[hidden]')) return;
      seen.push(el);
      var sibs = el.parentNode ? el.parentNode.children : [];
      var idx = Array.prototype.indexOf.call(sibs, el);
      el.style.setProperty('--d', Math.min(idx, 9) * 70 + 'ms');
      el.classList.add('nvx-reveal');
      io.observe(el);
    });
  }

  /* ---- Product cards: spotlight + 3D tilt ---- */
  if (fine) {
    doc.addEventListener('pointermove', function (e) {
      var card = e.target.closest && e.target.closest('.nv-card, .product-card');
      if (!card) return;
      var r = card.getBoundingClientRect();
      var x = e.clientX - r.left, y = e.clientY - r.top;
      var px = x / r.width - 0.5, py = y / r.height - 0.5;
      card.classList.add('is-tilting');
      card.style.setProperty('--mx', x + 'px');
      card.style.setProperty('--my', y + 'px');
      card.style.setProperty('--ry', (px * 9).toFixed(2) + 'deg');
      card.style.setProperty('--rx', (-py * 9).toFixed(2) + 'deg');
    }, { passive: true });
    doc.addEventListener('pointerout', function (e) {
      var card = e.target.closest && e.target.closest('.nv-card, .product-card');
      if (!card || (e.relatedTarget && card.contains(e.relatedTarget))) return;
      card.classList.remove('is-tilting');
      card.style.setProperty('--rx', '0deg');
      card.style.setProperty('--ry', '0deg');
    });
  }

  /* ---- Hero parallax ---- */
  var hero = $('[data-hero]');
  if (hero && fine) {
    hero.addEventListener('pointermove', function (e) {
      var r = hero.getBoundingClientRect();
      hero.style.setProperty('--px', (((e.clientX - r.left) / r.width - 0.5) * -2).toFixed(3));
      hero.style.setProperty('--py', (((e.clientY - r.top) / r.height - 0.5) * 2).toFixed(3));
    }, { passive: true });
    hero.addEventListener('pointerleave', function () {
      hero.style.setProperty('--px', 0); hero.style.setProperty('--py', 0);
    });
  }

  /* ---- Ticker: scroll as a marquee only when the items do not fit ---- */
  var tick = $('.nv-ticker');
  var tin = tick && $('.nv-ticker-in', tick);
  if (tin && tin.scrollWidth > tin.clientWidth + 4) {
    var track = doc.createElement('div');
    track.className = 'nv-ticker-track';
    var kids = Array.prototype.slice.call(tin.children);
    kids.forEach(function (k) { track.appendChild(k); });
    kids.forEach(function (k) { var c = k.cloneNode(true); c.setAttribute('aria-hidden', 'true'); track.appendChild(c); });
    tin.appendChild(track);
    tick.classList.add('is-marquee');
  }

  /* ---- Magnetic primary CTAs ---- */
  if (fine) {
    $$('.nv-hero-xl .nv-cta2, .buy-btn, .nv-login').forEach(function (btn) {
      btn.addEventListener('pointermove', function (e) {
        var r = btn.getBoundingClientRect();
        var dx = (e.clientX - (r.left + r.width / 2)) / r.width;
        var dy = (e.clientY - (r.top + r.height / 2)) / r.height;
        btn.style.translate = (dx * 8).toFixed(1) + 'px ' + (dy * 6).toFixed(1) + 'px';
      });
      btn.addEventListener('pointerleave', function () { btn.style.translate = ''; });
    });
  }
})();
