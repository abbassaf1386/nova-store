document.addEventListener('DOMContentLoaded',()=>{
 const menu=document.getElementById('menu-bar'),nav=document.getElementById('main-nav');
 if(menu&&nav)menu.addEventListener('click',()=>{
  const open=nav.classList.toggle('open');
  menu.setAttribute('aria-expanded',String(open));
  menu.setAttribute('aria-label',open?'بستن منو':'باز کردن منو');
  const icon=menu.querySelector('i'); if(icon)icon.className=open?'fa-solid fa-xmark':'fa-solid fa-bars';
 });
 document.querySelectorAll('.navbar a').forEach(a=>a.addEventListener('click',()=>{
  if(nav)nav.classList.remove('open');
  if(menu){menu.setAttribute('aria-expanded','false');menu.setAttribute('aria-label','باز کردن منو');const icon=menu.querySelector('i');if(icon)icon.className='fa-solid fa-bars'}
 }));
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nav?.classList.contains('open')){nav.classList.remove('open');menu?.setAttribute('aria-expanded','false');menu?.focus();if(menu){menu.setAttribute('aria-label','باز کردن منو');const icon=menu.querySelector('i');if(icon)icon.className='fa-solid fa-bars'}}});
 document.querySelectorAll('.wishlist-form,.heart-form').forEach(form=>form.addEventListener('submit',async e=>{
  e.preventDefault(); const btn=form.querySelector('button'); const fd=new FormData(form); fd.append('ajax','1');
  try{
   const r=await fetch(form.action,{method:'POST',body:fd,headers:{'X-Requested-With':'XMLHttpRequest'}});
   const d=await r.json(); if(!d.ok)return;
   const icon=btn?.querySelector('i'), label=btn?.querySelector('span');
   if(d.in_wishlist){btn?.classList.add('is-wished'); if(icon)icon.className='fa-solid fa-heart'; if(label)label.textContent='در علاقه‌مندی‌ها';}
   else{btn?.classList.remove('is-wished'); if(icon)icon.className='fa-regular fa-heart'; if(label)label.textContent='علاقه‌مندی'; if(location.pathname.includes('/wishlist/')) form.closest('.product-card')?.remove();}
   let counts=[...document.querySelectorAll('.header-count')];
   if(d.count&&!counts.length){const link=document.querySelector('a[title="علاقه‌مندی‌ها"]');if(link){const b=document.createElement('b');b.className='header-count';link.append(' ',b);counts=[b]}}
   counts.forEach(x=>{x.textContent=d.count||''; x.style.display=d.count?'inline-flex':'none'});
  }catch(err){form.submit();}
 }));
});


// Cart interactions: update the global basket counter without reloading the page.
document.addEventListener('submit',async e=>{
 const form=e.target; if(!form.matches('.cart-add-ajax')) return; e.preventDefault();
 const btn=form.querySelector('button[type=submit]'); btn?.classList.add('is-loading');
 try{const r=await fetch(form.action,{method:'POST',body:new FormData(form),headers:{'X-Requested-With':'XMLHttpRequest'}}); const d=await r.json(); if(!d.ok) throw new Error(d.error||'خطا');
 let cartBadges=[...document.querySelectorAll('.cart-icon b')];
 document.querySelectorAll('.cart-icon').forEach(icon=>{if(d.count&&!icon.querySelector('b')){const b=document.createElement('b');icon.appendChild(b);cartBadges.push(b)}});
 cartBadges.forEach(x=>{x.textContent=d.count||'';x.style.display=d.count?'inline-flex':'none'});
 let toast=document.querySelector('.nova-toast'); if(!toast){toast=document.createElement('div');toast.className='nova-toast';document.body.appendChild(toast)} toast.innerHTML='<i class="fa-solid fa-circle-check"></i> کالا به سبد خرید اضافه شد'; toast.classList.add('show'); setTimeout(()=>toast.classList.remove('show'),2200);
 }catch(err){
  let toast=document.querySelector('.nova-toast');
  if(!toast){toast=document.createElement('div');toast.className='nova-toast';document.body.appendChild(toast)}
  toast.textContent=err.message||'افزودن کالا به سبد خرید انجام نشد.';
  toast.classList.add('show','is-error');
  setTimeout(()=>toast.classList.remove('show','is-error'),3200);
 }finally{btn?.classList.remove('is-loading')}});


/* UX helpers: dismissible flash messages, one-shot submit buttons. */
(function () {
  'use strict';
  function dismiss(message) {
    message.classList.add('is-leaving');
    setTimeout(function () { message.remove(); }, 250);
  }
  document.addEventListener('click', function (event) {
    var button = event.target.closest('[data-dismiss-message]');
    if (button) dismiss(button.closest('.message'));
  });
  // Success messages tidy themselves away; errors stay until the user closes them.
  document.querySelectorAll('.message.success, .message.info').forEach(function (message) {
    setTimeout(function () { if (message.isConnected) dismiss(message); }, 7000);
  });
  // Block double submits of any POST form (add to cart, checkout, ...).
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (form.method.toLowerCase() !== 'post' || form.matches('.wishlist-form, .heart-form')) return;
    var button = form.querySelector('button[type="submit"], button:not([type])');
    if (!button) return;
    setTimeout(function () { if (!event.defaultPrevented) button.classList.add('is-busy'); }, 0);
  });
  window.addEventListener('pageshow', function () {  // back button restores a stale page
    document.querySelectorAll('.is-busy').forEach(function (node) { node.classList.remove('is-busy'); });
  });
})();
