const service = require('../services/intelligenceService');

async function status(req, res) {
  return res.json(await service.status());
}

module.exports = { status };
