/* NOVA catalog filters: mobile sheet, brand search, money formatting, auto-apply. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var panel = $('#flt'), backdrop = $('#flt-backdrop'), form = $('#flt-form');
  if (!panel || !form) return;

  function toggle(open) {
    panel.classList.toggle('open', open);
    if (backdrop) backdrop.hidden = !open;
    document.body.classList.toggle('flt-lock', open);
    if (open) { var f = panel.querySelector('input,button'); f && f.focus({ preventScroll: true }); }
  }
  var openBtn = $('#flt-open'), closeBtn = $('#flt-close');
  openBtn && openBtn.addEventListener('click', function () { toggle(true); });
  closeBtn && closeBtn.addEventListener('click', function () { toggle(false); });
  backdrop && backdrop.addEventListener('click', function () { toggle(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') toggle(false); });

  // Filter long option lists client-side (brands).
  $$('[data-filter-list]').forEach(function (input) {
    var list = $(input.getAttribute('data-filter-list'));
    if (!list) return;
    input.addEventListener('input', function () {
      var q = input.value.trim().toLowerCase();
      $$('li', list).forEach(function (li) { li.hidden = q && li.textContent.toLowerCase().indexOf(q) === -1; });
    });
  });

  // Strip non-digits from price inputs (also converts Persian digits).
  var fa = '۰۱۲۳۴۵۶۷۸۹', ar = '٠١٢٣٤٥٦٧٨٩';
  $$('[data-money]').forEach(function (el) {
    el.addEventListener('input', function () {
      el.value = el.value.replace(/[۰-۹٠-٩]/g, function (d) { var i = fa.indexOf(d); return i > -1 ? i : ar.indexOf(d); }).replace(/\D/g, '');
    });
  });

  // Desktop: apply as soon as a checkbox changes. Mobile: wait for the apply button.
  var desktop = window.matchMedia('(min-width:901px)');
  form.addEventListener('change', function (e) {
    if (desktop.matches && e.target.matches('input[type=checkbox]')) form.submit();
  });
  var priceTimer;
  $$('[data-money]').forEach(function (el) {
    el.addEventListener('change', function () { if (desktop.matches) { clearTimeout(priceTimer); priceTimer = setTimeout(function () { form.submit(); }, 250); } });
  });

  // Dual-handle price slider kept in sync with the "from / to" fields.
  $$('[data-flt-slider]').forEach(function (box) {
    var low = Number(box.getAttribute('data-low')), high = Number(box.getAttribute('data-high'));
    var rMin = $('[data-role=min]', box), rMax = $('[data-role=max]', box), fill = $('.flt-fill', box);
    var label = $('[data-flt-label]', box.parentNode);
    var inMin = $('input[name=min]', form), inMax = $('input[name=max]', form);
    if (!(high > low)) { box.hidden = true; if (label && label.parentNode) label.parentNode.hidden = true; return; }
    var step = Math.max(1000, Math.round((high - low) / 100 / 1000) * 1000);
    rMin.step = rMax.step = step;
    function fmt(n) { return Number(n).toLocaleString('fa-IR'); }
    function paint() {
      var a = Number(rMin.value), b = Number(rMax.value);
      fill.style.insetInlineStart = ((a - low) / (high - low) * 100) + '%';
      fill.style.insetInlineEnd = (100 - (b - low) / (high - low) * 100) + '%';
      if (label) label.textContent = fmt(a) + ' - ' + fmt(b);
    }
    function sync(which) {
      var a = Number(rMin.value), b = Number(rMax.value);
      if (a > b) { if (which === 'min') rMin.value = b; else rMax.value = a; }
      paint();
      if (inMin) inMin.value = Number(rMin.value) > low ? rMin.value : '';
      if (inMax) inMax.value = Number(rMax.value) < high ? rMax.value : '';
    }
    rMin.addEventListener('input', function () { sync('min'); });
    rMax.addEventListener('input', function () { sync('max'); });
    [rMin, rMax].forEach(function (r) { r.addEventListener('change', function () { if (inMin) inMin.dispatchEvent(new Event('change')); }); });
    [inMin, inMax].forEach(function (el) {
      if (!el) return;
      el.addEventListener('change', function () {
        rMin.value = inMin.value || low; rMax.value = inMax.value || high; paint();
      });
    });
    paint();
  });

  // Drop empty fields so URLs stay clean.
  form.addEventListener('submit', function () {
    $$('input[name]', form).forEach(function (el) {
      if ((el.type === 'text' || el.type === 'search' || el.type === 'hidden') && el.value === '' ) el.disabled = true;
    });
    var s = $('.flt-find', form); if (s) s.disabled = true;
  });
})();
