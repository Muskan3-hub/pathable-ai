# Phase 8 Verification Results

## Test fixture structure
File: `backend/tests/fixtures/osm_pedestrian_network.json`

The fixture is valid Overpass-style JSON with an `elements` array. It contains:
- 10 pedestrian nodes with real coordinates near 28.63 N, 77.21 E.
- 5 pedestrian ways:
  - way 101: footway, asphalt, good smoothness, width 1.5 m.
  - way 102: steps, concrete, 15% incline.
  - way 103: footway, asphalt, excellent smoothness, ramp, wheelchair=yes.
  - way 104: footway crossing, zebra crossing, asphalt.
  - way 105: footway, gravel, bad smoothness, width 0.8 m.
- A zebra crossing node and way.
- A stair segment.
- A wheelchair-accessible alternative path with ramp and wheelchair=yes.

No live Overpass call is used. `PedestrianNetworkService.build_from_geojson` parses the fixture.

## Actual route calculation results
Using the local fixture:
- Graph: 10 nodes, 13 directed edges after oneway expansion.
- Origin snaps to node 1 (28.63000, 77.21000).
- Destination snaps to node 4 (28.63060, 77.21120).
- Dijkstra result: nodes `1 -> 9 -> 4`, distance 134.79 m, duration 103.68 s.
- A* result: nodes `1 -> 9 -> 4`, distance 134.79 m, duration 103.68 s.
- Wheelchair route: nodes `1 -> 9 -> 4`, distance 134.79 m, no stair edges.

Route geometry (longitude, latitude):
```json
[[77.21, 28.63], [77.2102, 28.6301], [77.2112, 28.6306]]
```

## Accessibility penalties
Integration test `test_accessibility_penalty_known_obstacle` creates a verified high-severity obstruction near the origin. The planned route response includes that report in `known_obstacles`. Obstruction penalties are applied to nearby edges through `_obstruction_penalties`. Rejected and expired reports are excluded by status filtering.

## Database persistence results
PostgreSQL/PostGIS was used through the test database session.
- Completed route plans were persisted in `route_plans`.
- Persisted fields include status, distance, duration, accessibility score, confidence, classification, geometry, segments, alternatives, warnings, unknown factors, and known obstacles.
- Route history endpoint returned the persisted plan by route ID.
- Failed plans were persisted with status `failed` and `error_detail = "No pedestrian network data available for this area."` when no pedestrian network data was available.

## Frontend test results
Command: `npm test`
Result: 13 test files passed, 83 tests passed.

New frontend tests:
- `src/features/routes/api.test.ts`: 4 tests for plan, get, history, and network status API calls.
- `src/features/routes/RoutePlanningPage.test.tsx`: 6 tests for rendering, map selection, profile selection, route alternatives, errors, and validation.

## Test count discrepancy
Earlier counts of 64 passed tests came from a run where `MapPage.test.tsx` could not load. The failure was caused by module-level `L.divIcon` calls in `RoutePlanningPage.tsx` during import. That made the MapPage suite report 0 tests, removing 9 MapPage tests from the count. No tests were deleted or renamed. After moving icon creation into the component body, all 13 suites and 83 tests pass.

## Duration calculation audit
Current implementation:
- `_edge_cost` starts with `distance / walking_speed` (seconds).
- Penalties for surface, stairs, ramps, incline, width, wheelchair tags, and obstructions are added to this cost.
- Dijkstra and A* use the penalized cost for path selection.
- Reported `duration_seconds` is recalculated as `total_distance / walking_speed`, so accessibility and obstruction penalties affect route choice but not the reported travel time.

Assessment:
- This is defensible because the penalties are preference weights, not measured delays.
- If travel-time realism is required, a separate delay model should be added. For example, stairs could add a fixed delay, steep inclines could reduce effective speed, and rough surfaces could add a surface delay. Obstruction penalties should remain route-selection weights unless a credible delay estimate exists.
- No application files were changed for this audit.

## Remaining limitations
- Live Overpass/OSM network access is unavailable in this environment, so end-to-end route calculation against live OSM was not verified.
- The local fixture is small and does not cover all OSM tagging variants.
- Accessibility scores and route assessments are indicative, not certifications.
- Route duration does not include penalty-derived delays.
- Phase 9 work was not started.