const service = require('../services/feedbackService');
const { readToken } = require('./authController');

async function submit(req, res) {
  const input = service.readFeedback(req.body);
  if (!input) return res.status(400).json({ message: 'Send valid recommendation feedback.' });
  // Sign-in is optional: with a valid session the labels carry the account's pseudonym.
  const participant = await service.participantFor(readToken(req));
  const recorded = await service.record({ ...input, participant });
  return res.status(202).json({ recorded });
}

function handleError(error, req, res, next) {
  console.error('Recommendation feedback failed:', error.name);
  return res.status(503).json({ message: 'Feedback could not be saved.' });
}

module.exports = { submit, handleError };
