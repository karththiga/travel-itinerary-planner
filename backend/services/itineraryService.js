// Server-side itineraries (ADAPT-01): day split, visit times, travel and lunch, built from the
// ordered stops of a travel route. Travel times come from OSRM when it is configured and fall back
// to a straight-line estimate, so an itinerary is always available.
//
// New plans (ROUTE-04) ask the intelligence service to assign stops to days and order them with
// Hybrid Genetic Search. Without the service, or when it fails, the route order is split evenly
// over the days as before. Either way the scheduler below times the visits.
const attractions = require('../repositories/attractionRepository');
const { readPreferences } = require('./recommendationService');
const { buildMatrix } = require('./travelTimeMatrixService');
const { clientFromEnv, IntelligenceUnavailableError } = require('./intelligenceClient');
const scheduler = require('./itineraryScheduler');

const MAX_STOPS = 12;
const MAX_DAYS = 30;
const OPTIMIZE_TIMEOUT_MS = 5000;
const objectId = /^[a-f0-9]{24}$/i;

class ItineraryError extends Error {}

function hasCoordinates(place) {
  return Number.isFinite(place.latitude) && Number.isFinite(place.longitude);
}

// { ids, minutes, source: 'road' | 'estimate' } for the places, in order.
async function travelFor(places, transport, { matrix = buildMatrix, env = process.env } = {}) {
  const ids = places.map((place) => String(place._id));
  const roadConfigured = transport === 'Walking' ? env.OSRM_FOOT_URL : env.OSRM_URL;
  if (roadConfigured && places.length > 1 && places.every(hasCoordinates)) {
    try {
      const road = await matrix(places, { transport });
      return { ids, minutes: road.durationsMinutes, source: 'road' };
    } catch {
      // OSRM unavailable: use the estimate below.
    }
  }
  const located = places.map((place) => (hasCoordinates(place) ? place : null));
  const estimate = scheduler.estimateMatrix(located.map((place) => place ?? { latitude: 0, longitude: 0 }), transport);
  return {
    ids,
    minutes: estimate.map((row, i) => row.map((value, j) => (i === j ? 0 : located[i] && located[j] ? value : null))),
    source: 'estimate',
  };
}

// HGS day assignment from the intelligence service, or null to keep the even split.
async function optimizeDays(places, travel, tripDays, client) {
  if (!client) return null;
  const ids = places.map((place) => String(place._id));
  try {
    const answer = await client.post('/route/plan', {
      tripDays,
      stops: places.map((place) => {
        const { open, close } = scheduler.hours(place);
        return { attractionId: String(place._id), duration: scheduler.visitMinutes(place), open, close };
      }),
      travel: { ids: travel.ids, minutes: travel.minutes },
      dayStart: scheduler.DAY_START,
      dayEnd: scheduler.DAY_END,
      lunchMinutes: scheduler.LUNCH.end - scheduler.LUNCH.start,
    });
    const days = answer?.days;
    const planned = Array.isArray(days) ? days.flat() : [];
    // Use the answer only if it plans every stop exactly once over the trip days.
    if (!Array.isArray(days) || days.length !== tripDays || !days.every(Array.isArray) ||
        planned.length !== ids.length || new Set(planned).size !== ids.length ||
        !planned.every((id) => ids.includes(id))) {
      return null;
    }
    return days;
  } catch (error) {
    if (error instanceof IntelligenceUnavailableError) return null;
    throw error;
  }
}

// optimize: plan days with HGS (new and newly saved trips). Trips saved before ROUTE-04 keep their
// stop order, so they are scheduled without it.
async function forPlaces(places, preferences, options = {}) {
  const {
    optimize = false,
    env = process.env,
    client = optimize ? clientFromEnv(env, globalThis.fetch, { timeoutMs: OPTIMIZE_TIMEOUT_MS }) : null,
  } = options;
  const travel = await travelFor(places, preferences.transport, options);
  const tripDays = Math.min(preferences.tripDays, MAX_DAYS);
  const dayIds = optimize ? await optimizeDays(places, travel, tripDays, client) : null;
  return scheduler.build({
    ids: places.map((place) => String(place._id)),
    places: new Map(places.map((place) => [String(place._id), place])),
    travel,
    tripDays,
    startDate: preferences.startDate ?? null,
    transport: preferences.transport,
    source: travel.source,
    dayIds,
    optimizer: dayIds ? 'hgs' : 'sequential',
  });
}

function readRequest(body) {
  const preferences = readPreferences(body?.preferences);
  const ids = body?.attractionIds;
  if (!preferences || preferences.tripDays > MAX_DAYS || !Array.isArray(ids) || ids.length < 1 ||
      ids.length > MAX_STOPS || new Set(ids).size !== ids.length ||
      !ids.every((id) => typeof id === 'string' && objectId.test(id))) {
    return null;
  }
  return { preferences, ids };
}

// POST /api/itineraries
async function plan(body, options) {
  const request = readRequest(body);
  if (!request) throw new ItineraryError('Choose between 1 and 12 attractions and valid trip preferences.');
  const found = new Map((await attractions.listByIds(request.ids)).map((place) => [String(place._id), place]));
  if (request.ids.some((id) => !found.has(id))) {
    throw new ItineraryError('An attraction is no longer available. Generate the trip again.');
  }
  return forPlaces(request.ids.map((id) => found.get(id)), request.preferences, { optimize: true, ...options });
}

module.exports = { plan, forPlaces, travelFor, readRequest, ItineraryError, MAX_DAYS };
