/* TutorTrack page shell: menu, messages, confirm box, pop-ups, submit guard.
   Loaded by base.html on every signed-in page. Works without any library. */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex="0"]';
  function visibleFocusables(root) {
    return Array.prototype.filter.call(root.querySelectorAll(FOCUSABLE), function (el) { return el.offsetParent !== null; });
  }

  /* ── Short messages ─────────────────────────────────────────────────── */
  window.showToast = function (message, type) {
    var box = $('tt-toasts');
    if (!box) return;
    var bad = type === 'error' || type === 'danger';
    var el = document.createElement('div');
    el.className = 'pointer-events-auto flex items-start gap-2 rounded-xl border px-4 py-3 text-sm font-medium bg-white shadow-lg ' +
      (bad ? 'border-red-300 text-red-800' : 'border-forest-200 text-forest-dark');
    var text = document.createElement('span');
    text.className = 'flex-1 min-w-0';
    text.textContent = message;
    var close = document.createElement('button');
    close.type = 'button';
    close.setAttribute('aria-label', 'Close this message');
    close.className = 'shrink-0 -my-2.5 -mr-3 w-11 h-11 flex items-center justify-center';
    close.innerHTML = '<span class="material-symbols-outlined text-[18px]" aria-hidden="true">close</span>';
    close.addEventListener('click', function () { el.remove(); });
    el.appendChild(text);
    el.appendChild(close);
    box.appendChild(el);
    setTimeout(function () { el.remove(); }, bad ? 8000 : 5000);
  };

  /* ── Confirm box ────────────────────────────────────────────────────── */
  // ttConfirm('Delete this class?', {ok: 'Delete', text: '...', danger: true}) -> Promise<boolean>
  window.ttConfirm = function (title, opts) {
    opts = opts || {};
    var dlg = $('tt-confirm');
    if (!dlg || !dlg.showModal) return Promise.resolve(window.confirm(title));
    var ok = $('tt-confirm-ok');
    var cancel = $('tt-confirm-cancel');
    $('tt-confirm-title').textContent = title;
    $('tt-confirm-text').textContent = opts.text || '';
    $('tt-confirm-text').hidden = !opts.text;
    ok.textContent = opts.ok || 'Yes';
    ok.className = 'tt-btn ' + (opts.danger === false ? 'tt-btn-forest' : 'tt-btn-delete');
    return new Promise(function (resolve) {
      var answer = false;
      function yes() { answer = true; dlg.close(); }
      function no() { dlg.close(); }
      function backdrop(e) { if (e.target === dlg) dlg.close(); }
      dlg.addEventListener('close', function () {
        ok.removeEventListener('click', yes);
        cancel.removeEventListener('click', no);
        dlg.removeEventListener('click', backdrop);
        resolve(answer);
      }, { once: true });
      ok.addEventListener('click', yes);
      cancel.addEventListener('click', no);
      dlg.addEventListener('click', backdrop);
      dlg.showModal();
      cancel.focus();
    });
  };
  function askFor(el) {
    return window.ttConfirm(el.dataset.confirm, {
      text: el.dataset.confirmText,
      ok: el.dataset.confirmOk,
      danger: el.dataset.confirmDanger !== 'false'
    });
  }

  // Runs before any other submit handler, so nothing happens until "yes".
  document.addEventListener('submit', function (e) {
    var form = e.target;
    var btn = e.submitter;
    var asker = btn && btn.dataset.confirm ? btn : (form.dataset.confirm ? form : null);
    if (!asker) return;
    if (form._ttConfirmed) { form._ttConfirmed = false; return; }
    e.preventDefault();
    e.stopImmediatePropagation();
    askFor(asker).then(function (yes) {
      if (!yes) return;
      form._ttConfirmed = true;
      form.requestSubmit(btn || undefined);
    });
  }, true);
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-confirm]');
    if (!el || el.tagName === 'FORM' || (el.type === 'submit' && el.form)) return;
    if (el._ttConfirmed) { el._ttConfirmed = false; return; }
    e.preventDefault();
    e.stopImmediatePropagation();
    askFor(el).then(function (yes) {
      if (yes) { el._ttConfirmed = true; el.click(); }
    });
  }, true);

  /* ── Pressing "Save" twice sends it once ────────────────────────────── */
  // Bubbles last: a form whose own script stopped the submit is left alone.
  function release(form) {
    delete form.dataset.submitting;
    form.querySelectorAll('[aria-busy="true"]').forEach(function (b) { b.removeAttribute('aria-busy'); });
  }
  window.addEventListener('submit', function (e) {
    var form = e.target;
    if (e.defaultPrevented) return;
    if ((form.method || '').toLowerCase() !== 'post' || form.target === '_blank') return;
    if (form.dataset.submitting) { e.preventDefault(); return; }
    form.dataset.submitting = 'true';
    var btn = e.submitter || form.querySelector('button[type="submit"]');
    if (btn) btn.setAttribute('aria-busy', 'true');
    // If the page never changes (a file download, a lost connection) let them try again.
    setTimeout(function () { release(form); }, 10000);
  });
  // Coming back with the Back button shows the old page as it was left.
  window.addEventListener('pageshow', function () {
    document.querySelectorAll('form[data-submitting]').forEach(release);
  });

  /* ── Pop-ups ────────────────────────────────────────────────────────── */
  // Any element with class "tt-modal" is a pop-up. Show it by removing
  // "hidden" and hide it by adding it; focus, Esc and Tab are handled here.
  var openStack = [];
  function onModalChange(modal) {
    var open = !modal.classList.contains('hidden');
    var i = openStack.findIndex(function (m) { return m.modal === modal; });
    if (open && i === -1) {
      openStack.push({ modal: modal, back: document.activeElement });
      var first = modal.querySelector('[autofocus]') ||
        visibleFocusables(modal).find(function (el) { return !el.hasAttribute('data-close-modal') && !/close/i.test(el.getAttribute('aria-label') || ''); });
      if (first) first.focus();
    } else if (!open && i !== -1) {
      var entry = openStack.splice(i, 1)[0];
      if (entry.back && entry.back.focus) entry.back.focus();
    }
    document.documentElement.style.overflow = openStack.length ? 'hidden' : '';
  }
  function watchModals() {
    document.querySelectorAll('.tt-modal').forEach(function (modal) {
      if (modal._ttWatched) return;
      modal._ttWatched = true;
      new MutationObserver(function () { onModalChange(modal); }).observe(modal, { attributes: true, attributeFilter: ['class'] });
      if (!modal.classList.contains('hidden')) onModalChange(modal);
    });
  }
  document.addEventListener('click', function (e) {
    var opener = e.target.closest('[data-open-modal]');
    if (opener) {
      var m = $(opener.dataset.openModal);
      if (m) { e.preventDefault(); m.classList.remove('hidden'); }
      return;
    }
    var closer = e.target.closest('[data-close-modal]');
    if (closer) { closer.closest('.tt-modal').classList.add('hidden'); return; }
    if (e.target.classList && e.target.classList.contains('tt-modal') && !e.target.hasAttribute('data-stay-open')) {
      e.target.classList.add('hidden');
    }
  });

  /* ── Menu drawer on phones ──────────────────────────────────────────── */
  var sidebar = $('main-sidebar');
  var overlay = $('sidebar-overlay');
  var drawerBack = null;
  var DRAWER = ['fixed', 'inset-y-0', 'left-0', 'flex', 'shadow-xl'];
  function drawerOpen() { return !!drawerBack; }
  function setExpanded(v) {
    ['btn-open-sidebar', 'btn-more-menu'].forEach(function (id) { if ($(id)) $(id).setAttribute('aria-expanded', v); });
  }
  function openSidebar(e) {
    if (!sidebar || window.innerWidth >= 1024) return;
    drawerBack = (e && e.currentTarget) || document.body;
    sidebar.classList.remove('hidden');
    sidebar.classList.add.apply(sidebar.classList, DRAWER);
    sidebar.setAttribute('role', 'dialog');
    sidebar.setAttribute('aria-modal', 'true');
    overlay.classList.remove('hidden');
    document.documentElement.style.overflow = 'hidden';
    setExpanded('true');
    if ($('btn-close-sidebar')) $('btn-close-sidebar').focus();
  }
  function closeSidebar() {
    if (!drawerOpen()) return;
    sidebar.classList.add('hidden');
    sidebar.classList.remove.apply(sidebar.classList, DRAWER);
    sidebar.removeAttribute('role');
    sidebar.removeAttribute('aria-modal');
    overlay.classList.add('hidden');
    document.documentElement.style.overflow = '';
    setExpanded('false');
    if (drawerBack.focus) drawerBack.focus();
    drawerBack = null;
  }
  ['btn-open-sidebar', 'btn-more-menu'].forEach(function (id) { if ($(id)) $(id).addEventListener('click', openSidebar); });
  if ($('btn-close-sidebar')) $('btn-close-sidebar').addEventListener('click', closeSidebar);
  if (overlay) overlay.addEventListener('click', closeSidebar);
  window.addEventListener('resize', function () { if (window.innerWidth >= 1024) closeSidebar(); });
  if (sidebar) sidebar.addEventListener('click', function (e) { if (e.target.closest('a')) closeSidebar(); });

  /* ── Account menu ───────────────────────────────────────────────────── */
  var acctBtn = $('profileDropdownBtn');
  var acct = $('profileDropdown');
  function closeAccount(focus) {
    if (!acct || acct.classList.contains('hidden')) return false;
    acct.classList.add('hidden');
    acctBtn.setAttribute('aria-expanded', 'false');
    if (focus) acctBtn.focus();
    return true;
  }
  if (acctBtn && acct) {
    acctBtn.addEventListener('click', function () {
      var open = acct.classList.toggle('hidden') === false;
      acctBtn.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('click', function (e) {
      if (!acct.contains(e.target) && !acctBtn.contains(e.target)) closeAccount(false);
    });
  }

  document.addEventListener('keydown', function (e) {
    if ($('tt-confirm') && $('tt-confirm').open) return; // the browser handles it
    var top = openStack[openStack.length - 1];
    var trap = top ? top.modal : (drawerOpen() ? sidebar : null);
    if (e.key === 'Escape') {
      if (top) { if (!top.modal.hasAttribute('data-stay-open')) top.modal.classList.add('hidden'); }
      else if (drawerOpen()) closeSidebar();
      else closeAccount(true);
    } else if (e.key === 'Tab' && trap) {
      var f = visibleFocusables(trap);
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (!trap.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
      else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  /* ── Small shared behaviours ────────────────────────────────────────── */
  document.addEventListener('click', function (e) {
    var dismiss = e.target.closest('[data-dismiss]');
    if (dismiss) { dismiss.closest('.js-flash-msg').remove(); return; }

    var copy = e.target.closest('[data-copy]');
    if (copy) {
      navigator.clipboard.writeText(copy.dataset.copy).then(
        function () { window.showToast('Copied'); },
        function () { window.showToast('Could not copy. Press and hold the text to copy it.', 'error'); });
      return;
    }

    var row = e.target.closest('[data-href]');
    if (row && !e.target.closest('a, button, input, select, textarea, label')) window.location.href = row.dataset.href;
  });

  function loadQuest() {
    if (!$('quest-map-block')) return;
    fetch('/api/student/quest_data', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.quest) return;
        var q = data.quest, rank = q.rank || {};
        $('quest-rank-chip').textContent = rank.name || 'Novice';
        $('quest-xp').textContent = q.total_points || 0;
        $('quest-mastered').textContent = q.mastered_count || 0;
        $('quest-total').textContent = q.total_count || 0;
        $('quest-rank-bar').style.width = (rank.progress_pct || 0) + '%';
      })
      .catch(function () { /* the box keeps its zeros */ });
  }

  function init() {
    watchModals();
    document.querySelectorAll('.js-progress-bar[data-pct]').forEach(function (el) {
      el.style.width = Math.max(0, Math.min(100, parseFloat(el.dataset.pct) || 0)) + '%';
    });
    // A tab row that scrolls sideways starts at the page you are on.
    document.querySelectorAll('.tt-tabs [aria-current="page"]').forEach(function (tab) {
      tab.parentElement.scrollLeft = tab.offsetLeft - 48;
    });
    loadQuest();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      // E8: drop the old helper that only covered /static/, then register the
      // one served from the site root, which covers every page.
      if (navigator.serviceWorker.getRegistrations) {
        navigator.serviceWorker.getRegistrations().then(function (regs) {
          regs.forEach(function (r) { if (/\/static\/$/.test(r.scope)) r.unregister(); });
        });
      }
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function (err) { console.warn('Service worker not registered:', err); });
    });
  }
})();
