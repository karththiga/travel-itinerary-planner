// Writes the road travel-time matrix for every active attraction to a JSON file, for offline
// route solvers (for example HGS or CP-SAT) and benchmarks.
// Usage: node scripts/exportTravelTimeMatrix.js [--transport Car|Walking] [--output path]
const fs = require('node:fs/promises');
const path = require('node:path');
const mongoose = require('mongoose');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const attractions = require('../repositories/attractionRepository');
const { buildMatrix } = require('../services/travelTimeMatrixService');

function option(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? fallback : process.argv[index + 1];
}

async function main() {
  const transport = option('transport', 'Car');
  const output = path.resolve(option('output', path.join(__dirname, '..', 'data', 'travel-times', `${transport.toLowerCase().replace(/\s+/g, '-')}.json`)));
  await mongoose.connect(process.env.MONGODB_URI);
  try {
    const places = (await attractions.list()).sort((a, b) => String(a._id).localeCompare(String(b._id)));
    const matrix = await buildMatrix(places, { transport });
    const document = {
      generatedAt: new Date().toISOString(),
      osrmUrl: transport === 'Walking' ? process.env.OSRM_FOOT_URL : process.env.OSRM_URL,
      names: places.map((place) => place.name),
      coordinates: places.map(({ latitude, longitude }) => ({ latitude, longitude })),
      ...matrix,
      // Integer seconds suit solvers that need integral arc costs.
      durationsSeconds: matrix.durationsMinutes.map((row) => row.map((minutes) => (minutes === null ? null : Math.round(minutes * 60)))),
    };
    await fs.mkdir(path.dirname(output), { recursive: true });
    await fs.writeFile(output, `${JSON.stringify(document, null, 2)}\n`);
    console.log(`Wrote ${places.length}×${places.length} ${matrix.profile} matrix to ${output}`);
    if (matrix.unreachable.length) console.warn(`${matrix.unreachable.length} pairs have no road route (null).`);
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Travel-time export failed:', error.message);
  process.exitCode = 1;
});
