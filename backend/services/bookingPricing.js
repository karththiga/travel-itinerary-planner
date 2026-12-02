const { createHash } = require('node:crypto');
const { AuthError } = require('./authService');

function demoEnabled() {
  return process.env.BOOKING_DEMO_MODE === 'true' &&
    process.env.NODE_ENV !== 'production' && process.env.PAYHERE_MODE !== 'live';
}

function sampleAdmission(place) {
  const prices = [25000, 40000, 65000, 90000, 120000];
  const digest = createHash('sha256').update(String(place._id ?? place.name)).digest();
  return prices[digest[0] % prices.length];
}

function hotelRate(hotel, demo = demoEnabled()) {
  if (Number.isSafeInteger(hotel.nightlyRateMinor) && hotel.nightlyRateMinor > 0) {
    return { nightlyRateMinor: hotel.nightlyRateMinor };
  }
  return demo ? { nightlyRateMinor: 750000, sample: true } : null;
}

function addLodging(pricing, rate, nights) {
  if (!rate) return pricing;
  const subtotal = rate.nightlyRateMinor * nights;
  const total = pricing.total + subtotal;
  if (!Number.isSafeInteger(total)) {
    throw new AuthError('INVALID_BOOKING', 'The booking amount is out of range.');
  }
  return { ...pricing, lodging: { ...rate, nights, subtotal }, total };
}

function quote(places, partySize) {
  const demo = demoEnabled();
  const fee = process.env.BOOKING_PLATFORM_FEE_MINOR ?? (demo ? '25000' : undefined);
  if (!/^\d+$/.test(fee ?? '') || !Number.isSafeInteger(Number(fee)) || Number(fee) < 1) {
    throw new AuthError('CHECKOUT_UNAVAILABLE', 'Booking pricing is temporarily unavailable.');
  }
  const platformFee = Number(fee);
  const admission = places.map(place => {
    const sample = demo && place.freeAdmission !== true && !(place.entryFee > 0);
    const unit = place.freeAdmission === true ? 0
      : place.entryFee > 0 ? Math.round(place.entryFee * 100) : sample ? sampleAdmission(place) : null;
    return { name: place.name, unit, subtotal: unit == null ? null : unit * partySize, ...(sample ? { sample } : {}) };
  });
  const total = admission.reduce((sum, line) => sum + (line.subtotal ?? 0), platformFee);
  if (!Number.isSafeInteger(total)) {
    throw new AuthError('INVALID_BOOKING', 'The booking amount is out of range.');
  }
  return { currency: 'LKR', admission, platformFee, total, ...(demo ? { demo } : {}) };
}

module.exports = { quote, demoEnabled, hotelRate, addLodging };
