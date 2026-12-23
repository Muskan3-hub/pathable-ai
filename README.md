# PathAble AI

PathAble AI is an accessible mobility platform. It maps pedestrian accessibility and
helps cities find obstructions on walking routes.

This repository is at **Phase 9: Real-Time Obstruction Intelligence & Notification System**.
It contains the project foundation, the database with PostGIS, health and readiness
endpoints, secure user accounts, the obstruction reporting API with real image
uploads, the responsive web app, a YOLO-based obstruction detection pipeline
with box visualization, an interactive India map with live database reports,
GPS location, filters, nearby discovery, map-based reporting and location search,
and community verification, voting, status engine, PostGIS duplicate detection,
credibility scoring, lifecycle expiry/reverification and moderation foundations.
Routing is not part of this phase.

## Stack

| Layer    | Technology |
| -------- | ---------- |
| Frontend | React, Vite, TypeScript, Tailwind CSS v4, React Router, TanStack Query, React Leaflet, Axios |
| Backend  | Python 3.11+, FastAPI, SQLAlchemy 2 (async), GeoAlchemy2, httpx, Pydantic Settings, Alembic |
| Database | PostgreSQL 16 with PostGIS 3.5 (Docker image `postgis/postgis:16-3.5`) |
| AI       | Ultralytics YOLO11n, PyTorch (CPU), OpenCV, Pillow |
| Tooling  | Docker Compose, pytest, Vitest with Testing Library |

## Repository layout

```
.
├── backend/               FastAPI service
│   ├── alembic/           Database migrations (0001 enables PostGIS)
│   ├── app/
│   │   ├── api/           Routers (/health, /ready, /api/v1)
│   │   ├── core/          Settings
│   │   ├── db/            Declarative base and async engine
│   │   ├── geo/           Spatial helpers (placeholder)
│   │   ├── models/        SQLAlchemy models
│   │   ├── schemas/       Pydantic models
│   │   ├── services/      Business logic (users, reports, detection, readiness)
│   │   └── workers/       Background jobs (placeholder)
│   └── tests/             API tests (run against the real database)
├── frontend/              React + Vite app
│   └── src/
│       ├── app/           App routes and layout (header, sidebar)
│       ├── components/    Shared UI
│       ├── features/      Feature modules (auth, dashboard, map, profile, reports)
│       ├── lib/           API client
│       └── styles/        Tailwind entry
├── ml/                    Model weights, training pipeline and dataset notes
│   ├── models/            yolo11n.pt (not committed; see models/README.md)
│   ├── training/          Fine-tuning script and example dataset file
│   ├── data/              Dataset layout and license rules
│   └── inference/         Pointer to the backend detection pipeline
├── data-pipeline/         Data ingestion and ETL (placeholder)
├── docs/                  Project documentation (phase4-ai-detection.md, phase5-interactive-map.md, phase6-verification-trust.md)
├── docker-compose.yml     Database and API containers
├── .env.example           Environment template
└── README.md
```

`docker-compose.yml` is at the repository root so `docker compose` loads the root
`.env` file automatically.

## Database

PostgreSQL 16 with PostGIS 3.5 stores all application data. Alembic manages the
schema. Revision `0001_enable_postgis` enables PostGIS. Revision
`0002_phase1_foundation` creates the Phase 1 tables. Revision
`0003_case_insensitive_email` makes email uniqueness case-insensitive.
Phase 3 needs no schema migration: the Phase 1 report tables already have all
required columns. The standard obstruction categories are added by the seed
command (`python -m app.seed`). Revision `0004_phase4_ai_detection` adds the
AI detection result tables `report_image_analyses` and `image_detections`.
Phase 5 needs no schema migration: the Phase 1 GiST index
`ix_obstruction_reports_location` serves the map bounding-box and nearby queries.
Revision `0005_phase6_verification_trust` adds user roles, moderation flag and
audit tables, verification actions/location/history (`superseded_at`), the
partial unique active-verification index and `report_votes.updated_at`.

### Entities

| Table | Model | Purpose |
| ----- | ----- | ------- |
| `users` | `User` | Registered people. `email` is unique. `password_hash` stores only a hash. `role` is `user`, `moderator` or `admin` (default `user`). |
| `obstruction_categories` | `ObstructionCategory` | Types of obstruction. `name` is unique. |
| `obstruction_reports` | `ObstructionReport` | An obstruction at a place. It has a PostGIS `POINT` (SRID 4326), latitude, longitude, severity, verification status, expiry time and moderation flag fields. |
| `report_images` | `ReportImage` | Path to an image file. The image bytes are not stored in the database. |
| `report_verifications` | `ReportVerification` | A verifier's decision (`confirmed`, `removed`, `incorrect`, legacy `rejected`), optional comment, optional verifier location, `created_at` and `superseded_at`. Old rows are kept as history. |
| `report_votes` | `ReportVote` | A user's vote (`confirm` or `dispute`, exposed as upvote/downvote by the API), created and updated timestamps. |
| `report_moderation_actions` | `ReportModerationAction` | Append-only audit trail for moderator flags, notes and resolutions. |
| `report_image_analyses` | `ReportImageAnalysis` | One completed AI inference run for one image, with model metadata, threshold, image size, run time and detection count. One row per image. |
| `image_detections` | `ImageDetection` | One model box: raw label, obstruction class, confidence and normalized box coordinates. |

All primary keys are UUIDs. All timestamps use `timestamp with time zone` and
are stored in UTC.

### Relationships

- A `User` writes many `ObstructionReport` rows (`reporter_id`), casts many
  `ReportVote` rows (`user_id`) and makes many `ReportVerification` rows
  (`verifier_id`).
- An `ObstructionCategory` groups many `ObstructionReport` rows (`category_id`).
- An `ObstructionReport` belongs to one `User` (the reporter) and one
  `ObstructionCategory`. It has many `ReportImage`, `ReportVerification` and
  `ReportVote` rows.
- Child rows (`report_images`, `report_verifications`, `report_votes`) are
  deleted with their report (`ON DELETE CASCADE`).
- A `ReportImage` has at most one `ReportImageAnalysis`. An analysis has many
  `ImageDetection` rows. Both are deleted with the image.
- Model weights and image files are not stored in the database.
- A user who wrote a report cannot be deleted (`ON DELETE RESTRICT`).
- A category that has reports cannot be deleted (`ON DELETE RESTRICT`).

### Constraints and indexes

- `users.email` and `obstruction_categories.name` are unique.
- `obstruction_reports.severity` accepts `low`, `medium`, `high`, `critical`.
- `obstruction_reports.verification_status` accepts `pending`, `verified`,
  `rejected`, `expired`. The default is `pending`.
- `users.role` accepts `user`, `moderator`, `admin`.
- `report_verifications.verification_result` accepts `confirmed`, `removed`,
  `incorrect` and legacy `rejected`. Comments are at most 1000 characters.
- Verifier location must provide both coordinates and valid ranges.
- `report_votes.vote_type` accepts `confirm`, `dispute`.
- One vote per user per report: unique constraint on
  `report_votes (report_id, user_id)`.
- One active verification per verifier per report: partial unique index
  `uq_report_verifications_active (report_id, verifier_id) WHERE superseded_at IS NULL`.
  Superseded rows remain in history and do not block a fresh verification.
- Moderation audit actions accept `flagged`, `note`, `resolved`.
- Latitude must be between -90 and 90. Longitude must be between -180 and 180.
- A GiST index (`ix_obstruction_reports_location`) covers the `location` column
  for spatial queries such as `ST_DWithin`. This supports future accessibility
  scoring and route planning.
- B-tree indexes cover the report foreign keys, status, creation time and
  expiry time.

### Migrations

Run Alembic from `backend/`:

```bash
.venv/Scripts/python -m alembic upgrade head      # Apply all migrations
.venv/Scripts/python -m alembic current           # Show the current revision
.venv/Scripts/python -m alembic downgrade -1      # Revert the last migration
.venv/Scripts/python -m alembic check             # Compare models with the database
.venv/Scripts/python -m alembic revision --autogenerate -m "message"  # New migration
```

The API container runs `alembic upgrade head` at start. After a new migration,
run `docker compose up -d --build api` to apply it.

The container also installs the PostGIS `tiger` and `topology` schemas. Alembic
ignores these tables (see `include_object` in `backend/alembic/env.py`).

### Database setup

1. Create `.env` from `.env.example` and set `POSTGRES_PASSWORD`.
2. Start the database:

   ```bash
   docker compose up -d db
   ```

3. Apply the migrations. Use the API container or run Alembic locally:

   ```bash
   docker compose up -d --build api
   # or, from backend/: .venv/Scripts/python -m alembic upgrade head
   ```

4. Confirm that the database and PostGIS respond:

   ```bash
   curl http://127.0.0.1:8000/ready
   ```

## Authentication

Phase 2 adds secure user accounts. Passwords are hashed with Argon2id
(`argon2-cffi`). Plain passwords and password hashes are never returned by the API.

### Endpoints

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| POST | `/api/v1/auth/register` | Public | Create an account. Returns HTTP 201 and signs the user in. |
| POST | `/api/v1/auth/login` | Public | Log in. Returns HTTP 200 and sets the session cookies. |
| POST | `/api/v1/auth/logout` | Cookie + CSRF | Clear the session cookies. Returns HTTP 204. |
| GET | `/api/v1/auth/me` | Cookie | Return the current user. |
| PATCH | `/api/v1/users/me` | Cookie + CSRF | Update `full_name` and/or `email`. |
| DELETE | `/api/v1/users/me` | Cookie + CSRF | Delete the account. Requires the current password. Returns HTTP 204. |

Common errors: `401` when the session is missing, invalid or expired, or when the
login credentials are wrong; `403` when the CSRF or `Origin` check fails; `409`
when an email is already registered; `422` for invalid input; `429` when a rate
limit is hit.

### Tokens and cookies

- The API signs a short-lived JWT access token (HS256, 60 minutes by default) and
  sends it in an **HttpOnly** cookie (`pathable_access_token`). The cookie uses
  `SameSite=Lax` and `Path=/`. Set `COOKIE_SECURE=true` in production (HTTPS).
- The frontend never reads or stores the token. JavaScript cannot access the
  HttpOnly cookie. Axios sends cookies with `withCredentials: true`.
- `VITE_API_BASE_URL` must use the same host name as the frontend
  (`http://127.0.0.1:5173` and `http://127.0.0.1:8000` in development) so the
  browser treats both as the same site and sends the cookie.
- The session survives page refresh because the app calls `GET /api/v1/auth/me`
  on load.
- **Logout:** the API clears both cookies. The JWT stays valid until it expires
  (stateless design). Without the HttpOnly cookie a stolen token cannot be
  replayed, and the short lifetime limits the risk. A server-side token blocklist
  is not part of Phase 2.

### CSRF protection

- The API sets a second, readable cookie (`pathable_csrf_token`) next to the
  session cookie (double-submit pattern).
- The frontend reads this cookie and sends the same value in the `X-CSRF-Token`
  header for every non-GET request.
- The API rejects state-changing requests when the header is missing or does not
  match the cookie.
- The API also rejects non-GET requests whose `Origin` header is not listed in
  `CORS_ORIGINS`.

### Account deletion strategy

`DELETE /api/v1/users/me` uses **anonymization + deactivation**, not a hard row
delete:

- The request must include the current password (accidental-deletion guard) and
  the CSRF token.
- The account is set to `is_active = false`, so it cannot log in again.
- Personal data is replaced: the full name becomes `Deleted user`, the email
  becomes `deleted-<id>@deleted.example.com`, and the password hash is replaced
  with a hash of random data.
- The user's votes are deleted.
- Reports and verifications stay in place and keep their foreign keys, so there
  are no orphan rows and map history is not lost. The related foreign keys use
  `ON DELETE RESTRICT`.

### Rate limits and email privacy

- Login: 10 requests per 60 seconds per client IP. Register: 5 per 60 seconds.
  Above the limit the API returns HTTP 429 with `Retry-After`.
- Counters live in API memory, so each API process has its own limits. Use a
  shared store (for example Redis) when the API runs with several workers.
- Login returns the same message (`Invalid email or password.`) for an unknown
  email, a wrong password and an inactive account. A dummy password check keeps
  the response time similar for unknown emails.
- Duplicate registration returns HTTP 409. This tells a caller that the email is
  registered. This is a normal trade-off for registration forms.
- Emails are stored in lowercase, and a unique index on `lower(email)`
  (`uq_users_email_lower`, migration `0003_case_insensitive_email`) blocks
  duplicates in any letter case.

## Obstruction reporting

Phase 3 adds a complete reporting flow for authenticated users.

### Categories

Eight standard categories are seeded into `obstruction_categories`
(`app/services/categories.py`):

1. Potholes
2. Damaged Footpaths
3. Uneven Walking Surfaces
4. Parked Vehicles Blocking Footpaths
5. Construction Barriers
6. Blocked Pedestrian Pathways
7. Missing or Inaccessible Wheelchair Ramps
8. Other Pedestrian Obstructions

Seed them with:

```bash
cd backend
.venv/Scripts/python -m app.seed
```

The API container runs the seed command at start, after `alembic upgrade head`.
The seed uses `INSERT ... ON CONFLICT (name) DO NOTHING`, so it is safe to run
many times. Existing categories are not duplicated.

### Endpoints

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| GET | `/api/v1/categories` | Cookie | List active categories. |
| POST | `/api/v1/reports` | Cookie + CSRF | Create a report. New reports are `pending` and expire after `REPORT_DEFAULT_EXPIRY_DAYS` days. |
| GET | `/api/v1/reports` | Cookie | Paginated active reports. Filters: `category_id`, `severity`, `status`, and bounding box (`min_lon`, `min_lat`, `max_lon`, `max_lat`). `active_only=false` includes expired and rejected reports. |
| GET | `/api/v1/reports/mine` | Cookie | The current user's reports (all statuses). Supports `page`, `page_size` and `status`. |
| GET | `/api/v1/reports/{id}` | Cookie | Full report details. Rejected or expired reports are visible only to the owner. |
| PATCH | `/api/v1/reports/{id}` | Owner + CSRF | Update `category_id`, `description`, `severity`, `latitude` or `longitude`. Other fields (including `verification_status`) are rejected. |
| DELETE | `/api/v1/reports/{id}` | Owner + CSRF | Delete a report, its child rows and its image files. |
| POST | `/api/v1/reports/{id}/images` | Owner + CSRF | Upload one or more images in form field `files`. |
| GET | `/api/v1/reports/{id}/images/{image_id}` | Cookie | Fetch an image. Owners can always fetch their own images; other users only for active reports. |

### Verification status and expiry

- `verification_status` is `pending`, `verified`, `rejected` or `expired`.
- New reports are always `pending`. Users cannot set or change the status: the
  create and update schemas reject a `verification_status` field.
- A report whose `expires_at` is in the past is returned as `expired` with
  `is_active: false`. Expired reports are left out of the default list and out
  of other users' detail views.
- Phase 6 adds community evidence to the status engine: Verified after enough
  independent confirmations, Rejected after enough removal/incorrect reports,
  Pending for conflicting or insufficient evidence. Details are in
  [docs/phase6-verification-trust.md](docs/phase6-verification-trust.md).
- Expiry is computed from `expires_at` on each request, and a FastAPI lifespan
  background sweep persists overdue rows as `expired` every 60 seconds by
  default (`EXPIRY_SWEEP_INTERVAL_SECONDS`). No Redis is required.

### Location and PostGIS

- Creation stores `latitude`, `longitude` and a PostGIS `POINT` with SRID 4326
  (point order: longitude first, then latitude).
- Latitude must be -90 to 90; longitude must be -180 to 180.
- Bounding-box filters use `ST_Intersects` with `ST_MakeEnvelope`, which uses
  the GiST index on `location`.
- The frontend uses the browser Geolocation API. If permission is denied or the
  position is unavailable, the form shows an error and keeps the coordinate
  fields empty. The user can enter coordinates manually.

### Image storage

- Accepted types: JPEG, PNG and WebP. The API checks the declared MIME type and
  decodes the real image content with Pillow. Images are re-encoded without
  metadata.
- Limits: 5 MB per image and 6 images per report (configurable).
- Files are stored with random names under `UPLOAD_DIR/reports/<report_id>/`,
  outside any public or executable folder. The client filename is never used, so
  path traversal is not possible.
- `report_images.image_path` stores the relative key only. API responses return
  an image URL, not a filesystem path.
- Local disk storage (`LocalStorage`) implements the `StorageBackend` protocol in
  `app/services/storage.py`, ready for an S3-compatible backend later.
- Deleting a report removes its `report_images`, `report_verifications` and
  `report_votes` rows (cascade) and then deletes the files.
- In Docker the folder is bind-mounted from `./backend/uploads` to `/app/uploads`,
  so files survive a container restart.

## AI obstruction detection

Phase 4 adds YOLO-based object detection for uploaded report images. Full
notes, license details and limits are in
[docs/phase4-ai-detection.md](docs/phase4-ai-detection.md).

### Model and license

- Implementation: Ultralytics **YOLO11n** (`yolo11n.pt`), PyTorch (CPU),
  OpenCV and Pillow.
- Weights are loaded from `ml/models/yolo11n.pt`. Weight files are not
  committed. See `ml/models/README.md` for the download command and checksum
  (SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`).
- Source: <https://github.com/ultralytics/assets/releases/tag/v8.3.0>.
- License: Ultralytics code and weights are **AGPL-3.0** (or an Ultralytics
  Enterprise License). The whole application must meet AGPL-3.0 terms or hold
  an Enterprise License before production use.
- The weights are pretrained on COCO (80 classes). COCO has no pothole,
  damaged footpath, uneven surface, construction barrier, pathway blockage or
  wheelchair ramp class. The API marks those classes as `requires_training` or
  `not_supported` and never predicts them with these weights.

### Class support with the default weights

| Target class | Status | Model labels |
| ------------ | ------ | ------------ |
| Potholes | `requires_training` | none |
| Damaged Footpaths | `requires_training` | none |
| Uneven Walking Surfaces | `requires_training` | none |
| Construction Barriers | `requires_training` | none |
| Pedestrian Pathway Blockages | `requires_training` | none |
| Vehicles Blocking Footpaths | `supported` | car, bus, truck, motorcycle, bicycle |
| Other Detectable Obstacles | `supported` | bench, suitcase, backpack, handbag, skateboard, umbrella, fire hydrant, parking meter |
| Missing or Inaccessible Wheelchair Ramps | `not_supported` | none (not predictable from a photo) |

Model labels that do not map to a target class (for example `person`) are
ignored. A vehicle box only shows that a vehicle is present. A person must
confirm that it blocks the path.

### Adding a fine-tuned model

No training dataset is included. The training pipeline is in `ml/training/`
(`train.py`, `data.example.yaml`, `README.md`). Dataset layout, class names
and license rules are in `ml/data/README.md`. To use a fine-tuned model:

1. Copy the weights to `ml/models/<name>.pt` and set `YOLO_WEIGHTS_PATH` and
   `YOLO_MODEL_NAME`.
2. Write a JSON label map such as
   `{"pothole": "potholes", "damaged_footpath": "damaged_footpaths"}` and set
   `AI_CLASS_MAP_PATH`.
3. Restart the API. `GET /api/v1/ai/capabilities` shows the newly supported
   classes.

### Pipeline

1. Image validation and preprocessing (Pillow decode, EXIF orientation,
   OpenCV BGR array, longest side at most 1600 px).
2. YOLO11n inference (PyTorch, CPU; confidence threshold 0.35, IoU 0.45,
   image size 640).
3. Confidence filtering and box clamping.
4. Label mapping to a target obstruction class.
5. Storage of the real model output in `report_image_analyses` and
   `image_detections`.
6. Frontend overlay boxes and detection list on the report details page.

An analysis row is written only after a real inference run. If weights or
inference packages are missing, the analyze endpoint returns HTTP 503 and
stores nothing.

### Endpoints

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| POST | `/api/v1/reports/{report_id}/images/{image_id}/analyze` | Owner + CSRF | Analyze one stored image. Returns the stored analysis. Re-analysis replaces the old result. |
| GET | `/api/v1/ai/capabilities` | Cookie | Model info, license and class support status. |

Report responses now include `images[].analysis`. It is `null` when the image
has not been analyzed. Only the report owner can start analysis. Results are
visible to everyone who can see the report. Deleting a report also deletes
its analyses and boxes.

## Interactive map

Phase 5 adds an interactive India map at `/map`. Full details, provider policy
notes and verification steps are in
[docs/phase5-interactive-map.md](docs/phase5-interactive-map.md).

- The map uses React Leaflet, Leaflet and OpenStreetMap geographic data.
- The tile provider is configurable with `VITE_MAP_TILE_URL`, `VITE_MAP_TILE_ATTRIBUTION`
  and `VITE_MAP_TILE_MAX_ZOOM`. The default public OpenStreetMap tile URL is for
  local development only. Production deployments must use a commercial or
  self-hosted provider that permits their traffic and set the correct
  attribution. Do not use public OpenStreetMap tile servers as an unrestricted
  production tile service.
- Reports are loaded from PostgreSQL/PostGIS for the visible map area. Map
  movements and zooms refresh the visible reports.
- Browser geolocation is used only after the user clicks **Locate me** and the
  browser asks for permission. Denied permission, unavailable GPS and timeouts
  show clear errors. The app never invents a location.
- Markers show severity by colour and status by mark: pending (dot), verified
  (check), rejected (x) and expired (dash). Rejected and expired reports are
  never shown as active obstructions. The default filter is active reports only.
- Location search is a server-side proxy to a configurable Nominatim-compatible
  provider. The proxy sends an identifiable User-Agent (`GEOCODING_USER_AGENT`),
  limits results to India, spaces upstream requests (`GEOCODING_MIN_INTERVAL_SECONDS`)
  and caches responses (`GEOCODING_CACHE_TTL_SECONDS`). Set a real contact in
  `GEOCODING_USER_AGENT` before production use.
- Clicking the map selects a location. The selected point can be adjusted by
  clicking again, dragging the pin or editing the coordinates. **Report
  obstruction here** opens the existing Phase 3 report form with the coordinates
  filled in through `/reports/new?lat=...&lon=...`.

### Map and geocoding endpoints

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| GET | `/api/v1/map/obstructions` | Cookie | Obstructions inside a bounding box (`min_lon`, `min_lat`, `max_lon`, `max_lat` are required). Filters: `category_id`, `severity`, `status`, `active_only`, `page`, `page_size` (max 200). Uses `ST_Intersects` with `ST_MakeEnvelope`. |
| GET | `/api/v1/map/nearby` | Cookie | Obstructions within `radius_m` of `lat` and `lon`, nearest first. Returns `distance_m`. Filters: `category_id`, `severity`, `status`, `active_only`, `page`, `page_size` (max 100). Uses `ST_DWithin` and `ST_Distance` on geography (metres) with an indexed envelope prefilter. |
| GET | `/api/v1/geocoding/search` | Cookie | Search for places in India (`q`, optional `limit`). Proxies the configured provider with throttling and caching. |

Nearby searches default to `MAP_DEFAULT_RADIUS_M` (1000 m) and reject radii
above `MAP_MAX_RADIUS_M` (5000 m). `active_only=true` is the default, so expired
and rejected reports are excluded unless selected explicitly with
`active_only=false`.

## Verification, trust and moderation

Phase 6 adds community verification, voting, duplicate detection, credibility
scoring, lifecycle management and moderation tools. Full details and the
credibility formula are in
[docs/phase6-verification-trust.md](docs/phase6-verification-trust.md).

- Verification actions: `confirmed` (still exists), `removed` and `incorrect`,
  with optional comment and optional current location. Self-verification,
  duplicate active verification, invalid payloads and verification of expired
  or rejected reports without explicit reactivation are blocked.
- Votes: upvote/downvote/change/remove, one vote per user per report, no
  self-voting, authentication and CSRF required.
- Status engine uses configurable thresholds (`VERIFICATION_MIN_CONFIRMATIONS`,
  `VERIFICATION_MIN_REJECTION_CONFIRMATIONS`,
  `VERIFICATION_MIN_INDEPENDENT_VERIFIERS`, `VERIFICATION_VALIDITY_DAYS`,
  `VERIFICATION_COOLDOWN_SECONDS`). Conflicting evidence keeps a report pending.
- Duplicate detection uses PostGIS `ST_DWithin` with configurable radius and
  time window. It warns the reporter and never merges or deletes reports.
- Credibility score (0–100) is transparent, bounded and not proof. Factors and
  a disclaimer are returned by the API and shown in the UI.
- Expired reports require a fresh confirmation with `reactivate: true`; old
  verification rows are superseded, never deleted.
- Moderation is restricted to users with `moderator` or `admin` role. Roles
  are changed only by local CLI; no admin exists by default:
  `python -m app.admin grant-role --email person@example.com --role moderator`.

### Phase 6 endpoints

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| POST | `/api/v1/reports/{id}/verifications` | Cookie + CSRF | Confirm, report removed or report incorrect; optional comment/location/reactivate. Returns updated report with `trust`. |
| GET | `/api/v1/reports/{id}/verifications` | Cookie | Verification history including superseded rows. |
| PUT | `/api/v1/reports/{id}/vote` | Cookie + CSRF | Set or change vote (`upvote` / `downvote`). |
| DELETE | `/api/v1/reports/{id}/vote` | Cookie + CSRF | Remove the current user's vote. |
| GET | `/api/v1/reports/duplicates` | Cookie | PostGIS duplicate warnings for category, latitude, longitude and optional radius. |
| GET | `/api/v1/admin/reports` | Moderator/admin | Suspicious, flagged, disputed or all reports. |
| GET | `/api/v1/admin/reports/{id}` | Moderator/admin | Moderation detail with history, votes and audit actions. |
| POST | `/api/v1/admin/reports/{id}/flag` | Moderator/admin + CSRF | Flag a report with a reason. |
| POST | `/api/v1/admin/reports/{id}/note` | Moderator/admin + CSRF | Add an audit note. |
| POST | `/api/v1/admin/reports/{id}/resolve` | Moderator/admin + CSRF | Resolve to pending/verified/rejected with audit note. |
| GET | `/api/v1/admin/voting-patterns` | Moderator/admin | Unusual user voting and report vote bursts. |

## Accessibility intelligence

Phase 9 adds real-time obstruction intelligence, route impact analysis, persistent notifications,
notification preferences, and a notification center.

Full details are in [docs/phase9-realtime-intelligence-notifications.md](docs/phase9-realtime-intelligence-notifications.md).

- Scores use verified and pending obstruction reports, severity, freshness,
  credibility and available OSM infrastructure data. Missing data is never
  treated as accessible; it lowers confidence.
- Confidence is reported separately from the accessibility score.
- Endpoints: `/api/v1/accessibility/assess`, `/nearby`, `/area`, `/factors`,
  `/infrastructure`.
- A dashboard page is available at `/accessibility`.

## Prerequisites

- Docker with Docker Compose
- Python 3.11 or newer (for local backend development and tests)
- Node.js 20 or newer and npm (for local frontend development)

## Setup

1. Create your local environment file and replace the password placeholder:

   ```bash
   cp .env.example .env
   # Edit .env: set POSTGRES_PASSWORD and the matching password in DATABASE_URL.
   ```

   `.env` is ignored by git. Do not commit real credentials.

   Download the model weights (about 5.6 MB):

   ```bash
   curl -L -o ml/models/yolo11n.pt \
     https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
   ```

   Compose mounts `./ml/models` into the API container at `/app/models`.

2. Start the database and API:

   ```bash
   docker compose up -d --build
   ```

   The API container runs `alembic upgrade head` first. This enables the PostGIS
   extension, then starts Uvicorn.

3. Check the services:

   ```bash
   curl http://127.0.0.1:8000/health
   curl http://127.0.0.1:8000/ready
   ```

   `/health` returns `{"status":"ok",...}`. `/ready` returns HTTP 200 when the
   database and PostGIS respond, and HTTP 503 when they do not.

4. Start the frontend:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   Open <http://127.0.0.1:5173>. The dashboard shows the live API, database and
   PostGIS status.

## Local backend development (without the API container)

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows
# source .venv/bin/activate && pip install -e ".[dev]"   # macOS / Linux

.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The database container must be running (`docker compose up -d db`).

## Tests

Backend tests use the real database from `.env` (localhost:5432). Start the
database and apply the migrations first. Model and authentication tests run in a
transaction that is rolled back, so test rows do not stay in the database.

```bash
docker compose up -d db
cd backend
.venv/Scripts/python -m pytest
```

Report tests (`tests/test_reports.py`) cover creation, validation, ownership,
image upload and retrieval, filters, pagination, expiry and the category seed.

Detection tests (`tests/test_detection.py`) cover the class registry, label
mapping, preprocessing, box filtering, the analyze and capabilities endpoints,
access control and cascade deletion. The real model tests use
`tests/assets/bus.jpg` and run when `ml/models/yolo11n.pt` is installed. They
are skipped with a clear reason when the weights are missing. API behaviour
tests use a test double; the inference tests and the end-to-end analyze test
use the real YOLO11n model.

Map tests (`tests/test_map.py`) cover bounding-box queries, filters, pagination
and limits, nearby distance calculation and ordering, radius validation,
invalid coordinates, authentication, geocoding parsing, caching, throttling,
the identifiable User-Agent and upstream error handling.

Phase 6 tests (`tests/test_verification_trust.py`) cover verification creation,
self/duplicate prevention, cooldown, votes, status transitions and conflicts,
expiry/reactivation and history retention, real PostGIS duplicate detection,
credibility formula caps and self-exclusion, configurable thresholds, rate
limits, real concurrent verification requests, moderation access control and
the role CLI.

Frontend tests mock the API client:

```bash
cd frontend
npm test
npm run build
```

Map frontend tests (`src/features/map/MapPage.test.tsx` and `markers.test.ts`)
cover map and marker rendering, marker colours and statuses, popups with report
details, AI summary and the community panel, filter interactions, location
permission errors, nearby results, location search and map-based report
navigation. Phase 6 tests (`src/features/reports/CommunityVerification.test.tsx`)
cover verification actions, votes, status and credibility display, history,
reactivation, self-action blocking, error handling and duplicate warnings.

## Environment variables

| Variable | Used by | Purpose |
| -------- | ------- | ------- |
| `POSTGRES_USER` | Compose | Database user |
| `POSTGRES_PASSWORD` | Compose | Database password (choose a strong value) |
| `POSTGRES_DB` | Compose | Database name |
| `POSTGRES_PORT` | Compose | Host port for PostgreSQL (default 5432) |
| `API_PORT` | Compose | Host port for the API (default 8000) |
| `ENVIRONMENT` | Backend | `development`, `test` or `production` |
| `DATABASE_URL` | Backend, Alembic | SQLAlchemy URL (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend | JSON list of allowed browser origins |
| `JWT_SECRET_KEY` | Backend | Secret for signing access tokens (32+ random characters, required) |
| `JWT_ALGORITHM` | Backend | JWT signing algorithm (default `HS256`) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Backend | Access token lifetime in minutes (default 60) |
| `COOKIE_SECURE` | Backend | `true` sends cookies only over HTTPS |
| `COOKIE_SAMESITE` | Backend | Cookie SameSite value (default `lax`) |
| `LOGIN_RATE_LIMIT_REQUESTS` | Backend | Login attempts per window (default 10) |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | Backend | Login rate-limit window (default 60) |
| `REGISTER_RATE_LIMIT_REQUESTS` | Backend | Registrations per window (default 5) |
| `REGISTER_RATE_LIMIT_WINDOW_SECONDS` | Backend | Registration rate-limit window (default 60) |
| `UPLOAD_DIR` | Backend | Folder for report images, relative to the API working directory (default `uploads`) |
| `MAX_UPLOAD_BYTES` | Backend | Maximum size per image in bytes (default 5242880 = 5 MB) |
| `MAX_IMAGES_PER_REPORT` | Backend | Maximum images per report (default 6) |
| `REPORT_DEFAULT_EXPIRY_DAYS` | Backend | Days until a new report expires (default 14) |
| `AI_DETECTION_ENABLED` | Backend | `true` enables AI analysis (default `true`) |
| `YOLO_MODEL_NAME` | Backend | Model name stored with results (default `yolo11n`) |
| `YOLO_WEIGHTS_PATH` | Backend | Weight file path (default `<repo>/ml/models/yolo11n.pt`; Docker uses `/app/models/yolo11n.pt`) |
| `YOLO_CONFIDENCE_THRESHOLD` | Backend | Minimum box confidence, 0.05 to 0.95 (default 0.35) |
| `YOLO_IOU_THRESHOLD` | Backend | Non-max suppression IoU threshold, 0.05 to 0.95 (default 0.45) |
| `YOLO_IMAGE_SIZE` | Backend | Inference image size (default 640) |
| `YOLO_MAX_DETECTIONS` | Backend | Maximum stored boxes per image (default 25) |
| `YOLO_DEVICE` | Backend | Torch device (default `cpu`) |
| `AI_CLASS_MAP_PATH` | Backend | Optional JSON file with model label to obstruction class key |
| `MAP_DEFAULT_RADIUS_M` | Backend | Default nearby search radius in metres (default 1000) |
| `MAP_MAX_RADIUS_M` | Backend | Maximum nearby search radius in metres (default 5000) |
| `GEOCODING_ENABLED` | Backend | `true` enables the location search proxy (default `true`) |
| `GEOCODING_PROVIDER` | Backend | Location search provider (default `nominatim`) |
| `GEOCODING_BASE_URL` | Backend | Base URL of the Nominatim-compatible provider (default `https://nominatim.openstreetmap.org`) |
| `GEOCODING_USER_AGENT` | Backend | Identifiable User-Agent with contact details for the provider |
| `GEOCODING_TIMEOUT_SECONDS` | Backend | Upstream request timeout in seconds (default 5) |
| `GEOCODING_MIN_INTERVAL_SECONDS` | Backend | Minimum seconds between upstream search requests (default 1.1) |
| `GEOCODING_CACHE_TTL_SECONDS` | Backend | In-memory search cache lifetime in seconds (default 86400) |
| `VITE_API_BASE_URL` | Frontend | Base URL of the API (use the same host as the frontend) |
| `VITE_MAP_TILE_URL` | Frontend | Map tile URL template. Set to a provider that permits your traffic for production. |
| `VITE_MAP_TILE_ATTRIBUTION` | Frontend | Attribution shown on the map |
| `VITE_MAP_TILE_MAX_ZOOM` | Frontend | Maximum tile zoom (default 19) |
| `VERIFICATION_MIN_CONFIRMATIONS` | Backend | Confirmations needed for Verified (default 2) |
| `VERIFICATION_MIN_REJECTION_CONFIRMATIONS` | Backend | Rejection reports needed for Rejected (default 2) |
| `VERIFICATION_MIN_INDEPENDENT_VERIFIERS` | Backend | Distinct users needed on the winning side (default 2) |
| `VERIFICATION_VALIDITY_DAYS` | Backend | Report validity after verification/reactivation (default 14) |
| `VERIFICATION_COOLDOWN_SECONDS` | Backend | Per-user verification cooldown (default 300) |
| `VERIFICATION_COMMENT_MAX_LENGTH` | Backend | Maximum verification comment length (default 1000) |
| `VERIFICATION_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | Backend | Verification rate limit (default 30/hour) |
| `VOTE_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | Backend | Vote rate limit (default 120/hour) |
| `REPORT_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | Backend | Report creation rate limit (default 20/hour) |
| `DUPLICATE_CHECK_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | Backend | Duplicate check rate limit (default 120/hour) |
| `DUPLICATE_RADIUS_M` | Backend | Default duplicate detection radius in metres (default 50) |
| `DUPLICATE_MAX_RADIUS_M` | Backend | Maximum duplicate detection radius (default 500) |
| `DUPLICATE_TIME_WINDOW_HOURS` | Backend | Duplicate time window (default 72) |
| `EXPIRY_SWEEP_INTERVAL_SECONDS` | Backend | Background expiry sweep interval, 0 disables (default 60) |
| `ADMIN_VOTING_LOOKBACK_DAYS` | Backend | Voting pattern lookback window (default 7) |
| `ADMIN_SUSPICIOUS_VOTE_COUNT` | Backend | Votes per user in lookback that trigger review (default 5) |
| `ADMIN_VOTE_DISPUTE_RATIO` | Backend | Downvote ratio threshold (default 0.8) |
| `ADMIN_VOTE_BURST_THRESHOLD` | Backend | Votes on one report in burst window (default 3) |
| `ADMIN_VOTE_BURST_WINDOW_MINUTES` | Backend | Vote burst window (default 60) |

## Endpoints

| Method | Path | Description |
| ------ | ---- | ----------- |
| GET | `/health` | Liveness. Returns service name and version. |
| GET | `/ready` | Readiness. Checks the database (`SELECT 1`) and PostGIS (`postgis_lib_version()`). |
| * | `/api/v1/auth/*`, `/api/v1/users/*` | Authentication and profile routes. See [Authentication](#authentication). |
| GET | `/api/v1/categories` | Active obstruction categories (auth required). |
| * | `/api/v1/reports/*` | Obstruction reports, images and AI analysis. See [Obstruction reporting](#obstruction-reporting) and [AI obstruction detection](#ai-obstruction-detection). |
| GET | `/api/v1/ai/capabilities` | AI model info and class support status (auth required). |
| GET | `/api/v1/map/obstructions` | Obstructions inside a map bounding box with filters (auth required). |
| GET | `/api/v1/map/nearby` | Obstructions within a radius, nearest first (auth required). |
| GET | `/api/v1/geocoding/search` | Location search in India through the configured provider (auth required). |
| * | `/api/v1/reports/{id}/verifications`, `/api/v1/reports/{id}/vote`, `/api/v1/reports/duplicates` | Community verification, voting and duplicate detection. |
| * | `/api/v1/admin/*` | Moderator/admin moderation endpoints (role required). |

Interactive API docs are at <http://127.0.0.1:8000/docs>.

## Useful commands

```bash
cd backend && .venv/Scripts/python -m app.admin grant-role --email person@example.com --role moderator
cd backend && .venv/Scripts/python -m app.admin show-role --email person@example.com
docker compose ps                 # Container status
docker compose logs -f api        # API logs
docker compose down               # Stop containers (data is kept)
docker compose down -v            # Stop containers and delete database data
```

## Phase 10: Analytics, admin dashboard and system monitoring

Admin dashboard is available at `/admin` for moderators and admins. It shows database-backed analytics and user management. See `docs/phase10-analytics-admin-dashboard.md`.

## Production configuration checklist

- Set `ENVIRONMENT=production`.
- Use a strong, unique `JWT_SECRET_KEY` with at least 32 random characters.
- Set `COOKIE_SECURE=true` and serve the API over HTTPS.
- Set `CORS_ORIGINS` to the exact production frontend origin or origins only.
- Use persistent, backed-up storage for `UPLOAD_DIR` and the PostgreSQL data volume.
- Keep `.env` and all secrets out of version control.
- Run `alembic upgrade head` before serving traffic.
- Use a commercial or self-hosted map tile provider in production.
