const mongoose = require('mongoose');

// Relevance labels from the recommendations screen (REC-04): implicit actions (select, bookmark,
// remove) and explicit ratings (like, dislike, and the thumbs-down reasons visited and similar). A planning session is one visit to Recommended
// for You. `participant` is a one-way pseudonym of the signed-in account, so training can keep
// all of one person's sessions in the same split; it is absent when the request had no session.
const recommendationFeedbackSchema = new mongoose.Schema({
  sessionId: { type: String, required: true, match: /^[A-Za-z0-9-]{8,64}$/, index: true },
  participant: { type: String, match: /^p-[a-f0-9]{16}$/, index: true },
  attraction: { type: mongoose.Schema.Types.ObjectId, ref: 'Attraction', required: true },
  action: { type: String, required: true, enum: ['select', 'bookmark', 'remove', 'like', 'dislike', 'visited', 'similar'] },
  preferences: {
    type: new mongoose.Schema({
      interests: { type: [String], required: true },
      tripDays: { type: Number, required: true },
      budget: { type: Number, required: true },
      groupType: { type: String, required: true },
      transport: { type: String, required: true },
      groupSize: { type: Number, min: 1, max: 50 },
    }, { _id: false }),
    required: true,
  },
  createdAt: { type: Date, default: Date.now },
});

module.exports = mongoose.model('RecommendationFeedback', recommendationFeedbackSchema);
