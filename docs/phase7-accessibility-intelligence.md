# Phase 7: Accessibility Intelligence & Scoring Engine

Phase 7 adds an accessibility scoring and confidence engine, OpenStreetMap
infrastructure intelligence, geographic accessibility analysis and a dashboard.
It reuses Phases 1-6 tables, auth, reports, map and verification data. No new
database migration is required.

## 1. Scoring methodology

The accessibility score is a number from 0 to 100. It is an indicative
community signal, not an accessibility certification.

- Start from 100.
- Subtract penalties for verified and pending obstruction reports in the
  analysed radius. Penalties depend on severity (low 4, medium 8, high 15,
  critical 25), report age (freshness) and report credibility. Verified reports
  count fully; pending reports count at 35%.
- Apply infrastructure factors from OpenStreetMap when available: surface
  quality, wheelchair tag, kerb height, smoothness, slope, pathway width,
  tactile paving and wheelchair ramps.
- Missing data never means accessible. Missing factors are listed as unknown
  factors and lower confidence, not the score.
- If there is not enough evidence, or confidence is below 25, the score is
  `null` and the classification is "Unknown / insufficient data".

Classifications:

| Score | Classification |
|---|---|
| 80-100 | Higher accessibility confidence |
| 60-79 | Moderate accessibility concerns |
| 40-59 | Significant accessibility concerns |
| 20-39 | Poor accessibility conditions |
| 0-19 | Severe accessibility concerns |

## 2. Confidence methodology

The confidence score is separate from the accessibility score. It measures how
much evidence supports the result.

Factors:
- Base 30.
- Verified obstruction reports: +15 each, capped at +35.
- Pending reports: +3 each, capped at +10.
- OpenStreetMap data present: +15 plus +1.5 per present tag, capped at +15.
- Recency: +10 if data is within the validity period, +5 if within twice it.
- Conflicting community evidence: -5 per report with mixed confirmations and
  rejections, capped at -15.
- Unknown factors: -2 each, capped at -12.
- Missing OpenStreetMap coverage: -5.

Confidence classification: High (>=70), Medium (>=40), Low (<40).

## 3. Infrastructure intelligence

The OSM service queries a configurable Overpass-compatible provider. It parses
these tags: highway, footway, sidewalk, wheelchair, surface, smoothness, kerb,
width, incline, tactile_paving and ramp. Only tags that are actually present
are reported. Missing tags are listed separately and never treated as negative
evidence. Wheelchair accessibility is never claimed from incomplete tags.

## 4. OSM integration

- Provider is configurable (`OSM_PROVIDER`, `OSM_BASE_URL`).
- Requests use an identifiable User-Agent (`OSM_USER_AGENT`).
- Throttling between upstream requests (`OSM_MIN_INTERVAL_SECONDS`).
- In-memory cache with TTL (`OSM_CACHE_TTL_SECONDS`).
- Data source and retrieval timestamp are returned in every response.
- Disable with `OSM_ENABLED=false`.

## 5. API endpoints

All require a session cookie.

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/accessibility/assess` | Assess a coordinate (`latitude`, `longitude`, optional `radius_m`). |
| GET | `/api/v1/accessibility/nearby` | Accessibility within a radius. |
| GET | `/api/v1/accessibility/area` | Accessibility for a bounding box. |
| GET | `/api/v1/accessibility/factors` | Factor breakdown for a coordinate. |
| GET | `/api/v1/accessibility/infrastructure` | OSM infrastructure details. |

Responses include score, confidence, classification, factors, counts, known
obstacles, unknown factors, infrastructure, data sources, last updated time,
evidence count and explanation.

## 6. Database changes

No new migration. Phase 7 reuses existing tables and the GiST spatial index.

## 7. Configuration

See `.env.example` Phase 7 section:
`ACCESSIBILITY_DEFAULT_RADIUS_M`, `ACCESSIBILITY_MAX_RADIUS_M`,
`OSM_ENABLED`, `OSM_PROVIDER`, `OSM_BASE_URL`, `OSM_USER_AGENT`,
`OSM_TIMEOUT_SECONDS`, `OSM_MIN_INTERVAL_SECONDS`, `OSM_CACHE_TTL_SECONDS`,
`OSM_RADIUS_M`.

## 8. Known limitations

- OSM data coverage is incomplete in many Indian areas.
- OpenStreetMap tags are community-maintained and may be outdated.
- In-memory OSM cache is per API process.
- Scores are indicative, not certifications.
- No route optimisation in this phase.

## 9. Testing results

- Backend: 134 passed, 12 warnings.
- Frontend: 73 passed.
- Production build: passed.
- Real PostgreSQL/PostGIS integration: used by backend tests.
EOF
echo done