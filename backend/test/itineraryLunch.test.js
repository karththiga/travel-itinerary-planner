const test = require('node:test');
const assert = require('node:assert/strict');

const scheduler = require('../services/itineraryScheduler');

// The 2026-12-11 demo trip: HGS put a museum closing at 17:00 last on a day whose second visit
// would overlap the fixed lunch break, so the scheduler pushed the museum to 17:34.
const places = new Map([
  ['falls', { openingTime: '00:00', closingTime: '23:59', estimatedVisitDuration: 60 }],
  ['park', { openingTime: '06:00', closingTime: '18:00', estimatedVisitDuration: 113 }],
  ['museum', { openingTime: '09:00', closingTime: '17:00', estimatedVisitDuration: 60 }],
  ['lighthouse', { openingTime: '06:00', closingTime: '18:30', estimatedVisitDuration: 45 }],
]);
const ids = [...places.keys()];
const minutes = {
  falls: { park: 93, museum: 174, lighthouse: 300 },
  park: { falls: 93, museum: 131, lighthouse: 280 },
  museum: { falls: 174, park: 131, lighthouse: 330 },
  lighthouse: { falls: 300, park: 280, museum: 330 },
};
const travel = { ids, minutes: ids.map((a) => ids.map((b) => (a === b ? 0 : minutes[a][b]))) };
const late = (itinerary) => itinerary.days.flatMap((day) => day.activities).filter((activity) => activity.late);

test('a visit the lunch break pushes past closing time is moved to where it fits', () => {
  const lookup = scheduler.travelLookup(travel);
  const hgsDays = [['lighthouse'], ['falls', 'park', 'museum']];
  const unsettled = scheduler.scheduleDay(hgsDays[1].map((attractionId) => ({ attractionId })), places, lookup);
  assert.equal(unsettled.at(-1).late, true, 'the HGS order alone leaves the museum late');

  const itinerary = scheduler.build({ ids, places, travel, tripDays: 2, dayIds: hgsDays, optimizer: 'hgs' });
  assert.deepEqual(late(itinerary), []);
  assert.deepEqual(itinerary.days.flatMap((day) => day.activities.map((a) => a.attractionId)).sort(), [...ids].sort());
});

test('a plan with no late visits keeps the optimiser order, and unfixable lateness is left in place', () => {
  const fine = [['museum', 'park'], ['falls', 'lighthouse']];
  assert.deepEqual(scheduler.settleLateVisits(fine, places, scheduler.travelLookup(travel)), fine);

  const long = new Map([['all-day', { openingTime: '09:00', closingTime: '12:00', estimatedVisitDuration: 600 }]]);
  const one = { ids: ['all-day'], minutes: [[0]] };
  const itinerary = scheduler.build({ ids: ['all-day'], places: long, travel: one, tripDays: 1, dayIds: [['all-day']] });
  assert.equal(late(itinerary).length, 1);
});
