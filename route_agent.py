"""Route agent: A* shortest-time routing on the road graph (networkx).

Roads that are blocked or flooded are left out of the graph, so a plan never uses
them. When roads change, `replan` re-routes a truck that is already driving, from
its current position.
"""
from __future__ import annotations

from typing import Any

import networkx as nx

from seed_data import CIRCUITY, MAX_SPEED_KMH, haversine_km


def usable(road: dict[str, Any]) -> bool:
    return not road["blocked"] and not road["flooded"]


class RouteAgent:
    name = "route"

    def __init__(self, world: dict[str, Any]):
        self.world = world

    # ---- graph ------------------------------------------------------------
    def graph(self, avoid: set[str] | None = None) -> nx.Graph:
        g = nx.Graph()
        for rid, r in self.world["roads"].items():
            if usable(r) and not (avoid and rid in avoid):
                g.add_edge(r["a"], r["b"], rid=rid, minutes=r["km"] / r["speed"] * 60.0)
        return g

    def _coord(self, nid: str) -> tuple[float, float]:
        n = self.world["nodes"][nid]
        return n["lat"], n["lng"]

    def _heuristic(self, u: str, v: str) -> float:
        # straight line at top speed never over-estimates, so A* stays optimal
        return haversine_km(self._coord(u), self._coord(v)) / MAX_SPEED_KMH * 60.0

    def node_path(self, src: str, dst: str, avoid: set[str] | None = None) -> list[str] | None:
        if src == dst:
            return [src]
        g = self.graph(avoid)
        if src not in g or dst not in g:
            return None
        try:
            return nx.astar_path(g, src, dst, heuristic=self._heuristic, weight="minutes")
        except nx.NetworkXNoPath:
            return None

    # ---- routes -----------------------------------------------------------
    def _build(self, points: list[list[float]], nodes: list[str | None], seg_roads: list[str]) -> dict[str, Any]:
        cum, seg_min, seg_km = [0.0], [], []
        for i, rid in enumerate(seg_roads):
            road = self.world["roads"][rid]
            full = nodes[i] is not None and nodes[i + 1] is not None
            km = road["km"] if full else haversine_km(tuple(points[i]), tuple(points[i + 1])) * CIRCUITY
            seg_km.append(km)
            seg_min.append(km / road["speed"] * 60.0)
            cum.append(cum[-1] + km)
        return {
            "nodes": nodes, "points": points, "seg_roads": seg_roads,
            "cum_km": [round(c, 3) for c in cum], "seg_min": seg_min,
            "distance_km": round(cum[-1], 2), "time_min": round(sum(seg_min), 1),
            "version": 1, "rerouted": False,
        }

    def plan(self, src: str, dst: str) -> dict[str, Any] | None:
        path = self.node_path(src, dst)
        if not path or len(path) < 2:
            return None
        g_roads = {frozenset((r["a"], r["b"])): rid for rid, r in self.world["roads"].items()}
        seg = [g_roads[frozenset((path[i], path[i + 1]))] for i in range(len(path) - 1)]
        pts = [list(self._coord(n)) for n in path]
        return self._build(pts, list(path), seg)

    def distance(self, src: str, dst: str) -> float | None:
        r = self.plan(src, dst)
        return r["distance_km"] if r else None

    def describe(self, route: dict[str, Any]) -> str:
        names = [self.world["nodes"][n]["name"] for n in route["nodes"] if n]
        if len(names) <= 4:
            return " → ".join(names)
        return " → ".join([names[0], names[1], "…", names[-2], names[-1]])

    # ---- movement ---------------------------------------------------------
    @staticmethod
    def segment_at(route: dict[str, Any], progress_km: float) -> int:
        cum = route["cum_km"]
        for i in range(len(cum) - 1):
            if progress_km < cum[i + 1]:
                return i
        return max(0, len(cum) - 2)

    def position(self, route: dict[str, Any], progress_km: float) -> list[float]:
        cum, pts = route["cum_km"], route["points"]
        if progress_km <= 0:
            return list(pts[0])
        if progress_km >= cum[-1]:
            return list(pts[-1])
        i = self.segment_at(route, progress_km)
        span = cum[i + 1] - cum[i] or 1e-9
        f = (progress_km - cum[i]) / span
        return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f]

    @staticmethod
    def eta_remaining(route: dict[str, Any], progress_km: float) -> float:
        cum, mins = route["cum_km"], route["seg_min"]
        total = 0.0
        for i, m in enumerate(mins):
            seg_len = cum[i + 1] - cum[i]
            if progress_km >= cum[i + 1]:
                continue
            frac = 1.0 if progress_km <= cum[i] else (cum[i + 1] - progress_km) / (seg_len or 1e-9)
            total += m * frac
        return round(total, 1)

    def broken_ahead(self, route: dict[str, Any], progress_km: float) -> str | None:
        """First unusable road still ahead of (or under) the truck, or None."""
        start = self.segment_at(route, progress_km)
        for rid in route["seg_roads"][start:]:
            if not usable(self.world["roads"][rid]):
                return rid
        return None

    # ---- re-planning ------------------------------------------------------
    def replan(self, route: dict[str, Any], progress_km: float, dest: str) -> dict[str, Any] | None:
        """Re-route a moving truck from where it is. Returns a new route (progress restarts at 0)
        or None when no safe road exists. The truck may have to turn back if it is on a blocked road."""
        roads = self.world["roads"]
        i = self.segment_at(route, progress_km)
        cur = self.position(route, progress_km)
        cur_rid = route["seg_roads"][i]
        road = roads[cur_rid]
        next_node = route["nodes"][i + 1]
        prev_node = road["a"] if road["b"] == next_node else road["b"]

        options = []
        if usable(road):
            options.append(next_node)       # carry on to the next junction, then re-plan
        options.append(prev_node)           # or turn back to the junction it just left
        candidates = []
        for start in options:
            path = self.node_path(start, dest)
            if path is None:
                continue
            seg = [cur_rid]
            g_roads = {frozenset((r["a"], r["b"])): rid for rid, r in roads.items()}
            seg += [g_roads[frozenset((path[k], path[k + 1]))] for k in range(len(path) - 1)]
            pts = [cur] + [list(self._coord(n)) for n in path]
            nodes: list[str | None] = [None] + list(path)
            built = self._build(pts, nodes, seg)
            candidates.append(built)
        if not candidates:
            return None
        best = min(candidates, key=lambda c: c["time_min"])
        best["version"] = route["version"] + 1
        best["rerouted"] = True
        return best
