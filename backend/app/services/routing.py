from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings, get_settings
from app.services.pedestrian_network import PedGraph, PedEdge, haversine_m

MOBILITY_PROFILES = {"general", "wheelchair", "elderly", "mobility_difficulty"}


@dataclass
class RouteResult:
    node_ids: list[str]
    edges: list[PedEdge]
    distance_m: float
    cost: float
    duration_seconds: float


def _edge_cost(edge: PedEdge, profile: str, prefs: dict[str, Any],
               obstruction_penalty: float = 0.0) -> float:
    settings = get_settings()
    dist = edge.distance_m
    # base walking time cost
    speed = settings.routing_walking_speed_mps
    base = dist / max(0.1, speed)
    cost = base

    # surface penalty
    if prefs.get("prefer_smooth_surfaces", True):
        if edge.surface in {"gravel", "dirt", "sand", "grass", "earth", "mud", "pebblestone"}:
            cost += dist * 0.3
        if edge.smoothness in {"bad", "very_bad", "impassable", "rough", "horrible"}:
            cost += dist * 0.4

    # stairs
    if edge.has_stairs:
        if profile == "wheelchair":
            # hard block: infinite cost
            return float("inf")
        if prefs.get("avoid_stairs", True):
            if profile == "elderly" or profile == "mobility_difficulty":
                cost += dist * 2.0
            else:
                cost += dist * 0.8

    # ramps bonus
    if edge.has_ramp and prefs.get("prefer_ramps", True):
        cost -= min(dist * 0.1, 20.0)

    # incline
    if prefs.get("avoid_steep_inclines", True) and edge.incline:
        try:
            val = float(str(edge.incline).replace("%", "").strip())
            if abs(val) > 8:
                if profile in ("wheelchair", "elderly", "mobility_difficulty"):
                    cost += dist * 2.5
                else:
                    cost += dist * 0.6
            elif abs(val) > 5:
                cost += dist * 0.3
        except ValueError:
            pass

    # width
    if edge.width_m is not None and edge.width_m < 0.9:
        if profile in ("wheelchair",):
            cost += dist * 3.0
        else:
            cost += dist * 0.5

    # wheelchair tag
    if profile == "wheelchair" and edge.wheelchair in ("no", "limited"):
        return float("inf")
    if profile == "wheelchair" and edge.wheelchair == "yes":
        cost -= min(dist * 0.05, 10.0)

    # obstruction penalty
    if prefs.get("avoid_known_obstructions", True):
        cost += obstruction_penalty

    # distance weight for shortest optimization handled by caller via cost scaling? 
    # Keep base.

    if cost == float("inf"):
        return cost
    return max(0.1, cost)


def _heuristic(graph: PedGraph, node_id: str, goal_id: str) -> float:
    n = graph.nodes.get(node_id)
    g = graph.nodes.get(goal_id)
    if not n or not g:
        return 0.0
    return haversine_m(n.lat, n.lon, g.lat, g.lon) / 1.3  # seconds at walking speed


def dijkstra(graph: PedGraph, start: str, goal: str, profile: str, prefs: dict[str, Any],
             obstruction_penalties: dict[str, float] | None = None) -> RouteResult | None:
    if start not in graph.nodes or goal not in graph.nodes:
        return None
    obs = obstruction_penalties or {}
    dist: dict[str, float] = {start: 0.0}
    prev: dict[str, tuple[str, PedEdge] | None] = {start: None}
    pq: list[tuple[float, str]] = [(0.0, start)]
    visited: set[str] = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == goal:
            break
        for e in graph.adjacency.get(u, []):
            if e.to_node in visited:
                continue
            pen = obs.get(e.id, 0.0)
            w = _edge_cost(e, profile, prefs, pen)
            if w == float("inf"):
                continue
            nd = d + w
            if nd < dist.get(e.to_node, float("inf")):
                dist[e.to_node] = nd
                prev[e.to_node] = (u, e)
                heapq.heappush(pq, (nd, e.to_node))
    if goal not in prev:
        return None
    # reconstruct
    node_ids: list[str] = []
    edges: list[PedEdge] = []
    cur = goal
    while cur != start:
        p = prev.get(cur)
        if p is None:
            return None
        pu, e = p
        node_ids.append(cur)
        edges.append(e)
        cur = pu
    node_ids.append(start)
    node_ids.reverse()
    edges.reverse()
    total_dist = sum(e.distance_m for e in edges)
    total_cost = dist.get(goal, 0.0)
    duration = total_cost  # cost is in seconds-ish
    # recompute duration as distance/speed for reporting
    duration = total_dist / get_settings().routing_walking_speed_mps
    return RouteResult(node_ids=node_ids, edges=edges, distance_m=total_dist,
                      cost=total_cost, duration_seconds=duration)


def astar(graph: PedGraph, start: str, goal: str, profile: str, prefs: dict[str, Any],
          obstruction_penalties: dict[str, float] | None = None) -> RouteResult | None:
    if start not in graph.nodes or goal not in graph.nodes:
        return None
    obs = obstruction_penalties or {}
    g_score: dict[str, float] = {start: 0.0}
    came_from: dict[str, tuple[str, PedEdge]] = {}
    pq: list[tuple[float, str]] = [(0.0, start)]
    visited: set[str] = set()
    while pq:
        _, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == goal:
            break
        for e in graph.adjacency.get(u, []):
            if e.to_node in visited:
                continue
            pen = obs.get(e.id, 0.0)
            w = _edge_cost(e, profile, prefs, pen)
            if w == float("inf"):
                continue
            tentative = g_score[u] + w
            if tentative < g_score.get(e.to_node, float("inf")):
                g_score[e.to_node] = tentative
                came_from[e.to_node] = (u, e)
                f = tentative + _heuristic(graph, e.to_node, goal)
                heapq.heappush(pq, (f, e.to_node))
    if goal not in came_from and goal != start:
        return None
    # reconstruct
    node_ids: list[str] = [goal]
    edges: list[PedEdge] = []
    cur = goal
    while cur != start:
        if cur not in came_from:
            return None
        pu, e = came_from[cur]
        edges.append(e)
        cur = pu
        node_ids.append(cur)
    node_ids.reverse()
    edges.reverse()
    total_dist = sum(e.distance_m for e in edges)
    duration = total_dist / get_settings().routing_walking_speed_mps
    return RouteResult(node_ids=node_ids, edges=edges, distance_m=total_dist,
                      cost=g_score.get(goal, 0.0), duration_seconds=duration)