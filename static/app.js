// ── State ──────────────────────────────────────────────────────────────────
const state = {
  assignments: [],
  capacityRows: [],
  activeTab: 'timeline',
  monthlyLoad: { start: '2026-02', months: 16, mode: 'count' },
  capacity: { start: '2026-06', months: 7, mode: 'count' },
  charts: {},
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
  const cls = { Definite: 'definite', Probable: 'probable', Possible: 'possible', Delayed: 'delayed' }[s] || 'other';
  return `<span class="chip chip-${cls}">${s}</span>`;
}

function roleChip(r) {
  const cls = { RSA: 'rsa', RSE: 'rse' }[r] || 'other';
  return `<span class="chip chip-${cls}">${r}</span>`;
}

function heatColour(val, max, mode) {
  if (!val || val === 0) return '';
  if (mode === 'count') {
    const intensity = Math.min(val / Math.max(max, 1), 1);
    const r = Math.round(255 - intensity * 80);
    const g = Math.round(255 - intensity * 130);
    const b = Math.round(255 - intensity * 160);
    return `background:rgb(${r},${g},${b})`;
  } else {
    const intensity = Math.min(val / Math.max(max, 1), 1);
    const r = Math.round(255 - intensity * 80);
    const g = Math.round(255 - intensity * 130);
    const b = Math.round(255 - intensity * 160);
    return `background:rgb(${r},${g},${b})`;
  }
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

function renderActiveTab() {
  const t = state.activeTab;
  if (t === 'timeline') renderTimeline();
  if (t === 'monthly-load') renderMonthlyLoad();
  if (t === 'capacity') renderCapacity();
}

// ── Load data ──────────────────────────────────────────────────────────────
async function loadAll() {
  [state.assignments, state.capacityRows] = await Promise.all([
    api.get('/api/assignments'),
    api.get('/api/capacity'),
  ]);
  renderActiveTab();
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
  el('f-sku').value     = a.sku        || '';
  el('f-status').value  = a.status     || 'Definite';
  el('f-start').value   = a.start_date || '';
  el('f-end').value     = a.end_date   || '';
  el('f-effort').value  = a.effort != null ? Math.round(a.effort * 100) : 50;
  el('f-notes').value   = a.notes      || '';
  el('f-sfdc').value    = a.sfdc_link  || '';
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
    product:    el('f-product').value.trim() || null,
    sku:        el('f-sku').value.trim(),
    status:     el('f-status').value,
    start_date: el('f-start').value || null,
    end_date:   el('f-end').value   || null,
    effort:     isNaN(pct) ? 0.5 : Math.round(pct) / 100,
    notes:      el('f-notes').value.trim() || null,
    sfdc_link:  el('f-sfdc').value.trim()  || null,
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
    product:    el('f-product').value.trim() || null,
    sku:        el('f-sku').value.trim(),
    status:     el('f-status').value,
    start_date: el('f-start').value || null,
    end_date:   el('f-end').value   || null,
    effort:     (parseFloat(el('f-effort').value) || 50) / 100,
    notes:      el('f-notes').value.trim() || null,
    sfdc_link:  el('f-sfdc').value.trim()  || null,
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
  const allDates = assignments.flatMap(a => [parseDate(a.start_date), parseDate(a.end_date)]);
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

  const gridStyle = `display:grid;grid-template-columns:120px 180px 80px 80px 1fr`;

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
      const right = datePx(a.end_date) + WEEK_W;
      const barW  = Math.max(right - left - 2, WEEK_W / 2);

      const pct = Math.round((a.effort ?? 0.5) * 100);
      const productLabel = a.product || a.role;
      const assignLabel = `${a.account} · ${productLabel} · ${pct}%`;
      const safeTitle = `${a.person}\n${a.account} · ${productLabel}\n${a.status} · ${pct}%\n${fmtDate(a.start_date)} – ${fmtDate(a.end_date)}${a.notes ? '\n' + a.notes : ''}`;

      // Mark first row of each person group for separator styling
      const sep = pi === 0 ? ' tl-person-start' : '';

      rowsHTML += `
        <div class="tl-cell sticky tl-col-0${sep}">${pi === 0 ? `<span class="chip chip-person">${person}</span><button class="tl-add-person-btn" data-person="${person}" title="Add assignment for ${person}">+</button>` : ''}</div>
        <div class="tl-cell sticky tl-col-1${sep}" title="${assignLabel}">${assignLabel}</div>
        <div class="tl-cell sticky tl-col-2${sep}">${fmtDate(a.start_date)}</div>
        <div class="tl-cell sticky tl-col-3${sep}">${fmtDate(a.end_date)}</div>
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
    const stickyWidth = 460; // 120+180+80+80
    const visibleWidth = scrollEl.clientWidth - stickyWidth;
    scrollEl.scrollLeft = Math.max(0, todayPx - visibleWidth / 2);
  }
  if (showToday) scrollToToday();
}

// ══════════════════════════════════════════════════════════════════════════
// MONTHLY LOAD TAB
// ══════════════════════════════════════════════════════════════════════════
async function renderMonthlyLoad() {
  const panel = el('tab-monthly-load');
  const { start, months, mode } = state.monthlyLoad;

  panel.innerHTML = buildLoadControls(start, months, mode) +
    '<div class="heatmap-wrap"><div class="empty-state">Loading…</div></div>';

  bindLoadControls();

  const data = await api.get(`/api/views/monthly-load?start=${start}&months=${months}&mode=${mode}`);

  const maxVal = Math.max(...data.totals, ...data.people.flatMap(p => data.matrix[p]));

  const headerCols = ['<th class="person-col">Person</th>',
    ...data.months.map(m => `<th>${fmtMonth(m)}</th>`)].join('');

  const peopleRows = data.people.map(person => {
    const vals = data.matrix[person];
    const cells = vals.map((v, i) => {
      const style = heatColour(v, maxVal, mode);
      const display = mode === 'fte' ? v.toFixed(1) : (v || '');
      return `<td style="${style}" data-person="${encodeURIComponent(person)}" data-month="${data.months[i]}">${display}</td>`;
    }).join('');
    return `<tr><td class="person-col"><span class="chip chip-person">${person}</span></td>${cells}</tr>`;
  }).join('');

  const totalCells = data.totals.map((v, i) => {
    const style = heatColour(v, maxVal, mode);
    const display = mode === 'fte' ? v.toFixed(1) : (v || '');
    return `<td style="${style}" data-person="__total__" data-month="${data.months[i]}">${display}</td>`;
  }).join('');

  panel.querySelector('.heatmap-wrap').innerHTML = `
    <table class="heatmap-table">
      <thead><tr>${headerCols}</tr></thead>
      <tbody>
        ${peopleRows}
        <tr class="total-row"><td class="person-col">Total team</td>${totalCells}</tr>
      </tbody>
    </table>`;

  // Click to drill down
  panel.querySelectorAll('.heatmap-table td[data-month]').forEach(td => {
    td.addEventListener('click', () => showCellDetail(
      decodeURIComponent(td.dataset.person), td.dataset.month, mode
    ));
  });
}

function buildLoadControls(start, months, mode) {
  return `<div class="heatmap-controls">
    <div class="control-group">
      <span class="control-label">From</span>
      <input type="month" id="ml-start" value="${start}">
    </div>
    <div class="control-group">
      <span class="control-label">Months</span>
      <input type="number" id="ml-months" value="${months}" min="1" max="36">
    </div>
    <div class="toggle-group">
      <button class="toggle-btn${mode==='count'?' active':''}" id="ml-count">Count</button>
      <button class="toggle-btn${mode==='fte'?' active':''}" id="ml-fte">FTE</button>
    </div>
  </div>`;
}

function bindLoadControls() {
  el('ml-start').addEventListener('change', e => { state.monthlyLoad.start = e.target.value; renderMonthlyLoad(); });
  el('ml-months').addEventListener('change', e => { state.monthlyLoad.months = +e.target.value; renderMonthlyLoad(); });
  el('ml-count').addEventListener('click', () => { state.monthlyLoad.mode = 'count'; renderMonthlyLoad(); });
  el('ml-fte').addEventListener('click', () => { state.monthlyLoad.mode = 'fte'; renderMonthlyLoad(); });
}

async function showCellDetail(person, month, mode) {
  const data = await api.get(`/api/views/monthly-load?start=${month}&months=1&mode=${mode}`);
  const isTotal = person === '__total__';
  const people = isTotal ? data.people : [person];

  const items = [];
  for (const p of people) {
    const val = data.matrix[p]?.[0];
    if (!val) continue;
    const monthAssignments = state.assignments.filter(a =>
      a.person === p &&
      a.start_date && a.end_date &&
      a.start_date <= month.slice(0, 7) + '-31' &&
      a.end_date   >= month
    );
    monthAssignments.forEach(a => items.push({ person: p, ...a }));
  }

  const title = isTotal ? `Total — ${fmtMonth(month)}` : `${person} — ${fmtMonth(month)}`;
  el('cell-modal-title').textContent = title;
  el('cell-modal-body').innerHTML = items.length === 0
    ? '<p style="color:#5f6368">No assignments</p>'
    : items.map(a => `
        <div style="padding:6px 0;border-bottom:1px solid #e0e0e0">
          ${isTotal ? `<strong>${a.person}</strong> · ` : ''}${a.account} · ${a.sku}
          ${statusChip(a.status)}
          <span style="color:#5f6368;font-size:11px">${fmtDate(a.start_date)} – ${fmtDate(a.end_date)}</span>
        </div>`).join('');
  el('cell-modal-overlay').classList.remove('hidden');
}

// ══════════════════════════════════════════════════════════════════════════
// CAPACITY TAB
// ══════════════════════════════════════════════════════════════════════════
async function renderCapacity() {
  const panel = el('tab-capacity');
  const { start, months, mode } = state.capacity;

  panel.innerHTML = buildCapControls(start, months, mode) +
    '<div class="capacity-wrap"><div class="empty-state">Loading…</div></div>';

  bindCapControls();

  const data = await api.get(`/api/views/capacity?start=${start}&months=${months}&mode=${mode}`);
  const monthLabels = Object.values(data)[0].map(m => fmtMonth(m.month));

  const wrap = panel.querySelector('.capacity-wrap');
  wrap.innerHTML = '<div class="capacity-blocks"></div>';
  const blocksEl = wrap.querySelector('.capacity-blocks');

  for (const r of ['RSA', 'RSE']) {
    const rdata = data[r];
    const blockEl = document.createElement('div');
    blockEl.className = 'capacity-block';

    // Table
    const statuses = ['Definite', 'Probable', 'Possible', 'Delayed'];
    const statusColours = {
      Definite: 'rgba(0,202,142,0.7)',
      Probable: 'rgba(96,222,169,0.7)',
      Possible: 'rgba(241,253,205,0.9)',
      Delayed:  'rgba(255,233,241,0.9)',
    };

    const headerCols = ['<th class="row-label"></th>',
      ...monthLabels.map(l => `<th>${l}</th>`)].join('');

    const statusRows = statuses.map(s => {
      const cells = rdata.map(m => {
        const v = m.counts[s];
        return `<td>${mode === 'fte' ? v.toFixed(1) : v}</td>`;
      }).join('');
      return `<tr><td class="row-label">${statusChip(s)}</td>${cells}</tr>`;
    }).join('');

    const totalRow = rdata.map(m => {
      const ovl = m.overload ? ' overload' : '';
      const v = m.total_active;
      return `<td class="${ovl}">${mode === 'fte' ? v.toFixed(1) : v}</td>`;
    }).join('');

    const capRow = rdata.map(m => {
      const v = m.max_capacity != null ? m.max_capacity : '';
      const month = m.month;
      return `<td class="editable-cap" contenteditable="true"
        data-role="${r}" data-month="${month}">${v}</td>`;
    }).join('');

    const util70Row = rdata.map(m => {
      const v = m.utilisation_70;
      return `<td>${v != null ? v.toFixed(1) : ''}</td>`;
    }).join('');

    blockEl.innerHTML = `
      <h3>${r} Team</h3>
      <div class="capacity-chart-wrap"><canvas id="cap-chart-${r}"></canvas></div>
      <div style="overflow:auto">
        <table class="capacity-table">
          <thead><tr>${headerCols}</tr></thead>
          <tbody>
            ${statusRows}
            <tr class="sep-row total-row">
              <td class="row-label">Total active</td>${totalRow}
            </tr>
            <tr class="sep-row">
              <td class="row-label">Team Max Capacity</td>${capRow}
            </tr>
            <tr>
              <td class="row-label">70% Utilisation</td>${util70Row}
            </tr>
          </tbody>
        </table>
      </div>`;

    blocksEl.appendChild(blockEl);

    // Chart
    if (state.charts[r]) { state.charts[r].destroy(); }
    const ctx = blockEl.querySelector(`#cap-chart-${r}`).getContext('2d');
    state.charts[r] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: monthLabels,
        datasets: [
          ...statuses.map(s => ({
            label: s,
            data: rdata.map(m => mode === 'fte' ? m.counts[s] : m.counts[s]),
            backgroundColor: statusColours[s],
            stack: 'stack',
          })),
          {
            label: 'Capacity',
            data: rdata.map(m => m.max_capacity),
            type: 'line',
            borderColor: '#d93025',
            backgroundColor: 'transparent',
            borderWidth: 2,
            pointRadius: 3,
            tension: 0,
            stack: undefined,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { stacked: true, ticks: { font: { size: 10 } } },
          y: { stacked: true, beginAtZero: true, ticks: { font: { size: 10 } } },
        },
      },
    });

    // Editable capacity cells
    blockEl.querySelectorAll('.editable-cap').forEach(td => {
      td.addEventListener('blur', async () => {
        const val = parseFloat(td.textContent.trim());
        if (isNaN(val)) return;
        await api.put('/api/capacity', {
          role: td.dataset.role,
          month: td.dataset.month,
          max_capacity: val,
        });
        state.capacityRows = await api.get('/api/capacity');
        renderCapacity();
      });
      td.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); td.blur(); } });
    });
  }
}

function buildCapControls(start, months, mode) {
  return `<div class="capacity-controls">
    <div class="control-group">
      <span class="control-label">From</span>
      <input type="month" id="cap-start" value="${start}">
    </div>
    <div class="control-group">
      <span class="control-label">Months</span>
      <input type="number" id="cap-months" value="${months}" min="1" max="24">
    </div>
    <div class="toggle-group">
      <button class="toggle-btn${mode==='count'?' active':''}" id="cap-count">Count</button>
      <button class="toggle-btn${mode==='fte'?' active':''}" id="cap-fte">FTE</button>
    </div>
  </div>`;
}

function bindCapControls() {
  el('cap-start').addEventListener('change', e => { state.capacity.start = e.target.value; renderCapacity(); });
  el('cap-months').addEventListener('change', e => { state.capacity.months = +e.target.value; renderCapacity(); });
  el('cap-count').addEventListener('click', () => { state.capacity.mode = 'count'; renderCapacity(); });
  el('cap-fte').addEventListener('click', () => { state.capacity.mode = 'fte'; renderCapacity(); });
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
