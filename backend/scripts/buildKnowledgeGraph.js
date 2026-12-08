// Sends the active catalog to the intelligence service, which builds and saves the Sri Lankan
// tourism knowledge graph (DATA-03). Re-run after a catalog import or travel-time export.
// Usage: node scripts/buildKnowledgeGraph.js   (needs MONGODB_URI and INTELLIGENCE_URL)
const path = require('node:path');
const mongoose = require('mongoose');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const knowledgeGraph = require('../services/knowledgeGraphService');

async function main() {
  await mongoose.connect(process.env.MONGODB_URI);
  try {
    const result = await knowledgeGraph.build();
    console.log(`Knowledge graph ${result.version}: ${result.attractions} attractions ` +
      `(${result.attractionsWithSamples} with sample fields).`);
    console.log(`NEAR edges use ${result.roadTimes ? 'OSRM road times' : 'straight-line estimates'}.`);
    console.log('Nodes:', result.nodes);
    console.log('Edges:', result.edges);
  } finally {
    await mongoose.disconnect();
  }
}

main().catch((error) => {
  console.error('Knowledge graph build failed:', error.message);
  process.exitCode = 1;
});
