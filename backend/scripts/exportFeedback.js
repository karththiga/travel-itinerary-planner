// Writes recommendation feedback as relevance training labels for
// `python -m intelligence.relevance.train` (REC-04).
// Usage: node scripts/exportFeedback.js [--out path] [--since YYYY-MM-DD]
// --since keeps only feedback recorded from that day (UTC) on, e.g. to leave out test sessions.
const fs = require('node:fs/promises');
const path = require('node:path');
const mongoose = require('mongoose');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const feedback = require('../repositories/feedbackRepository');
const { toTrainingRows } = require('../services/feedbackService');

async function main() {
  const index = process.argv.indexOf('--out');
  const out = path.resolve(index === -1
    ? path.join(__dirname, '..', 'data', 'labelled', 'feedback.json') : process.argv[index + 1]);
  const sinceIndex = process.argv.indexOf('--since');
  const since = sinceIndex === -1 ? undefined : new Date(`${process.argv[sinceIndex + 1]}T00:00:00Z`);
  if (since && Number.isNaN(since.getTime())) throw new Error('--since needs a date such as 2026-12-26');
  await mongoose.connect(process.env.MONGODB_URI);
  try {
    const events = await feedback.listAll({ since });
    const rows = toTrainingRows(events);
    await fs.mkdir(path.dirname(out), { recursive: true });
    await fs.writeFile(out, `${JSON.stringify(rows, null, 2)}\n`);
    const positive = rows.filter((row) => row.label === 1).length;
    const travellers = new Set(rows.map((row) => row.travellerId)).size;
    const reasons = events.filter((event) => event.action === 'visited' || event.action === 'similar').length;
    if (reasons) console.log(`${reasons} "already visited" or "too similar" ratings are not relevance labels.`);
    console.log(`${events.length} events → ${rows.length} labels (${positive} relevant, ${rows.length - positive} not) `
      + `from ${travellers} travellers in ${out}`);
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Feedback export failed:', error.message);
  process.exitCode = 1;
});
