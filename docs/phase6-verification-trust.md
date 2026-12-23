# Phase 6: Crowdsourced Verification & Trust System

Phase 6 makes community obstruction reports more reliable. Authenticated users
can verify reports, vote on usefulness, see a transparent credibility score and
review duplicate warnings. A central status engine uses real community evidence
with configurable thresholds. Moderators get backend tools and an audit trail.
No dummy verification records are created, and AI predictions are never treated
as community evidence.

Phase 6 reuses Phase 1–5 tables, auth cookies/CSRF, report APIs, image upload,
AI detection and the map. It adds migration
`0005_phase6_verification_trust` and no Redis dependency.

## 1. Verification architecture

### Data model changes

`report_verifications` (existing table) now stores:

- `verification_result`: `confirmed` (still exists), `removed` (obstruction is
  gone), `incorrect` (report information is wrong), and legacy `rejected`
  (kept for old rows and treated as a rejection).
- `comments` (optional, max 1000 characters), `verifier_latitude` and
  `verifier_longitude` (optional, both together, valid ranges).
- `superseded_at`: `NULL` for active evidence. Old rows are never deleted; a
  reactivation marks old active rows as superseded and keeps them in history.
- Partial unique index `uq_report_verifications_active` on
  `(report_id, verifier_id) WHERE superseded_at IS NULL`. This prevents two
  active verifications from the same user while keeping full history.

`report_votes` keeps the existing unique constraint on `(report_id, user_id)`
and the stored values `confirm` / `dispute`. The API exposes these as
`upvote` / `downvote`.

`users` gets `role` (`user`, `moderator`, `admin`). The default is `user`.
There is no default administrator; the role is changed only by local CLI:
`python -m app.admin grant-role --email ... --role moderator`.

`obstruction_reports` gets moderation fields (`flagged_for_review`,
`flag_reason`, `flagged_at`, `flagged_by_id`, `moderation_resolved_at`,
`moderation_resolution`). `report_moderation_actions` is an append-only audit
table with actor, action (`flagged`, `note`, `resolved`), note, previous
status, new status and timestamp.

### Service layout

| File | Responsibility |
| ---- | -------------- |
| `backend/app/services/verification.py` | Evidence loading, status rule, verification submit, reactivation, history response, expiry sweep |
| `backend/app/services/votes.py` | Create/change/remove votes, self-vote and active-report checks |
| `backend/app/services/duplicates.py` | PostGIS duplicate lookup and duplicate-count signal |
| `backend/app/services/trust.py` | Credibility formula, counts, status explanation and viewer state |
| `backend/app/services/moderation.py` | Suspicious reports, flags, notes, resolution, voting patterns |
| `backend/app/api/v1/admin.py` | Moderator/admin endpoints (`require_moderator`) |
| `backend/app/admin.py` | Local CLI role management |

### Verification rules

- Authentication and CSRF are required for all write actions.
- A user cannot verify their own report (HTTP 403).
- A user cannot have two active verifications on the same report (HTTP 409).
- A request with an invalid action, one-sided coordinates, out-of-range
  coordinates, a comment longer than 1000 characters or extra fields is
  rejected with HTTP 422.
- An expired or rejected report cannot be verified without explicit
  reactivation: the request must send `reactivate: true` and
  `action: "confirmed"` (HTTP 409/422 otherwise). Reactivation supersedes old
  active rows, keeps history, sets a fresh validity period and applies the
  normal status rule to the new confirmation.
- A configurable cooldown (`VERIFICATION_COOLDOWN_SECONDS`, default 300)
  limits repeated verification actions from one user (HTTP 429 with
  `Retry-After`).
- Verification submission locks the report row (`SELECT ... FOR UPDATE`) and
  the database partial unique index is the final duplicate guard, so
  concurrent requests cannot create inconsistent statuses or duplicate active
  rows.
- A report owner cannot vote on their own report (HTTP 403). Voting is only
  allowed on active reports. Changing a vote updates the same row; removing a
  vote deletes that user's vote row. Missing vote removal is idempotent.

## 2. Status transition rules

Active evidence counts only rows with `superseded_at IS NULL`, excluding any
legacy self-verification by the reporter. Confirmations are distinct users with
`confirmed`. Rejections are distinct users with `removed`, `incorrect` or
legacy `rejected`. Each user has at most one active row, so each user counts
once.

Configurable settings:

| Setting | Default | Rule |
| ------- | ------- | ---- |
| `VERIFICATION_MIN_CONFIRMATIONS` | `2` | Confirmations needed for Verified |
| `VERIFICATION_MIN_REJECTION_CONFIRMATIONS` | `2` | Rejections needed for Rejected |
| `VERIFICATION_MIN_INDEPENDENT_VERIFIERS` | `2` | Distinct users needed on the winning side |
| `VERIFICATION_VALIDITY_DAYS` | `14` | Validity after creation/verification/reactivation |

Transitions from evidence:

1. **Verified:** confirmations ≥ min confirmations, distinct confirmers ≥ min
   independent verifiers, and rejections < min rejection confirmations. On the
   transition to Verified, `expires_at` is renewed to now + validity days.
2. **Rejected:** rejections ≥ min rejection confirmations, distinct rejecters ≥
   min independent verifiers, and rejections > confirmations. If the report was
   already Rejected, it stays Rejected while rejections are still at least the
   threshold and at least equal to confirmations.
3. **Pending:** all other evidence, including conflicting evidence where both
   sides exist but no side has a clear sufficient majority.
4. **Expired:** effective status when `expires_at` has passed, except that a
   Rejected report stays Rejected. Expiry is computed on read and also persisted
   by the background sweep.

Status explanations are returned with every report response under `trust`.
The frontend shows why a report is pending, verified, rejected or expired.

## 3. Credibility formula

The score is a bounded heuristic in the range **0–100**. It is a community
signal, **not proof** that a report is correct. The API returns every factor
and a disclaimer; the UI shows them under **Why this score?**.

| Factor | Impact | Cap |
| ------ | ------ | --- |
| Base | +50.0 | — |
| Independent confirmations | +6.0 per distinct confirming user | +30.0 (5 users) |
| Removal/incorrect reports | −9.0 per distinct rejecting user | −45.0 (5 users) |
| Community votes | +2.0 per upvote, −3.0 per downvote | ±15.0 |
| Consistency | +5.0 confirmations only; −10.0 mixed confirmations and rejections; −5.0 rejections only | — |
| Age | −1.5 per day after `VERIFICATION_VALIDITY_DAYS` | −15.0 |
| Nearby duplicate signal | −5.0 per nearby same-category active report inside duplicate radius/window | −15.0 |

- Final score = clamp(0, 100, base + factor impacts), rounded to one decimal.
- Self-votes and self-verifications are excluded. Each user has at most one
  active verification and one vote, so a user cannot repeat contributions.
- Bands: high ≥ 75, medium ≥ 50, low < 50.
- Duplicate counts are calculated with a PostGIS distance query and passed into
  the same formula for report list/detail responses.

## 4. Duplicate detection

`GET /api/v1/reports/duplicates` uses PostGIS and the Phase 1 GiST index on
`obstruction_reports.location`:

- Same `category_id` as the new report.
- Nearby active reports: `ST_DWithin(location::geography, point::geography,
  radius_m)` with configurable default radius `DUPLICATE_RADIUS_M` (50 m,
  maximum `DUPLICATE_MAX_RADIUS_M` = 500 m).
- Created within `DUPLICATE_TIME_WINDOW_HOURS` (default 72 h).
- Status `pending` or `verified` and not past expiry.
- Ordered by exact metre distance, up to 20 results, with `distance_m` and
  `age_hours`.

Duplicate checking is advisory only. Reports are never merged or deleted
automatically. Legitimate reports at nearby but different locations remain
separate because category, exact distance and time window are all required.
The report form checks duplicates after category and valid coordinates are
entered (debounced), shows possible duplicates with distance/age/status, and
lets the user inspect an existing report in a new tab before submitting. The
submit button is not blocked.

## 5. Expiry strategy and lifecycle

- New reports get `expires_at = now + REPORT_DEFAULT_EXPIRY_DAYS` (Phase 3
  setting, default 14 days). Verification uses `VERIFICATION_VALIDITY_DAYS`.
- Effective expiry is computed on every read using timezone-aware UTC
  timestamps. A background asyncio task in the FastAPI lifespan runs
  `expire_overdue_reports()` every `EXPIRY_SWEEP_INTERVAL_SECONDS` (default
  60 s, 0 disables). It updates overdue `pending`/`verified` rows to `expired`.
- No Redis, Celery or external scheduler is needed. The sweep is
  database-driven and idempotent.
- Rejected reports remain rejected after their expiry time.
- Reactivation with a fresh confirmation is the only way for an expired or
  rejected report to become active again. Old verification rows are marked
  `superseded_at` and kept forever as history. Deleting a report still
  cascades its verification/vote/audit rows as in Phase 3.
- Row locking and the partial unique index make concurrent verification
  submissions consistent: final status and active evidence match the committed
  rows.

## 6. Abuse prevention

- Report creation, duplicate checks, verification, votes and login/register
  have in-memory sliding-window limits. Defaults: 20 reports/hour, 120
  duplicate checks/hour, 30 verifications/hour, 120 votes/hour per user/IP,
  plus the existing login/register limits. HTTP 429 includes `Retry-After`.
- Verification cooldown (default 300 s per user) stops rapid repeat actions.
- One active vote per user/report (Phase 1 unique constraint) and one active
  verification per user/report (partial unique index) block duplicates.
- Self-verification and self-voting are blocked in the service and UI.
- Pydantic schemas forbid extra fields and enforce ranges and string limits;
  database check constraints enforce action values, comment length and
  coordinate ranges.
- Rate limit state is per API process. Use a shared store (for example Redis)
  only if you run multiple API workers.
- AI detections are stored separately and never counted as confirmations or
  votes.

## 7. Admin and moderation

There are no default admin or moderator accounts. Roles live in `users.role`.
Grant them only from the server shell:

```bash
cd backend
.venv/Scripts/python -m app.admin grant-role --email person@example.com --role moderator
.venv/Scripts/python -m app.admin grant-role --email person@example.com --role admin
.venv/Scripts/python -m app.admin show-role --email person@example.com
```

`require_moderator` accepts `moderator` and `admin`; ordinary users get HTTP
403 `Moderator access required.` and guests get 401. All write endpoints
require CSRF.

Endpoints:

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/api/v1/admin/reports?filter=suspicious\|flagged\|disputed\|all` | List reports needing review with suspicion reasons and trust counts |
| GET | `/api/v1/admin/reports/{id}` | Full moderation view: verification history, votes with users, audit actions |
| POST | `/api/v1/admin/reports/{id}/flag` | Flag a report with a reason (`flagged` audit row) |
| POST | `/api/v1/admin/reports/{id}/note` | Add an audit note |
| POST | `/api/v1/admin/reports/{id}/resolve` | Manually resolve to `pending`, `verified` or `rejected` with a note; clears the flag and writes a `resolved` audit row with previous/new status |
| GET | `/api/v1/admin/voting-patterns` | Users with many votes/high downvote ratio and reports with vote bursts in a short window |

Suspicion reasons include a manual flag, community rejection, a removal or
incorrect report while still active, conflicting evidence, more downvotes than
upvotes, and a high downvote ratio with many votes. Resolution is an explicit
manual action and is always recorded in the audit trail.

## 8. API endpoints

All require a session cookie. Write calls also require `X-CSRF-Token` and a
trusted `Origin`.

| Method | Path | Description |
| ------ | ---- | ----------- |
| POST | `/api/v1/reports/{id}/verifications` | Submit verification: `action` (`confirmed`, `removed`, `incorrect`), optional `comment`, optional `latitude`+`longitude`, optional `reactivate`. Returns the updated report with `trust`. |
| GET | `/api/v1/reports/{id}/verifications` | Full verification history for a visible report, newest first, including superseded rows. |
| PUT | `/api/v1/reports/{id}/vote` | Set/change vote: `{"vote":"upvote"}` or `{"vote":"downvote"}`. |
| DELETE | `/api/v1/reports/{id}/vote` | Remove the current user's vote. |
| GET | `/api/v1/reports/duplicates?category_id=&latitude=&longitude=&radius_m=` | PostGIS duplicate warnings. `radius_m` is optional and capped by config. |
| GET | `/api/v1/admin/reports`, etc. | Moderator/admin routes in section 7. |

Report responses now include a `trust` object:

- `confirmation_count`, `rejection_count`, `removed_count`, `incorrect_count`,
  `active_verification_count`, `distinct_verifiers`;
- `upvote_count`, `downvote_count`;
- `credibility` (`score`, `band`, `factors[]`, `disclaimer`);
- `status_explanation` (`status`, `headline`, `reason`);
- `viewer` (`has_active_verification`, `verification_action`, `vote`,
  `is_reporter`) or `null` for endpoints without a viewer.

List and detail responses load counts, votes, verification history and
duplicate counts from real PostgreSQL data. Existing Phase 1–5 fields and
endpoints are preserved.

## 9. Frontend

- `frontend/src/features/reports/CommunityVerificationPanel.tsx` is shared by
  the report details page and map popups. It shows status explanation, counts,
  credibility score with a **Why this score?** breakdown and disclaimer, report
  age, vote buttons (upvote/downvote/remove), verification buttons, optional
  comment, optional current location and verification history.
- The reporter sees clear notices that self-verification and self-voting are
  blocked. Users with an active verification cannot verify again until the
  report expires.
- Expired/rejected reports show a **Reactivation needed** box with an explicit
  checkbox. **Confirm obstruction** sends `reactivate: true` only after it is
  ticked. In map popups for inactive reports, a **Confirm and reactivate**
  panel calls the same endpoint.
- `ReportFormPage` checks duplicates after debounce and shows possible
  duplicates with distance, age, status, description and an **Inspect existing
  report** link in a new tab. Submission remains possible.
- `ObstructionMarker` popup embeds the compact community panel and shows the
  reactivation box when an inactive report cannot be loaded through the normal
  detail endpoint.
- Existing design system classes are reused; no extra pages are added.

## 10. Configuration settings

All have defaults in `app/core/config.py` and can be set in `.env`:

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `VERIFICATION_MIN_CONFIRMATIONS` | `2` | Confirmations for Verified |
| `VERIFICATION_MIN_REJECTION_CONFIRMATIONS` | `2` | Rejections for Rejected |
| `VERIFICATION_MIN_INDEPENDENT_VERIFIERS` | `2` | Distinct users on winning side |
| `VERIFICATION_VALIDITY_DAYS` | `14` | Validity duration |
| `VERIFICATION_COOLDOWN_SECONDS` | `300` | Per-user verification cooldown |
| `VERIFICATION_COMMENT_MAX_LENGTH` | `1000` | Max comment length |
| `VERIFICATION_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | `30` / `3600` | Verification limit |
| `VOTE_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | `120` / `3600` | Vote limit |
| `REPORT_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | `20` / `3600` | Report creation limit |
| `DUPLICATE_CHECK_RATE_LIMIT_REQUESTS` / `..._WINDOW_SECONDS` | `120` / `3600` | Duplicate check limit |
| `DUPLICATE_RADIUS_M` | `50` | Default duplicate radius (metres) |
| `DUPLICATE_MAX_RADIUS_M` | `500` | Maximum duplicate radius |
| `DUPLICATE_TIME_WINDOW_HOURS` | `72` | Duplicate time window |
| `EXPIRY_SWEEP_INTERVAL_SECONDS` | `60` | Background expiry sweep; 0 disables |
| `ADMIN_VOTING_LOOKBACK_DAYS` | `7` | Voting pattern window |
| `ADMIN_SUSPICIOUS_VOTE_COUNT` | `5` | Votes per user in lookback that look unusual |
| `ADMIN_VOTE_DISPUTE_RATIO` | `0.8` | Downvote ratio threshold |
| `ADMIN_VOTE_BURST_THRESHOLD` | `3` | Votes on one report inside burst window |
| `ADMIN_VOTE_BURST_WINDOW_MINUTES` | `60` | Burst window |

## 11. Testing and verification (this environment)

- Backend Phase 6 tests (`backend/tests/test_verification_trust.py`) cover
  verification creation, self and duplicate prevention, cooldown, invalid
  payloads/CSRF/auth, status transitions, conflicting evidence, rejected
  reports, expiry and reactivation, history retention, votes (create, change,
  remove, self/duplicate/rate limit), duplicate detection with real
  PostgreSQL/PostGIS, credibility formula caps and self-exclusion, configurable
  thresholds, real concurrent verification requests in separate PostgreSQL
  sessions, moderation authorization, flags, notes, resolution audit trail,
  voting patterns and the admin CLI.
- Migration tests verify the schema is at `0005_phase6_verification_trust`,
  `alembic check` reports no differences, new constraints/indexes and
  timezone-aware timestamps exist.
- Frontend tests (`src/features/reports/CommunityVerification.test.tsx`) cover
  verification actions, vote updates/removal, status display, credibility
  explanation, verification history, reactivation workflow, self-action
  blocking, error handling and duplicate warnings. Existing frontend suites
  were kept passing.
- Live container and browser checks were run after rebuilding the API
  container; temporary demo data was removed afterwards. See the final report
  for exact counts and observations.

## 12. Known limitations

- Rate limits, verification cooldown and geocoding cache/throttle are in
  process memory. Multiple API workers need a shared store.
- Admin and moderation features are backend-only; there is no admin UI in
  Phase 6. Roles must be granted from the local database CLI.
- To preserve Phase 5 behavior, ordinary users cannot open the normal detail
  endpoint for expired or rejected reports. They can still see inactive reports
  on the map when the status filter includes them and use the popup
  **Confirm and reactivate** workflow; report owners see their own expired or
  rejected reports but cannot verify their own reports.
- Duplicate detection is advisory and does not merge reports or perform
  fuzzy text matching. It uses category, distance and creation time.
- The credibility score is a transparent heuristic, not a truth guarantee.
  Manual moderator resolution can override the evidence-based status and is
  recorded in the audit trail.
- Duplicate-signal counts use active same-category reports inside the radius
  and time window (up to 20 per duplicate lookup; counts are not capped at 20
  for the credibility penalty because the penalty itself caps at 15 points).
- The background expiry sweep is best-effort per API process. Effective status
  is also computed on every read, so expiry is correct even between sweeps.
- No automated scheduled re-notification of reporters exists.
