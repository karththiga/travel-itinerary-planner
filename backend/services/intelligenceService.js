const { clientFromEnv, IntelligenceUnavailableError } = require('./intelligenceClient');

// Reports whether the Python intelligence service is configured and reachable.
// Never throws: an unavailable service means features use their Node fallback.
async function status({ client = clientFromEnv() } = {}) {
  if (!client) return { configured: false, available: false };
  try {
    const health = await client.get('/health');
    return {
      configured: true,
      available: health.status === 'ok',
      version: health.version ?? null,
      components: health.components ?? {},
    };
  } catch (error) {
    if (!(error instanceof IntelligenceUnavailableError)) throw error;
    return { configured: true, available: false };
  }
}

module.exports = { status };
