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

test('anchor places are checked, resolved from the catalogue and sent for the location features', async (t) => {
  const beach = place(3, { category: 'Beach', latitude: 6.0, longitude: 80.2, district: 'Galle' });
  t.mock.method(repository, 'list', async () => [...CATALOG.slice(0, 2), beach]);
  const prefs = service.readPreferences({
    interests: ['Religious'], tripDays: 1, budget: 10000, groupType: 'Couple', transport: 'Car',
    anchors: [id(3), id(3), id(9)],
  });
  assert.deepEqual(prefs.anchors, [id(3), id(9)], 'duplicates are dropped');
  const client = stubClient(({ candidates }) => ({
    items: candidates.map((candidate) => ({ id: candidate.id, score: 0.5, reasons: [] })), stages: { relevance: 'sbert' },
  }));
  await service.recommend(prefs, { client });
  // The beach is not a candidate for Religious, but it still anchors the trip; the unknown id is skipped.
  assert.deepEqual(client.calls[0].body.preferences.anchors,
    [{ id: id(3), latitude: 6.0, longitude: 80.2, district: 'Galle' }]);

  const base = { interests: ['Religious'], tripDays: 1, budget: 10000, groupType: 'Couple', transport: 'Car' };
  assert.equal(service.readPreferences({ ...base, anchors: ['not-an-id'] }), null);
  assert.equal(service.readPreferences({ ...base, anchors: Array.from({ length: 51 }, (_, n) => id(n + 1)) }), null);
  assert.deepEqual(service.readPreferences(base).anchors, []);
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

test('an exposure-fair selection from the service sets the shortlist and its order', async (t) => {
  t.mock.method(repository, 'list', async () => CATALOG);
  const client = stubClient(({ candidates }) => ({
    items: candidates.map((candidate) => ({ id: candidate.id, score: 0.5, reasons: [] })),
    ordered: true,
    selection: [{ id: id(1), exposure: 0.8, lesserKnown: true }, { id: id(2), exposure: 0.6, lesserKnown: false }],
    stages: { relevance: 'sbert', exposure: 'plackett-luce', diversity: 'map-elites' },
    exposure: { policy: { temperature: 0.02, boost: 0.01, lesserKnownRatio: 1.1, ndcg: 0.95, targetMet: true } },
    diversity: { cellsFilled: 9, chosen: { quality: 0.9, categoryDiversity: 0.5, spread: 0.2, cell: [3, 1] } },
  }));
  const result = await service.recommend({ ...PREFS, previous: [id(2)] }, { client });
  assert.equal(result.order, 'map-elites');
  assert.equal(result.diversity.cellsFilled, 9);
  assert.deepEqual(result.recommendations.map((item) => String(item.attraction._id)), [id(1), id(2)]);
  assert.equal(result.recommendations[0].exposure, 0.8);
  assert.equal(result.exposure.policy.targetMet, true);
  const [{ body }] = client.calls;
  assert.equal(body.limit, 3, 'a one-day trip shows up to three places');
  assert.deepEqual(body.previous, [id(2)]);
  assert.ok(Number.isInteger(body.seed));
  assert.deepEqual(body.candidates[0].matches, ['Religious']);
  assert.equal(body.candidates[0].latitude, 7, 'coordinates let the service estimate travel time');
});

test('an invalid selection falls back to MMR with the service scores', async (t) => {
  t.mock.method(repository, 'list', async () => CATALOG);
  const items = (candidates) => candidates.map((candidate) => ({ id: candidate.id, score: candidate.id === id(2) ? 0.9 : 0.1 }));
  const answers = [
    (candidates) => ({ items: items(candidates), ordered: true, selection: [{ id: id(1) }] }),
    (candidates) => ({ items: items(candidates), ordered: true, selection: [{ id: id(1) }, { id: id(1) }] }),
    (candidates) => ({ items: items(candidates), ordered: true, selection: [{ id: id(1) }, { id: id(3) }] }),
  ];
  for (const answer of answers) {
    const result = await service.recommend(PREFS, { client: stubClient(({ candidates }) => answer(candidates)) });
    assert.equal(result.order, 'mmr');
    assert.equal(String(result.recommendations[0].attraction._id), id(2));
  }
});

test('the diversity mode comes from INTELLIGENCE_DIVERSITY and defaults to fair MAP-Elites', () => {
  assert.equal(service.diversityMode({}), 'fair-map-elites');
  assert.equal(service.diversityMode({ INTELLIGENCE_DIVERSITY: 'map-elites' }), 'map-elites');
  assert.equal(service.diversityMode({ INTELLIGENCE_DIVERSITY: '0' }), 'off');
  assert.equal(service.diversityMode({ INTELLIGENCE_DIVERSITY: 'Fair-Map-Elites' }), 'fair-map-elites');
  assert.equal(service.diversityMode({ INTELLIGENCE_DIVERSITY: 'feasible' }), 'feasible');
  assert.equal(service.diversityMode({ INTELLIGENCE_DIVERSITY: 'nonsense' }), 'fair-map-elites');
});
