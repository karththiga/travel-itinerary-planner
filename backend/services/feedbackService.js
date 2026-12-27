// Recommendation feedback → training labels for the relevance model (REC-04).
// select (kept when creating a route), bookmark and like are positive; remove and dislike are
// negative. like and dislike are the explicit thumbs on each suggestion; the others are implicit.
const { createHash } = require('node:crypto');
const feedback = require('../repositories/feedbackRepository');
const auth = require('./authService');
const attractions = require('../repositories/attractionRepository');
const { readPreferences } = require('./recommendationService');

// Label per action. `visited` (already been there) and `similar` (too like other suggestions)
// are thumbs-down reasons that say nothing about relevance, so they have no label: they are
// stored, and keep a later `select` from relabelling the card, but give no training row.
const ACTIONS = { select: 1, bookmark: 1, like: 1, remove: 0, dislike: 0, visited: null, similar: null };
const MAX_EVENTS = 12;
const objectId = (value) => typeof value === 'string' && /^[a-f0-9]{24}$/i.test(value);

// Body: { sessionId, preferences, events: [{ attractionId, action }] }. Returns null when invalid.
function readFeedback(body) {
  const { sessionId, preferences, events } = body ?? {};
  const parsed = readPreferences(preferences);
  if (typeof sessionId !== 'string' || !/^[A-Za-z0-9-]{8,64}$/.test(sessionId) || !parsed ||
      !Array.isArray(events) || events.length < 1 || events.length > MAX_EVENTS ||
      !events.every((event) => objectId(event?.attractionId) && Object.hasOwn(ACTIONS, event?.action))) {
    return null;
  }
  const { interests, tripDays, budget, groupType, transport, groupSize } = parsed;
  return {
    sessionId,
    preferences: { interests, tripDays, budget, groupType, transport, ...(groupSize !== undefined && { groupSize }) },
    events: events.map(({ attractionId, action }) => ({ attractionId, action })),
  };
}

// One-way pseudonym for an account: the same person always gets the same id, and the export
// carries no account id, email or name.
function participantId(userId) {
  return `p-${createHash('sha256').update(`explorelanka-feedback:${userId}`).digest('hex').slice(0, 16)}`;
}

// The pseudonym of the signed-in user, or null when the request has no valid session.
async function participantFor(token) {
  const userId = await auth.optionalUserId(token);
  return userId ? participantId(String(userId)) : null;
}

async function record({ sessionId, preferences, events, participant }) {
  const known = new Set((await attractions.listByIds(events.map((event) => event.attractionId)))
    .map((attraction) => String(attraction._id)));
  const valid = events.filter((event) => known.has(event.attractionId));
  if (valid.length) {
    await feedback.record(valid.map(({ attractionId, action }) => ({
      sessionId, ...(participant && { participant }), attraction: attractionId, action, preferences,
    })));
  }
  return valid.length;
}

// One label per session and attraction: the latest action wins, so a bookmark followed by a
// removal counts as not relevant. The exception is `select`, which the app sends for every card
// still listed when a route is created: it never replaces an earlier action of the same session,
// so a thumbs-down kept on the list stays not relevant. Labels are grouped by participant when
// known, so training keeps all of one person's sessions in the same split; otherwise by session.
function toTrainingRows(events) {
  const latest = new Map();
  for (const event of events) {
    const key = `${event.sessionId}:${event.attraction}`;
    if (event.action === 'select' && latest.has(key)) continue;
    latest.set(key, event);
  }
  return [...latest.values()].filter((event) => ACTIONS[event.action] !== null).map((event) => ({
    travellerId: event.participant ?? event.sessionId,
    attractionId: String(event.attraction),
    preferences: event.preferences,
    label: ACTIONS[event.action],
  }));
}

module.exports = { readFeedback, participantId, participantFor, record, toTrainingRows, ACTIONS };
