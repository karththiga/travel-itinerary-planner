// ROUTE-04: new itineraries take their day assignment from HGS in the intelligence service.
const test = require('node:test');
const assert = require('node:assert/strict');

const attractions = require('../repositories/attractionRepository');
const itineraries = require('../services/itineraryService');
const { IntelligenceUnavailableError } = require('../services/intelligenceClient');

const id = (n) => String(n).padStart(24, '0');
const place = (n, name, fields = {}) => ({
  _id: id(n), name, district: 'Galle', latitude: 6.03, longitude: 80.22,
  openingTime: '08:00', closingTime: '18:00', estimatedVisitDuration: 60, entryFee: 0, ...fields,
});
const FORT = place(1, 'Galle Fort');
const BEACH = place(2, 'Unawatuna Beach', { estimatedVisitDuration: 120 });
const TEMPLE = place(3, 'Rumassala Temple', { openingTime: '06:00', closingTime: '10:00' });
const CATALOG = [FORT, BEACH, TEMPLE];
const PREFS = { interests: ['History'], tripDays: 2, budget: 10000, groupType: 'Couple', transport: 'Car' };
const ids = CATALOG.map((entry) => entry._id);

function fakeClient(answer) {
  const calls = [];
  return {
    calls,
    post: async (path, body) => {
      calls.push({ path, body });
      if (answer instanceof Error) throw answer;
      return typeof answer === 'function' ? answer(body) : answer;
    },
  };
}

test('a new itinerary follows the HGS day assignment and order', async (t) => {
  t.mock.method(attractions, 'listByIds', async (wanted) => CATALOG.filter((entry) => wanted.includes(entry._id)));
  const client = fakeClient({ solver: 'hgs', days: [[TEMPLE._id, FORT._id], [BEACH._id]] });
  const plan = await itineraries.plan({ preferences: PREFS, attractionIds: ids }, { env: {}, client });

  assert.equal(plan.optimizer, 'hgs');
  assert.deepEqual(plan.days.map((day) => day.activities.map((a) => a.attractionId)),
    [[TEMPLE._id, FORT._id], [BEACH._id]]);
  assert.equal(client.calls[0].path, '/route/plan');
  const sent = client.calls[0].body;
  assert.equal(sent.tripDays, 2);
  assert.deepEqual(sent.stops.find((s) => s.attractionId === TEMPLE._id), {
    attractionId: TEMPLE._id, duration: 60, open: 6 * 60, close: 10 * 60,
  });
  assert.deepEqual(sent.travel.ids, ids);
  assert.equal(sent.lunchMinutes, 60);
  assert.equal(plan.days[0].activities[0].start, 8 * 60 + 30, 'the scheduler still times the visits');
});

test('the even split is used when HGS is unavailable or answers badly', async (t) => {
  t.mock.method(attractions, 'listByIds', async (wanted) => CATALOG.filter((entry) => wanted.includes(entry._id)));
  const even = [[FORT._id, BEACH._id], [TEMPLE._id]];
  const answers = [
    new IntelligenceUnavailableError('down'),
    { days: [[FORT._id], [BEACH._id]] }, // a stop is missing
    { days: [[FORT._id, FORT._id], [BEACH._id, TEMPLE._id]] }, // a stop twice
    { days: [[FORT._id, BEACH._id, TEMPLE._id]] }, // wrong number of days
    { days: [[FORT._id, BEACH._id], [id(99)]] }, // an unknown stop
  ];
  for (const answer of answers) {
    const plan = await itineraries.plan({ preferences: PREFS, attractionIds: ids }, { env: {}, client: fakeClient(answer) });
    assert.equal(plan.optimizer, 'sequential');
    assert.deepEqual(plan.days.map((day) => day.activities.map((a) => a.attractionId)), even);
  }
  const noService = await itineraries.plan({ preferences: PREFS, attractionIds: ids }, { env: {} });
  assert.equal(noService.optimizer, 'sequential', 'no INTELLIGENCE_URL means no HGS call');
});

test('unexpected errors are not hidden and older trips keep their order', async (t) => {
  t.mock.method(attractions, 'listByIds', async (wanted) => CATALOG.filter((entry) => wanted.includes(entry._id)));
  await assert.rejects(
    itineraries.plan({ preferences: PREFS, attractionIds: ids }, { env: {}, client: fakeClient(new TypeError('bug')) }),
    TypeError);
  const client = fakeClient({ days: [[TEMPLE._id], [FORT._id, BEACH._id]] });
  const legacy = await itineraries.forPlaces(CATALOG, PREFS, { env: {}, client });
  assert.equal(legacy.optimizer, 'sequential');
  assert.equal(client.calls.length, 0, 'forPlaces optimises only when asked');
});
