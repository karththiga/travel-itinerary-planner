// Recommendation feedback → training labels for the relevance model (REC-04).
// select (kept when creating a route) and bookmark are positive; remove is negative.
const feedback = require('../repositories/feedbackRepository');
const attractions = require('../repositories/attractionRepository');
const { readPreferences } = require('./recommendationService');

const ACTIONS = { select: 1, bookmark: 1, remove: 0 };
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
  const { interests, tripDays, budget, groupType, transport } = parsed;
  return {
    sessionId,
    preferences: { interests, tripDays, budget, groupType, transport },
    events: events.map(({ attractionId, action }) => ({ attractionId, action })),
  };
}

async function record({ sessionId, preferences, events }) {
  const known = new Set((await attractions.listByIds(events.map((event) => event.attractionId)))
    .map((attraction) => String(attraction._id)));
  const valid = events.filter((event) => known.has(event.attractionId));
  if (valid.length) {
    await feedback.record(valid.map(({ attractionId, action }) => ({
      sessionId, attraction: attractionId, action, preferences,
    })));
  }
  return valid.length;
}

// One label per session and attraction: the latest action wins, so a bookmark followed by a
// removal counts as not relevant.
function toTrainingRows(events) {
  const latest = new Map();
  for (const event of events) latest.set(`${event.sessionId}:${event.attraction}`, event);
  return [...latest.values()].map((event) => ({
    travellerId: event.sessionId,
    attractionId: String(event.attraction),
    preferences: event.preferences,
    label: ACTIONS[event.action],
  }));
}

module.exports = { readFeedback, record, toTrainingRows, ACTIONS };
