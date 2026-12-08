// Pure helpers for DATA-05: matching catalog attractions whose coordinates are sampled to
// OpenStreetMap (Nominatim) places and reviewed Wikidata coordinates, scoring the match, writing
// the review CSV, and turning approved rows into data/attractionCoordinates.json.
// Network access lives in scripts/fetchAttractionCoordinates.js.
const { nameScore, haversineKm, inBounds, toCsv } = require('./descriptionSourceService');

const SOURCES = {
  OpenStreetMap: { license: 'ODbL 1.0', licenseUrl: 'https://opendatacommons.org/licenses/odbl/1-0/' },
  Wikidata: { license: 'CC0 1.0', licenseUrl: 'https://creativecommons.org/publicdomain/zero/1.0/' },
};
// OSM classes that describe a visitable place rather than a settlement or road.
const ATTRACTION_CLASSES = new Set(['tourism', 'leisure', 'natural', 'historic', 'waterway', 'amenity', 'boundary',
  'building', 'man_made']);
// Without an address district, a place this close to the district's attractions counts as in it.
const DISTRICT_RADIUS_KM = 60;
const AGREE_KM = 2;

// "Moneragala District" → "moneragala".
const districtKey = (text) => (text ?? '').toLowerCase().replace(/\bdistrict\b/g, '').replace(/[^a-z]/g, '');

function editDistance(a, b) {
  const row = Array.from({ length: b.length + 1 }, (_, index) => index);
  for (let i = 1; i <= a.length; i += 1) {
    let previous = row[0];
    row[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const current = row[j];
      row[j] = Math.min(row[j] + 1, row[j - 1] + 1, previous + (a[i - 1] === b[j - 1] ? 0 : 1));
      previous = current;
    }
  }
  return row[b.length];
}

// District names are spelled differently across sources (Monaragala / Moneragala).
function sameDistrict(catalogDistrict, sourceDistrict) {
  const a = districtKey(catalogDistrict);
  const b = districtKey(sourceDistrict);
  if (!a || !b) return null;
  return a === b || editDistance(a, b) <= 2;
}

const round = (value, places) => Math.round(value * 10 ** places) / 10 ** places;
const RANK = { high: 3, medium: 2, low: 1 };

// Scores one candidate, or returns null when it is outside Sri Lanka or names something else.
// entry: { name, district, districtCentre: { latitude, longitude } | null }
// candidate: { source, title, latitude, longitude, district, kind, ref, url }
function assess(entry, candidate) {
  if (!Number.isFinite(candidate.latitude) || !Number.isFinite(candidate.longitude) || !inBounds(candidate)) return null;
  const score = nameScore(entry.name, candidate.title);
  if (score < 0.5) return null;
  const districtMatch = sameDistrict(entry.district, candidate.district);
  const kmFromDistrict = entry.districtCentre ? round(haversineKm(entry.districtCentre, candidate), 1) : null;
  const nearDistrict = districtMatch ?? (kmFromDistrict !== null && kmFromDistrict <= DISTRICT_RADIUS_KM);
  const attractionLike = candidate.source === 'Wikidata' || ATTRACTION_CLASSES.has(candidate.kind?.split('/')[0]);
  let confidence = 'low';
  if (score === 1 && districtMatch === true && attractionLike) confidence = 'high';
  else if (nearDistrict) confidence = 'medium';
  return { ...candidate, nameScore: round(score, 2), districtMatch, kmFromDistrict, attractionLike, confidence, note: '' };
}

// Best candidate by confidence, name score, then attraction-like kind. A medium match is raised
// to high when an independent source places it within 2 km.
function best(assessed) {
  const list = assessed.filter(Boolean).sort((a, b) => RANK[b.confidence] - RANK[a.confidence] ||
    b.nameScore - a.nameScore || Number(b.attractionLike) - Number(a.attractionLike));
  const top = list[0];
  if (!top) return null;
  if (top.confidence === 'medium') {
    const witness = list.find((other) => other.source !== top.source && other.confidence !== 'low' &&
      haversineKm(top, other) <= AGREE_KM);
    if (witness) return { ...top, confidence: 'high', note: `agrees with ${witness.source} ${witness.ref}` };
  }
  return top;
}

const REVIEW_COLUMNS = ['approve', 'confidence', 'attraction_id', 'name', 'district', 'source', 'title', 'kind',
  'source_district', 'name_score', 'km_from_district', 'latitude', 'longitude', 'ref', 'url', 'map_url', 'note'];

function reviewRow(entry, match) {
  const [latitude, longitude] = match ? [round(match.latitude, 6), round(match.longitude, 6)] : ['', ''];
  const mapUrl = match ? `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=16/${latitude}/${longitude}` : '';
  return {
    approve: match?.confidence === 'high' ? 'yes' : '',
    confidence: match?.confidence ?? 'none',
    attraction_id: entry.catalogId,
    name: entry.name,
    district: entry.district,
    source: match?.source ?? '',
    title: match?.title ?? '',
    kind: match?.kind ?? '',
    source_district: match?.district ?? '',
    name_score: match?.nameScore ?? '',
    km_from_district: match?.kmFromDistrict ?? '',
    latitude,
    longitude,
    ref: match?.ref ?? '',
    url: match?.url ?? '',
    map_url: mapUrl,
    note: match?.note ?? '',
  };
}

const toReviewCsv = (rows) => toCsv(REVIEW_COLUMNS, rows);

// "yes" rows with valid Sri Lankan coordinates go into the manifest (the reviewer may correct
// the numbers), "no" rows record the rejected source reference, and the rest stay pending.
function applyReview(rows, { manifest = {}, rejects = {}, retrievedAt }) {
  const next = { manifest: { ...manifest }, rejects: { ...rejects }, applied: [], rejected: [], pending: [], invalid: [] };
  for (const row of rows) {
    const decision = (row.approve ?? '').trim().toLowerCase();
    const id = row.attraction_id;
    const latitude = Number(row.latitude);
    const longitude = Number(row.longitude);
    if (decision === 'yes') {
      const source = SOURCES[row.source];
      if (!source || row.latitude === '' || row.longitude === '' || !inBounds({ latitude, longitude })) {
        next.invalid.push(id);
        continue;
      }
      next.manifest[id] = {
        name: row.name, latitude, longitude, source: row.source, title: row.title, ref: row.ref, url: row.url,
        ...source, retrievedAt,
      };
      next.applied.push(id);
    } else if (decision === 'no' && row.ref) {
      next.rejects[id] = [...new Set([...(next.rejects[id] ?? []), row.ref])];
      next.rejected.push(id);
    } else {
      next.pending.push(id);
    }
  }
  return next;
}

// The coordinates and credit the import writes for a manifest entry, or null.
function coordinatesFor(entry) {
  if (!entry || !inBounds(entry) || !SOURCES[entry.source]) return null;
  return {
    latitude: entry.latitude,
    longitude: entry.longitude,
    coordinateSource: {
      name: entry.source, ref: entry.ref, url: entry.url, license: entry.license, licenseUrl: entry.licenseUrl,
    },
  };
}

// Nominatim jsonv2 result → candidate.
function fromNominatim(result) {
  const address = result.address ?? {};
  return {
    source: 'OpenStreetMap',
    title: result.name || result.display_name?.split(',')[0] || '',
    latitude: Number(result.lat),
    longitude: Number(result.lon),
    district: address.state_district ?? address.county ?? null,
    kind: `${result.category}/${result.type}`,
    ref: `${result.osm_type}/${result.osm_id}`,
    url: `https://www.openstreetmap.org/${result.osm_type}/${result.osm_id}`,
  };
}

// Reviewed D1 description (data/attractionDescriptions.json) → Wikidata candidate.
function fromDescription(entry) {
  if (!entry?.wikidataId || !Number.isFinite(entry.latitude) || !Number.isFinite(entry.longitude)) return null;
  return {
    source: 'Wikidata',
    title: entry.title,
    latitude: entry.latitude,
    longitude: entry.longitude,
    district: null,
    kind: 'wikidata/item',
    ref: entry.wikidataId,
    url: `https://www.wikidata.org/wiki/${entry.wikidataId}`,
  };
}

module.exports = {
  SOURCES, REVIEW_COLUMNS, sameDistrict, assess, best, reviewRow, toReviewCsv, applyReview, coordinatesFor,
  fromNominatim, fromDescription,
};
