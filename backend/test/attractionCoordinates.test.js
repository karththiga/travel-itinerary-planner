const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const sources = require('../services/coordinateSourceService');
const { parseCsv, planEntries } = require('../services/attractionCatalogImportService');
const Attraction = require('../models/Attraction');
const repository = require('../repositories/attractionRepository');

const read = (file) => parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', file), 'utf8'));
const RIVERSTON = { name: 'Riverston', district: 'Matale', districtCentre: { latitude: 7.6, longitude: 80.65 } };

function osm(fields) {
  return sources.fromNominatim({
    name: 'Riverston', lat: '7.5245225', lon: '80.7338588', category: 'tourism', type: 'viewpoint',
    osm_type: 'node', osm_id: 4112028263, address: { state_district: 'Matale District' }, ...fields,
  });
}

test('Nominatim results become candidates with a reference and source district', () => {
  const candidate = osm();
  assert.equal(candidate.ref, 'node/4112028263');
  assert.equal(candidate.url, 'https://www.openstreetmap.org/node/4112028263');
  assert.equal(candidate.district, 'Matale District');
  assert.equal(candidate.kind, 'tourism/viewpoint');
});

test('district names match across spellings', () => {
  assert.equal(sources.sameDistrict('Matale', 'Matale District'), true);
  assert.equal(sources.sameDistrict('Monaragala', 'Moneragala District'), true);
  assert.equal(sources.sameDistrict('Matale', 'Kandy District'), false);
  assert.equal(sources.sameDistrict('Matale', null), null);
});

test('a named attraction in the right district is high confidence; a settlement is medium', () => {
  assert.equal(sources.assess(RIVERSTON, osm()).confidence, 'high');
  assert.equal(sources.assess(RIVERSTON, osm({ category: 'place', type: 'isolated_dwelling' })).confidence, 'medium');
  assert.equal(sources.assess(RIVERSTON, osm({ address: { state_district: 'Badulla District' } })).confidence, 'low');
});

test('unrelated names and places outside Sri Lanka are not candidates', () => {
  assert.equal(sources.assess(RIVERSTON, osm({ name: 'Matale Clock Tower' })), null);
  assert.equal(sources.assess(RIVERSTON, osm({ lat: '13.08', lon: '80.27' })), null);
});

test('without an address district, distance from the district decides', () => {
  const wikidata = sources.fromDescription({ wikidataId: 'Q1', title: 'Riverston', latitude: 7.52, longitude: 80.73 });
  assert.equal(sources.assess(RIVERSTON, wikidata).confidence, 'medium');
  const far = sources.fromDescription({ wikidataId: 'Q1', title: 'Riverston', latitude: 9.6, longitude: 80.0 });
  assert.equal(sources.assess(RIVERSTON, far).confidence, 'low');
});

test('two sources within 2 km raise a medium match to high', () => {
  const settlement = sources.assess(RIVERSTON, osm({ category: 'place', type: 'hamlet' }));
  const wikidata = sources.assess(RIVERSTON,
    sources.fromDescription({ wikidataId: 'Q9', title: 'Riverston', latitude: 7.53, longitude: 80.735 }));
  const match = sources.best([settlement, wikidata]);
  assert.equal(match.confidence, 'high');
  assert.match(match.note, /^agrees with /);
  assert.equal(sources.best([settlement]).confidence, 'medium');
});

test('review rows link to the map and survive the CSV round trip', () => {
  const row = sources.reviewRow({ catalogId: 'L000001', ...RIVERSTON }, sources.assess(RIVERSTON, osm()));
  assert.equal(row.approve, 'yes');
  assert.match(row.map_url, /^https:\/\/www\.openstreetmap\.org\/\?mlat=7\.524523&mlon=80\.733859/);
  const [back] = parseCsv(sources.toReviewCsv([row]));
  assert.equal(back.ref, 'node/4112028263');
  assert.equal(sources.reviewRow({ catalogId: 'L2', ...RIVERSTON }, null).confidence, 'none');
});

test('applying a review validates coordinates and records rejections', () => {
  const base = { name: 'Riverston', title: 'Riverston', url: 'https://www.openstreetmap.org/node/1' };
  const result = sources.applyReview([
    { ...base, approve: 'yes', attraction_id: 'L1', source: 'OpenStreetMap', ref: 'node/1', latitude: '7.52', longitude: '80.73' },
    { ...base, approve: 'yes', attraction_id: 'L2', source: 'OpenStreetMap', ref: 'node/2', latitude: '13.0', longitude: '80.2' },
    { ...base, approve: 'no', attraction_id: 'L3', source: 'OpenStreetMap', ref: 'node/3', latitude: '7.5', longitude: '80.7' },
    { ...base, approve: '', attraction_id: 'L4', source: '', ref: '', latitude: '', longitude: '' },
  ], { retrievedAt: '2026-12-08' });
  assert.deepEqual([result.applied, result.invalid, result.rejected, result.pending], [['L1'], ['L2'], ['L3'], ['L4']]);
  assert.equal(result.manifest.L1.license, 'ODbL 1.0');
  assert.equal(result.manifest.L1.latitude, 7.52);
  assert.deepEqual(result.rejects.L3, ['node/3']);
});

test('the import uses reviewed coordinates instead of samples, never over curated ones', () => {
  const coreRows = read('attractions.csv');
  const lesserKnownRows = read('lesser_known_candidates_cleaned.csv');
  const { entries: before } = planEntries(coreRows, { lesserKnownRows });
  const target = before.find((entry) => entry.sample.latitude !== undefined);
  const core = before.find((entry) => entry.fill.catalogSource === 'core');
  const reviewed = { latitude: 7.52, longitude: 80.73, source: 'OpenStreetMap', ref: 'node/1', url: 'u', license: 'ODbL 1.0' };
  const { entries } = planEntries(coreRows, {
    lesserKnownRows, coordinates: { [target.catalogId]: reviewed, [core.catalogId]: reviewed },
  });
  const located = entries.find((entry) => entry.catalogId === target.catalogId);
  assert.equal(located.fill.latitude, 7.52);
  assert.equal(located.fill.coordinateSource.name, 'OpenStreetMap');
  assert.equal(located.sample.latitude, undefined);
  const kept = entries.find((entry) => entry.catalogId === core.catalogId);
  assert.equal(kept.fill.latitude, core.fill.latitude);
  assert.equal(kept.fill.coordinateSource, undefined);
});

function captureUpdate(existing, entry) {
  const original = Attraction.updateOne;
  let update;
  Attraction.updateOne = (filter, changes) => {
    update = changes;
    return { exec: async () => ({}) };
  };
  try {
    repository.updateCatalogEntry(existing, { names: [existing.name], refresh: {}, catalogId: 'L1', ...entry });
  } finally {
    Attraction.updateOne = original;
  }
  return update;
}

const SOURCE = { name: 'OpenStreetMap', ref: 'node/1', license: 'ODbL 1.0' };

test('reviewed coordinates replace samples with their source, and curated ones replace them later', () => {
  const sampled = captureUpdate(
    { _id: 'x', name: 'Riverston', latitude: 7.6, longitude: 80.6, sampleFields: ['latitude', 'longitude'] },
    { fill: { name: 'Riverston', latitude: 7.52, longitude: 80.73, coordinateSource: SOURCE } },
  );
  assert.deepEqual([sampled.$set.latitude, sampled.$set.longitude], [7.52, 80.73]);
  assert.deepEqual(sampled.$set.coordinateSource, SOURCE);
  assert.equal(sampled.$unset.sampleFields, 1);
  const curated = captureUpdate(
    { _id: 'x', name: 'Riverston', latitude: 7.52, longitude: 80.73, coordinateSource: SOURCE },
    { fill: { name: 'Riverston', latitude: 7.5301, longitude: 80.7331 } },
  );
  assert.equal(curated.$set.latitude, 7.5301);
  assert.equal(curated.$unset.coordinateSource, 1);
  const kept = captureUpdate(
    { _id: 'x', name: 'Riverston', latitude: 7.5301, longitude: 80.7331 },
    { fill: { name: 'Riverston', latitude: 7.52, longitude: 80.73, coordinateSource: SOURCE } },
  );
  assert.equal(kept.$set.latitude, undefined);
  assert.equal(kept.$set.coordinateSource, undefined);
});
