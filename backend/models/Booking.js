const mongoose = require('mongoose');

const statuses = ['pending', 'confirmed', 'completed', 'cancelled'];

const bookingSchema = new mongoose.Schema({
  guestName: { type: String, required: true, maxlength: 120 },
  guestEmail: { type: String, required: true, maxlength: 254 },
  type: { type: String, enum: ['attraction', 'itinerary'], default: 'attraction' },
  traveler: { type: mongoose.Schema.Types.ObjectId, ref: 'User', index: true },
  requestKey: { type: String, unique: true, sparse: true },
  attraction: { type: mongoose.Schema.Types.ObjectId, ref: 'Attraction', required: true },
  itinerary: {
    tripDays: Number,
    stops: [{ _id: false, attraction: mongoose.Schema.Types.ObjectId, name: String, day: Number }],
  },
  hotel: {
    id: mongoose.Schema.Types.ObjectId,
    name: String,
    district: String,
    checkoutDate: String,
  },
  pricing: {
    type: new mongoose.Schema({
      currency: String,
      demo: Boolean,
      admission: [{ _id: false, name: String, unit: Number, subtotal: Number, sample: Boolean }],
      lodging: {
        type: new mongoose.Schema({
          nightlyRateMinor: Number,
          nights: Number,
          subtotal: Number,
          sample: Boolean,
        }, { _id: false }),
      },
      platformFee: Number,
      total: Number,
    }, { _id: false }),
  },
  payment: {
    state: String,
    mode: { type: String, enum: ['local', 'sandbox', 'live'] },
    method: { type: String, enum: ['VISA', 'MASTER'] },
    orderId: { type: String, index: true, sparse: true },
    expiresAt: Date,
    reference: String,
  },
  attractionName: { type: String, required: true },
  visitDate: { type: String, required: true },
  partySize: { type: Number, required: true, min: 1, max: 1000 },
  status: { type: String, enum: statuses, default: 'pending', required: true },
}, {
  timestamps: true,
  toJSON: {
    transform(doc, result) {
      delete result.requestKey;
      if (result.payment) {
        delete result.payment.orderId;
        delete result.payment.expiresAt;
      }
      return result;
    },
  },
});

module.exports = { Booking: mongoose.model('Booking', bookingSchema), statuses };
