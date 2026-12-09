// Server-side itineraries (ADAPT-01): day split, visit times, travel and lunch, built from the
// ordered stops of a travel route. Travel times come from OSRM when it is configured and fall back
// to a straight-line estimate, so an itinerary is always available.
const attractions = require('../repositories/attractionRepository');
const { readPreferences } = require('./recommendationService');
const { buildMatrix } = require('./travelTimeMatrixService');
const scheduler = require('./itineraryScheduler');

const MAX_STOPS = 12;
const MAX_DAYS = 30;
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

async function forPlaces(places, preferences, options) {
  const travel = await travelFor(places, preferences.transport, options);
  return scheduler.build({
    ids: places.map((place) => String(place._id)),
    places: new Map(places.map((place) => [String(place._id), place])),
    travel,
    tripDays: Math.min(preferences.tripDays, MAX_DAYS),
    startDate: preferences.startDate ?? null,
    transport: preferences.transport,
    source: travel.source,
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
  return forPlaces(request.ids.map((id) => found.get(id)), request.preferences, options);
}

module.exports = { plan, forPlaces, travelFor, readRequest, ItineraryError, MAX_DAYS };
