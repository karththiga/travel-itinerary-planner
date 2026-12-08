// At most 60 feedback requests per client IP per minute, so one client cannot flood training data.
const counts = new Map();
let resetAt = Date.now() + 60_000;

function limitFeedback(req, res, next) {
  if (Date.now() >= resetAt) {
    counts.clear();
    resetAt = Date.now() + 60_000;
  }
  const count = counts.get(req.ip) ?? 0;
  if (count >= 60 || (count === 0 && counts.size >= 10000)) {
    return res.status(429).json({ message: 'Too many requests. Try again shortly.' });
  }
  counts.set(req.ip, count + 1);
  next();
}

module.exports = limitFeedback;
