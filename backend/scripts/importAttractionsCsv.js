// Imports the curated attraction catalog CSV into MongoDB. Safe to re-run: rows are matched by
// attraction_id, then by name or alias. Admission and opening hours are refreshed from the CSV;
// other fields are only filled where a record lacks them. "New" rows of the lesser-known candidates
// file are imported too, and missing details on any row are filled with flagged sample values
// (see services/catalogSampleService.js) until data cleanup replaces them.
// Usage: node scripts/importAttractionsCsv.js [--dry-run] [--file path] [--lesser-known path | --no-lesser-known]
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
  const lesserKnownFile = process.argv.includes('--no-lesser-known') ? null : path.resolve(option(
    'lesser-known', path.join(__dirname, '..', 'data', 'lesser_known_candidates_cleaned.csv'),
  ));
  const lesserKnownRows = lesserKnownFile ? parseCsv(await fs.readFile(lesserKnownFile, 'utf8')) : [];
  const photosFile = path.join(__dirname, '..', 'data', 'attractionPhotos.json');
  const photos = JSON.parse(await fs.readFile(photosFile, 'utf8').catch(() => '{}'));
  // Reviewed Wikipedia descriptions (scripts/fetchAttractionDescriptions.js --apply).
  const descriptionsFile = path.join(__dirname, '..', 'data', 'attractionDescriptions.json');
  const descriptions = JSON.parse(await fs.readFile(descriptionsFile, 'utf8').catch(() => '{}'));
  // Reviewed coordinates (scripts/fetchAttractionCoordinates.js --apply).
  const coordinatesFile = path.join(__dirname, '..', 'data', 'attractionCoordinates.json');
  const coordinates = JSON.parse(await fs.readFile(coordinatesFile, 'utf8').catch(() => '{}'));
  await mongoose.connect(process.env.MONGODB_URI);
  try {
    if (!dryRun) await mongoose.model('Attraction').createIndexes();
    const summary = await importCatalog(rows, { dryRun, photos, lesserKnownRows, descriptions, coordinates });
    const verb = dryRun ? 'Would' : 'Did';
    console.log(`${dryRun ? 'Dry run: ' : ''}${rows.length} rows from ${file}`);
    if (lesserKnownFile) console.log(`${lesserKnownRows.length} lesser-known candidates from ${lesserKnownFile}`);
    console.log(`${Object.keys(photos).length} photos listed in ${photosFile}`);
    console.log(`${Object.keys(descriptions).length} reviewed descriptions listed in ${descriptionsFile}`);
    console.log(`${Object.keys(coordinates).length} reviewed coordinates listed in ${coordinatesFile}`);
    console.log(`${verb} insert ${summary.inserted.length}, update ${summary.updated.length}, skip ${summary.conflicts.length}.`);
    // Only first-time links to records that existed before the catalog are listed.
    for (const line of summary.linked) console.log(`  link ${line}`);
    for (const line of summary.conflicts) console.warn(`  skip ${line}`);
    console.log(`${summary.skipped.length} lesser-known candidates not imported (existing, duplicate, or not an attraction).`);
    const sampled = Object.entries(summary.sampled).map(([field, count]) => `${field} ${count}`).join(', ');
    if (sampled) console.log(`Sample placeholders (listed in each record's sampleFields): ${sampled}`);
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Attraction import failed:', error.message);
  process.exitCode = 1;
});
