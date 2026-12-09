"""Hazard agent: rainfall and flood risk per zone, and which roads are unsafe.

Weather comes from Open-Meteo (no key). If the request fails, or the user chose
simulated weather, it falls back to simulated rainfall and says so (the UI shows
a "Simulated weather" badge). The "flood scenario" adds a storm on top.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from typing import Any

from event_bus import EventBus
from seed_data import RISK_LABEL, RISK_ORDER, haversine_km, risk_for_rain

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"


def _fetch_open_meteo(coords: list[tuple[float, float]]) -> list[float]:
    lat = ",".join(f"{c[0]:.4f}" for c in coords)
    lng = ",".join(f"{c[1]:.4f}" for c in coords)
    url = f"{OPEN_METEO}?latitude={lat}&longitude={lng}&current=precipitation&timezone=auto"
    req = urllib.request.Request(url, headers={"User-Agent": "relieflink-demo"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read().decode())
    if isinstance(data, dict):
        data = [data]
    return [float(d["current"]["precipitation"]) for d in data]


class HazardAgent:
    name = "hazard"

    def __init__(self, world: dict[str, Any], bus: EventBus):
        self.world = world
        self.bus = bus
        self.storm = False
        self.source = "simulated"      # what the badge shows: "live" or "simulated"
        self.updated_at: float | None = None
        self.fallback_reason = ""
        self._announced_fallback = False

    # ---- weather ----------------------------------------------------------
    async def refresh_weather(self) -> None:
        zones = self.world["zones"]
        mode = self.world["settings"].get("weather_mode", "live")
        live: list[float] | None = None
        if mode == "live":
            try:
                live = await asyncio.to_thread(_fetch_open_meteo, [tuple(z["center"]) for z in zones.values()])
                self.source, self.fallback_reason = "live", ""
            except Exception as exc:  # network, timeout, bad JSON: never fatal
                self.fallback_reason = "Open-Meteo could not be reached"
                if not self._announced_fallback:
                    self.bus.publish(
                        "hazard", "Live weather is unavailable, so I am using simulated rainfall.",
                        f"The Open-Meteo request failed ({type(exc).__name__}). Falling back to simulated "
                        "weather so planning can continue. The dashboard shows a 'Simulated weather' badge.",
                        level="warning")
                    self._announced_fallback = True
        else:
            self.source, self.fallback_reason = "simulated", "Simulated weather chosen in Settings"
        if live is None:
            self.source = "simulated"
        for i, z in enumerate(zones.values()):
            z["live_rain"] = live[i] if live else None
        self.updated_at = time.time()
        self.apply_rain()

    def apply_rain(self) -> None:
        for z in self.world["zones"].values():
            base = z["live_rain"] if z["live_rain"] is not None else z["base_rain"]
            z["rain"] = round(base + (z["storm_rain"] if self.storm else 0.0), 1)
            z["risk"] = risk_for_rain(z["rain"])

    # ---- roads ------------------------------------------------------------
    def zone_of_point(self, lat: float, lng: float) -> dict[str, Any] | None:
        best = None
        for z in self.world["zones"].values():
            d = haversine_km((lat, lng), tuple(z["center"])) * 1000
            if d <= z["radius_m"] and (best is None or RISK_ORDER.index(z["risk"]) > RISK_ORDER.index(best["risk"])):
                best = z
        return best

    def assess_roads(self) -> tuple[list[str], list[str]]:
        """Mark roads flooded where the local risk is high enough. Returns (newly flooded, newly cleared)."""
        newly, cleared = [], []
        nodes = self.world["nodes"]
        for rid, r in self.world["roads"].items():
            touches_site = nodes[r["a"]]["kind"] != "junction" or nodes[r["b"]]["kind"] != "junction"
            z = self.zone_of_point(*r["mid"])
            flood = False
            if z and not touches_site and r["class"] != "highway":   # shelter/depot access roads stay on higher ground
                flood = z["risk"] == "critical" or (z["risk"] == "high" and r["low_lying"])
            if flood and not r["flooded"]:
                newly.append(rid)
            elif not flood and r["flooded"]:
                cleared.append(rid)
            r["flooded"] = flood
        return newly, cleared

    # ---- agent action -----------------------------------------------------
    async def trigger_storm(self) -> list[str]:
        self.storm = True
        await self.refresh_weather()
        zones = sorted(self.world["zones"].values(), key=lambda z: -z["rain"])
        worst = zones[0]
        src = "live readings plus a storm scenario" if self.source == "live" else "simulated rainfall"
        per_zone = ", ".join("%s %.0f mm/h" % (z["name"], z["rain"]) for z in zones)
        self.bus.publish(
            "hazard",
            f"Flood alert! Heavy rain over {worst['name']} ({worst['rain']:.0f} mm/h): risk is "
            f"{RISK_LABEL[worst['risk']].upper()}.",
            f"Rainfall per zone is {per_zone} (from {src}). "
            "Risk bands: under 8 mm/h low, 8-20 medium, 20-45 high, above 45 critical.",
            level="alert")
        newly, _ = self.assess_roads()
        if newly:
            names = [self.world["roads"][r]["name"] for r in newly]
            self.bus.publish(
                "hazard", f"{len(newly)} road(s) are unsafe because of flooding: {', '.join(names[:4])}"
                          f"{'…' if len(names) > 4 else ''}.",
                "A road is marked unsafe when it lies in a critical-risk zone, or in a high-risk zone and is "
                "low-lying. Access roads to shelters and depots stay open because they sit on higher ground. "
                "The Route agent will avoid every unsafe road.", level="warning")
        else:
            self.bus.publish("hazard", "No roads are flooded yet, but I am watching the rising water.",
                             "No road met the flooding rule.", level="info")
        return newly

    def clear_storm(self) -> None:
        self.storm = False
        self.apply_rain()
        self.assess_roads()

    def exposed_shelters(self) -> list[dict[str, Any]]:
        out = []
        for s in self.world["shelters"].values():
            z = self.world["zones"][s["zone"]]
            if RISK_ORDER.index(z["risk"]) >= RISK_ORDER.index("medium"):
                out.append(s)
        out.sort(key=lambda s: -RISK_ORDER.index(self.world["zones"][s["zone"]]["risk"]))
        return out
