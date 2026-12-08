const assert = require('node:assert/strict');
const test = require('node:test');
const {
  createIntelligenceClient,
  clientFromEnv,
  IntelligenceUnavailableError,
} = require('../services/intelligenceClient');
const intelligenceService = require('../services/intelligenceService');

function fakeService(handler) {
  const calls = [];
  async function fetchImpl(url, options) {
    calls.push({ url, ...options });
    return handler(url, options);
  }
  return { calls, fetchImpl };
}

const json = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

test('posts JSON to the configured service and returns the payload', async () => {
  const service = fakeService(() => json(200, { scores: [0.4] }));
  const client = createIntelligenceClient({ baseUrl: 'http://ai.test/', fetchImpl: service.fetchImpl });
  const result = await client.post('/relevance/score', { candidates: ['a'] });
  assert.deepEqual(result, { scores: [0.4] });
  assert.equal(service.calls[0].url, 'http://ai.test/relevance/score');
  assert.equal(service.calls[0].method, 'POST');
  assert.equal(service.calls[0].headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(service.calls[0].body), { candidates: ['a'] });
});

test('maps network failures, error statuses and non-JSON bodies to IntelligenceUnavailableError', async () => {
  const failures = [
    () => { throw new TypeError('fetch failed'); },
    () => json(500, { detail: 'boom' }),
    () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('bad json'); } }),
  ];
  for (const handler of failures) {
    const client = createIntelligenceClient({ baseUrl: 'http://ai.test', fetchImpl: fakeService(handler).fetchImpl });
    await assert.rejects(client.get('/health'), IntelligenceUnavailableError);
  }
});

test('clientFromEnv returns null without INTELLIGENCE_URL so callers fall back', () => {
  assert.equal(clientFromEnv({}), null);
  assert.ok(clientFromEnv({ INTELLIGENCE_URL: 'http://localhost:8001' }));
});

test('status reports unconfigured, available and unreachable services', async () => {
  assert.deepEqual(await intelligenceService.status({ client: null }), { configured: false, available: false });

  const up = createIntelligenceClient({
    baseUrl: 'http://ai.test',
    fetchImpl: fakeService(() => json(200, { status: 'ok', version: '0.1.0', components: {} })).fetchImpl,
  });
  assert.deepEqual(await intelligenceService.status({ client: up }), {
    configured: true, available: true, version: '0.1.0', components: {},
  });

  const down = createIntelligenceClient({
    baseUrl: 'http://ai.test',
    fetchImpl: fakeService(() => { throw new TypeError('ECONNREFUSED'); }).fetchImpl,
  });
  assert.deepEqual(await intelligenceService.status({ client: down }), { configured: true, available: false });
});
