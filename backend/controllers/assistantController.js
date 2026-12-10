const service = require('../services/assistantService');

async function chat(req, res) {
  const input = service.readChat(req.body);
  if (!input) return res.status(400).json({ message: 'Ask a question of up to 500 characters.' });
  return res.json(await service.chat(input));
}

async function explain(req, res) {
  const input = service.readExplain(req.body);
  if (!input) return res.status(400).json({ message: 'Choose a valid recommendation to explain.' });
  return res.json(await service.explain(input));
}

function handleError(error, req, res, next) {
  if (error instanceof service.AssistantUnavailableError) {
    return res.status(503).json({ message: 'The travel assistant is unavailable right now. Please try again later.' });
  }
  console.error('Travel assistant request failed:', error.name);
  return res.status(503).json({ message: 'The travel assistant could not answer. Please try again.' });
}

module.exports = { chat, explain, handleError };
