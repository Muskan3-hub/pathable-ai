from __future__ import annotations

import json
import math
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models import ObstructionReport, RoutePlan
from app.models.enums import VerificationStatus
from app.schemas.route import RouteAlternative, RoutePlanRequest, RoutePlanResponse, RouteSegment
from app.services import accessibility as acc_service
from app.services import reports as report_service
from app.services import trust as trust_service
from app.services.pedestrian_network import PedGraph, get_pedestrian_network_service, haversine_m
from app.services.routing import MOBILITY_PROFILES, RouteResult, astar, dijkstra

WALKING_SPEED = 1.3


def _nearest_node(graph: PedGraph, lat: float, lon: float) -> str | None:
    best = None
    best_d = float("inf")
    for nid, n in graph.nodes.items():
        d = haversine_m(lat, lon, n.lat, n.lon)
        if d < best_d:
            best_d = d
            best = nid
    if best is None or best_d > 500:
        return None
    return best


def _bbox_for_points(lat1, lon1, lat2, lon2, pad=0.02) -> tuple[float, float, float, float]:
    min_lat = min(lat1, lat2) - pad
    max_lat = max(lat1, lat2) + pad
    min_lon = min(lon1, lon2) - pad
    max_lon = max(lon1, lon2) + pad
    return (min_lon, min_lat, max_lon, max_lat)


def _obstruction_penalties(graph: PedGraph, reports: list[ObstructionReport],
                          now: datetime, settings: Settings) -> dict[str, float]:
    penalties: dict[str, float] = {}
    # map edge midpoint to reports
    for e in graph.edges:
        # find midpoint node coords
        # edge id may be synthetic; find nodes
        a = graph.nodes.get(e.from_node)
        b = graph.nodes.get(e.to_node)
        if not a or not b:
            continue
        mid_lat = (a.lat + b.lat) / 2
        mid_lon = (a.lon + b.lon) / 2
        pen = 0.0
        for r in reports:
            st = report_service.effective_status(r, now)
            if st not in (VerificationStatus.PENDING, VerificationStatus.VERIFIED):
                continue
            # distance from midpoint to report
            rlat = float(r.location.latitude) if hasattr(r.location, "latitude") else None
            rlon = float(r.location.longitude) if hasattr(r.location, "longitude") else None
            if rlat is None:
                # try WKT-ish
                try:
                    rlat = float(str(r.location).split("(")[-1].split()[1].rstrip(")"))
                    rlon = float(str(r.location).split("(")[-1].split()[0])
                except Exception:
                    continue
            d = haversine_m(mid_lat, mid_lon, rlat, rlon)
            if d <= settings.routing_obstruction_influence_radius_m:
                sev = {"low": 10, "medium": 25, "high": 60, "critical": 120}.get(r.severity, 25)
                weight = 1.0 if st == VerificationStatus.VERIFIED else 0.35
                # freshness
                age = (now - r.created_at).total_seconds() / 86400.0
                fresh = max(0.2, 1.0 - (age / max(1, settings.verification_validity_days)) * 0.8)
                cred = trust_service.compute_credibility(r, now=now, duplicate_count=0, settings=settings).score
                cred_factor = max(0.3, cred / 100.0)
                pen += sev * weight * fresh * cred_factor
        if pen > 0:
            penalties[e.id] = pen
    return penalties


def _edge_to_segment(seq: int, e) -> RouteSegment:
    a_node = None  # filled by caller? We'll pass coords separately
    return RouteSegment(
        sequence=seq,
        from_node=e.from_node,
        to_node=e.to_node,
        distance_m=round(e.distance_m, 2),
        duration_seconds=round(e.distance_m / WALKING_SPEED, 2),
        geometry=[],  # filled later
        highway=e.highway,
        surface=e.surface,
        smoothness=e.smoothness,
        width_m=e.width_m,
        incline=e.incline,
        has_stairs=e.has_stairs,
        has_ramp=e.has_ramp,
        wheelchair_accessible=(e.wheelchair != "no" and e.wheelchair != "limited") if e.wheelchair else None,
        obstruction_penalty=0.0,
        cost=round(e.distance_m, 2),
    )


def _build_geometry(graph: PedGraph, node_ids: list[str]) -> list[list[float]]:
    coords = []
    for nid in node_ids:
        n = graph.nodes.get(nid)
        if n:
            coords.append([n.lon, n.lat])
    return coords


def _result_to_alternative(label: str, optimization: str, result: RouteResult,
                           graph: PedGraph, reports: list, unknown_factors: list[str],
                           warnings: list[str], acc_score, conf_score, classification) -> RouteAlternative:
    segs = []
    for i, e in enumerate(result.edges):
        a = graph.nodes.get(e.from_node)
        b = graph.nodes.get(e.to_node)
        geom = []
        if a:
            geom.append([a.lon, a.lat])
        if b:
            geom.append([b.lon, b.lat])
        segs.append(RouteSegment(
            sequence=i + 1,
            from_node=e.from_node,
            to_node=e.to_node,
            distance_m=round(e.distance_m, 2),
            duration_seconds=round(e.distance_m / WALKING_SPEED, 2),
            geometry=geom,
            highway=e.highway,
            surface=e.surface,
            smoothness=e.smoothness,
            width_m=e.width_m,
            incline=e.incline,
            has_stairs=e.has_stairs,
            has_ramp=e.has_ramp,
            wheelchair_accessible=(e.wheelchair != "no" and e.wheelchair != "limited") if e.wheelchair else None,
            obstruction_penalty=0.0,
            cost=round(e.distance_m, 2),
        ))
    geom_coords = _build_geometry(graph, result.node_ids)
    geojson = {"type": "LineString", "coordinates": geom_coords}
    known_obs = []
    for r in reports:
        known_obs.append({
            "id": str(r.id),
            "category": r.category.name if r.category else "Unknown",
            "severity": r.severity,
            "status": r.status if hasattr(r, "status") else "pending",
        })
    return RouteAlternative(
        label=label,
        optimization=optimization,
        distance_m=round(result.distance_m, 2),
        duration_seconds=round(result.duration_seconds, 2),
        accessibility_score=acc_score,
        confidence_score=conf_score,
        classification=classification,
        geometry=geojson,
        segments=segs,
        known_obstacles=known_obs[:20],
        unknown_factors=unknown_factors,
        warnings=warnings,
        explanation=f"{label} route selected.",
    )


async def plan_route(session: AsyncSession, user_id: uuid.UUID, req: RoutePlanRequest) -> RoutePlanResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    graph_svc = get_pedestrian_network_service()
    bbox = _bbox_for_points(req.origin_latitude, req.origin_longitude,
                            req.destination_latitude, req.destination_longitude)
    graph = await graph_svc.get_network(bbox)

    warnings: list[str] = []
    if graph.error:
        warnings.append(f"Pedestrian network unavailable: {graph.error}")
    if graph.node_count() == 0:
        # persist failed
        plan = RoutePlan(
            user_id=user_id,
            origin_latitude=req.origin_latitude,
            origin_longitude=req.origin_longitude,
            destination_latitude=req.destination_latitude,
            destination_longitude=req.destination_longitude,
            mobility_profile=req.mobility_profile,
            preferences=req.preferences.model_dump(),
            optimization=req.optimization,
            data_source=graph.source,
            status="failed",
            error_detail="No pedestrian network data available for this area.",
            warnings=(
                [f"Pedestrian network unavailable: {graph.error}"]
                if graph.error
                else ["No pedestrian network data available for this area."]
            ),
        )
        session.add(plan)
        await session.commit()
        await session.refresh(plan)
        raise ValueError("No pedestrian network data available for this area.")

    start_node = _nearest_node(graph, req.origin_latitude, req.origin_longitude)
    goal_node = _nearest_node(graph, req.destination_latitude, req.destination_longitude)
    if start_node is None or goal_node is None:
        plan = RoutePlan(
            user_id=user_id,
            origin_latitude=req.origin_latitude,
            origin_longitude=req.origin_longitude,
            destination_latitude=req.destination_latitude,
            destination_longitude=req.destination_longitude,
            mobility_profile=req.mobility_profile,
            preferences=req.preferences.model_dump(),
            optimization=req.optimization,
            data_source=graph.source,
            status="failed",
            error_detail="Could not snap origin or destination to the pedestrian network.",
        )
        session.add(plan)
        await session.commit()
        await session.refresh(plan)
        raise ValueError("Could not snap origin or destination to the pedestrian network.")

    # reports in bbox
    reports = await _reports_in_bbox_route(session, bbox, now)
    prefs = req.preferences.model_dump()
    obs_penalties = _obstruction_penalties(graph, reports, now, settings)

    profile = req.mobility_profile if req.mobility_profile in MOBILITY_PROFILES else "general"

    # run algorithms for alternatives
    results: list[tuple[str, str, RouteResult]] = []
    # shortest (distance) - dijkstra
    r_short = dijkstra(graph, start_node, goal_node, profile, {**prefs, "avoid_known_obstructions": False}, obs_penalties)
    if r_short:
        results.append(("Shortest", "shortest", r_short))
    # fastest (time) - astar
    r_fast = astar(graph, start_node, goal_node, profile, prefs, obs_penalties)
    if r_fast:
        results.append(("Fastest", "fastest", r_fast))
    # accessible - astar with stronger accessibility weights
    acc_prefs = {**prefs, "avoid_stairs": True, "prefer_ramps": True, "avoid_steep_inclines": True,
                 "prefer_smooth_surfaces": True, "avoid_known_obstructions": True}
    r_acc = astar(graph, start_node, goal_node, profile, acc_prefs, obs_penalties)
    if r_acc:
        results.append(("Most accessible", "accessible", r_acc))

    # dedupe identical node sequences
    seen = set()
    unique = []
    for label, opt, r in results:
        key = tuple(r.node_ids)
        if key in seen:
            continue
        seen.add(key)
        unique.append((label, opt, r))
    results = unique

    if not results:
        plan = RoutePlan(
            user_id=user_id,
            origin_latitude=req.origin_latitude,
            origin_longitude=req.origin_longitude,
            destination_latitude=req.destination_latitude,
            destination_longitude=req.destination_longitude,
            mobility_profile=profile,
            preferences=prefs,
            optimization=req.optimization,
            data_source=graph.source,
            status="failed",
            error_detail="No route found between origin and destination.",
        )
        session.add(plan)
        await session.commit()
        await session.refresh(plan)
        raise ValueError("No route found between origin and destination.")

    # accessibility assessment for primary route midpoint
    primary = results[0][2]
    mid_idx = len(primary.node_ids) // 2
    mid_node = graph.nodes.get(primary.node_ids[mid_idx]) if primary.node_ids else None
    mid_lat = mid_node.lat if mid_node else (req.origin_latitude + req.destination_latitude) / 2
    mid_lon = mid_node.lon if mid_node else (req.origin_longitude + req.destination_longitude) / 2
    radius = max(100, min(settings.accessibility_max_radius_m, int(primary.distance_m / 2) + 100))
    try:
        assessment = await acc_service.assess(session, mid_lat, mid_lon, radius_m=radius)
        acc_score = assessment.accessibility_score
        conf_score = assessment.confidence_score
        classification = assessment.classification
        unknown_factors = assessment.unknown_factors
    except Exception:
        acc_score = None
        conf_score = None
        classification = None
        unknown_factors = ["Accessibility assessment unavailable."]

    # known obstacles along route (reports within influence radius)
    known_obstacles = []
    for r in reports:
        st = report_service.effective_status(r, now)
        if st in (VerificationStatus.PENDING, VerificationStatus.VERIFIED):
            known_obstacles.append({
                "id": str(r.id),
                "category": r.category.name if r.category else "Unknown",
                "severity": r.severity,
                "status": st.value,
                "created_at": r.created_at.isoformat(),
            })

    # unknown factors note if OSM unavailable
    if graph.error:
        unknown_factors = list(unknown_factors) + ["Pedestrian network data incomplete or unavailable."]

    # build alternatives
    alternatives: list[RouteAlternative] = []
    for label, opt, r in results[:settings.routing_max_alternatives]:
        alt_acc = acc_score if opt == "accessible" else acc_score
        alt = _result_to_alternative(label, opt, r, graph, reports, unknown_factors, warnings, alt_acc, conf_score, classification)
        alternatives.append(alt)

    primary_result = results[0][2]
    primary_alt = alternatives[0]
    # ensure primary geometry matches
    primary_geojson = {"type": "LineString", "coordinates": _build_geometry(graph, primary_result.node_ids)}

    # segments for primary
    primary_segments = primary_alt.segments

    route_id = uuid.uuid4()
    plan = RoutePlan(
        id=route_id,
        user_id=user_id,
        origin_latitude=req.origin_latitude,
        origin_longitude=req.origin_longitude,
        destination_latitude=req.destination_latitude,
        destination_longitude=req.destination_longitude,
        mobility_profile=profile,
        preferences=prefs,
        optimization=req.optimization,
        data_source=graph.source,
        distance_m=primary_result.distance_m,
        duration_seconds=primary_result.duration_seconds,
        accessibility_score=acc_score,
        confidence_score=conf_score,
        classification=classification,
        route_geojson=primary_geojson,
        segments=[s.model_dump() for s in primary_segments],
        alternatives=[a.model_dump() for a in alternatives],
        warnings=warnings,
        unknown_factors=unknown_factors,
        known_obstacles=known_obstacles,
        status="completed",
    )
    session.add(plan)
    await session.commit()

    return RoutePlanResponse(
        route_id=str(route_id),
        status="completed",
        origin={"latitude": req.origin_latitude, "longitude": req.origin_longitude},
        destination={"latitude": req.destination_latitude, "longitude": req.destination_longitude},
        mobility_profile=profile,
        optimization=req.optimization,
        data_source=graph.source,
        retrieved_at=graph.retrieved_at.isoformat(),
        distance_m=round(primary_result.distance_m, 2),
        duration_seconds=round(primary_result.duration_seconds, 2),
        accessibility_score=acc_score,
        confidence_score=conf_score,
        classification=classification,
        geometry=primary_geojson,
        segments=primary_segments,
        alternatives=alternatives,
        known_obstacles=known_obstacles,
        unknown_factors=unknown_factors,
        warnings=warnings,
        explanation="Route planned using pedestrian network data.",
    )


async def _reports_in_bbox_route(session, bbox, now):
    from app.services.accessibility import _reports_in_bbox
    return await _reports_in_bbox(session, bbox, now)


async def get_route(session, route_id, user_id):
    result = await session.execute(
        select(RoutePlan).where(RoutePlan.id == route_id, RoutePlan.user_id == user_id)
    )
    plan = result.scalar_one_or_none()
    if plan is None:
        return None
    return plan


async def list_history(session, user_id, limit=20):
    result = await session.execute(
        select(RoutePlan).where(RoutePlan.user_id == user_id).order_by(RoutePlan.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def network_status():
    svc = get_pedestrian_network_service()
    return svc.network_status()