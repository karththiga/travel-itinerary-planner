// Client for the Open-Meteo forecast API (CTX-01). One request covers several locations: the
// API takes comma-separated latitudes and longitudes and returns one forecast per location.
// Weather data by Open-Meteo.com (CC BY 4.0); the app shows this credit with forecasts.

class WeatherUnavailableError extends Error {
  constructor(message, options) {
    super(message, options);
    this.name = 'WeatherUnavailableError';
  }
}

const DAILY = ['precipitation_probability_max', 'precipitation_sum', 'temperature_2m_max'];
// Open-Meteo forecasts reach 16 days ahead.
const FORECAST_DAYS = 16;

function createOpenMeteoClient({
  baseUrl = 'https://api.open-meteo.com',
  timeoutMs = 4000,
  fetchImpl = globalThis.fetch,
} = {}) {
  const root = baseUrl.replace(/\/+$/, '');

  // points: [{ latitude, longitude }]; dates: ISO strings. Returns one array of days per point.
  async function daily(points, startDate, endDate) {
    if (!points.length) return [];
    const params = new URLSearchParams({
      latitude: points.map((point) => point.latitude.toFixed(4)).join(','),
      longitude: points.map((point) => point.longitude.toFixed(4)).join(','),
      daily: DAILY.join(','),
      timezone: 'Asia/Colombo',
      start_date: startDate,
      end_date: endDate,
    });
    let response;
    try {
      response = await fetchImpl(`${root}/v1/forecast?${params}`, { signal: AbortSignal.timeout(timeoutMs) });
    } catch (error) {
      throw new WeatherUnavailableError('The weather service could not be reached.', { cause: error });
    }
    const body = await response.json().catch(() => null);
    if (!response.ok || !body) {
      throw new WeatherUnavailableError(`Weather request failed (${body?.reason ?? response.status}).`);
    }
    const forecasts = Array.isArray(body) ? body : [body];
    if (forecasts.length !== points.length) throw new WeatherUnavailableError('Weather response did not match the request.');
    return forecasts.map(({ daily: days }) => (days?.time ?? []).map((date, index) => ({
      date,
      precipitationProbability: days.precipitation_probability_max?.[index] ?? null,
      precipitationMm: days.precipitation_sum?.[index] ?? null,
      temperatureMax: days.temperature_2m_max?.[index] ?? null,
    })));
  }

  return { daily };
}

module.exports = { createOpenMeteoClient, WeatherUnavailableError, FORECAST_DAYS };
