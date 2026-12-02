import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { request } from './api';
import { AttractionForm, BookingForm } from './Forms';
import { HotelForm, HotelTable, PaymentTable, Reports, paymentLabel, paymentStates, paymentStatus } from './Operations';
import sigiriya from '../../mobile/assets/images/sigiriya.jpg';
import './styles.css';

const sections = {
  attractions: { title: 'Attractions', record: 'attraction', action: 'Add attraction' },
  bookings: { title: 'Bookings', record: 'booking', action: 'New booking' },
  hotels: { title: 'Hotels', record: 'hotel', action: 'Add hotel' },
  payments: { title: 'Payments' },
  reports: { title: 'Reports' },
};

const bookingStatuses = ['pending', 'confirmed', 'completed', 'cancelled'];

function Brand() {
  return <div className="brand"><span className="brand-mark" aria-hidden="true">EL</span><div>ExploreLanka<small>Administration</small></div></div>;
}

function Login({ onSignIn, notice }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    const body = Object.fromEntries(new FormData(event.currentTarget));
    let token;
    try {
      ({ token } = await request('/auth/login', { method: 'POST', body }));
      const { user } = await request('/admin/session', { token });
      onSignIn({ token, user });
    } catch (failure) {
      if (token) request('/auth/logout', { token, method: 'POST' }).catch(() => {});
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <div className="login-shell">
        <figure className="login-illustration">
          <img src={sigiriya} alt="Illustration of Sigiriya rock fortress" />
          <figcaption>Sigiriya, Sri Lanka</figcaption>
        </figure>
        <section className="login-card">
          <Brand />
          <h1>Admin sign in</h1>
          <p className="login-description">Sign in to manage attractions and bookings.</p>
          {notice && <p className="notice" role="status">{notice}</p>}
          <form onSubmit={submit}>
            <fieldset disabled={busy}>
              <label>Email<input name="email" type="email" autoComplete="username" required /></label>
              <div className="password-field">
                <label htmlFor="admin-password">Password</label>
                <div className="password-control">
                  <input id="admin-password" name="password" type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password" required />
                  <button type="button" onClick={() => setShowPassword(!showPassword)}
                    aria-controls="admin-password">{showPassword ? 'Hide' : 'Show'} password</button>
                </div>
              </div>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="primary">{busy ? 'Signing in…' : 'Sign in'}</button>
            </fieldset>
          </form>
        </section>
      </div>
    </main>
  );
}

function AttractionTable({ rows, onEdit, onVisibility, busy }) {
  return (
    <table>
      <thead><tr><th>Attraction</th><th>Category</th><th>District</th><th>Visibility</th><th>Actions</th></tr></thead>
      <tbody>{rows.map((place) => (
        <tr key={place._id}>
          <td><strong>{place.name}</strong><small>{place.location}</small></td>
          <td>{place.category}</td><td>{place.district}</td>
          <td><span className={`badge ${place.archived ? 'archived' : 'active'}`}>{place.archived ? 'Archived' : 'Active'}</span></td>
          <td><div className="actions">
            <button disabled={busy} onClick={() => onEdit(place)}>Edit</button>
            <button disabled={busy} onClick={() => onVisibility(place)}>{place.archived ? 'Restore' : 'Archive'}</button>
          </div></td>
        </tr>
      ))}</tbody>
    </table>
  );
}

function BookingTable({ rows, onStatus, busy }) {
  return (
    <table>
      <thead><tr><th>Guest</th><th>Attraction</th><th>Visit date</th><th>Party size</th><th>Payment</th><th>Status</th></tr></thead>
      <tbody>{rows.map((booking) => (
        <tr key={booking._id}>
          <td><strong>{booking.guestName}</strong><small>{booking.guestEmail}</small></td>
          <td>
            {booking.attractionName}
            {booking.type === 'itinerary' && (
              <details>
                <summary>{booking.itinerary.tripDays} days · {booking.itinerary.stops.length} stops</summary>
                <ol>
                  {booking.itinerary.stops.map(stop => (
                    <li key={stop.attraction}>Day {stop.day} · {stop.name}</li>
                  ))}
                </ol>
                {booking.hotel?.name && <small>{booking.hotel.name} · Checkout {booking.hotel.checkoutDate}</small>}
              </details>
            )}
          </td>
          <td><time dateTime={booking.visitDate}>{booking.visitDate}</time></td>
          <td>{booking.partySize}</td>
          <td>
            {booking.pricing?.demo && <small>Demo · no money charged</small>}
            {booking.payment?.state === 'ready' ? 'Awaiting payment'
              : booking.payment?.state ?? (booking.traveler ? 'Unpaid' : 'Manual')}
            {booking.pricing && <small>{new Intl.NumberFormat('en-LK', {
              style: 'currency', currency: booking.pricing.currency,
            }).format(booking.pricing.total / 100)}</small>}
            {booking.payment?.reference && <small>{booking.payment.reference}</small>}
          </td>
          <td><select className={`booking-status ${booking.status}`} value={booking.status} disabled={busy}
            aria-label={`Status for ${booking.guestName}, ${booking.attractionName}, ${booking.visitDate}`}
            onChange={(event) => onStatus(booking, event.target.value)}>
            {bookingStatuses.map((status) => {
              const allowed = !booking.traveler || status === booking.status
                || (status === 'cancelled' && booking.payment?.state !== 'processing')
                || (['confirmed', 'completed'].includes(status) && booking.payment?.state === 'paid')
                || (status === 'completed' && booking.status === 'confirmed' && !booking.pricing);
              return <option key={status} value={status} disabled={!allowed}>{status}</option>;
            })}
          </select></td>
        </tr>
      ))}</tbody>
    </table>
  );
}

function Dashboard({ session, onEnd }) {
  const [section, setSection] = useState('attractions');
  const [records, setRecords] = useState(null);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  const [editor, setEditor] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const { title, record, action } = sections[section];
  const isCatalog = section === 'attractions';
  const isHotels = section === 'hotels';
  const isReports = section === 'reports';
  const isPayments = section === 'payments';
  const isLoaded = records?.section === section;
  const attractions = records?.attractions ?? [];
  const source = isLoaded && !isReports ? records[section] : [];
  const filters = isPayments ? paymentStates : isCatalog || isHotels ? ['active', 'archived'] : bookingStatuses;
  const statusFor = (row) => {
    if (isCatalog) return row.archived ? 'archived' : 'active';
    if (isHotels) return row.active === false ? 'archived' : 'active';
    return isPayments ? paymentStatus(row) : row.status;
  };
  const query = search.trim().toLowerCase();
  const rows = source.filter((row) => {
    const fields = isCatalog
      ? [row.name, row.location, row.district, row.category, ...(row.aliases ?? [])]
      : isHotels
        ? [row.name, row.district]
        : [row._id, row.guestName, row.guestEmail, row.attractionName, row.visitDate,
          row.payment?.reference, row.payment?.method, row.hotel?.name, ...(row.itinerary?.stops ?? []).map(stop => stop.name)];
    return (filter === 'all' || filter === statusFor(row)) &&
      fields.some((value) => value?.toLowerCase().includes(query));
  });

  useEffect(() => {
    const controller = new AbortController();
    const options = { token: session.token, signal: controller.signal };
    Promise.all([
      request(`/admin/${section}`, options),
      section === 'bookings' ? request('/admin/attractions', options) : {},
    ]).then(([result, catalog]) => {
      if (!controller.signal.aborted) setRecords({ section, ...result, ...catalog });
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if ([401, 403].includes(failure.status)) onEnd(failure.message);
      else setLoadError(failure.message);
    });
    return () => controller.abort();
  }, [session, section, revision, onEnd]);

  function navigate(next) {
    if (next === section) return;
    setSection(next);
    setRecords(null);
    setEditor(null);
    setSearch('');
    setFilter('all');
    setError('');
    setLoadError('');
    setNotice('');
  }

  async function mutate(path, method, body, message) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await request(path, { method, body, token: session.token });
      const saved = result[record];
      setRecords((current) => {
        const items = current[section];
        const updated = items.some((item) => item._id === saved._id)
          ? items.map((item) => item._id === saved._id ? saved : item)
          : [...items, saved];
        updated.sort(isCatalog || isHotels
          ? (a, b) => a.name.localeCompare(b.name)
          : (a, b) => b.visitDate.localeCompare(a.visitDate) || b._id.localeCompare(a._id));
        return { ...current, [section]: updated };
      });
      setEditor(null);
      setNotice(message);
    } catch (failure) {
      if ([401, 403].includes(failure.status)) onEnd(failure.message);
      else setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  function refresh() {
    setLoadError('');
    setRevision((value) => value + 1);
  }

  async function logout() {
    setBusy(true);
    setError('');
    try {
      await request('/auth/logout', { method: 'POST', token: session.token });
      onEnd('');
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const totals = source.reduce((counts, row) => {
    const status = statusFor(row);
    counts[status] = (counts[status] ?? 0) + 1;
    return counts;
  }, {});
  return (
    <div className="layout">
      <aside>
        <Brand />
        <nav aria-label="Administration">
          {Object.entries(sections).map(([key, item]) => (
            <button key={key} disabled={busy} aria-current={section === key ? 'page' : undefined}
              onClick={() => navigate(key)}>{item.title}</button>
          ))}
        </nav>
        <div className="account"><small>{session.user.email}</small><button disabled={busy} onClick={logout}>Sign out</button></div>
      </aside>
      <main className="workspace">
        <header className="heading">
          <h1>{title}</h1>
          {action ? <button className="primary" disabled={!isLoaded || busy || Boolean(editor)}
            onClick={() => { setEditor({}); setError(''); setNotice(''); }}>{action}</button>
            : <button disabled={busy} onClick={refresh}>Refresh {title.toLowerCase()}</button>}
        </header>
        {notice && <p className="notice" role="status">{notice}</p>}
        {!editor && error && <p className="error" role="alert">{error}</p>}
        {editor && (
          <section className="panel editor">
            <header className="heading"><h2>{editor._id ? `Edit ${record}` : action}</h2>
              <button disabled={busy} onClick={() => { setEditor(null); setError(''); }}>Cancel</button>
            </header>
            {isCatalog
              ? <AttractionForm record={editor} busy={busy} error={error} onSubmit={(fields) => mutate(
                editor._id ? `/admin/attractions/${editor._id}` : '/admin/attractions',
                editor._id ? 'PUT' : 'POST', fields, 'Attraction saved.',
              )} />
              : isHotels
                ? <HotelForm record={editor} busy={busy} error={error} onSubmit={(fields) => mutate(
                  editor._id ? `/admin/hotels/${editor._id}` : '/admin/hotels',
                  editor._id ? 'PUT' : 'POST', fields, 'Hotel saved.',
                )} />
                : <BookingForm attractions={attractions} busy={busy} error={error}
                onSubmit={(fields) => mutate('/admin/bookings', 'POST', fields, 'Booking created.')} />}
          </section>
        )}
        {isLoaded && !isReports && (
          <div className="status-filters" role="group" aria-label={isCatalog || isHotels ? 'Filter by visibility' : 'Filter by status'}>
            <button aria-pressed={filter === 'all'} onClick={() => setFilter('all')}>
              All {title.toLowerCase()} <strong>{source.length}</strong>
            </button>
            {filters.map((value) => (
              <button key={value} aria-pressed={filter === value} onClick={() => setFilter(value)}>
                {isPayments ? paymentLabel(value) : value} <strong>{totals[value] ?? 0}</strong>
              </button>
            ))}
          </div>
        )}
        {isReports && isLoaded && !loadError ? <Reports report={records.report} /> : (
          <section className="panel" aria-label={title}>
            {!isReports && (
            <div className="toolbar">
              <label>Search {title.toLowerCase()}<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
              {isLoaded && <p className="result-count" aria-live="polite">{rows.length} of {source.length} {title.toLowerCase()}</p>}
              {section === 'bookings' && <button disabled={busy} onClick={refresh}>Refresh bookings</button>}
            </div>
            )}
            {loadError ? <div className="empty"><p role="alert" className="error">{loadError}</p>
              <button onClick={refresh}>Retry</button></div>
              : !isLoaded ? <p className="empty" role="status">Loading {title.toLowerCase()}…</p>
                : !rows.length ? <p className="empty">{source.length ? 'No matching records.' : `No ${title.toLowerCase()} yet.`}</p>
                  : <div className="table-scroll">{isCatalog
                    ? <AttractionTable rows={rows} busy={busy || Boolean(editor)}
                      onEdit={(place) => { setEditor(place); setError(''); setNotice(''); }}
                      onVisibility={(place) => mutate(`/admin/attractions/${place._id}/visibility`, 'PATCH',
                        { archived: !place.archived }, place.archived ? 'Attraction restored.' : 'Attraction archived.')} />
                    : isHotels
                      ? <HotelTable rows={rows} busy={busy || Boolean(editor)}
                        onEdit={(hotel) => { setEditor(hotel); setError(''); setNotice(''); }}
                        onVisibility={(hotel) => mutate(`/admin/hotels/${hotel._id}/visibility`, 'PATCH',
                          { active: hotel.active === false }, hotel.active === false ? 'Hotel restored.' : 'Hotel archived.')} />
                      : isPayments ? <PaymentTable rows={rows} /> : <BookingTable rows={rows} busy={busy || Boolean(editor)}
                      onStatus={(booking, status) => mutate(`/admin/bookings/${booking._id}/status`, 'PATCH',
                        { status }, 'Booking status updated.')} />}
                  </div>}
          </section>
        )}
      </main>
    </div>
  );
}

function App() {
  const [session, setSession] = useState(null);
  const [notice, setNotice] = useState('');
  const endSession = React.useCallback((message) => {
    setSession(null);
    setNotice(message);
  }, []);
  return session ? <Dashboard session={session} onEnd={endSession} /> : <Login notice={notice} onSignIn={setSession} />;
}

createRoot(document.getElementById('root')).render(<App />);
