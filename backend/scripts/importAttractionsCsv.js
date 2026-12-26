// Imports the curated attraction catalog CSV into MongoDB. Safe to re-run: rows are matched by
// attraction_id, then by name or alias. Admission and opening hours are refreshed from the CSV;
// other fields are only filled where a record lacks them. "New" rows of the lesser-known candidates
// file are imported too, and missing details on any row are filled with flagged sample values
// (see services/catalogSampleService.js) until data cleanup replaces them.
// Every source id the CSVs name must be listed in data/sources.csv (DATA-07).
// Usage: node scripts/importAttractionsCsv.js [--dry-run] [--file path] [--lesser-known path | --no-lesser-known]
//        [--sources path]
const fs = require('node:fs/promises');
const path = require('node:path');
const mongoose = require('mongoose');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const { parseCsv, importCatalog } = require('../services/attractionCatalogImportService');
const { sourcesById, checkSources } = require('../services/dataSourceService');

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
  const sourcesFile = path.resolve(option('sources', path.join(__dirname, '..', 'data', 'sources.csv')));
  const sources = sourcesById(parseCsv(await fs.readFile(sourcesFile, 'utf8')));
  const { unknown, incomplete } = checkSources(rows, lesserKnownRows, sources);
  if (unknown.length) {
    throw new Error(`source ids not listed in ${sourcesFile}: ${unknown.slice(0, 10).join('; ')}`);
  }
  if (incomplete.length) console.warn(`Sources with TODO fields in ${sourcesFile}: ${incomplete.join(', ')}`);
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
    if (summary.uncredited.length) {
      console.warn(`coord_source_id names a reviewed lookup, but ${coordinatesFile} has no entry (coordinates kept, no credit): ${summary.uncredited.join(', ')}`);
    }
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Attraction import failed:', error.message);
  process.exitCode = 1;
});
