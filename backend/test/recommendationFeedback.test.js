const test = require('node:test');
const assert = require('node:assert/strict');

const feedbackService = require('../services/feedbackService');
const feedbackRepository = require('../repositories/feedbackRepository');
const attractionRepository = require('../repositories/attractionRepository');

const A = 'a'.repeat(24);
const B = 'b'.repeat(24);
const preferences = { interests: ['Nature'], tripDays: 2, budget: 30000, groupType: 'Solo', transport: 'Walking' };
const body = { sessionId: 'session-1234', preferences, events: [{ attractionId: A, action: 'bookmark' }] };

test('feedback needs a session, valid preferences, and known actions', () => {
  assert.deepEqual(feedbackService.readFeedback(body), body);
  for (const bad of [
    { ...body, sessionId: 'short' },
    { ...body, preferences: { ...preferences, interests: ['Nightlife'] } },
    { ...body, events: [] },
    { ...body, events: [{ attractionId: A, action: 'like' }] },
    { ...body, events: [{ attractionId: 'nope', action: 'remove' }] },
    { ...body, events: Array.from({ length: 13 }, () => ({ attractionId: A, action: 'select' })) },
  ]) {
    assert.equal(feedbackService.readFeedback(bad), null);
  }
});

test('only attractions in the catalog are recorded', async (t) => {
  t.mock.method(attractionRepository, 'listByIds', async () => [{ _id: A }]);
  const saved = t.mock.method(feedbackRepository, 'record', async () => []);
  const count = await feedbackService.record({ ...body, events: [{ attractionId: A, action: 'select' }, { attractionId: B, action: 'remove' }] });
  assert.equal(count, 1);
  assert.deepEqual(saved.mock.calls[0].arguments[0], [{ sessionId: 'session-1234', attraction: A, action: 'select', preferences }]);
});

test('the latest action per session and attraction becomes the label', () => {
  const rows = feedbackService.toTrainingRows([
    { sessionId: 's1', attraction: A, action: 'bookmark', preferences },
    { sessionId: 's1', attraction: A, action: 'remove', preferences },
    { sessionId: 's1', attraction: B, action: 'select', preferences },
    { sessionId: 's2', attraction: A, action: 'select', preferences },
  ]);
  assert.deepEqual(rows.map(({ travellerId, attractionId, label }) => [travellerId, attractionId, label]), [
    ['s1', A, 0], ['s1', B, 1], ['s2', A, 1],
  ]);
});
