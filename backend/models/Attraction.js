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
  // Credit for a description taken from Wikipedia (DATA-04). Absent for curated text.
  descriptionSource: {
    type: new mongoose.Schema({
      name: { type: String, required: true, maxlength: 50 },
      title: { type: String, required: true, maxlength: 300 },
      url: { type: String, maxlength: 500 },
      license: { type: String, required: true, maxlength: 100 },
      licenseUrl: { type: String, maxlength: 300 },
    }, { _id: false }),
    default: undefined,
  },
  latitude: {
    type: Number,
    required: true
  },
  // Source of looked-up coordinates (DATA-05). Absent for curated or sampled coordinates.
  coordinateSource: {
    type: new mongoose.Schema({
      name: { type: String, required: true, enum: ['OpenStreetMap', 'Wikidata'] },
      ref: { type: String, maxlength: 100 },
      url: { type: String, maxlength: 500 },
      license: { type: String, required: true, maxlength: 100 },
      licenseUrl: { type: String, maxlength: 300 },
    }, { _id: false }),
    default: undefined,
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
  },
  // Sri Lankan tourism context (DATA-03), used by the knowledge graph and later ranking stages.
  province: { type: String, trim: true },
  avgRating: { type: Number, min: 0, max: 5 },
  // Calendar months (1–12) that the source names as the best time to visit, plus its wording.
  bestMonths: { type: [{ type: Number, min: 1, max: 12 }], default: undefined },
  bestTimeNote: { type: String, trim: true, maxlength: 300 },
  // Planner interests from the source tags (History, Nature, Beach, …).
  interests: { type: [String], default: undefined },
  budgetUsdLow: { type: Number, min: 0 },
  budgetUsdHigh: { type: Number, min: 0 },
  // core: backend/data/attractions.csv; lesser-known: backend/data/lesser_known_candidates_cleaned.csv.
  catalogSource: { type: String, enum: ['core', 'lesser-known'] },
  // Fields currently holding generated placeholder values awaiting data cleanup. A later import
  // with real values replaces them and drops the field from this list.
  sampleFields: { type: [String], default: undefined },
});

module.exports = mongoose.model('Attraction', attractionSchema);
