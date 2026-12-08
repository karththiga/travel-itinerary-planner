const mongoose = require('mongoose');

// Implicit relevance labels from the recommendations screen (REC-04). A planning session is
// one visit to Recommended for You, so training can group labels by traveller session.
const recommendationFeedbackSchema = new mongoose.Schema({
  sessionId: { type: String, required: true, match: /^[A-Za-z0-9-]{8,64}$/, index: true },
  attraction: { type: mongoose.Schema.Types.ObjectId, ref: 'Attraction', required: true },
  action: { type: String, required: true, enum: ['select', 'bookmark', 'remove'] },
  preferences: {
    type: new mongoose.Schema({
      interests: { type: [String], required: true },
      tripDays: { type: Number, required: true },
      budget: { type: Number, required: true },
      groupType: { type: String, required: true },
      transport: { type: String, required: true },
    }, { _id: false }),
    required: true,
  },
  createdAt: { type: Date, default: Date.now },
});

module.exports = mongoose.model('RecommendationFeedback', recommendationFeedbackSchema);
