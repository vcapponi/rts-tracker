import assert from 'node:assert/strict';
import test from 'node:test';
import { aggregatePeriods, barEdges, daysBetween, errorMessage, esc, filterAssignments, isoDate } from '../../static/lib.js';

test('esc makes text harmless', () => {
  assert.ok(!/[<>"']/.test(esc(`<img src="x" onerror='y'>`)));
  assert.equal(esc(null), '');
});

test('bars end on the end date', () => {
  assert.deepEqual(barEdges(0, 6, 4), { left: 0, right: 28 }); // Monday to Sunday = one week
  assert.deepEqual(barEdges(3, 3, 4), { left: 12, right: 16 });
});

test('dates ignore time zones and clock changes', () => {
  assert.equal(isoDate(new Date(2026, 0, 1, 0, 30)), '2026-01-01');
  assert.equal(daysBetween(new Date(2026, 2, 1), new Date(2026, 3, 1)), 31);
});

test('filters', () => {
  const base = { person: 'Ann', account: 'Acme', product: 'Vault', status: 'Confirmed', start_date: '2026-01-01' };
  const rows = [
    { ...base, id: 1, end_date: '2026-02-01' },
    { ...base, id: 2, end_date: null, status: 'Possible' },
    { ...base, id: 3, end_date: '2025-01-01' }, // wrong dates stay visible
  ];
  const ids = f => filterAssignments(rows, f, '2026-06-01').map(a => a.id);
  assert.deepEqual(ids({}), [1, 2, 3]);
  assert.deepEqual(ids({ hideFinished: true }), [2, 3]);
  assert.deepEqual(ids({ status: 'Possible' }), [2]);
  assert.deepEqual(ids({ text: 'vault ann' }), [1, 2, 3]);
  assert.deepEqual(ids({ text: 'zzz' }), []);
});

test('quarters average their months and skip leave', () => {
  const data = { people: ['A'], months: ['2026-01-01', '2026-02-01', '2026-04-01'], matrix: { A: [50, null, null] } };
  const { periods, matrix } = aggregatePeriods(data, 'quarter');
  assert.deepEqual(periods.map(p => p.label), ['Q1 2026', 'Q2 2026']);
  assert.deepEqual(matrix.A, [50, null]);
});

test('errors read as sentences', () => {
  assert.equal(errorMessage('{"detail":"Nope"}'), 'Nope');
  assert.equal(errorMessage('{"detail":[{"loc":["body"],"msg":"Value error, Bad order"}]}'), 'Bad order');
  assert.equal(errorMessage('{"detail":[{"loc":["body","start_date"],"msg":"bad"}]}'), 'start date: bad');
});
