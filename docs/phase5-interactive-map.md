# Phase 5: Interactive Map System

Phase 5 adds an interactive, responsive India map to PathAble AI. The map
reads real obstruction reports from PostgreSQL/PostGIS. It supports GPS
location, filters, nearby discovery, map-based reporting and location search.

Phase 5 reuses Phase 1–4 data, models, APIs and pages. It does not add dummy
reports, fake coordinates or mock obstruction data. It does not change report
verification, image uploads or AI detection.

## Map and tile provider

The map uses React Leaflet (`react-leaflet` 5), Leaflet 1.9 and OpenStreetMap
geographic data. The default view covers India at zoom 5 (centre 22.9734 N,
78.6569 E). Users can zoom, pan, reset the view and recenter on their position.

Tile settings come from frontend environment variables:

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `VITE_MAP_TILE_URL` | `https://tile.openstreetmap.org/{z}/{x}/{y}.png` | Tile URL template |
| `VITE_MAP_TILE_ATTRIBUTION` | `&copy; OpenStreetMap contributors` | Attribution on the map |
| `VITE_MAP_TILE_MAX_ZOOM` | `19` | Maximum tile zoom |

### Provider requirements

- **Development only:** the default public OpenStreetMap tile server is for
  local development and low-volume testing. Do not use it as an unrestricted
  production tile service. The OpenStreetMap Foundation tile usage policy
  forbids heavy or commercial use without permission.
- **Production:** set `VITE_MAP_TILE_URL`, `VITE_MAP_TILE_ATTRIBUTION` and
  `VITE_MAP_TILE_MAX_ZOOM` to a provider whose terms allow your traffic.
  Examples are MapTiler, Mapbox, Stadia Maps, or a self-hosted tile server
  (for example TileServer GL or a vector tile stack). Mapbox and MapTiler need
  an API key in the URL or tile configuration. Put keys in `.env` and do not
  commit them.
- Check the provider terms for: allowed request volume, caching rules,
  attribution text, HTTPS, required API key or token, maximum zoom and
  rate limits.
- Keep the attribution visible exactly as the provider and OpenStreetMap
  require.
- The frontend only reads tile settings from `VITE_MAP_*`. Changing provider
  needs no code change and no API change.

## Backend APIs

All map and geocoding endpoints require a valid session cookie. They return
HTTP 401 without authentication. Coordinates use SRID 4326.

### `GET /api/v1/map/obstructions`

Returns compact obstruction records inside a bounding box for map markers.

Query parameters:

| Name | Required | Rules |
| ---- | -------- | ----- |
| `min_lon`, `min_lat`, `max_lon`, `max_lat` | Yes | All four together; `min_lon < max_lon`, `min_lat < max_lat`; lat -90 to 90, lon -180 to 180 |
| `category_id` | No | UUID of an obstruction category |
| `severity` | No | `low`, `medium`, `high`, `critical` |
| `status` | No | `pending`, `verified`, `rejected`, `expired` |
| `active_only` | No | Default `true`; excludes rejected and expired reports |
| `page` | No | Default 1 |
| `page_size` | No | Default 100, maximum 200 |

The query uses `ST_Intersects(location, ST_MakeEnvelope(..., 4326))`. The GiST
index `ix_obstruction_reports_location` from Phase 1 supports the filter. The
response has `items`, `page`, `page_size`, `total` and `pages`. Each item has
`id`, `category`, a short `description`, `latitude`, `longitude`, `severity`,
`verification_status`, `is_active`, `has_image`, `created_at` and `expires_at`.
Full description, images and AI results are loaded from
`GET /api/v1/reports/{id}` when a popup opens.

### `GET /api/v1/map/nearby`

Returns obstructions near a point, nearest first, with `distance_m`.

Query parameters:

| Name | Required | Rules |
| ---- | -------- | ----- |
| `lat`, `lon` | Yes | Finite; lat -90 to 90, lon -180 to 180 |
| `radius_m` | No | Default `MAP_DEFAULT_RADIUS_M` (1000); maximum `MAP_MAX_RADIUS_M` (5000) |
| `category_id`, `severity`, `status`, `active_only` | No | Same as the bounding-box endpoint |
| `page` | No | Default 1 |
| `page_size` | No | Default 20, maximum 100 |

The query computes a degree envelope, filters with `ST_Intersects` against
`ST_MakeEnvelope` (GiST index), then applies
`ST_DWithin(location::geography, point::geography, radius_m)` for the exact
metre radius. Ordering uses `ST_Distance(...geography...)`, then newest first.
The response includes `radius_m`, `latitude`, `longitude` and the paginated
list. The browser never downloads the whole database to filter reports.

### `GET /api/v1/geocoding/search`

Searches places in India through the configured provider.

| Name | Required | Rules |
| ---- | -------- | ----- |
| `q` | Yes | 2 to 200 characters after trimming and whitespace collapse |
| `limit` | No | 1 to `GEOCODING_MAX_LIMIT` (default 10); default 5 |

Errors: 401 (no session), 422 (bad input or limit), 502 (provider unavailable
or timeout), 503 (search disabled or provider rate limit).

## Location search and Nominatim policy

The browser calls the PathAble AI backend, not Nominatim directly. The backend
is a small proxy with these safeguards:

- **Configurable provider:** `GEOCODING_PROVIDER=nominatim`,
  `GEOCODING_BASE_URL` (default `https://nominatim.openstreetmap.org`). A new
  provider can replace `_nominatim_search` in `app/services/geocoding.py`
  without changes to the API or frontend.
- **Identifiable User-Agent:** `GEOCODING_USER_AGENT` is sent on every request.
  Set a real project contact and URL before production use. The default
  contains an example contact.
- **Throttling:** at least `GEOCODING_MIN_INTERVAL_SECONDS` (default 1.1 s)
  between upstream requests from one API process. Requests wait in line behind
  an asyncio lock.
- **Caching:** successful results, including empty results, are cached in
  memory for `GEOCODING_CACHE_TTL_SECONDS` (default 24 hours), with at most 256
  entries per process.
- **Search-only use:** the UI searches only when the user submits the search
  form. It does not send requests for every keystroke (no autocomplete).
- **India scope:** requests send `countrycodes=in`, `format=jsonv2` and
  `accept-language=en`. Results are parsed and validated; invalid coordinates
  are dropped and the list is capped by the limit.
- **Limits:** the cache and throttle are per API process. When running multiple
  API workers, use a shared cache and throttle store (for example Redis) or
  keep location search on one worker.

Do not use the public Nominatim service for heavy production traffic without
following its usage policy or arranging a commercial/self-hosted provider.

## Current GPS location

- The browser Geolocation API is called only after the user clicks **Locate
  me**. The browser then requests permission.
- On success the map shows the user's marker and accuracy circle, moves to the
  position, and displays coordinates and accuracy. **Recenter** moves back to
  the saved position.
- Denied permission (code 1), unavailable position (code 2), timeout (code 3)
  and missing browser support each show a clear message. No fake or default
  location is ever substituted. The location section and nearby button stay
  hidden until a real position is available.

## Obstruction markers and popups

Each marker shows a report from the database. Marker colour shows severity:
low (blue), medium (amber), high (orange), critical (red). The marker mark shows
status: pending (dot), verified (check with a dark ring), rejected (x, grey,
dashed border) and expired (dash, grey, dashed border).

The map requests active reports only by default. Rejected and expired reports
are excluded by the API. They appear only when the user selects them explicitly
in the verification-status filter, which turns off active-only mode. They are
styled as inactive and are never counted as active obstructions.

Clicking a marker opens a popup with:

- obstruction category, severity and verification status;
- description and report date, with coordinates;
- the first report image when one exists;
- an AI detection summary when an analysis exists, including the note that AI
  results are hints, not proof and do not confirm an obstruction;
- a **View full report** link to the existing report details page.

The popup loads the full report with the existing Phase 3 endpoint. AI output
is displayed as stored by Phase 4 and is never treated as a confirmation.

## Map filters

The filter panel offers:

- all categories or one active category from the database, ordered as Potholes,
  Damaged footpaths, Uneven surfaces, Parked vehicles, Construction barriers,
  Blocked pedestrian pathways, Missing/inaccessible ramps, Other obstacles
  (extra active categories are appended);
- severity: low, medium, high, critical;
- verification status: pending, verified, rejected, expired;
- **Active reports only** checkbox (default on);
- **Clear filters** button.

Filters are sent to the API. The backend filters rows in SQL; the browser does
not filter a full database download.

## Nearby obstruction discovery

- The **Nearby reports** panel has a configurable radius selector: 250 m,
  500 m, 1 km, 2 km and 5 km.
- **Find nearby reports** needs a real GPS position. It calls the nearby API,
  moves the map to the user and shows results sorted nearest first with
  distance (`m` or `km`).
- Results are paginated (10 per page) with Previous/Next controls.
- Clicking a nearby result moves the map to that report and opens its popup.
- **Back to map area** returns to bounding-box loading for the visible map.

## Map-based reporting

- Clicking the map selects a point and shows a pin plus a **Selected location**
  panel with editable latitude and longitude fields.
- The pin can be dragged, the map can be clicked again, or the coordinates can
  be typed, so the user can confirm or adjust the location.
- **Report obstruction here** validates the coordinates and navigates to the
  existing Phase 3 page `/reports/new?lat=...&lon=...`. The form pre-fills the
  coordinates, keeps them editable, and keeps the existing category, severity,
  description and image upload fields.
- The toolbar **Report obstruction** button uses the selected point, or the
  map centre when no point is selected.
- No separate report creation system is added.

## Frontend

Page: `/map` (sidebar **Accessibility map**). Components live in
`frontend/src/features/map/`:

| File | Purpose |
| ---- | ------- |
| `MapPage.tsx` | Page state, queries, filters, GPS, nearby, selected point, toolbar, legend and count |
| `MapView.tsx` | Leaflet map, tile layer, bounds/click events, commands, markers, user and selected pins |
| `ObstructionMarker.tsx` | Marker with status/severity icon and popup with details, image and AI summary |
| `SearchBar.tsx` | Location search form, suggestions, empty and error messages |
| `FiltersPanel.tsx` | Category, severity, status, active-only and clear filters |
| `NearbyPanel.tsx` | Radius selector, nearby list, distances and pagination |
| `api.ts`, `types.ts`, `config.ts`, `markers.ts` | API calls, types, tile/category config and marker icons |

Loading, empty and error states are shown for map results. The layout is a
single column on small screens (map first, controls below) and a 360 px panel
plus map on large screens.

## Environment variables

| Variable | Default | Notes |
| -------- | ------- | ----- |
| `MAP_DEFAULT_RADIUS_M` | `1000` | Default nearby radius, 100 to 50000 |
| `MAP_MAX_RADIUS_M` | `5000` | Maximum nearby radius, 100 to 50000 |
| `GEOCODING_ENABLED` | `true` | Set `false` to disable location search |
| `GEOCODING_PROVIDER` | `nominatim` | Provider key |
| `GEOCODING_BASE_URL` | `https://nominatim.openstreetmap.org` | Provider base URL |
| `GEOCODING_USER_AGENT` | `PathAbleAI/0.1 (contact: pathable@example.com)` | Must identify the app and a real contact in production |
| `GEOCODING_TIMEOUT_SECONDS` | `5` | Upstream timeout |
| `GEOCODING_MIN_INTERVAL_SECONDS` | `1.1` | Minimum gap between upstream requests |
| `GEOCODING_CACHE_TTL_SECONDS` | `86400` | Cache lifetime in seconds; 0 disables caching |
| `GEOCODING_DEFAULT_LIMIT` | `5` | Default result limit |
| `GEOCODING_MAX_LIMIT` | `10` | Maximum accepted limit |
| `GEOCODING_COUNTRY_CODES` | `in` | Provider country filter |
| `VITE_MAP_TILE_URL` | OSM tile URL | Set a policy-compliant provider for production |
| `VITE_MAP_TILE_ATTRIBUTION` | `&copy; OpenStreetMap contributors` | Attribution |
| `VITE_MAP_TILE_MAX_ZOOM` | `19` | Maximum tile zoom |

## Verification (this environment)

- Backend: `pytest -q tests/test_map.py` passed 7 tests against the real
  PostgreSQL/PostGIS database. Details: bounding-box queries and filters,
  nearby distance and ordering, pagination, limits, invalid input and 401.
  The full backend suite passed 109 tests after the final change.
  `EXPLAIN` for the bounding-box query showed an Index Scan using
  `ix_obstruction_reports_location`.
  Frontend: `npm test` passed 65 tests in 10 files; `npm run build` passed.
- Geocoding checks use a controlled test double for the upstream provider and
  a fake HTTP client. They verify parsing, India filter, User-Agent, caching,
  throttling, empty results and 502/503 errors. No live Nominatim call is made
  by the automated tests.
- Live API container checks with a temporary account passed: report creation,
  image upload, real YOLO analysis, bounding-box list, filters, pagination,
  nearby ordering and distances, radius and coordinate validation, 401 without
  a session, and report detail with AI summary. The demo rows and files were
  removed afterwards.
- Live browser check on the `/map` page (mobile viewport): the map, tiles,
  attribution, 4 markers and obstruction count loaded; the marker popup showed
  category, severity, status, description, date, location, image URL, AI
  detection summary (`bus`, 94%) and the full report link; clicking the map
  selected a point and **Report obstruction here** opened
  `/reports/new?lat=...&lon=...` with the coordinates filled in and the
  existing category and image fields present. A popup auto-pan loop found on
  the small viewport was fixed by disabling popup auto-pan and clearing the
  active popup when its report leaves the visible results.
- In this environment the public Nominatim host answered HTTP 403 to direct
  requests, so the live proxy returned its mapped error instead of results.
  The frontend shows that error message. Provider parsing, caching, throttling
  and error mapping are covered by tests with a local test double.

## Limits

- The map shows up to 200 active markers in the visible area. Higher totals
  are reported in the count, and the API supports further pages.
- The in-memory geocoding cache and throttle are per API process.
- Basemap tiles are loaded from the configured provider. Without network
  access to the provider, the map shows a plain background but reports and
  controls still work.
- No marker clustering is included. Dense areas are limited by the page size.
- Routing, crowdsourced voting and verification workflows are later phases.
