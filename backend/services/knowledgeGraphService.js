// Builds and queries the tourism knowledge graph held by the intelligence service (DATA-03).
// Express owns the catalog: it reads active attractions through the repository and sends them to
// the service, which keeps the graph. Queries return null when the service is unavailable, so
// callers keep their existing behavior.
const fs = require('node:fs/promises');
const path = require('node:path');
const attractions = require('../repositories/attractionRepository');
const { interestsFor } = require('./recommendationService');
const { clientFromEnv, IntelligenceUnavailableError } = require('./intelligenceClient');

const TRAVEL_TIMES_FILE = path.join(__dirname, '..', 'data', 'travel-times', 'car.json');

// Catalog records as the graph builder expects them. Interests fall back to the category match
// that recommendations use, so older records without imported interests still join the graph.
function toGraphRecord(attraction) {
  const interests = attraction.interests?.length ? attraction.interests : interestsFor(attraction);
  const record = {
    id: String(attraction._id),
    name: attraction.name,
    district: attraction.district,
    province: attraction.province,
    category: attraction.category,
    description: attraction.description,
    entryFee: attraction.entryFee,
    freeAdmission: attraction.freeAdmission,
    interests,
    environment: attraction.environment,
    bestMonths: attraction.bestMonths,
    latitude: attraction.latitude,
    longitude: attraction.longitude,
    avgRating: attraction.avgRating,
    popularityScore: attraction.popularityScore,
    estimatedVisitDuration: attraction.estimatedVisitDuration,
    openingTime: attraction.openingTime,
    closingTime: attraction.closingTime,
    catalogSource: attraction.catalogSource,
    catalogId: attraction.catalogId,
    sampleFields: attraction.sampleFields,
  };
  return Object.fromEntries(Object.entries(record).filter(([, value]) => value !== undefined && value !== null));
}

// The road matrix from `npm run travel-times:export`, limited to the given ids, when it exists.
async function readTravelTimes(ids, file = TRAVEL_TIMES_FILE) {
  const document = JSON.parse(await fs.readFile(file, 'utf8').catch(() => 'null'));
  if (!document?.attractionIds || !document.durationsMinutes) return undefined;
  const wanted = new Set(ids);
  const keep = document.attractionIds.flatMap((id, index) => (wanted.has(id) ? [index] : []));
  if (keep.length < 2) return undefined;
  return {
    attractionIds: keep.map((index) => document.attractionIds[index]),
    durationsMinutes: keep.map((row) => keep.map((column) => document.durationsMinutes[row][column])),
  };
}

// Building also embeds every attraction with SBERT, so it gets a longer timeout than requests.
async function build({ client = clientFromEnv(process.env, globalThis.fetch, { timeoutMs: 300000 }),
  travelTimesFile = TRAVEL_TIMES_FILE } = {}) {
  if (!client) throw new IntelligenceUnavailableError('INTELLIGENCE_URL is not configured.');
  const records = (await attractions.listForKnowledgeGraph()).map(toGraphRecord);
  const travel = await readTravelTimes(records.map((record) => record.id), travelTimesFile);
  const stats = await client.post('/kg/build', { attractions: records, ...(travel && { travel }) });
  return { ...stats, attractions: records.length, roadTimes: Boolean(travel) };
}

// { [attractionId]: context } for the ids the graph knows, or null if the service cannot answer.
async function contextFor(attractionIds, { month, client = clientFromEnv() } = {}) {
  if (!client || !attractionIds.length) return null;
  try {
    const body = await client.post('/kg/context', { attractionIds, ...(month && { month }) });
    return body.attractions ?? null;
  } catch (error) {
    if (error instanceof IntelligenceUnavailableError) return null;
    throw error;
  }
}

module.exports = { build, contextFor, toGraphRecord, readTravelTimes };
