/* NOVA storefront: mega menu, mobile drawer, hero slider, horizontal rails. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* ---- Mega menu (hover on desktop, click/keyboard everywhere) ---- */
  var megaBtn = $('#nv-mega-btn'), mega = $('#nv-mega'), wrap = $('.nv-mega-wrap');
  function setMega(open) {
    if (!megaBtn || !mega) return;
    mega.classList.toggle('open', open);
    megaBtn.setAttribute('aria-expanded', String(open));
  }
  if (megaBtn && mega && wrap) {
    megaBtn.addEventListener('click', function () { setMega(!mega.classList.contains('open')); });
    var timer;
    wrap.addEventListener('mouseenter', function () { if (window.matchMedia('(hover:hover)').matches) { clearTimeout(timer); setMega(true); } });
    wrap.addEventListener('mouseleave', function () { if (window.matchMedia('(hover:hover)').matches) { timer = setTimeout(function () { setMega(false); }, 160); } });
    document.addEventListener('click', function (e) { if (!wrap.contains(e.target)) setMega(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { setMega(false); } });
  }

  /* ---- Mobile drawer ---- */
  var burger = $('#nv-burger'), drawer = $('#nv-drawer'), backdrop = $('#nv-backdrop'), closeBtn = $('#nv-drawer-close');
  function setDrawer(open) {
    if (!drawer) return;
    drawer.classList.toggle('open', open);
    drawer.setAttribute('aria-hidden', String(!open));
    if (backdrop) backdrop.hidden = !open;
    if (burger) burger.setAttribute('aria-expanded', String(open));
    document.body.classList.toggle('nv-lock', open);
    if (open && closeBtn) closeBtn.focus(); else if (!open && burger) burger.focus({ preventScroll: true });
  }
  if (burger) burger.addEventListener('click', function () { setDrawer(true); });
  if (closeBtn) closeBtn.addEventListener('click', function () { setDrawer(false); });
  if (backdrop) backdrop.addEventListener('click', function () { setDrawer(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && drawer && drawer.classList.contains('open')) setDrawer(false); });

  /* ---- Hero slider ---- */
  $$('[data-hero]').forEach(function (hero) {
    var slides = $$('.nv-slide, .nv-slide2', hero), dots = $$('.nv-dot', hero), index = 0, auto;
    if (slides.length < 2) return;
    function show(i) {
      index = (i + slides.length) % slides.length;
      slides.forEach(function (s, n) { s.classList.toggle('active', n === index); s.setAttribute('aria-hidden', String(n !== index)); });
      dots.forEach(function (d, n) { d.classList.toggle('active', n === index); d.setAttribute('aria-current', n === index ? 'true' : 'false'); });
    }
    function start() { stop(); if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) auto = setInterval(function () { show(index + 1); }, 6000); }
    function stop() { if (auto) clearInterval(auto); }
    dots.forEach(function (d, n) { d.addEventListener('click', function () { show(n); start(); }); });
    var prev = $('[data-hero-prev]', hero), next = $('[data-hero-next]', hero);
    if (prev) prev.addEventListener('click', function () { show(index - 1); start(); });
    if (next) next.addEventListener('click', function () { show(index + 1); start(); });
    hero.addEventListener('mouseenter', stop); hero.addEventListener('mouseleave', start);
    hero.addEventListener('focusin', stop); hero.addEventListener('focusout', start);
    show(0); start();
  });

  /* ---- Horizontal product rails with arrow buttons ---- */
  $$('[data-rail]').forEach(function (rail) {
    var track = $('.nv-rail-track', rail);
    if (!track) return;
    function step() { return Math.max(240, track.clientWidth * 0.8); }
    var prev = $('[data-rail-prev]', rail), next = $('[data-rail-next]', rail);
    // The page is RTL: "next" scrolls toward the left (negative scrollLeft in modern browsers).
    if (next) next.addEventListener('click', function () { track.scrollBy({ left: -step(), behavior: 'smooth' }); });
    if (prev) prev.addEventListener('click', function () { track.scrollBy({ left: step(), behavior: 'smooth' }); });
  });
})();
