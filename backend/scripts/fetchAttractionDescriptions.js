// Finds a Wikipedia lead section for each catalog attraction whose description is still a
// sample (DATA-04), and writes them to data/descriptionReview.csv for a person to check.
// Wikidata supplies the article's coordinates and country, which the match confidence uses.
//
//   node scripts/fetchAttractionDescriptions.js [--refresh] [--only A001,L1A2B3C]
//     Writes the review CSV. Only high-confidence matches are pre-approved (approve=yes).
//     Re-running keeps reviewed rows and retries only failed ones; --refresh starts over.
//   node scripts/fetchAttractionDescriptions.js --apply
//     Moves approve=yes rows into data/attractionDescriptions.json and approve=no titles into
//     data/attractionDescriptionRejects.json. Then re-run the catalog import.
//
// Text is CC BY-SA 4.0: the import stores the article title, URL and licence with it, and the
// app shows that credit.
const fs = require('node:fs/promises');
const path = require('node:path');
const { parseCsv, planEntries } = require('../services/attractionCatalogImportService');
const sources = require('../services/descriptionSourceService');

const DATA = path.join(__dirname, '..', 'data');
const CSV = path.join(DATA, 'attractions.csv');
const LESSER_KNOWN = path.join(DATA, 'lesser_known_candidates_cleaned.csv');
const MANIFEST = path.join(DATA, 'attractionDescriptions.json');
const REJECTED = path.join(DATA, 'attractionDescriptionRejects.json');
const REVIEW = path.join(DATA, 'descriptionReview.csv');
const USER_AGENT = 'ExploreLankaDescriptionScript/1.0 (travel itinerary planner development)';
const CANDIDATES = 5;
const PAUSE_MS = 1000;
const TIMEOUT_MS = 30000;

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// GET with backoff on 429 and 5xx, as asked (Retry-After) or exponentially when there is no hint.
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

const api = (host, params) =>
  get(`https://${host}/w/api.php?${new URLSearchParams({ format: 'json', formatversion: '2', ...params })}`);

async function readJson(file) {
  return JSON.parse(await fs.readFile(file, 'utf8').catch(() => '{}'));
}

// Wikipedia search hits with their lead section and Wikidata item.
async function searchWikipedia(name) {
  const query = `${name.replace(/\(.*?\)/g, ' ').replace(/,/g, ' ').trim()} Sri Lanka`;
  const data = await api('en.wikipedia.org', {
    action: 'query', generator: 'search', gsrsearch: query, gsrlimit: String(CANDIDATES), gsrnamespace: '0',
    prop: 'extracts|pageprops|info', exintro: '1', explaintext: '1', exlimit: 'max',
    ppprop: 'wikibase_item|disambiguation', inprop: 'url', redirects: '1',
  });
  return (data.query?.pages ?? []).sort((a, b) => a.index - b.index).map((page) => ({
    title: page.title,
    url: page.fullurl,
    extract: page.extract ?? '',
    disambiguation: page.pageprops?.disambiguation !== undefined,
    wikidataId: page.pageprops?.wikibase_item,
  }));
}

const claimValues = (entity, property) =>
  (entity?.claims?.[property] ?? []).map((claim) => claim.mainsnak?.datavalue?.value).filter(Boolean);

// Coordinates (P625) and countries (P17) of the candidates' Wikidata items.
async function addWikidata(candidates) {
  const ids = [...new Set(candidates.map((candidate) => candidate.wikidataId).filter(Boolean))];
  if (!ids.length) return candidates;
  const data = await api('www.wikidata.org', { action: 'wbgetentities', ids: ids.join('|'), props: 'claims' });
  return candidates.map((candidate) => {
    const entity = data.entities?.[candidate.wikidataId];
    const [point] = claimValues(entity, 'P625');
    return {
      ...candidate,
      coordinates: point ? { latitude: point.latitude, longitude: point.longitude } : null,
      countries: claimValues(entity, 'P17').map((value) => value.id),
    };
  });
}

// Catalog entries whose description would otherwise be sampled.
async function targets({ refresh }) {
  const rows = parseCsv(await fs.readFile(CSV, 'utf8'));
  const lesserKnownRows = parseCsv(await fs.readFile(LESSER_KNOWN, 'utf8'));
  const descriptions = refresh ? {} : await readJson(MANIFEST);
  const { entries } = planEntries(rows, { lesserKnownRows, descriptions });
  return entries
    .filter((entry) => entry.sample.description)
    .map((entry) => ({
      catalogId: entry.catalogId,
      name: entry.fill.name,
      district: entry.fill.district,
      catalogSource: entry.fill.catalogSource,
      latitude: entry.fill.latitude ?? entry.sample.latitude,
      longitude: entry.fill.longitude ?? entry.sample.longitude,
      sampledCoordinates: entry.fill.latitude === undefined,
    }));
}

// Resumable: rows already in the review file are kept (with any approve edits) unless they
// failed with confidence "error" or --refresh is given. The file is saved after each place.
async function fetchReview(options) {
  const list = await targets(options);
  const rejected = await readJson(REJECTED);
  const previous = options.refresh ? [] : parseCsv(await fs.readFile(REVIEW, 'utf8').catch(() => ''));
  const wanted = new Set(list.map((entry) => entry.catalogId));
  const rows = new Map(previous
    .filter((row) => wanted.has(row.attraction_id) && row.confidence !== 'error')
    .map((row) => [row.attraction_id, row]));
  // --only limits what is fetched, not what the file keeps.
  const todo = list.filter((entry) => (options.only ? options.only.has(entry.catalogId) : !rows.has(entry.catalogId)));
  console.log(`${list.length} attractions need a description; ${rows.size} already in ${REVIEW}, fetching ${todo.length}.`);
  const save = () => fs.writeFile(REVIEW, sources.toReviewCsv(list.map((entry) => rows.get(entry.catalogId)).filter(Boolean)));
  for (const [index, entry] of todo.entries()) {
    const skip = new Set(rejected[entry.catalogId] ?? []);
    let row;
    try {
      const hits = (await searchWikipedia(entry.name)).filter((hit) => !skip.has(hit.title));
      const candidates = await addWikidata(hits);
      const match = sources.best(candidates.map((candidate) => sources.assess(entry, candidate)));
      row = sources.reviewRow(entry, match);
      console.log(`${index + 1}/${todo.length} ${entry.catalogId} ${entry.name} → ${match ? `${match.title} (${match.confidence})` : 'no match'}`);
    } catch (error) {
      // Recorded as "error", not "none", so a re-run fetches it again.
      row = { ...sources.reviewRow(entry, null), confidence: 'error' };
      console.warn(`${index + 1}/${todo.length} ${entry.catalogId} ${entry.name}: ${error.message}`);
    }
    rows.set(entry.catalogId, row);
    await save();
    await pause(PAUSE_MS);
  }
  await save();
  const counts = [...rows.values()].reduce((total, row) => ({ ...total, [row.confidence]: (total[row.confidence] ?? 0) + 1 }), {});
  console.log(`\n${rows.size} rows in ${REVIEW}: ${Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(', ')}`);
  if (counts.error) console.log('Some requests failed (confidence "error"). Run the script again later to retry only those.');
  console.log('Check each row, set approve to yes or no (text may be edited), then run with --apply.');
}

async function applyReviewFile() {
  const rows = parseCsv(await fs.readFile(REVIEW, 'utf8'));
  const result = sources.applyReview(rows, {
    manifest: await readJson(MANIFEST),
    rejects: await readJson(REJECTED),
    retrievedAt: new Date().toISOString().slice(0, 10),
  });
  await fs.writeFile(MANIFEST, `${JSON.stringify(result.manifest, null, 2)}\n`);
  await fs.writeFile(REJECTED, `${JSON.stringify(result.rejects, null, 2)}\n`);
  console.log(`Applied ${result.applied.length}, rejected ${result.rejected.length}, pending ${result.pending.length}.`);
  console.log(`${Object.keys(result.manifest).length} descriptions in ${MANIFEST}. Re-run the catalog import to use them.`);
}

function option(name) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? undefined : process.argv[index + 1];
}

const only = option('only');
(process.argv.includes('--apply')
  ? applyReviewFile()
  : fetchReview({ refresh: process.argv.includes('--refresh'), only: only && new Set(only.split(',')) })
).catch((error) => {
  console.error('Description fetch failed:', error.message);
  process.exitCode = 1;
});
