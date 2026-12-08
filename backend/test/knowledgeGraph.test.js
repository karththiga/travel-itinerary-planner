const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');

const knowledgeGraph = require('../services/knowledgeGraphService');
const repository = require('../repositories/attractionRepository');
const { IntelligenceUnavailableError } = require('../services/intelligenceClient');

const record = {
  _id: 'a'.repeat(24), name: 'Kandy Museum', district: 'Kandy', category: 'Museum • History',
  latitude: 7.29, longitude: 80.64, environment: 'Indoor', province: null, sampleFields: ['bestMonths'],
};

test('graph records use category interests when none were imported and drop empty fields', () => {
  const graph = knowledgeGraph.toGraphRecord(record);
  assert.equal(graph.id, 'a'.repeat(24));
  assert.deepEqual(graph.interests, ['History', 'Culture']);
  assert.equal('province' in graph, false);
  assert.deepEqual(graph.sampleFields, ['bestMonths']);
  assert.deepEqual(knowledgeGraph.toGraphRecord({ ...record, interests: ['Nature'] }).interests, ['Nature']);
});

test('travel times are cut to the catalog ids and ignored when missing', async (t) => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'kg-'));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  const file = path.join(dir, 'car.json');
  await fs.writeFile(file, JSON.stringify({
    attractionIds: ['x', 'y', 'z'], durationsMinutes: [[0, 1, 2], [3, 0, 4], [5, 6, 0]],
  }));
  assert.deepEqual(await knowledgeGraph.readTravelTimes(['z', 'x'], file), {
    attractionIds: ['x', 'z'], durationsMinutes: [[0, 2], [5, 0]],
  });
  assert.equal(await knowledgeGraph.readTravelTimes(['x'], file), undefined);
  assert.equal(await knowledgeGraph.readTravelTimes(['x', 'y'], path.join(dir, 'none.json')), undefined);
});

test('build sends the catalog to the service and reports its stats', async (t) => {
  t.mock.method(repository, 'listForKnowledgeGraph', async () => [record]);
  const calls = [];
  const client = { post: async (route, body) => { calls.push({ route, body }); return { version: 'v1', nodes: {} }; } };
  const result = await knowledgeGraph.build({ client, travelTimesFile: '/nonexistent.json' });
  assert.equal(calls[0].route, '/kg/build');
  assert.equal(calls[0].body.attractions[0].name, 'Kandy Museum');
  assert.equal(calls[0].body.travel, undefined);
  assert.deepEqual(result, { version: 'v1', nodes: {}, attractions: 1, roadTimes: false });
  await assert.rejects(knowledgeGraph.build({ client: null }), IntelligenceUnavailableError);
});

test('context lookups return null when the service is unconfigured or unavailable', async () => {
  const ok = { post: async () => ({ attractions: { a: { district: 'Kandy' } } }) };
  assert.deepEqual(await knowledgeGraph.contextFor(['a'], { month: 2, client: ok }), { a: { district: 'Kandy' } });
  assert.equal(await knowledgeGraph.contextFor(['a'], { client: null }), null);
  const down = { post: async () => { throw new IntelligenceUnavailableError('down'); } };
  assert.equal(await knowledgeGraph.contextFor(['a'], { client: down }), null);
});
