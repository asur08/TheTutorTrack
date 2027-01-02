/**
 * Landing page behaviour: the try-it register demo, the red-pen circle on the
 * Quest Map, and the contact form. The page is still by default; every effect
 * runs once and respects prefers-reduced-motion.
 */
(function () {
  'use strict';

  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function onVisible(el, cb, threshold) {
    if (!el) return;
    if (!('IntersectionObserver' in window)) { cb(); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) { io.disconnect(); cb(); }
      });
    }, { threshold: threshold || 0.3 });
    io.observe(el);
  }

  /* ---------- Try-it register demo ---------- */
  (function demo() {
    var root = document.getElementById('demo');
    if (!root) return;
    var msg = document.getElementById('demo-msg');
    var text = document.getElementById('demo-text');
    var to = document.getElementById('demo-to');
    var time = document.getElementById('demo-time');
    var count = document.getElementById('demo-count');
    var rows = root.querySelectorAll('[data-student]');
    var minutes = 40; // 6:40 pm, the first message
    var touched = false;

    function marked() {
      return root.querySelectorAll('.demo-status').length;
    }

    function mark(row, kind) {
      if (!row || row.querySelector('.demo-status')) return;
      var name = row.getAttribute('data-student');
      var score = row.getAttribute('data-score');
      var actions = row.querySelector('.demo-actions');
      var status = document.createElement('span');
      status.className = 'demo-status ' + (kind === 'present' ? 'is-present' : 'is-absent');
      status.textContent = kind === 'present' ? 'Present' : 'Absent';
      actions.innerHTML = '';
      actions.appendChild(status);

      if (kind === 'present') {
        var pen = row.querySelector('.pen');
        if (pen) pen.classList.add('is-circled');
      }

      minutes += 2;
      var body = kind === 'present'
        ? name + ' was present for Class 10 Physics today. Optics quiz: ' + score + '. Homework: Chapter 9, Q1–6.'
        : name + ' missed Class 10 Physics today. Notes and homework (Chapter 9, Q1–6) are in the Study Vault.';

      msg.classList.add('is-entering');
      window.setTimeout(function () {
        to.textContent = name + "'s parent";
        text.textContent = body;
        time.textContent = '6:' + String(minutes).padStart(2, '0') + ' pm ✓✓';
        msg.classList.remove('is-entering');
      }, reduceMotion ? 0 : 160);

      count.textContent = marked() + ' of ' + rows.length + ' marked';
      var hint = root.querySelector('.is-hint');
      if (hint) hint.classList.remove('is-hint');
    }

    root.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-mark]');
      if (!btn) return;
      touched = true;
      mark(btn.closest('[data-student]'), btn.getAttribute('data-mark'));
    });

    // If nobody taps, show the moment once by marking Rohan present.
    if (!reduceMotion) {
      onVisible(root, function () {
        window.setTimeout(function () {
          if (!touched) mark(root.querySelector('[data-student="Rohan"]'), 'present');
        }, 2400);
      }, 0.5);
    }
  })();

  /* ---------- Quest Map ---------- */
  var quest = document.getElementById('quest');
  onVisible(quest, function () {
    var pen = document.getElementById('quest-pen');
    window.setTimeout(function () { if (pen) pen.classList.add('is-circled'); }, reduceMotion ? 0 : 700);
  }, 0.4);

  /* ---------- Contact form ---------- */
  (function contact() {
    var form = document.getElementById('contact-form');
    if (!form) return;
    var btn = document.getElementById('contact-submit-btn');
    var statusBox = document.getElementById('contact-status');
    var btnHTML = btn ? btn.innerHTML : '';
    var statusClasses = ['bg-[#EBF6F2]', 'text-[#015D47]', 'border-[#015D47]/20', 'bg-red-50', 'text-[#DC2626]', 'border-[#DC2626]/20', 'bg-[#F3F0E8]', 'text-[#4A5A54]', 'border-[rgba(22,34,30,0.12)]', 'border'];

    function show(message, classes) {
      if (!statusBox) return;
      statusBox.classList.remove.apply(statusBox.classList, statusClasses.concat(['hidden']));
      statusBox.textContent = message;
      statusBox.classList.add.apply(statusBox.classList, classes);
    }

    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      if (btn) btn.disabled = true;
      show('Sending message', ['bg-[#F3F0E8]', 'text-[#4A5A54]', 'border', 'border-[rgba(22,34,30,0.12)]']);

      var formData = {
        name: document.getElementById('contact-name').value || '',
        email: document.getElementById('contact-email').value || '',
        role: document.getElementById('contact-role').value || 'Teacher',
        message: document.getElementById('contact-message').value || ''
      };

      try {
        var response = await fetch('/api/contact', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': form.getAttribute('data-csrf') || '' },
          body: JSON.stringify(formData)
        });
        var data = await response.json();
        if (data.success) {
          if (window.ttTrack) window.ttTrack('contact_form_submitted', { role: formData.role, source: 'landing' });
          show(data.message || 'Message sent', ['bg-[#EBF6F2]', 'text-[#015D47]', 'border', 'border-[#015D47]/20']);
          form.reset();
        } else {
          show(data.error || data.message || 'Something went wrong', ['bg-red-50', 'text-[#DC2626]', 'border', 'border-[#DC2626]/20']);
        }
      } catch (err) {
        show('Failed to send message', ['bg-red-50', 'text-[#DC2626]', 'border', 'border-[#DC2626]/20']);
      } finally {
        // The shared double-submit guard in base_public.html locks the form; release it.
        form.dataset.submitting = 'false';
        if (btn) {
          btn.disabled = false;
          btn.classList.remove('opacity-50', 'cursor-not-allowed');
          btn.innerHTML = btnHTML;
          if (window.lucide && window.lucide.createIcons) window.lucide.createIcons();
        }
      }
    });
  })();

})();
