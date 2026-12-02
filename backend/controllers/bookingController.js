const payment = require('../services/bookingPaymentService');
const bookings = require('../services/bookingService');
const { readToken } = require('./authController');

async function list(req, res) {
  res.json({ bookings: await bookings.list(readToken(req)) });
}

async function create(req, res) {
  const booking = await bookings.create(readToken(req), req.body);
  res.json({ booking });
}

async function hotels(req, res) {
  res.json({ hotels: await bookings.hotels(readToken(req), req.body) });
}

async function review(req, res) {
  res.json({ booking: await bookings.review(readToken(req), req.params.id) });
}

async function checkout(req, res) {
  res.json({ url: await payment.start(readToken(req), req.params.id, req.body) });
}

async function completeDemo(req, res) {
  res.json({ booking: await payment.completeDemo(readToken(req), req.params.id, req.body) });
}

module.exports = { list, create, hotels, review, checkout, completeDemo };
