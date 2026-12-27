const RecommendationFeedback = require('../models/RecommendationFeedback');

function record(events) {
  return RecommendationFeedback.insertMany(events, { ordered: false });
}

// Every event in creation order, for the training export; with `since`, only events from then on.
function listAll({ since } = {}) {
  return RecommendationFeedback.find(since ? { createdAt: { $gte: since } } : {})
    .sort({ createdAt: 1, _id: 1 }).lean().exec();
}

module.exports = { record, listAll };
