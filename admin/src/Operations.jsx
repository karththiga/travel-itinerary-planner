import React from 'react';

const money = new Intl.NumberFormat('en-LK', { style: 'currency', currency: 'LKR' });
const lkr = (minor) => money.format(minor / 100);
const count = new Intl.NumberFormat('en-LK');
const paymentLabels = {
  unpaid: 'Unpaid', ready: 'Awaiting payment', processing: 'Processing',
  paid: 'Paid', failed: 'Failed', cancelled: 'Cancelled', chargeback: 'Chargeback',
};

export const paymentStates = Object.keys(paymentLabels);
export const paymentLabel = (state) => paymentLabels[state] ?? state;
export const paymentStatus = (record) => record.payment?.state ?? 'unpaid';

export function HotelForm({ record, busy, error, onSubmit }) {
  function submit(event) {
    event.preventDefault();
    const { nightlyRate, ...fields } = Object.fromEntries(new FormData(event.currentTarget));
    onSubmit({ ...fields, nightlyRateMinor: Math.round(Number(nightlyRate) * 100) });
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={busy}>
        <div className="fields">
          <label>Hotel name<input name="name" required maxLength={160} defaultValue={record.name ?? ''} /></label>
          <label>District<input name="district" required maxLength={160} defaultValue={record.district ?? ''} /></label>
          <label>Nightly rate (LKR)<input name="nightlyRate" type="number" min="0.01" step="0.01" required
            defaultValue={record.nightlyRateMinor == null ? '' : record.nightlyRateMinor / 100} /></label>
        </div>
        <p className="form-hint">Use the district name from the attraction catalog so the hotel appears in matching itineraries.</p>
        {error && <p role="alert" className="error">{error}</p>}
        <button className="primary">{busy ? 'Saving…' : 'Save hotel'}</button>
      </fieldset>
    </form>
  );
}

export function HotelTable({ rows, onEdit, onVisibility, busy }) {
  return (
    <table>
      <thead><tr><th>Hotel</th><th>District</th><th>Nightly rate</th><th>Visibility</th><th>Actions</th></tr></thead>
      <tbody>{rows.map((hotel) => (
        <tr key={hotel._id}>
          <td><strong>{hotel.name}</strong></td>
          <td>{hotel.district}</td>
          <td>{hotel.nightlyRateMinor == null ? 'Price not listed' : lkr(hotel.nightlyRateMinor)}</td>
          <td><span className={hotel.active === false ? 'badge archived' : 'badge active'}>
            {hotel.active === false ? 'Archived' : 'Active'}
          </span></td>
          <td><div className="actions">
            <button disabled={busy} onClick={() => onEdit(hotel)}>Edit</button>
            <button disabled={busy} onClick={() => onVisibility(hotel)}>{hotel.active === false ? 'Restore' : 'Archive'}</button>
          </div></td>
        </tr>
      ))}</tbody>
    </table>
  );
}

const modeLabels = { live: 'Live', local: 'Local checkout', sandbox: 'Sandbox', unknown: 'Unclassified' };
const methodLabels = { VISA: 'Visa', MASTER: 'Mastercard' };

export function PaymentTable({ rows }) {
  return (
    <table>
      <thead><tr><th>Traveler</th><th>Booking</th><th>Quoted total</th><th>Payment</th><th>Reference</th></tr></thead>
      <tbody>{rows.map((row) => {
        const state = paymentStatus(row);
        const mode = row.pricing?.demo ? 'local' : row.payment?.mode;
        const tone = state === 'paid' ? 'confirmed'
          : ['unpaid', 'ready', 'processing'].includes(state) ? 'pending' : 'archived';
        return (
          <tr key={row._id}>
            <td><strong>{row.guestName}</strong><small>{row.guestEmail}</small></td>
            <td>{row.attractionName}<small>{row.visitDate} · {row.status}</small></td>
            <td>{row.pricing?.currency === 'LKR' ? lkr(row.pricing.total) : '—'}</td>
            <td><span className={`badge ${tone}`}>{paymentLabel(state)}</span>
              {methodLabels[row.payment?.method] && <small>{methodLabels[row.payment.method]}</small>}
              {(mode || row.payment?.state) && <small>{modeLabels[mode ?? 'unknown']}</small>}
            </td>
            <td>{row.payment?.reference && <strong className="reference">{row.payment.reference}</strong>}
              <small className="reference">Booking {row._id}</small>
            </td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}

export function Reports({ report }) {
  const live = report.collections.live;
  const metrics = [
    ['Registered accounts', count.format(report.accounts)],
    ['Traveler accounts', count.format(report.travelers)],
    ['Total bookings', count.format(Object.values(report.bookings).reduce((sum, value) => sum + value, 0))],
    ['Active hotels', count.format(report.activeHotels)],
    ['Live gross collections', lkr(live?.total ?? 0)],
    ['Live platform fees', lkr(live?.platformFees ?? 0)],
  ];
  const months = report.monthlyBookings;
  const highest = Math.max(1, ...months.map(({ count: value }) => value));

  return (
    <>
      <dl className="report-metrics">
        {metrics.map(([label, value]) => <div className="panel" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      <div className="report-grid">
        <section className="panel report-panel">
          <h2>Bookings by month</h2>
          {months.length ? <ul className="month-chart">
            {months.map(({ month, count: value }) => <li key={month}>
              <span>{month}</span><meter min={0} max={highest} value={value} aria-label={`Bookings in ${month}`} />
              <strong>{count.format(value)}</strong>
            </li>)}
          </ul> : <p className="form-hint">No booking activity yet.</p>}
        </section>
        <section className="panel report-panel">
          <h2>Bookings by status</h2>
          <dl className="report-breakdown">
            {['pending', 'confirmed', 'completed', 'cancelled'].map((status) => (
              <div key={status}><dt>{status}</dt><dd>{count.format(report.bookings[status] ?? 0)}</dd></div>
            ))}
          </dl>
        </section>
      </div>
      <section className="panel report-panel">
        <h2>Collections by checkout type</h2>
        <p className="form-hint">All-time paid records in LKR. Figures exclude chargebacks. Platform fees are before processor fees and other costs.</p>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Checkout type</th><th>Paid bookings</th><th>Gross collections</th><th>Platform fees</th></tr></thead>
            <tbody>{Object.entries(modeLabels).map(([mode, label]) => (
              <tr key={mode}>
                <td>{label}</td>
                <td>{count.format(report.collections[mode]?.count ?? 0)}</td>
                <td>{lkr(report.collections[mode]?.total ?? 0)}</td>
                <td>{lkr(report.collections[mode]?.platformFees ?? 0)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </>
  );
}
