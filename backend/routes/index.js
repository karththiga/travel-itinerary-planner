const express = require('express');
const auth = require('./auth');
const attractions = require('../controllers/attractionController');
const preferences = require('../controllers/preferenceController');

const recommendations = require('../controllers/recommendationController');
const travelTimes = require('../controllers/travelTimeController');
const intelligence = require('../controllers/intelligenceController');
const feedback = require('../controllers/feedbackController');
const itineraries = require('../controllers/itineraryController');
const limitFeedback = require('../middleware/limitFeedback');
const assistant = require('../controllers/assistantController');
const rateLimit = require('../middleware/rateLimit');

const router = express.Router();

router.use('/auth', auth);
router.use('/payments', require('./payments'));
router.use('/admin', require('./admin'));
router.get('/attractions', attractions.list);
router.post('/preferences', preferences.submit);

router.post('/recommendations', recommendations.recommend, recommendations.handleError);
router.post('/recommendations/feedback', limitFeedback, feedback.submit, feedback.handleError);
router.post('/travel-route', recommendations.route, recommendations.handleError);
router.post('/itineraries', itineraries.plan, itineraries.handleError);
router.post('/road-route', travelTimes.roadRoute, travelTimes.handleError);
router.post('/travel-times', travelTimes.matrix, travelTimes.handleError);
router.get('/intelligence/status', intelligence.status);
// A local model answers each request, so one client gets at most 20 per minute.
const limitAssistant = rateLimit(20);
router.post('/assistant/chat', limitAssistant, assistant.chat, assistant.handleError);
router.post('/assistant/explain', limitAssistant, assistant.explain, assistant.handleError);

module.exports = router;
