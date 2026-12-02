const Hotel = require('../models/Hotel');

function activeHotels() {
  return Hotel.find({ active: { $ne: false } }).select('name district nightlyRateMinor').sort({ name: 1, _id: 1 }).lean().exec();
}

function listForAdmin() {
  return Hotel.find().sort({ name: 1, _id: 1 }).lean().exec();
}

function update(id, fields) {
  return Hotel.findByIdAndUpdate(id, { $set: fields }, {
    returnDocument: 'after', runValidators: true,
  }).exec();
}

function countActive() {
  return Hotel.countDocuments({ active: { $ne: false } }).exec();
}

module.exports = { activeHotels, listForAdmin, update, countActive, create: fields => Hotel.create(fields) };
