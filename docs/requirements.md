# Project requirements

The project is a Sri Lanka travel itinerary planner. Its goal is to personalize itineraries using traveler preferences, machine learning, and route optimization. The Flutter app shows attractions, collects preferences, and requests personalized recommendations and a suggested visit order.

## AUTH-01 Traveler signup and login

- On launch, the mobile app offers login and a signup option. Signup requires a full name, phone number, email address, and a password of at least eight Unicode code points and at most 1,024 UTF-8 bytes. The mobile form requires password confirmation.
- Signup accepts Sri Lankan local numbers and international numbers with a country code. MongoDB stores the trimmed name and normalized number with the account. Existing accounts can still log in with email and password.
- The API treats email addresses as case-insensitive and ignores surrounding whitespace. An email can have one account. Duplicate signup gives the traveler a login prompt.
- Successful signup or login opens the existing travel home. Invalid login returns a generic credentials error. Validation and connectivity errors appear in the form, and only one submission can be in progress at a time.
- The mobile session lasts up to 24 hours from sign-in and can resume after a force-close or restart. On launch, the app verifies the saved session with the server before opening Home. Missing, expired, and revoked sessions return to login. If verification temporarily fails, the app keeps the session and shows a retry action. Travelers can log out from Profile. A successful logout revokes the session and returns to login.
- The API can return the profile associated with a valid session. Missing, expired, and revoked sessions cannot access the profile.
- Password recovery is specified in AUTH-02. Email verification is outside the current scope.

Acceptance checks cover profile persistence, password confirmation, legacy login, duplicate email with different casing, invalid credentials, successful login, authenticated profile retrieval, restoration after an app restart, retry after a temporary verification failure, expiry, logout across restarts, and rejection of a revoked token.

## ARCH-01 Application structure

- Backend API endpoints delegate HTTP handling to controllers, application rules to services, and database access to repositories.
- Flutter code is grouped by feature, with separate presentation and data responsibilities and shared networking under core.
- Acceptance checks cover the existing authentication flow, reading attractions, and accessing the trip preference form. Existing API contracts and session behavior apply after the refactor.

## UI-01 ExploreLanka startup and Home

- Launch shows a branded splash before the login screen. Successful login or signup opens Home with five bottom tabs, Home, Explore, Plan, Saved, and Profile.
- Home uses the ExploreLanka orange, cream, and teal palette. It presents destination search, a Sigiriya feature with a Plan My Trip button, eight interest shortcuts, and illustrated cards for Ella and Galle. When the attractions API has enough places with popularity scores, Home also shows lesser-known discoveries.
- Lesser-known discovery cards show the catalog photo and any caption, or a destination illustration or landscape placeholder when a photo is unavailable (see UI-16). Acceptance checks cover a photo-backed discovery, a discovery without an image, and tapping either card to search for that attraction in Explore.
- Search opens Explore and filters the existing attractions catalog. Each interest shortcut opens a dedicated list of places for that interest and offers a labeled destination suggestion when the catalog has no match. Plan My Trip opens the existing preferences form in Plan. Travelers can bookmark featured destinations and view or remove them in Saved (see UI-07). Profile provides account editing and logout (see UI-08).
- Acceptance checks cover the splash, signup and login landing on Home, bottom navigation, interest filtering, saving and removing a bookmark, opening the Plan tab, and logout from Profile.


## UI-02 Place discovery and trip planning

- Interest results provide a Back action that returns travelers to their previous Home scroll position. Explore, Plan, Saved, and Profile provide Back actions to Home, which Android system back also supports.
- Plan groups interests, duration, LKR budget, travellers, and transport in separate sections. Travelers can review their recommendations and return to the form with their entries retained (see UI-11).
- Acceptance checks cover a matching catalog result, a curated suggestion, Back navigation, and submitting a completed plan.

## UI-03 Explore and attraction details

- Explore Sri Lanka shows a search field and All, Nature, History, Beaches, and Wildlife filters. Search and category filters combine, and result cards show an image where available, location, category, and supplied visit duration.
- Opening a card shows the attraction image, description, location, category, estimated duration, opening hours, and indicative entry cost when available. Back returns to the filtered list.
- Travelers can save an attraction from its details and reopen or remove it through Saved (see UI-07).
- Acceptance checks cover category filtering, details from catalog data, and the save and remove flow.

## UI-04 Northern and eastern attractions

- Explore includes Nallur Kandaswamy Temple, Koneswaram Temple, Arugam Bay Beach, Kankesanthurai Beach, Delft Island, Kayts, Point Pedro Jetty, Elephant Pass, and Sangupiddy Bridge.
- Travelers can find places using common aliases and alternate spellings, including KKS Beach, Kytes, and Aanaiyiravu. Each entry includes a location, category, and short description, and uses the existing details and bookmark flows.
- Acceptance checks cover all nine MongoDB entries, repeat server startup without duplicates, preservation of existing catalog entries, and alias search in Explore.

## UI-05 Destination imagery and visitor details

- Explore shows destination-specific artwork for all nine regional attractions. Catalog results opened from Home interest shortcuts use the same illustrated cards and details page.
- Cards include a visible View details button. Details label generated artwork as an illustration and show a suggested visit length and a practical visitor note for each of the nine places. Published hours and catalog data are shown where available.
- Acceptance checks cover artwork on the card, opening details, and returning to Explore with the search intact.

## UI-16 Licensed attraction photos

- Catalog cards and attraction details display a destination photo when the attraction has a credited image. The photo’s info button opens the photographer credit, license, and resizing notice, with links to the source and license when available.
- When an attraction has no photo, the app shows its existing labeled destination illustration if available, or a landscape placeholder. The placeholder also appears while a photo loads or if the request fails.
- Acceptance checks cover a newly photographed attraction, correct attribution and source link, and the fallback for an attraction without a photo.
- The first coverage update adds actual photos to 10 catalog attractions that previously had none. Acceptance checks cover the photo and credits for all 10 additions, preservation of prior catalog photos, and the existing fallback on entries without a photo.
- The follow-up adds 15 verified photos to catalog entries that previously had no photo. The API serves all 163 credited catalog images, and entries without a verified photo still show an illustration or placeholder.

- Explore shows credited photos for Polhena Beach and Kankesanthurai Beach. Importing Kankesanthurai Beach attaches the photo to the existing seeded attraction and preserves its searchable KKS Beach alias.
- Polhena Reef, Mullaitivu Beach, and Okanda Beach show licensed photos of the reef access beach or the surrounding coast. A visible caption identifies what the image shows on cards and details, and the details retain the photo credits. The caption appears once the photo has loaded.
- The Wildlife filter shows credited images for Sea Turtle Farm Galle Mahamodara, Vankalai Sanctuary, and Pottuvil Lagoon. The two lagoon photos identify the actual lagoon shown in their captions.

## UI-06 Branded account screens

- Login and signup use the ExploreLanka palette, a Sigiriya banner, rounded form panels, and orange primary actions.
- Signup offers Back to login. Both screens offer password visibility controls, autofill hints, and visible validation and connectivity errors.

## UI-07 Account bookmarks

- Saved includes catalog attractions and featured destinations. A confirmed save or removal persists on the traveler’s account across app restarts and sign-ins. Each traveler sees their own bookmarks. After a restart, the app restores a valid session as described in AUTH-01.
- Saved shows loading and retry states. A failed write reports the error and keeps the last confirmed bookmark state. A bookmark for a catalog entry that is no longer available can be removed.
- Acceptance checks cover a save followed by app restart and session restoration, removal, account isolation, and request failures.

## UI-08 Editable traveler profile

- Profile shows and edits the account’s full name, phone number, and email. Travelers can optionally change their password and confirm the new value. Changing email or password requires the current password.
- A successful save updates the displayed account details. The updated email and password apply at the next login. The signed-in traveler can continue using the app or log out from Profile.
- Acceptance checks cover contact edits, normalized email and phone, duplicate email, incorrect current password, mismatched confirmation, and signing in with the updated credentials.

## AUTH-02 Password recovery

- The login screen offers Forgot password. Travelers enter their account email, paste the code they receive, and confirm a new password. A successful reset returns them to login and ends their previous sessions.
- Acceptance checks cover a generic code-request response, invalid and reused codes, matching password confirmation, and login with the new password.

## UI-09 Admission on place cards

- Destination and attraction cards show admission near the place name or location. Attraction details show the same admission label. A known fee includes its currency, confirmed free admission displays Free, and missing data displays Price not listed. Destination cards identify the specific landmark or visitor category for the displayed price.
- Acceptance checks cover paid, free, and unknown admission, including legacy catalog records with a default fee of zero.

## DATA-01 Local and foreign admission details

- Each catalog attraction can store separate foreign and local admission fees in LKR, together with the source's fee wording, such as a price range, an estimate, or a per-boat or per-group price. Confirmed free admission is stored as free.
- The foreign fee continues to drive budget filtering, booking prices, and the admission label, so existing behavior is unchanged. Attractions without the new details behave as before. Editing an attraction in the admin dashboard keeps its local fee and fee wording.
- Acceptance checks cover storing both fees and the wording, rejecting negative fees, and an admin edit that leaves the new details in place.

## DATA-02 Attraction catalog import

- A local command loads the curated attraction catalog (`backend/data/attractions.csv`) into the database. A dry-run option reports what would be inserted, updated, or skipped without writing.
- A row is matched to an existing attraction by its catalog ID, then by name or alias, ignoring case. Unmatched rows become new attractions with name, location, district, category, description, coordinates, visit duration, setting, popularity, admission, and opening hours.
- Matched attractions receive the catalog's admission and opening hours. Their other details are filled only where they are empty, so manual edits are kept. The catalog's matched place name is added as an alias. Running the import again changes nothing new.
- `Free` is stored as free admission. For other fees, the upper bound of the foreign and local price is stored. Prices that are not per person, such as per boat, and fees marked unconfirmed keep only the fee wording, so they show Price not listed.
- Acceptance checks cover CSV quoting, every fee format in the catalog, opening hours, categories, a valid record for every catalog row, and the dry-run summary.
- The importer rejects rows with missing, blank, nonnumeric, or out-of-range coordinates before writing any records. Explicit zero values are valid.
- The catalog's other name for a place becomes a search alias only when the catalog marks it as an exact match. A name the catalog used only to borrow coordinates or details is not an alias. A catalog row never merges into an attraction that another catalog row already imported.
- Older attractions that duplicate a catalog place at the same location are removed in favor of the catalog record, which keeps the older name as an alias. Older attractions that are nearby but different places, such as a town and its fort, are kept.

## UI-16 Attraction photos with credits

- Catalog attractions show a real photo on cards, details, recommendations, and itinerary stops. The nine regional places and other places with bundled illustrations keep their illustrations. Places without a verified photo keep the landscape placeholder.
- Attraction details display photos without an attribution row below them. The info button on a credited photo opens a dialog with the photographer, license, resizing notice, and available source and license links. While a photo loads or if it fails, the placeholder is shown.
- Photos are freely licensed or public-domain images from Wikimedia Commons or Flickr. Each one was reviewed to confirm it shows the named place or the nearby scene identified by its caption. Photos showing a different place, maps, paintings, unusable crops, or people as the subject are excluded.
- Acceptance checks cover the absence of the credit row, opening and closing the credits dialog, reading a photo and its credit, ignoring photos without a credit or with an external address, the server returning photo files, and not returning files outside the images folder.

## REC-03 Recommendations for museums, tea estates, gardens, and viewpoints

- Museums and forts match History. Museums and tea estates match Culture. Gardens, viewpoints, tea estates, and farms match Nature. The Plan recommendations and the Explore interest filter use the same matching, so every catalog attraction can be recommended for at least one interest.
- Acceptance checks cover a Culture request that can return a museum or tea estate, and the Explore filter showing the same places for that interest.

## UI-10 Travel preferences visual refresh

- Plan Your Trip uses a dark surface, a three-segment indicator with the preferences segment highlighted, and eight emoji interest tiles. Selected interests, traveller groups, and transport options use a cream fill and orange outline. Tiles and choices wrap on narrow screens.
- Travellers can adjust their stay with minus and plus controls, enter their budget in LKR including comma-grouped amounts, and submit preferences with the orange Find recommendations button (see UI-11).
- Acceptance checks cover four interest tiles per row when space permits, visible selections, a one-day minimum, submitting a completed form, and retaining preferences when returning from recommendations.

## UI-11 Personalized recommendations and travel route

- Submitting valid preferences in Plan opens Recommended for You and requests suggestions from the attractions catalog. The dark results screen shows the selected interests, duration, and budget above attraction cards with available imagery, admission, and reasons tied to the selected interests. The results can include lesser-known attractions when the catalog supports that distinction.
- Travelers can view details, save attractions to their account, remove suggestions from the current shortlist, and regenerate suggestions without bringing back removed attractions during that visit. Regeneration includes at least one new eligible attraction when available and tells travelers when there are no new matches. Loading, empty results, and request errors have visible states. Back returns to Plan with its entries retained.
- Create My Travel Route opens an ordered list of the remaining attractions. The route explains its straight-line ordering and shows the selected transport as context.
- Acceptance checks cover preferences reaching the server, diverse matching results, known fee and duration limits, removing and regenerating suggestions, saving to the account, requesting a route from the remaining stops, and returning to Plan.

## ROUTE-01 Travel-time optimizer

- The standalone backend optimizer accepts a square 1–12 stop matrix of estimated minutes and a starting stop index that defaults to zero. Rows are origins and columns are destinations. Times may differ by direction and must be finite and nonnegative, with a zero diagonal.
- The optimizer returns the stop indices in minimum-time order and the sum of the legs. Every stop appears once, starting at the supplied index and ending at any stop. Malformed input is rejected.
- Acceptance checks cover the directional three-stop example that yields 55 minutes, a single stop, a different starting stop, ties, invalid input, and the 12-stop limit. This milestone covers the backend function. Travel-time estimates, route endpoint integration, and Flutter presentation follow separately.

## UI-12 Itinerary preview

- Creating a travel route opens Your Sri Lanka Adventure with a highlands illustration, selected duration, transport, and interests, and counts for days, attractions, and interests.
- The travel plan groups the server-ordered attractions into days, marks days without suggested stops as free, and opens either an individual day's stops or the full itinerary. Each stop links to attraction details.
- Acceptance checks cover actual preference and attraction values, free days when stops are fewer than days, day and full itinerary navigation, and Back returning to the shortlist.
- Follow-up (ADAPT-01): with a server itinerary, the plan lists every trip day, and empty days appear as free days in their place. Without one, the earlier split applies.
- Follow-up (ROUTE-04): when the server optimized the days, the preview notes that days are planned to keep travel short and fit opening hours.

## UI-13 Day-by-day itinerary

- My Itinerary opens from View Full Itinerary or a day in the preview. Scrollable day tabs show the selected day's themed, numbered timeline with suggested start times, attraction images where available, visit durations, admission, and a lunch break when the plan spans midday. Free days have an empty state.
- The daily summary shows the attraction count. View Route on Map opens a zoomable preview for the selected day's stops with valid coordinates. Tapping a timeline attraction opens its details.
- Acceptance checks cover matching the generated stop order, switching days, opening a free day, and opening the map from a day with coordinates.
- Follow-up (ADAPT-01): with a server itinerary, start times come from the server and include travel between stops, opening hours, and the lunch window. A followed trip adds visit statuses and Check for changes.

## UI-14 Route map preview

- View Route on Map opens a dark preview of the selected day from a generated or saved trip. Numbered markers match the itinerary order. With two or more fully mapped stops, the preview requests the route for the selected transport and shows the route line, distance and estimated travel time. Public Transport labels the estimate as driving time.
- The preview distinguishes loading, unavailable routing, and disconnected stops, with a retry for temporary failures. A direct-distance fallback is labeled as such. If coordinates are missing, the preview shows the available markers while the ordered list retains every stop and links to its details.
- Travellers can pan, zoom, expand, reset, and open directions in Google Maps. Days with two to five fully mapped stops offer full-day directions in itinerary order. On longer or partially mapped days, directions are available for consecutive mapped pairs.
- Acceptance checks cover road geometry and totals, preserved stop order and transport, single and missing-coordinate stops, disconnected routes, load failure and retry, external directions, and expand and reset.

## UI-15 Saved trips

- Travellers can save a generated itinerary from its preview. Saved opens on Trips and offers a Places section for existing bookmarks.
- Saved Trips lists account itineraries with the trip length, stop count, and preferred transport. Travellers can reopen the itinerary, its day timeline and map, or remove the saved trip. Trips remain available after signing in again.
- Acceptance checks cover saving and reopening the generated stop order and preferences, repeated saves without duplicates, removal, account isolation, and existing place bookmarks.
- Follow-up (ADAPT-01): a saved trip stores its server itinerary and can be started and followed from its preview.

## ADMIN-01 Platform administration

- ExploreLanka has a separate React web dashboard. An account with the administrator role can sign in using its existing credentials and sign out. The server rejects unsigned requests and requests from ordinary traveler accounts to all administration endpoints.
- Administrators can search and filter attractions, create and edit catalog entries, and archive or restore them. Archived attractions disappear from the traveler catalog and new trip planning. Existing saved itinerary snapshots and bookings retain their recorded attraction details.
- Administrators can record manual bookings for active attractions with a guest name, email, visit date, and party size. They can search and filter bookings and set their status to pending, confirmed, completed, or cancelled. New bookings start pending. Traveler checkout and payment management are covered by BOOK-02.
- Acceptance checks cover role enforcement, valid and invalid attraction changes, persistent archive and restore across restarts, booking creation and status changes, rejection of invalid bookings, and loading, empty, and error states.

## MOB-01 Android and iOS support

- ExploreLanka runs on Android and iOS from the same Flutter app. The iOS runner displays the ExploreLanka name and uses the same account, catalog, itinerary, and saved-content flows as Android. Persistent sign-in follows AUTH-01 on both platforms.
- The iOS simulator can use a local backend during debug development. An iPhone can use a reachable API URL. Profile and release authentication require HTTPS.
- Acceptance checks cover building the iOS simulator app, launching to the branded startup and login screens, and using the same authentication and session recovery flows. Existing Android behavior remains supported.

## REC-01 Diverse and popularity-aware recommendations

- The Plan shortlist ranks eligible category matches using Maximal Marginal Relevance (MMR). The ranking favors matching interests and reduces repeated combinations of category and district. The first result uses relevance and regeneration history. Later results may favor a relevant lesser-known attraction until one appears.
- An attraction qualifies as lesser-known when its positive popularity score is below the median threshold of eligible scored attractions and at least three eligible attractions have positive scores. Missing and zero scores are treated as unknown.
- The shortlist keeps UI-11 admission and duration filters, removals, regeneration, reasons, and result limits. Sentence-BERT description matching, a knowledge graph, and verified travel Q&A are planned follow-up work.
- Acceptance checks cover an equally relevant shortlist spanning different districts or categories, preference for a lesser-known candidate when relevance and diversity are comparable, unknown scores, and preservation of UI-11 filters and regeneration.

## BOOK-01 Traveler booking requests

- A signed-in traveler can request a reservation for a single active catalog attraction from its details, or for all ordered stops in a generated or saved itinerary from its preview. The traveler supplies a visit or trip start date and party size. Saving an itinerary remains a separate action.
- The booking review and booking history show every itinerary day, preserving stop order and labeling days without stops as free. After confirming the itinerary selection, the traveler sees active hotels in its stop districts and both actions, “Review charges with hotel” and “Review charges without hotel.” The hotel action becomes available after selecting a hotel, which shows check-in and checkout dates. The other action skips the hotel even if one is selected and remains available when no hotels match or the list fails to load.
- A successful request creates a pending booking with a reference, date, party size, ordered itinerary stops by day where applicable, and the optional hotel. Travelers can reopen their own requests and view their latest status from Profile. Administrators can review the requests and change status through the existing dashboard.
- Online payment and confirmation are covered by BOOK-02. Live inventory, room selection, and automatic supplier confirmation are outside this scope.
- Acceptance checks cover a standalone attraction, both itinerary hotel choices, empty hotel results, date and party validation, archived attractions, invalid hotel selection, repeated submissions, account isolation, and status changes from the dashboard.

## BOOK-02 Booking checkout and payment management

- After choosing a date, party size, and optional itinerary hotel, signed-in travelers review each stop’s admission charge for their whole party, the platform charge, and the total payable online in LKR. Free admission is labeled separately from unknown prices. Unlisted admission may be payable at the attraction. A selected hotel adds its nightly LKR rate multiplied by the number of nights to the online total. The nightly rate covers the booking party. Hotel availability is reviewed separately. Checkout without a hotel has no lodging charge.
- Confirm and pay opens PayHere in the browser for billing details and payment method selection. A verified successful payment confirms the booking automatically. Travelers can refresh the booking from checkout or Profile to see the latest status, and retry after a verified failure or cancellation. Existing pending traveler bookings can review charges and pay if their dates and attractions remain eligible.
- The admin dashboard lists manual and traveler bookings together and shows booking status, payment status, the quoted total, and the payment reference when available. Admins can refresh the list, complete paid bookings and eligible legacy confirmations, or cancel bookings outside an active payment. Cancelling a booking in the dashboard does not issue a refund.
- Acceptance checks cover party-size calculations, free and unknown admission, multi-night lodging totals, no lodging charge when skipped, legacy pending bookings, account isolation, abandoned and failed payment, rejection of mismatched or forged callbacks, repeated callbacks, successful confirmation, and admin status restrictions.

## BOOK-03 Demo booking checkout

- In demo mode, bookings preserve catalog admission prices and confirmed free admission. Stops without prices show illustrative admission amounts. The review uses ordinary price labels and shows the platform fee and total in LKR.
- After selecting a card network, a traveler can confirm the booking and immediately see the confirmed booking in checkout and Profile. The admin dashboard identifies demo bookings and offers the existing booking controls. The card entry screen identifies the accepted test numbers.
- Acceptance checks cover pending bookings without a prior quote, stable sample prices, party totals, explicit confirmation, repeated submissions, ownership, admin labeling, and disabling demo payments in production and live payment mode.

## BOOK-04 Card payment selection

- Travelers choose Visa or Mastercard before confirming checkout. When online charging is enabled, the selected card network opens in PayHere and a verified payment confirms the booking.
- Local checkout opens a test-card form for the selected network. It requires a cardholder name, a designated test card number, a current or future expiry month, and a three-digit security code. Valid entries confirm the booking and cancelled or invalid entries leave it pending. The form identifies the accepted test number.
- Acceptance checks cover both card choices, an unselected card type, invalid method codes, forwarding the selected network to PayHere, and local confirmation.

## ADMIN-02 ExploreLanka admin design

- Admin sign-in uses the mobile app’s Sigiriya illustration, cream background, teal branding and orange action. An accessible control shows or hides the password.
- Attractions, Bookings and their forms share the same visual theme. Filter buttons show counts by visibility or booking status, and the dashboard adapts to narrower screens with horizontally scrollable tables.
- Acceptance checks cover desktop and narrow sign-in layouts, password visibility, switching pages, filtering records, and opening the existing add and edit forms.

## ADMIN-03 Hotels, payments, and reports

- Administrators can add, edit, search, archive, and restore hotel listings. Administrators set a positive LKR nightly rate for each hotel. In standard checkout, active listings with a rate appear when the district matches. In demo checkout, unrated listings show a labeled sample rate. Existing bookings retain their hotel snapshots.
- The Payments view shows the latest payment state per traveler booking, including unpaid bookings, with the quoted amount, selected card network, checkout type and available references. Administrators can search and filter by payment state. Booking status remains managed in Bookings.
- Reports show registered and traveler account counts, total bookings, active hotels, booking counts by status, monthly booking activity, and LKR gross collections and platform fees. Live collections and platform fees include paid live records. Local, sandbox, and unclassified older collections are shown separately, and chargebacks are excluded from paid totals.
- Acceptance checks cover editing nightly rates, hotel changes in checkout, archived listings, payment search and filtering, empty reports, monthly grouping, revenue classification, and admin-only access.

## ROUTE-02 Larger-trip route optimization prototype

- The standalone larger-trip optimizer accepts a directional travel-time matrix in minutes, a fixed starting stop, and a configurable search time. It returns every stop exactly once, allows any final stop, and reports the total from the supplied matrix. It supports matrices larger than 12 stops.
- The returned route is at least as good as the nearest-neighbor baseline on the same input, including when the search ends before finding a candidate. Acceptance checks cover the 55-minute example, alternate starts, invalid input, fallback, and a complete 100-stop route.
- This milestone covers route ordering and benchmarks with supplied travel-time matrices. Fetching road times and wiring the itinerary endpoint are separate milestones.

## ROUTE-03 Road travel-time matrix

- The backend provides directional road travel times and distances between selected catalog attractions using OSRM with OpenStreetMap data for Sri Lanka. The request lists 1–100 different active attractions and the traveller's transport, which defaults to Car. Rows and columns follow the requested order. Times are in minutes, distances are in kilometres, and the diagonal is zero.
- Car and Motorbike use the car road network, and Walking uses the foot network. Public Transport uses road driving times and is labeled as an estimate. Pairs with no road route, for example across water without a ferry link, are returned as empty values and listed. The response also reports how far each attraction is from the nearest road.
- An export command writes the matrix for all active attractions, with names and coordinates, for offline route solvers such as HGS and CP-SAT. Invalid, duplicate, or archived attractions are rejected. When OSRM is not configured or unavailable, the request fails with a retry message.
- This milestone supplies matrices only. The travel-route endpoint and the app continue to use the existing visit order until a solver is integrated.
- Acceptance checks cover coordinate order, unit conversion, directional times, unroutable pairs, requests split to the server's table limit with the same result as a single request, each transport mapping, invalid requests, and OSRM errors and network failures. The limit applies to all unique coordinates in each request across both axes.

## REC-02 Offline recommendation model training

- Train a description-based relevance model for the eight planner interests using a bundled set of manually labeled Sri Lankan attractions. Each attraction belongs to one split, and training uses only the training split.
- A local command saves the learned model and reports per-interest top-three rankings and aggregate hit@1, precision@3, and recall@3 on held-out attractions. This milestone covers offline evaluation. Live recommendations continue to use REC-01.
- Acceptance checks cover a run without network access or MongoDB, creation of a model and metrics JSON file, evaluation after reloading the model, and repeatable metrics for the same data.

## INFRA-01 Intelligence service

- The backend can use an internal Python intelligence service for the planned research components: the tourism knowledge graph (DATA-03), cold-start relevance (REC-04), exposure-aware ranking (REC-05), diversity (REC-06), contextual suitability (CTX-01), and itinerary repair (ADAPT-01). The mobile app and admin dashboard continue to call only the Express API.
- Recommendations, routes, and other features keep working when the service is not configured or cannot be reached, because they use their existing behavior. GET `/api/intelligence/status` reports whether the service is configured and available, with its version and enabled components.
- Acceptance checks cover the status when the service is unconfigured, available, or unreachable, the service health check, JSON requests to the service, and failures from network errors, error statuses, and invalid responses.

## DATA-03 Sri Lankan tourism dataset and knowledge graph

- The catalog import records each core attraction's province, average rating, best months to visit and the source wording, planner interests, and USD budget range from `attractions.csv`. It also imports the "new" rows of `lesser_known_candidates_cleaned.csv` with their review counts. Candidates marked existing, duplicate, or not an attraction are reported and skipped. A lesser-known attraction's ID is derived from its name. An optional `catalog_id` column pins the ID, so a corrected name keeps its attraction and the import renames it. Without a pinned ID, re-imports never change a name. The first use corrects "Historical Mansion Meseum" to "Historical Mansion Museum" (L86832B, 2026-12-10).
- Until data cleanup, missing details use sample values derived from the core catalog: district-centroid coordinates with a small per-place offset, category medians or common values for visit length, rating, budget, hours, and indoor or outdoor setting, and province-specific best months. Sample descriptions begin with "Sample description". Each record lists sampled fields in `sampleFields`. Re-importing real values replaces those samples and clears the flags. Admission prices are never sampled.
- The intelligence service builds a knowledge graph of attractions, districts, provinces, categories, interests, best months, environments, and nearby attractions within 60 minutes. Nearby times use OSRM road times when exported and otherwise use labeled straight-line estimates. For given attractions and an optional month, the graph returns district, province, categories, interests, best months, in-season status, nearby places, indoor alternatives, nearby places sharing an interest, and sampled fields.
- Acceptance checks cover month-range parsing including year wraparound, the imported fields, lesser-known statuses and stable IDs, renaming through a pinned `catalog_id` (and rejecting a malformed one), valid records after sampling, values derived from the core catalog, unsampled fees, preservation of real values, replacing samples on re-import, idempotent imports, graph structure, road-time precedence and unreachable pairs, saved graph reloads, context queries, and unavailable-service fallbacks.

## DATA-04 Reviewed attraction descriptions

- Attractions whose description is still a sample can receive a description from the lead section of their English Wikipedia article. A script searches Wikipedia, checks each article's Wikidata coordinates and country against the catalog, and writes one review row per attraction with the proposed text, article link, and a match confidence. A match is high confidence only when the article name contains every distinctive word of the attraction name, the place is in Sri Lanka, and it lies within 15 km of the catalog coordinates (50 km where the catalog coordinates are sampled). Articles sharing fewer than half of the distinctive words, disambiguation pages, lists, and stubs are never proposed.
- Only high-confidence rows are pre-approved. A person approves or rejects each row and may shorten or edit the text. Approved rows are added to the description manifest, and rejected articles are not proposed again for that attraction. Nothing reaches the catalog without this review.
- On import, a reviewed description replaces a sample description and clears its sample flag. It never replaces text from the curated catalog, and curated text added later replaces it. Native-script names and pronunciations are removed, and text is limited to about 1,200 characters, ending at a sentence.
- Each reviewed description keeps the article title, link, and CC BY-SA 4.0 licence. The attraction details screen shows this credit with links below the description and marks the text as an excerpt. Curated descriptions show no credit.
- The descriptions also give SBERT (REC-04) real text, because sample descriptions are excluded from embeddings.
- Acceptance checks cover name matching with generic words, diacritics, and apostrophes; confidence from name, country, and distance; rejection of unrelated articles, disambiguation pages, lists, and stubs; text cleanup and length; review-file round trips; applying approvals, rejections, and pending rows; import precedence of curated, reviewed, and sample text; credit handling in the repository; and the Flutter credit model.

## DATA-05 Reviewed attraction coordinates

- Attractions whose coordinates are still sampled, currently the 164 lesser-known places, can receive real coordinates from OpenStreetMap or, where a reviewed DATA-04 description exists, from Wikidata. A script searches OpenStreetMap by the full name, then by the name's distinctive words, then by name and district. It writes one review row per attraction with the proposed position, a map link, the source's district, and a match confidence.
- A match is high confidence when the source name contains every distinctive word of the attraction name, the source places it in the catalog district (spelling variants such as Monaragala and Moneragala count as the same), and it is a visitable feature such as a viewpoint, waterfall, temple, or park rather than a village. A match is also high when two independent sources agree within 2 km. Matches outside Sri Lanka, and names sharing fewer than half of the distinctive words, are never proposed. Matches in another district are low confidence.
- Only high-confidence rows are pre-approved. A person checks each place on the map, approves or rejects it, and may correct the coordinates. Rejected sources are not proposed again for that attraction. Approved coordinates outside Sri Lanka are refused.
- On import, reviewed coordinates replace sampled ones and clear their sample flags. They never replace curated coordinates, and curated coordinates added later replace them. Run the knowledge graph build afterwards so nearby-place links use the new positions.
- The attraction details screen credits the source of looked-up coordinates, for example "Location: © OpenStreetMap contributors" with the ODbL licence, with links.
- Acceptance checks cover candidate parsing, district spelling variants, confidence by name, district, and feature type, rejection of unrelated or foreign places, distance-based district checks, agreement between sources, review-file round trips, coordinate validation on apply, import precedence, source credits in the repository, and the Flutter credit model.

## DATA-06 Review-derived relevance labels and review profiles

- A conversion turns the review export (`Reviews.csv`, 16,156 reviews of 76 catalog attractions) into relevance labels for REC-04 training. A review means the reviewer visited the attraction, so it is a "visited" label, not a rating. Star ratings are not used as labels.
- Each reviewer who reviewed at least two catalog attractions can become one traveler. One reviewed attraction is held out as relevant. The traveler's interests are those most shared by their other reviewed attractions. Unvisited catalog attractions are drawn as not relevant, in proportion to their review counts, so relevant and not-relevant examples are equally popular and the model cannot learn popularity in place of relevance. Group type is taken from the reviews' text only when one type is clearly named. Budget, trip length, and transport are unknown and stay blank.
- Reviewers are pseudonymized. Their IDs, locations, and names are not written to the labels. The conversion is seeded and repeatable and is capped at 1,500 travelers by default.
- Review text forms a profile of each reviewed attraction: up to 40 of its most helpful reviews, taken only from reviewers who are not in the labels. The relevance model compares the selected interests with this profile as an additional feature. Review text is never shown in the app.
- Training reads the planner-labeled CSV, the review-derived labels, and app feedback, and reports test metrics for each label source separately as well as combined.
- The source and licence of the review export are not yet confirmed. Until they are, the derived files stay out of version control.
- Acceptance checks cover matching names, aliases, and curly apostrophes; distinct visits per reviewer; interest and group-type inference; popularity-weighted sampling; held-out labels with only unvisited negatives; repeatable seeded output; pseudonymous IDs; profiles that exclude labeled reviewers; blank trip details in training; the review-profile feature; and per-source metrics.

## DATA-07 Dataset sources and licences

- **What it is.** Every dataset behind the attraction catalog is recorded with its author, licence and link, so reports can cite it, and every catalog row says which datasets it came from.
- **Sources list.** `backend/data/sources.csv` has one row per dataset: `source_id`, title, author, publisher, year, URL, DOI, licence and licence URL, access date, local file names, what it was used for, and notes. It covers:
  - the Sri Lanka Trip Planner Dataset (Induwara Ashinsana, MIT);
  - Tourism and Travel Reviews: Sri Lankan Destinations (Taniya Sewwandi, Mendeley Data 2023, CC BY 4.0), which is `Reviews.csv`;
  - the Sri Lankan Tourism Reviews Dataset on Hugging Face (UOM-CSE-E23, CC BY 4.0), which supplied the processed sentiment;
  - the Sri Lanka Tourist Attractions CSV (du1ana, no licence stated);
  - Travel destinations reviews in Sri Lanka (Nethum D Perera, Kaggle 2024, **CC BY-NC 4.0**), the Google Maps reviews behind the lesser-known candidates;
  - Google Maps lookups and the project's regional seed;
  - Wikipedia, OpenStreetMap, Wikidata, Wikimedia Commons/Flickr photos and Open-Meteo.
- **Row sources.**
  - `attractions.csv` gains `source_ids`: every dataset that supplied the row, separated by semicolons. Core attractions list the two review datasets, plus the trip planner when their details or coordinates came from it. It also gains `coord_source_id`, the dataset that supplied the coordinates. The earlier `source` and `coord_source` columns are kept.
  - `lesser_known_candidates_cleaned.csv` gains `source_ids`.
  - Per-record credits for Wikipedia descriptions, looked-up coordinates and photos are unchanged.
- **Checks.** The catalog import stops if a CSV names a source id that `sources.csv` does not list, and warns about sources that still have TODO fields. A test checks the project data the same way.
- **Report table.** `npm run data:sources` prints a Markdown table (or CSV with `--csv`) of every source. It shows the author, licence, link (the DOI when there is one), use, and how many catalog attractions and coordinates each source supplied. Only imported lesser-known places are counted.
- **Open items.**
  - The Kaggle dataset's download date is TODO, as are the date and person behind the Google Maps lookups.
  - The Kaggle data is licensed NonCommercial: its 164 lesser-known attractions may be used for the academic project, but not in a commercial release.
  - The du1ana data has no licence. On 2026-12-10, 11 of its 17 coordinates were replaced by reviewed OpenStreetMap coordinates. The other 6 (St Clair's Falls, St Anthony's Church, Kirinda Beach, Sakkotei Cape, Kayts Island Fort, Pesalai Beach) still need a manual coordinate, or the owner's permission. The 14 attraction names still come from du1ana and are cited.
- **Replacing a dataset's coordinates.**
  - `node scripts/fetchAttractionCoordinates.js --replace <source_id>` looks up new coordinates for every row whose `coord_source_id` is that source. It writes them to `data/coordinateReplacementReview.csv`, with the distance from the current coordinate.
  - `--apply --replace <source_id>` writes the approved ones into `attractions.csv` with `coord_source_id` `openstreetmap` or `wikidata`.
  - The import then replaces the stored coordinates and credits OpenStreetMap or Wikidata. It warns about rows that name a lookup source without a reviewed entry.
- **Acceptance checks:** ids split on semicolons; a row naming a reviewed lookup replacing stored coordinates (and being reported when its reviewed entry is missing); unknown ids reported; TODO sources listed; required columns and unique ids enforced; usage counted once per row; every id in the project data listed.

## REC-04 Cold-start relevance with SBERT and TabPFN

- Plan recommendations rank eligible attractions with a learned relevance score from the intelligence service. Without a trained model, the score combines Sentence-BERT similarity between the attraction text and the selected interests with explicit interest tags, so new travelers receive personalized results without history. With a trained model, a fine-tuned TabPFN classifier predicts relevance from these similarities and from budget, group, transport, visit time, popularity, rating, and data quality features. Sample placeholder descriptions are excluded from the text.
- One request ranks all candidates. The REC-01 and UI-11 filters, MMR diversity, lesser-known boost, removals, and regeneration still apply. The service score replaces only the interest-tag share. Cards can show model reasons, for example a similar description or predicted relevance. If the service is unavailable, slow, or incomplete, recommendations use the REC-01 tag ranking. The response states which source ranked the list.
- The app records implicit feedback by recommendation session. Stops kept in a travel route and bookmarked suggestions count as relevant, and removed suggestions count as not relevant. Feedback never blocks planning. Training combines this feedback with the user-supplied labeled CSV, keeps each traveler in only one split, and reports ROC AUC and NDCG@5 on held-out travelers against SBERT and tag-matching baselines. It also saves held-out calibration predictions for CTX-01.
- Acceptance checks cover cached and normalized embeddings, features for unknown and sampled values, cold-start ranking and reasons, stale-model rejection, the ranking endpoint, the labeled CSV format, the minimum data requirement, traveler-disjoint splits, NDCG, real TabPFN fine-tuning (opt-in), ranking with service scores, each fallback case, feedback validation and labels, and the Flutter feedback request.
- Follow-up (2026-12-14): an offline experiment (`npm run relevance:ensemble`) tests whether combining TabPFN with LightGBM improves relevance. It uses the same labels, features and traveler split as training. It compares TabPFN, LightGBM, logistic regression, their mean and rank mean, a weighted blend and a stacked model, with SBERT and tag matching as baselines. It reports ROC AUC and NDCG@5 on the held-out travelers, with 95% intervals from resampling travelers and each model's ROC AUC gain over TabPFN. Ensemble weights are chosen on the calibration travelers, never the test travelers. The live service is unchanged. Acceptance: blend weights favour the informative model, stacking learns to trust it, intervals resample travelers and pair the gain, every model is scored on test travelers only, a TabPFN model from another split is refused, and TabPFN scores are cached per model version.
- Follow-up (2026-12-21): `npm run relevance:cv` evaluates the relevance model with 5-fold cross-validation grouped by traveller, so every label is scored once by a model that never saw that traveller. This replaces the single 15% test split when there are few labels, such as early in the user study. It reports ROC AUC and NDCG@5 over all labels with 95% intervals, the paired gain over the SBERT and tag-match baselines, each fold's ROC AUC, and results per label source (reviews, app). It saves no model, so the live service is unaffected. Acceptance: each traveller is held out in exactly one fold, every label gets one prediction, intervals contain the estimate, sources are reported separately, and too few travellers for the folds is refused.
- Follow-up (2026-12-14, user study preparation): real users will provide preference labels for retraining.
  - Each recommendation card asks "Is this a good suggestion?" with a thumbs up (Good suggestion) and a thumbs down (Not for me). A rating is sent at once as explicit feedback: thumbs up counts as relevant, thumbs down as not relevant. Changing the rating sends the new one, and the latest action per session and attraction is the label, as before. After rating, the card says "Thanks for your feedback".
  - Feedback from a signed-in traveller carries an anonymous participant ID, so all of one person's planning sessions stay in the same training split. Without a valid session, feedback is still recorded by session. No account ID, email or name is stored with feedback or written to the export.
  - Feedback keeps the group size when the traveller chose one.
  - The export reports how many travellers the labels come from.
  - Acceptance: group size is kept and validated; thumbs up and thumbs down are accepted and labelled 1 and 0; the pseudonym is stable per account and does not contain the account ID; signed-in feedback stores it and anonymous feedback does not; labels are grouped by participant across sessions; the app sends the session token with feedback only when signed in; tapping thumbs up shows the thanks message and sends a like with the group size.
- Follow-up (2026-12-26, first study sessions): creating a route must not overwrite a rating. The app sends `select` for every card still listed when the traveller creates a route, so a card rated thumbs down and then kept in the list was labelled relevant. `select` now never replaces an earlier action from the same session: a thumbs down, thumbs up or removal made before the route stays the label, and a rating made after the route still replaces `select`. `npm run feedback:export -- --since YYYY-MM-DD` exports only feedback recorded from that day (UTC) on, so earlier test sessions can be left out without deleting them. Acceptance: dislike then select gives 0, like then select gives 1, select then dislike gives 0, and an invalid date is refused.
- Follow-up (2026-12-27, thumbs-down reasons): in the first study sessions, thumbs down meant "already visited" or "too many temples in one list" as well as "not interested", so one label mixed three meanings. Thumbs down now opens a sheet, "Why is this not for you?", with Not interested, Already visited and Too similar to other suggestions. Only Not interested is a not-relevant label. Already visited and Too similar are stored with the feedback but give no relevance label, and they still stop a later route from turning the card into a relevant label. Dismissing the sheet sends nothing. Acceptance: the sheet offers the three reasons; choosing one sends `dislike`, `visited` or `similar`; dismissing sends nothing; the server accepts all three; `visited` and `similar` produce no training row, including when followed by `select`; a later `dislike` in the same session replaces them.
- Follow-up (2026-12-27, location features): the relevance model gets two features describing where an attraction lies relative to the places the trip is built around ("anchors"): the distance in km to the nearest anchor and whether an anchor is in the same district. Review-derived labels use the reviewer's other visits as anchors (`anchor_ids` column), the same visits their interests are inferred from. Live requests send no anchors yet, so the features are unknown there and live ranking is unchanged; a "where are you travelling" preference or bookmarked places could supply them later. Acceptance: anchors resolve to catalog coordinates and districts, unknown anchors are dropped, rows without anchors get unknown values, regenerating the review labels keeps every other column identical, and the anchors of a review traveller are exactly their other visits.
- Follow-up (2026-12-27, model comparison): `npm run relevance:compare` trains and compares five relevance models (fine-tuned TabPFN, LightGBM, random forest, logistic regression and an MLP neural network) with the SBERT and tag-match baselines, on the same features and the same five traveller-grouped folds. `--without-anchors` repeats the comparison without the location features. It reports ROC AUC and NDCG@5 with 95% intervals, the fold mean and spread, and each model's paired ROC AUC difference from TabPFN. It saves no model. `npm run relevance:train -- --out <folder>` saves a trained model to a folder other than `artifacts/relevance`, which the live service does not load. Acceptance: every model scores every label once on the same folds, intervals contain the estimate, the ablation drops exactly the two location features, cached TabPFN predictions are reused only for the same labels, features and settings, unknown model names are refused, and training saves to the chosen folder.
- Follow-up (2026-12-27, live location anchors): each recommendation request from the app sends up to 50 anchor places: cards rated thumbs up or "Already visited" in the session first, then bookmarked attractions, then the stops of the account's saved trips, newest trip first. Removed cards, other thumbs-down reasons and featured (non-attraction) bookmarks are not anchors. If saved trips cannot be loaded within 3 s, they are skipped and recommendations still load. The API accepts `anchors` as up to 50 attraction ids (repeats dropped; more than 50 or a malformed id is a 400 "Enter valid travel preferences."); unknown ids are skipped. The intelligence service fills the two location features from the anchors' coordinates and districts, and a candidate is never its own anchor. With no anchors, the features stay empty as before. Ranking is unchanged while the live service uses SBERT; the anchors take effect once a trained model is live. Acceptance: backend tests for validation, de-duplication and catalogue resolution; service tests for the features from sent anchors, self-exclusion and the 50-anchor limit; app tests for the anchor order and for sending none when there are none.
- Follow-up (2026-12-27, LightGBM live model): recommendations are ranked by a trained LightGBM model when one is saved, and by SBERT otherwise, as before. `npm run relevance:train-live` trains it in seconds on the labelled data, prints held-out ROC AUC and NDCG@5 against SBERT and tag matching, and saves it to `artifacts/relevance-lightgbm/`; `POST /recommend/reload` or a restart loads it. The live service never loads fine-tuned TabPFN, which remains the evaluated research model (`npm run relevance:train`). With LightGBM live, the response's relevance stage is `lightgbm`, the model version is reported, reasons add "Predicted relevance N%", conformal "Uncertain fit" sets apply, and the location anchors change the ranking. Acceptance: a test trains LightGBM, checks the saved file, metrics and calibration, loads it as the live model and scores with it; the live loader refuses a TabPFN model and an unknown model name is refused; a full rank of 197 candidates takes about 180 ms.

## REC-05 Exposure-fair stochastic recommendations

- When the intelligence service is available, the Plan shortlist is sampled from a Plackett-Luce policy rather than chosen deterministically, so attractions just below the top are shown some of the time and regeneration draws a fresh list. Each step draws the next attraction with probability that grows with the REC-01 shortlist score, which combines relevance, new-interest coverage, a redundancy penalty, and a penalty for previously shown attractions, plus a small boost for lesser-known attractions. The first result ignores the boost, as in REC-01, and a regenerated list always contains at least one attraction that was not shown before.
- For each request, the service chooses the sampling temperature and lesser-known boost that give the best expected ranking quality (nDCG) while keeping lesser-known attractions' expected exposure per unit of relevance between 1.0 and 1.5 times that of popular attractions. Lesser-known follows the REC-01 median rule. When no setting reaches the band, the one closest to equal exposure per relevance is used. The boost is limited to 0.3, far below a large difference in relevance.
- Each recommendation carries its expected exposure. The response states that Plackett-Luce ordered the list and reports the chosen temperature, boost, exposure ratio, expected nDCG, whether the band was met, and the deterministic REC-01 figures for comparison. Without the service, or with an invalid selection, the REC-01 MMR shortlist and its lesser-known boost are used unchanged.
- An offline evaluation compares REC-01 with the policy over 108 planner profiles: single interests and pairs of interests, each with 1-, 3-, and 7-day trips. It reports mean nDCG, median exposure ratio, the share of profiles within the band or under-exposed, catalog and lesser-known coverage over repeated requests, and the Gini of total exposure.
- Acceptance checks cover the median rule, the deterministic policy reproducing MMR, redundancy spreading the list, the band met with small nDCG loss, seeded repeatability and variation between seeds, the new-attraction rule, inputs without groups and very short lists, the Gini measure, the endpoint returning a selection only when a limit is sent, Express using a valid selection, and Express falling back to MMR for invalid selections.

## REC-06 Quality-diversity shortlist with MAP-Elites

- When the intelligence service is available, the Plan shortlist is chosen as a whole set rather than built one place at a time. MAP-Elites keeps an archive of candidate shortlists on a 6 × 6 grid of category variety (how unalike the categories are) and geographic spread (mean distance between places). Each cell holds the best shortlist found with that kind of diversity. The archive starts from shortlists sampled by the REC-05 policy and improves them by swapping places.
- A shortlist's quality rewards relevance, the exposure the REC-05 policy would give its places, and coverage of the selected interests. It penalizes visits plus estimated travel that exceed 8 hours per trip day, and admission for the group that exceeds the budget. Group size is the traveller's explicit group size (CTX-01) when given, otherwise the default for the group type.
- The shown shortlist is drawn from the archive's shortlists within 0.05 of the best quality, favoring more varied categories, and the REC-05 policy then orders it. On regeneration, shortlists made only of previously shown places are excluded. The response reports the number of filled cells, the best quality, the number of near-best alternatives, and the chosen shortlist's quality, variety, spread, and cell.
- If MAP-Elites cannot run, the REC-05 sampled shortlist is used. Without the service, REC-01 applies.
- The shortlist stage is configurable with `INTELLIGENCE_DIVERSITY`:
  - `fair-map-elites` (default, chosen after the option comparison): MAP-Elites also records each shortlist's lesser-known share and draws only from shortlists closest to a lesser-known share proportional to lesser-known relevance (the REC-05 1.0–1.5 band).
  - `map-elites`: as described above.
  - `feasible`: the first REC-05 sampled shortlist that fits the trip's time and budget.
  - `off` or `0`: the REC-05 sample alone.

  The response names the mode used.
- The offline evaluation compares REC-01, REC-05, and REC-06 on nDCG, intra-list diversity, distinct categories and districts, the share of shortlists exceeding trip time, exposure fairness, coverage, and exposure Gini.
- Acceptance checks cover the diversity descriptors, the fairness descriptor and band preference, the feasibility filter and its fallback, each mode at the endpoint and in configuration, quality rewards and penalties, a filled archive with a valid and repeatable shortlist no worse than its seed, regeneration excluding fully repeated shortlists, intra-list diversity, empty input, the endpoint running or skipping MAP-Elites, and Express reporting the MAP-Elites order and sending coordinates.

## CTX-01 Contextual suitability: trip dates, weather, rules, and uncertainty

- The planner accepts two optional inputs: a trip start date (from today to a year ahead) and a group size (1–50). Choosing a group type sets a starting size (Solo 1, Couple 2, Family 4, Friends 4), which Couple, Family, and Friends travellers can change. Without a size, the same defaults apply. Both values are saved with a trip and sent with feedback.
- Admission is checked for the whole group: an attraction whose fee × group size exceeds the trip budget is not suggested. This applies with and without the intelligence service.
- With a start date within the next 16 days, Express fetches a daily forecast from Open-Meteo for each district with candidate attractions, for the trip days inside the forecast window. Forecasts are cached for an hour. Later trips, and failed weather requests, fall back to seasonal rules only, and planning never fails because of weather.
- When the intelligence service is available, a context stage runs after relevance and before the REC-05 and REC-06 stages. Rules come from a JSON file, so thresholds change without code changes:
  - Group budget (hard): admission for the group above the budget excludes the attraction.
  - Rain (soft, −0.15): an outdoor attraction whose district has a 60% or higher chance of rain on a trip day. The reason names an indoor alternative nearby from the knowledge graph when there is one.
  - Season (soft, +0.04 or −0.08): the trip month is inside or outside the attraction's best months. Skipped when best months are sample placeholders.
  - Family and strenuous (soft, −0.1): a family trip to a hiking, trekking, climbing, rafting, adventure, or rock attraction.
- With a trained TabPFN model, conformal prediction (α = 0.1) gives each attraction a set of plausible outcomes. A set holding only "suits" is confident. A set holding both outcomes is shown as "Uncertain fit". A set holding only "does not suit" lowers the score by 0.15 with the reason "Unlikely to suit these preferences". Likely rain on an outdoor attraction adds "does not suit" to its set. With the SBERT cold-start scorer, no conformal sets are produced.
- Each recommendation carries its context: rule reasons, whether the fit is uncertain, and the trip-date weather (highest chance of rain, rainy days, highest temperature). The response states whether weather came from a forecast, seasonal rules, or neither, and how many attractions were excluded. Excluded attractions are never shown or selected.
- The recommendations screen shows the start date and group size with the other preferences, an "Uncertain fit" badge, a weather chip with the rain chance and temperature, the rule reasons, and the credit "Weather data by Open-Meteo.com" linking to Open-Meteo whenever forecasts are shown.
- An offline check (`npm run conformal:evaluate`) measures class-conditional coverage on held-out travellers from the model's calibration split.
- Acceptance checks cover start date and group size validation, group-level admission with and without the service, the forecast window, Open-Meteo parsing and failure typing, per-district fetching and caching, weather failures returning no forecast, each rule and its reason, sampled best months being skipped, conformal coverage at the target rate, too little calibration data keeping both outcomes, the stage applying conformal sets only to TabPFN scores, the endpoint returning context and keeping excluded attractions out of the shortlist, Express removing excluded attractions and forwarding context, an explicit group size overriding the group-type default in MAP-Elites, and the app sending, saving, and showing the new values.


## ADAPT-01 Server-side itinerary, active trips, and minimum-perturbation repair

- **Server-side itinerary.** After a travel route is created, the server plans each day: the ordered stops are split over the trip days as before. Follow-up (ROUTE-04): new itineraries assign stops to days with Hybrid Genetic Search, and the even split remains the fallback.
  - Each visit gets a start and end time from 08:30, after the previous visit plus travel, no earlier than opening time, and outside a free lunch hour (12:30–13:30).
  - A visit that would run past closing time or 18:30 is kept but marked as possibly running late.
  - Travel uses road times when OSRM is available and a labelled straight-line estimate otherwise.
  - Without the server plan, the app keeps its own day split and suggested times (UI-12, UI-13).
- **Saved plans.** Saving a trip stores this plan. Trips saved earlier get a plan the first time they are followed.
- **Following a trip.** A saved trip can be followed from its preview. Without a start date, the traveller chooses one first.
  - The day timeline shows server times, travel minutes, replacement visits, and late warnings.
  - Each visit can be marked in progress, done, skipped, or planned again.
- **Checking for changes.** Following a trip offers Check for changes. It looks at days from today onwards for three disruptions:
  - rain at or above the CTX-01 threshold on an outdoor visit's date (Open-Meteo forecast);
  - an attraction that is archived or closed at the planned time;
  - a planned visit today whose start time has passed.
- **Repairing the plan.** When something is disrupted, the server proposes a repaired plan for today onwards.
  - It never changes completed, in-progress, or skipped visits or earlier days. It keeps visits inside opening hours, the day, and the lunch break. It keeps rained-out outdoor visits off rainy days.
  - It prefers, in order: retiming a visit, moving it to another day, replacing it with a nearby attraction that matches the trip's interests and fits the remaining budget, and finally dropping it.
  - Visits the disruption did not affect stay as they were whenever possible.
  - The intelligence service solves this with CP-SAT. Without the service, or when CP-SAT finds no plan, a greedy repair produces one.
- **Accepting a repair.** The Plan changed sheet lists the disruptions and each change: moved, retimed, removed, or added, with days and times. It also says whether the optimiser or the quick fix produced the plan.
  - Apply changes makes the proposal the trip's plan and adds snapshots of new places. Keep current plan leaves it unchanged.
  - A proposal can be applied only while the plan is unchanged since it was made.
  - Concurrent changes from another device are refused with a message to reload.
- **Acceptance checks:**
  - Scheduling: travel, opening hours, lunch, and late marking; the road and estimated travel sources; the itinerary endpoint's validation.
  - Detection: each disruption, with completed and in-progress visits never disrupted.
  - Greedy repair: moving, replacing, dropping, and re-timing a day that is behind.
  - CP-SAT repair: moving a rained-out visit while leaving others untouched; replacement by relevance; budget and opening hours for replacements; retiming versus moving when behind; fixed completed visits; unreachable pairs.
  - Merging: completed visits keep their recorded times, and changes are described.
  - Flows: a check with CP-SAT, the greedy fallback, accepting, a stale proposal, a quiet check clearing an old proposal, statuses with version conflicts, trips without a date or plan, and simulation switched off.
  - App: parsing; following, repairing, and checking off a visit in the app flow.

## ROUTE-04 Multi-day itinerary optimization with Hybrid Genetic Search

- **What changes.** A new itinerary no longer splits the route order evenly over the trip days. The server decides which day each chosen attraction is visited and the order within each day, using road travel times (ROUTE-03, or the labelled estimate), each attraction's visit duration and opening hours, and a day from 08:30 to 18:30 with the lunch hour kept free.
  - The goal is the least travel within days. Nearby attractions share a day, and visits fit opening hours where possible.
  - Every chosen attraction stays in the plan. When the days cannot hold them all, the plan with the least overrun is kept and visits that run past closing time or 18:30 are marked as possibly running late, as in ADAPT-01.
  - Days are ordered so that the move from one day's last stop to the next day's first stop is short. When there are more days than needed, the stops are spread over the first days and the remaining days are free.
  - The same attractions and preferences always give the same plan, so a saved trip matches the preview the traveller saw.
- **Where it applies.** New itineraries from Create My Travel Route and newly saved trips. Trips saved earlier keep their stop order. Visit times, lunch, late marking, following a trip, and repair work as in ADAPT-01.
- **Fallback.** The intelligence service solves the plan with Hybrid Genetic Search (PyVRP). Without the service, or when its answer does not plan every stop exactly once, the earlier even split is used. The itinerary records which method produced it.
- **App.** The itinerary preview says when days were planned to keep travel short and fit opening hours. Otherwise the earlier notes apply.
- **Acceptance checks:**
  - Optimizer: each day kept to one area, opening hours ordering a day, an overfull trip keeping every stop and reporting the overrun, spare days left free at the end, days ordered to shorten overnight moves, unreachable pairs avoided, and repeatable plans for the same input.
  - Endpoint: a valid plan, and rejection of duplicate stops and travel times that do not cover every stop.
  - Express: the HGS assignment and order are used and timed by the scheduler; the request carries visit minutes, opening hours, the travel matrix, and the lunch length; an unavailable service and each kind of invalid answer fall back to the even split; unexpected errors are not hidden; trips saved earlier are not re-optimized.
  - App: the itinerary records whether it was optimized.
- This milestone covers planning chosen stops. Comparing HGS with an OR-Tools Guided Local Search baseline is a separate milestone. Follow-up (ROUTE-05): the comparison is done offline.
- Follow-up (2026-12-11): a visit is no longer shown after closing time just because the lunch break pushed an earlier visit later. If the optimized plan leaves a visit running late once lunch (12:30–13:30) is kept free, the server moves that visit to the day and position where it fits, preferring fewer late visits, then fewer minutes late, then less travel. Visits that cannot fit anywhere, for example a visit longer than the attraction's opening hours, stay in the plan marked as possibly running late. Acceptance: the demo trip (a museum closing at 17:00, planned for 17:34) is re-planned with no late visit; a plan with no late visits keeps the optimizer's order; an unfixable late visit is kept and marked.

## ROUTE-05 HGS against an OR-Tools Guided Local Search baseline

- **What it is.** An offline benchmark that shows how the ROUTE-04 Hybrid Genetic Search planner compares with an established baseline: OR-Tools routing with Guided Local Search (GLS) on the same multi-day model. The app and Express do not change: itineraries are still planned with HGS, with the even split as the fallback.
- **Baseline.** GLS plans the same trips with the same rules as HGS: one route per trip day, 08:30–18:30 with the lunch hour kept free, visit minutes, opening hours, every chosen attraction kept, unused days free at the end, and days ordered to shorten overnight moves. It improves a cheapest-arc first plan until a time limit.
- **Instances.** Regional trips from the attraction catalog with OSRM car travel times (ROUTE-03): 10, 25, 50 and 100 stops, 5 trips each, drawn with a fixed seed from a random attraction's nearest attractions. Each trip is run with comfortable days (about 70% full) and with half as many days (overfull).
- **Methods.** HGS as used in production; GLS with the same time HGS took; GLS with five times that time; and a nearest-neighbour order split evenly over the days, as a reference for the fallback.
- **Measures.** Every plan is timed by one shared evaluator: travel minutes within days, overrun minutes (starts after the latest start that still fits opening hours, and days that run past their limit), late visits, overnight moves, and solve time. HGS is compared with each GLS budget per trip on travel, overrun and late visits separately, as wins, ties and losses.
- **Usage.** `npm run route:evaluate` (options: `--instances`, `--sizes`, `--gls-factor`) prints the tables and writes `intelligence/artifacts/route_eval.json`.
- **Acceptance checks:**
  - GLS planner: each day kept to one area, opening hours ordering a day, an overfull trip keeping every stop and reporting an overrun, and spare days left free.
  - Evaluator: waiting for an opening, lateness carried on to later visits, and a long day counted once.
  - Benchmark: runs end to end on a small matrix, covers every method and scenario, and checks that each plan visits every stop exactly once.
- **Results (2026-12-09).** See the technical decisions. With comfortable days, HGS travels as little as or less than GLS on every trip size, and at 100 stops GLS needs about five times the time to come close. With overfull days, HGS travels less but leaves more overrun minutes than GLS, because the two solvers measure lateness differently.

## ADAPT-02 Repair against a static plan and full replanning

- **What it is.** An offline evaluation of the ADAPT-01 repair under controlled disruptions. It shows what the minimum-perturbation repair gains over keeping the plan unchanged, and what it costs compared with replanning the remaining days from scratch. The app, Express and the repair the traveller sees do not change.
- **Trips.** Regional trips from the attraction catalog with OSRM car travel times (ROUTE-03): 9, 12 and 15 stops, 8 trips each, drawn with a fixed seed. Each trip has two interests, the nearest matching attractions, at least three days, and a plan from ROUTE-04 timed as in ADAPT-01. Only plans with no late visit are used. The trip is at the start of day 2.
- **Disruptions.** Each trip gets four scenarios, built as Express builds a repair request:
  - rain on the remaining day with the most outdoor visits;
  - the closure of one remaining visit for the whole trip;
  - running 90 minutes behind on day 2;
  - rain plus a closure on another day.
  Replacement candidates and the remaining budget follow ADAPT-01. A trip without outdoor visits after day 1 has no rain or compound scenario.
- **Methods.** The static plan, unchanged. Full replanning: the same CP-SAT constraints with no cost for moving or retiming visits and no start from the current plan. Minimum perturbation: the production repair.
- **Measures.** One shared evaluator runs every plan: unsuitable visits (closed, or outdoors on the rainy day), late visits, fully feasible plans, the relevance of the suitable on-time visits relative to the original plan, unaffected visits changed or moved to another day, dropped visits, replacements, travel minutes and solve time. Minimum perturbation and full replanning are also compared per case on unaffected visits changed.
- **Usage.** `npm run repair:evaluate` (options: `--instances`, `--sizes`, `--time-limit`, `--catalog`, `--matrix`, `--out`) prints the tables and writes `intelligence/artifacts/repair_eval.json`.
- **Acceptance checks:**
  - Timing: waiting for opening and keeping lunch free.
  - Evaluator: rain on an outdoor visit, a closed attraction, and lateness after a late start are each counted.
  - Candidates: only the trip's districts, nothing already in the trip, and fees for the group within the remaining budget.
  - Scenarios: rain forbids outdoor places on the rainy day; a delay affects only visits planned before now.
  - Comparison: the static plan keeps rained-out visits; both repairs remove them; minimum perturbation changes no more unaffected visits than full replanning; the summary pairs the two repairs per case.
- **Results (2026-12-26).** See the technical decisions. Both repairs gave a fully feasible plan in all 90 cases; the static plan was feasible only in 18 of the 24 delay cases. Minimum perturbation changed fewer unaffected visits than full replanning in 86 cases and the same number in 4, with about the same relevance, but it needed more travel.

## ASSIST-01 Travel assistant with retrieval-augmented generation

- **What it is.** Travellers can ask questions about places in Sri Lanka and about their own trip, and can ask why a place was suggested. Answers are written by a language model that runs locally (Ollama). The model uses only facts the app retrieves from the ExploreLanka guide: the attraction catalog and the tourism knowledge graph (DATA-03), the traveller's trip, and the Open-Meteo forecast for the trip dates (CTX-01).
- **Chat.**
  - It opens from an **Ask** button on Home and Explore (about Sri Lanka in general) and from **Ask about this trip** on the itinerary preview (new or saved trips). With a trip, the assistant knows the days and their stops, the preferences, and the forecast when the trip has a start date within 16 days.
  - Questions have at most 500 characters. The last 6 messages are sent with each question, so follow-ups make sense.
  - A follow-up that refers back without naming a place ("Which of those is better for kids?", "Which one is closer to Colombo?") is answered about the places named in the last 4 messages. A district it names is treated as a reference point, and the district's attractions are retrieved as well.
  - Each answer lists its sources (attractions, "Your trip", "Weather forecast (Open-Meteo)"). The model must say when the guide does not answer a question. It never invents hours, prices, distances or weather.
  - Times, LKR amounts and place names in an answer that the guide does not contain are shown as "Not in the guide, check before you go: …". A place name is checked when it is capitalised and contains a place word such as Beach, Temple, Park, Estate or Falls. Names the traveller typed are not flagged when the answer repeats them. The model is also told to mention only places named in the facts.
  - Sampled placeholder values (DATA-02) are never given to the model.
  - Without the model, the assistant lists the best-matching guide entries with their location, hours and entry fee, labelled "Offline answer from the guide". Without the intelligence service, chat reports that the assistant is unavailable.
- **Explanations.**
  - Each recommendation card has **Why this?**, which opens a sheet with 2–3 sentences built from the recommendation's reasons (REC-04 interest match and similar places), the lesser-known flag (REC-05), and the context notes (CTX-01).
  - An AI-written explanation is labelled as such. If it adds a time or price that is not in the facts, or the model or service is unavailable, a sentence built from the reasons is shown instead.
  - Explanations are cached, so the same suggestion is explained once.
- **Limits.** Each client may make at most 20 assistant requests per minute. The assistant does not book anything or ask for personal details. Answers are in English. The screen notes that answers are AI-generated and should be checked.
- **Acceptance checks:**
  - Retrieval: names (including a rare word such as "Tooth"), districts, topics such as "leopards", and trip stops for trip questions. Sampled values are left out of fact sheets, and nearby places are included.
  - Follow-ups: a question such as "Which of those…?" retrieves the places named earlier first; a question naming a place, or with no history, is not a follow-up; a named district still adds its attractions.
  - Place names: a name missing from the facts is flagged ("Kumana Bird Sanctuary", "Gregory Lake Tea Estate"); names in the facts, sentence openers ("Visit Galle Fort") and names the traveller typed are not.
  - Chat: citations kept or removed, unverified values flagged, history and facts sent to the model, trip days and weather included, the offline retrieval answer, and input validation.
  - Explanations: model text, caching, rejection of added values, and the template when the model or service is unavailable.
  - Express: input validation, the trip's known stops and forecast sent to the service, an unavailable service reported as 503, unexpected errors not hidden, the explanation fallback, and the rate limit.
  - App: requests with recent history and the trip, source and warning display, the offline and error labels, and the explanation sheet.

## ASSIST-02 Travel assistant evaluation: retrieval recall and faithfulness

- **What it is.** An offline evaluation of the ASSIST-01 assistant for the evaluation chapter. It measures how often retrieval finds the right attractions, and how often the model's answers stay within the retrieved facts. The app and Express do not change.
- **Test questions.**
  - **Catalog-derived** (no hand labels; every expected attraction is a catalog field), 20 per template, drawn with a fixed seed:
    - named attraction;
    - district and interest (pairs with at least 2 attractions);
    - interest only (8, one per interest);
    - follow-up after an exchange naming two attractions;
    - 2-day trips of 3–4 stops.
  - **Hand-written** (`backend/data/evaluation/assistant_paraphrases.csv`): 18 paraphrases and nicknames ("Lion Rock", "World's End"), 4 follow-ups, and 6 unanswerable questions (hotels, visas, trains, fares, exchange rates, phone numbers). These are drafts, and the `status` column records the user's review.
- **Retrieval measures.**
  - At k = 6, the production limit: hit@k, recall@k (found ÷ min(expected, k)), precision@k and MRR, with 95% bootstrap intervals for production retrieval.
  - Compared variants: SBERT only, keywords only, hybrid, production, and production without the conversation history.
- **Faithfulness measures.** The local model answers every hand-written question and 40 catalog questions through the production chat path. Each answer is checked automatically:
  - valid citations and answers with at least one citation;
  - times, prices and place names not in the facts (ASSIST-01 check);
  - a district or province that contradicts the attraction's fact sheet;
  - whether an expected attraction is mentioned;
  - abstention on unanswerable questions, and false abstention on answerable ones.
- **Human rating.**
  - The answers, their fact sheets and the automatic flags are written to `backend/data/evaluation/assistant_faithfulness_sheet.csv`. One or two raters mark each answer Supported, Partly or Unsupported. A sheet with ratings is never overwritten.
  - `--score-sheet` reports the rating shares, the agreement and Cohen's kappa between raters, and the precision and recall of the automatic flag against the human judgement (problem = any rater not Supported).
- **Usage.**
  - `npm run assistant:evaluate` (options: `--per-type`, `--answers`, `--seed`, `--no-llm`) writes `intelligence/artifacts/assistant_eval.json` and the sheet. It needs Ollama for the faithfulness part; `--no-llm` runs retrieval only.
  - After rating: `npm run assistant:evaluate -- --score-sheet data/evaluation/assistant_faithfulness_sheet.csv`.
- **Acceptance checks:**
  - Metrics: hit, recall capped by k, precision, reciprocal rank.
  - Catalog questions take their expected attractions from catalog fields.
  - Follow-up retrieval uses the history.
  - Location check: ignores district words inside attraction names, ignores corrections ("not in Puttalam"), and flags a wrong district or province.
  - Abstention phrases are recognised.
  - Sheet scoring: rates, agreement and flag precision/recall.
  - A rated sheet is never overwritten.
- **Retrieval changes it led to** (ASSIST-01, see the technical decisions):
  - A district question with a topic ("temples in Ratnapura") ranks that district's attractions by similarity to the topic, up to 6. Without a topic ("What is in Kandy?"), the district's 3 best-rated attractions are still used.
  - A district name alone, or an interest word such as "historical", "cultural" or "nature", no longer names an attraction ("Kandy" is not "Kandy Lake"). A fully written name still does.
- **Results (2026-12-10, after those changes, `llama3.2:3b`).** See the technical decisions.
  - On catalog questions, production retrieval reaches recall@6 0.934 (95% CI 0.898–0.968) and MRR 0.967, against 0.455 and 0.502 for hybrid similarity alone.
  - Of 68 answers, 1 (1.5%) was auto-flagged, and 5 of 6 unanswerable questions were declined.
  - Human ratings are pending.

