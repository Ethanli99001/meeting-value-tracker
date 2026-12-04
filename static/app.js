// Frontend logic: sends the form to the Flask API, shows the AI result, and lists saved meetings.
{
  const $ = (id) => document.getElementById(id);
  // Everything that comes from the server or the AI is treated as text, never as HTML.
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (x) => '$' + Math.round(x).toLocaleString('en-US');
  const VERDICT_CLASS = { 'Worth it': 't0', 'Could be improved': 't1', 'Not worth it': 't2' };
  const FIELDS = ['title', 'date', 'duration_min', 'attendees', 'needed', 'hourly_rate', 'goal', 'notes'];

  let meetings = [];
  let currentId = null;

  const SAMPLE = {
    title: 'Mobile home page redesign sync',
    date: new Date().toISOString().slice(0, 10),
    duration_min: 60, attendees: 8, needed: 5, hourly_rate: 50, had_agenda: true,
    goal: 'Agree on the scope and launch date of the new home page',
    notes: `Design showed two versions (A and B) of the new home page.
Priya (product): A is too dense, users will miss the search bar.
Tom (eng): B needs about 3 weeks of work, A about 2.
Long discussion about keeping the "recommended for you" row. No conclusion.
Marketing (2 people) joined to listen, did not speak.
Decided: go with version B.
Decided: target launch December 20.
Action: Mina to deliver final B mockups by Dec 5.
Action: Leo to check data on the recommended row before next Monday.
Someone should book a review meeting next week.`,
  };

  async function api(path, opts = {}) {
    const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...opts });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  function setMsg(text, isErr = false) {
    $('msg').textContent = text;
    $('msg').classList.toggle('err', isErr);
  }

  function readForm() {
    const m = {};
    FIELDS.forEach((k) => (m[k] = $(k).value));
    m.had_agenda = $('had_agenda').checked;
    return m;
  }

  function fillForm(m) {
    FIELDS.forEach((k) => ($(k).value = m[k] ?? ''));
    $('had_agenda').checked = !!m.had_agenda;
  }

  const list = (items, fmt = (x) => esc(x)) =>
    items && items.length ? items.map((x) => `<li>${fmt(x)}</li>`).join('') : '<li class="none">None found</li>';

  // Show one saved meeting (with its latest AI analysis) on the mint scorecard.
  // `a` is the analysis to display; by default the latest one.
  function showResult(m, a = m.analysis) {
    currentId = m.id;
    $('empty').hidden = true;
    $('result').hidden = false;
    $('rTitle').textContent = m.title + (m.date ? ' · ' + m.date : '');
    $('rCost').textContent = money(m.cost);
    $('rHours').textContent = m.person_hours + ' h';
    if (!a) {
      $('rScore').textContent = '–';
      $('rVerdict').textContent = 'Not analyzed yet';
      $('arc').setAttribute('stroke-dasharray', '0 100');
      return;
    }
    $('arc').setAttribute('stroke-dasharray', `${a.score} 100`);
    $('rScore').textContent = a.score;
    $('rVerdict').textContent = a.verdict;
    $('rSummary').textContent = a.summary;
    $('rDec').textContent = a.decisions.length;
    $('rAct').textContent = `${a.action_items.filter((x) => x.owner).length} / ${a.action_items.length}`;
    $('rAsync').hidden = !a.could_be_async;
    $('rReasons').innerHTML = list(a.reasons);
    $('rDecisions').innerHTML = list(a.decisions);
    $('rActions').innerHTML = list(a.action_items, (x) =>
      esc(x.task) + (x.owner ? ` — <b>${esc(x.owner)}</b>` : ' — <i>no owner</i>') + (x.due ? `, due ${esc(x.due)}` : ''));
    $('rTips').innerHTML = list(a.tips);
    $('rModel').textContent = `Analyzed by ${a.model} · ${a.created_at} UTC`;
    renderRuns(m, a);
    renderTable();
  }

  // Past analyses of this meeting, read from the `analyses` table. Click one to show it.
  function renderRuns(m, shown) {
    const runs = m.analyses || [];
    $('runs').hidden = runs.length < 2;
    if (runs.length < 2) return;
    const scores = runs.map((r) => r.score);
    const lo = Math.min(...scores), hi = Math.max(...scores);
    $('runsNote').textContent = `· ${runs.length} runs, scores ${lo === hi ? lo : lo + '–' + hi}`;
    $('runBtns').innerHTML = runs.map((r, i) =>
      `<button type="button" data-run="${i}" aria-pressed="${r.id === shown.id}">` +
      `${i === 0 ? 'Latest' : '#' + (runs.length - i)} · <b>${esc(r.score)}</b> · ${esc(r.created_at.slice(5, 16))}</button>`).join('');
    $('runBtns').onclick = (e) => {
      const b = e.target.closest('[data-run]');
      if (b) showResult(m, runs[+b.dataset.run]);
    };
  }

  function renderTable() {
    const scored = meetings.filter((m) => m.analysis);
    const total = meetings.reduce((s, m) => s + m.cost, 0);
    const wasted = scored.filter((m) => m.analysis.verdict === 'Not worth it').reduce((s, m) => s + m.cost, 0);
    const avg = scored.length ? Math.round(scored.reduce((s, m) => s + m.analysis.score, 0) / scored.length) : 0;
    $('sum').innerHTML = meetings.length
      ? `<div><b>${meetings.length}</b><span>meetings saved</span></div>
         <div><b>${avg}</b><span>average score</span></div>
         <div><b>${money(total)}</b><span>total people cost</span></div>
         <div><b class="bad">${money(wasted)}</b><span>spent on "Not worth it" meetings</span></div>`
      : '';
    $('tb').innerHTML = meetings.length
      ? meetings.map((m) => {
          const a = m.analysis;
          return `<tr class="${m.id === currentId ? 'sel' : ''}">
            <td class="nw" data-l="Date">${esc(m.date)}</td>
            <td data-l="Meeting">${esc(m.title)}</td>
            <td class="r" data-l="Length">${esc(m.duration_min)} min</td>
            <td class="r" data-l="People">${esc(m.attendees)}</td>
            <td class="r" data-l="Cost">${money(m.cost)}</td>
            <td class="r" data-l="Score"><b>${a ? esc(a.score) : '–'}</b></td>
            <td data-l="Verdict">${a ? `<span class="tag ${VERDICT_CLASS[a.verdict] || ''}">${esc(a.verdict)}</span>` : ''}</td>
            <td class="r"><button type="button" class="ghost small" data-open="${m.id}">Open</button>
              <button type="button" class="ghost small" data-del="${m.id}">Delete</button></td></tr>`;
        }).join('')
      : '<tr><td colspan="8" class="empty">No meetings saved yet. Click "Load sample notes", then "Analyze &amp; save".</td></tr>';
  }

  async function loadMeetings() {
    try {
      meetings = await api('/api/meetings');
      renderTable();
    } catch (e) {
      $('tb').innerHTML = `<tr><td colspan="8" class="empty">Could not load meetings: ${esc(e.message)}</td></tr>`;
    }
  }

  // Submit: user input -> POST /api/meetings -> AI analysis -> saved in SQLite -> shown here.
  $('f').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = $('go');
    btn.disabled = true;
    setMsg('AI is reading your notes…');
    try {
      const saved = await api('/api/meetings', { method: 'POST', body: JSON.stringify(readForm()) });
      setMsg('Saved to database.');
      await loadMeetings();
      showResult(saved);
    } catch (err) {
      setMsg(err.message, true);
    } finally {
      btn.disabled = false;
    }
  });

  $('re').addEventListener('click', async () => {
    if (!currentId) return;
    const btn = $('re');
    btn.disabled = true;
    btn.textContent = 'Analyzing…';
    try {
      const m = await api(`/api/meetings/${currentId}/analyze`, { method: 'POST' });
      await loadMeetings();
      showResult(m);
    } catch (err) {
      $('rModel').textContent = err.message;
    } finally {
      btn.disabled = false;
      btn.textContent = 'Re-analyze';
    }
  });

  $('tb').addEventListener('click', async (e) => {
    const open = e.target.closest('[data-open]');
    const del = e.target.closest('[data-del]');
    if (open) {
      const m = await api(`/api/meetings/${open.dataset.open}`);
      fillForm(m);
      showResult(m);
      $('card').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    if (del) {
      if (!del.dataset.sure) { del.dataset.sure = '1'; del.textContent = 'Confirm'; return; }
      await api(`/api/meetings/${del.dataset.del}`, { method: 'DELETE' });
      if (Number(del.dataset.del) === currentId) { currentId = null; $('result').hidden = true; $('empty').hidden = false; }
      await loadMeetings();
    }
  });

  $('sample').addEventListener('click', () => { fillForm(SAMPLE); setMsg('Sample loaded. Click "Analyze & save".'); });
  $('clear').addEventListener('click', () => {
    fillForm({ date: new Date().toISOString().slice(0, 10), duration_min: 30, attendees: 4, needed: 4, hourly_rate: 50 });
    setMsg('');
    $('title').focus();
  });

  api('/api/status').then((s) => {
    const el = $('status');
    if (s.ai_mode === 'gemini') { el.textContent = `AI: Google ${s.model}`; el.classList.add('ok'); }
    else el.textContent = 'No API key: using rule-based fallback';
  }).catch(() => {});

  $('clear').click();
  loadMeetings();
}
