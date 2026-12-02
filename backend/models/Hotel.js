const mongoose = require('mongoose');

const hotelSchema = new mongoose.Schema({
  name: { type: String, required: true, trim: true, maxlength: 160 },
  district: { type: String, required: true, trim: true, maxlength: 160 },
  nightlyRateMinor: {
    type: Number, min: 1, max: Math.floor(Number.MAX_SAFE_INTEGER / 365),
    validate: Number.isSafeInteger,
  },
  active: { type: Boolean, default: true },
});

module.exports = mongoose.model('Hotel', hotelSchema);
