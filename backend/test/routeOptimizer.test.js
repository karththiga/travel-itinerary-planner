const assert = require('node:assert/strict');
const test = require('node:test');
const { optimizeVisitOrder } = require('../services/routeOptimizer');

test('uses directional travel times and finds the best open route', () => {
  const times = [
    [0, 20, 30],
    [20, 0, 60],
    [30, 25, 0],
  ];
  assert.deepEqual(optimizeVisitOrder(times, 0), { order: [0, 2, 1], totalMinutes: 55 });
  assert.deepEqual(optimizeVisitOrder(times, 2), { order: [2, 1, 0], totalMinutes: 45 });
});

test('supports a single stop, fractional times and tied routes', () => {
  assert.deepEqual(optimizeVisitOrder([[0]]), { order: [0], totalMinutes: 0 });
  const tied = [[0, 0.5, 0.5], [0.5, 0, 0.5], [0.5, 0.5, 0]];
  const result = optimizeVisitOrder(tied, 1);
  assert.equal(result.order[0], 1);
  assert.deepEqual([...result.order].sort(), [0, 1, 2]);
  assert.equal(result.totalMinutes, 1);
  assert.deepEqual(optimizeVisitOrder(tied, 1), result);
});

test('matches an exhaustive search on directed matrices', () => {
  function cheapest(times, last, remaining) {
    if (remaining.length === 0) return 0;
    return Math.min(...remaining.map(next =>
      times[last][next] + cheapest(times, next, remaining.filter(stop => stop !== next))
    ));
  }

  const stops = [0, 1, 2, 3, 4, 5, 6];
  for (let seed = 1; seed <= 8; seed++) {
    const times = stops.map(from => stops.map(to =>
      from === to ? 0 : ((from + seed) * (to + 13) + from ** 2 * to) % 31
    ));
    for (const start of stops) {
      const { order, totalMinutes } = optimizeVisitOrder(times, start);
      assert.equal(order[0], start);
      assert.deepEqual([...order].sort(), stops);
      const sum = order.slice(1).reduce((cost, stop, leg) => cost + times[order[leg]][stop], 0);
      assert.equal(totalMinutes, sum);
      assert.equal(totalMinutes, cheapest(times, start, stops.filter(stop => stop !== start)));
    }
  }
});

test('handles the full 12-stop limit', () => {
  const stops = Array.from({ length: 12 }, (_, stop) => stop);
  const times = stops.map(from => stops.map(to => Math.abs(from - to)));
  assert.deepEqual(optimizeVisitOrder(times), { order: stops, totalMinutes: 11 });
});

test('rejects invalid matrices, start indices and overflowing totals', () => {
  for (const times of [
    null, [], Array(13).fill([]), [[0, 1], [1]], [[1]],
    [[0, -1], [1, 0]], [[0, Infinity], [1, 0]], [[0, '1'], [1, 0]], Array(1),
  ]) {
    assert.throws(() => optimizeVisitOrder(times));
  }
  for (const start of [-1, 1, 0.5, '0']) {
    assert.throws(() => optimizeVisitOrder([[0]], start), RangeError);
  }
  const huge = Number.MAX_VALUE;
  assert.throws(() => optimizeVisitOrder([[0, huge, huge], [huge, 0, huge], [huge, huge, 0]]), RangeError);
});
