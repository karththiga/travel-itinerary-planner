const service = require('../services/travelTimeMatrixService');
const { OsrmUnavailableError } = require('../services/osrmClient');

async function matrix(req, res) {
  const request = service.readRequest(req.body);
  if (!request) {
    return res.status(400).json({
      message: `Choose 1–${service.MAX_API_STOPS} different attractions and a valid transport option.`,
    });
  }
  const result = await service.matrixForAttractions(request);
  if (!result) return res.status(400).json({ message: 'Choose valid attractions for your route.' });
  return res.json(result);
}

async function roadRoute(req, res) {
  const request = service.readRequest(req.body);
  if (!request || request.attractionIds.length < 2) {
    return res.status(400).json({ message: 'Choose at least two different attractions and a valid transport option.' });
  }
  const result = await service.roadRouteForAttractions(request);
  if (!result) return res.status(400).json({ message: 'Choose valid attractions for your route.' });
  return res.json(result);
}

function handleError(error, req, res, next) {
  console.error('Travel-time matrix request failed:', error.name);
  const message = error instanceof OsrmUnavailableError
    ? 'Road travel times are temporarily unavailable. Please try again.'
    : 'Trip planning is temporarily unavailable. Please try again.';
  return res.status(503).json({ message });
}

module.exports = { matrix, roadRoute, handleError };
