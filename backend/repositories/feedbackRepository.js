const RecommendationFeedback = require('../models/RecommendationFeedback');

function record(events) {
  return RecommendationFeedback.insertMany(events, { ordered: false });
}

// Every event in creation order, for the training export.
function listAll() {
  return RecommendationFeedback.find().sort({ createdAt: 1, _id: 1 }).lean().exec();
}

module.exports = { record, listAll };
