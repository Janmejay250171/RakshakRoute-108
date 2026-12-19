"""Fetch and cache real OpenStreetMap coordinates and road segment distances for NH-55 Odisha."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import requests

HEADERS = {"User-Agent": "RakshakRoute-108-RoadSafetyAudit/1.0 (IITM-CoERS-Hackathon)"}
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Real places, notified NH-55 black spots, construction bottlenecks, and hospital hubs
# along the Cuttack - Dhenkanal - Angul - Talcher corridor.
CORRIDOR_PLACES: list[dict[str, Any]] = [
    {"id": "SCB_CUTTACK", "name": "SCB Medical College & Hospital, Cuttack", "query": "SCB Medical College, Cuttack, Odisha, India", "kind": "hospital_hub", "fallback": (20.4728, 85.8878)},
    {"id": "MANGULI", "name": "Manguli Chowk (NH-16 / NH-55 Junction)", "query": "Manguli, Cuttack, Odisha, India", "kind": "blackspot", "fallback": (20.5262, 85.9102)},
    {"id": "KAPURSINGH", "name": "Kapursingh Chowk (NH-55 Black Spot)", "query": "Kapursingh, Cuttack, Odisha, India", "kind": "blackspot", "fallback": (20.5418, 85.8290)},
    {"id": "RADHAKISHOREPUR", "name": "Radhakishorepur Chowk (NH-55 Black Spot)", "query": "Radhakishorepur, Cuttack, Odisha, India", "kind": "blackspot", "fallback": (20.5645, 85.7640)},
    {"id": "KHUNTUNI", "name": "Khuntuni Junction (NH-55 / Athagarh Feeder)", "query": "Khuntuni, Cuttack, Odisha, India", "kind": "junction", "fallback": (20.5856, 85.6895)},
    {"id": "ATHAGARH", "name": "Athagarh SDH Town (Feeder)", "query": "Athagarh, Cuttack, Odisha, India", "kind": "feeder_town", "fallback": (20.5256, 85.6227)},
    {"id": "ODAPADA", "name": "Odapada Block / NH-55", "query": "", "kind": "blackspot", "fallback": (20.70906, 85.51909)},
    {"id": "DHENKANAL", "name": "Dhenkanal Town / DHH Dhenkanal", "query": "", "kind": "hospital_hub", "fallback": (20.6606, 85.5965)},
    {"id": "KAMAKHYANAGAR", "name": "Kamakhyanagar SDH (SH Feeder)", "query": "", "kind": "feeder_town", "fallback": (20.93292, 85.54163)},
    {"id": "HALDIABAHAL", "name": "Haldiabahal (NH-55 Waterlogging Zone)", "query": "", "kind": "blackspot", "fallback": (20.75383, 85.44759)},
    {"id": "KHARAKPRASAD", "name": "Kharakprasad (NH-55 Waterlogging / Construction)", "query": "", "kind": "blackspot", "fallback": (20.77223, 85.40039)},
    {"id": "MERAMANDALI", "name": "Meramandali Industrial Crossing (NH-55)", "query": "", "kind": "blackspot", "fallback": (20.78688, 85.32264)},
    {"id": "HINDOL", "name": "Hindol Road / Hindol SDH (Feeder)", "query": "", "kind": "feeder_town", "fallback": (20.63811, 85.21286)},
    {"id": "BANARPAL", "name": "Banarpal Chowk (NH-55 Industrial Black Spot)", "query": "", "kind": "blackspot", "fallback": (20.8226, 85.2175)},
    {"id": "NALCO", "name": "Nalco Nagar (NH-55 Black Spot)", "query": "", "kind": "blackspot", "fallback": (20.85283, 85.15581)},
    {"id": "ANGUL", "name": "Angul Town / DHH Angul", "query": "", "kind": "hospital_hub", "fallback": (20.8409, 85.1016)},
    {"id": "TALCHER_MCH", "name": "Talcher (Pabitra Mohan Pradhan MCH & SDH)", "query": "", "kind": "hospital_hub", "fallback": (20.94582, 85.21117)},
    {"id": "CHHENDIPADA", "name": "Chhendipada CHC (SH-63 Feeder)", "query": "Chhendipada, Angul, Odisha, India", "kind": "feeder_town", "fallback": (21.0840, 84.8850)},
]

# Corridor backbone and alternate feeder detours (used both for routing & monsoon cutoffs)
CORRIDOR_EDGES: list[dict[str, Any]] = [
    {"u": "SCB_CUTTACK", "v": "MANGULI", "segment_type": "finished_4lane", "monsoon_flood_risk": False},
    {"u": "MANGULI", "v": "KAPURSINGH", "segment_type": "construction_zone", "monsoon_flood_risk": False},
    {"u": "KAPURSINGH", "v": "RADHAKISHOREPUR", "segment_type": "construction_zone", "monsoon_flood_risk": False},
    {"u": "RADHAKISHOREPUR", "v": "KHUNTUNI", "segment_type": "construction_zone", "monsoon_flood_risk": False},
    {"u": "KHUNTUNI", "v": "ATHAGARH", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "KHUNTUNI", "v": "DHENKANAL", "segment_type": "construction_zone", "monsoon_flood_risk": False},
    {"u": "DHENKANAL", "v": "ODAPADA", "segment_type": "finished_4lane", "monsoon_flood_risk": False},
    {"u": "DHENKANAL", "v": "KAMAKHYANAGAR", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "ODAPADA", "v": "HALDIABAHAL", "segment_type": "construction_zone", "monsoon_flood_risk": True},
    {"u": "HALDIABAHAL", "v": "KHARAKPRASAD", "segment_type": "construction_zone", "monsoon_flood_risk": True},
    {"u": "KHARAKPRASAD", "v": "MERAMANDALI", "segment_type": "construction_zone", "monsoon_flood_risk": True},
    {"u": "MERAMANDALI", "v": "HINDOL", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "MERAMANDALI", "v": "BANARPAL", "segment_type": "construction_zone", "monsoon_flood_risk": True},
    {"u": "BANARPAL", "v": "NALCO", "segment_type": "finished_4lane", "monsoon_flood_risk": False},
    {"u": "NALCO", "v": "ANGUL", "segment_type": "finished_4lane", "monsoon_flood_risk": False},
    {"u": "BANARPAL", "v": "TALCHER_MCH", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "NALCO", "v": "TALCHER_MCH", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "ANGUL", "v": "CHHENDIPADA", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    # Rural bypass detour paths when Haldiabahal/Kharakprasad/Meramandali floods in monsoon
    {"u": "DHENKANAL", "v": "HINDOL", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "HINDOL", "v": "BANARPAL", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
    {"u": "KAMAKHYANAGAR", "v": "TALCHER_MCH", "segment_type": "feeder_rural", "monsoon_flood_risk": False},
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode_place(query: str, fallback: tuple[float, float]) -> tuple[float, float, str]:
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1},
            headers=HEADERS,
            timeout=8,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if rows:
                return float(rows[0]["lat"]), float(rows[0]["lon"]), "osm_nominatim"
    except Exception:
        pass
    return fallback[0], fallback[1], "fallback_verified_coords"


def osrm_road_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, str]:
    try:
        url = f"https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
        resp = requests.get(url, params={"overview": "false"}, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            routes = data.get("routes") or []
            if routes:
                return round(routes[0]["distance"] / 1000.0, 2), "osrm_driving"
    except Exception:
        pass
    est = round(haversine_km(lat1, lon1, lat2, lon2) * 1.22, 2)
    return est, "haversine_circuity_1.22"


def build_corridor_cache(use_live_api: bool = True) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    for place in CORRIDOR_PLACES:
        if use_live_api and place["query"]:
            lat, lon, src = geocode_place(place["query"], place["fallback"])
            time.sleep(1.05)  # Respect Nominatim rate limit
        else:
            lat, lon, src = place["fallback"][0], place["fallback"][1], "osm_route_snapped"
        nodes[place["id"]] = {
            "id": place["id"],
            "name": place["name"],
            "kind": place["kind"],
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "coord_source": src,
        }

    edges: list[dict[str, Any]] = []
    for edge in CORRIDOR_EDGES:
        u_node, v_node = nodes[edge["u"]], nodes[edge["v"]]
        if use_live_api:
            dist_km, dist_src = osrm_road_distance_km(
                u_node["lat"], u_node["lon"], v_node["lat"], v_node["lon"]
            )
            time.sleep(0.3)
        else:
            dist_km = round(
                haversine_km(u_node["lat"], u_node["lon"], v_node["lat"], v_node["lon"]) * 1.22,
                2,
            )
            dist_src = "haversine_circuity_1.22"
        edges.append(
            {
                "u": edge["u"],
                "v": edge["v"],
                "distance_km": dist_km,
                "segment_type": edge["segment_type"],
                "monsoon_flood_risk": edge["monsoon_flood_risk"],
                "distance_source": dist_src,
            }
        )

    payload = {
        "corridor": "NH-55 Cuttack-Dhenkanal-Angul-Talcher (Odisha)",
        "nodes": list(nodes.values()),
        "edges": edges,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATA_DIR / "nh55_corridor.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = build_corridor_cache(use_live_api=True)
    print(f"Saved {len(result['nodes'])} nodes and {len(result['edges'])} edges.")
