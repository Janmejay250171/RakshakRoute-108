"""Offline NH-55 corridor road graph, construction-zone speed modeling, and monsoon cutoff router."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx

from src.config import CorridorSpeedProfile, DEFAULT_SPEEDS, TimeOfDay, WeatherCondition

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class CorridorGraph:
    """Weighted undirected road network for NH-55 Cuttack-Dhenkanal-Angul-Talcher."""

    def __init__(
        self,
        corridor_path: Path | None = None,
        speeds: CorridorSpeedProfile = DEFAULT_SPEEDS,
    ) -> None:
        self.path = corridor_path or (DATA_DIR / "nh55_corridor.json")
        self.speeds = speeds
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.corridor_name: str = raw["corridor"]
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in raw["nodes"]}
        self.edges: list[dict[str, Any]] = raw["edges"]
        self._graph_cache: dict[tuple[TimeOfDay, WeatherCondition, bool], nx.Graph] = {}
        self._route_cache: dict[tuple[str, str, TimeOfDay, WeatherCondition], dict[str, Any]] = {}

    def _edge_speed_kmh(
        self,
        segment_type: str,
        time_of_day: TimeOfDay,
        weather: WeatherCondition,
    ) -> float:
        is_night = time_of_day == TimeOfDay.NIGHT_2AM
        if segment_type == "finished_4lane":
            base = self.speeds.finished_4lane_night_kmh if is_night else self.speeds.finished_4lane_day_kmh
        elif segment_type == "construction_zone":
            base = self.speeds.construction_zone_night_kmh if is_night else self.speeds.construction_zone_day_kmh
        else:
            base = self.speeds.feeder_rural_night_kmh if is_night else self.speeds.feeder_rural_day_kmh

        if weather in (WeatherCondition.MONSOON_RAIN, WeatherCondition.MONSOON_CUTOFF):
            base *= self.speeds.monsoon_speed_multiplier
        return max(base, 8.0)

    def build_graph(
        self,
        time_of_day: TimeOfDay,
        weather: WeatherCondition,
        cut_flood_links: bool = False,
    ) -> nx.Graph:
        cache_key = (time_of_day, weather, cut_flood_links)
        if cache_key in self._graph_cache:
            return self._graph_cache[cache_key]

        g = nx.Graph()
        for node_id, meta in self.nodes.items():
            g.add_node(node_id, **meta)

        for edge in self.edges:
            if cut_flood_links and edge.get("monsoon_flood_risk"):
                continue
            speed = self._edge_speed_kmh(edge["segment_type"], time_of_day, weather)
            travel_min = (float(edge["distance_km"]) / speed) * 60.0
            g.add_edge(
                edge["u"],
                edge["v"],
                distance_km=float(edge["distance_km"]),
                segment_type=edge["segment_type"],
                monsoon_flood_risk=bool(edge.get("monsoon_flood_risk", False)),
                speed_kmh=round(speed, 1),
                travel_min=round(travel_min, 2),
            )
        self._graph_cache[cache_key] = g
        return g

    def shortest_route(
        self,
        origin_node: str,
        dest_node: str,
        time_of_day: TimeOfDay,
        weather: WeatherCondition,
    ) -> dict[str, Any]:
        """Compute minimum-time path, falling back with explicit cutoff penalty if disconnected."""
        r_key = (origin_node, dest_node, time_of_day, weather)
        if r_key in self._route_cache:
            return self._route_cache[r_key]

        cut_flood = weather == WeatherCondition.MONSOON_CUTOFF
        g = self.build_graph(time_of_day=time_of_day, weather=weather, cut_flood_links=cut_flood)

        flood_detour_used = False
        cutoff_penalty = 0.0
        try:
            path = nx.shortest_path(g, origin_node, dest_node, weight="travel_min")
        except nx.NetworkXNoPath:
            # Fallback to flooded link traversal with explicit waterlogging delay penalty
            g_full = self.build_graph(time_of_day=time_of_day, weather=weather, cut_flood_links=False)
            path = nx.shortest_path(g_full, origin_node, dest_node, weight="travel_min")
            g = g_full
            flood_detour_used = True
            cutoff_penalty = self.speeds.monsoon_cutoff_penalty_min

        if cut_flood and not flood_detour_used and len(path) > 1:
            # Check if detour diverged from dry path
            g_dry = self.build_graph(time_of_day=time_of_day, weather=WeatherCondition.MONSOON_RAIN, cut_flood_links=False)
            dry_path = nx.shortest_path(g_dry, origin_node, dest_node, weight="travel_min")
            if dry_path != path:
                flood_detour_used = True

        total_km = 0.0
        total_min = cutoff_penalty
        segments = []
        for u, v in zip(path[:-1], path[1:]):
            edata = g[u][v]
            total_km += edata["distance_km"]
            total_min += edata["travel_min"]
            segments.append(
                {
                    "from": u,
                    "to": v,
                    "distance_km": edata["distance_km"],
                    "segment_type": edata["segment_type"],
                    "speed_kmh": edata["speed_kmh"],
                    "travel_min": edata["travel_min"],
                }
            )

        res = {
            "origin": origin_node,
            "destination": dest_node,
            "path": path,
            "distance_km": round(total_km, 2),
            "travel_min": round(total_min, 2),
            "flood_detour_used": flood_detour_used,
            "segments": segments,
        }
        self._route_cache[r_key] = res
        return res
