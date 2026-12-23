# Phase 8 - Intelligent Pedestrian Route Planning Engine

## Overview
Phase 8 adds a real pedestrian route planning engine. It builds a graph from
OpenStreetMap pedestrian network data, runs Dijkstra and A* search, applies
accessibility-aware costs, and returns route alternatives with confidence and
warnings.

## Pedestrian graph architecture
- Service: `backend/app/services/pedestrian_network.py`
- Graph nodes are OSM node ids with latitude/longitude.
- Edges are consecutive node pairs from OSM ways tagged as footway, pedestrian,
  path, steps, living_street, residential, service, track, or cycleway.
- Each edge stores distance, highway, surface, smoothness, width, incline, stairs,
  ramp, wheelchair, and oneway data when present.
- Graphs are cached in memory by rounded bounding box with a configurable TTL.
- Disconnected networks are detected when no path exists between snapped nodes.

## OSM data acquisition
- Uses the configured Overpass-compatible provider (`OSM_BASE_URL`).
- Requests are throttled to respect usage policies.
- Data source and retrieval timestamp are stored on every graph.
- If the provider is unavailable, the service returns an empty graph with an
  error and routes are not fabricated.

## Dijkstra and A*
- `backend/app/services/routing.py` implements both algorithms.
- Dijkstra explores by accumulated cost.
- A* uses a haversine heuristic divided by walking speed (admissible).
- Both return node sequences, edges, distance, and duration.

## Route cost methodology
Costs combine distance, estimated walking time, surface quality, stairs, ramps,
incline, width, wheelchair tags, and obstruction penalties.
- Missing data never implies accessibility; it lowers confidence and is listed
  as an unknown factor.
- Wheelchair profiles hard-block stairs and inaccessible segments.
- Obstruction reports apply penalties by severity, verification status (verified
  full weight, pending 0.35), freshness, and credibility.
- Rejected and expired reports are excluded.

## Mobility profiles
- general, wheelchair, elderly, mobility_difficulty.
- Preferences: avoid stairs, prefer ramps, avoid steep inclines, prefer smooth
  surfaces, avoid known obstructions, maximum walking distance.

## Route alternatives
Up to three alternatives: shortest, fastest, most accessible. Each includes
distance, duration, accessibility score, confidence, classification, geometry,
segments, known obstacles, unknown factors, warnings, and explanation.
Identical node sequences are deduplicated.

## API endpoints
- `POST /api/v1/routes/plan`
- `GET /api/v1/routes/{route_id}`
- `GET /api/v1/routes/history`
- `GET /api/v1/routes/network-status`

## Database changes
Migration `0006_phase8_route_planning` creates `route_plans` with route geometry,
segments, alternatives, and assessment fields.

## Known limitations
- OpenStreetMap/Overpass may be unreachable in some environments; routes are then
  unavailable rather than fabricated.
- Accessibility scores are indicative, not certifications.
- Coverage depends on OSM pedestrian network completeness.