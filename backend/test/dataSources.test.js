const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { parseCsv } = require('../services/attractionCatalogImportService');
const { sourcesById, checkSources, usage, idsOf } = require('../services/dataSourceService');

const sources = sourcesById([
  { source_id: 'a', title: 'A', author: 'x', url: 'u', licence: 'MIT', used_for: 'y' },
  { source_id: 'b', title: 'B', author: 'TODO', url: 'u', licence: 'TODO', used_for: 'y' },
]);

test('source ids are split on semicolons', () => {
  assert.deepEqual(idsOf(' a; b ;'), ['a', 'b']);
  assert.deepEqual(idsOf(undefined), []);
});

test('unknown source ids are reported and sources with TODO fields listed', () => {
  const rows = [{ attraction_id: 'A001', source_ids: 'a;c', coord_source_id: 'b' }];
  const lesser = [{ Destination: 'Somewhere', source_ids: 'd' }];
  assert.deepEqual(checkSources(rows, lesser, sources), { unknown: ['A001: c', 'Somewhere: d'], incomplete: ['b'] });
});

test('the sources list needs its columns and unique ids', () => {
  assert.throws(() => sourcesById([{ source_id: 'a' }]), /needs the columns/);
  assert.throws(() => sourcesById([{ source_id: 'a', title: '', author: '', url: '', licence: '', used_for: '' },
    { source_id: 'a', title: '', author: '', url: '', licence: '', used_for: '' }]), /twice/);
});

test('usage counts rows and coordinates per source once per row', () => {
  const counts = usage([{ source_ids: 'a;a;b', coord_source_id: 'b' }], [{ source_ids: 'a' }]);
  assert.deepEqual(counts.get('a'), { attractions: 2, coordinates: 0 });
  assert.deepEqual(counts.get('b'), { attractions: 1, coordinates: 1 });
});

test('every source id in the project data is listed in sources.csv', () => {
  const read = (name) => parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', name), 'utf8'));
  const { unknown } = checkSources(read('attractions.csv'), read('lesser_known_candidates_cleaned.csv'),
    sourcesById(read('sources.csv')));
  assert.deepEqual(unknown, []);
});
