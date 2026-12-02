const MAX_STOPS = 12;

/**
 * Finds the cheapest open route from startIndex, visiting each stop once.
 * Rows are origins and columns are destinations, with costs in minutes.
 */
function optimizeVisitOrder(travelTimesMinutes, startIndex = 0) {
  if (!Array.isArray(travelTimesMinutes) ||
      travelTimesMinutes.length < 1 || travelTimesMinutes.length > MAX_STOPS) {
    throw new RangeError('Provide a travel-time matrix for 1 to 12 stops.');
  }
  const stopCount = travelTimesMinutes.length;
  if (!Number.isInteger(startIndex) || startIndex < 0 || startIndex >= stopCount) {
    throw new RangeError('Start index must identify a stop in the matrix.');
  }

  for (const [origin, row] of travelTimesMinutes.entries()) {
    if (!Array.isArray(row) || row.length !== stopCount) {
      throw new TypeError('The travel-time matrix must be square.');
    }
    for (const [destination, minutes] of row.entries()) {
      if (!Number.isFinite(minutes) || minutes < 0 || (origin === destination && minutes !== 0)) {
        throw new TypeError('Travel times must be finite and nonnegative, with zeros on the diagonal.');
      }
    }
  }

  const startMask = 1 << startIndex;
  const allVisited = (1 << stopCount) - 1;
  // Each state stores the cheapest cost for a visited set and ending stop.
  const costs = new Float64Array((allVisited + 1) * stopCount).fill(Infinity);
  const predecessors = new Int8Array(costs.length).fill(-1);
  costs[startMask * stopCount + startIndex] = 0;

  for (let visited = startMask; visited < allVisited; visited++) {
    for (let last = 0; last < stopCount; last++) {
      const cost = costs[visited * stopCount + last];
      if (cost === Infinity) continue;

      for (let next = 0; next < stopCount; next++) {
        const nextBit = 1 << next;
        if (visited & nextBit) continue;

        const state = (visited | nextBit) * stopCount + next;
        const candidate = cost + travelTimesMinutes[last][next];
        if (candidate < costs[state]) {
          costs[state] = candidate;
          predecessors[state] = last;
        }
      }
    }
  }

  let last = -1;
  let totalMinutes = Infinity;
  for (let stop = 0; stop < stopCount; stop++) {
    const cost = costs[allVisited * stopCount + stop];
    if (cost < totalMinutes) {
      totalMinutes = cost;
      last = stop;
    }
  }
  if (last === -1) throw new RangeError('The total travel time exceeds the numeric range.');

  const order = [];
  for (let visited = allVisited; last !== -1;) {
    order.push(last);
    const previous = predecessors[visited * stopCount + last];
    visited ^= 1 << last;
    last = previous;
  }
  return { order: order.reverse(), totalMinutes };
}

module.exports = { optimizeVisitOrder };
