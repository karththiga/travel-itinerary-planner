// HTTP client for the internal Python intelligence service (backend/intelligence).
// Express stays the only public API; this client is how services reach the FastAPI process.
// Callers treat IntelligenceUnavailableError as a signal to use their existing Node fallback.

class IntelligenceUnavailableError extends Error {
  constructor(message, options) {
    super(message, options);
    this.name = 'IntelligenceUnavailableError';
  }
}

function createIntelligenceClient({ baseUrl, timeoutMs = 10000, fetchImpl = globalThis.fetch } = {}) {
  if (!baseUrl) throw new Error('An intelligence service base URL is required.');
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {
    throw new Error('The intelligence service timeout must be a positive number of milliseconds.');
  }
  const root = baseUrl.replace(/\/+$/, '');

  async function request(method, path, body) {
    let response;
    try {
      response = await fetchImpl(`${root}${path}`, {
        method,
        headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch (error) {
      throw new IntelligenceUnavailableError('The intelligence service could not be reached.', { cause: error });
    }
    const payload = await response.json().catch(() => null);
    if (!response.ok || payload === null || typeof payload !== 'object') {
      throw new IntelligenceUnavailableError(
        `Intelligence service request failed (${payload?.detail ?? response.status}).`,
      );
    }
    return payload;
  }

  return {
    get: (path) => request('GET', path),
    post: (path, body) => request('POST', path, body ?? {}),
  };
}

// Returns null when INTELLIGENCE_URL is unset, so features run on their Node fallback.
// timeoutMs overrides INTELLIGENCE_TIMEOUT_MS for calls with their own latency budget.
function clientFromEnv(env = process.env, fetchImpl = globalThis.fetch, { timeoutMs } = {}) {
  if (!env.INTELLIGENCE_URL) return null;
  return createIntelligenceClient({
    baseUrl: env.INTELLIGENCE_URL,
    timeoutMs: timeoutMs ?? (Number(env.INTELLIGENCE_TIMEOUT_MS) || 10000),
    fetchImpl,
  });
}

module.exports = { createIntelligenceClient, clientFromEnv, IntelligenceUnavailableError };
