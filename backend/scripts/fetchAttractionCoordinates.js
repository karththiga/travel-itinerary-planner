// Looks up real coordinates for catalog attractions whose coordinates are still sampled
// (DATA-05) and writes them to data/coordinateReview.csv for a person to check. Sources are
// OpenStreetMap through Nominatim (at most one request per second, per its usage policy) and the
// Wikidata coordinates of reviewed Wikipedia descriptions (DATA-04).
//
//   node scripts/fetchAttractionCoordinates.js [--refresh] [--only L1A2B3C,L4D5E6F]
//     Writes the review CSV; only high-confidence matches are pre-approved (approve=yes).
//     Re-running keeps reviewed rows and retries only failed ones; --refresh starts over.
//   node scripts/fetchAttractionCoordinates.js --apply
//     Moves approve=yes rows into data/attractionCoordinates.json and approve=no references into
//     data/attractionCoordinateRejects.json. Then re-run the catalog import and npm run kg:build.
//
//   node scripts/fetchAttractionCoordinates.js --replace <source_id> [--refresh]
//   node scripts/fetchAttractionCoordinates.js --apply --replace <source_id>
//     Replaces the coordinates that one dataset supplied (attractions.csv coord_source_id), e.g.
//     coordinates without a licence (DATA-07). Uses its own review file,
//     data/coordinateReplacementReview.csv, whose notes give the distance from the current
//     coordinate. --apply also writes the approved coordinates into attractions.csv with
//     coord_source_id openstreetmap or wikidata, which tells the import to replace the stored ones.
//
// OpenStreetMap data is ODbL: the import stores the source with the coordinates and the app
// credits OpenStreetMap contributors.
const fs = require('node:fs/promises');
const path = require('node:path');
const { parseCsv, planEntries } = require('../services/attractionCatalogImportService');
const { buildReference } = require('../services/catalogSampleService');
const sources = require('../services/coordinateSourceService');
const { distinctiveWords, haversineKm } = require('../services/descriptionSourceService');

const DATA = path.join(__dirname, '..', 'data');
const CSV = path.join(DATA, 'attractions.csv');
const LESSER_KNOWN = path.join(DATA, 'lesser_known_candidates_cleaned.csv');
const DESCRIPTIONS = path.join(DATA, 'attractionDescriptions.json');
const MANIFEST = path.join(DATA, 'attractionCoordinates.json');
const REJECTED = path.join(DATA, 'attractionCoordinateRejects.json');
const REVIEW = path.join(DATA, 'coordinateReview.csv');
const REPLACEMENT_REVIEW = path.join(DATA, 'coordinateReplacementReview.csv');
const USER_AGENT = 'ExploreLankaCoordinateScript/1.0 (travel itinerary planner development)';
const PAUSE_MS = 1100; // Nominatim allows at most one request per second.
const TIMEOUT_MS = 30000;

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function get(url) {
  for (let attempt = 1; ; attempt += 1) {
    const response = await fetch(url, { headers: { 'User-Agent': USER_AGENT }, signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (response.ok) return response.json();
    if (attempt === 5 || (response.status !== 429 && response.status < 500)) {
      throw new Error(`${new URL(url).host} returned ${response.status}`);
    }
    const retryAfter = Number(response.headers.get('retry-after'));
    await pause((retryAfter > 0 ? retryAfter : 5 * 2 ** attempt) * 1000);
  }
}

async function readJson(file) {
  return JSON.parse(await fs.readFile(file, 'utf8').catch(() => '{}'));
}

async function nominatim(query) {
  const params = new URLSearchParams({
    q: query, countrycodes: 'lk', format: 'jsonv2', limit: '5', addressdetails: '1',
  });
  const results = await get(`https://nominatim.openstreetmap.org/search?${params}`);
  await pause(PAUSE_MS);
  return results.map(sources.fromNominatim);
}

async function targets({ refresh, replace }) {
  const rows = parseCsv(await fs.readFile(CSV, 'utf8'));
  const current = new Map(rows.filter((row) => replace && row.coord_source_id === replace)
    .map((row) => [row.attraction_id, { latitude: Number(row.latitude), longitude: Number(row.longitude) }]));
  const lesserKnownRows = parseCsv(await fs.readFile(LESSER_KNOWN, 'utf8'));
  const descriptions = await readJson(DESCRIPTIONS);
  const coordinates = refresh ? {} : await readJson(MANIFEST);
  const { entries } = planEntries(rows, { lesserKnownRows, descriptions, coordinates });
  const reference = buildReference(entries.filter((entry) => entry.fill.catalogSource === 'core'));
  return entries
    .filter((entry) => (replace ? current.has(entry.catalogId) : entry.sample.latitude !== undefined))
    .map((entry) => ({
      current: current.get(entry.catalogId) ?? null,
      catalogId: entry.catalogId,
      name: entry.fill.name,
      district: entry.fill.district,
      districtCentre: reference.districts.get(entry.fill.district) ?? null,
      wikidata: sources.fromDescription(descriptions[entry.catalogId]),
    }));
}

// Searches by full name, then by the name's distinctive words (OSM often names a temple or
// waterfall without "Raja Maha Viharaya" or "waterfall"), then by name and district, stopping
// once a search finds a medium or high match.
async function lookup(entry, skip) {
  const name = entry.name.replace(/\(.*?\)/g, ' ').trim();
  const words = distinctiveWords(name).join(' ');
  const queries = [name, ...(words && words !== name.toLowerCase() ? [words] : []), `${name}, ${entry.district}`];
  const candidates = entry.wikidata && !skip.has(entry.wikidata.ref) ? [entry.wikidata] : [];
  for (const query of queries) {
    candidates.push(...(await nominatim(query)).filter((candidate) => !skip.has(candidate.ref)));
    const match = sources.best(candidates.map((candidate) => sources.assess(entry, candidate)));
    if (match && match.confidence !== 'low') return match;
  }
  return sources.best(candidates.map((candidate) => sources.assess(entry, candidate)));
}

async function fetchReview(options) {
  const list = await targets(options);
  const rejected = await readJson(REJECTED);
  const review = options.replace ? REPLACEMENT_REVIEW : REVIEW;
  const previous = options.refresh ? [] : parseCsv(await fs.readFile(review, 'utf8').catch(() => ''));
  const rows = new Map(previous.filter((row) => row.confidence !== 'error').map((row) => [row.attraction_id, row]));
  // --only limits what is fetched, not what the file keeps.
  const todo = list.filter((entry) => (options.only ? options.only.has(entry.catalogId) : !rows.has(entry.catalogId)));
  console.log(options.replace
    ? `${list.length} attractions have coordinates from ${options.replace}; fetching ${todo.length}.`
    : `${list.length} attractions have sampled coordinates; fetching ${todo.length}.`);
  const save = () => fs.writeFile(review, sources.toReviewCsv(
    list.map((entry) => rows.get(entry.catalogId)).filter(Boolean),
  ));
  for (const [index, entry] of todo.entries()) {
    let row;
    try {
      const match = await lookup(entry, new Set(rejected[entry.catalogId] ?? []));
      row = sources.reviewRow(entry, match);
      if (match && entry.current) {
        const km = Math.round(haversineKm(entry.current, match) * 100) / 100;
        row.note = [row.note, `${km} km from the current ${options.replace} coordinate`].filter(Boolean).join('; ');
      }
      console.log(`${index + 1}/${todo.length} ${entry.catalogId} ${entry.name} → ${match ? `${match.title} [${match.kind}] (${match.confidence})` : 'no match'}`);
    } catch (error) {
      row = { ...sources.reviewRow(entry, null), confidence: 'error' };
      console.warn(`${index + 1}/${todo.length} ${entry.catalogId} ${entry.name}: ${error.message}`);
    }
    rows.set(entry.catalogId, row);
    await save();
  }
  await save();
  const kept = list.map((entry) => rows.get(entry.catalogId)).filter(Boolean);
  const counts = kept.reduce((total, row) => ({ ...total, [row.confidence]: (total[row.confidence] ?? 0) + 1 }), {});
  console.log(`\n${kept.length} rows in ${review}: ${Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(', ')}`);
  if (counts.error) console.log('Some requests failed (confidence "error"). Run the script again later to retry only those.');
  console.log('Open map_url to check each place, set approve to yes or no (coordinates may be corrected), then run with --apply.');
}

async function applyReviewFile({ replace } = {}) {
  const rows = parseCsv(await fs.readFile(replace ? REPLACEMENT_REVIEW : REVIEW, 'utf8'));
  const result = sources.applyReview(rows, {
    manifest: await readJson(MANIFEST),
    rejects: await readJson(REJECTED),
    retrievedAt: new Date().toISOString().slice(0, 10),
  });
  await fs.writeFile(MANIFEST, `${JSON.stringify(result.manifest, null, 2)}\n`);
  await fs.writeFile(REJECTED, `${JSON.stringify(result.rejects, null, 2)}\n`);
  console.log(`Applied ${result.applied.length}, rejected ${result.rejected.length}, pending ${result.pending.length}.`);
  if (result.invalid.length) console.warn(`Not applied (unknown source or coordinates outside Sri Lanka): ${result.invalid.join(', ')}`);
  if (replace) await replaceInCatalog(replace, result.applied, result.manifest);
  console.log(`${Object.keys(result.manifest).length} coordinates in ${MANIFEST}. Re-run the catalog import, then npm run kg:build.`);
}

// Writes approved replacements into attractions.csv, changing only those rows' coordinate and
// source fields. The first source id is the row's origin and is kept; a later id that supplied
// only the coordinates is dropped.
async function replaceInCatalog(replace, applied, manifest) {
  const text = await fs.readFile(CSV, 'utf8');
  const newline = text.includes('\r\n') ? '\r\n' : '\n';
  const lines = text.split(newline);
  const columns = Object.keys(parseCsv(`${lines[0]}${newline}${lines[1]}`)[0]);
  const cell = (value) => (/[",\r\n]/.test(String(value)) ? `"${String(value).replace(/"/g, '""')}"` : String(value));
  const done = [];
  for (let i = 1; i < lines.length; i += 1) {
    if (!lines[i]) continue;
    const [row] = parseCsv(`${lines[0]}${newline}${lines[i]}`);
    const reviewed = manifest[row.attraction_id];
    if (!applied.includes(row.attraction_id) || row.coord_source_id !== replace || !reviewed) continue;
    const id = reviewed.source.toLowerCase();
    const ids = row.source_ids.split(';').filter(Boolean);
    const kept = ids.filter((source, index) => index === 0 || source !== replace);
    row.latitude = String(reviewed.latitude);
    row.longitude = String(reviewed.longitude);
    row.coord_source = `${reviewed.source} (reviewed lookup, DATA-05)`;
    row.coord_source_id = id;
    row.source_ids = [...new Set([...kept, id])].join(';');
    lines[i] = columns.map((column) => cell(row[column] ?? '')).join(',');
    done.push(row.attraction_id);
  }
  await fs.writeFile(CSV, lines.join(newline));
  console.log(`Replaced ${done.length} ${replace} coordinates in ${CSV}: ${done.join(', ')}`);
}

function option(name) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? undefined : process.argv[index + 1];
}

const only = option('only');
const replace = option('replace');
(process.argv.includes('--apply')
  ? applyReviewFile({ replace })
  : fetchReview({ refresh: process.argv.includes('--refresh'), only: only && new Set(only.split(',')), replace })
).catch((error) => {
  console.error('Coordinate lookup failed:', error.message);
  process.exitCode = 1;
});
