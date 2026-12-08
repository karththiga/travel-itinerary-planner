const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const sources = require('../services/descriptionSourceService');
const { parseCsv, planEntries } = require('../services/attractionCatalogImportService');
const Attraction = require('../models/Attraction');
const repository = require('../repositories/attractionRepository');

const read = (file) => parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', file), 'utf8'));
const LEAD = 'Ritigala is a mountain in central Sri Lanka which is home to an ancient Buddhist monastery. ' +
  'The ruins and rock inscriptions of the monastery date back to the 1st century BC.';
const RITIGALA = { name: 'Ritigala', latitude: 8.11, longitude: 80.65, sampledCoordinates: false };

function candidate(fields) {
  return {
    title: 'Ritigala', url: 'https://en.wikipedia.org/wiki/Ritigala', extract: LEAD, disambiguation: false,
    wikidataId: 'Q19719626', coordinates: { latitude: 8.1086, longitude: 80.6561 }, countries: ['Q854'], ...fields,
  };
}

test('name scores ignore generic words, diacritics, and parentheses', () => {
  assert.equal(sources.nameScore('Abhayagiri Dagaba', 'Abhayagiri Dagaba'), 1);
  assert.equal(sources.nameScore('Abhayagiri Vihara', 'Abhayagiri Vihāra'), 1);
  assert.equal(sources.nameScore('Lipton’s Seat', "Lipton's Seat"), 1);
  assert.equal(sources.nameScore('Bambarakanda Falls', 'Bambarakanda Falls (waterfall)'), 1);
  assert.equal(sources.nameScore('Unawatuna Beach', 'Beach'), 0);
  assert.equal(sources.nameScore('Ella Rock', 'Ella, Sri Lanka'), 1);
});

test('a named, nearby Sri Lankan article is high confidence', () => {
  const match = sources.assess(RITIGALA, candidate());
  assert.equal(match.confidence, 'high');
  assert.equal(match.text, LEAD);
  assert.ok(match.distanceKm < 1);
});

test('distance, country, and name decide the confidence', () => {
  assert.equal(sources.assess(RITIGALA, candidate({ coordinates: { latitude: 6.9, longitude: 79.86 } })).confidence, 'low');
  assert.equal(sources.assess(RITIGALA, candidate({ coordinates: null })).confidence, 'medium');
  assert.equal(sources.assess(RITIGALA, candidate({ countries: ['Q668'], coordinates: { latitude: 20, longitude: 77 } })).confidence, 'low');
  // Sampled (district-level) coordinates get a wider tolerance.
  const far = candidate({ coordinates: { latitude: 8.35, longitude: 80.65 } });
  assert.equal(sources.assess(RITIGALA, far).confidence, 'medium');
  assert.equal(sources.assess({ ...RITIGALA, sampledCoordinates: true }, far).confidence, 'high');
});

test('disambiguation pages, lists, and stubs are not descriptions', () => {
  assert.equal(sources.assess(RITIGALA, candidate({ disambiguation: true })), null);
  assert.equal(sources.assess(RITIGALA, candidate({ title: 'List of World Heritage Sites in Sri Lanka' })), null);
  assert.equal(sources.assess(RITIGALA, candidate({ extract: 'Ritigala is a mountain.' })), null);
  // An article about something else in Sri Lanka is not a weak match: it is no match.
  assert.equal(sources.assess({ ...RITIGALA, name: 'Sea corner' }, candidate({ title: 'Kalmunai' })), null);
});

test('the best candidate prefers confidence, then name, then distance', () => {
  const weak = sources.assess(RITIGALA, candidate({ title: 'Ritigala Strict Nature Reserve', coordinates: null }));
  const strong = sources.assess(RITIGALA, candidate());
  assert.equal(sources.best([weak, null, strong]).title, 'Ritigala');
  assert.equal(sources.best([null]), null);
});

test('long extracts are cut at a sentence end', () => {
  const text = `${'A sentence about the place. '.repeat(60)}`;
  const clean = sources.cleanExtract(text, 200);
  assert.ok(clean.length <= 200);
  assert.ok(clean.endsWith('.'));
  assert.equal(sources.cleanExtract('Galle Fort ( ) is a fort .'), 'Galle Fort is a fort.');
  assert.equal(sources.cleanExtract("Baker's Falls (Sinhala: බේකර් ඇල්ල Bekar Ælla) is a waterfall."),
    "Baker's Falls is a waterfall.");
});

test('review rows pre-approve only high confidence and survive the CSV round trip', () => {
  const entry = { catalogId: 'A099', name: 'Ritigala', district: 'Anuradhapura', catalogSource: 'core' };
  const high = sources.reviewRow(entry, sources.assess(RITIGALA, candidate({ extract: `${LEAD} It has "quoted", text.` })));
  const medium = sources.reviewRow({ ...entry, catalogId: 'A100' }, sources.assess(RITIGALA, candidate({ coordinates: null })));
  const none = sources.reviewRow({ ...entry, catalogId: 'A101' }, null);
  assert.deepEqual([high.approve, medium.approve, none.approve], ['yes', '', '']);
  assert.equal(none.confidence, 'none');
  const rows = parseCsv(sources.toReviewCsv([high, medium, none]));
  assert.equal(rows.length, 3);
  assert.equal(rows[0].text, high.text);
  assert.equal(rows[0].wikidata_id, 'Q19719626');
});

test('applying a review approves, rejects, and leaves blanks pending', () => {
  const rows = [
    { approve: 'yes', attraction_id: 'A1', name: 'Ritigala', title: 'Ritigala', url: 'https://en.wikipedia.org/wiki/Ritigala', text: LEAD, wikidata_id: 'Q1', wiki_latitude: '8.1', wiki_longitude: '80.6' },
    { approve: 'No', attraction_id: 'A2', name: 'X', title: 'Wrong place', text: 'x' },
    { approve: '', attraction_id: 'A3', name: 'Y', title: 'Maybe', text: 'y' },
  ];
  const result = sources.applyReview(rows, { rejects: { A2: ['Older'] }, retrievedAt: '2026-12-08' });
  assert.deepEqual([result.applied, result.rejected, result.pending], [['A1'], ['A2'], ['A3']]);
  assert.equal(result.manifest.A1.license, 'CC BY-SA 4.0');
  assert.equal(result.manifest.A1.latitude, 8.1);
  assert.deepEqual(result.rejects.A2, ['Older', 'Wrong place']);
});

test('the import uses a reviewed description instead of a sample, with its credit', () => {
  const coreRows = read('attractions.csv');
  const target = coreRows.find((row) => !row.description);
  const manifest = sources.applyReview([{
    approve: 'yes', attraction_id: target.attraction_id, name: target.Location_Name, title: 'Example',
    url: 'https://en.wikipedia.org/wiki/Example', text: LEAD,
  }], { retrievedAt: '2026-12-08' }).manifest;
  const { entries } = planEntries(coreRows, { descriptions: manifest });
  const entry = entries.find((candidate) => candidate.catalogId === target.attraction_id);
  assert.equal(entry.fill.description, LEAD);
  assert.equal(entry.fill.descriptionSource.title, 'Example');
  assert.equal(entry.sample.description, undefined);
  // Curated CSV text is never replaced by the manifest.
  const curated = coreRows.find((row) => row.description);
  const withCurated = planEntries(coreRows, { descriptions: { [curated.attraction_id]: manifest[target.attraction_id] } });
  const kept = withCurated.entries.find((candidate) => candidate.catalogId === curated.attraction_id);
  assert.equal(kept.fill.description, curated.description);
  assert.equal(kept.fill.descriptionSource, undefined);
});

function captureUpdate(existing, entry) {
  const original = Attraction.updateOne;
  let update;
  Attraction.updateOne = (filter, changes) => {
    update = changes;
    return { exec: async () => ({}) };
  };
  try {
    repository.updateCatalogEntry(existing, { names: [existing.name], refresh: {}, catalogId: 'A1', ...entry });
  } finally {
    Attraction.updateOne = original;
  }
  return update;
}

const CREDIT = { name: 'Wikipedia', title: 'Ritigala', license: 'CC BY-SA 4.0' };

test('a fetched description replaces a sample and brings its credit', () => {
  const update = captureUpdate(
    { _id: 'x', name: 'Ritigala', description: 'Sample description: …', sampleFields: ['description'] },
    { fill: { name: 'Ritigala', description: LEAD, descriptionSource: CREDIT } },
  );
  assert.equal(update.$set.description, LEAD);
  assert.deepEqual(update.$set.descriptionSource, CREDIT);
  assert.equal(update.$unset.sampleFields, 1);
});

test('a credit is never attached to curated text, and curated text replaces fetched text', () => {
  const kept = captureUpdate(
    { _id: 'x', name: 'Ritigala', description: 'Curated text.' },
    { fill: { name: 'Ritigala', description: LEAD, descriptionSource: CREDIT } },
  );
  assert.equal(kept.$set.description, undefined);
  assert.equal(kept.$set.descriptionSource, undefined);
  const curated = captureUpdate(
    { _id: 'x', name: 'Ritigala', description: LEAD, descriptionSource: CREDIT },
    { fill: { name: 'Ritigala', description: 'Curated text.' } },
  );
  assert.equal(curated.$set.description, 'Curated text.');
  assert.equal(curated.$unset.descriptionSource, 1);
});
