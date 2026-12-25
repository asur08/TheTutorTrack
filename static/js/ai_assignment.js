/* "Write questions with AI" pop-up on the class page.
   Markup: templates/_partials/ai_assignment_modal.html */
(function () {
  'use strict';
  var CSRF = document.querySelector('meta[name="csrf-token"]').content;
  var $ = function (id) { return document.getElementById(id); };
  var questions = [];
  var setId = null;

  function esc(v) {
    return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function show(id, on) { $(id).classList.toggle('hidden', !on); }
  function stage(name) {
    show('sandbox-empty', name === 'empty');
    show('sandbox-loading', name === 'loading');
    show('sandbox-board', name === 'board');
    show('sandbox-assign-panel', name === 'board');
  }
  async function post(url, body) {
    var response;
    try {
      response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF }, body: JSON.stringify(body) });
    } catch (e) {
      throw new Error('No connection. Try again.');
    }
    var data = await response.json().catch(function () { return {}; });
    if (!response.ok) throw new Error(data.error || 'That did not work. Try again.');
    return data;
  }
  function choose(prefix, attr, field, value) {
    document.querySelectorAll('[id^="' + prefix + '"]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset[attr] === value)); });
    $(field).value = value;
  }
  document.querySelectorAll('[id^="type-pill-"]').forEach(function (b) { b.addEventListener('click', function () { choose('type-pill-', 'type', 'ai-question-type', b.dataset.type); }); });
  document.querySelectorAll('[id^="diff-pill-"]').forEach(function (b) { b.addEventListener('click', function () { choose('diff-pill-', 'diff', 'ai-difficulty', b.dataset.diff); }); });
  $('ai-question-count').addEventListener('input', function () {
    $('ai-count-val').textContent = this.value + ' Question' + (this.value === '1' ? '' : 's');
  });

  document.querySelectorAll('.js-open-ai-assignment').forEach(function (btn) {
    btn.addEventListener('click', function () {
      $('ai-batch-id').value = btn.dataset.batchId;
      $('ai-batch-name').value = btn.dataset.batchName;
      $('ai-topic-name').value = '';
      $('ai-due-date').value = $('hw-due') ? $('hw-due').value : '';
      stage('empty');
      $('aiAssignmentModal').classList.remove('hidden');
      $('ai-topic-name').focus();
    });
  });

  function field(label, control) { return '<label class="block"><span class="tt-label">' + label + '</span>' + control + '</label>'; }
  function input(path, value) { return '<input type="text" class="tt-field" data-path="' + path + '" value="' + esc(value) + '">'; }
  function area(path, value, rows) { return '<textarea class="tt-field" rows="' + rows + '" data-path="' + path + '">' + esc(value) + '</textarea>'; }

  function render() {
    $('sandbox-board').innerHTML = questions.map(function (q, i) {
      var html = '<div class="tt-card space-y-3"><div class="flex items-center justify-between gap-2"><h3>Question ' + (i + 1) + ' (' + esc(q.marks_weight) + ' marks)</h3></div>';
      html += field('Question', area(i + '.prompt', q.prompt, 3));
      if (q.question_type === 'mcq' && q.options) {
        html += '<div class="grid gap-3 sm:grid-cols-2">' + q.options.map(function (o, k) {
          return field('Option ' + String.fromCharCode(65 + k), input(i + '.options.' + k, o));
        }).join('') + '</div>';
      }
      html += field('Right answer', input(i + '.correct_answer', q.correct_answer));
      html += field('How to solve it', area(i + '.step_by_step_solution', q.step_by_step_solution, 2));
      if (q.question_type === 'case_study' && q.sub_questions) {
        q.sub_questions.forEach(function (s, k) {
          var p = i + '.sub_questions.' + k + '.';
          html += '<div class="p-3 rounded-xl bg-washi border border-zinc-200 space-y-3">' + field('Part ' + (k + 1), input(p + 'prompt', s.prompt)) +
            field('Right answer', input(p + 'correct_answer', s.correct_answer)) + field('How to solve it', input(p + 'step_by_step_solution', s.step_by_step_solution)) + '</div>';
        });
      }
      html += '<div class="flex flex-wrap items-end gap-2 pt-1"><div class="flex-1 min-w-48">' + field('What should change?', '<input type="text" class="tt-field js-change" placeholder="Make it easier">') +
        '</div><button type="button" class="js-regenerate-question tt-btn tt-btn-plain" data-index="' + i + '">Write it again</button></div></div>';
      return html;
    }).join('');
  }

  // Keep the teacher's own edits.
  $('sandbox-board').addEventListener('input', function (e) {
    if (!e.target.dataset.path) return;
    var keys = e.target.dataset.path.split('.');
    var last = keys.pop();
    keys.reduce(function (o, k) { return o[k]; }, questions)[last] = e.target.value;
  });

  $('btn-generate-draft').addEventListener('click', async function () {
    var topic = $('ai-topic-name').value.trim();
    if (!topic) { window.showToast('Type a chapter or topic first.', 'error'); $('ai-topic-name').focus(); return; }
    this.disabled = true;
    stage('loading');
    try {
      var data = await post('/api/ai/questions/generate', {
        batch_id: $('ai-batch-id').value, topic_name: topic, question_type: $('ai-question-type').value,
        count: $('ai-question-count').value, difficulty: $('ai-difficulty').value, cognitive_level: $('ai-cognitive-level').value
      });
      setId = data.set_id;
      questions = data.questions;
      render();
      stage('board');
    } catch (err) {
      window.showToast(err.message, 'error');
      stage('empty');
    }
    this.disabled = false;
  });

  $('sandbox-board').addEventListener('click', async function (e) {
    var btn = e.target.closest('.js-regenerate-question');
    if (!btn) return;
    var i = parseInt(btn.dataset.index, 10);
    btn.disabled = true;
    btn.textContent = 'Writing';
    try {
      var data = await post('/api/ai/questions/regenerate-single', {
        set_id: setId, question_id: questions[i].id, instructions: btn.parentNode.querySelector('.js-change').value
      });
      questions[i] = data.question;
      render();
    } catch (err) {
      window.showToast(err.message, 'error');
      btn.disabled = false;
      btn.textContent = 'Write it again';
    }
  });

  $('btn-assign-homework').addEventListener('click', async function () {
    var due = $('ai-due-date').value;
    if (!due) { window.showToast('Pick a due date first.', 'error'); $('ai-due-date').focus(); return; }
    this.disabled = true;
    try {
      await post('/api/ai/questions/assign', {
        set_id: setId, batch_id: $('ai-batch-id').value, due_date: due,
        generate_worksheet_pdf: $('ai-compile-pdf').checked, questions: questions
      });
      window.location.reload();
    } catch (err) {
      window.showToast(err.message, 'error');
      this.disabled = false;
    }
  });
})();
