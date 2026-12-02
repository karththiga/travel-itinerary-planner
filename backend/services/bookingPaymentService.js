const { createHash, randomBytes, timingSafeEqual } = require('node:crypto');
const { AuthError } = require('./authService');
const { owned, todayInSriLanka } = require('./bookingService');
const bookings = require('../repositories/bookingRepository');
const { demoEnabled } = require('./bookingPricing');

const md5 = value => createHash('md5').update(value).digest('hex').toUpperCase();
const orderIdFor = token => createHash('sha256').update(token).digest('hex').slice(0, 32);
const amountFor = booking => (booking.pricing.total / 100).toFixed(2);

function settings() {
  const { PAYHERE_MERCHANT_ID: merchant, PAYHERE_MERCHANT_SECRET: secret,
    PAYHERE_PUBLIC_URL: base, PAYHERE_MODE: mode } = process.env;
  let origin;
  try { origin = new URL(base); } catch { /* checked below */ }
  if (!merchant || !secret || origin?.protocol !== 'https:' || origin.origin !== base ||
      !['sandbox', 'live'].includes(mode)) {
    throw new AuthError('CHECKOUT_UNAVAILABLE', 'Online checkout is temporarily unavailable.');
  }
  return {
    mode, merchant, secretHash: md5(secret), base: base + '/api/payments',
    gateway: mode === 'live' ? 'https://www.payhere.lk/pay/checkout' : 'https://sandbox.payhere.lk/pay/checkout',
  };
}

function readCardMethod(body) {
  const method = body?.method;
  if (!['VISA', 'MASTER'].includes(method)) {
    throw new AuthError('INVALID_BOOKING', 'Choose Visa or Mastercard.');
  }
  return method;
}

async function start(token, id, body) {
  const booking = await owned(token, id);
  const method = readCardMethod(body);
  if (booking.pricing?.demo) {
    throw new AuthError('CHECKOUT_CONFLICT', 'Online card charging is unavailable for this booking.');
  }
  const { base, mode } = settings();
  const link = randomBytes(24).toString('base64url');
  const updated = booking.pricing && await bookings.updateMatching({
    _id: id, traveler: booking.traveler, status: 'pending', visitDate: { $gte: todayInSriLanka() },
    'pricing.total': booking.pricing.total,
    'payment.state': { $in: [null, 'ready', 'failed', 'cancelled'] },
  }, {
    payment: { state: 'ready', mode, method, orderId: orderIdFor(link), expiresAt: new Date(Date.now() + 15 * 60_000) },
  });
  if (!updated) throw new AuthError('CHECKOUT_CONFLICT', 'Checkout is unavailable for this booking. Refresh to see its status.');
  return base + '/checkout/' + link;
}

async function completeDemo(token, id, body) {
  const booking = await owned(token, id);
  const method = readCardMethod(body);
  if (!booking.pricing || !demoEnabled()) throw new AuthError('CHECKOUT_UNAVAILABLE', 'Checkout is temporarily unavailable.');
  const updated = await bookings.updateMatching({
    _id: id, traveler: booking.traveler, status: 'pending', visitDate: { $gte: todayInSriLanka() },
    'pricing.demo': true, 'pricing.total': booking.pricing.total, 'payment.state': null,
  }, {
    status: 'confirmed',
    payment: { state: 'paid', mode: 'local', method, reference: `DEMO-${id}` },
  });
  if (updated) return updated;
  const current = await owned(token, id);
  if (current.pricing?.demo && current.payment?.state === 'paid') return current;
  throw new AuthError('CHECKOUT_CONFLICT', 'Checkout is unavailable for this booking.');
}

function readyOrder(link) {
  return {
    'payment.orderId': orderIdFor(link), 'payment.state': 'ready',
    'payment.expiresAt': { $gt: new Date() }, status: 'pending',
    visitDate: { $gte: todayInSriLanka() },
  };
}

async function open(link) {
  settings();
  return bookings.findOne(readyOrder(link));
}

async function submit(link, billing) {
  const { merchant, secretHash, base, gateway, mode } = settings();
  const fields = {};
  for (const key of ['first_name', 'last_name', 'phone', 'address', 'city', 'country']) {
    const value = billing?.[key];
    if (typeof value !== 'string' || !value.trim() || value.length > 120) return { invalid: true };
    fields[key] = value.trim();
  }
  if (!/^\+?[0-9 ()-]{7,24}$/.test(fields.phone)) return { invalid: true };
  const booking = await bookings.updateMatching({ ...readyOrder(link), $or: [
    { 'payment.mode': mode }, { 'payment.mode': { $exists: false } },
  ] }, { 'payment.state': 'processing', 'payment.mode': mode });
  if (!booking) return null;
  const orderId = booking.payment.orderId;
  const amount = amountFor(booking);
  const currency = booking.pricing.currency;
  return { gateway, fields: {
    ...fields, merchant_id: merchant, order_id: orderId, amount, currency,
    ...(booking.payment.method ? { payment_method: booking.payment.method } : {}),
    email: booking.guestEmail, items: booking.attractionName,
    return_url: base + '/return', cancel_url: base + '/return', notify_url: base + '/notify',
    hash: md5(merchant + orderId + amount + currency + secretHash),
  } };
}

async function notify(body = {}) {
  const { merchant, secretHash, mode } = settings();
  const { merchant_id, order_id, payhere_amount, payhere_currency, status_code, md5sig, payment_id } = body;
  if (merchant_id !== merchant || payhere_currency !== 'LKR' ||
      ![order_id, payhere_amount, status_code, md5sig, payment_id].every(value => typeof value === 'string') ||
      !/^[a-f0-9]{32}$/.test(order_id) || !/^\d+\.\d{2}$/.test(payhere_amount) ||
      !/^[A-F0-9]{32}$/.test(md5sig) || !['2', '0', '-1', '-2', '-3'].includes(status_code) ||
      !payment_id || payment_id.length > 120) return false;
  const expected = md5(merchant + order_id + payhere_amount + payhere_currency + status_code + secretHash);
  if (!timingSafeEqual(Buffer.from(md5sig), Buffer.from(expected))) return false;

  const booking = await bookings.findOne({ 'payment.orderId': order_id, $or: [
    { 'payment.mode': mode }, { 'payment.mode': { $exists: false } },
  ] });
  if (!booking) return true;
  if (payhere_amount !== amountFor(booking)) return false;
  const criteria = { _id: booking.id, 'payment.orderId': order_id };
  if (status_code === '-3') {
    await bookings.updateMatching({ ...criteria, 'payment.state': { $in: ['paid', 'processing'] } }, {
      'payment.state': 'chargeback', 'payment.reference': payment_id,
    });
  } else if (status_code !== '0') {
    const state = { '2': 'paid', '-1': 'cancelled', '-2': 'failed' }[status_code];
    await bookings.updateMatching({ ...criteria, status: 'pending', 'payment.state': 'processing' }, {
      'payment.state': state, 'payment.reference': payment_id, 'payment.mode': mode,
      ...(state === 'paid' ? { status: 'confirmed' } : {}),
    });
  }
  return true;
}

module.exports = { start, completeDemo, open, submit, notify };
