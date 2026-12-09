// Active trips (ADAPT-01): visit statuses, disruption checks, and minimum-perturbation repair.
//
// A check reads the current catalog and the forecast, detects disruptions, and asks the
// intelligence service for a CP-SAT repair of the days from today onwards. Without the service, or
// when CP-SAT finds no plan, a greedy repair runs instead. The repaired plan is stored as a proposal
// and replaces the itinerary only when the traveller accepts it. Every change bumps the itinerary
// version, and writes are conditional on the version that was read.
const { randomUUID } = require('node:crypto');
const auth = require('./authService');
const users = require('../repositories/userRepository');
const attractions = require('../repositories/attractionRepository');
const { readPreferences, interestsFor } = require('./recommendationService');
const { clientFromEnv } = require('./intelligenceClient');
const weatherService = require('./weatherService');
const disruptions = require('./disruptionService');
const scheduler = require('./itineraryScheduler');
const itineraries = require('./itineraryService');
const { snapshot } = require('./savedTripService');

const MAX_CANDIDATES = 15;
const REPAIR_TIMEOUT_MS = 8000;
const objectId = /^[a-f0-9]{24}$/i;
const isoDate = /^\d{4}-\d{2}-\d{2}$/;

const invalid = (message) => new auth.AuthError('INVALID_TRIP', message);

async function loadTrip(token, tripId) {
  const user = await auth.profile(token);
  if (!/^[a-f0-9]{64}$/.test(tripId ?? '')) throw invalid('Invalid saved trip.');
  const trip = await users.findTrip(user.id, tripId);
  if (!trip) throw new auth.AuthError('TRIP_NOT_FOUND', 'This saved trip no longer exists.');
  if (trip.itinerary) return { user, trip, version: trip.itinerary.version };
  // Trips saved before ADAPT-01: schedule them from their saved stops.
  const itinerary = await itineraries.forPlaces(trip.stops, trip.preferences);
  return { user, trip: { ...trip, itinerary }, version: null };
}

async function store(user, trip, version, fields) {
  if (!await users.updateTrip(user.id, trip.id, version, fields)) {
    throw new auth.AuthError('TRIP_CONFLICT', 'This trip changed on another device. Reload it and try again.');
  }
  return { ...trip, ...fields };
}

function bump(itinerary, changes = {}) {
  return { ...itinerary, ...changes, version: (itinerary.version ?? 1) + 1 };
}

// PATCH /me/trips/:id  { startDate }
async function setStartDate(token, tripId, body) {
  const { user, trip, version } = await loadTrip(token, tripId);
  const parsed = readPreferences({ ...trip.preferences, startDate: body?.startDate });
  if (!parsed?.startDate) throw invalid('Choose a start date from today to a year ahead.');
  const itinerary = bump(trip.itinerary, {
    startDate: parsed.startDate,
    days: trip.itinerary.days.map((day, index) => ({ ...day, date: scheduler.addDays(parsed.startDate, index) })),
  });
  return store(user, trip, version, {
    preferences: { ...trip.preferences, startDate: parsed.startDate }, itinerary, proposal: undefined,
  });
}

// PATCH /me/trips/:id/activities/:activityId  { status }
async function setStatus(token, tripId, activityId, body) {
  const status = body?.status;
  if (!scheduler.STATUSES.includes(status)) throw invalid('Choose planned, in-progress, completed or skipped.');
  const { user, trip, version } = await loadTrip(token, tripId);
  let found = false;
  const days = trip.itinerary.days.map((day) => ({
    ...day,
    activities: day.activities.map((activity) => {
      if (activity.id !== activityId) return activity;
      found = true;
      return { ...activity, status };
    }),
  }));
  if (!found) throw invalid('This visit is not part of the trip.');
  return store(user, trip, version, { itinerary: bump(trip.itinerary, { days }), proposal: undefined });
}

function readSimulation(body, env) {
  const simulate = body?.simulate;
  if (simulate === undefined) return null;
  if (env.TRIP_SIMULATION !== '1') throw invalid('Disruption simulation is turned off on this server.');
  const dates = simulate.rain ?? [];
  const closed = simulate.closed ?? [];
  const now = simulate.now === undefined ? null : new Date(simulate.now);
  if (!Array.isArray(dates) || dates.length > 60 || !dates.every((date) => isoDate.test(date)) ||
      !Array.isArray(closed) || closed.length > 60 || !closed.every((id) => objectId.test(id)) ||
      (now && Number.isNaN(now.getTime()))) {
    throw invalid('Simulate with rain dates (YYYY-MM-DD), closed attraction ids, and an ISO time.');
  }
  return { rain: dates, closed, now };
}

function relevance(place, interests) {
  return interestsFor(place, interests).length / Math.max(interests.length, 1);
}

// Attractions not yet in the trip, in the districts of the days being repaired, that match an
// interest and fit the budget left over.
function candidatesFor(catalog, trip, districts, remainingBudget, size) {
  const inTrip = new Set(trip.itinerary.days.flatMap((day) => day.activities.map((a) => a.attractionId)));
  return catalog
    .filter((place) => !inTrip.has(String(place._id)) && districts.has(place.district?.trim()) &&
      Number.isFinite(place.latitude) && Number.isFinite(place.longitude) &&
      (place.entryFee ?? 0) * size <= remainingBudget)
    .map((place) => ({ place, relevance: relevance(place, trip.preferences.interests) }))
    .filter((entry) => entry.relevance > 0)
    .sort((a, b) => b.relevance - a.relevance || (b.place.popularityScore ?? 0) - (a.place.popularityScore ?? 0))
    .slice(0, MAX_CANDIDATES);
}

function groupSize(preferences) {
  return preferences.groupSize ?? { Solo: 1, Couple: 2, Family: 4, Friends: 4 }[preferences.groupType] ?? 2;
}

// Builds the itinerary that results from a repair, keeping visits outside the repaired days, skipped
// visits, and the status and times of completed and in-progress visits.
function merge(itinerary, result, windowDays) {
  const original = new Map(itinerary.days.flatMap((day) => day.activities).map((activity) => [activity.id, activity]));
  let next = Number(scheduler.nextActivityId(itinerary).slice(4));
  const repaired = new Map(result.days.map((day) => [day.index, day.activities]));
  const days = itinerary.days.map((day) => {
    if (!windowDays.has(day.day)) return day;
    const skipped = day.activities.filter((activity) => activity.status === 'skipped');
    const visits = (repaired.get(day.day) ?? []).filter((visit) => !skipped.some((s) => s.id === visit.id))
      .map((visit) => {
        const before = visit.id ? original.get(visit.id) : null;
        if (before && before.status !== 'planned') return before;
        const fields = { start: visit.start, end: visit.end, travelMinutes: visit.travelMinutes ?? null };
        return before
          ? { ...before, ...fields }
          : { id: `act-${next++}`, attractionId: visit.attractionId, status: 'planned', replacement: true, ...fields };
      });
    return { ...day, activities: [...skipped, ...visits].sort((a, b) => a.start - b.start) };
  });
  return bump(itinerary, { days });
}

// The before/after list the app shows: kept, retimed, moved, dropped and added visits.
function describeChanges(before, after, names) {
  const location = new Map(after.days.flatMap((day) => day.activities.map((a) => [a.id, { day: day.day, a }])));
  const changes = [];
  for (const day of before.days) {
    for (const activity of day.activities) {
      if (activity.status !== 'planned') continue;
      const now = location.get(activity.id);
      const base = { activityId: activity.id, attractionId: activity.attractionId, name: names.get(activity.attractionId),
        fromDay: day.day, fromStart: activity.start };
      if (!now) changes.push({ ...base, type: 'dropped' });
      else if (now.day === day.day && now.a.start === activity.start) continue;
      else changes.push({ ...base, type: now.day === day.day ? 'retimed' : 'moved', toDay: now.day, toStart: now.a.start });
    }
  }
  const existing = new Set(before.days.flatMap((day) => day.activities.map((a) => a.id)));
  for (const day of after.days) {
    for (const activity of day.activities) {
      if (existing.has(activity.id)) continue;
      changes.push({ type: 'added', activityId: activity.id, attractionId: activity.attractionId,
        name: names.get(activity.attractionId), toDay: day.day, toStart: activity.start });
    }
  }
  return changes;
}

// POST /me/trips/:id/check  { simulate? }
async function check(token, tripId, body, {
  client = clientFromEnv(process.env, globalThis.fetch, { timeoutMs: REPAIR_TIMEOUT_MS }),
  weather = weatherService.forTrip, now = new Date(), env = process.env,
} = {}) {
  const simulate = readSimulation(body, env);
  const { user, trip, version } = await loadTrip(token, tripId);
  const { itinerary, preferences } = trip;
  if (!itinerary.startDate) throw invalid('Add a start date to follow this trip.');
  const at = simulate?.now ?? now;
  const today = disruptions.localTime(at);

  const ids = [...new Set(itinerary.days.flatMap((day) => day.activities.map((a) => a.attractionId)))];
  const catalog = await attractions.list();
  const byId = new Map(catalog.map((place) => [String(place._id), place]));
  const current = new Map(ids.filter((id) => byId.has(id)).map((id) => [id, byId.get(id)]));
  const forecast = await weather({ startDate: itinerary.startDate, tripDays: itinerary.days.length },
    [...current.values()].map((attraction) => ({ attraction })), { now: at }).catch(() => null);
  const found = disruptions.detect({ itinerary, places: current, weather: forecast, now: at, simulate });
  if (!found.length) {
    const stored = trip.proposal ? await store(user, trip, version, { proposal: undefined }) : trip;
    return { trip: stored, disruptions: [], proposal: null };
  }

  // Days from today onwards can change; today starts no earlier than now.
  const windowDays = itinerary.days.filter((day) => day.date >= today.date);
  const windows = windowDays.map((day) => ({
    index: day.day,
    date: day.date,
    earliest: day.date === today.date
      ? Math.min(Math.max(itinerary.dayStart, Math.ceil(today.minute / 5) * 5), itinerary.dayEnd)
      : itinerary.dayStart,
    end: itinerary.dayEnd,
    lunch: itinerary.lunch,
  }));
  const affected = new Set(found.map((entry) => entry.activityId));
  const closed = new Set(found.filter((entry) => entry.type === 'closed').map((entry) => entry.activityId));
  const windowSet = new Set(windowDays.map((day) => day.day));
  const allDays = itinerary.days.map((day) => day.day);
  const size = groupSize(preferences);
  const spent = itinerary.days.flatMap((day) => day.activities)
    .filter((a) => a.status !== 'skipped' && !affected.has(a.id))
    .reduce((sum, a) => sum + (current.get(a.attractionId)?.entryFee ?? 0) * size, 0);
  const remainingBudget = Math.max(preferences.budget - spent, 0);
  const districts = new Set(windowDays.flatMap((day) => day.activities)
    .map((a) => current.get(a.attractionId)?.district?.trim()).filter(Boolean));
  const candidates = candidatesFor(catalog, trip, districts, remainingBudget, size);

  const repairActivities = [];
  const forbidden = new Map();
  for (const day of windowDays) {
    for (const activity of day.activities) {
      if (activity.status === 'skipped') continue;
      const place = current.get(activity.attractionId);
      const fixed = activity.status !== 'planned';
      const blocked = closed.has(activity.id) ? allDays : disruptions.forbiddenDays(place, itinerary, forecast, simulate);
      forbidden.set(activity.id, blocked);
      const { open, close } = place ? scheduler.hours(place) : { open: 0, close: 24 * 60 };
      const end = activity.status === 'in-progress' && day.date === today.date ? Math.max(activity.end, today.minute) : activity.end;
      repairActivities.push({
        id: activity.id, attractionId: activity.attractionId, day: day.day, start: activity.start,
        duration: Math.max(end - activity.start, 1), open: fixed ? 0 : open, close: fixed ? 24 * 60 : close,
        fixed, affected: affected.has(activity.id), forbiddenDays: fixed ? [] : blocked,
      });
    }
  }
  const repairCandidates = candidates.map(({ place, relevance: score }) => {
    const { open, close } = scheduler.hours(place);
    const blocked = disruptions.forbiddenDays(place, itinerary, forecast, simulate);
    forbidden.set(String(place._id), blocked);
    return { attractionId: String(place._id), duration: scheduler.visitMinutes(place), relevance: score, open, close,
      fee: place.entryFee ?? 0, forbiddenDays: blocked };
  });
  const places = [...repairActivities.map((a) => a.attractionId), ...repairCandidates.map((c) => c.attractionId)]
    .filter((id, index, all) => all.indexOf(id) === index).map((id) => byId.get(id) ?? trip.stops.find((s) => s._id === id))
    .filter(Boolean);
  const travel = await itineraries.travelFor(places, preferences.transport);

  let result = null;
  if (client) {
    try {
      const answer = await client.post('/repair/plan', {
        days: windows, activities: repairActivities, candidates: repairCandidates,
        travel: { ids: travel.ids, minutes: travel.minutes }, budget: remainingBudget, groupSize: size,
      });
      if (answer.status === 'optimal' || answer.status === 'feasible') result = answer;
    } catch {
      // Intelligence service unavailable: greedy repair below.
    }
  }
  result ??= scheduler.greedyRepair({
    plan: windowDays.map((day) => ({ day: day.day, activities: day.activities })),
    places: new Map(places.map((place) => [String(place._id), place])),
    travel,
    windows,
    movable: new Set(repairActivities.filter((a) => !a.fixed).map((a) => a.id)),
    affected,
    forbidden,
    candidates: repairCandidates,
  });

  const repaired = merge(itinerary, result, windowSet);
  const names = new Map([...trip.stops.map((stop) => [stop._id, stop.name]), ...catalog.map((p) => [String(p._id), p.name])]);
  const proposal = {
    id: randomUUID(),
    baseVersion: itinerary.version,
    createdAt: at.toISOString(),
    solver: result.solver ?? 'cp-sat',
    status: result.status,
    disruptions: found,
    changes: describeChanges(itinerary, repaired, names),
    itinerary: repaired,
  };
  const stored = await store(user, trip, version, { itinerary, proposal });
  return { trip: stored, disruptions: found, proposal };
}

// POST /me/trips/:id/proposals/:proposalId/accept
async function accept(token, tripId, proposalId) {
  const { user, trip, version } = await loadTrip(token, tripId);
  const proposal = trip.proposal;
  if (!proposal || proposal.id !== proposalId) throw invalid('This change is no longer available. Check the trip again.');
  if (proposal.baseVersion !== trip.itinerary.version) {
    throw new auth.AuthError('TRIP_CONFLICT', 'The trip changed since this suggestion. Check the trip again.');
  }
  const known = new Set(trip.stops.map((stop) => stop._id));
  const added = [...new Set(proposal.itinerary.days.flatMap((day) => day.activities.map((a) => a.attractionId)))]
    .filter((id) => !known.has(id));
  const places = added.length ? await attractions.listByIds(added) : [];
  if (places.length !== added.length) throw invalid('A suggested attraction is no longer available. Check the trip again.');
  return store(user, trip, version, {
    itinerary: proposal.itinerary, proposal: undefined, stops: [...trip.stops, ...places.map(snapshot)],
  });
}

module.exports = { setStartDate, setStatus, check, accept, merge, describeChanges, candidatesFor };
