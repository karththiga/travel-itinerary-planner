// Server-side itinerary times and the greedy repair fallback (ADAPT-01). Pure functions: callers
// pass places and a travel-time lookup. Times are minutes after midnight, Sri Lanka time.
//
// A day runs 08:30–18:30 with lunch kept free 12:30–13:30. Visits follow the given order; each
// starts after the previous visit plus travel, no earlier than opening time, and moves past lunch
// instead of overlapping it. Visits that would end after closing time or the end of the day are
// kept but marked late, so the plan stays complete and the app can warn about them.

const DAY_START = 8 * 60 + 30;
const DAY_END = 18 * 60 + 30;
const LUNCH = Object.freeze({ start: 12 * 60 + 30, end: 13 * 60 + 30 });
const DEFAULT_VISIT_MINUTES = 90;
const STATUSES = ['planned', 'in-progress', 'completed', 'skipped'];
const ROAD_FACTOR = 1.35; // straight line to road distance, as in the knowledge graph estimate
const SPEED_KMH = { Car: 40, Motorbike: 40, 'Public Transport': 25, Walking: 4.5 };

function clock(value, fallback) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(String(value ?? '').trim());
  if (!match) return fallback;
  const minutes = Number(match[1]) * 60 + Number(match[2]);
  return minutes <= 24 * 60 ? minutes : fallback;
}

function hours(place) {
  const open = clock(place.openingTime, 0);
  let close = clock(place.closingTime, 24 * 60);
  if (close === 23 * 60 + 59) close = 24 * 60;
  return close > open ? { open, close } : { open: 0, close: 24 * 60 };
}

function visitMinutes(place) {
  const minutes = Number(place.estimatedVisitDuration);
  return Number.isFinite(minutes) && minutes > 0 ? Math.min(Math.round(minutes), 600) : DEFAULT_VISIT_MINUTES;
}

function haversineKm(a, b) {
  const radians = Math.PI / 180;
  const dLat = (b.latitude - a.latitude) * radians;
  const dLon = (b.longitude - a.longitude) * radians;
  const h = Math.sin(dLat / 2) ** 2 +
    Math.cos(a.latitude * radians) * Math.cos(b.latitude * radians) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(h));
}

// Estimated travel minutes when no road matrix is available.
function estimateMatrix(places, transport = 'Car') {
  const speed = SPEED_KMH[transport] ?? SPEED_KMH.Car;
  return places.map((a) => places.map((b) => (a === b ? 0
    : Math.round((haversineKm(a, b) * ROAD_FACTOR / speed) * 60))));
}

// travel: { ids, minutes } -> (fromId, toId) => minutes or null (unreachable).
function travelLookup(travel) {
  const index = new Map(travel.ids.map((id, position) => [id, position]));
  return (from, to) => {
    if (from === to) return 0;
    const value = travel.minutes[index.get(from)]?.[index.get(to)];
    return value === undefined || value === null ? null : Math.round(value);
  };
}

// Times for one day's visits in order. Unreachable legs fall back to a 2-hour allowance.
function scheduleDay(entries, places, travel, { earliest = DAY_START, end = DAY_END, lunch = LUNCH } = {}) {
  let clockTime = earliest;
  let previous = null;
  return entries.map((entry) => {
    const place = places.get(entry.attractionId);
    const duration = place ? visitMinutes(place) : DEFAULT_VISIT_MINUTES;
    const { open, close } = place ? hours(place) : { open: 0, close: 24 * 60 };
    const travelMinutes = previous ? (travel(previous, entry.attractionId) ?? 120) : null;
    let start = Math.max(clockTime + (travelMinutes ?? 0), open);
    if (lunch && start < lunch.end && start + duration > lunch.start) start = Math.max(start, lunch.end);
    const finish = start + duration;
    clockTime = finish;
    previous = entry.attractionId;
    return {
      ...entry,
      start,
      end: finish,
      travelMinutes,
      late: finish > Math.min(close, end) || undefined,
    };
  });
}

function addDays(isoDate, days) {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

// Splits ordered stops evenly over the trip days, as the app did before ADAPT-01.
function splitDays(ids, tripDays) {
  const planned = Math.min(tripDays, ids.length);
  return Array.from({ length: tripDays }, (_, index) => (index < planned
    ? ids.slice(Math.ceil(index * ids.length / planned), Math.ceil((index + 1) * ids.length / planned))
    : []));
}

// Late visits (count, then minutes past closing or day end) and travel minutes of a day plan.
function planCost(days, places, lookup) {
  let late = 0;
  let overrun = 0;
  let travelMinutes = 0;
  for (const ids of days) {
    for (const entry of scheduleDay(ids.map((attractionId) => ({ attractionId })), places, lookup)) {
      const place = places.get(entry.attractionId);
      const limit = Math.min(place ? hours(place).close : 24 * 60, DAY_END);
      if (entry.late) {
        late += 1;
        overrun += entry.end - limit;
      }
      travelMinutes += entry.travelMinutes ?? 0;
    }
  }
  return [late, overrun, travelMinutes];
}

const better = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];

// The optimiser plans lunch as 60 free minutes per day, but scheduleDay keeps 12:30–13:30 free and
// moves a visit that would overlap it to after lunch. That can push a later visit past closing time
// (ROUTE-04). Each late visit is moved to the position, on any day, that most reduces late visits,
// then minutes late, then travel. Visits that cannot fit anywhere stay late.
function settleLateVisits(dayIds, places, lookup) {
  let days = dayIds.map((ids) => [...ids]);
  let cost = planCost(days, places, lookup);
  for (let round = 0; cost[0] > 0 && round < 2 * days.flat().length; round += 1) {
    const late = days.flatMap((ids) => scheduleDay(ids.map((attractionId) => ({ attractionId })), places, lookup))
      .filter((entry) => entry.late).map((entry) => entry.attractionId);
    let best = null;
    for (const id of late) {
      const without = days.map((ids) => ids.filter((other) => other !== id));
      without.forEach((ids, day) => {
        for (let position = 0; position <= ids.length; position += 1) {
          const candidate = without.map((other, index) => (index === day
            ? [...other.slice(0, position), id, ...other.slice(position)] : other));
          const candidateCost = planCost(candidate, places, lookup);
          if (better(candidateCost, best?.cost ?? cost) < 0) best = { days: candidate, cost: candidateCost };
        }
      });
    }
    if (!best) break;
    ({ days, cost } = best);
  }
  return days;
}

// dayIds, when given, is the optimiser's assignment (ROUTE-04): one ordered list of ids per trip day.
// Visits it leaves late under the fixed lunch break are moved where they fit (settleLateVisits).
function build({
  ids, places, travel, tripDays, startDate = null, transport = 'Car', source = 'estimate',
  dayIds = null, optimizer = 'sequential',
}) {
  const lookup = travelLookup(travel);
  let counter = 0;
  const assignment = dayIds ? settleLateVisits(dayIds, places, lookup) : splitDays(ids, tripDays);
  const days = assignment.map((dayIds, index) => ({
    day: index + 1,
    date: startDate ? addDays(startDate, index) : null,
    activities: scheduleDay(dayIds.map((attractionId) => ({
      id: `act-${++counter}`, attractionId, status: 'planned',
    })), places, lookup),
  }));
  return {
    version: 1,
    travel: source,
    optimizer,
    transport,
    startDate,
    dayStart: DAY_START,
    dayEnd: DAY_END,
    lunch: { ...LUNCH },
    days,
  };
}

function nextActivityId(itinerary) {
  const numbers = itinerary.days.flatMap((day) => day.activities)
    .map((activity) => Number(/^act-(\d+)$/.exec(activity.id)?.[1] ?? 0));
  return `act-${Math.max(0, ...numbers) + 1}`;
}

// Greedy repair when CP-SAT is unavailable or finds no plan.
//   1. Disrupted visits that cannot stay on their day are taken out.
//   2. A day running behind is re-timed from its earliest start; visits that no longer fit are taken out.
//   3. Each visit taken out goes to the end of the first other day where it fits, else a candidate
//      that fits replaces it on its own day, else it is dropped.
// Other days keep their times. Returns the same shape as the CP-SAT endpoint.
//   windows: [{ index, earliest, end, lunch }] for the days that may change
//   plan: [{ day, activities }]; movable: Set of activity ids that may change
//   affected: Set of disrupted activity ids; forbidden: Map of activity id or attraction id -> [day]
function greedyRepair({ plan, places, travel, windows, movable, affected, forbidden, candidates }) {
  const lookup = travelLookup(travel);
  const byDay = new Map(plan.map((day) => [day.day, day.activities.map((activity) => ({ ...activity }))]));
  const usable = new Map(windows.map((window) => [window.index, window]));
  const blocked = (key, day) => (forbidden.get(key) ?? []).includes(day);
  const queue = [];

  const appendTime = (day, attractionId) => {
    const window = usable.get(day);
    const place = places.get(attractionId);
    const entries = (byDay.get(day) ?? []).filter((entry) => entry.status !== 'skipped');
    const last = entries.reduce((latest, entry) => (!latest || entry.end > latest.end ? entry : latest), null);
    const travelMinutes = last ? lookup(last.attractionId, attractionId) : null;
    if (last && travelMinutes === null) return null;
    const duration = visitMinutes(place);
    const { open, close } = hours(place);
    let start = Math.max(window.earliest, open, last ? last.end + travelMinutes : 0);
    if (window.lunch && start < window.lunch.end && start + duration > window.lunch.start) start = window.lunch.end;
    return start + duration <= Math.min(close, window.end) ? { start, end: start + duration, travelMinutes } : null;
  };

  for (const [day, entries] of byDay) {
    for (const entry of [...entries]) {
      if (affected.has(entry.id) && movable.has(entry.id) && (blocked(entry.id, day) || !usable.has(day))) {
        entries.splice(entries.indexOf(entry), 1);
        queue.push({ entry, day });
      }
    }
    const window = usable.get(day);
    if (!window || !entries.some((entry) => movable.has(entry.id) && entry.start < window.earliest)) continue;
    const fixed = entries.filter((entry) => !movable.has(entry.id));
    const free = entries.filter((entry) => movable.has(entry.id)).sort((a, b) => a.start - b.start);
    const earliest = Math.max(window.earliest, ...fixed.filter((e) => e.status !== 'skipped').map((e) => e.end));
    const timed = scheduleDay(free.map(({ late, ...entry }) => entry), places, lookup,
      { earliest, end: window.end, lunch: window.lunch });
    while (timed.length && timed.at(-1).late) queue.push({ entry: timed.pop(), day });
    byDay.set(day, [...fixed, ...timed.map(({ late, ...entry }) => entry)]);
  }

  const dropped = [];
  const used = new Set();
  for (const { entry, day } of queue) {
    const target = windows.find((window) => window.index !== day && !blocked(entry.id, window.index) &&
      appendTime(window.index, entry.attractionId));
    if (target) {
      byDay.get(target.index).push({ ...entry, ...appendTime(target.index, entry.attractionId) });
      continue;
    }
    dropped.push(entry.id);
    if (!usable.has(day)) continue;
    const replacement = candidates.find((candidate) => !used.has(candidate.attractionId) &&
      !blocked(candidate.attractionId, day) && appendTime(day, candidate.attractionId));
    if (replacement) {
      used.add(replacement.attractionId);
      byDay.get(day).push({ id: null, attractionId: replacement.attractionId, status: 'planned', replacement: true,
        ...appendTime(day, replacement.attractionId) });
    }
  }

  return {
    solver: 'greedy',
    status: 'feasible',
    days: [...byDay].map(([index, activities]) => ({
      index, activities: activities.map(({ late, ...entry }) => entry).sort((a, b) => a.start - b.start),
    })),
    dropped,
  };
}

module.exports = {
  DAY_START, DAY_END, LUNCH, STATUSES, clock, hours, visitMinutes, haversineKm, estimateMatrix, travelLookup,
  scheduleDay, splitDays, settleLateVisits, build, addDays, nextActivityId, greedyRepair,
};
