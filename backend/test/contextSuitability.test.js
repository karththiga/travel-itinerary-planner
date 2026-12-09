const test = require('node:test');
const assert = require('node:assert/strict');

const repository = require('../repositories/attractionRepository');
const service = require('../services/recommendationService');
const weather = require('../services/weatherService');
const { createOpenMeteoClient, WeatherUnavailableError } = require('../services/openMeteoClient');

const id = (n) => String(n).padStart(24, '0');
const NOW = new Date('2026-12-08T06:00:00Z');
const BASE = { interests: ['Religious'], tripDays: 2, budget: 10000, groupType: 'Couple', transport: 'Car' };

test('start date and group size are optional and validated', () => {
  const today = weather.today();
  assert.equal(service.readPreferences({ ...BASE, startDate: today, groupSize: 3 }).groupSize, 3);
  assert.equal(service.readPreferences({ ...BASE, startDate: today }).startDate, today);
  assert.equal('startDate' in service.readPreferences(BASE), false);
  for (const bad of [{ startDate: '2026-02-30' }, { startDate: '08/12/2026' }, { startDate: '2020-01-01' },
    { startDate: weather.addDays(today, 400) }, { groupSize: 0 }, { groupSize: 51 }, { groupSize: 2.5 }]) {
    assert.equal(service.readPreferences({ ...BASE, ...bad }), null, JSON.stringify(bad));
  }
});

test('admission is counted for the whole group', async (t) => {
  t.mock.method(repository, 'list', async () => [
    { _id: id(1), name: 'A', category: 'Temple', district: 'Kandy', estimatedVisitDuration: 60, entryFee: 3000 },
    { _id: id(2), name: 'B', category: 'Temple', district: 'Kandy', estimatedVisitDuration: 60, entryFee: 6000 },
  ]);
  const couple = await service.recommend(service.readPreferences(BASE), { client: null });
  assert.deepEqual(couple.recommendations.map((item) => item.attraction.name), ['A'], '2 × 6000 exceeds 10000');
  const solo = await service.recommend(service.readPreferences({ ...BASE, groupSize: 1 }), { client: null });
  assert.equal(solo.recommendations.length, 2);
});

test('the forecast window covers only trip days within 16 days', () => {
  assert.deepEqual(weather.forecastWindow('2026-12-10', 3, NOW), { start: '2026-12-10', end: '2026-12-12' });
  assert.deepEqual(weather.forecastWindow('2026-12-20', 10, NOW), { start: '2026-12-20', end: '2026-12-23' });
  assert.equal(weather.forecastWindow('2027-01-15', 3, NOW), null);
  assert.equal(weather.forecastWindow(undefined, 3, NOW), null);
});

test('Open-Meteo answers are parsed per location and failures are typed', async () => {
  let url;
  const client = createOpenMeteoClient({
    fetchImpl: async (requested) => {
      url = new URL(requested);
      return { ok: true, json: async () => [1, 2].map((n) => ({ daily: {
        time: ['2026-12-10'], precipitation_probability_max: [n * 30], precipitation_sum: [n], temperature_2m_max: [28],
      } })) };
    },
  });
  const days = await client.daily([{ latitude: 7.29, longitude: 80.63 }, { latitude: 6.03, longitude: 80.22 }],
    '2026-12-10', '2026-12-10');
  assert.equal(url.searchParams.get('latitude'), '7.2900,6.0300');
  assert.equal(days[1][0].precipitationProbability, 60);
  const failing = createOpenMeteoClient({ fetchImpl: async () => { throw new Error('offline'); } });
  await assert.rejects(failing.daily([{ latitude: 7, longitude: 80 }], '2026-12-10', '2026-12-10'), WeatherUnavailableError);
});

test('weather is fetched once per district, cached, and null when unavailable', async () => {
  weather.clearCache();
  const calls = [];
  const client = { daily: async (points) => { calls.push(points); return points.map(() => [{ date: '2026-12-10', precipitationProbability: 80 }]); } };
  const candidates = [
    { attraction: { district: 'Kandy', latitude: 7.2, longitude: 80.6 } },
    { attraction: { district: 'Kandy', latitude: 7.4, longitude: 80.6 } },
    { attraction: { district: 'Galle', latitude: 6.0, longitude: 80.2 } },
  ];
  const prefs = { startDate: '2026-12-10', tripDays: 1 };
  const first = await weather.forTrip(prefs, candidates, { client, now: NOW });
  assert.deepEqual(Object.keys(first), ['Galle', 'Kandy']);
  assert.equal(calls[0][1].latitude.toFixed(1), '7.3', 'district centre is the mean of its attractions');
  await weather.forTrip(prefs, candidates, { client, now: NOW });
  assert.equal(calls.length, 1, 'served from the cache');
  weather.clearCache();
  const down = { daily: async () => { throw new WeatherUnavailableError('down'); } };
  assert.equal(await weather.forTrip(prefs, candidates, { client: down, now: NOW }), null);
});

test('context from the service removes excluded places and annotates the rest', async (t) => {
  t.mock.method(repository, 'list', async () => [
    { _id: id(1), name: 'Rock', category: 'Temple', district: 'Kandy', estimatedVisitDuration: 60, latitude: 7.3, longitude: 80.6 },
    { _id: id(2), name: 'Cave', category: 'Temple', district: 'Kandy', estimatedVisitDuration: 60, latitude: 7.3, longitude: 80.6 },
  ]);
  const sent = [];
  const client = {
    post: async (route, body) => {
      sent.push(body);
      return {
        items: body.candidates.map((candidate) => ({
          id: candidate.id, score: 0.6, reasons: [],
          context: candidate.id === id(1)
            ? { excluded: true, reasons: ['Admission for 2 exceeds your budget'] }
            : { excluded: false, reasons: ['Rain likely (80%) on your dates'], uncertain: true, weather: { maxRainProbability: 80 } },
        })),
        stages: { relevance: 'sbert', context: 'rules' },
        context: { weather: 'forecast', knowledgeGraph: true, conformal: null, excluded: 1 },
      };
    },
  };
  const forecast = { Kandy: [{ date: '2026-12-10', precipitationProbability: 80 }] };
  const prefs = service.readPreferences({ ...BASE, startDate: weather.today(), groupSize: 2 });
  const result = await service.recommend(prefs, { client, weather: async () => forecast });
  assert.deepEqual(result.recommendations.map((item) => item.attraction.name), ['Cave']);
  assert.equal(result.recommendations[0].context.uncertain, true);
  assert.equal(result.recommendations[0].context.weather.maxRainProbability, 80);
  assert.equal(result.context.weather, 'forecast');
  assert.deepEqual(sent[0].weather, forecast);
  assert.equal(sent[0].preferences.groupSize, 2);
  assert.equal(sent[0].preferences.startDate, prefs.startDate);
});
