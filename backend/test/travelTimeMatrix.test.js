const assert = require('node:assert/strict');
const test = require('node:test');
const { createOsrmClient, OsrmUnavailableError } = require('../services/osrmClient');
const { buildMatrix, readRequest } = require('../services/travelTimeMatrixService');

const points = [
  { _id: 'a'.repeat(24), latitude: 6.9271, longitude: 79.8612 },
  { _id: 'b'.repeat(24), latitude: 7.2906, longitude: 80.6337 },
  { _id: 'c'.repeat(24), latitude: 7.957, longitude: 80.7603 },
  { _id: 'd'.repeat(24), latitude: 6.0329, longitude: 80.2168 },
  { _id: 'e'.repeat(24), latitude: 9.6745, longitude: 80.0293 },
];
// Directional "road" costs: seconds = 100 * from + to + 1 off the diagonal; pair 4→0 has no route.
const seconds = (from, to) => (from === to ? 0 : from === 4 && to === 0 ? null : 100 * from + to + 1);

// Imitates osrm-routed's table service, recording each request.
function fakeOsrm({ maxTableSize = Infinity } = {}) {
  const calls = [];
  async function fetchImpl(url) {
    const parsed = new URL(url);
    calls.push(parsed);
    const coordinates = decodeURIComponent(parsed.pathname.split('/').pop()).split(';')
      .map((pair) => pair.split(',').map(Number));
    const indexOf = ([longitude, latitude]) => points.findIndex((point) =>
      Math.abs(point.longitude - longitude) < 1e-6 && Math.abs(point.latitude - latitude) < 1e-6);
    const sources = parsed.searchParams.get('sources').split(';').map((i) => indexOf(coordinates[i]));
    const destinations = parsed.searchParams.get('destinations').split(';').map((i) => indexOf(coordinates[i]));
    if (coordinates.length > maxTableSize) {
      return { ok: false, status: 400, json: async () => ({ code: 'TooBig' }) };
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({
        code: 'Ok',
        sources: sources.map((index) => ({ distance: index * 10 })),
        durations: sources.map((from) => destinations.map((to) => seconds(from, to))),
        distances: sources.map((from) => destinations.map((to) => {
          const value = seconds(from, to);
          return value === null ? null : value * 20;
        })),
      }),
    };
  }
  return { calls, fetchImpl };
}

const expectedSeconds = points.map((_, from) => points.map((__, to) => seconds(from, to)));

test('requests longitude,latitude pairs with duration and distance annotations', async () => {
  const osrm = fakeOsrm();
  const client = createOsrmClient({ baseUrl: 'http://osrm.test/', fetchImpl: osrm.fetchImpl });
  const result = await client.table(points.slice(0, 2));
  assert.equal(osrm.calls.length, 1);
  assert.equal(osrm.calls[0].pathname, '/table/v1/driving/79.861200,6.927100;80.633700,7.290600');
  assert.equal(osrm.calls[0].search, '?sources=0;1&destinations=0;1&annotations=duration,distance');
  assert.deepEqual(result.durations, [[0, 2], [101, 0]]);
});

test('assembles blocks into the same matrix as a single request', async () => {
  const whole = await createOsrmClient({ baseUrl: 'http://osrm.test', fetchImpl: fakeOsrm().fetchImpl }).table(points);
  const osrm = fakeOsrm({ maxTableSize: 4 });
  const blocked = await createOsrmClient({ baseUrl: 'http://osrm.test', maxTableSize: 4, fetchImpl: osrm.fetchImpl })
    .table(points);
  assert.equal(osrm.calls.length, 8); // 3 × 3 blocks, minus the lone [4]×[4] diagonal
  assert.deepEqual(blocked, whole);
  assert.deepEqual(blocked.durations, expectedSeconds);
  assert.deepEqual(blocked.snapDistances, [0, 10, 20, 30, 40]);
});

test('skips the single-coordinate request when the last block holds one stop', async () => {
  const osrm = fakeOsrm({ maxTableSize: 2 });
  const result = await createOsrmClient({ baseUrl: 'http://osrm.test', maxTableSize: 2, fetchImpl: osrm.fetchImpl })
    .table(points.slice(0, 3));
  assert.equal(osrm.calls.length, 6); // Each ordered pair of distinct stops gets a request.
  assert.ok(osrm.calls.every((call) => call.pathname.split('/').pop().includes(';')));
  assert.deepEqual(result.durations, expectedSeconds.slice(0, 3).map((row) => row.slice(0, 3)));
  assert.deepEqual(result.snapDistances, [0, 10, 20]);
});

test('converts to minutes and kilometres and lists unroutable pairs', async () => {
  const client = createOsrmClient({ baseUrl: 'http://osrm.test', fetchImpl: fakeOsrm().fetchImpl });
  const matrix = await buildMatrix(points, { transport: 'Car', client });
  assert.equal(matrix.profile, 'car');
  assert.deepEqual(matrix.attractionIds, points.map((point) => point._id));
  assert.equal(matrix.durationsMinutes[1][0], 1.68); // 101 s
  assert.equal(matrix.distancesKm[1][0], 2.02); // 2020 m
  assert.equal(matrix.durationsMinutes[0][0], 0);
  assert.equal(matrix.durationsMinutes[4][0], null);
  assert.deepEqual(matrix.unreachable, [[4, 0]]);
  assert.equal(matrix.estimate, undefined);
});

test('uses the foot profile for walking and labels public transport as a road estimate', async () => {
  const client = createOsrmClient({ baseUrl: 'http://osrm.test', fetchImpl: fakeOsrm().fetchImpl });
  assert.equal((await buildMatrix(points, { transport: 'Walking', client })).profile, 'foot');
  const transit = await buildMatrix(points, { transport: 'Public Transport', client });
  assert.equal(transit.profile, 'car');
  assert.equal(transit.estimate, 'road-driving-time');
});

test('reports OSRM errors and network failures as unavailable', async () => {
  const failing = createOsrmClient({
    baseUrl: 'http://osrm.test',
    fetchImpl: async () => ({ ok: false, status: 400, json: async () => ({ code: 'NoTable' }) }),
  });
  await assert.rejects(failing.table(points), (error) =>
    error instanceof OsrmUnavailableError && /NoTable/.test(error.message));
  const offline = createOsrmClient({
    baseUrl: 'http://osrm.test',
    fetchImpl: async () => { throw new TypeError('fetch failed'); },
  });
  await assert.rejects(offline.table(points), OsrmUnavailableError);
});

test('validates matrix requests', () => {
  const id = 'a'.repeat(24);
  assert.deepEqual(readRequest({ attractionIds: [id] }), { attractionIds: [id], transport: 'Car' });
  assert.equal(readRequest({ attractionIds: [] }), null);
  assert.equal(readRequest({ attractionIds: [id, id] }), null);
  assert.equal(readRequest({ attractionIds: ['bad'] }), null);
  assert.equal(readRequest({ attractionIds: [id], transport: 'Boat' }), null);
  assert.equal(readRequest({ attractionIds: Array.from({ length: 101 }, (_, i) => i.toString(16).padStart(24, '0')) }), null);
});

test('requests an ordered OSRM route and returns its geometry and totals', async () => {
  const coordinates = [[80.6337, 7.2906], [80.2, 7.3], [79.8612, 6.9271]];
  const client = createOsrmClient({
    baseUrl: 'http://osrm.test',
    fetchImpl: async (url) => {
      const request = new URL(url);
      assert.equal(request.pathname, '/route/v1/driving/80.633700,7.290600;79.861200,6.927100');
      assert.equal(request.searchParams.get('geometries'), 'geojson');
      assert.equal(request.searchParams.get('overview'), 'full');
      return {
        ok: true,
        json: async () => ({
          code: 'Ok',
          routes: [{ distance: 12345, duration: 1800, geometry: { type: 'LineString', coordinates } }],
        }),
      };
    },
  });
  assert.deepEqual(await client.route([points[1], points[0]]), {
    coordinates, distanceKm: 12.345, durationMinutes: 30,
  });
});

test('distinguishes disconnected stops from an OSRM error', async () => {
  for (const code of ['NoRoute', 'NoSegment', 'TooBig']) {
    const client = createOsrmClient({
      baseUrl: 'http://osrm.test',
      fetchImpl: async () => ({ ok: false, json: async () => ({ code }) }),
    });
    const result = client.route(points.slice(0, 2));
    if (code === 'TooBig') await assert.rejects(result, OsrmUnavailableError);
    else assert.equal(await result, null);
  }
});
