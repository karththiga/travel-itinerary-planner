// Placeholder values for catalog fields the source data does not supply yet (DATA-03).
// Every value is derived from the curated core catalog rather than invented:
//   - coordinates: the district centroid of core attractions, offset slightly per place
//   - visit length, rating, budget, hours, indoor/outdoor: the category median or most common value
//   - best months: the months core attractions in the same province most often name
// Each sampled field is listed in the record's sampleFields so data cleanup can find it, and a
// later import with real values replaces it. Admission prices are never sampled: unknown
// admission keeps its existing "unknown" handling in recommendations and checkout.
const { createHash } = require('node:crypto');

const SAMPLE_FIELDS = [
  'latitude', 'longitude', 'province', 'estimatedVisitDuration', 'environment', 'openingTime', 'closingTime',
  'avgRating', 'bestMonths', 'budgetUsdLow', 'budgetUsdHigh', 'description',
];

// Climate fallback when a province has no sourced best months: the south-west monsoon (May–Sep)
// affects the west, south and hills; the north-east monsoon (Oct–Feb) the north and east.
const SOUTH_WEST_DRY = [12, 1, 2, 3, 4];
const NORTH_EAST_DRY = [5, 6, 7, 8, 9];
const CLIMATE_MONTHS = {
  'Western Province': SOUTH_WEST_DRY,
  'Southern Province': SOUTH_WEST_DRY,
  'Sabaragamuwa Province': SOUTH_WEST_DRY,
  'Central Province': [1, 2, 3, 4],
  'North Western Province': NORTH_EAST_DRY,
  'Northern Province': NORTH_EAST_DRY,
  'Eastern Province': NORTH_EAST_DRY,
  'North Central Province': NORTH_EAST_DRY,
  'Uva Province': NORTH_EAST_DRY,
};

const median = (values) => {
  const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
  if (!sorted.length) return undefined;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
};

const mode = (values) => {
  const counts = new Map();
  for (const value of values) if (value != null && value !== '') counts.set(value, (counts.get(value) ?? 0) + 1);
  // Ties resolve to the alphabetically first value so the result is stable.
  return [...counts].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))[0]?.[0];
};

const round = (value, places = 0) => (value === undefined ? undefined : Number(value.toFixed(places)));

function groupBy(items, key) {
  const groups = new Map();
  for (const item of items) {
    const group = key(item);
    if (!group) continue;
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(item);
  }
  return groups;
}

// Builds lookup tables from mapped core entries: { categoryKey, fill, refresh }.
function buildReference(coreEntries) {
  const byDistrict = groupBy(coreEntries, (entry) => entry.fill.district);
  const byCategory = groupBy(coreEntries, (entry) => entry.categoryKey);
  const byProvince = groupBy(coreEntries, (entry) => entry.fill.province);

  const districts = new Map([...byDistrict].map(([district, entries]) => [district, {
    latitude: entries.reduce((sum, entry) => sum + entry.fill.latitude, 0) / entries.length,
    longitude: entries.reduce((sum, entry) => sum + entry.fill.longitude, 0) / entries.length,
    province: mode(entries.map((entry) => entry.fill.province)),
  }]));

  const profile = (entries) => ({
    estimatedVisitDuration: round(median(entries.map((entry) => entry.fill.estimatedVisitDuration))),
    avgRating: round(median(entries.map((entry) => entry.fill.avgRating)), 1),
    budgetUsdLow: round(median(entries.map((entry) => entry.fill.budgetUsdLow))),
    budgetUsdHigh: round(median(entries.map((entry) => entry.fill.budgetUsdHigh))),
    environment: mode(entries.map((entry) => entry.fill.environment)),
    hours: mode(entries.map(({ refresh }) => (refresh.openingTime ? `${refresh.openingTime}-${refresh.closingTime}` : ''))),
  });
  const categories = new Map([...byCategory].map(([category, entries]) => [category, profile(entries)]));

  const provinces = new Map([...byProvince].map(([province, entries]) => {
    const counts = new Array(13).fill(0);
    for (const entry of entries) for (const month of entry.fill.bestMonths ?? []) counts[month] += 1;
    const peak = Math.max(...counts);
    // Months named by at least half as many attractions as the most-named month.
    const months = peak ? counts.flatMap((count, month) => (count && count >= peak / 2 ? [month] : [])) : [];
    return [province, months];
  }));

  return { districts, categories, provinces, overall: profile(coreEntries) };
}

// A stable offset of up to about 4 km so sampled places in one district do not share a point.
function offset(name) {
  const digest = createHash('sha256').update(`sample-coordinates:${name.toLowerCase()}`).digest();
  const unit = (byte) => (byte / 255) * 2 - 1;
  return { latitude: unit(digest[0]) * 0.035, longitude: unit(digest[1]) * 0.035 };
}

function categoryNoun(categoryKey) {
  if (categoryKey === 'tea/farm') return 'tea estate or farm';
  return categoryKey && categoryKey !== 'other' ? categoryKey : 'attraction';
}

// Returns { values, fields } for SAMPLE_FIELDS that the entry's fill and refresh leave empty.
function sampleFor(entry, reference) {
  const present = { ...entry.fill, ...entry.refresh };
  const isEmpty = (field) => present[field] == null || present[field] === '' ||
    (Array.isArray(present[field]) && present[field].length === 0);
  const district = reference.districts.get(entry.fill.district);
  const category = { ...reference.overall, ...Object.fromEntries(Object.entries(
    reference.categories.get(entry.categoryKey) ?? {},
  ).filter(([, value]) => value !== undefined)) };
  const province = present.province ?? district?.province;
  const [openingTime, closingTime] = category.hours ? category.hours.split('-') : [];
  const shift = offset(entry.fill.name);
  const months = reference.provinces.get(province);

  const candidates = {
    latitude: district && round(district.latitude + shift.latitude, 5),
    longitude: district && round(district.longitude + shift.longitude, 5),
    province,
    estimatedVisitDuration: category.estimatedVisitDuration,
    environment: category.environment,
    openingTime,
    closingTime,
    avgRating: category.avgRating,
    bestMonths: months?.length ? months : CLIMATE_MONTHS[province],
    budgetUsdLow: category.budgetUsdLow,
    budgetUsdHigh: category.budgetUsdHigh,
    description: `Sample description: a lesser-known ${categoryNoun(entry.categoryKey)} in ${entry.fill.district} District. ` +
      'Details are placeholders awaiting verification.',
  };
  if (entry.fill.catalogSource === 'core') {
    candidates.description = `Sample description: a ${categoryNoun(entry.categoryKey)} in ${entry.fill.district} District. ` +
      'Details are placeholders awaiting verification.';
  }

  const values = {};
  for (const field of SAMPLE_FIELDS) {
    if (isEmpty(field) && candidates[field] !== undefined) values[field] = candidates[field];
  }
  // Opening and closing times are only meaningful as a pair.
  if ((values.openingTime === undefined) !== (values.closingTime === undefined)) {
    delete values.openingTime;
    delete values.closingTime;
  }
  return { values, fields: Object.keys(values) };
}

module.exports = { SAMPLE_FIELDS, CLIMATE_MONTHS, buildReference, sampleFor };
