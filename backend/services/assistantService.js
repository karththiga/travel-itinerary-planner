// Travel assistant (ASSIST-01): questions and recommendation explanations, answered by the
// intelligence service with retrieval-augmented generation on a local Ollama model.
// Express validates input, adds the trip's weather forecast (Open-Meteo), and keeps explanations
// working without the service by building them from the recommendation reasons.

const attractionRepository = require('../repositories/attractionRepository');
const recommendationService = require('./recommendationService');
const weatherService = require('./weatherService');
const { clientFromEnv, IntelligenceUnavailableError } = require('./intelligenceClient');

const MAX_HISTORY = 12;
const MAX_TRIP_DAYS = 60;
const MAX_STOPS = 100;
const ID = /^[a-f0-9]{24}$/i;

class AssistantUnavailableError extends Error {
  constructor(message = 'The travel assistant is unavailable right now.') {
    super(message);
    this.name = 'AssistantUnavailableError';
  }
}

// A local model can take tens of seconds, so assistant calls get a longer budget than ranking.
function assistantClient(env = process.env) {
  return clientFromEnv(env, globalThis.fetch, { timeoutMs: Number(env.ASSISTANT_TIMEOUT_MS) || 90000 });
}

const text = (value, max) => (typeof value === 'string' && value.trim().length >= 1 && value.length <= max
  ? value.trim() : null);

const strings = (value, maxItems, maxLength) => (Array.isArray(value) && value.length <= maxItems &&
  value.every((item) => typeof item === 'string' && item.length <= maxLength) ? value : null);

// { question, history?, trip?: { preferences, days: [[attractionId]] } } or null when invalid.
function readChat(body) {
  const question = text(body?.question, 500);
  if (!question) return null;
  const history = body.history ?? [];
  if (!Array.isArray(history) || history.length > MAX_HISTORY || !history.every((message) =>
    ['user', 'assistant'].includes(message?.role) && text(message.content, 2000))) return null;
  let trip = null;
  if (body.trip !== undefined && body.trip !== null) {
    const preferences = recommendationService.readPreferences(body.trip.preferences);
    const days = body.trip.days ?? [];
    if (!preferences || !Array.isArray(days) || days.length > MAX_TRIP_DAYS ||
        !days.every((day) => Array.isArray(day) && day.every((id) => typeof id === 'string' && ID.test(id))) ||
        days.flat().length > MAX_STOPS) return null;
    trip = { preferences, days };
  }
  return {
    question,
    history: history.map(({ role, content }) => ({ role, content: content.trim() })),
    trip,
  };
}

// { attractionId, name?, preferences?, reasons, notes, discovery } or null when invalid.
function readExplain(body) {
  if (typeof body?.attractionId !== 'string' || !ID.test(body.attractionId)) return null;
  const reasons = strings(body.reasons ?? [], 12, 200);
  const notes = strings(body.notes ?? [], 12, 200);
  const name = body.name === undefined ? undefined : text(body.name, 200);
  if (!reasons || !notes || name === null) return null;
  const preferences = body.preferences === undefined ? null : recommendationService.readPreferences(body.preferences);
  if (body.preferences !== undefined && !preferences) return null;
  return { attractionId: body.attractionId, name, preferences, reasons, notes, discovery: body.discovery === true };
}

async function tripPayload(trip, { weather }) {
  const { preferences, days } = trip;
  const ids = [...new Set(days.flat())];
  const places = ids.length ? await attractionRepository.listByIds(ids) : [];
  const known = new Set(places.map((place) => String(place._id ?? place.id)));
  const forecast = preferences.startDate && places.length
    ? await weather(preferences, places.map((attraction) => ({ attraction }))) : null;
  return {
    trip: {
      tripDays: preferences.tripDays,
      ...(preferences.startDate && { startDate: preferences.startDate }),
      interests: preferences.interests,
      groupType: preferences.groupType,
      transport: preferences.transport,
      days: days.map((day) => day.filter((id) => known.has(id))),
    },
    ...(forecast && { weather: forecast }),
  };
}

async function chat(input, { client = assistantClient(), weather = weatherService.forTrip } = {}) {
  if (!client) throw new AssistantUnavailableError();
  const body = {
    question: input.question,
    history: input.history,
    ...(input.trip && await tripPayload(input.trip, { weather })),
  };
  try {
    const answer = await client.post('/assistant/chat', body);
    return {
      answer: answer.answer,
      mode: answer.mode,
      sources: answer.sources ?? [],
      unverified: answer.unverified ?? [],
      model: answer.model ?? null,
    };
  } catch (error) {
    if (error instanceof IntelligenceUnavailableError) throw new AssistantUnavailableError();
    throw error;
  }
}

const lowerFirst = (value) => value.charAt(0).toLowerCase() + value.slice(1);

// The same wording as the intelligence service's template, for when the service is down.
function templateExplanation(name, reasons, notes, discovery) {
  const shown = reasons.filter((reason) => !reason.startsWith('Predicted relevance'));
  const used = shown.length ? shown : reasons;
  let explanation = used.length
    ? `${name} was suggested because: ${used.map(lowerFirst).join('; ')}.`
    : `${name} fits the interests and length of your trip.`;
  if (discovery) explanation += ' It is a lesser-known place, included so quieter spots get a fair share of visits.';
  if (notes.length) explanation += ` Note: ${notes.map(lowerFirst).join('; ')}.`;
  return explanation;
}

async function explain(input, { client = assistantClient() } = {}) {
  const { preferences } = input;
  const body = {
    attractionId: input.attractionId,
    ...(input.name && { name: input.name }),
    preferences: preferences ? {
      interests: preferences.interests, tripDays: preferences.tripDays, groupType: preferences.groupType,
      ...(preferences.startDate && { startDate: preferences.startDate }),
    } : {},
    reasons: input.reasons,
    notes: input.notes,
    discovery: input.discovery,
  };
  if (client) {
    try {
      const result = await client.post('/assistant/explain', body);
      return { explanation: result.explanation, mode: result.mode };
    } catch (error) {
      if (!(error instanceof IntelligenceUnavailableError)) throw error;
    }
  }
  return {
    explanation: templateExplanation(input.name ?? 'This place', input.reasons, input.notes, input.discovery),
    mode: 'template',
  };
}

module.exports = { readChat, readExplain, chat, explain, templateExplanation, AssistantUnavailableError };
