const attractions = require('../repositories/attractionRepository');
const { createOsrmClient, OsrmUnavailableError } = require('./osrmClient');

const MAX_API_STOPS = 100;
const TRANSPORTS = ['Car', 'Motorbike', 'Public Transport', 'Walking'];

// OSRM has no timetable data, so public transport uses road driving times as an estimate.
const profileFor = (transport) => (transport === 'Walking' ? 'foot' : 'car');

function clientFor(profile, env = process.env) {
  const baseUrl = profile === 'foot' ? env.OSRM_FOOT_URL : env.OSRM_URL;
  if (!baseUrl) {
    throw new OsrmUnavailableError(`No OSRM server is configured for the ${profile} profile.`);
  }
  return createOsrmClient({
    baseUrl,
    profile: 'driving', // osrm-routed serves whichever profile it was built with under any profile name.
    maxTableSize: Number(env.OSRM_MAX_TABLE_SIZE) || 100,
    timeoutMs: Number(env.OSRM_TIMEOUT_MS) || 15000,
  });
}

function readRequest(body) {
  const { attractionIds, transport = 'Car' } = body ?? {};
  if (!Array.isArray(attractionIds) || attractionIds.length < 1 || attractionIds.length > MAX_API_STOPS ||
      !attractionIds.every((id) => typeof id === 'string' && /^[a-f0-9]{24}$/i.test(id)) ||
      new Set(attractionIds).size !== attractionIds.length || !TRANSPORTS.includes(transport)) {
    return null;
  }
  return { attractionIds, transport };
}

const round = (value, places) => (value === null ? null : Number(value.toFixed(places)));

// Converts an OSRM table for the given places (in order) into the planner's matrix format.
async function buildMatrix(places, { transport = 'Car', client } = {}) {
  const profile = profileFor(transport);
  const osrm = client ?? clientFor(profile);
  const { durations, distances, snapDistances } = await osrm.table(places);

  const unreachable = [];
  durations.forEach((row, from) => row.forEach((seconds, to) => {
    if (seconds === null) unreachable.push([from, to]);
  }));
  return {
    attractionIds: places.map((place) => String(place._id)),
    transport,
    profile,
    estimate: transport === 'Public Transport' ? 'road-driving-time' : undefined,
    durationsMinutes: durations.map((row) => row.map((seconds) => round(seconds === null ? null : seconds / 60, 2))),
    distancesKm: distances.map((row) => row.map((metres) => round(metres === null ? null : metres / 1000, 3))),
    unreachable,
    snapDistancesMeters: snapDistances.map((metres) => round(metres, 1)),
  };
}

async function orderedAttractions(attractionIds) {
  const places = await attractions.listByIds(attractionIds);
  const byId = new Map(places.map((place) => [String(place._id), place]));
  const ordered = attractionIds.map((id) => byId.get(id));
  return ordered.some((place) => !place) ? null : ordered;
}

async function matrixForAttractions({ attractionIds, transport }) {
  const ordered = await orderedAttractions(attractionIds);
  return ordered && buildMatrix(ordered, { transport });
}

async function roadRouteForAttractions({ attractionIds, transport }) {
  const ordered = await orderedAttractions(attractionIds);
  if (!ordered) return null;
  const route = await clientFor(profileFor(transport)).route(ordered);
  return { route, estimate: transport === 'Public Transport' };
}

module.exports = {
  readRequest, buildMatrix, matrixForAttractions, roadRouteForAttractions, profileFor, MAX_API_STOPS,
};
