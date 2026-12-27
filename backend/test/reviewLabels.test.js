const test = require('node:test');
const assert = require('node:assert/strict');

const reviews = require('../services/reviewLabelService');

const ENTRIES = [
  { catalogId: 'A1', names: ["Lipton's Seat"], fill: { interests: ['Nature'] } },
  { catalogId: 'A2', names: ['Temple of the Tooth', 'Sri Dalada Maligawa'], fill: { interests: ['Religious', 'History'] } },
  { catalogId: 'A3', names: ['Galle Fort'], fill: { interests: ['History', 'Culture'] } },
  { catalogId: 'A4', names: ['Mirissa Beach'], fill: { interests: ['Beach'] } },
  { catalogId: 'A5', names: ['Yala National Park'], fill: { interests: ['Wildlife', 'Nature'] } },
];
const index = reviews.catalogIndex(ENTRIES);
const review = (user, place, extra = {}) => ({
  User_ID: user, Location_Name: place, Title: 'Visit', Text: 'A long enough review text about this lovely place to keep.',
  Helpful_Votes: '0', Published_Date: '2019-01-01', ...extra,
});

test('review names match catalog names and aliases, including curly apostrophes', () => {
  assert.equal(index.get(reviews.normalizeName('Lipton’s Seat')).catalogId, 'A1');
  assert.equal(index.get(reviews.normalizeName('Sri  Dalada Maligawa')).catalogId, 'A2');
});

test('visits are distinct places per reviewer, and unknown places are reported', () => {
  const { users, counts, unmatched } = reviews.readVisits([
    review('u1', 'Galle Fort'), review('u1', 'Galle Fort'), review('u1', 'Lipton’s Seat'), review('u2', 'Nowhere Lake'),
  ], index);
  assert.equal(users.get('u1').size, 2);
  assert.equal(counts.get('A3'), 2, 'every review counts toward popularity');
  assert.deepEqual([...unmatched], [['Nowhere Lake', 1]]);
});

test('interests are those shared by most other visits, and group type needs one clear signal', () => {
  const visit = (id) => ({ interests: ENTRIES.find((entry) => entry.catalogId === id).fill.interests });
  assert.deepEqual(reviews.inferInterests([visit('A2'), visit('A3')]), ['History']);
  assert.deepEqual(reviews.inferInterests([visit('A4')]), ['Beach']);
  assert.equal(reviews.inferGroupType(['Went with my wife on our honeymoon']), 'Couple');
  assert.equal(reviews.inferGroupType(['Our kids loved it', 'Great with my wife']), '');
  assert.equal(reviews.inferGroupType(['Lovely views']), '');
});

test('weighted sampling draws distinct items in proportion to weight', () => {
  const rand = reviews.random('weights');
  const tally = { big: 0, small: 0 };
  for (let i = 0; i < 2000; i += 1) tally[reviews.weightedSample(['big', 'small'], (item) => (item === 'big' ? 9 : 1), 1, rand)[0]] += 1;
  assert.ok(tally.big > 1650 && tally.big < 1950, `big drawn ${tally.big} times`);
  assert.deepEqual(reviews.weightedSample(['a', 'b'], () => 1, 5, rand).sort(), ['a', 'b']);
});

test('labels hold out one visit, draw unvisited negatives, and pseudonymize reviewers', () => {
  const rows = [
    review('u1', 'Galle Fort'), review('u1', 'Temple of the Tooth'),
    review('u2', 'Mirissa Beach'),
    review('u3', 'Yala National Park'), review('u3', 'Lipton’s Seat'), review('u3', 'Mirissa Beach'),
  ];
  const { users, counts } = reviews.readVisits(rows, index);
  const first = reviews.buildLabels(users, counts, { negatives: 2, seed: 1 });
  assert.deepEqual(first, reviews.buildLabels(users, counts, { negatives: 2, seed: 1 }), 'seeded and repeatable');
  assert.equal(first.used.size, 2, 'single-place reviewers are not travellers');
  for (const user of first.used) {
    const own = first.rows.filter((row) => row.traveller_id === reviews.travellerId(user));
    assert.equal(own.filter((row) => row.label === 1).length, 1);
    assert.ok(own.filter((row) => row.label === 0).every((row) => !users.get(user).has(row.attraction_id)));
    assert.ok(own.every((row) => row.source === 'reviews' && row.budget_lkr === '' && row.trip_days === ''));
    // Anchors are the other visits: never the held-out place, never a negative.
    const held = own.find((row) => row.label === 1).attraction_id;
    const anchors = own[0].anchor_ids.split('|');
    assert.deepEqual(anchors.sort(), [...users.get(user).keys()].filter((id) => id !== held).sort());
    assert.ok(own.every((row) => row.anchor_ids === own[0].anchor_ids));
  }
  assert.ok(first.rows.every((row) => /^rv-[0-9a-f]{10}$/.test(row.traveller_id)));
  assert.equal(reviews.buildLabels(users, counts, { maxTravellers: 1 }).used.size, 1);
});

test('profiles use the most helpful reviews by reviewers outside the labels', () => {
  const rows = [
    review('u1', 'Galle Fort', { Text: 'Labelled traveller text that must never appear in a profile here.' }),
    review('u9', 'Galle Fort', { Text: 'Helpful walls and ramparts at sunset, a lovely walk.', Helpful_Votes: '5' }),
    review('u8', 'Galle Fort', { Text: 'Less helpful but still a long review about the fort.', Helpful_Votes: '1' }),
    review('u7', 'Galle Fort', { Text: 'short' }),
  ];
  const profiles = reviews.profileTexts(rows, index, new Set(['u1']), { perPlace: 5 });
  assert.equal(profiles.A3.length, 2);
  assert.match(profiles.A3[0], /ramparts/);
  assert.ok(!profiles.A3.some((text) => text.includes('Labelled traveller')));
});
