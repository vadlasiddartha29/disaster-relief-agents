"""Fleet agent: vehicles, capacity, fuel and truck selection (with clear explanations)."""
from __future__ import annotations

from typing import Any

from event_bus import EventBus
from seed_data import TANK_RANGE_KM


class FleetAgent:
    name = "fleet"

    def __init__(self, world: dict[str, Any], bus: EventBus):
        self.world = world
        self.bus = bus

    def range_km(self, v: dict[str, Any]) -> float:
        return v["fuel_pct"] / 100.0 * TANK_RANGE_KM

    def check(self, v: dict[str, Any], load_kg: float, trip_km: float) -> str | None:
        """None if the truck can do the job, otherwise the plain-language reason it cannot."""
        need_km = trip_km * 2
        if v["status"] == "maintenance":
            return f"{v['name']} is in maintenance"
        if v["status"] != "available":
            return f"{v['name']} is already on a delivery"
        if v["capacity_kg"] < load_kg:
            return f"{v['name']} carries only {v['capacity_kg']:.0f} kg but the load is {load_kg:.0f} kg"
        if self.range_km(v) < need_km:
            return f"{v['name']} has fuel for {self.range_km(v):.0f} km but the round trip is {need_km:.0f} km"
        return None

    def select(self, depot_id: str, load_kg: float, trip_km: float) -> tuple[dict[str, Any] | None, str]:
        """Pick the smallest available truck at the depot that can carry the load and do the round trip.
        Always returns a plain-language explanation, also when nothing fits."""
        need_km = trip_km * 2
        here = [v for v in self.world["vehicles"].values() if v["depot"] == depot_id]
        depot_name = self.world["warehouses"][depot_id]["name"]
        if not here:
            return None, f"There are no trucks based at {depot_name}."
        ok, why = [], []
        for v in here:
            reason = self.check(v, load_kg, trip_km)
            (why if reason else ok).append(reason or v)
        if not ok:
            return None, f"No truck at {depot_name} can take this: " + "; ".join(why) + "."
        ok.sort(key=lambda v: (v["capacity_kg"], -v["fuel_pct"]))
        best = ok[0]
        msg = (f"{best['name']} ({best['type']}, {best['capacity_kg']:.0f} kg, {best['fuel_pct']:.0f}% fuel) is the "
               f"smallest truck at {depot_name} that fits the {load_kg:.0f} kg load and the {need_km:.0f} km round trip.")
        if why:
            msg += " Ruled out: " + "; ".join(why) + "."
        return best, msg

    def reserve(self, vid: str, order_id: str) -> None:
        v = self.world["vehicles"][vid]
        v["status"], v["order_id"] = "reserved", order_id

    def dispatch(self, vid: str) -> None:
        self.world["vehicles"][vid]["status"] = "in_transit"

    def release(self, vid: str, used_km: float = 0.0) -> None:
        v = self.world["vehicles"][vid]
        v["status"], v["order_id"] = "available", None
        v["fuel_pct"] = round(max(5.0, v["fuel_pct"] - used_km / TANK_RANGE_KM * 100.0), 1)
