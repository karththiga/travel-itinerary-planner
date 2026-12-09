// Trip-date weather per district for contextual suitability (CTX-01).
// Forecasts use the mean coordinates of each district's candidate attractions and are cached for
// an hour. Trips starting more than 16 days ahead, or beyond the forecast window, get no
// forecast and the service relies on seasonal rules. Any failure returns null, so weather never
// blocks planning.
const { createOpenMeteoClient, WeatherUnavailableError, FORECAST_DAYS } = require('./openMeteoClient');

const TTL_MS = 60 * 60 * 1000;
const cache = new Map();

function addDays(isoDate, days) {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function today(now = new Date()) {
  return new Date(now.getTime() + 5.5 * 60 * 60 * 1000).toISOString().slice(0, 10); // Sri Lanka time
}

// The part of the trip inside the forecast window, or null when none of it is.
function forecastWindow(startDate, tripDays, now = new Date()) {
  if (!startDate) return null;
  const first = today(now);
  const last = addDays(first, FORECAST_DAYS - 1);
  const start = startDate < first ? first : startDate;
  const end = addDays(startDate, tripDays - 1) > last ? last : addDays(startDate, tripDays - 1);
  return start <= end ? { start, end } : null;
}

function districtCentres(candidates) {
  const sums = new Map();
  for (const { attraction } of candidates) {
    const district = attraction.district?.trim();
    if (!district || !Number.isFinite(attraction.latitude) || !Number.isFinite(attraction.longitude)) continue;
    const sum = sums.get(district) ?? { latitude: 0, longitude: 0, count: 0 };
    sum.latitude += attraction.latitude;
    sum.longitude += attraction.longitude;
    sum.count += 1;
    sums.set(district, sum);
  }
  return [...sums].sort(([a], [b]) => a.localeCompare(b))
    .map(([district, sum]) => ({ district, latitude: sum.latitude / sum.count, longitude: sum.longitude / sum.count }));
}

// Returns { [district]: [{ date, precipitationProbability, precipitationMm, temperatureMax }] } or null.
async function forTrip(preferences, candidates, { client = createOpenMeteoClient(), now = new Date() } = {}) {
  const window = forecastWindow(preferences.startDate, preferences.tripDays, now);
  if (!window) return null;
  const centres = districtCentres(candidates);
  if (!centres.length) return null;
  const key = JSON.stringify([window, centres.map(({ district }) => district)]);
  const hit = cache.get(key);
  if (hit && hit.expires > now.getTime()) return hit.value;
  try {
    const forecasts = await client.daily(centres, window.start, window.end);
    const value = Object.fromEntries(centres.map(({ district }, index) => [district, forecasts[index]]));
    cache.set(key, { value, expires: now.getTime() + TTL_MS });
    return value;
  } catch (error) {
    if (error instanceof WeatherUnavailableError) return null;
    throw error;
  }
}

module.exports = { forTrip, forecastWindow, districtCentres, today, addDays, clearCache: () => cache.clear() };
