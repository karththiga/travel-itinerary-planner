const express = require('express');
const controller = require('../controllers/authController');
const bookings = require('../controllers/bookingController');
const trips = require('../controllers/savedTripController');
const limitAttempts = require('../middleware/limitAuthAttempts');

const router = express.Router();

router.use((req, res, next) => {
  res.set('Cache-Control', 'no-store');
  next();
});

router.post('/signup', limitAttempts, controller.signup);
router.post('/login', limitAttempts, controller.login);
router.post('/forgot-password', limitAttempts, controller.requestPasswordReset);
router.post('/reset-password', limitAttempts, controller.resetPassword);
router.get('/me', controller.profile);
router.patch('/me', limitAttempts, controller.updateProfile);
router.get('/me/bookmarks', controller.listBookmarks);
router.put('/me/bookmarks', controller.setBookmark);
router.get('/me/trips', trips.list);
router.post('/me/trips', trips.save);
router.delete('/me/trips/:id', trips.remove);
router.patch('/me/trips/:id', trips.setStartDate);
router.patch('/me/trips/:id/activities/:activityId', trips.setActivityStatus);
router.post('/me/trips/:id/check', trips.check);
router.post('/me/trips/:id/proposals/:proposalId/accept', trips.accept);
router.get('/me/bookings', bookings.list);
router.post('/me/bookings', bookings.create);
router.post('/me/bookings/:id/review', bookings.review);
router.post('/me/bookings/:id/checkout', bookings.checkout);
router.post('/me/bookings/:id/demo-payment', bookings.completeDemo);
router.post('/me/booking-hotels', bookings.hotels);
router.post('/logout', controller.logout);
router.use(controller.handleError);

module.exports = router;
