// Prints the data sources table for reports (DATA-07): every dataset in data/sources.csv with its
// author, licence, link and how many catalog attractions and coordinates it supplied.
// Usage: node scripts/listDataSources.js [--csv]   (Markdown by default)
const fs = require('node:fs');
const path = require('node:path');

const { parseCsv, lesserKnownSkipReason } = require('../services/attractionCatalogImportService');
const { sourcesById, checkSources, usage } = require('../services/dataSourceService');

const data = (name) => parseCsv(fs.readFileSync(path.join(__dirname, '..', 'data', name), 'utf8'));
const rows = data('attractions.csv');
const lesserKnownRows = data('lesser_known_candidates_cleaned.csv');
const sources = sourcesById(data('sources.csv'));
// Only imported lesser-known rows are in the catalog; the rest are checked but not counted.
const counts = usage(rows, lesserKnownRows.filter((row) => lesserKnownSkipReason(row) === null));
const { unknown, incomplete } = checkSources(rows, lesserKnownRows, sources);

const columns = ['Source', 'Author', 'Licence', 'Link', 'Used for', 'Catalog rows', 'Coordinates'];
const table = [...sources.values()].map((source) => {
  const used = counts.get(source.source_id) ?? { attractions: 0, coordinates: 0 };
  const link = source.doi ? `https://doi.org/${source.doi}` : source.url;
  const year = source.year ? ` (${source.year})` : '';
  return [`${source.title}${year}`, source.author, source.licence, link, source.used_for,
    used.attractions || '', used.coordinates || ''];
});

if (process.argv.includes('--csv')) {
  const cell = (value) => (/[",\n]/.test(String(value)) ? `"${String(value).replace(/"/g, '""')}"` : String(value));
  console.log([columns, ...table].map((line) => line.map(cell).join(',')).join('\n'));
} else {
  const cell = (value) => String(value).replace(/\|/g, '\\|');
  console.log(`| ${columns.join(' | ')} |\n|${columns.map(() => '---').join('|')}|`);
  for (const line of table) console.log(`| ${line.map(cell).join(' | ')} |`);
}
if (unknown.length) console.error(`Not in sources.csv: ${unknown.join('; ')}`);
if (incomplete.length) console.error(`Still to complete (TODO): ${incomplete.join(', ')}`);
