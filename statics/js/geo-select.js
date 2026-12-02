/* Province → city cascade for the checkout form.
   Without JavaScript the city <select> still lists every city grouped by province (server-validated);
   with it, choosing a province narrows the list to that province's cities only. */
(function () {
  'use strict';
  var dataEl = document.getElementById('iran-geo-data');
  var province = document.querySelector('[data-province-select]');
  var city = document.querySelector('[data-city-select]');
  if (!dataEl || !province || !city) return;

  var geo;
  try { geo = JSON.parse(dataEl.textContent); } catch (e) { return; }

  function option(value, label, selected) {
    var o = document.createElement('option');
    o.value = value; o.textContent = label;
    if (selected) o.selected = true;
    return o;
  }

  function fill(selectedCity) {
    var cities = geo[province.value] || [];
    city.innerHTML = '';
    city.appendChild(option('', province.value ? 'شهر را انتخاب کنید' : 'ابتدا استان را انتخاب کنید', false));
    cities.forEach(function (name) { city.appendChild(option(name, name, name === selectedCity)); });
    city.disabled = !province.value;
    city.classList.toggle('is-waiting', !province.value);
    // Let the shipping-cost calculator know the city changed.
    city.dispatchEvent(new Event('change', { bubbles: true }));
  }

  var initialCity = city.value; // restored after a failed submit
  fill(initialCity);

  province.addEventListener('change', function () {
    fill('');
    if (province.value) city.focus();
  });
})();
