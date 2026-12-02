/* NOVA UX layer: tabs, reveal-on-scroll, count-up, header state, back-to-top,
   product page helpers (auto-select single colour, sticky buy bar). Progressive enhancement only. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---- Header: shadow once the page scrolls ---- */
  var header = $('#nv-header');
  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(function () {
      var y = window.pageYOffset || 0;
      if (header) header.classList.toggle('is-scrolled', y > 8);
      if (toTop) toTop.classList.toggle('show', y > 700);
      ticking = false;
    });
  }

  /* ---- Back to top ---- */
  var toTop = document.createElement('button');
  toTop.type = 'button';
  toTop.className = 'nv-totop';
  toTop.setAttribute('aria-label', 'بازگشت به بالای صفحه');
  toTop.innerHTML = '<i class="fa-solid fa-arrow-up"></i>';
  toTop.addEventListener('click', function () { window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' }); });
  document.body.appendChild(toTop);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  /* ---- Tabs (home: men / women / kids) ---- */
  $$('[data-tabs]').forEach(function (box) {
    var tabs = $$('[data-tab]', box), panels = $$('[data-panel]', box);
    if (!tabs.length) return;
    box.classList.add('is-tabbed');
    function show(name) {
      tabs.forEach(function (t) {
        var on = t.getAttribute('data-tab') === name;
        t.classList.toggle('active', on);
        t.setAttribute('aria-selected', String(on));
      });
      panels.forEach(function (p) { p.hidden = p.getAttribute('data-panel') !== name; });
    }
    tabs.forEach(function (t) {
      t.addEventListener('click', function () { show(t.getAttribute('data-tab')); });
      t.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        var i = tabs.indexOf(t) + (e.key === 'ArrowLeft' ? 1 : -1); // RTL: left = next
        var next = tabs[(i + tabs.length) % tabs.length];
        next.focus(); show(next.getAttribute('data-tab'));
      });
    });
    show(tabs[0].getAttribute('data-tab'));
  });

  /* ---- Reveal sections on scroll ---- */
  if (!reduce && 'IntersectionObserver' in window) {
    var targets = $$('.nv-home .nv-section, .footer-grid');
    targets.forEach(function (el, i) { if (i > 1) el.classList.add('nv-reveal'); });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
    $$('.nv-reveal').forEach(function (el) { io.observe(el); });
  }

  /* ---- Count-up for the home statistics ---- */
  var fa = '۰۱۲۳۴۵۶۷۸۹';
  function toFa(n) { return String(n).replace(/\d/g, function (d) { return fa[+d]; }); }
  function toEn(s) { return String(s).replace(/[۰-۹]/g, function (d) { return fa.indexOf(d); }).replace(/[٬,]/g, ''); }
  function group(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '٬'); }
  var stats = $$('.nv-stats b');
  if (stats.length && !reduce && 'IntersectionObserver' in window) {
    var so = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        so.unobserve(en.target);
        var el = en.target, end = parseInt(toEn(el.textContent), 10);
        if (!isFinite(end) || end <= 0) return;
        var t0 = null, dur = 900;
        (function frame(ts) {
          if (t0 === null) t0 = ts;
          var p = Math.min(1, (ts - t0) / dur), eased = 1 - Math.pow(1 - p, 3);
          el.textContent = toFa(group(Math.round(end * eased)));
          if (p < 1) window.requestAnimationFrame(frame);
        })(performance.now());
      });
    }, { threshold: 0.6 });
    stats.forEach(function (el) { so.observe(el); });
  }

  /* ---- Product page ---- */
  var buy = $('#buy-button');
  if (buy) {
    // One colour only? Select it for the customer so sizes are immediately choosable.
    window.addEventListener('DOMContentLoaded', function () {
      setTimeout(function () {
        var colours = $$('.color-option');
        if (colours.length === 1 && !colours[0].disabled && !colours[0].classList.contains('selected')) colours[0].click();
      }, 0);
    });
    if (document.readyState === 'complete') {
      var c = $$('.color-option');
      if (c.length === 1 && !c[0].disabled && !c[0].classList.contains('selected')) c[0].click();
    }

    // Sticky buy bar (mobile): appears when the main buy button scrolls out of view.
    var priceEl = $('#detail-price'), title = $('.detail-info h1');
    var bar = document.createElement('div');
    bar.className = 'nv-stickybuy';
    bar.setAttribute('aria-hidden', 'true');
    bar.innerHTML = '<div class="nv-stickybuy-info"><b></b><span></span></div><button type="button" class="btn btn-primary"></button>';
    document.body.appendChild(bar);
    var barTitle = $('b', bar), barPrice = $('span', bar), barBtn = $('button', bar);
    barTitle.textContent = title ? title.textContent.trim() : '';
    function syncBar() {
      barPrice.textContent = (priceEl ? priceEl.textContent : '') + ' تومان';
      var ready = !buy.classList.contains('disabled-link');
      barBtn.innerHTML = ready ? '<i class="fa-solid fa-cart-shopping"></i> افزودن به سبد' : '<i class="fa-solid fa-ruler"></i> انتخاب سایز';
    }
    syncBar();
    if (priceEl && 'MutationObserver' in window) new MutationObserver(syncBar).observe(priceEl, { childList: true, characterData: true, subtree: true });
    if ('MutationObserver' in window) new MutationObserver(syncBar).observe(buy, { attributes: true, attributeFilter: ['class'] });
    barBtn.addEventListener('click', function () {
      if (!buy.classList.contains('disabled-link')) { buy.click(); return; }
      var box = $('.variant-box') || buy;
      box.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
      box.classList.remove('nv-pulse'); void box.offsetWidth; box.classList.add('nv-pulse');
    });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        var visible = entries[0].isIntersecting;
        var above = entries[0].boundingClientRect.top < 0;
        bar.classList.toggle('show', !visible && above);
        bar.setAttribute('aria-hidden', String(visible || !above));
      }, { threshold: 0 }).observe(buy);
    }

    // Product photos remain fully visible; zoom is intentionally disabled to prevent cropping.
  }
})();
