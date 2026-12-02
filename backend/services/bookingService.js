const { createHash } = require('node:crypto');
const auth = require('./authService');
const bookings = require('../repositories/bookingRepository');
const attractions = require('../repositories/attractionRepository');
const hotels = require('../repositories/hotelRepository');
const { quote, hotelRate, addLodging, demoEnabled } = require('./bookingPricing');

const objectId = /^[a-f0-9]{24}$/;

function invalid(message) {
  throw new auth.AuthError('INVALID_BOOKING', message);
}

function readSelection(input) {
  const { type, attractionIds, tripDays } = input;
  const itinerary = type === 'itinerary';
  if ((!itinerary && type !== 'attraction') || !Array.isArray(attractionIds) ||
      attractionIds.length < 1 || attractionIds.length > (itinerary ? 12 : 1) ||
      new Set(attractionIds).size !== attractionIds.length ||
      !attractionIds.every(id => typeof id === 'string' && objectId.test(id)) ||
      (itinerary && (!Number.isInteger(tripDays) || tripDays < 1 || tripDays > 365))) {
    invalid('Choose a valid attraction or itinerary of up to 365 days.');
  }
  return { type, attractionIds, tripDays: itinerary ? tripDays : 1 };
}

async function loadPlaces(ids) {
  const byId = new Map((await attractions.listByIds(ids)).map(place => [String(place._id), place]));
  if (ids.some(id => !byId.has(id))) invalid('A selected attraction is no longer available.');
  return ids.map(id => byId.get(id));
}

async function matchingHotels(places) {
  const districts = new Set(places.map(place => place.district?.trim().toLowerCase()).filter(Boolean));
  return (await hotels.activeHotels()).filter(hotel => districts.has(hotel.district.trim().toLowerCase()));
}

async function list(token) {
  const user = await auth.profile(token);
  return bookings.listForTraveler(user.id);
}

async function hotelOptions(token, body) {
  await auth.profile(token);
  const selection = readSelection(body ?? {});
  if (selection.type !== 'itinerary') invalid('Hotels are available for itinerary requests.');
  const options = await matchingHotels(await loadPlaces(selection.attractionIds));
  return options.flatMap(hotel => {
    const rate = hotelRate(hotel);
    return rate ? [{ ...hotel, ...rate }] : [];
  });
}

function todayInSriLanka() {
  return new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10);
}

function readDate(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    invalid('Choose a valid visit date.');
  }
  const date = new Date(value);
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) {
    invalid('Choose a valid visit date.');
  }
  return date;
}

async function create(token, body) {
  const user = await auth.profile(token);
  const input = body ?? {};
  const { type, attractionIds, tripDays } = readSelection(input);
  const { visitDate, partySize, hotelId } = input;
  const date = readDate(visitDate);
  if (!Number.isInteger(partySize) || partySize < 1 || partySize > 1000) {
    invalid('Enter a party size from 1 to 1000.');
  }
  if (hotelId != null && (type !== 'itinerary' || typeof hotelId !== 'string' || !objectId.test(hotelId))) {
    invalid('Choose a valid hotel or continue without a hotel.');
  }
  const requestKey = createHash('sha256')
    .update(JSON.stringify([user.id, type, attractionIds, tripDays, visitDate, partySize, hotelId ?? null]))
    .digest('hex');
  const existing = await bookings.findRequest(requestKey);
  if (existing) return addPricing(existing);
  if (visitDate < todayInSriLanka()) invalid('Choose today or a future date.');

  const places = await loadPlaces(attractionIds);
  const fields = {
    type, traveler: user.id, requestKey, visitDate, partySize,
    pricing: quote(places, partySize),
    guestName: user.fullName || user.email.slice(0, 120), guestEmail: user.email,
    attractionName: places[0].name,
    attraction: places[0]._id,
  };
  if (type === 'itinerary') {
    const plannedDays = Math.min(tripDays, places.length);
    fields.itinerary = {
      tripDays,
      stops: places.map((place, index) => ({
        attraction: place._id,
        name: place.name,
        day: Math.floor(index * plannedDays / places.length) + 1,
      })),
    };
    fields.attractionName = `${places[0].name} itinerary`;
  }
  if (hotelId != null) {
    const hotel = (await matchingHotels(places)).find(option => String(option._id) === hotelId);
    if (!hotel) invalid('This hotel is no longer available for the itinerary.');
    const rate = hotelRate(hotel);
    if (!rate) invalid('This hotel has no nightly rate. Choose another hotel or continue without one.');
    const nights = Math.max(1, tripDays - 1);
    fields.pricing = addLodging(fields.pricing, rate, nights);
    date.setUTCDate(date.getUTCDate() + nights);
    fields.hotel = {
      id: hotel._id, name: hotel.name, district: hotel.district,
      checkoutDate: date.toISOString().slice(0, 10),
    };
  }

  try {
    return await bookings.create(fields);
  } catch (error) {
    if (error.code === 11000) {
      const concurrent = await bookings.findRequest(requestKey);
      if (concurrent) return concurrent;
    }
    throw error;
  }
}

async function addPricing(booking) {
  const previous = booking.pricing;
  const upgradeHotel = booking.hotel?.id && !previous?.lodging && !booking.payment?.state;
  if (booking.status !== 'pending' || (previous && !upgradeHotel)) return booking;
  if (booking.visitDate < todayInSriLanka()) invalid('This booking date has passed.');
  const ids = booking.type === 'itinerary'
    ? booking.itinerary.stops.map(stop => String(stop.attraction))
    : [String(booking.attraction)];
  let pricing = previous ?? quote(await loadPlaces(ids), booking.partySize);
  if (upgradeHotel) {
    const hotel = (await matchingHotels(await loadPlaces(ids)))
      .find(option => String(option._id) === String(booking.hotel.id));
    const rate = hotel && hotelRate(hotel, pricing.demo === true && demoEnabled());
    if (!rate) {
      if (previous) return booking;
      invalid('This hotel has no available nightly rate.');
    }
    pricing = addLodging(pricing, rate, Math.max(1, booking.itinerary.tripDays - 1));
  }
  const updated = await bookings.updateMatching({
    _id: booking.id, status: 'pending',
    ...(previous
      ? { 'pricing.lodging': { $exists: false }, 'payment.state': null }
      : { pricing: { $exists: false } }),
  }, { pricing });
  return updated ?? bookings.findOne({ _id: booking.id });
}

async function owned(token, id) {
  const user = await auth.profile(token);
  const booking = objectId.test(id) && await bookings.findOne({ _id: id, traveler: user.id });
  if (!booking) throw new auth.AuthError('BOOKING_NOT_FOUND', 'Booking not found.');
  return booking;
}

async function review(token, id) {
  return addPricing(await owned(token, id));
}

module.exports = { list, create, hotels: hotelOptions, review, owned, todayInSriLanka };
