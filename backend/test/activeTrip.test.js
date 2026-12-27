const test = require('node:test');
const assert = require('node:assert/strict');

const auth = require('../services/authService');
const users = require('../repositories/userRepository');
const attractions = require('../repositories/attractionRepository');
const scheduler = require('../services/itineraryScheduler');
const disruptions = require('../services/disruptionService');
const itineraries = require('../services/itineraryService');
const activeTrips = require('../services/activeTripService');
const savedTrips = require('../services/savedTripService');

const id = (n) => String(n).padStart(24, '0');
const GALLE = { latitude: 6.03, longitude: 80.22 };
const place = (n, name, category, environment, fields = {}) => ({
  _id: id(n), name, category, environment, district: 'Galle', ...GALLE,
  openingTime: '08:00', closingTime: '18:00', estimatedVisitDuration: 60, entryFee: 0, ...fields,
});
const FORT = place(1, 'Galle Fort', 'Fort', 'Outdoor');
const BEACH = place(2, 'Unawatuna Beach', 'Beach', 'Outdoor', { estimatedVisitDuration: 120, latitude: 6.01 });
const MUSEUM = place(3, 'Maritime Museum', 'Museum', 'Indoor', { estimatedVisitDuration: 90 });
const TEMPLE = place(4, 'Rumassala Temple', 'Temple', 'Both');
const GALLERY = place(5, 'Old Gallery', 'Museum', 'Indoor', { popularityScore: 10 });
const CATALOG = [FORT, BEACH, MUSEUM, TEMPLE, GALLERY];
const byId = new Map(CATALOG.map((entry) => [entry._id, entry]));
const flat = (travelMinutes) => ({ ids: CATALOG.map((entry) => entry._id),
  minutes: CATALOG.map((a) => CATALOG.map((b) => (a === b ? 0 : travelMinutes))) });

// Wednesday 2026-12-09 in Sri Lanka; NOW is 08:00 local time on the first trip day.
const START = '2026-12-09';
const NOW = new Date('2026-12-09T02:30:00Z');
const PREFS = { interests: ['History', 'Beach'], tripDays: 2, budget: 10000, groupType: 'Couple', transport: 'Car', startDate: START };

function itinerary() {
  return scheduler.build({ ids: [FORT._id, BEACH._id, TEMPLE._id], places: byId, travel: flat(20), tripDays: 2,
    startDate: START, source: 'estimate' });
}

test('the scheduler times visits with travel, opening hours and a free lunch hour', () => {
  const plan = itinerary();
  assert.deepEqual(plan.days.map((day) => day.date), ['2026-12-09', '2026-12-10']);
  assert.deepEqual(plan.days.map((day) => day.activities.map((a) => a.attractionId)), [[FORT._id, BEACH._id], [TEMPLE._id]]);
  const [fort, beach] = plan.days[0].activities;
  assert.deepEqual([fort.start, fort.end, fort.travelMinutes], [510, 570, null]);
  assert.deepEqual([beach.start, beach.end, beach.travelMinutes], [590, 710, 20]);
  const late = scheduler.scheduleDay([{ attractionId: MUSEUM._id }, { attractionId: BEACH._id }], byId,
    scheduler.travelLookup(flat(30)), { earliest: 11 * 60 + 30 });
  assert.equal(late[0].start, 13 * 60 + 30, 'a 90-minute visit at 11:30 would cross lunch');
  assert.equal(late[1].late, undefined);
  const closing = scheduler.scheduleDay([{ attractionId: BEACH._id }], byId, () => 0, { earliest: 16 * 60 + 30 });
  assert.equal(closing[0].late, true, 'ends after closing at 18:00');
  const opensLate = scheduler.scheduleDay([{ attractionId: id(9) }], new Map([[id(9), { openingTime: '10:00', closingTime: '23:59' }]]),
    () => 0);
  assert.equal(opensLate[0].start, 600);
  assert.deepEqual(scheduler.hours({ openingTime: '00:00', closingTime: '23:59' }), { open: 0, close: 1440 });
  assert.equal(scheduler.estimateMatrix([GALLE, { latitude: 6.12, longitude: 80.22 }], 'Car')[0][1], 20);
});

test('disruptions: rain on outdoor visits, closures, and visits whose time has passed', () => {
  const plan = itinerary();
  const weather = { Galle: [{ date: '2026-12-09', precipitationProbability: 40 }, { date: '2026-12-10', precipitationProbability: 90 }] };
  assert.deepEqual(disruptions.detect({ itinerary: plan, places: byId, weather, now: NOW }), [],
    'rain on day 2 falls on the temple, which has shelter; day 1 is dry and on time');
  const wet = { Galle: weather.Galle.map((day) => ({ ...day, precipitationProbability: 80 })) };
  const found = disruptions.detect({ itinerary: plan, places: byId, weather: wet, now: NOW });
  assert.deepEqual(found.map((entry) => [entry.type, entry.activityId]), [['rain', 'act-1'], ['rain', 'act-2']]);
  assert.match(found[0].message, /Rain likely \(80%\) at Galle Fort/);
  const later = new Date('2026-12-09T05:00:00Z'); // 10:30, after the fort's and the beach's starts
  assert.deepEqual(disruptions.detect({ itinerary: plan, places: byId, now: later }).map((e) => e.type), ['behind', 'behind']);
  const gone = new Map([...byId].filter(([key]) => key !== TEMPLE._id));
  assert.deepEqual(disruptions.detect({ itinerary: plan, places: gone, now: NOW }).map((e) => e.type), ['closed']);
  const done = structuredClone(plan);
  done.days[0].activities[0].status = 'completed';
  done.days[0].activities[1].status = 'in-progress';
  assert.deepEqual(disruptions.detect({ itinerary: done, places: byId, now: later }), [], 'completed visits never disrupt');
  assert.deepEqual(disruptions.forbiddenDays(BEACH, plan, wet), [1, 2]);
  assert.deepEqual(disruptions.forbiddenDays(MUSEUM, plan, wet), []);
  assert.deepEqual(disruptions.forbiddenDays(TEMPLE, plan, null, { closed: [TEMPLE._id] }), [1, 2]);
});

test('greedy repair moves a rained-out visit, else replaces it, else drops it', () => {
  const plan = itinerary();
  const windows = plan.days.map((day) => ({ index: day.day, earliest: 510, end: 1110, lunch: plan.lunch }));
  const movable = new Set(['act-1', 'act-2', 'act-3']);
  const moved = scheduler.greedyRepair({ plan: plan.days.map((d) => ({ day: d.day, activities: d.activities })), places: byId,
    travel: flat(20), windows, movable, affected: new Set(['act-2']), forbidden: new Map([['act-2', [1]]]), candidates: [] });
  assert.deepEqual(moved.days.map((day) => day.activities.map((a) => a.id)), [['act-1'], ['act-3', 'act-2']]);
  assert.equal(moved.days[1].activities[1].start, 570 + 20, 'after the temple and the drive');
  const replaced = scheduler.greedyRepair({ plan: plan.days.map((d) => ({ day: d.day, activities: d.activities })), places: byId,
    travel: flat(20), windows, movable, affected: new Set(['act-2']), forbidden: new Map([['act-2', [1, 2]]]),
    candidates: [{ attractionId: MUSEUM._id }] });
  assert.deepEqual(replaced.dropped, ['act-2']);
  assert.equal(replaced.days[0].activities.at(-1).attractionId, MUSEUM._id);
  assert.equal(replaced.days[0].activities.at(-1).replacement, true);
  const behind = scheduler.greedyRepair({ plan: plan.days.map((d) => ({ day: d.day, activities: d.activities })), places: byId,
    travel: flat(20), windows: [{ ...windows[0], earliest: 16 * 60 }, windows[1]], movable, affected: new Set(['act-1']),
    forbidden: new Map(), candidates: [] });
  assert.equal(behind.days[0].activities[0].start, 16 * 60, 'the day is re-timed from now');
  assert.deepEqual(behind.days[1].activities.map((a) => a.id), ['act-3', 'act-2'], 'what no longer fits moves on');
});

test('merge keeps completed visits and describes each change', () => {
  const plan = itinerary();
  plan.days[0].activities[0].status = 'completed';
  const result = { days: [
    { index: 1, activities: [{ id: 'act-1', attractionId: FORT._id, start: 999, end: 1000 },
      { id: null, attractionId: MUSEUM._id, start: 600, end: 690, travelMinutes: 20, replacement: true }] },
    { index: 2, activities: [{ id: 'act-3', attractionId: TEMPLE._id, start: 600, end: 660 }] },
  ] };
  const merged = activeTrips.merge(plan, result, new Set([1, 2]));
  assert.equal(merged.version, 2);
  assert.equal(merged.days[0].activities[0].start, 510, 'completed visits keep their recorded times');
  assert.equal(merged.days[0].activities[1].id, 'act-4');
  const names = new Map(CATALOG.map((entry) => [entry._id, entry.name]));
  const changes = activeTrips.describeChanges(plan, merged, names);
  assert.deepEqual(changes.map((c) => [c.type, c.name]),
    [['dropped', 'Unawatuna Beach'], ['retimed', 'Rumassala Temple'], ['added', 'Maritime Museum']]);
});

test('replacement candidates match an interest, are new to the trip, and fit the budget', () => {
  const trip = { preferences: PREFS, itinerary: itinerary() };
  const pricey = { ...GALLERY, _id: id(6), entryFee: 6000 };
  const chosen = activeTrips.candidatesFor([...CATALOG, pricey], trip, new Set(['Galle']), 10000, 2);
  assert.deepEqual(chosen.map((c) => c.place.name), ['Old Gallery', 'Maritime Museum'], 'more popular first');
});

function mockAccount(t, trip) {
  const state = { trip: structuredClone(trip), writes: [] };
  t.mock.method(auth, 'profile', async () => ({ id: 'user-1' }));
  t.mock.method(users, 'findTrip', async () => structuredClone(state.trip));
  t.mock.method(users, 'updateTrip', async (user, tripId, version, fields) => {
    if ((state.trip.itinerary?.version ?? null) !== version) return false;
    state.writes.push(fields);
    state.trip = { ...state.trip, ...fields };
    for (const [key, value] of Object.entries(fields)) if (value === undefined) delete state.trip[key];
    return true;
  });
  t.mock.method(attractions, 'list', async () => CATALOG);
  t.mock.method(attractions, 'listByIds', async (ids) => CATALOG.filter((entry) => ids.includes(entry._id)));
  return state;
}

const TRIP_ID = 'a'.repeat(64);
const savedTrip = () => ({ id: TRIP_ID, preferences: PREFS, stops: [FORT, BEACH, TEMPLE].map(savedTrips.snapshot), itinerary: itinerary() });
const rain = async () => ({ Galle: [{ date: '2026-12-09', precipitationProbability: 85 }, { date: '2026-12-10', precipitationProbability: 10 }] });

test('a check with CP-SAT stores a proposal that accepting applies', async (t) => {
  const state = mockAccount(t, savedTrip());
  let sent;
  const client = { post: async (route, body) => {
    sent = { route, body };
    return { solver: 'cp-sat', status: 'optimal', days: [
      { index: 1, activities: [{ id: null, attractionId: MUSEUM._id, start: 540, end: 630, travelMinutes: null, replacement: true }] },
      { index: 2, activities: [
        { id: 'act-1', attractionId: FORT._id, start: 510, end: 570, travelMinutes: null },
        { id: 'act-3', attractionId: TEMPLE._id, start: 590, end: 650, travelMinutes: 0 },
        { id: 'act-2', attractionId: BEACH._id, start: 670, end: 790, travelMinutes: 0 }] }],
      dropped: [] };
  } };
  const result = await activeTrips.check('token', TRIP_ID, {}, { client, weather: rain, now: NOW });
  assert.equal(sent.route, '/repair/plan');
  assert.deepEqual(result.disruptions.map((d) => d.type), ['rain', 'rain']);
  const fort = sent.body.activities.find((a) => a.id === 'act-1');
  assert.deepEqual([fort.affected, fort.forbiddenDays, fort.fixed], [true, [1], false]);
  assert.equal(sent.body.days[0].earliest, 510, 'today starts at 08:30, as now is 08:00');
  assert.deepEqual(sent.body.candidates.map((c) => c.attractionId), [GALLERY._id, MUSEUM._id]);
  assert.equal(result.proposal.solver, 'cp-sat');
  assert.deepEqual(result.proposal.changes.map((c) => c.type).sort(), ['added', 'moved', 'moved', 'retimed']);
  assert.equal(state.trip.itinerary.version, 1, 'the plan is unchanged until accepted');

  const accepted = await activeTrips.accept('token', TRIP_ID, result.proposal.id);
  assert.equal(accepted.itinerary.version, 2);
  assert.equal(accepted.proposal, undefined);
  assert.ok(accepted.stops.some((stop) => stop.name === 'Maritime Museum'), 'new places get a snapshot');
  await assert.rejects(activeTrips.accept('token', TRIP_ID, result.proposal.id), { code: 'INVALID_TRIP' });
});

test('without the intelligence service a check falls back to the greedy repair', async (t) => {
  mockAccount(t, savedTrip());
  const down = { post: async () => { throw new Error('offline'); } };
  const result = await activeTrips.check('token', TRIP_ID, {}, { client: down, weather: rain, now: NOW });
  assert.equal(result.proposal.solver, 'greedy');
  const day2 = result.proposal.itinerary.days[1].activities.map((a) => a.attractionId);
  assert.ok(day2.includes(FORT._id), 'the fort moves to the dry day');
});

test('a quiet check clears old proposals; statuses bump the version; conflicts are refused', async (t) => {
  const trip = { ...savedTrip(), proposal: { id: 'old', baseVersion: 1 } };
  const state = mockAccount(t, trip);
  const quiet = await activeTrips.check('token', TRIP_ID, {}, { client: null, weather: async () => null, now: NOW });
  assert.deepEqual(quiet.disruptions, []);
  assert.equal(state.trip.proposal, undefined);
  const done = await activeTrips.setStatus('token', TRIP_ID, 'act-1', { status: 'completed' });
  assert.equal(done.itinerary.version, 2);
  assert.equal(done.itinerary.days[0].activities[0].status, 'completed');
  await assert.rejects(activeTrips.setStatus('token', TRIP_ID, 'act-1', { status: 'done' }), { code: 'INVALID_TRIP' });
  await assert.rejects(activeTrips.setStatus('token', TRIP_ID, 'act-9', { status: 'skipped' }), { code: 'INVALID_TRIP' });
  t.mock.method(users, 'updateTrip', async () => false);
  await assert.rejects(activeTrips.setStatus('token', TRIP_ID, 'act-2', { status: 'skipped' }), { code: 'TRIP_CONFLICT' });
});

test('trips without a date or itinerary, and simulation switched off', async (t) => {
  // setStartDate checks the date against the real clock, so pin it to the test's NOW.
  t.mock.timers.enable({ apis: ['Date'], now: NOW });
  const undated = { ...savedTrip(), preferences: { ...PREFS, startDate: undefined } };
  delete undated.itinerary;
  const state = mockAccount(t, undated);
  await assert.rejects(activeTrips.check('token', TRIP_ID, {}, { client: null, now: NOW }), /Add a start date/);
  const dated = await activeTrips.setStartDate('token', TRIP_ID, { startDate: '2026-12-20' });
  assert.deepEqual(dated.itinerary.days.map((day) => day.date), ['2026-12-20', '2026-12-21']);
  assert.equal(state.writes.length, 1, 'the scheduled itinerary is stored with the date');
  await assert.rejects(activeTrips.check('token', TRIP_ID, { simulate: { rain: ['2026-12-20'] } }, { env: {} }),
    /simulation is turned off/);
  const simulated = await activeTrips.check('token', TRIP_ID, { simulate: { rain: ['2026-12-20'], now: '2026-12-20T02:00:00Z' } },
    { client: null, weather: async () => null, env: { TRIP_SIMULATION: '1' } });
  assert.deepEqual(simulated.disruptions.map((d) => d.type), ['rain', 'rain']);
});

test('itineraries use road times when OSRM answers and estimates otherwise', async (t) => {
  const road = await itineraries.travelFor([FORT, BEACH], 'Car', {
    env: { OSRM_URL: 'http://osrm' }, matrix: async () => ({ durationsMinutes: [[0, 7], [8, 0]] }) });
  assert.deepEqual(road, { ids: [FORT._id, BEACH._id], minutes: [[0, 7], [8, 0]], source: 'road' });
  const estimate = await itineraries.travelFor([FORT, BEACH], 'Car', {
    env: { OSRM_URL: 'http://osrm' }, matrix: async () => { throw new Error('down'); } });
  assert.equal(estimate.source, 'estimate');
  t.mock.method(attractions, 'listByIds', async (ids) => CATALOG.filter((entry) => ids.includes(entry._id)));
  // No start date: plan() accepts only dates from yesterday on, and START is fixed.
  const { startDate, ...undated } = PREFS;
  const plan = await itineraries.plan({ preferences: undated, attractionIds: [TEMPLE._id, FORT._id] }, { env: {} });
  assert.deepEqual(plan.days.map((day) => day.activities.length), [1, 1]);
  await assert.rejects(itineraries.plan({ preferences: undated, attractionIds: [] }), itineraries.ItineraryError);
  await assert.rejects(itineraries.plan({ preferences: undated, attractionIds: [id(77)] }), /no longer available/);
});
