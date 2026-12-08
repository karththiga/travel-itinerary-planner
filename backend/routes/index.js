const express = require('express');
const auth = require('./auth');
const attractions = require('../controllers/attractionController');
const preferences = require('../controllers/preferenceController');

const recommendations = require('../controllers/recommendationController');
const travelTimes = require('../controllers/travelTimeController');

const router = express.Router();

router.use('/auth', auth);
router.use('/payments', require('./payments'));
router.use('/admin', require('./admin'));
router.get('/attractions', attractions.list);
router.post('/preferences', preferences.submit);

router.post('/recommendations', recommendations.recommend, recommendations.handleError);
router.post('/travel-route', recommendations.route, recommendations.handleError);
router.post('/road-route', travelTimes.roadRoute, travelTimes.handleError);
router.post('/travel-times', travelTimes.matrix, travelTimes.handleError);

module.exports = router;
