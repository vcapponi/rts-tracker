// ── State ──────────────────────────────────────────────────────────────────
const state = {
  assignments: [],
  activeTab: 'timeline',
  capacity: { start: '2026-02', months: 16, granularity: 'month' },
};

// ── API helpers ────────────────────────────────────────────────────────────
const api = {
  async get(path) {
    const r = await fetch(path);
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async post(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async patch(path, body) {
    const r = await fetch(path, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async del(path) {
    const r = await fetch(path, { method: 'DELETE' });
    if (!r.ok) throw new Error(await r.text());
  },
  async put(path, body) {
    const r = await fetch(path, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
};

// ── Utilities ──────────────────────────────────────────────────────────────
function el(id) { return document.getElementById(id); }
function fmtDate(d) { return d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: '2-digit' }) : ''; }
function fmtMonth(iso) {
  const [y, m] = iso.split('-');
  return new Date(+y, +m - 1, 1).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' });
}

function statusChip(s) {
  const cls = { Confirmed: 'confirmed', Possible: 'possible' }[s] || 'other';
  return `<span class="chip chip-${cls}">${s}</span>`;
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

function monthRange(startYM, count) {
  const [y0, m0] = startYM.split('-').map(Number);
  const months = [];
  let y = y0, m = m0;
  for (let i = 0; i < count; i++) {
    months.push(`${y}-${String(m).padStart(2, '0')}`);
    m++;
    if (m > 12) { m = 1; y++; }
  }
  return months;
}

// ── Tab routing ────────────────────────────────────────────────────────────
function activateTab(name) {
  state.activeTab = name;
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === `tab-${name}`));
  renderActiveTab();
}

async function renderActiveTab() {
  const t = state.activeTab;
  try {
    if (t === 'timeline') await renderTimeline();
    if (t === 'capacity') await renderCapacity();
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
    state.assignments = await api.get('/api/assignments');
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
  // Populate person autocomplete
  const people = [...new Set(state.assignments.map(x => x.person))].sort();
  el('person-list').innerHTML = people.map(p => `<option value="${p}">`).join('');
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
  await api.del(`/api/assignments/${_modalId}`);
  closeModal();
  await loadAll();
}

function duplicateModal() {
  const prefill = {
    person:     el('f-person').value.trim(),
    account:    el('f-account').value.trim(),
    product:    el('f-product').value.trim(),
    status:     el('f-status').value,
    start_date: el('f-start').value || null,
    end_date:   el('f-end').value   || null,
    effort:     (parseFloat(el('f-effort').value) || 50) / 100,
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
  panel.innerHTML = '<div class="timeline-toolbar"><div class="empty-state">Loading…</div></div>';

  const assignments = await api.get('/api/views/timeline');
  if (!assignments.length) {
    panel.innerHTML = `
      <div class="timeline-toolbar">
        <button class="btn btn-primary" id="tl-add">+ Add Assignment</button>
      </div>
      <div class="empty-state">No assignments with dates to display.</div>`;
    panel.querySelector('#tl-add').addEventListener('click', () => openModal(null));
    return;
  }

  const WEEK_W = 28;
  const STICKY_COLS = 4;

  // Parse dates without timezone shift
  const parseDate = s => { const [y,m,d] = s.split('-'); return new Date(+y, +m-1, +d); };

  // Compute week range
  // An end date before the start date is a typo: flag it and leave it out of the range.
  const hasInvalidEnd = a => !!a.end_date && a.end_date < a.start_date;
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

  // Pixel offset of a date from startMonday (day-accurate, not snapped to week)
  const datePx = s => {
    const d = parseDate(s);
    return ((d - startMonday) / 86400000) / 7 * WEEK_W;
  };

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
      const left  = datePx(a.start_date);
      const invalidEnd = hasInvalidEnd(a);
      const right = !a.end_date ? totalWeekW
        : datePx(invalidEnd ? a.start_date : a.end_date) + WEEK_W;
      const endLabel = a.end_date ? fmtDate(a.end_date) : 'Ongoing';
      const barW  = Math.max(right - left - 2, WEEK_W / 2);

      const pct = Math.round((a.effort ?? 0.5) * 100);
      const productLabel = a.product;
      const assignLabel = `${a.account} · ${productLabel} · ${pct}%`;
      const safeTitle = `${a.person}\n${a.account} · ${productLabel}\n${a.status} · ${pct}%\n${fmtDate(a.start_date)} – ${endLabel}${invalidEnd ? ' (check dates: ends before it starts)' : ''}${a.notes ? '\n' + a.notes : ''}`;

      // Mark first row of each person group for separator styling
      const sep = pi === 0 ? ' tl-person-start' : '';

      rowsHTML += `
        <div class="tl-cell sticky tl-col-0${sep}">${pi === 0 ? `<span class="chip chip-person" title="${person}">${person}</span><button class="tl-add-person-btn" data-person="${person}" title="Add assignment for ${person}">+</button><button class="tl-remove-person-btn" data-person="${person}" title="Remove ${person} and all their assignments">&times;</button>` : ''}</div>
        <div class="tl-cell sticky tl-col-1${sep}" title="${assignLabel}">${assignLabel}</div>
        <div class="tl-cell sticky tl-col-2${sep}">${fmtDate(a.start_date)}</div>
        <div class="tl-cell sticky tl-col-3${sep}${invalidEnd ? ' tl-invalid-date' : ''}"${invalidEnd ? ' title="Check dates: ends before it starts"' : ''}>${invalidEnd ? '⚠ ' : ''}${endLabel}</div>
        <div class="tl-weeks-span${sep}" style="width:${totalWeekW}px">
          ${todayLineHTML}
          <div class="tl-bar"
            style="left:${left.toFixed(1)}px;width:${barW.toFixed(1)}px;background:${a.colour?.bg||'#ccc'};color:${a.colour?.text||'#000'}"
            data-id="${a.id}" title="${safeTitle}">
            <span class="tl-bar-label">${pct}%</span>
          </div>
        </div>`;
    });
  });

  panel.innerHTML = `
    <div class="timeline-toolbar">
      <button class="btn btn-primary" id="tl-add">+ Add Assignment</button>
      ${showToday ? `<button class="btn btn-secondary" id="tl-jump-today">Jump to Today</button>` : ''}
      <span style="margin-left:auto;color:#5f6368;font-size:11px">${assignments.length} assignments · ${Object.keys(byPerson).length} people</span>
    </div>
    <div class="timeline-wrap">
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
      </div>
    </div>
    <div class="tl-tooltip" id="tl-tooltip"></div>`;

  // Toolbar
  panel.querySelector('#tl-add').addEventListener('click', () => openModal(null));
  if (showToday) {
    panel.querySelector('#tl-jump-today').addEventListener('click', () => scrollToToday());
  }

  // Per-person "+" buttons
  panel.querySelectorAll('.tl-add-person-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      e.stopPropagation();
      openModal(null, { person: btn.dataset.person });
    });
  });

  // Per-person remove buttons
  panel.querySelectorAll('.tl-remove-person-btn').forEach(btn => {
    btn.addEventListener('click', async e => {
      e.stopPropagation();
      const person = btn.dataset.person;
      const count = byPerson[person].length;
      if (!confirm(`Remove ${person} and delete ${count} assignment${count === 1 ? '' : 's'}? This cannot be undone.`)) return;
      await api.del(`/api/people/${encodeURIComponent(person)}`);
      await loadAll();
    });
  });

  // Tooltip
  const tooltip = el('tl-tooltip');
  panel.querySelectorAll('.tl-bar').forEach(bar => {
    bar.addEventListener('mouseenter', () => { tooltip.textContent = bar.title; tooltip.style.display = 'block'; });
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
// Groups the monthly utilisation matrix into month/quarter/year periods.
// Quarter/year cells are the average of whichever fetched months fall in
// that period (calendar quarters: Q1=Jan-Mar … Q4=Oct-Dec).
function aggregatePeriods(data, granularity) {
  if (granularity === 'month') {
    return {
      people: data.people,
      periods: data.months.map(m => ({ label: fmtMonth(m), months: [m] })),
      matrix: data.matrix,
    };
  }

  const order = [];
  const buckets = {}; // key -> { label, months: [] }
  data.months.forEach(m => {
    const [y, mo] = m.slice(0, 7).split('-').map(Number);
    let key, label;
    if (granularity === 'quarter') {
      const q = Math.floor((mo - 1) / 3) + 1;
      key = `${y}-Q${q}`;
      label = `Q${q} ${y}`;
    } else {
      key = `${y}`;
      label = `${y}`;
    }
    if (!buckets[key]) { buckets[key] = { label, months: [] }; order.push(key); }
    buckets[key].months.push(m);
  });

  const periods = order.map(key => buckets[key]);
  const matrix = {};
  data.people.forEach(person => {
    matrix[person] = periods.map(p => {
      const vals = p.months.map(m => data.matrix[person][data.months.indexOf(m)]);
      return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
    });
  });

  return { people: data.people, periods, matrix };
}

async function renderCapacity() {
  const panel = el('tab-capacity');
  const { start, months, granularity } = state.capacity;

  panel.innerHTML = buildCapControls(start, months, granularity) +
    '<div class="heatmap-wrap"><div class="empty-state">Loading…</div></div>';

  bindCapControls();

  const raw = await api.get(`/api/views/capacity?start=${start}&months=${months}`);
  const { people, periods, matrix } = aggregatePeriods(raw, granularity);

  const headerCols = ['<th class="person-col">Person</th>',
    ...periods.map(p => `<th>${p.label}</th>`)].join('');

  const peopleRows = people.map(person => {
    const vals = matrix[person];
    const cells = vals.map((v, i) => {
      const style = heatColour(v);
      const ovl = v > 100 ? ' overload' : '';
      const display = v ? `${v}%` : '';
      return `<td class="${ovl}" style="${style}" data-person="${encodeURIComponent(person)}" data-period="${i}">${display}</td>`;
    }).join('');
    return `<tr><td class="person-col"><span class="chip chip-person">${person}</span></td>${cells}</tr>`;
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

function buildCapControls(start, months, granularity) {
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
  </div>`;
}

function bindCapControls() {
  el('cap-start').addEventListener('change', e => { state.capacity.start = e.target.value; renderCapacity(); });
  el('cap-months').addEventListener('change', e => { state.capacity.months = +e.target.value; renderCapacity(); });
  el('cap-granularity').querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => { state.capacity.granularity = btn.dataset.g; renderCapacity(); });
  });
}

async function showCellDetail(person, period) {
  const periodStart = period.months[0];
  const periodEnd = period.months[period.months.length - 1].slice(0, 7) + '-31';

  const periodAssignments = state.assignments.filter(a =>
    a.person === person &&
    a.start_date && !(a.end_date && a.end_date < a.start_date) &&
    a.start_date <= periodEnd &&
    (!a.end_date || a.end_date >= periodStart)
  );

  el('cell-modal-title').textContent = `${person} — ${period.label}`;
  el('cell-modal-body').innerHTML = periodAssignments.length === 0
    ? '<p style="color:#5f6368">No assignments</p>'
    : periodAssignments.map(a => `
        <div style="padding:6px 0;border-bottom:1px solid #e0e0e0">
          ${a.account} · ${a.product} · ${Math.round((a.effort ?? 0.5) * 100)}%
          ${statusChip(a.status)}
          <span style="color:#5f6368;font-size:11px">${fmtDate(a.start_date)} – ${a.end_date ? fmtDate(a.end_date) : 'Ongoing'}</span>
        </div>`).join('');
  el('cell-modal-overlay').classList.remove('hidden');
}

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

loadAll();
