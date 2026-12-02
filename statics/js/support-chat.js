/* Support chat: scroll to latest message, auto-growing input, Enter-to-send, emoji picker,
   draft saving, double-submit protection. Everything degrades to a normal form without JavaScript. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;

  var stream = $('#sp-stream');
  if (stream) stream.scrollTop = stream.scrollHeight;

  var EMOJIS = ['😊', '🙏', '👍', '❤️', '😍', '😅', '🤝', '👋', '✅', '🎉', '🙂', '😢', '🤔', '👟', '📦', '🚚'];
  var storage = (function () {
    try { var k = '__nova_t'; window.localStorage.setItem(k, '1'); window.localStorage.removeItem(k); return window.localStorage; }
    catch (e) { return null; }
  })();

  function grow(el) {
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 150) + 'px';
  }

  $$('[data-sp-form]').forEach(function (form) {
    var input = $('.sp-input', form);
    var send = $('.sp-send', form);
    if (!input) return;
    var min = parseInt(form.getAttribute('data-min') || '0', 10);
    var draftKey = form.getAttribute('data-draft') ? 'nova-chat-draft:' + form.getAttribute('data-draft') : null;
    var hint = null;

    function showHint(text) {
      if (!hint) {
        hint = document.createElement('p');
        hint.className = 'sp-inline-error';
        hint.setAttribute('role', 'alert');
        $('.sp-bar', form).insertAdjacentElement('afterend', hint);
      }
      hint.textContent = text || '';
      hint.hidden = !text;
    }

    // Restore a draft only when the server did not already re-fill the field (e.g. after a validation error).
    if (draftKey && storage && !input.value) {
      try { input.value = storage.getItem(draftKey) || ''; } catch (e) { /* ignore */ }
    }
    grow(input);

    input.addEventListener('input', function () {
      grow(input);
      if (hint && !hint.hidden) showHint('');
      if (draftKey && storage) {
        try { input.value ? storage.setItem(draftKey, input.value) : storage.removeItem(draftKey); } catch (e) { /* ignore */ }
      }
    });

    input.addEventListener('keydown', function (e) {
      // Desktop: Enter sends, Shift+Enter adds a line. On touch screens Enter always adds a line.
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && finePointer) {
        e.preventDefault();
        if (form.requestSubmit) form.requestSubmit(send || undefined); else if (send) send.click();
      }
    });

    form.addEventListener('submit', function (e) {
      var text = input.value.trim();
      if (!text) { e.preventDefault(); showHint('ابتدا پیام خود را بنویسید.'); input.focus(); return; }
      if (min && text.length < min) {
        e.preventDefault();
        showHint('پیام باید حداقل ' + min.toLocaleString('fa-IR') + ' نویسه باشد تا بتوانیم دقیق کمک کنیم.');
        input.focus();
        return;
      }
      if (form.getAttribute('data-sending')) { e.preventDefault(); return; }
      form.setAttribute('data-sending', '1');
      if (send) { send.classList.add('is-loading'); send.setAttribute('aria-busy', 'true'); }
      if (draftKey && storage) { try { storage.removeItem(draftKey); } catch (err) { /* ignore */ } }
    });

    // Emoji picker (one small popover per form)
    var toggle = $('[data-emoji]', form);
    if (toggle) {
      var pop = document.createElement('div');
      pop.className = 'sp-emoji';
      pop.hidden = true;
      pop.setAttribute('role', 'menu');
      EMOJIS.forEach(function (em) {
        var b = document.createElement('button');
        b.type = 'button'; b.textContent = em; b.setAttribute('role', 'menuitem'); b.setAttribute('aria-label', em);
        b.addEventListener('click', function () {
          var s = input.selectionStart == null ? input.value.length : input.selectionStart;
          var t = input.selectionEnd == null ? s : input.selectionEnd;
          input.value = input.value.slice(0, s) + em + input.value.slice(t);
          input.focus(); input.setSelectionRange(s + em.length, s + em.length);
          input.dispatchEvent(new Event('input', { bubbles: true }));
        });
        pop.appendChild(b);
      });
      $('.sp-bar', form).appendChild(pop);
      var close = function () { pop.hidden = true; toggle.setAttribute('aria-expanded', 'false'); };
      toggle.addEventListener('click', function (e) {
        e.stopPropagation();
        pop.hidden = !pop.hidden;
        toggle.setAttribute('aria-expanded', String(!pop.hidden));
      });
      document.addEventListener('click', function (e) { if (!pop.contains(e.target)) close(); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { close(); toggle.focus(); } });
    }
  });
})();
