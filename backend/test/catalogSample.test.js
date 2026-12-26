const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const {
  parseCsv, parseBestMonths, mapRow, mapLesserKnownRow, lesserKnownId, planEntries,
} = require('../services/attractionCatalogImportService');
const { buildReference, sampleFor } = require('../services/catalogSampleService');
const Attraction = require('../models/Attraction');
const repository = require('../repositories/attractionRepository');

const read = (file) => parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', file), 'utf8'));
const coreRows = read('attractions.csv');
const lesserRows = read('lesser_known_candidates_cleaned.csv');
const defined = (fields) => Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== undefined));

test('best months parse month ranges, wrap the year end, and ignore other text', () => {
  assert.deepEqual(parseBestMonths('January to April'), [1, 2, 3, 4]);
  assert.deepEqual(parseBestMonths('December to March (dry season, less humid)'), [12, 1, 2, 3]);
  assert.deepEqual(parseBestMonths('November to April'), [11, 12, 1, 2, 3, 4]);
  assert.equal(parseBestMonths(''), undefined);
  assert.equal(parseBestMonths('Feb-Sept'), undefined);
});

test('core rows carry province, rating, season, budget, and planner interests', () => {
  const { fill } = mapRow(coreRows.find((row) => row.attraction_id === 'A001'));
  assert.equal(fill.province, 'North Central Province');
  assert.equal(fill.avgRating, 4.302);
  assert.deepEqual(fill.bestMonths, [2, 3, 4]);
  assert.equal(fill.bestTimeNote, 'February to April');
  assert.deepEqual(fill.interests, ['History', 'Culture', 'Religious']);
  assert.equal(fill.budgetUsdLow, 25);
  assert.equal(fill.catalogSource, 'core');
});

test('lesser-known rows split the district, use a stable id, and keep the real review count', () => {
  const row = lesserRows.find((candidate) => candidate.Destination === 'Moon plains');
  const entry = mapLesserKnownRow(row);
  assert.equal(entry.fill.district, 'Nuwara Eliya');
  assert.equal(entry.fill.location, 'Hatton area');
  assert.equal(entry.fill.popularityScore, 769);
  assert.equal(entry.fill.catalogSource, 'lesser-known');
  assert.match(entry.catalogId, /^L[0-9A-F]{6}$/);
  assert.equal(entry.catalogId, lesserKnownId('moon  PLAINS'));
});

test('only new candidates are imported and the rest are reported with a reason', () => {
  const { entries, skipped } = planEntries(coreRows, { lesserKnownRows: lesserRows });
  const counts = lesserRows.reduce((all, row) => ({ ...all, [row.status]: (all[row.status] ?? 0) + 1 }), {});
  assert.equal(entries.length, coreRows.length + counts.new);
  assert.equal(skipped.length, lesserRows.length - counts.new);
  assert.ok(skipped.some((line) => /already in the catalog as A026/.test(line)));
  assert.equal(new Set(entries.map((entry) => entry.catalogId)).size, entries.length, 'catalog ids are unique');
});

test('every planned record is valid once samples fill the gaps, and samples never include fees', () => {
  const { entries } = planEntries(coreRows, { lesserKnownRows: lesserRows });
  for (const entry of entries) {
    const error = new Attraction({ ...defined(entry.sample), ...defined(entry.fill), ...defined(entry.refresh) })
      .validateSync();
    assert.equal(error, undefined, `${entry.catalogId}: ${error?.message}`);
    for (const field of ['entryFee', 'localEntryFee', 'freeAdmission', 'entryFeeNote']) {
      assert.equal(entry.sample[field], undefined, `${entry.catalogId} does not sample ${field}`);
    }
    for (const field of Object.keys(entry.sample)) {
      const real = { ...entry.fill, ...entry.refresh }[field];
      assert.ok(real == null || real === '', `${entry.catalogId} samples only missing ${field}`);
    }
  }
});

test('samples come from the core catalog: district centroid, category medians, province season', () => {
  const core = coreRows.map((row) => mapRow(row));
  const reference = buildReference(core);
  const entry = mapLesserKnownRow(lesserRows.find((row) => row.Destination === 'Bambarakiri ella'));
  entry.fill.province = reference.districts.get('Matale').province;
  const { values } = sampleFor(entry, reference);

  const matale = core.filter((item) => item.fill.district === 'Matale');
  const centroid = matale.reduce((sum, item) => sum + item.fill.latitude, 0) / matale.length;
  assert.ok(Math.abs(values.latitude - centroid) <= 0.036, 'latitude stays near the district centroid');
  assert.deepEqual(sampleFor(entry, reference).values, values, 'samples are deterministic');

  const waterfalls = core.filter((item) => item.categoryKey === 'waterfall')
    .map((item) => item.fill.estimatedVisitDuration).sort((a, b) => a - b);
  assert.ok(values.estimatedVisitDuration >= waterfalls[0] && values.estimatedVisitDuration <= waterfalls.at(-1));
  assert.ok(values.bestMonths.length > 0);
  assert.match(values.description, /^Sample description: a lesser-known waterfall in Matale District/);
});

function captureUpdate(existing, entry) {
  const original = Attraction.updateOne;
  let update;
  Attraction.updateOne = (filter, changes) => {
    update = changes;
    return { exec: async () => ({}) };
  };
  try {
    repository.updateCatalogEntry(existing, { names: [existing.name], refresh: {}, ...entry });
  } finally {
    Attraction.updateOne = original;
  }
  return update;
}

test('sample values fill empty fields and are listed, but never overwrite real values', () => {
  const update = captureUpdate(
    { _id: 'x', name: 'Example', avgRating: 4.6 },
    { catalogId: 'L000001', fill: { name: 'Example' }, sample: { avgRating: 4, latitude: 7.1 } },
  );
  assert.equal(update.$set.avgRating, undefined, 'a real rating stays');
  assert.equal(update.$set.latitude, 7.1);
  assert.deepEqual(update.$set.sampleFields, ['latitude']);
});

test('real values replace sampled placeholders and drop them from sampleFields', () => {
  const existing = {
    _id: 'x', name: 'Example', latitude: 7.1, longitude: 80.1, description: 'Sample description', sampleFields: ['description', 'latitude', 'longitude'],
  };
  const update = captureUpdate(existing, {
    catalogId: 'L000001',
    fill: { name: 'Example', latitude: 7.25, longitude: 80.3 },
    sample: { description: 'Sample description (refreshed)' },
  });
  assert.equal(update.$set.latitude, 7.25);
  assert.equal(update.$set.longitude, 80.3);
  assert.equal(update.$set.description, 'Sample description (refreshed)', 'remaining samples are refreshed');
  assert.deepEqual(update.$set.sampleFields, ['description']);

  const cleaned = captureUpdate({ ...existing, sampleFields: ['latitude'] }, {
    catalogId: 'L000001', fill: { name: 'Example', latitude: 7.25 },
  });
  assert.deepEqual(cleaned.$unset.sampleFields, 1, 'the list is removed once nothing is sampled');
});

test('a pinned catalog_id keeps a renamed lesser-known row on its attraction and renames it', () => {
  const row = { Destination: 'Historical Mansion Museum', District: 'Galle', status: 'new', category: 'museum',
    catalog_id: lesserKnownId('Historical Mansion Meseum') };
  const entry = mapLesserKnownRow(row);
  assert.equal(entry.catalogId, lesserKnownId('Historical Mansion Meseum'));
  assert.equal(entry.rename, true);
  const update = captureUpdate({ _id: 'x', name: 'Historical Mansion Meseum' }, entry);
  assert.equal(update.$set.name, 'Historical Mansion Museum');
  assert.equal(captureUpdate({ _id: 'x', name: 'Curated' }, mapLesserKnownRow({ ...row, catalog_id: '' }))
    .$set.name, undefined, 'without a pinned id the name is kept');
  assert.throws(() => mapLesserKnownRow({ ...row, catalog_id: 'X1' }), /expected L and 6 hex digits/);
});


test('a row whose coordinates come from a reviewed lookup replaces the stored coordinates', () => {
  const row = { ...coreRows.find((candidate) => candidate.attraction_id === 'A049'), coord_source_id: 'openstreetmap' };
  const reviewed = {
    A049: { name: 'National Zoological Gardens', latitude: 6.857174, longitude: 79.874203, source: 'OpenStreetMap',
      ref: 'way/48893708', url: 'https://www.openstreetmap.org/way/48893708', license: 'ODbL 1.0',
      licenseUrl: 'https://opendatacommons.org/licenses/odbl/1-0/' },
  };
  const [entry] = planEntries([row], { coordinates: reviewed }).entries;
  assert.equal(entry.replaceCoordinates, true);
  assert.equal(entry.fill.latitude, 6.857174);
  const update = captureUpdate({ _id: 'x', name: row.Location_Name, latitude: 6.85, longitude: 79.87 }, entry);
  assert.equal(update.$set.latitude, 6.857174);
  assert.equal(update.$set.coordinateSource.name, 'OpenStreetMap');
  const missing = planEntries([row], { coordinates: {} });
  assert.deepEqual(missing.uncredited, ['A049'], 'without its reviewed entry the row is reported');
  assert.equal(missing.entries[0].replaceCoordinates, undefined);
  const [kept] = planEntries([{ ...row, coord_source_id: 'trip-planner' }], { coordinates: reviewed }).entries;
  assert.equal(kept.replaceCoordinates, undefined, 'curated coordinates are kept');
});
