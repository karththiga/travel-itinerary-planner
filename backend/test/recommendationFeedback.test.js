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
    { ...body, events: [{ attractionId: A, action: 'love' }] },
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

test('creating a route does not turn an earlier rating or removal into a relevant label', () => {
  const rows = feedbackService.toTrainingRows([
    { sessionId: 's1', attraction: A, action: 'dislike', preferences },
    { sessionId: 's1', attraction: A, action: 'select', preferences },
    { sessionId: 's1', attraction: B, action: 'like', preferences },
    { sessionId: 's1', attraction: B, action: 'select', preferences },
    { sessionId: 's2', attraction: A, action: 'select', preferences },
    { sessionId: 's2', attraction: A, action: 'dislike', preferences },
  ]);
  assert.deepEqual(rows.map(({ travellerId, attractionId, label }) => [travellerId, attractionId, label]), [
    ['s1', A, 0], ['s1', B, 1], ['s2', A, 0],
  ]);
});

test('already-visited and too-similar ratings are stored but give no relevance label', () => {
  for (const action of ['visited', 'similar']) {
    assert.ok(feedbackService.readFeedback({ ...body, events: [{ attractionId: A, action }] }));
  }
  const rows = feedbackService.toTrainingRows([
    { sessionId: 's1', attraction: A, action: 'visited', preferences },
    { sessionId: 's1', attraction: A, action: 'select', preferences },
    { sessionId: 's1', attraction: B, action: 'similar', preferences },
    { sessionId: 's2', attraction: A, action: 'visited', preferences },
    { sessionId: 's2', attraction: A, action: 'dislike', preferences },
  ]);
  assert.deepEqual(rows.map(({ travellerId, attractionId, label }) => [travellerId, attractionId, label]), [['s2', A, 0]]);
});

const authService = require('../services/authService');
const feedbackController = require('../controllers/feedbackController');

test('feedback keeps the group size and accepts thumbs-up and thumbs-down ratings', () => {
  const sized = { ...body, preferences: { ...preferences, groupSize: 5 } };
  assert.equal(feedbackService.readFeedback(sized).preferences.groupSize, 5);
  assert.equal(feedbackService.readFeedback(body).preferences.groupSize, undefined);
  assert.equal(feedbackService.readFeedback({ ...sized, preferences: { ...preferences, groupSize: 0 } }), null);
  for (const action of ['like', 'dislike']) {
    assert.ok(feedbackService.readFeedback({ ...body, events: [{ attractionId: A, action }] }));
  }
  const rows = feedbackService.toTrainingRows([
    { sessionId: 's1', attraction: A, action: 'like', preferences },
    { sessionId: 's1', attraction: B, action: 'dislike', preferences },
  ]);
  assert.deepEqual(rows.map((row) => row.label), [1, 0]);
});

test('a signed-in account gets a stable pseudonym that does not reveal its id', async (t) => {
  const user = '64b7f0c2a1b2c3d4e5f60718';
  const id = feedbackService.participantId(user);
  assert.match(id, /^p-[a-f0-9]{16}$/);
  assert.equal(feedbackService.participantId(user), id);
  assert.notEqual(feedbackService.participantId('64b7f0c2a1b2c3d4e5f60719'), id);
  assert.ok(!id.includes(user));
  t.mock.method(authService, 'optionalUserId', async (token) => (token === 'valid' ? user : null));
  assert.equal(await feedbackService.participantFor('valid'), id);
  assert.equal(await feedbackService.participantFor('expired'), null);
  assert.equal(await feedbackService.participantFor(undefined), null);
});

test('labels are grouped by participant across sessions, and by session without one', () => {
  const rows = feedbackService.toTrainingRows([
    { sessionId: 's1', participant: 'p-0123456789abcdef', attraction: A, action: 'select', preferences },
    { sessionId: 's2', participant: 'p-0123456789abcdef', attraction: A, action: 'remove', preferences },
    { sessionId: 's3', attraction: B, action: 'like', preferences },
  ]);
  assert.deepEqual(rows.map(({ travellerId, label }) => [travellerId, label]), [
    ['p-0123456789abcdef', 1], ['p-0123456789abcdef', 0], ['s3', 1],
  ]);
});

test('the feedback endpoint records the pseudonym when the request is signed in', async (t) => {
  t.mock.method(attractionRepository, 'listByIds', async () => [{ _id: A }]);
  const saved = t.mock.method(feedbackRepository, 'record', async () => []);
  t.mock.method(authService, 'optionalUserId', async (token) => (token === 'x'.repeat(43) ? 'user-1' : null));
  const respond = () => {
    const res = { status(code) { res.code = code; return res; }, json(data) { res.body = data; return res; } };
    return res;
  };
  const request = (authorization) => ({ body, get: (name) => (name === 'Authorization' ? authorization : undefined) });

  const signedIn = respond();
  await feedbackController.submit(request(`Bearer ${'x'.repeat(43)}`), signedIn);
  assert.equal(signedIn.code, 202);
  assert.equal(saved.mock.calls[0].arguments[0][0].participant, feedbackService.participantId('user-1'));

  await feedbackController.submit(request(undefined), respond());
  assert.ok(!('participant' in saved.mock.calls[1].arguments[0][0]));
});
