"""Seed data and the in-memory world model for ReliefLink (Hyderabad, India).

The world is rebuilt from scratch on every reset. Settings (district, number of
trucks / shelters, weather mode) decide which parts of the seed are used.
"""
from __future__ import annotations

import copy
import math
import random
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "district": "All Hyderabad",
    "trucks": 6,
    "shelters": 5,
    "weather_mode": "live",   # "live" (Open-Meteo, falls back automatically) or "simulated"
    "sim_speed": 20,          # demo speed: 1 real second = N simulated seconds of driving
}

DISTRICTS = ["All Hyderabad", "Old City & Musi", "Secunderabad & Hussain Sagar", "Kukatpally & West"]

# --- risk levels -----------------------------------------------------------
RISK_ORDER = ["low", "medium", "high", "critical"]
RISK_LABEL = {"low": "Low", "medium": "Medium", "high": "High", "critical": "Critical"}


def risk_for_rain(mm_per_hr: float) -> str:
    if mm_per_hr < 8:
        return "low"
    if mm_per_hr < 20:
        return "medium"
    if mm_per_hr < 45:
        return "high"
    return "critical"


# --- geography -------------------------------------------------------------
def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# id -> (name, lat, lng, kind)
NODES: dict[str, tuple[str, float, float, str]] = {
    "W1": ("Secunderabad Central Depot", 17.4399, 78.4983, "warehouse"),
    "W2": ("Gachibowli Logistics Hub", 17.4401, 78.3489, "warehouse"),
    "W3": ("LB Nagar Relief Store", 17.3457, 78.5522, "warehouse"),
    "S1": ("Chaderghat Community Hall", 17.3753, 78.5000, "shelter"),
    "S2": ("Amberpet Government School", 17.3950, 78.5190, "shelter"),
    "S3": ("Khairatabad Primary School", 17.4140, 78.4620, "shelter"),
    "S4": ("KPHB Community Centre", 17.4948, 78.3996, "shelter"),
    "S5": ("Charminar Relief Camp", 17.3616, 78.4747, "shelter"),
    "J1": ("Paradise Circle", 17.4416, 78.4866, "junction"),
    "J2": ("Begumpet", 17.4440, 78.4676, "junction"),
    "J3": ("Ameerpet", 17.4375, 78.4483, "junction"),
    "J4": ("Panjagutta", 17.4260, 78.4510, "junction"),
    "J5": ("Jubilee Hills Check Post", 17.4326, 78.4071, "junction"),
    "J6": ("Madhapur", 17.4486, 78.3908, "junction"),
    "J7": ("HITEC City", 17.4435, 78.3772, "junction"),
    "J8": ("Mehdipatnam", 17.3950, 78.4390, "junction"),
    "J9": ("Koti", 17.3850, 78.4800, "junction"),
    "J10": ("Dilsukhnagar", 17.3688, 78.5247, "junction"),
    "J11": ("Uppal", 17.4058, 78.5591, "junction"),
    "J12": ("Tarnaka", 17.4270, 78.5330, "junction"),
    "J13": ("Malakpet", 17.3750, 78.5160, "junction"),
    "J14": ("Nampally", 17.3920, 78.4690, "junction"),
    "J15": ("Lakdikapul", 17.4040, 78.4630, "junction"),
    "J16": ("Tolichowki", 17.4020, 78.4120, "junction"),
    "J17": ("Kukatpally Y Junction", 17.4849, 78.4138, "junction"),
}

# (a, b, name, class, low_lying)
_ROADS = [
    ("W1", "J1", "Secunderabad - Paradise Road", "arterial", False),
    ("J1", "J2", "SP Road", "arterial", False),
    ("J2", "J3", "Begumpet - Ameerpet Road", "arterial", False),
    ("J3", "J4", "Ameerpet - Panjagutta Road", "arterial", False),
    ("J4", "S3", "Panjagutta - Khairatabad Road", "local", True),
    ("S3", "J15", "Khairatabad - Lakdikapul Road", "local", True),
    ("J1", "J15", "Tank Bund Road", "arterial", True),
    ("J15", "J14", "Lakdikapul - Nampally Road", "arterial", False),
    ("J14", "J9", "Nampally - Koti Road", "arterial", True),
    ("J14", "J8", "Nampally - Mehdipatnam Road", "arterial", False),
    ("J9", "S1", "Koti - Chaderghat Road", "local", True),
    ("S1", "J13", "Chaderghat - Malakpet Road", "local", True),
    ("J13", "J10", "Malakpet - Dilsukhnagar Road", "arterial", True),
    ("J10", "W3", "Dilsukhnagar - LB Nagar Road", "highway", False),
    ("J9", "S5", "Koti - Charminar Road", "arterial", True),
    ("S5", "J13", "Charminar - Malakpet Road", "local", True),
    ("S5", "J10", "Charminar - Dilsukhnagar Road", "arterial", True),
    ("J1", "J12", "Paradise - Tarnaka Road", "arterial", False),
    ("J12", "S2", "Tarnaka - Amberpet Road", "local", True),
    ("S2", "J13", "Amberpet - Malakpet Road", "local", True),
    ("S2", "J9", "Amberpet - Koti Road", "arterial", True),
    ("J12", "J11", "Tarnaka - Uppal Road", "arterial", False),
    ("J11", "J10", "Uppal - Dilsukhnagar (NH65)", "highway", False),
    ("J4", "J5", "Panjagutta - Jubilee Hills Road", "arterial", False),
    ("J5", "J6", "Jubilee Hills - Madhapur Road", "arterial", False),
    ("J6", "J7", "Madhapur - HITEC City Road", "arterial", False),
    ("J7", "W2", "HITEC City - Gachibowli Road", "highway", False),
    ("J5", "J16", "Jubilee Hills - Tolichowki Road", "local", False),
    ("J16", "J8", "Tolichowki - Mehdipatnam Road", "arterial", False),
    ("J16", "W2", "Tolichowki - Gachibowli Road", "arterial", False),
    ("J6", "J17", "Madhapur - Kukatpally Road", "arterial", False),
    ("J17", "S4", "Kukatpally - KPHB Road", "local", True),
    ("J17", "J3", "Kukatpally - Ameerpet Road", "arterial", False),
    ("J8", "J4", "Mehdipatnam - Panjagutta Road", "arterial", False),
    ("J5", "J3", "Jubilee Hills - Ameerpet Road", "local", False),
    ("J2", "J4", "Begumpet - Panjagutta Link", "local", False),
]

SPEED_KMH = {"highway": 50.0, "arterial": 35.0, "local": 25.0}
MAX_SPEED_KMH = 50.0
# Real roads are curvier than straight lines between junctions.
CIRCUITY = 1.25

# id, name, centre, radius_m, baseline rain (simulated, mm/h), storm rain (flood scenario, mm/h)
_ZONES = [
    ("Z1", "Musi River Basin", (17.3780, 78.4950), 2900, 1.2, 62.0),
    ("Z2", "Hussain Sagar Catchment", (17.4200, 78.4700), 2200, 0.8, 31.0),
    ("Z3", "Kukatpally Nala", (17.4900, 78.4050), 2600, 0.5, 14.0),
    ("Z4", "Amberpet-Tarnaka Lowlands", (17.4050, 78.5250), 2300, 1.0, 38.0),
    ("Z5", "Old City Lowlands", (17.3616, 78.4747), 1800, 1.5, 55.0),
]

# shelter id -> (zone, district, people)
_SHELTER_META = {
    "S1": ("Z1", "Old City & Musi", 450),
    "S5": ("Z5", "Old City & Musi", 520),
    "S3": ("Z2", "Secunderabad & Hussain Sagar", 380),
    "S2": ("Z4", "Secunderabad & Hussain Sagar", 320),
    "S4": ("Z3", "Kukatpally & West", 260),
}
_SHELTER_ORDER = ["S1", "S3", "S5", "S2", "S4"]

# Per person targets
WATER_L, FOOD_PACKS = 3, 1
MEDICINE_PER_PERSON = 1 / 30
UNIT_KG = {"water": 1.0, "food": 1.0, "medicine": 2.0}

_WAREHOUSES = {
    "W1": {"water": 9000, "food": 4200, "medicine": 150},
    "W2": {"water": 7000, "food": 3000, "medicine": 120},
    # LB Nagar is nearest to the Old City but is short of medicine: a nice story for the Inventory agent.
    "W3": {"water": 5000, "food": 2500, "medicine": 14},
}

# id, name, depot, type, capacity_kg, fuel_pct
_VEHICLES = [
    ("V1", "Truck T-01", "W1", "Large truck", 5000, 92),
    ("V2", "Truck T-02", "W2", "Large truck", 5000, 85),
    ("V3", "Truck T-03", "W3", "Medium truck", 3000, 64),
    ("V4", "Truck T-04", "W1", "Medium truck", 3000, 78),
    ("V5", "Van T-05", "W2", "Light van", 1500, 100),
    ("V6", "Van T-06", "W3", "Light van", 1500, 88),
]
TANK_RANGE_KM = 350.0


def circle_polygon(centre: tuple[float, float], radius_m: float, seed: int, n: int = 22) -> list[list[float]]:
    """Slightly irregular polygon so flood zones look natural."""
    rnd = random.Random(seed)
    pts = []
    for i in range(n):
        ang = 2 * math.pi * i / n
        r = radius_m * (0.85 + 0.25 * rnd.random())
        dlat = (r * math.cos(ang)) / 111320.0
        dlng = (r * math.sin(ang)) / (111320.0 * math.cos(math.radians(centre[0])))
        pts.append([round(centre[0] + dlat, 6), round(centre[1] + dlng, 6)])
    return pts


def build_world(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a fresh world dict for the given settings."""
    s = {**DEFAULT_SETTINGS, **(settings or {})}

    nodes = {
        nid: {"id": nid, "name": n[0], "lat": n[1], "lng": n[2], "kind": n[3]}
        for nid, n in NODES.items()
    }

    roads: dict[str, dict[str, Any]] = {}
    for i, (a, b, name, cls, low) in enumerate(_ROADS, start=1):
        rid = f"R{i:02d}"
        pa, pb = (nodes[a]["lat"], nodes[a]["lng"]), (nodes[b]["lat"], nodes[b]["lng"])
        km = round(haversine_km(pa, pb) * CIRCUITY, 2)
        roads[rid] = {
            "id": rid, "a": a, "b": b, "name": name, "class": cls, "low_lying": low,
            "km": km, "speed": SPEED_KMH[cls],
            "mid": [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2],
            "blocked": False, "flooded": False,
        }

    zones: dict[str, dict[str, Any]] = {}
    for i, (zid, name, c, rad, base, storm) in enumerate(_ZONES):
        zones[zid] = {
            "id": zid, "name": name, "center": list(c), "radius_m": rad,
            "polygon": circle_polygon(c, rad, seed=i + 7),
            "base_rain": base, "storm_rain": storm,
            "rain": base, "live_rain": None, "risk": risk_for_rain(base),
        }

    # shelters
    district = s["district"]
    chosen = [sid for sid in _SHELTER_ORDER if district == "All Hyderabad" or _SHELTER_META[sid][1] == district]
    chosen = chosen[: max(1, int(s["shelters"]))]
    rnd = random.Random(42)
    shelters: dict[str, dict[str, Any]] = {}
    for sid in chosen:
        zone, dist, people = _SHELTER_META[sid]
        target = {
            "water": people * WATER_L,
            "food": people * FOOD_PACKS,
            "medicine": max(1, math.ceil(people * MEDICINE_PER_PERSON)),
        }
        stock = {
            "water": int(target["water"] * rnd.uniform(0.10, 0.22)),
            "food": int(target["food"] * rnd.uniform(0.10, 0.22)),
            "medicine": int(target["medicine"] * rnd.uniform(0.05, 0.2)),
        }
        shelters[sid] = {
            "id": sid, "name": nodes[sid]["name"], "zone": zone, "district": dist,
            "people": people, "target": target, "stock": stock,
        }

    warehouses = {
        wid: {"id": wid, "name": nodes[wid]["name"], "stock": dict(st), "initial": dict(st)}
        for wid, st in _WAREHOUSES.items()
    }

    vehicles = {}
    for vid, name, depot, vtype, cap, fuel in _VEHICLES[: max(1, int(s["trucks"]))]:
        vehicles[vid] = {
            "id": vid, "name": name, "depot": depot, "type": vtype, "capacity_kg": cap,
            "fuel_pct": fuel, "status": "available", "order_id": None,
        }

    return {
        "settings": s,
        "nodes": nodes, "roads": roads, "zones": zones,
        "shelters": shelters, "warehouses": warehouses, "vehicles": vehicles,
    }


def clone_world(w: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(w)
