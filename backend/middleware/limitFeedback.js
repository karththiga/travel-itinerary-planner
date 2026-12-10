// At most 60 feedback requests per client IP per minute, so one client cannot flood training data.
module.exports = require('./rateLimit')(60);
