// Detects disruptions to an active trip (ADAPT-01). Pure: callers pass the itinerary, the current
// catalog entries, forecasts per district, and the time.
//   rain    an outdoor visit on a date whose district forecast has a rain chance at or above the
//           CTX-01 rain threshold (intelligence/context/rules.json)
//   closed  the attraction was archived, or its opening hours no longer cover the planned visit
//   behind  a planned visit today whose start time has already passed
// Only planned visits from today onwards are checked. Completed, in-progress and skipped visits,
// and earlier days, are never disrupted.
const rules = require('../intelligence/context/rules.json');
const { hours } = require('./itineraryScheduler');

const RAIN_PROBABILITY = rules.rain.probability;

// Today's date and the minute of the day in Sri Lanka (UTC+5:30, no daylight saving).
function localTime(now = new Date()) {
  const shifted = new Date(now.getTime() + 5.5 * 60 * 60 * 1000);
  return { date: shifted.toISOString().slice(0, 10), minute: shifted.getUTCHours() * 60 + shifted.getUTCMinutes() };
}

function rainOn(place, date, weather, simulate) {
  if (simulate?.rain?.includes(date)) return 100;
  const day = weather?.[place.district?.trim()]?.find((entry) => entry.date === date);
  return day?.precipitationProbability ?? null;
}

// Days (trip day numbers) on which a place cannot be visited: rain for outdoor places, every day
// when it is closed or gone.
function forbiddenDays(place, itinerary, weather, simulate) {
  const days = itinerary.days.filter((day) => day.date);
  if (!place || simulate?.closed?.includes(String(place._id))) return days.map((day) => day.day);
  if (place.environment !== 'Outdoor') return [];
  return days.filter((day) => (rainOn(place, day.date, weather, simulate) ?? 0) >= RAIN_PROBABILITY)
    .map((day) => day.day);
}

function detect({ itinerary, places, weather = null, now = new Date(), simulate = null }) {
  const today = localTime(now);
  const found = [];
  for (const day of itinerary.days) {
    if (!day.date || day.date < today.date) continue;
    for (const activity of day.activities) {
      if (activity.status !== 'planned') continue;
      const place = places.get(activity.attractionId);
      const name = place?.name ?? 'This attraction';
      const base = { activityId: activity.id, attractionId: activity.attractionId, day: day.day, date: day.date };
      if (!place || simulate?.closed?.includes(activity.attractionId)) {
        found.push({ ...base, type: 'closed', message: `${name} is no longer available.` });
        continue;
      }
      const { open, close } = hours(place);
      if (activity.start < open || activity.end > close) {
        found.push({ ...base, type: 'closed', message: `${name} is closed at the planned time.` });
        continue;
      }
      const rain = place.environment === 'Outdoor' ? rainOn(place, day.date, weather, simulate) : null;
      if (rain !== null && rain >= RAIN_PROBABILITY) {
        found.push({ ...base, type: 'rain', message: `Rain likely (${Math.round(rain)}%) at ${name} on ${day.date}.` });
        continue;
      }
      if (day.date === today.date && activity.start < today.minute) {
        found.push({ ...base, type: 'behind', message: `${name} was planned for an earlier time today.` });
      }
    }
  }
  return found;
}

module.exports = { detect, forbiddenDays, localTime, RAIN_PROBABILITY };
