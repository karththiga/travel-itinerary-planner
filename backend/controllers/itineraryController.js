const service = require('../services/itineraryService');

// POST /api/itineraries: server-side day plan for an ordered route (ADAPT-01).
async function plan(req, res) {
  res.json({ itinerary: await service.plan(req.body) });
}

function handleError(error, req, res, next) {
  if (res.headersSent) return next(error);
  if (error instanceof service.ItineraryError) return res.status(400).json({ message: error.message });
  console.error('Itinerary request failed:', error.name);
  return res.status(503).json({ message: 'Trip planning is temporarily unavailable. Please try again.' });
}

module.exports = { plan, handleError };
