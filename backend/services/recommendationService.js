const attractions = require('../repositories/attractionRepository');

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

function validIds(value, limit) {
  return Array.isArray(value) && value.length <= limit &&
    value.every((id) => typeof id === 'string' && /^[a-f0-9]{24}$/i.test(id));
}

function readPreferences(body) {
  const { interests, tripDays, budget, groupType, transport, excluded = [], previous = [] } = body ?? {};
  if (!Array.isArray(interests) || interests.length < 1 || interests.length > 8 ||
      !interests.every((interest) => typeof interest === 'string' && Object.hasOwn(tags, interest)) ||
      !Number.isSafeInteger(tripDays) || tripDays < 1 || !Number.isFinite(budget) || budget <= 0 ||
      !['Solo', 'Couple', 'Family', 'Friends'].includes(groupType) ||
      !['Car', 'Public Transport', 'Motorbike', 'Walking'].includes(transport) ||
      !validIds(excluded, 500) || !validIds(previous, 12)) {
    return null;
  }
  return { interests: [...new Set(interests)], tripDays, budget, excluded, previous };
}

function similarity(a, b) {
  const sharedCategories = a.categories.filter((category) => b.categories.includes(category)).length;
  const categoryCount = new Set([...a.categories, ...b.categories]).size;
  const sameDistrict = a.district && a.district === b.district ? 1 : 0;
  return 0.7 * (sharedCategories / categoryCount) + 0.3 * sameDistrict;
}

async function recommend({ interests, tripDays, budget, excluded, previous }) {
  const hidden = new Set(excluded);
  const seen = new Set(previous);
  const remaining = (await attractions.list()).flatMap((attraction) => {
    const id = String(attraction._id);
    const categories = [...new Set(attraction.category.toLowerCase()
      .split(/[^a-z ]+/).map((tag) => tag.trim()).filter(Boolean))];
    const matches = interests.filter((interest) => tags[interest].some((tag) => categories.includes(tag)));
    if (hidden.has(id) || !matches.length || attraction.entryFee > budget ||
        attraction.estimatedVisitDuration / 480 > tripDays) return [];
    return [{ attraction, id, matches, categories, district: attraction.district?.trim().toLowerCase() }];
  });
  const popularity = remaining.map(({ attraction }) => attraction.popularityScore)
    .filter((score) => Number.isFinite(score) && score > 0).sort((a, b) => a - b);
  const discoveryThreshold = popularity.length >= 3
    ? popularity[Math.floor(popularity.length / 2)] : 0;
  const isDiscovery = ({ attraction }) => attraction.popularityScore > 0 &&
    attraction.popularityScore < discoveryThreshold;

  const covered = new Set();
  const selected = [];
  const limit = Math.min(12, 2 + tripDays);
  let includedDiscovery = false;
  let includedNew = false;
  const score = (item) => {
    const relevance = item.matches.length / interests.length;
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
  const result = selected.map(({ attraction, matches }) => ({
    attraction, matches, discovery: isDiscovery({ attraction }),
  }));
  return result;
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

module.exports = { readPreferences, recommend, orderStops };
