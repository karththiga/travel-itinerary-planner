# Technical decisions

## 2026-12-07 · Road geometry in the day preview · UI-14, UI-13, ROUTE-03

- POST `/api/road-route` accepts 2–100 ordered, distinct active attraction IDs and the same transport values as the road matrix API. The controller delegates active catalog resolution to the repository through the service. The OSRM Route endpoint returns full GeoJSON coordinate pairs in longitude/latitude order, total kilometres and minutes. The response is `{ route: { coordinates, distanceKm, durationMinutes }, estimate }`, with `route: null` for disconnected stops. Invalid catalog selections return 400 and routing service failures return 503.
- Reuse the configured car and foot OSRM hosts. Public Transport uses a labeled driving estimate. The day preview keeps the existing itinerary order, fits the route geometry and stop markers together, and shows labeled direct distance while road routing is unavailable. Saved trips can still show snapshot coordinates and open external directions if a catalog stop has since been archived.
- The app renders a route diagram without requiring a map tile provider. External Google Maps directions use the existing URL launcher and cap full-day links at three intermediate stops for mobile-browser support. Longer days offer links for individual legs. No new environment variables or dependencies.

## 2026-12-07 · Photo credits dialog · UI-16

- Move the inline credit row into a Flutter dialog opened by a labeled info button in the top-right corner of the attraction photo. The button takes less space and adds one tap to reach the existing attribution and links. The API and configuration are unchanged.

## 2026-12-05 · Wildlife photo coverage · UI-16, DATA-02

- Fill the three missing Wildlife images using licensed Wikimedia Commons photos. The turtle photo depicts a rescue at Mahamodara. The Vankalai and Pottuvil entries use captioned views of Mannar Lagoon and Urani Lagoon, respectively. Confirm that every live match for the Wildlife filter returns a credited image that the API can serve.

## 2026-12-05 · Captioned coastal photos · UI-16, DATA-02

- Add optional `photo.caption` to the manifest and API payload. The shared Flutter photo widget overlays the caption on the loaded photo. Existing payloads with no caption use the standard rendering. The three captions distinguish the Polhena shore access, Semmalai Beach in Mullaitivu District, and the nearby Okanda coast from the attraction names.
- Reuse the credited Polhena Beach asset for the reef access view. Serve the other two as compressed local JPEGs from reviewed Wikimedia Commons sources. Catalog import writes the photo and caption together without adding any configuration.

## 2026-12-05 · Beach photo coverage · UI-16, UI-04, DATA-02

- Add verified photos for Polhena Beach and Kankesanthurai Beach through the existing photo manifest and locally served JPEGs. Associate the Kankesanthurai photo through catalog row X109. The existing name match keeps the seeded attraction’s ID and aliases, so bookmarks still point to the same place. Preserve the seeded coordinates and leave operating hours and visit duration unspecified.

## 2026-12-05 · Follow-up on missing attraction photos · UI-16, DATA-02

- The live catalog audit found 148 working photo URLs and 36 catalog entries without photo metadata. Add 15 reviewed photos from Wikimedia Commons and Flickr, checking the original file or photo page for authorship, reuse terms, and location. Flickr credits link to the original photo page. The Adam’s Bridge entry uses a public-domain NASA photograph of the shoals.
- Use the existing manifest and API-served JPEG paths. Keep 21 catalog entries on their existing fallback until a suitable photo can be verified. Acceptance checks compare all live image responses with the corresponding local files and verify that the 148 original manifest entries are preserved.

## 2026-12-05 · First missing-photo update · UI-16, DATA-02

- Add 10 manually selected Wikimedia Commons photos for catalog IDs that had no manifest entry. Check each source description and preview against the attraction, including Labookellie under its former Mackwoods name. Keep the original photo entries and use the established local JPEG and attribution fields. Coverage increases from 138 to 148 of 184 catalog attractions.
- The compressed assets fit within 960 × 960 pixels and use progressive JPEG at quality 72. Serving these assets locally adds repository size and avoids mobile requests to third-party photo hosts. The existing catalog import picks up the manifest on other installations. The API and configuration stay the same.

## 2026-12-05 · Wikimedia Commons attraction photos · UI-16, DATA-02, UI-05

- No image generator is available for 180 new places, so photos come from Wikimedia Commons. `node scripts/fetchAttractionPhotos.js [--refresh] [--only ids]` first uses the free-licensed lead image of the English Wikipedia article (`pageimages`, `pilicense=free`), looked up by `matched_place` on exact matches and then by name. If none is found, it uses a Commons file search whose title must contain a distinctive word of the place name. It downloads the 960 px thumbnail to `backend/public/images/attractions/<attraction_id>.jpg` and records author, licence, licence URL, and source page in `backend/data/attractionPhotos.json`. Requests use a generic User-Agent, a 1-second delay, and backoff on 429 and 5xx responses, as Wikimedia rate-limits clients.
- Automatic matches can show the wrong place, so every photo was reviewed visually. `backend/data/attractionPhotoRejects.json` lists rejected Commons files per attraction. The script drops a manifest entry whose file is rejected and never selects it again. Underscores and spaces in file names are treated as equal. 138 of 184 catalog attractions have a reviewed photo. 21 files were rejected, for example a church in Amsterdam for Galle's Dutch Reformed Church, Kandy's palace for Polonnaruwa's, and a close-up of a child. Places without a suitable photo keep the placeholder rather than a doubtful image.
- Photos are served by the API (`express.static` on `/images`, 7-day cache, no directory index) instead of linking to Wikimedia. This keeps the app independent of Wikimedia availability and rate limits. The 138 files were recompressed to progressive JPEG at quality 72, at most 960 px wide, with Pillow. This took them from 31.6 MB to 18.7 MB. The fetch script itself does not recompress, so recompress newly fetched photos the same way. New optional schema field `photo` `{ url, author, license, licenseUrl?, sourceUrl? }`. `url` must be a path under `/images/`. The catalog import sets it from the manifest, and removes it when the manifest no longer lists the place. Saved-trip snapshots copy it. Admin editing does not touch it.
- Flutter: `Attraction.photo` (`AttractionPhotoInfo`) accepts only `/images/` paths with an author and licence. `apiUri()` in `core/network/api_config.dart` resolves the path against `API_BASE_URL`. `AttractionPhoto` prefers bundled editorial illustrations, then the network photo, and shows the placeholder while loading and on error. Details show “Photo: author · licence”, which links to the Commons page as CC BY and CC BY-SA attribution requires.

## 2026-12-05 · Attraction photo coverage · UI-16, UI-05, DATA-02, UI-15

- Keep reviewed photos in `backend/public/images/attractions/` and match their author, license, and source metadata to catalog IDs in `backend/data/attractionPhotos.json`. Use freely licensed photos whose source identifies the attraction. The CSV import attaches the metadata to each attraction and Express serves the local photo at `/images/attractions/<file>`. This avoids third-party image requests in the app and requires rerunning the catalog import when the manifest changes.
- Flutter uses the optional `photo` payload for cards and details and gives it priority over bundled illustration assets. The details link to the source page and license and disclose resizing. The illustration and placeholder cover records without photos. Saved-trip snapshots can carry photo metadata. The feature adds no environment variables.

## 2026-12-05 · Coordinate validation and OSRM request sizing · DATA-02, ROUTE-03

- Reuse the optional numeric CSV parser to distinguish blank coordinates from explicit zero and enforce latitude and longitude bounds. Validate the complete input before looking up or writing records.
- Send one OSRM request when all points fit. For larger matrices, use groups of at most half the configured coordinate limit so the union of two groups stays within the limit. Smaller groups increase request count and keep each request within bounds. The API and configuration keys are unchanged.

## 2026-12-05 · Catalog import fixes, duplicate cleanup, broader interest tags · DATA-02, REC-03, REC-01

- Follow-up to the catalog CSV import. On the first real import, A065 Sigiriya Museum received the alias "Sigiriya Rock Fortress", because the CSV names that place only as the coordinate source. A066 then matched the museum by alias and was skipped. Now `matched_place` becomes an alias only when `match_note` is `exact match`, and name or alias matching ignores records that already have a `catalogId`. The two misapplied aliases (A065, A057) were removed and the import re-run. The script now lists only first-time links to earlier records instead of every update.
- Earlier records were compared with catalog records by name and distance. The earlier "Sigiriya" record (no `regionalSeedKey`, no bookings, bookmarks, or saved-trip stops) sat at the same point as A066 and was deleted. "Sigiriya" was added as an alias on A066. Deleting regional seed records would be undone at startup, because `insertMissing` re-inserts a regional place when neither its seed key nor its names exist. None needed deleting: "Kayts" (the town, 1.9 km from X105 Kayts Island Fort) and "Point Pedro Jetty" (1.3 km from X042 Point Pedro) are distinct places. After cleanup the database has 189 attractions: 184 catalog records and 5 regional-only records.
- REC-01 tags were extended in `recommendationService` and the matching Flutter `TravelInterest` aliases: History adds `museum` and `fort`, Culture adds `museum` and `tea`, and Nature adds `garden`, `viewpoint`, `tea`, and `farm`. This brought the 17 catalog rows that matched no interest into recommendations. Some city viewpoints, such as Lotus Tower, now count as Nature. That is a deliberate trade-off: viewpoints get one interest without adding a new one. No API or configuration changes.

## 2026-12-05 · Attraction catalog CSV import · DATA-02, DATA-01, REC-01

- `npm run attractions:import [-- --dry-run] [-- --file path]` runs `scripts/importAttractionsCsv.js` → `attractionCatalogImportService` → `attractionRepository`. Parsing uses a small RFC 4180 reader instead of a new dependency. The bundled CSV is the user-supplied `attractions_entry_fees_rechecked.csv`, which fills `opening_hours` and `entry_fee_lkr`.
- New schema field `catalogId` (String, `select: false`, unique sparse index) stores the CSV `attraction_id`. New records get a deterministic `_id` from SHA-256 of `catalog-attraction:<id>`, matching the regional seed approach. Ids stay stable across database rebuilds, so saved trips and exported travel-time matrices stay valid. The script calls `createIndexes`, not `syncIndexes`, so indexes created outside the schema are never dropped. A record already claimed by another catalog ID is skipped and reported, not merged.
- Fee parsing reads only the amount before any bracket or semicolon, so qualifiers such as "estimated jeep 15000-30000 per group extra" never become the admission price. Amounts that are not a plain number or range, and any text containing "unconfirmed", leave `entryFee` and `localEntryFee` unset with `freeAdmission: false`. This shows Price not listed and excludes them from budget filtering. Fee fields missing from a row are unset on matched records, so a change from paid to free does not leave a stale price.
- `category` is built from the CSV category, a few `Location_Type` values, and `interests`, using the words that recommendation tags match (for example `temple` → Religious, `beaches` → Beach). `environment` maps indoor/outdoor/mixed to Indoor/Outdoor/Both. `popularityScore` is the review count, so places with no reviews keep 0. `location` uses `Located_City`, or the district when it is blank.
- 17 catalog rows (museums, tea estates, some gardens and viewpoints) initially matched no recommendation tag; see the follow-up entry for REC-03. The rows flagged `needs_coordinates` are imported with their approximate coordinates.

## 2026-12-05 · Local and foreign admission fields · DATA-01, UI-09, REC-01, BOOK-03

- The rechecked attraction dataset gives `entry_fee_lkr` as free text with separate local and foreign prices, for example `Local: 120-150 | Foreign: 6660-8325 (gazetted…)`. The `Attraction` schema now has optional `localEntryFee` (Number, min 0) and `entryFeeNote` (String, at most 500 characters). `entryFee` is now defined as the foreign adult fee and keeps its role in recommendation budgets, booking pricing, and the admission label. Ranges are stored as their upper bound so the budget filter stays conservative. The verbatim source text is kept in `entryFeeNote` because ranges, estimates, and per-boat or per-group prices cannot be represented by one number. `Free` maps to `freeAdmission: true`.
- The new fields are not included in admin `attractionFields`. `updateAttraction` unsets any field the form omits, so including them before the admin form sends them would erase imported values on every edit. Admin editing of these fields and their API exposure in the mobile client are follow-up work. Existing documents need no migration because both fields are optional.

## 2026-11-29 · Separate itinerary checkout actions · BOOK-01

- Flutter shows both checkout actions after itinerary confirmation so travelers can explicitly keep or skip a hotel. The selected hotel ID is passed only by the hotel action. That action requires a selection, while checkout without a hotel can proceed during hotel loading or after an empty or failed lookup. The existing booking API and catalog rules still apply.

## 2026-11-19 · Email and password authentication · AUTH-01

- Express handles account endpoints under `/api/auth`. MongoDB stores users and sessions. Startup waits for the database and creates the authentication indexes before accepting requests so the unique email constraint is in force during signup.
- Node's asynchronous scrypt derives password hashes with per-account random salts. MongoDB enforces uniqueness on normalized email. If creating the session fails after the account is saved, the traveler can log in with the new account.
- Each login or signup issues a 32-byte random bearer token. MongoDB stores only its SHA-256 digest. Sessions expire after 24 hours, with a TTL index for cleanup and an explicit expiry check on profile requests. Logout deletes that session. Mobile holds the token in memory and resets its navigation on logout or expiry.
- Signup and login share a fixed one-minute window with up to 10 requests per source IP in each Express process. When deploying behind a proxy or across replicas, configure source IP handling for the actual topology and enforce shared throttling at the ingress.
- The mobile client uses the existing HTTP package. `API_BASE_URL` configures the base URL for authentication and attractions. Debug Android builds permit HTTP to the local server. Profile and release builds require HTTPS for authentication. Deploy the backend behind HTTPS for those builds.
- The existing attractions and preferences APIs retain their public access. Future endpoints that store per-user data must verify the bearer session on the server and use its user ID.

### Authentication API

| Method and path | Input | Success | Error responses |
| --- | --- | --- | --- |
| POST `/api/auth/signup` | JSON `fullName`, `phoneNumber`, `email`, `password` | 201 with `token`, `expiresIn` in seconds, and `user` | 400 validation, 409 duplicate, 429 rate limit |
| POST `/api/auth/login` | JSON `email`, `password` | 200 with the same fields as signup | 401 invalid credentials, 429 rate limit |
| GET `/api/auth/me` | `Authorization: Bearer <token>` | 200 with `user` | 401 missing, invalid, or expired session |
| POST `/api/auth/logout` | `Authorization: Bearer <token>` | 204, including repeat requests with the same token | 401 missing or malformed token |

The `user` object contains `id`, `email`, and any stored `fullName` and `phoneNumber`. Account-service failures return 503. Authentication responses carry `Cache-Control: no-store`.

## 2026-11-19 · Application layers and feature directories · ARCH-01, AUTH-01

- The backend uses `routes/` → `controllers/` → `services/` → `repositories/` → `models/`. Routes wire handlers and HTTP middleware, controllers translate requests and responses, services implement application rules, and repositories own Mongoose queries and model serialization. Preferences are validated in a service and returned directly because the current endpoint has no persistence. `app.js` assembles Express and `server.js` handles database readiness and startup.
- Flutter uses `app/` for dependency wiring and the session gate, `core/network/` for HTTP transport and API configuration, and `features/<feature>/` for feature code. Widgets and screen state live in `presentation/`, and feature repositories and models live in `data/`. The auth repository owns the observable in-memory session and expiry timer. The preferences feature currently has presentation code only because its form previews data locally.
- Flutter dependencies are supplied through constructors. The app creates one HTTP client and shares the API service across feature repositories. Widget tests inject a mock HTTP client so the production repositories and request mapping are exercised. Extract dedicated view models as screen logic grows. [Flutter app architecture guide](https://docs.flutter.dev/app-architecture/guide)

## 2026-11-19 · ExploreLanka startup and tab shell · UI-01

- A cancelable 850 ms Flutter splash precedes the session gate at process launch. A signed-in shell uses Material 3 NavigationBar and IndexedStack so tabs retain form and scroll state. Home is selected at the start of each session.
- Home and Explore share one attractions request per session, with retry in Explore. Explore filters name, location, district, and category on-device. Lesser-known discoveries appear when at least three API attractions have positive popularity scores and show up to three places from the lower half of that ranking.
- Sigiriya, Ella, and Galle are bundled editorial destinations with generated JPEG images. Their bookmarks live in the signed-in shell for this iteration. Plan reuses the existing preferences view, and Profile hosts the existing logout action.
- The built-in image generator produced Ella and Galle from these prompts:
  - Photorealistic editorial Sri Lanka travel photograph of a red railway train crossing the curved Nine Arch Bridge in Ella, surrounded by lush tropical highlands, naturally lit daytime, landscape 4:3 composition, bridge and train clearly visible within central crop, no text or watermark.
  - Photorealistic editorial Sri Lanka travel photograph of Galle Fort’s white lighthouse and historic stone ramparts above the turquoise Indian Ocean, palm trees, naturally lit sunny daytime, landscape 4:3 composition, lighthouse visible within central crop, no text or watermark.

## 2026-11-19 · Interest results and Plan redesign · UI-02

- Home opens category results as a Navigator route and retains the tab shell underneath. Category matching uses the shared catalog request and recognizes category names and common aliases. A labeled editorial suggestion is bundled for each category when results are missing. Sri Lanka Tourism informed the suggestions. [Attractions](https://www.srilanka.travel/essence/tourist-attractions) · [Nature and wildlife](https://www.srilanka.travel/food/untamed-sri-lanka) · [Local eateries](https://www.srilanka.travel/eating-places)
- The Plan tab retains its local form state and validates required selections and a positive finite budget before displaying a preview. It uses the existing Sigiriya image and ExploreLanka palette. Preview displays entered preferences, with itinerary generation outside this change.

## 2026-11-19 · Explore and attraction details · UI-03

- Explore uses the existing attractions catalog and category matching. Card and detail views share bundled images for named landmarks and use an icon for attractions without a matching image. The catalog contract and MongoDB schema remain unchanged.
- The client interprets `estimatedVisitDuration` as minutes and displays listed positive fees in LKR. The old schema defaults fees to zero, so details display zero or missing fees as “Not listed” until the catalog can distinguish free entry from unknown cost.
- Attraction bookmarks share the signed-in tab shell’s session lifetime. MongoDB IDs identify saved attractions, with a name and location tuple for records without an ID. Featured destination bookmarks retain their separate editorial identity.

## 2026-11-19 · Regional attractions and alias search · UI-04

- The backend imports nine entries from `backend/data/regionalAttractions.json` before accepting requests. The repository reuses matches by canonical name or alias, adding search aliases while preserving existing descriptions and other catalog fields. New entries use deterministic MongoDB IDs and insert-only upserts so repeat startups preserve the same records.
- `aliases` is an optional string array on attractions. Flutter searches aliases alongside the existing name, category, and location fields and accepts records that predate the field. Coordinates are approximate map points. The catalog leaves hours, access conditions, fees, and visit duration unspecified for these entries.
- Catalog references include local tourism, regional planning, and official mapping or infrastructure documents. [Koneswaram](https://www.srilanka.travel/attractions/koneswaram-kovil) · [Greater Jaffna development plan](https://www.uda.gov.lk/attachments/dev-plans-2023-2033/GreaterJaffnaDevelopmentPlanReport.pdf) · [Arugam Bay coordinates](https://documents.gov.lk/view/extra-gazettes/2023/12/2363-72_E.pdf) · [Point Pedro Jetty](https://www.coastal.gov.lk/images/pdf/POINT_Fedro_Fisheries_EIA/03022020__EIA_PPD_English.pdf) · [Sangupiddy Bridge](https://tourismnorth.lk/destinations/show/sangupiddy-bridge)

## 2026-11-19 · Regional attraction artwork and visitor details · UI-05

- Bundled JPEG illustrations and visitor guidance live in the Flutter attraction feature. The shared card and details presentation resolve editorial information from normalized catalog names and aliases. Exact names or aliases prevent unrelated places from receiving a landmark image. Missing assets fall back to the existing landscape icon.
- API-supplied durations and hours take precedence. Editorial visit ranges are labeled as suggestions, and unverified fees remain “Not listed.” Nallur’s published main-entrance hours come from Northern Province Tourism. [Nallur Kandaswamy Kovil](https://tourismnorth.lk/destinations/show/nallur-kanthaswamy-kovil) · [Koneswaram Kovil](https://www.srilanka.travel/attractions/koneswaram-kovil)

The built-in image generator used “Photorealistic illustrative editorial travel image of {subject}. Landscape 4:3, landmark centered for a square thumbnail crop, natural daytime, no text, no watermark.” The subject text for each asset was:

- `nallur.jpg` — Nallur Kandaswamy Temple in Jaffna, tall gold and ochre carved gopuram, frontal exterior from the courtyard
- `koneswaram.jpg` — Koneswaram Temple on Swami Rock in Trincomalee, colorful Hindu temple exterior on a coastal headland overlooking deep blue sea
- `arugam-bay.jpg` — Arugam Bay Beach near Pottuvil, Sri Lanka, broad curved sandy shoreline and small rolling surf with coastal palms
- `kks-beach.jpg` — Kankesanthurai Beach near Jaffna, Sri Lanka, low sandy shoreline, shallow pale turquoise water and scattered coastal palms
- `delft.jpg` — Delft Island (Neduntivu), northern Sri Lanka, natural editorial scene of free-roaming horses amid low scrub and old coral-stone walls
- `kayts.jpg` — Kayts on Velanai Island, near Jaffna, Sri Lanka, quiet coastal town and small colorful fishing boats across shallow water
- `point-pedro.jpg` — Point Pedro Jetty, Jaffna District, Sri Lanka, grounded editorial depiction of a low concrete fishing wharf extending out from a rocky northern coast
- `elephant-pass.jpg` — Elephant Pass (Aanaiyiravu) near Kilinochchi, Sri Lanka, elevated view of a straight road and causeway among broad shallow lagoon flats, no memorial or military objects
- `sangupiddy.jpg` — Sangupiddy Bridge, Sri Lanka, low road bridge with steel girder spans over the shallow Jaffna Lagoon, with flat distant banks, no suspension towers

## 2026-11-19 · Signup profile and account screen redesign · AUTH-01, UI-06

- Signup validates full name and phone before hashing and writes them with the credentials in MongoDB. The service requires them for new registrations and the schema allows them to be absent for legacy accounts. Signup, login, and authenticated profile responses expose the account’s own saved profile fields.
- Phone formatting accepts 10-digit Sri Lankan local numbers and plus-prefixed international numbers with 8 to 15 digits. The service stores local numbers with the `+94` prefix. The phone field is validated for format, and email is the account identifier.
- Flutter and Express accept passwords starting at eight Unicode code points, with the existing 1,024-byte maximum. Password confirmation is checked in Flutter and excluded from API requests. The signup contract and mobile build should be released together.
- The two forms share the existing Sigiriya asset and ExploreLanka theme. The screen switches modes locally, clears password fields when switching, and retains the signed-in navigation on successful authentication.

## 2026-11-20 · Account bookmarks · UI-07, UI-01, UI-03

- This supersedes the session-only bookmark storage in UI-01 and UI-03. MongoDB stores bookmark keys on the user record, and accounts without the field start with an empty list. Atomic add and remove operations make repeated writes idempotent. Bookmarks are available after login, with no change to the mobile session lifetime.
- Authenticated GET `/api/auth/me/bookmarks` returns `{ bookmarks }`. Authenticated PUT to the same path accepts `{ key, saved }` and returns 204. Missing or expired sessions return 401, and malformed keys or flags return 400.
- Catalog keys use the attraction ID, with a name, location, and district fallback for rows without an ID. Featured destinations use their own keys. The mobile app resolves saved cards against the catalog so they display current details. This requires a reachable catalog to open an attraction, and deleted entries remain removable.

## 2026-11-20 · Profile edits · UI-08, AUTH-01

- Authenticated PATCH `/api/auth/me` accepts `fullName`, `phoneNumber`, and `email`, with optional `currentPassword` and `newPassword`. It returns 200 with `{ user }`, 400 for validation or incorrect current password, 401 for an invalid session, and 409 for duplicate email or a concurrent credential change. It uses the existing auth request limiter.
- The service reuses signup normalization and scrypt hashing. It verifies the current password before changing the email or password and matches the previously read credentials when committing the update. Existing bearer sessions retain their normal expiry. Flutter checks confirmation locally and clears password fields after a successful save.

## 2026-11-20 · Email password recovery · AUTH-02, AUTH-01

- This supersedes the initial exclusion of password recovery. POST `/api/auth/forgot-password` accepts `email` and returns 202 for syntactically valid requests when delivery is configured. POST `/api/auth/reset-password` accepts `email`, `code`, and `password` and returns 204 on success. Both share auth throttling. Invalid inputs and expired codes return 400.
- Resend delivers through the server using `RESEND_API_KEY` and `PASSWORD_RESET_FROM` (a verified sender). Missing configuration disables new requests with 503. Delivery errors are logged without account details. Delivery starts asynchronously to keep provider latency out of the public response.
- The user record holds only a SHA-256 digest and expiry for the random 24-byte reset code. Issuance is limited to once per minute per account. A single conditional write changes the scrypt hash and consumes the code within its 15-minute lifetime. Sessions compare their recorded reset timestamp against the user’s timestamp, which invalidates pre-reset sessions without a separate write.

## 2026-11-20 · Admission labels · UI-09, UI-03

- Existing positive catalog fees remain indicative LKR amounts. Catalog authors can set `freeAdmission: true` for verified free admission. Zero historically meant unspecified, so legacy zeros use curated pricing where available and otherwise display Price not listed. An explicit false suppresses a curated Free label when a price is unavailable.
- Featured cards label the covered place or visitor tier. The Sigiriya rate uses the official foreign adult USD ticket price. Selected free public sites use published admission guidance. Optional tours, museums, parking, and transport have separate costs. [Central Cultural Fund prices](https://ccf.gov.lk/is/index.php) · [Majeste admissions](https://majeste.lk/prices) · [Kandyam Arugam Bay guide](https://kandyam.com/explore/arugam-bay)

## 2026-11-20 · Dark travel preferences screen · UI-10, UI-02

- This supersedes the Sigiriya banner and light section cards from UI-02. The Plan screen scopes a dark Material theme to its own scaffold and preview dialog. Interest tiles use the shared travel interest enum and platform emoji. Width and text scaling determine how many tiles fit in each row.
- The three-segment indicator marks the preferences screen. The primary action retains its preview label because the existing flow displays a local summary. The Plan tab keeps its existing state and navigation, and the preview parser accepts correctly grouped comma amounts as well as existing numeric input. No API or configuration changes are required.

## 2026-11-20 · Catalog recommendations and route preview · UI-11, UI-10, UI-02

- Plan now opens a recommendations route in place of the local summary. Flutter uses the shared HTTP client and a trip planning repository, reuses the attraction details and account bookmarks, and keeps removals in memory for the current shortlist.
- POST `/api/recommendations` accepts `interests`, `tripDays`, `budget`, `groupType`, `transport`, and optional `excluded` and `previous` arrays of attraction IDs. It returns `{ recommendations }` with `attraction`, `matches`, and `discovery` for each record. The existing preferences API remains available.
- Ranking uses catalog category tags and favors coverage of selected interests, different districts, and a lower-scored discovery when enough popularity data exists. It filters out individual listed admission fees above the total budget and visits whose recorded duration exceeds eight hours per trip day. Missing fee and visit data are allowed. The shortlist grows with trip duration up to 12 stops. Regeneration deprioritizes previous suggestions and excludes removed IDs. Results may repeat when the matching catalog is small. This rule-based ranking uses individual listed fees and does not estimate party costs or use group and transport for ranking.
- POST `/api/travel-route` accepts 1–12 unique `attractionIds` and returns `{ stops }`. The service starts from the first shortlisted attraction and repeatedly adds the nearest remaining coordinates. This provides an approximate visit order without a routing provider or travel-time estimates. Both endpoints return 400 for invalid input and 503 for catalog errors. They are stateless and use the existing API and MongoDB configuration.

## 2026-11-20 · Day-by-day itinerary preview · UI-12, UI-11

- The dark Flutter preview replaces the plain stop list from UI-11 and reuses the bundled Ella illustration. Flutter splits the backend's ordered stops by count across the requested days, preserving order and grouping trailing open days. The preview explains the straight-line basis of the order. The itinerary view reuses the catalog's duration and admission and the existing details flow.
- The itinerary preview adds no API or configuration changes. Saving a whole itinerary is outside this screen's scope. Travelers can continue bookmarking individual attractions through their details and recommendations.

## 2026-11-20 · Day itinerary timeline · UI-13, UI-12

- The preview and day view share the same day groups and backend stop order. Flutter builds illustrative times starting at 08:30 with a 30-minute gap between visits, a 90-minute fallback for missing visit durations, and a one-hour lunch break when a later stop falls around or after midday. Times use the device's clock format and do not validate opening hours or travel times.
- The optional schematic projects available catalog coordinates, draws straight-line connections in visit order, and lists mapped stops beneath the zoomable canvas. It requires no map provider, API changes, or configuration.

## 2026-11-20 · Route map preview redesign · UI-14, UI-13

- Flutter renders a dark offline schematic from the same catalog coordinates and backend stop order used by the itinerary. The distance badge sums great-circle distances between mapped stops. The screen explains the straight-line preview. It uses no road geometry, travel-time estimates, map provider, or API changes.

## 2026-11-20 · Account saved trips · UI-15, UI-12, UI-07

- This extends UI-12 with account trip saving. Authenticated GET and POST `/api/auth/me/trips` list and save trips. POST accepts `preferences` and ordered `attractionIds` and returns `{ trip }`. GET returns `{ trips }`. DELETE `/api/auth/me/trips/:id` removes a trip and returns 204. The account handler returns 400 for invalid inputs, 401 for expired sessions, 409 when the account reaches 30 saved trips, and 503 for service failures.
- An atomic conditional update inserts a trip into its owner's MongoDB account. A digest of normalized preferences and ordered stop IDs prevents duplicate saves, including concurrent retries. The server copies bounded catalog fields into each snapshot so the saved preview remains usable after catalog changes. Existing accounts start with an empty list.
- Flutter uses the existing authenticated transport and reopens snapshots through the same preview, timeline, and map screens used during planning. The Saved tab opens on Trips and preserves access to the account's place bookmarks under Places. No configuration changes are required.

## 2026-11-21 · React administration dashboard · ADMIN-01, AUTH-01, UI-04, UI-11, UI-15

- `admin/` is a standalone React and Vite project. It uses the existing login and logout endpoints, keeps the bearer token in memory, and checks the session against the current database role on every admin request. Existing accounts have traveler access unless an operator grants the admin role in MongoDB. A page refresh requires a fresh sign-in.
- Admin routes use controllers, services, and repositories. Under `/api/admin`, GET `/session` returns `{ user }`. GET and POST `/attractions` list and create records. PUT `/attractions/:id` replaces editable fields and PATCH `/attractions/:id/visibility` accepts `{ archived }`. GET and POST `/bookings` list and create records and PATCH `/bookings/:id/status` accepts `{ status }`. Lists use plural response keys and successful writes return one record under its singular key. Creation returns 201. Invalid input, missing session, insufficient privileges, missing records, and unexpected failures return 400, 401, 403, 404, and 503 respectively.
- Attraction archiving keeps the ID and filters the record from the existing public and planning queries. Regional seeding records a stable key on matched and inserted records so edits, alias removals, and archives survive restart. Bookings store the attraction ID and its name at creation time so historical entries remain readable after edits. Dates are stored as calendar dates and status changes can correct earlier values. Lists load in full and filter in the browser, which suits the initial catalog and booking volume.
- The Vite development server proxies `/api` to port 3000. For independent hosting, `VITE_API_BASE_URL` is an optional build-time API base URL ending in `/api`. A same-origin HTTPS deployment can serve the build output and route `/api` to Express.

## 2026-11-21 · Persistent mobile sign-in · AUTH-01, AUTH-02, UI-07

- This supersedes the process-only Flutter session from AUTH-01. After login or signup, `flutter_secure_storage` stores the bearer token and its absolute expiry in one record. Passwords and profile data stay out of that record. Android disables app backup to keep the encrypted record on its original device. [Secure storage package](https://pub.dev/packages/flutter_secure_storage)
- Startup keeps the splash visible until it reads the record and validates any unexpired token through the existing authenticated GET `/api/auth/me`. The returned profile opens Home, and the original expiry still applies. Storage read errors, connectivity errors, and temporary API failures offer a retry. This requires a reachable API to restore access to account data on launch.
- Local expiry and a server 401 discard the saved session. Successful logout revokes the server session and clears its device record. Password reset continues to invalidate the saved token on the server. No backend contract or expiry policy changes are required.

## 2026-11-21 · iOS Flutter runner · MOB-01, AUTH-01, ARCH-01

- The Flutter iOS runner uses the shared Dart app and targets iOS 15 or later. The Xcode project uses the development bundle ID `com.example.explorelanka`. Device signing and distribution require a development team and a bundle ID registered to that team.
- The runner uses Keychain entitlements in Debug, Profile, and Release so the existing secure storage repository can persist sign-in tokens on iOS. It specifies no custom shared access group. [Secure storage setup](https://pub.dev/packages/flutter_secure_storage)
- The standard `API_BASE_URL` build option takes precedence on both platforms. Without it, Android uses `http://10.0.2.2:3000` and iOS uses `http://localhost:3000` for simulator development. The iOS runner permits local networking through App Transport Security. The existing HTTPS check still applies to authentication in profile and release. There are no backend contract changes. [Apple local networking settings](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking)

## 2026-11-23 · Recommendation ranking baseline · REC-01, UI-11

- This updates the shortlist scoring from the UI-11 catalog recommendations decision. The backend keeps category-tag matches for candidate retrieval and explanations. MMR weights the matched-interest fraction at 0.7 and subtracts 0.3 times the maximum similarity to any selected stop. Pairwise similarity combines category Jaccard overlap (0.7) and a district match (0.3). An uncovered-interest fraction adds up to 0.3. IDs break ties consistently. [Carbonell and Goldstein on MMR](https://doi.org/10.1145/290941.291025)
- Previous suggestions receive a 0.15 penalty. After the first selection, eligible discoveries receive a 0.1 boost until one is selected. The median threshold uses the middle score rounded up to the upper middle when the number of scores is even. The boost is bounded so popularity cannot introduce an unrelated candidate. These weights are initial heuristics. Ranking runs over the existing eligible catalog in memory, with up to 12 selections and no API, schema, or configuration changes.
- Next, evaluate Sentence-BERT description matching against the category baseline on labeled traveler interests. Compare relevance at the shortlist cutoff, category and district diversity, and exposure of lesser-known attractions. Version embeddings by model and attraction content so catalog edits can trigger refreshes. The existing category scorer can serve as a fallback. [Sentence-BERT paper](https://aclanthology.org/D19-1410/)
- Build attraction, category, and district relationships from the catalog as the initial knowledge graph, using stable attraction IDs. Add RAG after curated facts carry source URLs and verification dates. Travel answers should cite retrieved evidence and indicate when it cannot support an answer, especially for time-sensitive fields such as admission and hours.

## 2026-11-24 · Traveler reservation requests · BOOK-01, ADMIN-01, UI-15

- This extends ADMIN-01 manual booking management to traveler requests. GET and POST `/api/auth/me/bookings` use the existing bearer session and return `{ bookings }` and `{ booking }`. POST accepts `type`, ordered `attractionIds`, ISO calendar `visitDate`, integer `partySize`, and, for itinerary requests, `tripDays` and optional `hotelId`. POST `/api/auth/me/booking-hotels` accepts the itinerary selection and returns `{ hotels }`. Invalid selections return 400 and missing or invalid sessions return 401.
- Both booking types use the existing MongoDB `bookings` collection. Traveler requests include the owner ID and catalog snapshots for ordered stops and the optional hotel. The same day grouping as the Flutter preview is applied on the server. A sparse unique index deduplicates identical requests, including concurrent submissions, while allowing existing manual bookings without request keys. This also means a traveler cannot create a second identical request by resubmitting. Administrators use the existing status endpoint.
- Operators populate the `hotels` collection with `name`, `district`, and `active`. Matching uses case-insensitive district names from active stops. One optional hotel covers the requested stay. Check-in is the itinerary start date and checkout follows after the trip length minus one night, with a one-night minimum. Dates are treated as Sri Lanka calendar dates. The catalog records potential hotels and the team reviews availability manually.
- Flutter uses the existing authenticated transport and exposes booking from attraction details and itinerary previews, with history under Profile. No new environment configuration is required.

## 2026-11-24 · Recommendation regeneration feedback · REC-01, UI-11

- Keep the existing relevance, diversity, and repeat scoring. If regeneration reaches its final slot without selecting a new eligible attraction, use the highest-scoring eligible attraction absent from the previous shortlist. Existing removal, fee, and duration filters still apply. The API contract stays the same.
- Flutter keeps the regenerate button visible while the request runs and reports how many new places arrived or that the current preferences have no new matches.

## 2026-11-24 · Full itinerary in booking review · BOOK-01, UI-12

- The booking review uses the itinerary preview's existing day groups. Submitted bookings use the day numbers and trip duration from the saved booking document. Both render every day and label days without stops as free. No API or schema changes are needed.

## 2026-11-27 · Hosted booking payments · BOOK-02, BOOK-01, ADMIN-01, UI-09

- This extends the traveler reservation flow with PayHere hosted checkout in an external browser. LKR amounts are stored in minor units. The server snapshots listed per-person entry fees multiplied by party size and one configurable platform charge. Catalog amounts drive checkout, while UI-only indicative prices and optional hotel costs are outside the online total.
- POST `/api/auth/me/bookings` stores the price snapshot on creation. Authenticated POST `/api/auth/me/bookings/:id/review` returns the current booking and prices eligible legacy pending bookings. Authenticated POST `/api/auth/me/bookings/:id/checkout` returns a short-lived HTTPS checkout URL for the owner. The browser collects billing details before a conditional update claims the order for gateway submission. Billing address fields are forwarded to PayHere and are excluded from booking storage.
- Public POST `/api/payments/notify` checks PayHere’s signed merchant ID, order, currency, amount and result. A conditional write changes the payment and booking to paid and confirmed together. Pending notifications leave the order in progress. Failed or cancelled notifications allow a new attempt, with a new order ID. An in-progress handoff stays protected against resubmission while awaiting PayHere’s result. Operations can use the merchant dashboard to reconcile an abandoned or unresolved handoff. Browser return is informational. A chargeback is surfaced as a payment state for admin review. [PayHere Checkout API](https://support.payhere.lk/api-%26-mobile-sdk/checkout-api)
- Set `BOOKING_PLATFORM_FEE_MINOR` to the positive LKR charge in cents. Checkout requires `PAYHERE_MERCHANT_ID`, `PAYHERE_MERCHANT_SECRET`, `PAYHERE_MODE` (`sandbox` or `live`), and `PAYHERE_PUBLIC_URL` (the approved, publicly reachable HTTPS origin with no trailing slash). Switch to the live account only after validating the sandbox callback against that deployment.
- Admin status writes run conditionally against the current payment state to avoid races with gateway callbacks. Unpaid traveler bookings cannot be manually confirmed or completed. Existing manual entries retain their status controls, and previously confirmed legacy traveler bookings can be completed. The admin cancel action changes only the reservation state.

## 2026-11-27 · Sample pricing and demo checkout · BOOK-03, BOOK-02, ADMIN-01

- Local development opts in with `BOOKING_DEMO_MODE=true`. Production and live PayHere mode disable the demo path. Unknown catalog prices use a stable LKR sample selected by attraction ID without changing catalog data. Demo quotes default to a LKR 250 platform charge unless configured and carry a permanent demo marker.
- Authenticated POST `/api/auth/me/bookings/:id/demo-payment` confirms an eligible pending demo booking in a conditional write and returns `{ booking }`. It records a synthetic payment reference and returns the saved result on retry. Demo quotes cannot be sent to PayHere. Existing pending bookings without a quote use the currently enabled pricing mode when reviewed.

## 2026-11-27 · Card selection before confirmation · BOOK-04, BOOK-02, BOOK-03

- Both checkout endpoints accept `{ method }` with `VISA` or `MASTER`. Store the selected network with the payment attempt and forward it as PayHere’s `payment_method`. The hosted form sends the backend origin as its referrer for merchant-domain validation. Pre-existing links without a stored method fall back to PayHere’s own selector. Card credentials are entered at PayHere. [PayHere Checkout API](https://support.payhere.lk/api-%26-mobile-sdk/checkout-api)
- The traveler checkout uses normal price and confirmation labels for local bookings and explains that no money will be charged. Internal quote markers and the admin checkout label identify these records for reconciliation.

## 2026-11-27 · Local card entry form · BOOK-04, BOOK-03

- This replaces the checkout’s no-charge notice with a test-card entry screen. Flutter validates the selected network’s fixed test number, cardholder name, expiry month, and three-digit security code in a dialog. The form sends only a confirmation result to the parent widget, and the existing API receives only the network code. No card field values are persisted or sent to the backend. Live card entry remains hosted by PayHere.

## 2026-11-27 · Admin visual refresh · ADMIN-02, ADMIN-01, UI-06

- The React dashboard uses CSS variables for the Flutter palette and imports the existing Sigiriya illustration from the mobile assets. Vite can serve that asset directory in development, and its production build bundles the illustration. Responsive CSS stacks the sign-in panels and navigation on compact screens and preserves horizontal scrolling for the management tables.
- Filter buttons use counts derived from the existing loaded records and share the current search and filter state. The redesign uses the existing API, authentication and management actions.

## 2026-11-27 · Hotel operations, payment monitoring, and reports · ADMIN-03, ADMIN-01, BOOK-01, BOOK-02

- Protected `/api/admin/hotels` GET and POST list and create hotel records. PUT `/api/admin/hotels/:id` edits name and district, and PATCH `/api/admin/hotels/:id/visibility` accepts `{ active }`. Writes return `{ hotel }`. Archiving uses the existing active field so traveler checkout and historical snapshots keep their existing semantics.
- Protected GET `/api/admin/payments` returns `{ payments }` using the payment and pricing snapshots on traveler bookings. This is a monitoring view of the latest recorded state per booking. New attempts record their checkout environment, and a compatible legacy checkout can record its mode when the active merchant verifies it. Pre-existing paid rows without a mode are unclassified unless marked as local.
- Protected GET `/api/admin/reports` returns `{ report }`. Repositories count account and active hotel records and aggregate bookings by status, by the latest twelve populated Sri Lanka calendar months, and by paid LKR checkout type. Platform fee totals are gross of processor fees and other costs. Manual booking entries contribute to booking counts. The payment snapshot provides collections on record without settlement or refund reconciliation.


## 2026-11-29 · Nightly lodging charges · BOOK-01, BOOK-02, BOOK-03, ADMIN-03

- This updates the hosted payment quote to include lodging. The admin hotel API accepts a positive integer `nightlyRateMinor` in LKR cents. Legacy admin clients can omit it. The traveler hotel options return the rate and indicate sample rates. Standard checkout offers only priced hotels. Local demo checkout uses a labeled LKR 7,500 nightly sample for unrated hotels.
- The server snapshots the rate, nights, subtotal, and sample marker in `pricing.lodging`. The subtotal uses one nightly rate for the booking party and the same night count as check-out. It contributes to the existing payment and reporting total. Availability still uses the manual process.
- Review and duplicate submission can add lodging to earlier pending hotel quotes with no payment attempt when a rate is available. Quotes with a payment attempt, and earlier quotes without an available rate, retain their original totals. Conditional writes protect existing attempts when upgrading a quote.

## 2026-11-29 · Held–Karp visit order · ROUTE-01, UI-11

- The standalone backend service uses a bitmask for the visited stops and stores the lowest travel time for each set and endpoint. It keeps predecessors to reconstruct the order, choosing the cheapest endpoint with the full set. This solves the fixed-start, open-end route with directional costs in O(n² × 2ⁿ) time and O(n × 2ⁿ) space, bounded by the existing 12-stop limit.
- The service receives a matrix of minutes in memory and returns stop indices and total minutes. The route endpoint continues to use the existing nearest-stop service until the travel-time source is integrated. This milestone introduces no HTTP API, database, dependency, or configuration changes.

## 2026-11-29 · Guided Local Search for larger routes · ROUTE-02, ROUTE-01

- The standalone Python prototype uses OR-Tools Routing with `PATH_CHEAPEST_ARC` followed by `GUIDED_LOCAL_SEARCH`. A zero-cost artificial endpoint allows any last attraction. The solver operates on integer milliseconds, with the returned total computed from the original matrix. The default search budget is 500 ms and applies to the solver search, after matrix validation and setup.
- The prototype compares the solver result with the existing nearest-neighbor approach evaluated against the same supplied times. It returns the cheaper order so a short search or rounding cannot degrade the baseline. Held–Karp supplies an exact comparison for small cases. The heuristic trades a global optimality guarantee for predictable search time. The matrix itself still requires quadratic storage.
- Install the isolated Python dependency from `backend/requirements-route.txt`. The prototype introduces no HTTP API or deployment configuration changes. OSRM integration will supply driving matrices in a later milestone.

## 2026-11-29 · Offline interest relevance model · REC-02, REC-01

- Start with one-vs-rest multinomial naïve Bayes using description word counts, add-one smoothing, and equal class priors. Save learned log-likelihood ratios per word and interest as versioned JSON. Interest labels can overlap. Ranking uses the sum of learned word weights, and ignores unseen words.
- The hand-labeled CSV has 24 training attractions and eight held-out attractions. Its explicit split makes runs reproducible and keeps held-out words out of vocabulary fitting. The small, curated benchmark measures prototype behavior. It gives limited coverage of vocabulary and provides no traveler outcome data.
- This adds an offline Python 3.10+ command with standard-library dependencies. There are no API, database, or deployment configuration changes. Sentence-BERT evaluation and integration with diversity and eligibility filters remain separate work.

## 2026-12-03 · OSRM road travel-time matrix · ROUTE-03, ROUTE-01, ROUTE-02

- Use self-hosted OSRM (`osrm-backend` v5.27.1, MLD algorithm) built from the Geofabrik Sri Lanka extract. `backend/osrm/prepare.sh` builds separate car and foot networks and `docker-compose.yml` serves them on ports 5000 and 5001 with `--max-table-size 200`. OSRM was chosen because it is open source, works offline, and its Table service returns a full directional matrix in one request. The public demo server allows light use only and serves driving only, so it is not configured by default. The built map data is not committed.
- New protected configuration: `OSRM_URL` (car, required for matrices), `OSRM_FOOT_URL` (Walking), and optional `OSRM_MAX_TABLE_SIZE` (default 100) and `OSRM_TIMEOUT_MS` (default 15000).
- New API: POST `/api/travel-times` with `{ attractionIds, transport? }` returns `{ attractionIds, transport, profile, estimate?, durationsMinutes, distancesKm, unreachable, snapDistancesMeters }`. It returns 400 for invalid, duplicate, more than 100, or archived attractions and 503 when OSRM is unavailable. The layering is controller → `travelTimeMatrixService` → `attractionRepository`, with the HTTP call in `osrmClient`.
- The client splits larger catalogs into source × destination blocks within the table limit and fills one square matrix. It skips a block containing only one stop compared with itself, because OSRM requires two coordinates and the value is zero. Coordinates are sent as `longitude,latitude`. Query separators stay literal because OSRM rejects `%3B`. OSRM `null` cells remain `null` instead of a penalty value, so each solver decides how to handle unroutable pairs. Snap distances help identify points far from a road.
- Public Transport maps to the car network because OSRM has no timetable data. The response labels it `road-driving-time`. Motorbike uses the car profile. Times reflect OSM road speeds without traffic.
- `npm run travel-times:export` writes `backend/data/travel-times/<transport>.json` for all active attractions sorted by id. The file adds names, coordinates, and integer `durationsSeconds` for solvers that need integral arc costs, such as HGS and CP-SAT. Matrix size grows quadratically, and blocked requests run sequentially to avoid overloading a local server.
- `npm test` now runs `node --test "test/**/*.test.js"`. The tests use a fake OSRM server. A manual check against OSRM for Colombo, Kandy, and Sigiriya returned directional road times, for example Colombo→Kandy 115 km and about 133 minutes.
