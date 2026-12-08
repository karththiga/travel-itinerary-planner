// Converts data/Reviews.csv (a review export, Windows-1252) into relevance labels and review
// text for the intelligence service (DATA-06):
//   data/labelled/reviews_relevance.csv  leave-one-out "visited" labels, source=reviews
//   data/labelled/review_texts.json      up to 40 helpful reviews per place, for SBERT profiles
// Both files contain third-party review content and stay out of git until the dataset's
// licence is confirmed. Reviewer ids are replaced by pseudonymous hashes.
// Usage: node scripts/convertReviews.js [--file path] [--negatives 4] [--max-travellers 1500] [--seed 0]
const fs = require('node:fs/promises');
const path = require('node:path');
const { parseCsv, planEntries } = require('../services/attractionCatalogImportService');
const { toCsv } = require('../services/descriptionSourceService');
const reviews = require('../services/reviewLabelService');

const DATA = path.join(__dirname, '..', 'data');
const OUT = path.join(DATA, 'labelled');

function option(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? fallback : process.argv[index + 1];
}

async function main() {
  const file = path.resolve(option('file', path.join(DATA, 'Reviews.csv')));
  const rows = parseCsv(new TextDecoder('windows-1252').decode(await fs.readFile(file)));
  const { entries } = planEntries(parseCsv(await fs.readFile(path.join(DATA, 'attractions.csv'), 'utf8')));
  const index = reviews.catalogIndex(entries);
  const { users, counts, unmatched } = reviews.readVisits(rows, index);
  const { rows: labels, used, eligible } = reviews.buildLabels(users, counts, {
    negatives: Number(option('negatives', 4)),
    maxTravellers: Number(option('max-travellers', 1500)),
    seed: option('seed', '0'),
  });
  // Profiles leave out every reviewer who could appear in the labels, not only those used.
  const multiVisit = new Set([...users.keys()].filter((user) => users.get(user).size >= 2));
  const profiles = reviews.profileTexts(rows, index, multiVisit);

  await fs.mkdir(OUT, { recursive: true });
  await fs.writeFile(path.join(OUT, 'reviews_relevance.csv'), toCsv(reviews.LABEL_COLUMNS, labels));
  await fs.writeFile(path.join(OUT, 'review_texts.json'), `${JSON.stringify(profiles, null, 1)}\n`);

  const withGroup = new Set(labels.filter((row) => row.group_type).map((row) => row.traveller_id)).size;
  console.log(`${rows.length} reviews of ${counts.size} catalog places by ${users.size} reviewers.`);
  if (unmatched.size) console.warn(`Not in the catalog: ${[...unmatched].map(([name, n]) => `${name} (${n})`).join(', ')}`);
  console.log(`${eligible} reviewers visited 2+ places; ${used.size} became travellers with ${labels.length} label rows.`);
  console.log(`Group type found in review text for ${withGroup} travellers.`);
  console.log(`Review profiles for ${Object.keys(profiles).length} places, from single-place reviewers only.`);
  console.log(`Wrote ${path.join(OUT, 'reviews_relevance.csv')} and review_texts.json. Then: npm run relevance:train`);
}

main().catch((error) => {
  console.error('Review conversion failed:', error.message);
  process.exitCode = 1;
});
