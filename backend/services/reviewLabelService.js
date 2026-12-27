// Pure helpers for DATA-06: turning the Reviews.csv export into relevance labels and review
// text for SBERT. A review means the reviewer visited the place, so it is a "visited" label, not
// a rating. Each eligible reviewer becomes one leave-one-out query:
//   - interests are inferred from the reviewer's other visits,
//   - the held-out visit is the relevant (1) item,
//   - unvisited places are drawn as not relevant (0) with probability proportional to review
//     count, so negatives are as popular as positives and the model cannot learn popularity.
// Budget, trip length and transport are unknown and left blank. anchor_ids lists the other visits
// for the location features (REC-04 follow-up 2026-12-27).
const { createHash } = require('node:crypto');

const INTEREST_ORDER = ['History', 'Nature', 'Beach', 'Wildlife', 'Culture', 'Adventure', 'Food', 'Religious'];
const LABEL_COLUMNS = ['traveller_id', 'interests', 'trip_days', 'budget_lkr', 'group_type', 'transport', 'group_size',
  'attraction_id', 'label', 'source', 'anchor_ids'];
const GROUP_PATTERNS = {
  Family: /\b(kids|children|our (son|daughter)s?|my (son|daughter)s?|family|toddler|grandchildren)\b/i,
  Couple: /\b(my (wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?)|honeymoon|we as a couple|anniversary)\b/i,
  Friends: /\b(friends|mates|our group of)\b/i,
  Solo: /\b(solo|by myself|on my own|alone)\b/i,
};
const MAX_INTERESTS = 3;
const PROFILE_CHARS = 600;

// Review exports use curly apostrophes where the catalog uses straight ones (Lipton's Seat).
const normalizeName = (name) => (name ?? '').toLowerCase().replace(/[‘’`´]/g, "'").replace(/\s+/g, ' ').trim();

// Pseudonymous, stable traveller id; the source user id is not written out.
const travellerId = (userId) => `rv-${createHash('sha256').update(`review-user:${userId}`).digest('hex').slice(0, 10)}`;

// Seeded PRNG (mulberry32) so a re-run writes the same labels.
function random(seed) {
  let state = createHash('sha256').update(String(seed)).digest().readUInt32LE(0);
  return () => {
    state = (state + 0x6D2B79F5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Catalog entries by every normalized name and alias: { catalogId, interests }.
function catalogIndex(entries) {
  const index = new Map();
  for (const entry of entries) {
    for (const name of entry.names) index.set(normalizeName(name), { catalogId: entry.catalogId, interests: entry.fill.interests ?? [] });
  }
  return index;
}

// Visits per reviewer (distinct places, first review kept), review counts per place, and
// place names that are not in the catalog.
function readVisits(rows, index) {
  const users = new Map();
  const counts = new Map();
  const unmatched = new Map();
  for (const row of rows) {
    const place = index.get(normalizeName(row.Location_Name));
    if (!place) {
      unmatched.set(row.Location_Name, (unmatched.get(row.Location_Name) ?? 0) + 1);
      continue;
    }
    counts.set(place.catalogId, (counts.get(place.catalogId) ?? 0) + 1);
    if (!row.User_ID) continue;
    const visits = users.get(row.User_ID) ?? new Map();
    if (!visits.has(place.catalogId)) visits.set(place.catalogId, { ...place, row });
    users.set(row.User_ID, visits);
  }
  return { users, counts, unmatched };
}

// Interests shared by the most of the given visits (at most three).
function inferInterests(visits) {
  const tally = new Map();
  for (const visit of visits) for (const interest of visit.interests) tally.set(interest, (tally.get(interest) ?? 0) + 1);
  const top = Math.max(0, ...tally.values());
  if (!top) return [];
  return INTEREST_ORDER.filter((interest) => tally.get(interest) === top).slice(0, MAX_INTERESTS);
}

// Group type named in the reviews' text, or '' when none or more than one is named most often.
function inferGroupType(texts) {
  const hits = Object.fromEntries(Object.keys(GROUP_PATTERNS).map((type) => [type, 0]));
  for (const text of texts) for (const [type, pattern] of Object.entries(GROUP_PATTERNS)) if (pattern.test(text)) hits[type] += 1;
  const top = Math.max(...Object.values(hits));
  const winners = Object.keys(hits).filter((type) => hits[type] === top);
  return top > 0 && winners.length === 1 ? winners[0] : '';
}

// Draws k items without replacement, each with probability proportional to its weight.
function weightedSample(items, weight, k, rand) {
  const pool = [...items];
  const chosen = [];
  while (chosen.length < k && pool.length) {
    const total = pool.reduce((sum, item) => sum + weight(item), 0);
    let target = rand() * total;
    let index = pool.findIndex((item) => (target -= weight(item)) < 0);
    if (index === -1) index = pool.length - 1;
    chosen.push(pool.splice(index, 1)[0]);
  }
  return chosen;
}

const reviewText = (row) => `${row.Title ?? ''}. ${row.Text ?? ''}`.replace(/\s+/g, ' ').trim();

// One leave-one-out query per reviewer with at least two places. Returns label rows and the
// set of user ids used, which the review profiles then exclude.
function buildLabels(users, counts, { negatives = 4, maxTravellers = 1500, seed = 0 } = {}) {
  const rand = random(`labels:${seed}`);
  const places = [...counts.keys()].sort();
  const eligible = [...users.keys()].filter((user) => users.get(user).size >= 2).sort();
  // Seeded shuffle, then a cap: TabPFN fine-tuning on CPU slows down past a few thousand rows.
  for (let i = eligible.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rand() * (i + 1));
    [eligible[i], eligible[j]] = [eligible[j], eligible[i]];
  }
  const rows = [];
  const used = new Set();
  for (const user of eligible) {
    if (used.size >= maxTravellers) break;
    const visits = [...users.get(user).values()];
    const held = visits[Math.floor(rand() * visits.length)];
    const others = visits.filter((visit) => visit !== held);
    const interests = inferInterests(others);
    if (!interests.length) continue;
    const unvisited = places.filter((id) => !users.get(user).has(id));
    const drawn = weightedSample(unvisited, (id) => counts.get(id), negatives, rand);
    const base = {
      traveller_id: travellerId(user), interests: interests.join('|'), trip_days: '', budget_lkr: '',
      group_type: inferGroupType(others.map((visit) => reviewText(visit.row))), transport: '', group_size: '', source: 'reviews',
      // The other visits, which the interests already come from: the places this trip was built around.
      anchor_ids: others.map((visit) => visit.catalogId).join('|'),
    };
    rows.push({ ...base, attraction_id: held.catalogId, label: 1 });
    for (const id of drawn) rows.push({ ...base, attraction_id: id, label: 0 });
    used.add(user);
  }
  return { rows, used, eligible: eligible.length };
}

// Review text per place for SBERT profiles: the most helpful reviews by reviewers who are not
// in the labels, so a test traveller's own words never describe the place they are tested on.
function profileTexts(rows, index, excludedUsers, { perPlace = 40 } = {}) {
  const byPlace = new Map();
  for (const row of rows) {
    const place = index.get(normalizeName(row.Location_Name));
    const text = reviewText(row);
    if (!place || excludedUsers.has(row.User_ID) || text.length < 40) continue;
    byPlace.set(place.catalogId, [...(byPlace.get(place.catalogId) ?? []), row]);
  }
  const profiles = {};
  for (const [id, list] of [...byPlace].sort(([a], [b]) => a.localeCompare(b))) {
    profiles[id] = list
      .sort((a, b) => Number(b.Helpful_Votes || 0) - Number(a.Helpful_Votes || 0) ||
        String(b.Published_Date).localeCompare(String(a.Published_Date)))
      .slice(0, perPlace)
      .map((row) => {
        const text = reviewText(row);
        return text.length <= PROFILE_CHARS ? text : `${text.slice(0, text.lastIndexOf(' ', PROFILE_CHARS))}…`;
      });
  }
  return profiles;
}

module.exports = {
  LABEL_COLUMNS, normalizeName, travellerId, random, catalogIndex, readVisits, inferInterests, inferGroupType,
  weightedSample, buildLabels, profileTexts,
};
