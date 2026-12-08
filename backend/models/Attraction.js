const mongoose = require('mongoose');

const attractionSchema = new mongoose.Schema({
  archived: { type: Boolean, default: false },
  regionalSeedKey: { type: String, select: false },
  // attraction_id from backend/data/attractions.csv (e.g. A001); lets the catalog import re-run safely.
  catalogId: { type: String, select: false, index: { unique: true, sparse: true } },
  name: {
    type: String,
    required: true
  },
  aliases: {
    type: [String],
    default: undefined
  },
  location: {
    type: String,
    required: true
  },
  district: {
    type: String,
    required: true
  },
  category: {
    type: String,
    required: true
  },
  description: {
    type: String
  },
  latitude: {
    type: Number,
    required: true
  },
  longitude: {
    type: Number,
    required: true
  },
  openingTime: {
    type: String
  },
  closingTime: {
    type: String
  },
  estimatedVisitDuration: {
    type: Number
  },
  // Foreign adult admission in LKR (upper bound of a range). Used for budgets and bookings.
  entryFee: { type: Number, min: 0 },
  // Local (Sri Lankan resident) admission in LKR (upper bound of a range).
  localEntryFee: { type: Number, min: 0 },
  freeAdmission: { type: Boolean, default: undefined },
  // Photo served by this API (path under /images) and the credit its licence requires.
  photo: {
    type: new mongoose.Schema({
      url: { type: String, required: true, match: /^\/images\/[\w./-]+$/ },
      author: { type: String, required: true, maxlength: 300 },
      license: { type: String, required: true, maxlength: 100 },
      licenseUrl: { type: String, maxlength: 300 },
      sourceUrl: { type: String, maxlength: 500 },
      caption: { type: String, trim: true, maxlength: 160 },
    }, { _id: false }),
    default: undefined,
  },
  // Source fee text kept verbatim: ranges, "estimated", per-boat or per-group terms.
  entryFeeNote: { type: String, trim: true, maxlength: 500 },
  environment: {
    type: String,
    enum: ['Indoor', 'Outdoor', 'Both']
  },
  popularityScore: {
    type: Number,
    default: 0
  }
});

module.exports = mongoose.model('Attraction', attractionSchema);
