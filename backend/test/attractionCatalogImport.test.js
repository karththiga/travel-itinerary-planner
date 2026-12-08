const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const {
  parseCsv, parseEntryFee, parseOpeningHours, categoryFor, mapRow,
} = require('../services/attractionCatalogImportService');

test('parseCsv handles quoted commas, doubled quotes, CRLF, and a BOM', () => {
  const rows = parseCsv('﻿a,b\r\n"x, y","say ""hi"""\r\n1,2\n');
  assert.deepEqual(rows, [{ a: 'x, y', b: 'say "hi"' }, { a: '1', b: '2' }]);
});

test('parseCsv rejects rows with the wrong number of fields', () => {
  assert.throws(() => parseCsv('a,b\n1,2,3\n'), /row 2 has 3 fields/);
});

test('Free is confirmed free admission with no fee fields', () => {
  assert.deepEqual(parseEntryFee('Free'), { freeAdmission: true });
});

test('ranges use the upper bound and keep the source text', () => {
  const text = 'Local: 120-150 | Foreign: 6660-8325 (gazetted seasonal base admission; taxes and other charges extra)';
  assert.deepEqual(parseEntryFee(text), {
    freeAdmission: false, entryFee: 8325, localEntryFee: 150, entryFeeNote: text,
  });
});

test('estimated local ranges starting at zero still give an upper bound', () => {
  assert.deepEqual(parseEntryFee('Local: 0-200 (estimated) | Foreign: 9990'), {
    freeAdmission: false, entryFee: 9990, localEntryFee: 200, entryFeeNote: 'Local: 0-200 (estimated) | Foreign: 9990',
  });
});

test('extra costs in the note do not change the admission amount', () => {
  const fee = parseEntryFee('Local: 120-150 | Foreign: 6660-8325 (park base admission; estimated jeep 15000-30000 per group extra)');
  assert.equal(fee.entryFee, 8325);
  assert.equal(fee.localEntryFee, 150);
});

test('per-boat prices and unconfirmed fees are kept only as a note', () => {
  const boat = parseEntryFee('Local: 25000 per boat | Foreign: 25000 per boat + 3330 per adult');
  assert.equal(boat.entryFee, undefined);
  assert.equal(boat.localEntryFee, undefined);
  assert.equal(boat.freeAdmission, false);
  assert.match(boat.entryFeeNote, /per boat/);
  const unconfirmed = parseEntryFee('Local: 0-1000 | Foreign: 0-3000 (estimated allowance; public access unconfirmed)');
  assert.equal(unconfirmed.entryFee, undefined);
  assert.equal(unconfirmed.localEntryFee, undefined);
});

test('opening hours split into opening and closing times', () => {
  assert.deepEqual(parseOpeningHours('00:00-23:59'), { openingTime: '00:00', closingTime: '23:59' });
  assert.deepEqual(parseOpeningHours('25:00-26:00'), {});
  assert.deepEqual(parseOpeningHours(''), {});
});

test('categories use recommendation words', () => {
  assert.equal(categoryFor({ category: 'historical', Location_Type: 'Religious Sites', interests: 'history|culture' }),
    'History • Religious • Culture');
  assert.equal(categoryFor({ category: 'beach', Location_Type: 'Beaches', interests: 'beaches|adventure' }),
    'Beach • Adventure');
  assert.equal(categoryFor({ category: 'tea/farm', Location_Type: '', interests: '' }), 'Tea • Farm');
});

test('every row in the bundled catalog maps to a valid attraction', () => {
  const Attraction = require('../models/Attraction');
  const csv = fs.readFileSync(path.join(__dirname, '..', 'data', 'attractions.csv'), 'utf8');
  const rows = parseCsv(csv);
  assert.equal(rows.length, 185);
  for (const row of rows) {
    const { fill, refresh } = mapRow(row);
    const error = new Attraction({ ...fill, ...refresh }).validateSync();
    assert.equal(error, undefined, `${row.attraction_id}: ${error?.message}`);
    if (row.attraction_id === 'X109') {
      assert.equal(refresh.openingTime, undefined, 'Kankesanthurai Beach has unspecified hours');
      assert.equal(refresh.closingTime, undefined, 'Kankesanthurai Beach has unspecified hours');
    } else {
      assert.ok(refresh.openingTime && refresh.closingTime, `${row.attraction_id} has hours`);
    }
    assert.ok(refresh.freeAdmission === true || refresh.entryFeeNote, `${row.attraction_id} has admission`);
  }
});

test('text after the bracketed qualifier does not hide the amount', () => {
  const fee = parseEntryFee('Local: 120-150 | Foreign: 6660-8325 (gazetted seasonal base admission; taxes and other charges extra); shared Horton Plains ticket');
  assert.equal(fee.entryFee, 8325);
  assert.equal(fee.localEntryFee, 150);
});

test('the import rejects missing, blank, and out-of-range coordinates', () => {
  const row = { attraction_id: 'A001', Location_Name: 'Example', District: 'Colombo', interests: '' };
  for (const coords of [
    { latitude: '', longitude: '79.86' },
    { latitude: '6.93', longitude: ' ' },
    { latitude: undefined, longitude: '79.86' },
    { latitude: '91', longitude: '79.86' },
    { latitude: '6.93', longitude: '-181' },
  ]) {
    assert.throws(() => mapRow({ ...row, ...coords }), /A001.*valid coordinates/);
  }
  assert.equal(mapRow({ ...row, latitude: '0', longitude: '0' }).fill.latitude, 0);
});

test('matched_place becomes an alias only on exact matches', () => {
  const rows = parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', 'attractions.csv'), 'utf8'));
  const byId = Object.fromEntries(rows.map((row) => [row.attraction_id, mapRow(row)]));
  assert.equal(byId.A065.fill.aliases, undefined);
  assert.equal(byId.A057.fill.aliases, undefined);
  assert.deepEqual(byId.A066.fill.aliases, ['Sigiriya Rock Fortress']);
});

test('photos from the manifest map to a served path with their credit', () => {
  const row = parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', 'attractions.csv'), 'utf8'))[0];
  const photos = {
    [row.attraction_id]: {
      file: `${row.attraction_id}.jpg`, author: 'A. Photographer', license: 'CC BY-SA 4.0',
      licenseUrl: 'https://creativecommons.org/licenses/by-sa/4.0', sourceUrl: 'https://commons.wikimedia.org/wiki/File:X.jpg', caption: 'Nearby coastline',
    },
  };
  assert.deepEqual(mapRow(row, photos).refresh.photo, {
    url: `/images/attractions/${row.attraction_id}.jpg`, author: 'A. Photographer', license: 'CC BY-SA 4.0',
    licenseUrl: 'https://creativecommons.org/licenses/by-sa/4.0', sourceUrl: 'https://commons.wikimedia.org/wiki/File:X.jpg', caption: 'Nearby coastline',
  });
  assert.equal(mapRow(row, {}).refresh.photo, undefined);
  assert.equal(mapRow(row, { [row.attraction_id]: { file: 'x.jpg' } }).refresh.photo, undefined, 'credit is required');
});

test('the API serves attraction photos and nothing outside the images folder', async () => {
  const app = require('../app');
  const server = app.listen(0);
  try {
    const base = `http://127.0.0.1:${server.address().port}`;
    const dir = path.join(__dirname, '..', 'public', 'images', 'attractions');
    const sample = fs.existsSync(dir) && fs.readdirSync(dir).find((file) => file.endsWith('.jpg'));
    if (sample) {
      const response = await fetch(`${base}/images/attractions/${sample}`);
      assert.equal(response.status, 200);
      assert.equal(response.headers.get('content-type'), 'image/jpeg');
    }
    const escape = await fetch(`${base}/images/..%2f..%2fpackage.json`);
    assert.equal(escape.status, 404);
  } finally {
    server.close();
  }
});

test('catalog photo entries have an attraction, a local image and attribution', () => {
  const data = path.join(__dirname, '..', 'data');
  const manifest = JSON.parse(fs.readFileSync(path.join(data, 'attractionPhotos.json'), 'utf8'));
  const rows = parseCsv(fs.readFileSync(path.join(data, 'attractions.csv'), 'utf8'));
  const catalogIds = new Set(rows.map((row) => row.attraction_id));
  for (const [id, photo] of Object.entries(manifest)) {
    assert.ok(catalogIds.has(id), `Unknown attraction ${id}`);
    assert.match(photo.file, /^[\w.-]+\.jpg$/);
    assert.ok(photo.author && photo.license && photo.sourceUrl, `Incomplete attribution for ${id}`);
    assert.ok(fs.statSync(path.join(__dirname, '..', 'public', 'images', 'attractions', photo.file)).size > 0);
  }
});
