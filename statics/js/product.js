/* Product page: colour/size picker, live stock + price, add-to-cart (AJAX) and the image gallery.
 * Server-provided globals (see templates/shop/product_detail.html):
 *   NOVA_VARIANTS [{id,color,size,stock,price}], NOVA_PRODUCT_PRICE, NOVA_CART_ADD, NOVA_CART_URL, NOVA_CSRF
 */
document.addEventListener('DOMContentLoaded', () => {
  const buy = document.getElementById('buy-button');
  if (!buy) return;

  const variants = window.NOVA_VARIANTS || [];
  const colorButtons = [...document.querySelectorAll('.color-option')];
  const sizeButtons = [...document.querySelectorAll('.size-option')];
  const colorLabel = document.getElementById('selected-color');
  const sizeLabel = document.getElementById('selected-size');
  const stockMessage = document.getElementById('stock-message');
  const priceLabel = document.getElementById('detail-price');
  const qty = document.getElementById('qty');
  const format = (value) => Number(value).toLocaleString('fa-IR');
  let color = null;
  let size = null;

  const cartIcon = '<i class="fa-solid fa-cart-shopping"></i>';

  function showToast(html) {
    let toast = document.querySelector('.nova-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'nova-toast';
      document.body.appendChild(toast);
    }
    toast.innerHTML = html;
    toast.classList.add('show');
    setTimeout(() => toast.classList.remove('show'), 2200);
  }

  function updateCartBadge(count) {
    if (count <= 0) return;
    let badge = document.querySelector('.cart-icon b');
    if (!badge) {
      badge = document.createElement('b');
      document.querySelector('.cart-icon')?.appendChild(badge);
    }
    if (badge) badge.textContent = count;
  }

  async function addToCart(variantId) {
    const body = new FormData();
    body.append('csrfmiddlewaretoken', window.NOVA_CSRF);
    body.append('variant_id', variantId);
    body.append('quantity', Math.max(1, Number(qty?.value) || 1));
    try {
      const response = await fetch(window.NOVA_CART_ADD, {
        method: 'POST', body, headers: { 'X-Requested-With': 'XMLHttpRequest' },
      });
      const data = await response.json();
      if (!data.ok) {
        alert(data.error || 'امکان افزودن به سبد وجود ندارد.');
        return;
      }
      buy.innerHTML = '<i class="fa-solid fa-check"></i> به سبد اضافه شد';
      updateCartBadge(data.count);
      const cartUrl = window.NOVA_CART_URL || '/website/cart/';
      showToast(`<i class="fa-solid fa-circle-check"></i> کالا به سبد خرید اضافه شد <a href="${cartUrl}">مشاهده سبد</a>`);
    } catch (error) {
      alert('ارتباط با فروشگاه برقرار نشد.');
    }
  }

  function setBuy(variantId, available) {
    buy.classList.toggle('disabled-link', !available);
    buy.disabled = !available;
    buy.onclick = null;
    if (!available) {
      buy.innerHTML = `${cartIcon} انتخاب گزینه‌ها`;
      return;
    }
    buy.innerHTML = `${cartIcon} افزودن به سبد خرید`;
    buy.onclick = (event) => {
      event.preventDefault();
      addToCart(variantId);
    };
  }

  function setStockMessage(text, state) {
    if (!stockMessage) return;
    stockMessage.textContent = text;
    stockMessage.className = `stock-message ${state || ''}`.trim();
  }

  function refresh() {
    colorButtons.forEach((button) => {
      const available = variants.some((v) => v.color === button.dataset.color && v.stock > 0);
      button.disabled = !available;
      button.classList.toggle('unavailable', !available);
      button.setAttribute('aria-pressed', String(color === button.dataset.color));
    });
    sizeButtons.forEach((button) => {
      const available = variants.some((v) => (!color || v.color === color) && v.size === button.dataset.size && v.stock > 0);
      button.disabled = !available;
      button.classList.toggle('unavailable', !available);
      button.setAttribute('aria-pressed', String(size === button.dataset.size));
    });

    if (!variants.length) {
      setStockMessage('سایز و رنگ این محصول هنوز ثبت نشده است', 'bad');
      priceLabel.textContent = format(window.NOVA_PRODUCT_PRICE);
      setBuy(null, false);
      return;
    }

    const selected = variants.find((v) => v.color === color && v.size === size);
    if (!selected) {
      setStockMessage('برای مشاهده موجودی، رنگ و سایز را انتخاب کنید.');
      priceLabel.textContent = format(window.NOVA_PRODUCT_PRICE);
      setBuy(null, false);
      return;
    }
    setStockMessage(selected.stock > 0 ? `موجودی این ترکیب: ${selected.stock} عدد` : 'این ترکیب ناموجود است',
      selected.stock > 0 ? 'ok' : 'bad');
    priceLabel.textContent = format(selected.price);
    if (qty) {
      qty.max = Math.max(1, selected.stock);
      qty.value = Math.min(Number(qty.value) || 1, Math.max(1, selected.stock));
    }
    setBuy(selected.id, selected.stock > 0);
  }

  colorButtons.forEach((button) => {
    button.onclick = () => {
      if (button.disabled) return;
      color = button.dataset.color;
      if (colorLabel) colorLabel.textContent = color;
      colorButtons.forEach((other) => other.classList.toggle('selected', other === button));
      size = null;
      if (sizeLabel) sizeLabel.textContent = 'انتخاب کنید';
      sizeButtons.forEach((other) => other.classList.remove('selected'));
      refresh();
    };
  });

  sizeButtons.forEach((button) => {
    button.onclick = () => {
      if (button.disabled) return;
      size = button.dataset.size;
      if (sizeLabel) sizeLabel.textContent = size;
      sizeButtons.forEach((other) => other.classList.toggle('selected', other === button));
      refresh();
    };
  });

  document.getElementById('qty-minus')?.addEventListener('click', () => {
    if (qty) qty.value = Math.max(1, (Number(qty.value) || 1) - 1);
  });
  document.getElementById('qty-plus')?.addEventListener('click', () => {
    if (qty) qty.value = Math.min(Number(qty.max) || 99, (Number(qty.value) || 1) + 1);
  });

  document.querySelectorAll('.gallery-thumb').forEach((thumb) => {
    thumb.onclick = () => {
      const main = document.getElementById('main-product-image');
      if (main) main.src = thumb.dataset.image;
      document.querySelectorAll('.gallery-thumb').forEach((other) => other.classList.remove('active'));
      thumb.classList.add('active');
    };
  });

  refresh();
});

// Show colour-matched gallery shots when a colour has been selected.
// If no exact colour photo is registered, retain the full gallery.
document.addEventListener('DOMContentLoaded', () => {
  const thumbs = [...document.querySelectorAll('.gallery-thumb')];
  const colorButtons = [...document.querySelectorAll('.color-option')];
  colorButtons.forEach((button) => button.addEventListener('click', () => {
    const selectedColor = button.dataset.color;
    const matched = thumbs.filter((thumb) => thumb.dataset.color === selectedColor);
    const visible = matched.length ? matched : thumbs;
    thumbs.forEach((thumb) => { thumb.hidden = !visible.includes(thumb); });
    if (visible.length) visible[0].click();
  }));
});


// Rotate product gallery images automatically every four seconds.
document.addEventListener('DOMContentLoaded', () => {
  const gallery = document.querySelector('.detail-gallery');
  const thumbs = [...document.querySelectorAll('.detail-gallery .gallery-thumb:not([hidden])')];
  if (!gallery || thumbs.length < 2) return;
  let index = Math.max(0, thumbs.findIndex((thumb) => thumb.classList.contains('active')));
  let timer = window.setInterval(() => {
    const currentThumbs = [...document.querySelectorAll('.detail-gallery .gallery-thumb:not([hidden])')];
    if (currentThumbs.length < 2) return;
    index = (index + 1) % currentThumbs.length;
    currentThumbs[index].click();
  }, 4000);
  // Keep the carousel gentle for keyboard and touch users; it resumes on leave.
  gallery.addEventListener('mouseenter', () => window.clearInterval(timer));
  gallery.addEventListener('mouseleave', () => {
    window.clearInterval(timer);
    timer = window.setInterval(() => {
      const currentThumbs = [...document.querySelectorAll('.detail-gallery .gallery-thumb:not([hidden])')];
      if (currentThumbs.length < 2) return;
      index = (index + 1) % currentThumbs.length;
      currentThumbs[index].click();
    }, 4000);
  });
});
