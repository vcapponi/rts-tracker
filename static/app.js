import {
  aggregatePeriods, barEdges, daysBetween, errorMessage, esc, filterAssignments,
  fmtDate, fmtMonth, hasInvalidEnd, isoDate,
} from './lib.js?v=3';

// ── State ──────────────────────────────────────────────────────────────────
const state = {
  assignments: [],
  people: [],
  activeTab: 'timeline',
  timeline: { text: '', status: '', hideFinished: true },
  capacity: { start: isoDate(new Date()).slice(0, 7), months: 12, granularity: 'month', confirmedOnly: false },
  free: { start: isoDate(new Date()), end: isoDate(new Date(Date.now() + 28 * 86400000)), min: 20, confirmedOnly: false },
};

// ── API helpers ────────────────────────────────────────────────────────────
async function request(path, options = {}) {
  const r = await fetch(path, options);
  if (!r.ok) throw new Error(errorMessage(await r.text()));
  return r;
}

const withJson = (method, body) =>
  ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

const api = {
  get: async path => (await request(path)).json(),
  post: (path, body) => request(path, withJson('POST', body)),
  patch: (path, body) => request(path, withJson('PATCH', body)),
  // Returns the id of the change, for undoing it.
  del: async path => (await request(path, { method: 'DELETE' })).headers.get('X-Change-Id'),
  upload: async (path, fields) => {
    const body = new FormData();
    Object.entries(fields).forEach(([k, v]) => body.append(k, v));
    return (await request(path, { method: 'POST', body })).json();
  },
};

// ── Messages ───────────────────────────────────────────────────────────────
let _toastTimer = null;

function toast(message, undoId = null) {
  const box = el('toast');
  box.textContent = message;
  if (undoId) {
    const btn = document.createElement('button');
    btn.textContent = 'Undo';
    btn.addEventListener('click', () => undoChange(undoId));
    box.append(btn);
  }
  box.classList.remove('hidden');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => box.classList.add('hidden'), undoId ? 10000 : 5000);
}

// Runs an action and shows any failure instead of losing it.
async function attempt(action) {
  try {
    await action();
  } catch (e) {
    console.error(e);
    toast(e.message);
  }
}

const undoChange = id => attempt(async () => {
  await api.post(`/api/history/${id}/undo`, {});
  el('cell-modal-overlay').classList.add('hidden');
  await loadAll();
  toast('Undone');
});

// ── Utilities ──────────────────────────────────────────────────────────────
function el(id) { return document.getElementById(id); }
function statusChip(s) {
  const cls = { Confirmed: 'confirmed', Possible: 'possible' }[s] || 'other';
  return `<span class="chip chip-${cls}">${esc(s)}</span>`;
}

function lerp(a, b, t) { return Math.round(a + (b - a) * t); }

// 0% → white, 100% → dark green, >100% → orange (saturating at 200%).
function heatColour(pct) {
  if (!pct || pct <= 0) return '';
  let r, g, b;
  if (pct <= 100) {
    const t = pct / 100;
    r = lerp(255, 27, t); g = lerp(255, 94, t); b = lerp(255, 32, t);
  } else {
    const t = Math.min((pct - 100) / 100, 1);
    r = lerp(255, 230, t); g = lerp(224, 81, t); b = lerp(178, 0, t);
  }
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  const textColour = luminance < 0.55 ? '#fff' : '#202124';
  return `background:rgb(${r},${g},${b});color:${textColour}`;
}

// ── Tab routing ────────────────────────────────────────────────────────────
function activateTab(name) {
  state.activeTab = name;
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === `tab-${name}`));
  return renderActiveTab();
}

async function renderActiveTab() {
  const t = state.activeTab;
  try {
    if (t === 'timeline') await renderTimeline();
    if (t === 'capacity') await renderCapacity();
    if (t === 'free') await renderFree();
    if (t === 'people') renderPeople();
  } catch (e) {
    showLoadError(e);
  }
}

// Show failures on the page rather than leaving it stuck on "Loading…"
function showLoadError(e) {
  console.error(e);
  const message = document.createElement('div');
  message.className = 'empty-state';
  message.textContent = `Could not load this page: ${e.message}. Please reload and try again.`;
  el(`tab-${state.activeTab}`).replaceChildren(message);
}

// ── Load data ──────────────────────────────────────────────────────────────
async function loadAll() {
  try {
    [state.assignments, state.people] = await Promise.all([
      api.get('/api/assignments'), api.get('/api/people'),
    ]);
  } catch (e) {
    showLoadError(e);
    return;
  }
  await renderActiveTab();
}

// ── Modal ──────────────────────────────────────────────────────────────────
let _modalId = null;

function openModal(id, prefill = null) {
  _modalId = id;
  const a = id ? state.assignments.find(x => x.id === id) : (prefill || {});
  el('modal-title').textContent = id ? 'Edit Assignment' : 'Add Assignment';
  el('f-person').value  = a.person     || '';
  el('f-account').value = a.account    || '';
  el('f-product').value = a.product    || '';
  el('f-status').value  = a.status     || 'Confirmed';
  el('f-start').value   = a.start_date || '';
  el('f-end').value     = a.end_date   || '';
  el('f-effort').value  = a.effort != null ? Math.round(a.effort * 100) : 50;
  el('f-notes').value   = a.notes      || '';
  el('modal-delete').classList.toggle('hidden', !id);
  el('modal-dup').classList.toggle('hidden', !id);
  el('modal-error').classList.add('hidden');
  el('person-list').innerHTML = state.people.map(p => `<option value="${esc(p.name)}">`).join('');
  el('modal-overlay').classList.remove('hidden');
  el('f-person').focus();
}

function closeModal() { el('modal-overlay').classList.add('hidden'); }

async function saveModal() {
  const pct = parseFloat(el('f-effort').value);
  const body = {
    person:     el('f-person').value.trim(),
    account:    el('f-account').value.trim(),
    product:    el('f-product').value.trim(),
    status:     el('f-status').value,
    start_date: el('f-start').value || null,
    end_date:   el('f-end').value   || null,
    effort:     isNaN(pct) ? 0.5 : Math.round(pct) / 100,
    notes:      el('f-notes').value.trim() || null,
  };
  try {
    if (_modalId) {
      await api.patch(`/api/assignments/${_modalId}`, body);
    } else {
      await api.post('/api/assignments', body);
    }
    closeModal();
    await loadAll();
  } catch (e) {
    el('modal-error').textContent = e.message;
    el('modal-error').classList.remove('hidden');
  }
}

async function deleteModal() {
  if (!_modalId || !confirm('Delete this assignment?')) return;
  await attempt(async () => {
    const undoId = await api.del(`/api/assignments/${_modalId}`);
    closeModal();
    await loadAll();
    toast('Assignment deleted', undoId);
  });
}

function duplicateModal() {
  const prefill = {
    person:     el('f-person').value.trim(),
    account:    el('f-account').value.trim(),
    product:    el('f-product').value.trim(),
    status:     el('f-status').value,
    start_date: el('f-start').value || null,
    end_date:   el('f-end').value   || null,
    effort:     (Number.isNaN(parseFloat(el('f-effort').value)) ? 50 : parseFloat(el('f-effort').value)) / 100,
    notes:      el('f-notes').value.trim() || null,
  };
  closeModal();
  openModal(null, prefill);
}

// ══════════════════════════════════════════════════════════════════════════
// TIMELINE TAB
// ══════════════════════════════════════════════════════════════════════════
async function renderTimeline() {
  const panel = el('tab-timeline');
  const f = state.timeline;
  panel.innerHTML = `
    <div class="timeline-toolbar">
      <button class="btn btn-primary" id="tl-add">+ Add Assignment</button>
      <button class="btn btn-secondary" id="tl-jump-today">Jump to Today</button>
      <input type="search" id="tl-search" placeholder="Search…" aria-label="Search" value="${esc(f.text)}">
      <select id="tl-status" aria-label="Status">
        ${['', 'Confirmed', 'Possible'].map(v => `<option value="${v}"${v === f.status ? ' selected' : ''}>${v || 'All statuses'}</option>`).join('')}
      </select>
      <label class="check"><input type="checkbox" id="tl-hide"${f.hideFinished ? ' checked' : ''}> Hide finished</label>
      <span id="tl-count"></span>
    </div>
    <div id="tl-issues"></div>
    <div class="timeline-wrap" id="tl-body"><div class="empty-state">Loading…</div></div>
    <div class="tl-tooltip" id="tl-tooltip"></div>`;

  el('tl-add').addEventListener('click', () => openModal(null));
  renderIssues();

  const all = await api.get('/api/views/timeline');
  const refresh = () => {
    if (el('tl-body')) renderTimelineBody(filterAssignments(all, f, isoDate(new Date())), all.length);
  };
  el('tl-search').addEventListener('input', e => { f.text = e.target.value; refresh(); });
  el('tl-status').addEventListener('change', e => { f.status = e.target.value; refresh(); });
  el('tl-hide').addEventListener('change', e => { f.hideFinished = e.target.checked; refresh(); });
  refresh();
}

// Assignments that need attention, whatever the filters say.
function renderIssues() {
  const list = (title, items, describe) => !items.length ? '' : `
    <details class="issues"${title.startsWith('Needs') ? ' open' : ''}>
      <summary>${title} (${items.length})</summary>
      ${items.map(a => `<button class="issue" data-id="${a.id}">${esc(a.person)} · ${esc(a.account)} · ${esc(a.product)}${describe(a)}</button>`).join('')}
    </details>`;
  const box = el('tl-issues');
  box.innerHTML =
    list('Needs fixing: ends before it starts', state.assignments.filter(hasInvalidEnd),
      a => ` (${fmtDate(a.start_date)} – ${fmtDate(a.end_date)})`) +
    list('No dates yet', state.assignments.filter(a => !a.start_date), () => '');
  box.querySelectorAll('.issue').forEach(btn =>
    btn.addEventListener('click', () => openModal(+btn.dataset.id)));
}

function renderTimelineBody(assignments, totalCount) {
  const panel = el('tl-body');
  const tooltip = el('tl-tooltip');
  tooltip.style.display = 'none';
  el('tl-jump-today').onclick = null;
  el('tl-count').textContent = `${assignments.length} of ${totalCount} assignments`;
  if (!assignments.length) {
    panel.innerHTML = '<div class="empty-state">No assignments with dates to display.</div>';
    return;
  }

  const WEEK_W = 28;

  // Parse dates without timezone shift
  const parseDate = s => { const [y,m,d] = s.split('-'); return new Date(+y, +m-1, +d); };

  // Compute week range
  const allDates = assignments.flatMap(a =>
    [a.start_date, a.end_date && !hasInvalidEnd(a) ? a.end_date : a.start_date].map(parseDate));
  // Ongoing assignments (no end date) run to the edge of the chart, at least three months ahead.
  if (assignments.some(a => !a.end_date)) {
    const ahead = new Date();
    ahead.setHours(0, 0, 0, 0);
    ahead.setDate(ahead.getDate() + 90);
    allDates.push(ahead);
  }
  const minDate = new Date(Math.min(...allDates));
  const maxDate = new Date(Math.max(...allDates));

  // Snap to Monday
  const startMonday = new Date(minDate);
  startMonday.setDate(startMonday.getDate() - ((startMonday.getDay() + 6) % 7));
  const endSunday = new Date(maxDate);
  endSunday.setDate(endSunday.getDate() + (6 - ((endSunday.getDay() + 6) % 7)));

  const weeks = [];
  let cur = new Date(startMonday);
  while (cur <= endSunday) {
    weeks.push(new Date(cur));
    cur.setDate(cur.getDate() + 7);
  }

  const totalWeekW = weeks.length * WEEK_W;

  const dayIndex = s => daysBetween(startMonday, parseDate(s));

  // Today line position
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const todayPx = ((today - startMonday) / 86400000) / 7 * WEEK_W;
  const showToday = todayPx >= 0 && todayPx <= totalWeekW;
  const todayDateLabel = `${today.getDate()} ${today.toLocaleString('en-GB', { month: 'short' })}`;
  const todayLineHTML = showToday
    ? `<div class="tl-today-line" style="left:${todayPx.toFixed(1)}px" title="Today: ${todayDateLabel}"></div>`
    : '';

  // Build day-accurate month header spans (month boundaries at actual calendar day, not week start)
  const monthSpans = [];
  {
    let cursor = new Date(startMonday.getFullYear(), startMonday.getMonth(), 1);
    while (cursor <= endSunday) {
      const nextMonth = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1);
      const leftPx = Math.max(0, (cursor - startMonday) / 86400000 / 7 * WEEK_W);
      const rightPx = Math.min((nextMonth - startMonday) / 86400000 / 7 * WEEK_W, totalWeekW);
      if (rightPx > leftPx) {
        monthSpans.push({
          label: fmtMonth(`${cursor.getFullYear()}-${String(cursor.getMonth()+1).padStart(2,'0')}-01`),
          leftPx, widthPx: rightPx - leftPx,
        });
      }
      cursor = nextMonth;
    }
  }

  // Group assignments by person
  const byPerson = {};
  assignments.forEach(a => {
    if (!byPerson[a.person]) byPerson[a.person] = [];
    byPerson[a.person].push(a);
  });

  const gridStyle = `display:grid;grid-template-columns:170px 180px 80px 80px 1fr`;

  // Month header row (spans)
  const monthHeaderHTML = monthSpans.map(ms =>
    `<div class="tl-month-label" style="left:${ms.leftPx.toFixed(1)}px;width:${ms.widthPx.toFixed(1)}px">${ms.label}</div>`
  ).join('');

  // Week sub-header ticks
  const weekSubHTML = weeks.map((w, i) =>
    `<div class="tl-week-tick" style="left:${i * WEEK_W}px">${w.getDate()}</div>`
  ).join('');

  // Data rows: 4 sticky cells + one spanning week area
  let rowsHTML = '';
  Object.entries(byPerson).forEach(([person, pasgs]) => {
    pasgs.forEach((a, pi) => {
      const invalidEnd = hasInvalidEnd(a);
      const startDay = dayIndex(a.start_date);
      const endDay = !a.end_date ? weeks.length * 7 - 1
        : dayIndex(invalidEnd ? a.start_date : a.end_date);
      const { left, right } = barEdges(startDay, endDay, WEEK_W / 7);
      const endLabel = a.end_date ? fmtDate(a.end_date) : 'Ongoing';
      const barW  = Math.max(right - left, 6);

      const pct = Math.round((a.effort ?? 0.5) * 100);
      const productLabel = a.product;
      const assignLabel = esc(`${a.account} · ${productLabel} · ${pct}%`);
      const safePerson = esc(person);
      const safeTitle = esc(`${a.person}\n${a.account} · ${productLabel}\n${a.status} · ${pct}%\n${fmtDate(a.start_date)} – ${endLabel}${invalidEnd ? ' (check dates: ends before it starts)' : ''}${a.notes ? '\n' + a.notes : ''}`);

      // Mark first row of each person group for separator styling
      const sep = pi === 0 ? ' tl-person-start' : '';

      rowsHTML += `
        <div class="tl-cell sticky tl-col-0${sep}">${pi === 0 ? `<span class="chip chip-person" title="${safePerson}">${safePerson}</span><button class="tl-add-person-btn" data-person="${safePerson}" title="Add assignment for ${safePerson}">+</button><button class="tl-remove-person-btn" data-person="${safePerson}" title="Remove ${safePerson} and all their assignments">&times;</button>` : ''}</div>
        <div class="tl-cell sticky tl-col-1${sep}" title="${assignLabel}">${assignLabel}</div>
        <div class="tl-cell sticky tl-col-2${sep}">${fmtDate(a.start_date)}</div>
        <div class="tl-cell sticky tl-col-3${sep}${invalidEnd ? ' tl-invalid-date' : ''}"${invalidEnd ? ' title="Check dates: ends before it starts"' : ''}>${invalidEnd ? '⚠ ' : ''}${endLabel}</div>
        <div class="tl-weeks-span${sep}" style="width:${totalWeekW}px">
          ${todayLineHTML}
          <div class="tl-bar"
            style="left:${left.toFixed(1)}px;width:${barW.toFixed(1)}px;background:${a.colour?.bg||'#ccc'};color:${a.colour?.text||'#000'}"
            data-id="${a.id}" data-tip="${safeTitle}">
            <span class="tl-bar-label">${pct}%</span>
          </div>
        </div>`;
    });
  });

  panel.innerHTML = `
      <div class="timeline-scroll" id="tl-scroll">
        <!-- Fixed left header -->
        <div class="tl-grid" style="${gridStyle}">
          <div class="tl-header-cell sticky tl-col-0">Person</div>
          <div class="tl-header-cell sticky tl-col-1">Assignment</div>
          <div class="tl-header-cell sticky tl-col-2">Start</div>
          <div class="tl-header-cell sticky tl-col-3">End</div>
          <!-- Week area header: month labels + week ticks + today label -->
          <div class="tl-header-cell tl-weeks-header" style="width:${totalWeekW}px;position:relative;overflow:hidden">
            <div class="tl-months-row">${monthHeaderHTML}${showToday ? `<div class="tl-today-header" style="left:${todayPx.toFixed(1)}px"><span class="tl-today-label">${todayDateLabel}</span></div>` : ''}</div>
            <div class="tl-weeks-row">${weekSubHTML}</div>
          </div>
          <!-- Data rows -->
          ${rowsHTML}
        </div>
      </div>`;

  if (showToday) el('tl-jump-today').onclick = scrollToToday;

  // Per-person "+" buttons
  panel.querySelectorAll('.tl-add-person-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      e.stopPropagation();
      openModal(null, { person: btn.dataset.person });
    });
  });

  // Per-person remove buttons
  panel.querySelectorAll('.tl-remove-person-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      e.stopPropagation();
      removePerson(btn.dataset.person);
    });
  });

  // Tooltip
  panel.querySelectorAll('.tl-bar').forEach(bar => {
    bar.addEventListener('mouseenter', () => { tooltip.textContent = bar.dataset.tip; tooltip.style.display = 'block'; });
    bar.addEventListener('mousemove', e => { tooltip.style.left = (e.clientX+12)+'px'; tooltip.style.top = (e.clientY+12)+'px'; });
    bar.addEventListener('mouseleave', () => { tooltip.style.display = 'none'; });
    bar.addEventListener('click', () => openModal(+bar.dataset.id));
  });

  // Scroll to show today's line centred in the visible area
  function scrollToToday() {
    const scrollEl = panel.querySelector('#tl-scroll');
    if (!scrollEl) return;
    const stickyWidth = 510; // 170+180+80+80
    const visibleWidth = scrollEl.clientWidth - stickyWidth;
    scrollEl.scrollLeft = Math.max(0, todayPx - visibleWidth / 2);
  }
  if (showToday) scrollToToday();
}

// ══════════════════════════════════════════════════════════════════════════
// CAPACITY TAB — per-resource utilisation % by month
// ══════════════════════════════════════════════════════════════════════════
let _capacityRender = 0;

async function renderCapacity() {
  const renderId = ++_capacityRender;
  const panel = el('tab-capacity');
  const { start, months, granularity, confirmedOnly } = state.capacity;

  panel.innerHTML = buildCapControls(state.capacity) +
    '<div class="heatmap-wrap"><div class="empty-state">Loading…</div></div>';

  bindCapControls();

  const raw = await api.get(`/api/views/capacity?start=${start}&months=${months}&confirmed_only=${confirmedOnly}`);
  // A newer change of controls has replaced this view while it was loading.
  if (renderId !== _capacityRender) return;
  const { people, periods, matrix } = aggregatePeriods(raw, granularity);

  const headerCols = ['<th class="person-col">Person</th>',
    ...periods.map(p => `<th>${p.label}</th>`)].join('');

  const peopleRows = people.map(person => {
    const vals = matrix[person];
    const cells = vals.map((v, i) => {
      const style = heatColour(v);
      const ovl = v > 100 ? ' overload' : '';
      const display = v === null ? 'Leave' : v ? `${v}%` : '';
      return `<td class="${ovl}" style="${style}" data-person="${encodeURIComponent(person)}" data-period="${i}">${display}</td>`;
    }).join('');
    return `<tr><td class="person-col"><span class="chip chip-person">${esc(person)}</span></td>${cells}</tr>`;
  }).join('');

  panel.querySelector('.heatmap-wrap').innerHTML = `
    <table class="heatmap-table">
      <thead><tr>${headerCols}</tr></thead>
      <tbody>${peopleRows}</tbody>
    </table>`;

  // Click to drill down
  panel.querySelectorAll('.heatmap-table td[data-period]').forEach(td => {
    const period = periods[+td.dataset.period];
    td.addEventListener('click', () => showCellDetail(
      decodeURIComponent(td.dataset.person), period
    ));
  });
}

function buildCapControls({ start, months, granularity, confirmedOnly }) {
  const gBtn = (g, label) =>
    `<button type="button" data-g="${g}" class="${granularity === g ? 'active' : ''}">${label}</button>`;
  return `<div class="heatmap-controls">
    <div class="control-group">
      <span class="control-label">From</span>
      <input type="month" id="cap-start" value="${start}">
    </div>
    <div class="control-group">
      <span class="control-label">Months</span>
      <input type="number" id="cap-months" value="${months}" min="1" max="36">
    </div>
    <div class="control-group">
      <span class="control-label">View</span>
      <div class="segmented" id="cap-granularity">
        ${gBtn('month', 'Month')}${gBtn('quarter', 'Quarter')}${gBtn('year', 'Year')}
      </div>
    </div>
    <label class="check"><input type="checkbox" id="cap-confirmed"${confirmedOnly ? ' checked' : ''}> Confirmed work only</label>
    <span class="control-label">Average over working days; 100% = the person's own hours are full</span>
  </div>`;
}

function bindCapControls() {
  const reload = () => attempt(renderCapacity);
  el('cap-start').addEventListener('change', e => { if (e.target.value) { state.capacity.start = e.target.value; reload(); } });
  el('cap-months').addEventListener('change', e => {
    state.capacity.months = Math.min(36, Math.max(1, Math.round(+e.target.value) || 12));
    reload();
  });
  el('cap-confirmed').addEventListener('change', e => { state.capacity.confirmedOnly = e.target.checked; reload(); });
  el('cap-granularity').querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => { state.capacity.granularity = btn.dataset.g; reload(); });
  });
}

async function showCellDetail(person, period) {
  const periodStart = period.months[0];
  const periodEnd = period.months[period.months.length - 1].slice(0, 7) + '-31';

  const periodAssignments = state.assignments.filter(a =>
    a.person === person &&
    (!state.capacity.confirmedOnly || a.status === 'Confirmed') &&
    a.start_date && !(a.end_date && a.end_date < a.start_date) &&
    a.start_date <= periodEnd &&
    (!a.end_date || a.end_date >= periodStart)
  );

  el('cell-modal-title').textContent = `${person} — ${period.label}`;
  el('cell-modal-body').innerHTML = periodAssignments.length === 0
    ? '<p style="color:#5f6368">No assignments</p>'
    : periodAssignments.map(a => `
        <div style="padding:6px 0;border-bottom:1px solid #e0e0e0">
          ${esc(a.account)} · ${esc(a.product)} · ${Math.round((a.effort ?? 0.5) * 100)}%
          ${statusChip(a.status)}
          <span style="color:#5f6368;font-size:11px">${fmtDate(a.start_date)} – ${a.end_date ? fmtDate(a.end_date) : 'Ongoing'}</span>
        </div>`).join('');
  el('cell-modal-overlay').classList.remove('hidden');
}

// ══════════════════════════════════════════════════════════════════════════
// WHO IS FREE TAB
// ══════════════════════════════════════════════════════════════════════════
async function renderFree() {
  const panel = el('tab-free');
  const f = state.free;
  panel.innerHTML = `
    <div class="heatmap-controls">
      <label class="check">From <input type="date" id="free-start" value="${f.start}"></label>
      <label class="check">To <input type="date" id="free-end" value="${f.end}"></label>
      <label class="check">At least <input type="number" id="free-min" min="0" max="100" step="10" value="${f.min}"> % free on average</label>
      <label class="check"><input type="checkbox" id="free-confirmed"${f.confirmedOnly ? ' checked' : ''}> Confirmed work only</label>
      <span class="control-label">100% = a full-time week</span>
    </div>
    <div class="heatmap-wrap" id="free-body"><div class="empty-state">Loading…</div></div>`;

  const load = () => attempt(async () => {
    if (!f.start || !f.end) return;
    const rows = (await api.get(`/api/views/free?start=${f.start}&end=${f.end}&confirmed_only=${f.confirmedOnly}`))
      .filter(r => r.average_free >= f.min);
    if (!el('free-body')) return;
    el('free-body').innerHTML = !rows.length
      ? '<div class="empty-state">Nobody has that much time free in this period.</div>'
      : `<table class="plain-table">
          <thead><tr><th>Person</th><th>Free on average</th><th>Free on busiest day</th><th>Leave days</th></tr></thead>
          <tbody>${rows.map(r => `<tr><td>${esc(r.person)}</td><td><b>${r.average_free}%</b></td><td>${r.lowest_free}%</td><td>${r.leave_days || ''}</td></tr>`).join('')}</tbody>
        </table>`;
  });
  el('free-start').addEventListener('change', e => { f.start = e.target.value; load(); });
  el('free-end').addEventListener('change', e => { f.end = e.target.value; load(); });
  el('free-min').addEventListener('change', e => { f.min = +e.target.value; load(); });
  el('free-confirmed').addEventListener('change', e => { f.confirmedOnly = e.target.checked; load(); });
  await load();
}

// ══════════════════════════════════════════════════════════════════════════
// PEOPLE TAB — working hours and leave
// ══════════════════════════════════════════════════════════════════════════
function removePerson(name) {
  // Count everything that will go, including work with no dates.
  const count = state.assignments.filter(a => a.person === name).length;
  if (!confirm(`Remove ${name}, their leave and ${count} assignment${count === 1 ? '' : 's'}?`)) return;
  attempt(async () => {
    const undoId = await api.del(`/api/people/${encodeURIComponent(name)}`);
    await loadAll();
    toast(`${name} removed`, undoId);
  });
}

function renderPeople() {
  const panel = el('tab-people');
  const rows = state.people.map((p, i) => `
    <tr>
      <td>${esc(p.name)}</td>
      <td><input type="number" class="pp-hours" data-i="${i}" min="1" max="60" step="0.5" value="${p.weekly_hours}" aria-label="Weekly hours"></td>
      <td>${state.assignments.filter(a => a.person === p.name).length}</td>
      <td class="pp-leave">
        ${p.leave.map(l => `<span class="chip chip-person" title="${esc(l.notes)}">${fmtDate(l.start_date)} – ${fmtDate(l.end_date)} <button class="chip-x" data-leave="${l.id}" title="Delete leave">×</button></span>`).join(' ')}
        <form data-i="${i}" class="pp-leave-form">
          <input type="date" name="start" required aria-label="Leave from"><input type="date" name="end" required aria-label="Leave to">
          <button class="btn btn-secondary btn-sm">Add leave</button>
        </form>
      </td>
      <td><button class="btn btn-danger btn-sm pp-remove" data-i="${i}">Remove</button></td>
    </tr>`).join('');

  panel.innerHTML = `
    <form class="heatmap-controls" id="pp-add">
      <input type="text" name="name" placeholder="New person's name" required maxlength="200">
      <label class="check">Hours per week <input type="number" name="hours" min="1" max="60" step="0.5" value="40" required></label>
      <button class="btn btn-primary">+ Add Person</button>
    </form>
    <div class="heatmap-wrap"><table class="plain-table">
      <thead><tr><th>Person</th><th>Hours per week</th><th>Assignments</th><th>Leave</th><th></th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;

  const save = action => attempt(async () => { await action(); await loadAll(); });
  const personAt = node => state.people[+node.dataset.i].name;

  el('pp-add').addEventListener('submit', e => {
    e.preventDefault();
    const d = new FormData(e.target);
    save(() => api.post('/api/people', { name: d.get('name'), weekly_hours: +d.get('hours') }));
  });
  panel.querySelectorAll('.pp-hours').forEach(input => input.addEventListener('change', () =>
    save(() => api.patch(`/api/people/${encodeURIComponent(personAt(input))}`, { weekly_hours: +input.value }))));
  panel.querySelectorAll('.pp-leave-form').forEach(form => form.addEventListener('submit', e => {
    e.preventDefault();
    const d = new FormData(form);
    save(() => api.post('/api/leave', { person: personAt(form), start_date: d.get('start'), end_date: d.get('end') }));
  }));
  panel.querySelectorAll('.chip-x').forEach(btn => btn.addEventListener('click', () => attempt(async () => {
    const undoId = await api.del(`/api/leave/${btn.dataset.leave}`);
    await loadAll();
    toast('Leave deleted', undoId);
  })));
  panel.querySelectorAll('.pp-remove').forEach(btn =>
    btn.addEventListener('click', () => removePerson(personAt(btn))));
}

// ── History and import ─────────────────────────────────────────────────────
function openInfoModal(title, html) {
  el('cell-modal-title').textContent = title;
  el('cell-modal-body').innerHTML = html;
  el('cell-modal-overlay').classList.remove('hidden');
}

const showHistory = () => attempt(async () => {
  const changes = await api.get('/api/history');
  openInfoModal('Recent changes', changes.map(c => `
    <div class="list-row">
      <span>${esc(c.summary)}<br><small>${new Date(c.created_at).toLocaleString('en-GB')}</small></span>
      ${c.undone ? '<small>Undone</small>' : `<button class="btn btn-secondary btn-sm" data-undo="${c.id}">Undo</button>`}
    </div>`).join('') || '<p>No changes yet.</p>');
  el('cell-modal-body').querySelectorAll('[data-undo]').forEach(btn =>
    btn.addEventListener('click', () => undoChange(btn.dataset.undo)));
});

const previewImport = file => attempt(async () => {
  const plan = await api.upload('/api/import/preview', { file });
  const show = v => esc(v === null ? 'none' : v);
  const label = a => `${esc(a.person)} · ${esc(a.account)} · ${esc(a.product)}`;
  const section = (title, rows) => !rows.length ? '' :
    `<details${rows.length <= 10 ? ' open' : ''}><summary>${title} (${rows.length})</summary>${rows.map(r => `<div class="list-row">${r}</div>`).join('')}</details>`;
  const nothing = !plan.added.length && !plan.updated.length;
  openInfoModal(`Preview: ${file.name}`,
    section('Warnings', plan.warnings.map(esc)) +
    section('New', plan.added.map(a => `${label(a)} · ${fmtDate(a.start_date) || 'no dates'} – ${fmtDate(a.end_date) || 'Ongoing'} · ${Math.round(a.effort * 100)}%`)) +
    section('Updated', plan.updated.map(a => `${label(a)}<br>${Object.entries(a.changes).map(([f, c]) => `${f.replace('_', ' ')}: ${show(c.from)} → ${show(c.to)}`).join('; ')}`)) +
    `<p>${plan.unchanged} unchanged. Nothing has been saved yet.</p>
     ${nothing ? '' : '<button class="btn btn-primary" id="import-apply">Save these changes</button>'}`);
  el('import-apply')?.addEventListener('click', e => {
    e.target.disabled = true;
    attempt(async () => {
      const result = await api.upload('/api/import/apply', { file, fingerprint: plan.fingerprint });
      el('cell-modal-overlay').classList.add('hidden');
      await loadAll();
      toast(`Imported: ${result.added} added, ${result.updated} updated`, result.change_id);
    }).finally(() => { e.target.disabled = false; });
  });
});

// ── Init ───────────────────────────────────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => activateTab(btn.dataset.tab));
});

el('modal-close').addEventListener('click', closeModal);
el('modal-cancel').addEventListener('click', closeModal);
el('modal-save').addEventListener('click', saveModal);
el('modal-delete').addEventListener('click', deleteModal);
el('modal-dup').addEventListener('click', duplicateModal);
el('modal-overlay').addEventListener('click', e => { if (e.target === el('modal-overlay')) closeModal(); });

el('cell-modal-close').addEventListener('click', () => el('cell-modal-overlay').classList.add('hidden'));
el('cell-modal-overlay').addEventListener('click', e => { if (e.target === el('cell-modal-overlay')) el('cell-modal-overlay').classList.add('hidden'); });

el('history-btn').addEventListener('click', showHistory);
el('import-btn').addEventListener('click', () => el('import-file').click());
el('import-file').addEventListener('change', e => {
  const [file] = e.target.files;
  e.target.value = ''; // so that choosing the same file again works
  if (file) previewImport(file);
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  closeModal();
  el('cell-modal-overlay').classList.add('hidden');
});

loadAll();
