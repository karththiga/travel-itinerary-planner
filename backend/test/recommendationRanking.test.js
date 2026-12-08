const test = require('node:test');
const assert = require('node:assert/strict');

const repository = require('../repositories/attractionRepository');
const service = require('../services/recommendationService');
const { IntelligenceUnavailableError } = require('../services/intelligenceClient');

const id = (n) => String(n).padStart(24, '0');
const place = (n, fields) => ({
  _id: id(n), name: `Place ${n}`, district: `District ${n}`, latitude: 7, longitude: 80,
  estimatedVisitDuration: 60, popularityScore: 100 * n, ...fields,
});
// Equal tag relevance: both are temples, so tag matching alone breaks the tie by id.
const CATALOG = [
  place(1, { category: 'Temple', description: 'A small shrine.' }),
  place(2, { category: 'Temple', description: 'The sacred relic temple.', sampleFields: ['avgRating'] }),
  place(3, { category: 'Beach' }),
];
const PREFS = service.readPreferences({
  interests: ['Religious'], tripDays: 1, budget: 10000, groupType: 'Couple', transport: 'Car',
});

function stubClient(answer) {
  const calls = [];
  return { calls, post: async (route, body) => { calls.push({ route, body }); return answer(body); } };
}

test('preferences keep group and transport for the ranking call', () => {
  assert.equal(PREFS.groupType, 'Couple');
  assert.equal(PREFS.transport, 'Car');
});

test('scores from the intelligence service decide relevance and add reasons', async (t) => {
  t.mock.method(repository, 'list', async () => CATALOG);
  const client = stubClient(({ candidates }) => ({
    items: candidates.map((candidate) => ({
      id: candidate.id, score: candidate.id === id(2) ? 0.95 : 0.2, reasons: [`why ${candidate.id.at(-1)}`],
    })),
    stages: { relevance: 'sbert' },
  }));
  const result = await service.recommend(PREFS, { client });
  assert.equal(result.relevance, 'sbert');
  assert.equal(String(result.recommendations[0].attraction._id), id(2));
  assert.deepEqual(result.recommendations[0].reasons, ['why 2']);
  assert.equal(result.recommendations[0].relevanceScore, 0.95);

  const [{ route, body }] = client.calls;
  assert.equal(route, '/recommend/rank');
  assert.deepEqual(body.preferences, { interests: ['Religious'], tripDays: 1, budget: 10000, groupType: 'Couple', transport: 'Car' });
  assert.deepEqual(body.candidates.map((candidate) => candidate.id), [id(1), id(2)], 'only eligible places are sent');
  assert.deepEqual(body.candidates[1].sampleFields, ['avgRating']);
  assert.equal('_id' in body.candidates[0], false);
});

test('tag matching is used when the service is unconfigured, down, or incomplete', async (t) => {
  t.mock.method(repository, 'list', async () => CATALOG);
  const down = { post: async () => { throw new IntelligenceUnavailableError('down'); } };
  const partial = stubClient(() => ({ items: [{ id: id(2), score: 0.9 }], stages: { relevance: 'sbert' } }));
  for (const client of [null, down, partial]) {
    const result = await service.recommend(PREFS, { client });
    assert.equal(result.relevance, 'tags');
    assert.equal(String(result.recommendations[0].attraction._id), id(1), 'ties break by id as before');
    assert.equal('reasons' in result.recommendations[0], false);
  }
});

test('unexpected errors from the ranking call are not hidden', async (t) => {
  t.mock.method(repository, 'list', async () => CATALOG);
  const broken = { post: async () => { throw new TypeError('bug'); } };
  await assert.rejects(service.recommend(PREFS, { client: broken }), TypeError);
});
