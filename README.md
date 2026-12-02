# travel-itinerary-planner
Context Aware Personalized Travel Itinerary Planner Using Machine Learning and Route Optimization for Sri Lanka

## Local development

Set `MONGODB_URI` in `backend/.env` to your MongoDB connection string, then run:

```sh
cd backend
npm ci
node server.js
```

On startup, the server adds any missing bundled regional attractions to the configured MongoDB catalog. The server defaults to port 3000. Set `PORT` to override it. From `mobile/`, run `flutter pub get` and `flutter run` on the Android emulator or iOS simulator. Start the iOS Simulator with `open -a Simulator` on macOS and use `flutter devices` to find its ID. See the [iOS setup](mobile/README.md) for device signing and API configuration. For a different API address, pass `--dart-define=API_BASE_URL=https://your-api.example.com` with the actual URL and no trailing slash.

## Project records

- [Project requirements](docs/requirements.md)
- [Technical decisions](docs/technical-decisions.md)
- [Agent and documentation update instructions](AGENTS.md)

Password recovery uses Resend. Configure `RESEND_API_KEY` and `PASSWORD_RESET_FROM` in the backend environment. The sender must use a verified Resend domain.

## Admin dashboard

Start the backend with its existing MongoDB configuration. Create the administrator's account using the existing signup flow, then run the following in `mongosh` connected to the backend's database. Use the account's normalized email address.

```javascript
db.users.updateOne({ email: 'admin@example.com' }, { $set: { role: 'admin' } })
```

To revoke access, set that account's role to `traveler`. Role changes apply on the next admin request. Use Node.js 20.19+ or 22.12+ to run the frontend tooling.

```sh
cd admin
npm ci
npm run dev
```

Open the URL printed by Vite and sign in with the administrator account. Run `npm run build` for the production bundle in `admin/dist`. For a separate API origin, set `VITE_API_BASE_URL` to its HTTPS URL including `/api` before building.

## Traveler bookings

In the mobile app, open a catalog attraction and tap **Book attraction**, or open an itinerary preview and tap **Book itinerary**. Enter the date and party size. After confirming an itinerary, choose an available catalog hotel or continue without one. Review admission, any selected hotel charge, and the platform charge, then tap **Confirm and pay** to open PayHere. Return to **Profile → My bookings** to check the latest status. The admin dashboard's **Bookings** section lists manual and traveler bookings with their payment status.

To offer hotels, add listings under **Hotels** in the admin dashboard. Set a nightly rate in LKR and use the same district name as the attraction catalog. For direct MongoDB seeding, enter the nightly rate in cents. For example:

```json
{ "name": "Demo Jaffna Hotel", "district": "Jaffna", "nightlyRateMinor": 750000, "active": true }
```

Replace the demo entry with a real operator-managed listing before enabling bookings for travelers. Supplier availability is reviewed manually.

For local booking tests, set `BOOKING_DEMO_MODE=true` in `backend/.env` and restart the server. Choose a card type, select **Continue to card payment**, and enter the test number shown with a future expiry and a three-digit security code. The admin dashboard labels these records.

For PayHere checkout, omit the demo setting and configure these values in `backend/.env`:

- `BOOKING_PLATFORM_FEE_MINOR` is the platform fee in LKR cents, for example `2500` for LKR 25.00.
- `PAYHERE_MERCHANT_ID` and `PAYHERE_MERCHANT_SECRET` come from the merchant account.
- `PAYHERE_MODE` is `sandbox` or `live`.
- `PAYHERE_PUBLIC_URL` is the approved public HTTPS backend origin without a trailing slash. PayHere must be able to reach `/api/payments/notify` at that origin.

## Larger-trip route optimizer prototype

From the project root, create a Python environment and install the isolated solver dependency.

```bash
python3 -m venv /tmp/explorelanka-routing
source /tmp/explorelanka-routing/bin/activate
python -m pip install -r backend/requirements-route.txt
python -B -m backend.examples.guided_route_optimizer
```

The example prints the visit order and total minutes. Edit `TRAVEL_TIMES_MINUTES`, `STOP_NAMES`, and `START_INDEX` in `backend/examples/guided_route_optimizer.py` to try a different trip. Run the benchmark against Held–Karp and nearest neighbor, or run the automated tests.

```bash
python -B -m backend.examples.guided_route_optimizer --benchmark
python -B -m unittest discover -s backend/test -p 'test_guided_route_optimizer.py'
```
