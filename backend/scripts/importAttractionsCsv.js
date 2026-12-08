// Imports the curated attraction catalog CSV into MongoDB. Safe to re-run: rows are matched by
// attraction_id, then by name or alias. Admission and opening hours are refreshed from the CSV;
// other fields are only filled where a record lacks them.
// Usage: node scripts/importAttractionsCsv.js [--dry-run] [--file path]
const fs = require('node:fs/promises');
const path = require('node:path');
const mongoose = require('mongoose');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const { parseCsv, importCatalog } = require('../services/attractionCatalogImportService');

function option(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? fallback : process.argv[index + 1];
}

async function main() {
  const dryRun = process.argv.includes('--dry-run');
  const file = path.resolve(option('file', path.join(__dirname, '..', 'data', 'attractions.csv')));
  const rows = parseCsv(await fs.readFile(file, 'utf8'));
  const photosFile = path.join(__dirname, '..', 'data', 'attractionPhotos.json');
  const photos = JSON.parse(await fs.readFile(photosFile, 'utf8').catch(() => '{}'));
  await mongoose.connect(process.env.MONGODB_URI);
  try {
    if (!dryRun) await mongoose.model('Attraction').createIndexes();
    const summary = await importCatalog(rows, { dryRun, photos });
    const verb = dryRun ? 'Would' : 'Did';
    console.log(`${dryRun ? 'Dry run: ' : ''}${rows.length} rows from ${file}`);
    console.log(`${Object.keys(photos).length} photos listed in ${photosFile}`);
    console.log(`${verb} insert ${summary.inserted.length}, update ${summary.updated.length}, skip ${summary.conflicts.length}.`);
    // Only first-time links to records that existed before the catalog are listed.
    for (const line of summary.linked) console.log(`  link ${line}`);
    for (const line of summary.conflicts) console.warn(`  skip ${line}`);
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Attraction import failed:', error.message);
  process.exitCode = 1;
});
