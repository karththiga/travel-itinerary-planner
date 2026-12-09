const trips = require('../services/savedTripService');
const activeTrips = require('../services/activeTripService');
const { readToken } = require('./authController');

async function list(req, res) {
  res.json({ trips: await trips.list(readToken(req)) });
}

async function save(req, res) {
  res.json({ trip: await trips.save(readToken(req), req.body) });
}

async function remove(req, res) {
  await trips.remove(readToken(req), req.params.id);
  res.sendStatus(204);
}

// Active trips (ADAPT-01).
async function setStartDate(req, res) {
  res.json({ trip: await activeTrips.setStartDate(readToken(req), req.params.id, req.body) });
}

async function setActivityStatus(req, res) {
  res.json({ trip: await activeTrips.setStatus(readToken(req), req.params.id, req.params.activityId, req.body) });
}

async function check(req, res) {
  res.json(await activeTrips.check(readToken(req), req.params.id, req.body));
}

async function accept(req, res) {
  res.json({ trip: await activeTrips.accept(readToken(req), req.params.id, req.params.proposalId) });
}

module.exports = { list, save, remove, setStartDate, setActivityStatus, check, accept };
