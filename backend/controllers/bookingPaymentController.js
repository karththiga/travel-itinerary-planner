const payment = require('../services/bookingPaymentService');

const escape = value => String(value).replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[character]);

function page(res, title, content) {
  return res.type('html').send(`<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>${title}</title>
    </head><body><main><h1>${title}</h1>${content}</main></body></html>`);
}

function expired(res) {
  return page(res.status(410), 'Checkout link unavailable', '<p>Return to ExploreLanka and refresh your booking.</p>');
}

function billingPage(res, booking, invalid = false) {
  const fields = [
    ['first_name', 'First name', 'given-name'], ['last_name', 'Last name', 'family-name'],
    ['phone', 'Phone number', 'tel'], ['address', 'Billing address', 'street-address'],
    ['city', 'City', 'address-level2'], ['country', 'Country', 'country-name'],
  ];
  return page(res, 'ExploreLanka payment', `
    <p>${escape(booking.attractionName)} · LKR ${(booking.pricing.total / 100).toFixed(2)}</p>
    ${invalid ? '<p role="alert">Check that all billing fields and the phone number are valid.</p>' : ''}
    <form method="post">
      ${fields.map(([name, label, autocomplete]) => `<p><label>${label}
        <input name="${name}" autocomplete="${autocomplete}" maxlength="120"
          type="${name === 'phone' ? 'tel' : 'text'}" required></label></p>`).join('')}
      <button>Continue to PayHere</button>
    </form>`);
}

async function open(req, res) {
  const booking = await payment.open(req.params.link);
  return booking ? billingPage(res, booking) : expired(res);
}

async function submit(req, res) {
  const result = await payment.submit(req.params.link, req.body);
  if (!result) return expired(res);
  if (result.invalid) {
    const booking = await payment.open(req.params.link);
    return booking ? billingPage(res.status(400), booking, true) : expired(res);
  }
  res.set('Referrer-Policy', 'origin');
  return page(res, 'Opening PayHere', `
    <form id="checkout" method="post" action="${result.gateway}">
      ${Object.entries(result.fields).map(([name, value]) =>
        `<input type="hidden" name="${name}" value="${escape(value)}">`).join('')}
      <noscript><button>Open PayHere</button></noscript>
    </form>
    <script>document.getElementById('checkout').submit()</script>`);
}

async function notify(req, res) {
  if (!await payment.notify(req.body)) return res.sendStatus(400);
  return res.sendStatus(200);
}

function finish(req, res) {
  return page(res, 'Return to ExploreLanka', '<p>Open My bookings and refresh to see your payment and booking status.</p>');
}

module.exports = { open, submit, notify, finish };
