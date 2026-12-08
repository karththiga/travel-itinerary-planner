const service = require('../services/feedbackService');

async function submit(req, res) {
  const input = service.readFeedback(req.body);
  if (!input) return res.status(400).json({ message: 'Send valid recommendation feedback.' });
  const recorded = await service.record(input);
  return res.status(202).json({ recorded });
}

function handleError(error, req, res, next) {
  console.error('Recommendation feedback failed:', error.name);
  return res.status(503).json({ message: 'Feedback could not be saved.' });
}

module.exports = { submit, handleError };
