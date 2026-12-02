const express = require('express');
const controller = require('../controllers/bookingPaymentController');

const router = express.Router();
router.use((req, res, next) => {
  res.set('Cache-Control', 'no-store');
  res.set('Referrer-Policy', 'no-referrer');
  res.set('X-Frame-Options', 'DENY');
  next();
});
const readForm = express.urlencoded({ extended: false, limit: '12kb', parameterLimit: 40 });
router.get('/checkout/:link', controller.open);
router.post('/checkout/:link', readForm, controller.submit);
router.post('/notify', readForm, controller.notify);
router.get('/return', controller.finish);
router.use((error, req, res, next) => {
  res.status(error.status ?? 503).send('Checkout is temporarily unavailable.');
});

module.exports = router;
