// Fixed-window limit of requests per client IP per minute. Each call keeps its own counts.
function rateLimit(perMinute, { maxClients = 10000 } = {}) {
  const counts = new Map();
  let resetAt = Date.now() + 60_000;
  return function limit(req, res, next) {
    if (Date.now() >= resetAt) {
      counts.clear();
      resetAt = Date.now() + 60_000;
    }
    const count = counts.get(req.ip) ?? 0;
    if (count >= perMinute || (count === 0 && counts.size >= maxClients)) {
      return res.status(429).json({ message: 'Too many requests. Try again shortly.' });
    }
    counts.set(req.ip, count + 1);
    next();
  };
}

module.exports = rateLimit;
