"""Inventory agent: stock levels, shortages, and the nearest warehouse with enough stock."""
from __future__ import annotations

import math
from typing import Any, Callable

from event_bus import EventBus
from seed_data import RISK_ORDER, UNIT_KG

ITEMS = ["water", "food", "medicine"]
UNIT_LABEL = {"water": "L of water", "food": "food packs", "medicine": "medicine kits"}
# How much of the gap we try to close, by flood risk of the shelter's zone
RISK_FACTOR = {"low": 0.0, "medium": 0.6, "high": 0.85, "critical": 1.0}


def load_kg(items: dict[str, int]) -> float:
    return round(sum(items[k] * UNIT_KG[k] for k in ITEMS), 1)


class InventoryAgent:
    name = "inventory"

    def __init__(self, world: dict[str, Any], bus: EventBus, distance_fn: Callable[[str, str], float | None]):
        self.world = world
        self.bus = bus
        self.distance_fn = distance_fn

    def shortage(self, shelter_id: str) -> dict[str, int]:
        s = self.world["shelters"][shelter_id]
        risk = self.world["zones"][s["zone"]]["risk"]
        f = RISK_FACTOR[risk]
        return {k: max(0, math.ceil((s["target"][k] - s["stock"][k]) * f)) for k in ITEMS}

    def already_covered(self, shelter_id: str, orders: list[dict[str, Any]]) -> bool:
        return any(o["shelter_id"] == shelter_id and o["status"] in ("pending", "in_transit", "waiting")
                   for o in orders)

    def candidates(self, shelter_id: str, need: dict[str, int]) -> list[dict[str, Any]]:
        """Warehouses ordered nearest-first by road distance, each with a 'sufficient' flag."""
        out = []
        for w in self.world["warehouses"].values():
            d = self.distance_fn(w["id"], shelter_id)
            if d is None:
                continue
            missing = {k: max(0, need[k] - w["stock"][k]) for k in ITEMS}
            out.append({"warehouse": w, "km": d, "missing": missing, "sufficient": not any(missing.values())})
        out.sort(key=lambda c: c["km"])
        return out

    def explain_candidates(self, cands: list[dict[str, Any]]) -> str:
        parts = []
        for c in cands:
            w = c["warehouse"]
            if c["sufficient"]:
                parts.append(f"{w['name']} ({c['km']:.1f} km) has enough of everything")
            else:
                short = ", ".join(f"{v} {UNIT_LABEL[k]}" for k, v in c["missing"].items() if v)
                parts.append(f"{w['name']} ({c['km']:.1f} km) is short of {short}")
        return "; ".join(parts) + "."

    def reserve(self, warehouse_id: str, items: dict[str, int]) -> None:
        st = self.world["warehouses"][warehouse_id]["stock"]
        for k in ITEMS:
            st[k] -= items[k]

    def release(self, warehouse_id: str, items: dict[str, int]) -> None:
        st = self.world["warehouses"][warehouse_id]["stock"]
        for k in ITEMS:
            st[k] += items[k]

    def deliver(self, shelter_id: str, items: dict[str, int]) -> None:
        st = self.world["shelters"][shelter_id]["stock"]
        for k in ITEMS:
            st[k] += items[k]

    def level(self, shelter_id: str) -> float:
        s = self.world["shelters"][shelter_id]
        fr = [min(1.0, s["stock"][k] / max(1, s["target"][k])) for k in ITEMS]
        return round(sum(fr) / len(fr), 2)

    def risk_rank(self, shelter_id: str) -> int:
        return RISK_ORDER.index(self.world["zones"][self.world["shelters"][shelter_id]["zone"]]["risk"])
