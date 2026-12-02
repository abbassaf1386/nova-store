/* Progressive enhancement for auth forms: works without JS, better with it. */
(function () {
  'use strict';

  // Show / hide password
  document.querySelectorAll('[data-pw-toggle]').forEach(function (button) {
    var input = button.parentElement.querySelector('input');
    if (!input) return;
    button.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      if (show) input.setAttribute('data-pw-visible', ''); else input.removeAttribute('data-pw-visible');
      button.setAttribute('aria-pressed', String(show));
      button.setAttribute('aria-label', show ? 'پنهان کردن رمز عبور' : 'نمایش رمز عبور');
    });
  });

  // Password strength meter (advisory only; the server enforces real rules)
  var LABELS = ['', 'ضعیف', 'متوسط', 'خوب', 'قوی'];
  function score(value) {
    var points = 0;
    if (value.length >= 8) points++;
    if (value.length >= 12) points++;
    if (/[a-z]/.test(value) && /[A-Z]/.test(value)) points++;
    if (/\d/.test(value) && /[^A-Za-z0-9]/.test(value)) points++;
    return value ? Math.max(1, points) : 0;
  }
  document.querySelectorAll('input[data-strength]').forEach(function (input) {
    var meter = document.createElement('div');
    meter.className = 'pw-meter';
    meter.setAttribute('aria-live', 'polite');
    meter.hidden = true;
    meter.innerHTML = '<div class="pw-bar"><span></span></div><span class="pw-label"></span>';
    input.closest('.auth-field').appendChild(meter);
    input.addEventListener('input', function () {
      var level = score(input.value);
      meter.hidden = level === 0;
      meter.setAttribute('data-level', level);
      meter.querySelector('.pw-label').textContent = LABELS[level] || '';
    });
  });

  // Live "passwords match" check
  document.querySelectorAll('input[data-match]').forEach(function (input) {
    var other = input.form.querySelector('[name="' + input.getAttribute('data-match') + '"]');
    if (!other) return;
    function check() {
      var mismatch = input.value && other.value && input.value !== other.value;
      input.setCustomValidity(mismatch ? 'رمزها با هم مطابقت ندارند.' : '');
      if (mismatch) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid');
    }
    input.addEventListener('input', check);
    other.addEventListener('input', check);
  });

  // Prevent double submits and give feedback
  document.querySelectorAll('form[data-auth-form]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var button = form.querySelector('.auth-submit');
      if (button) button.classList.add('is-loading');
    });
  });
  window.addEventListener('pageshow', function () {  // back button restores the page
    document.querySelectorAll('.auth-submit.is-loading').forEach(function (b) { b.classList.remove('is-loading'); });
  });

  // Focus the first invalid field so keyboard and screen-reader users land on the error
  var invalid = document.querySelector('.auth-card [aria-invalid="true"]');
  if (invalid) invalid.focus();
})();
