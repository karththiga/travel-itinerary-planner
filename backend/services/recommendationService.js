const { randomInt } = require('node:crypto');
const attractions = require('../repositories/attractionRepository');
const { clientFromEnv, IntelligenceUnavailableError } = require('./intelligenceClient');
const weatherService = require('./weatherService');

const tags = {
  History: ['history', 'heritage', 'archaeology', 'museum', 'fort'],
  Nature: ['nature', 'forest', 'waterfall', 'garden', 'viewpoint', 'tea', 'farm'],
  Beach: ['beach', 'beaches', 'coast', 'coastal'],
  Wildlife: ['wildlife', 'safari', 'national park'],
  Culture: ['culture', 'cultural', 'heritage', 'museum', 'tea'],
  Adventure: ['adventure', 'hiking', 'trekking', 'rafting'],
  Food: ['food', 'culinary', 'dining', 'restaurant'],
  Religious: ['religious', 'religion', 'temple', 'pilgrimage'],
};

function categoriesOf(attraction) {
  return [...new Set((attraction.category ?? '').toLowerCase()
    .split(/[^a-z ]+/).map((tag) => tag.trim()).filter(Boolean))];
}

// Planner interests whose keywords appear in the attraction's category words.
function interestsFor(attraction, candidates = Object.keys(tags)) {
  const categories = categoriesOf(attraction);
  return candidates.filter((interest) => tags[interest].some((tag) => categories.includes(tag)));
}

function validIds(value, limit) {
  return Array.isArray(value) && value.length <= limit &&
    value.every((id) => typeof id === 'string' && /^[a-f0-9]{24}$/i.test(id));
}

// Party size when the planner sends none (CTX-01 adds an explicit group size).
const DEFAULT_GROUP_SIZE = { Solo: 1, Couple: 2, Family: 4, Friends: 4 };

// Optional trip start date (CTX-01): a real calendar date from yesterday to a year ahead.
function validStartDate(value, now = new Date()) {
  if (value === undefined) return true;
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== value) return false;
  const today = weatherService.today(now);
  return value >= weatherService.addDays(today, -1) && value <= weatherService.addDays(today, 366);
}

// Places the trip is built around (REC-04 location features): the app sends the traveller's
// saved-trip stops, bookmarked attractions and places rated in the session.
const MAX_ANCHORS = 50;

// Coordinates and district of each known anchor, for the relevance model's location features.
function anchorPlaces(ids, all) {
  const byId = new Map(all.map((attraction) => [String(attraction._id), attraction]));
  return ids.flatMap((id) => {
    const attraction = byId.get(id);
    if (!attraction) return [];
    return [Object.fromEntries([['id', id], ...['latitude', 'longitude', 'district']
      .filter((field) => attraction[field] !== undefined && attraction[field] !== null)
      .map((field) => [field, attraction[field]])])];
  });
}

function readPreferences(body) {
  const {
    interests, tripDays, budget, groupType, transport, excluded = [], previous = [], startDate, groupSize, anchors = [],
  } = body ?? {};
  if (!Array.isArray(interests) || interests.length < 1 || interests.length > 8 ||
      !interests.every((interest) => typeof interest === 'string' && Object.hasOwn(tags, interest)) ||
      !Number.isSafeInteger(tripDays) || tripDays < 1 || !Number.isFinite(budget) || budget <= 0 ||
      !['Solo', 'Couple', 'Family', 'Friends'].includes(groupType) ||
      !['Car', 'Public Transport', 'Motorbike', 'Walking'].includes(transport) ||
      !validIds(excluded, 500) || !validIds(previous, 12) || !validIds(anchors, MAX_ANCHORS) ||
      !validStartDate(startDate) ||
      (groupSize !== undefined && (!Number.isSafeInteger(groupSize) || groupSize < 1 || groupSize > 50))) {
    return null;
  }
  return {
    interests: [...new Set(interests)], tripDays, budget, groupType, transport, excluded, previous,
    anchors: [...new Set(anchors)],
    ...(startDate !== undefined && { startDate }),
    ...(groupSize !== undefined && { groupSize }),
  };
}

// Recommendations wait at most this long for the intelligence service before using tag matching.
function rankingClient(env = process.env) {
  return clientFromEnv(env, globalThis.fetch, { timeoutMs: Number(env.INTELLIGENCE_RANK_TIMEOUT_MS) || 3000 });
}

function rankingCandidate({ attraction, id, matches }) {
  const fields = ['name', 'category', 'description', 'district', 'province', 'interests', 'environment', 'entryFee',
    'freeAdmission', 'estimatedVisitDuration', 'latitude', 'longitude', 'popularityScore', 'avgRating', 'bestMonths',
    'sampleFields'];
  return Object.fromEntries([['id', id], ['matches', matches], ...fields
    .filter((field) => attraction[field] !== undefined && attraction[field] !== null)
    .map((field) => [field, attraction[field]])]);
}

// One call to POST /recommend/rank (REC-04, REC-05). Returns { source, scores, selection, exposure }:
// scores is Map(id → { score, reasons }); selection is the service's exposure-fair shortlist as
// [{ id, exposure }] when it sent a valid one, otherwise null. Returns null when the service is
// unconfigured, unavailable, or answers with unusable scores.
async function intelligenceScores(preferences, candidates, client,
  { limit, previous = [], weather = null, anchors = [] } = {}) {
  if (!client || !candidates.length) return null;
  const { interests, tripDays, budget, groupType, transport, startDate, groupSize } = preferences;
  try {
    const body = await client.post('/recommend/rank', {
      preferences: {
        interests, tripDays, budget, groupType, transport,
        ...(startDate && { startDate }), ...(groupSize && { groupSize }), ...(anchors.length && { anchors }),
      },
      candidates: candidates.map(rankingCandidate),
      ...(weather && { weather }),
      ...(limit && { limit, previous, seed: randomInt(2 ** 32 - 1), diversity: diversityMode() }),
    });
    const scores = new Map((body.items ?? [])
      .filter((item) => typeof item.id === 'string' && Number.isFinite(item.score))
      .map((item) => [item.id, { score: Math.min(Math.max(item.score, 0), 1), reasons: item.reasons ?? [] }]));
    if (!candidates.every(({ id }) => scores.has(id))) return null;
    // CTX-01 context per item: reasons, an uncertain flag, trip weather, and hard exclusions.
    const contexts = new Map((body.items ?? []).filter((item) => item.context && typeof item.context === 'object')
      .map((item) => [item.id, item.context]));
    const eligible = candidates.filter(({ id }) => !contexts.get(id)?.excluded).length;
    return {
      contexts,
      context: body.context ?? null,
      source: body.stages?.relevance ?? 'unknown',
      scores,
      selection: validSelection(body, scores, Math.min(limit ?? 0, eligible), contexts),
      exposure: body.exposure ?? null,
      diversity: body.diversity ?? null,
      stages: body.stages ?? {},
    };
  } catch (error) {
    if (error instanceof IntelligenceUnavailableError) return null;
    throw error;
  }
}

// REC-06 shortlist stage: INTELLIGENCE_DIVERSITY = fair-map-elites (default, chosen by the user
// after the option comparison), map-elites, feasible, or off (0 also means off).
const DIVERSITY_MODES = ['map-elites', 'fair-map-elites', 'feasible', 'off'];
function diversityMode(env = process.env) {
  const value = (env.INTELLIGENCE_DIVERSITY ?? '').trim().toLowerCase();
  if (value === '0') return 'off';
  return DIVERSITY_MODES.includes(value) ? value : 'fair-map-elites';
}

// A selection is used only when it lists exactly `size` distinct known candidates.
function validSelection(body, scores, size, contexts = new Map()) {
  const selection = body.ordered === true && Array.isArray(body.selection) ? body.selection : null;
  if (!selection || !size || selection.length !== size) return null;
  const ids = selection.map((item) => item?.id);
  if (!ids.every((id) => scores.has(id) && !contexts.get(id)?.excluded) || new Set(ids).size !== ids.length) return null;
  return selection.map(({ id, exposure }) => ({ id, exposure: Number.isFinite(exposure) ? exposure : undefined }));
}

function similarity(a, b) {
  const sharedCategories = a.categories.filter((category) => b.categories.includes(category)).length;
  const categoryCount = new Set([...a.categories, ...b.categories]).size;
  const sameDistrict = a.district && a.district === b.district ? 1 : 0;
  return 0.7 * (sharedCategories / categoryCount) + 0.3 * sameDistrict;
}

async function recommend(preferences, { client = rankingClient(), weather = weatherService.forTrip } = {}) {
  const { interests, tripDays, budget, excluded, previous } = preferences;
  const size = preferences.groupSize ?? DEFAULT_GROUP_SIZE[preferences.groupType] ?? 1;
  const hidden = new Set(excluded);
  const seen = new Set(previous);
  const all = await attractions.list();
  const remaining = all.flatMap((attraction) => {
    const id = String(attraction._id);
    const categories = categoriesOf(attraction);
    const matches = interestsFor(attraction, interests);
    // UI-11 filters; CTX-01 counts admission for the whole group.
    if (hidden.has(id) || !matches.length || (attraction.entryFee ?? 0) * size > budget ||
        attraction.estimatedVisitDuration / 480 > tripDays) return [];
    return [{ attraction, id, matches, categories, district: attraction.district?.trim().toLowerCase() }];
  });
  const limit = Math.min(12, 2 + tripDays);
  // Only the intelligence service uses forecasts, so weather is fetched only when it is configured.
  const forecast = client && preferences.startDate ? await weather(preferences, remaining) : null;
  const ranked = await intelligenceScores(preferences, remaining, client, {
    limit, previous, weather: forecast, anchors: anchorPlaces(preferences.anchors ?? [], all),
  });
  if (ranked) {
    // Hard context rules (CTX-01) remove attractions before the shortlist is chosen.
    for (const [id, context] of ranked.contexts) {
      const index = remaining.findIndex((item) => item.id === id);
      if (context.excluded && index !== -1) remaining.splice(index, 1);
    }
  }
  const contextOf = (id) => {
    const context = ranked?.contexts.get(id);
    return context ? { context: { reasons: context.reasons ?? [], uncertain: context.uncertain ?? null,
      weather: context.weather ?? null } } : {};
  };
  const popularity = remaining.map(({ attraction }) => attraction.popularityScore)
    .filter((score) => Number.isFinite(score) && score > 0).sort((a, b) => a - b);
  const discoveryThreshold = popularity.length >= 3
    ? popularity[Math.floor(popularity.length / 2)] : 0;
  const isDiscovery = ({ attraction }) => attraction.popularityScore > 0 &&
    attraction.popularityScore < discoveryThreshold;

  if (ranked?.selection) {
    // REC-05/REC-06: MAP-Elites chose the set and an exposure-fair Plackett-Luce policy ordered it
    // (or, without the diversity stage, the policy sampled the whole shortlist).
    const byId = new Map(remaining.map((item) => [item.id, item]));
    return {
      relevance: ranked.source,
      context: ranked.context,
      order: ['map-elites', 'fair-map-elites', 'feasible'].includes(ranked.stages.diversity)
        ? ranked.stages.diversity : 'plackett-luce',
      exposure: ranked.exposure,
      diversity: ranked.diversity,
      recommendations: ranked.selection.map(({ id, exposure }) => {
        const { attraction, matches } = byId.get(id);
        return {
          attraction,
          matches,
          discovery: isDiscovery({ attraction }),
          reasons: ranked.scores.get(id).reasons,
          relevanceScore: ranked.scores.get(id).score,
          ...(exposure !== undefined && { exposure }),
          ...contextOf(id),
        };
      }),
    };
  }

  const covered = new Set();
  const selected = [];
  let includedDiscovery = false;
  let includedNew = false;
  const score = (item) => {
    // Model relevance when the intelligence service answered; otherwise the interest-tag share.
    const relevance = ranked ? ranked.scores.get(item.id).score : item.matches.length / interests.length;
    const coverage = item.matches.filter((match) => !covered.has(match)).length / interests.length;
    const redundancy = selected.reduce((highest, other) => Math.max(highest, similarity(item, other)), 0);
    const discoveryBoost = selected.length > 0 && !includedDiscovery && isDiscovery(item) ? 0.1 : 0;
    const repeatPenalty = seen.has(item.id) ? 0.15 : 0;
    return 0.7 * relevance - 0.3 * redundancy + 0.3 * coverage + discoveryBoost - repeatPenalty;
  };

  while (remaining.length && selected.length < limit) {
    const ranked = remaining.map((item) => ({ item, score: score(item) }));
    ranked.sort((a, b) => b.score - a.score || a.item.id.localeCompare(b.item.id));
    const newOption = seen.size && !includedNew && selected.length === limit - 1
      ? ranked.find(({ item }) => !seen.has(item.id))
      : undefined;
    const { item } = newOption ?? ranked[0];
    remaining.splice(remaining.indexOf(item), 1);
    selected.push(item);
    item.matches.forEach((match) => covered.add(match));
    includedDiscovery ||= isDiscovery(item);
    includedNew ||= !seen.has(item.id);
  }
  return {
    relevance: ranked?.source ?? 'tags',
    context: ranked?.context ?? null,
    order: 'mmr',
    exposure: null,
    diversity: null,
    recommendations: selected.map(({ attraction, id, matches }) => ({
      attraction,
      matches,
      discovery: isDiscovery({ attraction }),
      ...(ranked && { reasons: ranked.scores.get(id).reasons, relevanceScore: ranked.scores.get(id).score }),
      ...contextOf(id),
    })),
  };
}

function separation(a, b) {
  const radians = Math.PI / 180;
  const latitudeGap = (a.latitude - b.latitude) * radians;
  const longitudeGap = (a.longitude - b.longitude) * radians;
  return Math.sin(latitudeGap / 2) ** 2 +
    Math.cos(a.latitude * radians) * Math.cos(b.latitude * radians) *
    Math.sin(longitudeGap / 2) ** 2;
}

async function orderStops(ids) {
  if (!validIds(ids, 12) || !ids.length || new Set(ids).size !== ids.length) return null;
  const places = await attractions.listByIds(ids);
  const byId = new Map(places.map((place) => [String(place._id), place]));
  const remaining = ids.map((id) => byId.get(id));
  if (remaining.some((place) => !place)) return null;
  const ordered = [remaining.shift()];
  while (remaining.length) {
    const last = ordered.at(-1);
    remaining.sort((a, b) => separation(last, a) - separation(last, b));
    ordered.push(remaining.shift());
  }
  return ordered;
}

module.exports = { readPreferences, recommend, orderStops, interestsFor, diversityMode, INTERESTS: Object.keys(tags) };
