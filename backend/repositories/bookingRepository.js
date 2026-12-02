const { Booking } = require('../models/Booking');

function list() {
  return Booking.find().sort({ visitDate: -1, _id: -1 }).exec();
}

function create(fields) {
  return Booking.create(fields);
}

function listForTraveler(traveler) {
  return Booking.find({ traveler }).select('-requestKey').sort({ createdAt: -1 }).exec();
}

function findRequest(requestKey) {
  return Booking.findOne({ requestKey }).exec();
}

function findOne(criteria) {
  return Booking.findOne(criteria).exec();
}

function updateMatching(criteria, fields) {
  return Booking.findOneAndUpdate(criteria, { $set: fields }, { returnDocument: 'after', runValidators: true }).exec();
}

function listPayments() {
  return Booking.find({ traveler: { $exists: true } })
    .select('guestName guestEmail attractionName visitDate status pricing payment')
    .sort({ createdAt: -1, _id: -1 }).exec();
}

async function report() {
  const [result] = await Booking.aggregate([
    { $facet: {
      statuses: [{ $group: { _id: '$status', count: { $sum: 1 } } }],
      collections: [
        { $match: { 'payment.state': 'paid', 'pricing.currency': 'LKR' } },
        { $group: {
          _id: { $cond: ['$pricing.demo', 'local', { $ifNull: ['$payment.mode', 'unknown'] }] },
          count: { $sum: 1 },
          total: { $sum: '$pricing.total' },
          platformFees: { $sum: '$pricing.platformFee' },
        } },
      ],
      monthlyBookings: [
        { $match: { createdAt: { $type: 'date' } } },
        { $group: {
          _id: { $dateToString: { format: '%Y-%m', date: '$createdAt', timezone: 'Asia/Colombo' } },
          count: { $sum: 1 },
        } },
        { $sort: { _id: -1 } },
        { $limit: 12 },
      ],
    } },
  ]).exec();
  return result;
}

module.exports = { list, listPayments, report, create, findOne, updateMatching, listForTraveler, findRequest, ensureIndexes: () => Booking.init() };
