// Pure helpers: no page access, so they can be tested with Node.

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
}

export function fmtDate(d) {
  return d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: '2-digit' }) : '';
}

export function fmtMonth(iso) {
  const [y, m] = iso.split('-');
  return new Date(+y, +m - 1, 1).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' });
}

// Local calendar date; toISOString() would give the UTC one.
export function isoDate(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

// Accepts the two shapes of API error: a sentence, or a list of field problems.
export function errorMessage(text) {
  try {
    const { detail } = JSON.parse(text);
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map(d => {
        const field = (d.loc || []).filter(x => x !== 'body').join(' ').replaceAll('_', ' ');
        const msg = d.msg.replace(/^Value error, /, '');
        return field ? `${field}: ${msg}` : msg;
      }).join('. ');
    }
  } catch { /* not JSON */ }
  return text || 'Something went wrong';
}

// An end date before the start date is a typo.
export function hasInvalidEnd(a) {
  return !!a.start_date && !!a.end_date && a.end_date < a.start_date;
}

export function filterAssignments(assignments, { text = '', status = '', hideFinished = false }, today) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  return assignments.filter(a => {
    if (status && a.status !== status) return false;
    if (hideFinished && a.end_date && a.end_date < today && !hasInvalidEnd(a)) return false;
    const haystack = `${a.person} ${a.account} ${a.product} ${a.notes || ''}`.toLowerCase();
    return words.every(w => haystack.includes(w));
  });
}

// Days from one local date to another; rounding absorbs clock changes.
export function daysBetween(from, to) {
  return Math.round((to - from) / 86400000);
}

// Left and right edges of a bar. The end date itself is included.
export function barEdges(startDay, endDay, dayWidth) {
  return { left: startDay * dayWidth, right: (endDay + 1) * dayWidth };
}

// Groups the monthly matrix into month, quarter or year periods. Each cell is
// the average of the fetched months in that period, ignoring months of leave.
export function aggregatePeriods(data, granularity) {
  const buckets = new Map();
  data.months.forEach((m, i) => {
    const [y, mo] = m.split('-').map(Number);
    const label = granularity === 'month' ? fmtMonth(m)
      : granularity === 'quarter' ? `Q${Math.ceil(mo / 3)} ${y}` : `${y}`;
    if (!buckets.has(label)) buckets.set(label, { label, months: [], indexes: [] });
    buckets.get(label).months.push(m);
    buckets.get(label).indexes.push(i);
  });
  const periods = [...buckets.values()];
  const matrix = {};
  data.people.forEach(person => {
    matrix[person] = periods.map(p => {
      const vals = p.indexes.map(i => data.matrix[person][i]).filter(v => v !== null);
      return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
    });
  });
  return { people: data.people, periods, matrix };
}
