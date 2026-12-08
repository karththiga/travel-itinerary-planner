// Pure helpers for DATA-04: matching catalog attractions to Wikipedia articles, scoring how
// sure a match is, writing the review CSV, and turning approved rows into the description
// manifest (data/attractionDescriptions.json) that the catalog import reads.
// Network access lives in scripts/fetchAttractionDescriptions.js.

const SRI_LANKA = 'Q854';
// Generous bounding box for Sri Lanka and its islands.
const BOUNDS = { south: 5.7, north: 10.1, west: 79.4, east: 82.1 };
const LICENSE = 'CC BY-SA 4.0';
const LICENSE_URL = 'https://creativecommons.org/licenses/by-sa/4.0/';
const MAX_CHARS = 1200;
const MIN_CHARS = 80;
// Distance allowed between the article's coordinates and the catalog's. Sampled catalog
// coordinates are only district-level, so they get a wider tolerance.
const TOLERANCE_KM = { exact: 15, sampled: 50 };

const GENERIC = new Set(['the', 'and', 'of', 'sri', 'lanka', 'beach', 'temple', 'national', 'park', 'falls',
  'fort', 'museum', 'garden', 'gardens', 'tea', 'factory', 'lake', 'rock', 'island', 'church', 'tour', 'surf',
  'watching', 'whale', 'dolphin', 'vihara', 'viharaya', 'maha', 'raja', 'kovil', 'lighthouse', 'old', 'town',
  'sanctuary', 'reserve', 'forest', 'estate', 'centre', 'center', 'multiple', 'cave', 'tank', 'bridge', 'statue',
  'waterfall', 'point', 'view', 'mountain', 'peak', 'hill']);

// Lowercase words without diacritics or punctuation ("Vihāra" → "vihara").
function words(text) {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[’']/g, '').replace(/[^a-z0-9 ]/g, ' ').split(/\s+/).filter(Boolean);
}

// Words that identify a place; generic words such as "beach" or "temple" do not.
function distinctiveWords(name) {
  return words(name.replace(/\(.*?\)/g, ' ')).filter((word) => word.length > 2 && !GENERIC.has(word));
}

// Share of the name's distinctive words found in the title: 1 for an exact name match.
function nameScore(name, title) {
  const plain = (text) => words(text.replace(/\(.*?\)/g, ' ')).join(' ');
  if (plain(name) === plain(title)) return 1;
  const wanted = distinctiveWords(name);
  const fallback = words(name).filter((word) => word.length > 2);
  const list = wanted.length ? wanted : fallback;
  if (!list.length) return 0;
  const have = new Set(words(title));
  return list.filter((word) => have.has(word)).length / list.length;
}

function haversineKm(a, b) {
  const rad = (value) => (value * Math.PI) / 180;
  const dLat = rad(b.latitude - a.latitude);
  const dLon = rad(b.longitude - a.longitude);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

function inBounds({ latitude, longitude }) {
  return latitude >= BOUNDS.south && latitude <= BOUNDS.north && longitude >= BOUNDS.west && longitude <= BOUNDS.east;
}

// Plain-text lead section, whitespace collapsed and cut at a sentence end within maxChars.
function cleanExtract(text, maxChars = MAX_CHARS) {
  const clean = (text ?? '')
    // Native-script names and pronunciations ("(Sinhala: …; Tamil: …)") help neither SBERT nor readers.
    .replace(/\s*\([^()]*?\b(?:Sinhala|Tamil|romani[sz]ed|pronounced|Pali|Sanskrit|lit\.)[^()]*\)/g, '')
    .replace(/\(\s*[;,]?\s*\)/g, '').replace(/\s+/g, ' ').replace(/\s+([,.;])/g, '$1').trim();
  if (clean.length <= maxChars) return clean;
  const cut = clean.slice(0, maxChars);
  const end = cut.lastIndexOf('. ');
  return end > maxChars / 3 ? cut.slice(0, end + 1) : `${cut.slice(0, cut.lastIndexOf(' '))}…`;
}

const RANK = { high: 3, medium: 2, low: 1 };

// Scores one Wikipedia candidate for a catalog entry, or returns null when it cannot be a
// place description (disambiguation, list, or too-short article).
// entry: { name, latitude, longitude, sampledCoordinates }
// candidate: { title, extract, disambiguation, wikidataId, coordinates, countries }
function assess(entry, candidate) {
  const text = cleanExtract(candidate.extract);
  if (candidate.disambiguation || /^(list|lists|outline|culture|history|geography) of /i.test(candidate.title) ||
      text.length < MIN_CHARS) {
    return null;
  }
  const score = nameScore(entry.name, candidate.title);
  // An article sharing under half of the name's distinctive words is a different subject.
  if (score < 0.5) return null;
  const coordinates = candidate.coordinates ?? null;
  const distanceKm = coordinates && Number.isFinite(entry.latitude) && Number.isFinite(entry.longitude)
    ? Math.round(haversineKm(entry, coordinates) * 10) / 10 : null;
  const inSriLanka = (candidate.countries ?? []).includes(SRI_LANKA) || (coordinates ? inBounds(coordinates) : false);
  const tolerance = entry.sampledCoordinates ? TOLERANCE_KM.sampled : TOLERANCE_KM.exact;
  let confidence = 'low';
  if (score === 1 && inSriLanka && distanceKm !== null && distanceKm <= tolerance) confidence = 'high';
  else if (score >= 0.5 && inSriLanka && (distanceKm === null || distanceKm <= tolerance * 2)) confidence = 'medium';
  return { ...candidate, text, nameScore: Math.round(score * 100) / 100, distanceKm, inSriLanka, confidence };
}

// Best candidate: highest confidence, then name score, then nearest.
function best(assessed) {
  return assessed.filter(Boolean).sort((a, b) => RANK[b.confidence] - RANK[a.confidence] ||
    b.nameScore - a.nameScore || (a.distanceKm ?? Infinity) - (b.distanceKm ?? Infinity))[0] ?? null;
}

const REVIEW_COLUMNS = ['approve', 'confidence', 'attraction_id', 'name', 'district', 'catalog_source', 'title',
  'url', 'wikidata_id', 'name_score', 'distance_km', 'wiki_latitude', 'wiki_longitude', 'text'];

function csvCell(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

// One review row per target. approve is pre-filled "yes" only for high-confidence matches;
// the reviewer sets yes or no on the rest and may edit the text.
function reviewRow(entry, match) {
  return {
    approve: match?.confidence === 'high' ? 'yes' : '',
    confidence: match?.confidence ?? 'none',
    attraction_id: entry.catalogId,
    name: entry.name,
    district: entry.district,
    catalog_source: entry.catalogSource,
    title: match?.title ?? '',
    url: match?.url ?? '',
    wikidata_id: match?.wikidataId ?? '',
    name_score: match?.nameScore ?? '',
    distance_km: match?.distanceKm ?? '',
    wiki_latitude: match?.coordinates?.latitude ?? '',
    wiki_longitude: match?.coordinates?.longitude ?? '',
    text: match?.text ?? '',
  };
}

function toCsv(columns, rows) {
  return `${[columns, ...rows.map((row) => columns.map((column) => row[column]))]
    .map((cells) => cells.map(csvCell).join(',')).join('\n')}\n`;
}

const toReviewCsv = (rows) => toCsv(REVIEW_COLUMNS, rows);

const optionalNumber = (value) => (value === '' || value === undefined ? undefined : Number(value));

// Applies a reviewed CSV: "yes" rows go into the manifest, "no" rows record the rejected title
// so later fetches skip it, and blank rows stay pending. Returns new objects.
function applyReview(rows, { manifest = {}, rejects = {}, retrievedAt }) {
  const next = { manifest: { ...manifest }, rejects: { ...rejects }, applied: [], rejected: [], pending: [] };
  for (const row of rows) {
    const decision = (row.approve ?? '').trim().toLowerCase();
    const id = row.attraction_id;
    if (decision === 'yes' && row.title && row.text?.trim()) {
      next.manifest[id] = {
        name: row.name,
        text: cleanExtract(row.text),
        source: 'Wikipedia',
        title: row.title,
        url: row.url,
        license: LICENSE,
        licenseUrl: LICENSE_URL,
        wikidataId: row.wikidata_id || undefined,
        latitude: optionalNumber(row.wiki_latitude),
        longitude: optionalNumber(row.wiki_longitude),
        retrievedAt,
      };
      next.applied.push(id);
    } else if (decision === 'no' && row.title) {
      next.rejects[id] = [...new Set([...(next.rejects[id] ?? []), row.title])];
      next.rejected.push(id);
    } else {
      next.pending.push(id);
    }
  }
  return next;
}

// The description and credit the import writes for a manifest entry, or null.
function descriptionFor(entry) {
  if (!entry?.text?.trim() || !entry.title || !entry.license) return null;
  return {
    description: entry.text.trim(),
    descriptionSource: {
      name: entry.source ?? 'Wikipedia',
      title: entry.title,
      url: entry.url,
      license: entry.license,
      licenseUrl: entry.licenseUrl,
    },
  };
}

module.exports = {
  SRI_LANKA, LICENSE, LICENSE_URL, REVIEW_COLUMNS, distinctiveWords, nameScore, haversineKm, inBounds, cleanExtract,
  toCsv,
  assess, best, reviewRow, toReviewCsv, applyReview, descriptionFor,
};
