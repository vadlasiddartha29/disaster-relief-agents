"""Orchestrator: matches demand to supply, creates ONE delivery proposal per shelter
(water + food + medicine together), dispatches approved trucks, and re-plans on changes.

It owns the world, the four specialist agents and the truck simulation. If
ANTHROPIC_API_KEY is set, Claude (tool calling) helps choose the depot and truck;
otherwise (or on any failure) the rule-based logic below does it. Humans always
approve or reject before a truck leaves.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

from event_bus import EventBus, Store
from fleet_agent import FleetAgent
from hazard_agent import HazardAgent
from inventory_agent import ITEMS, UNIT_LABEL, InventoryAgent, load_kg
from route_agent import RouteAgent, usable
from seed_data import DEFAULT_SETTINGS, DISTRICTS, RISK_LABEL, build_world

MODEL = os.environ.get("RELIEFLINK_MODEL", "claude-sonnet-5-5")
STATUS_LABEL = {"pending": "Needs approval", "in_transit": "In transit", "delivered": "Delivered",
                "rejected": "Rejected", "waiting": "Waiting"}


def fmt_items(items: dict[str, int]) -> str:
    return ", ".join(f"{items[k]:,} {UNIT_LABEL[k]}" for k in ITEMS if items[k])


class Orchestrator:
    name = "orchestrator"

    def __init__(self, bus: EventBus, store: Store):
        self.bus, self.store = bus, store
        saved = store.get_kv("settings") or {}
        self.settings = {**DEFAULT_SETTINGS, **{k: v for k, v in saved.items() if k in DEFAULT_SETTINGS}}
        self.llm_enabled = bool(os.environ.get("ANTHROPIC_API_KEY"))
        self._lock = asyncio.Lock()
        self._flood_task: asyncio.Task | None = None
        self.epoch = 1
        self._build()

    # ---- (re)build --------------------------------------------------------
    def _build(self) -> None:
        self.world = build_world(self.settings)
        self.route = RouteAgent(self.world)
        self.hazard = HazardAgent(self.world, self.bus)
        self.inventory = InventoryAgent(self.world, self.bus, self.route.distance)
        self.fleet = FleetAgent(self.world, self.bus)
        self.orders: list[dict[str, Any]] = []
        self._seq = 0
        self.flood_active = False
        self.planning = False
        self.last_reroute_at = 0.0
        self.human_blocks = 0

    async def start(self) -> None:
        self.bus.publish(
            "system", "ReliefLink is ready. Click 'Trigger flood' to start the demo.",
            "Four specialist agents (Hazard, Inventory, Fleet, Route) report to the Orchestrator, "
            "which proposes deliveries. Nothing is dispatched until you approve it."
            + (" Claude is helping the Orchestrator choose depots and trucks." if self.llm_enabled
               else " Running with built-in rule-based logic (no AI key needed)."))
        await self.hazard.refresh_weather()
        self.emit_state()

    async def reset(self) -> None:
        if self._flood_task and not self._flood_task.done():
            self._flood_task.cancel()   # never let an old plan write into the new world
            await asyncio.sleep(0)
        self.epoch += 1
        self.bus.clear()
        self._build()
        self.bus.publish("system", "Demo reset. Everything is back to the starting point.",
                         "Stock, trucks, roads and proposals were restored from the seed data.")
        self.emit_state()
        await self.hazard.refresh_weather()
        self.emit_state()

    async def update_settings(self, new: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(new, dict):
            raise ValueError('settings must be an object')
        s = dict(self.settings)
        if "district" in new and new["district"] in DISTRICTS:
            s["district"] = new["district"]
        if "trucks" in new:
            s["trucks"] = max(1, min(6, int(new["trucks"])))
        if "shelters" in new:
            s["shelters"] = max(1, min(5, int(new["shelters"])))
        if new.get("weather_mode") in ("live", "simulated"):
            s["weather_mode"] = new["weather_mode"]
        if "sim_speed" in new and int(new["sim_speed"]) in (5, 10, 20, 40, 60):
            s["sim_speed"] = int(new["sim_speed"])
        self.settings = s
        self.store.set_kv("settings", s)
        await self.reset()
        return s

    # ---- helpers ----------------------------------------------------------
    def _order(self, oid: str) -> dict[str, Any] | None:
        return next((o for o in self.orders if o["id"] == oid), None)

    def _say(self, agent: str, text: str, why: str = "", level: str = "info",
             order: dict[str, Any] | None = None) -> None:
        self.bus.publish(agent, text, why, level, order["id"] if order else None)
        if order is not None:
            order["reasoning"].append({"agent": agent, "text": text, "why": why})

    def _road_names(self, ids: list[str]) -> str:
        return ", ".join(self.world["roads"][r]["name"] for r in ids)

    def banner(self) -> dict[str, str]:
        transit = [o for o in self.orders if o["status"] == "in_transit"]
        pending = [o for o in self.orders if o["status"] == "pending"]
        waiting = [o for o in self.orders if o["status"] == "waiting"]
        if self.planning:
            return {"key": "planning", "text": "Flood detected, agents planning", "tone": "alert"}
        if transit and time.time() - self.last_reroute_at < 12:
            return {"key": "rerouting", "text": "Rerouting around blocked road", "tone": "warning"}
        if transit:
            return {"key": "delivering", "text": "Deliveries in progress", "tone": "ok"}
        if pending:
            return {"key": "review", "text": "Proposals are ready. Waiting for your approval", "tone": "alert"}
        if waiting:
            return {"key": "waiting", "text": "Some deliveries are waiting for a truck or a safe road", "tone": "warning"}
        if self.flood_active and self.orders:
            if any(o["status"] == "delivered" for o in self.orders):
                return {"key": "done", "text": "Deliveries complete. Shelters are resupplied", "tone": "ok"}
            return {"key": "idle_rejected", "text": "No deliveries approved. Trigger the flood again to re-plan", "tone": "idle"}
        return {"key": "idle", "text": "Waiting for flood alert", "tone": "idle"}

    # ---- planning pipeline ------------------------------------------------
    async def trigger_flood(self) -> dict[str, Any]:
        if self.planning:
            return {"status": "busy", "message": "The agents are already planning."}
        self.planning = True
        self.flood_active = True
        self.emit_state()
        self._flood_task = asyncio.create_task(self._run_flood())
        return {"status": "started"}

    async def _run_flood(self) -> None:
        try:
            async with self._lock:
                await self.hazard.trigger_storm()
                self.emit_state()
                await asyncio.sleep(0.5)
                await self.on_roads_changed()
                await self.plan_all()
        except Exception as exc:  # never leave the UI stuck in "planning"
            self.bus.publish("orchestrator", "Something went wrong while planning, so I stopped safely.",
                             f"Internal error: {type(exc).__name__}. You can press Trigger flood again.", level="warning")
        finally:
            self.planning = False
            self.emit_state()

    async def plan_all(self) -> None:
        exposed = [s for s in self.hazard.exposed_shelters() if not self.inventory.already_covered(s["id"], self.orders)]
        if not exposed:
            self._say("orchestrator", "Every exposed shelter already has a delivery plan.", "Nothing new to propose.")
            return
        lines = []
        for s in exposed:
            n = self.inventory.shortage(s["id"])
            lines.append(f"{s['name']}: {fmt_items(n) or 'nothing'}")
        self._say("inventory", f"{len(exposed)} shelter(s) in flood zones are short of supplies.",
                  "Shortage = (target stock - current stock) x share by risk (medium 60%, high 85%, critical 100%). "
                  "Targets are 3 L of water, 1 food pack and 1/30 medicine kit per person. " + "; ".join(lines) + ".")
        await asyncio.sleep(0.5)
        for s in exposed:
            await self.plan_shelter(s)
            self.emit_state()
            await asyncio.sleep(0.3)
        n_p = sum(1 for o in self.orders if o["status"] == "pending")
        self._say("orchestrator", f"{n_p} delivery proposal(s) are ready for your review." if n_p else
                  "I could not prepare a ready-to-send proposal. See the notes on each shelter.",
                  "One proposal per shelter, each combining water, food and medicine in a single truck. "
                  "Nothing leaves the depot until a person approves it.", level="success" if n_p else "warning")

    async def plan_shelter(self, shelter: dict[str, Any]) -> dict[str, Any] | None:
        need = self.inventory.shortage(shelter["id"])
        risk = self.world["zones"][shelter["zone"]]["risk"]
        if not any(need.values()):
            self._say("inventory", f"{shelter['name']} already has enough stock.", "No shortage to cover.")
            return None
        self._seq += 1
        order = {
            "id": f"ORD-{self._seq:03d}", "shelter_id": shelter["id"], "shelter_name": shelter["name"],
            "zone_id": shelter["zone"], "risk": risk, "status": "waiting", "items": need, "load_kg": load_kg(need),
            "depot_id": None, "depot_name": None, "vehicle_id": None, "vehicle_name": None,
            "route": None, "old_points": None, "progress_km": 0.0, "km_driven": 0.0, "stuck": False,
            "created_at": time.time(), "approved_at": None, "delivered_at": None,
            "reroutes": 0, "partial": False, "hold_reason": "", "reasoning": [],
        }
        self.orders.append(order)
        await self.assign(order)
        return order

    async def assign(self, order: dict[str, Any], narrate: bool = True) -> bool:
        """Pick depot + truck + route for an order. Returns True when it became a proposal."""
        shelter = self.world["shelters"][order["shelter_id"]]
        need = self.inventory.shortage(shelter["id"])
        if not any(need.values()):
            order["status"], order["hold_reason"] = "rejected", "Shelter no longer needs supplies"
            return False
        cands = self.inventory.candidates(shelter["id"], need)
        order["items"], order["load_kg"] = need, load_kg(need)
        sname = shelter["name"]
        risk_txt = RISK_LABEL[self.world["zones"][shelter["zone"]]["risk"]].lower()
        self._say("inventory", f"{sname} needs {fmt_items(need)} (about {order['load_kg']:,.0f} kg).",
                  f"{shelter['people']} people shelter there. Current stock is {fmt_items(shelter['stock'])}. "
                  f"The flood risk around it is {risk_txt}, which sets how much of the gap I cover.", order=order)
        if not cands:
            order["hold_reason"] = "No depot can reach this shelter by a safe road right now"
            self._say("route", f"No safe road leads to {sname} from any depot at the moment.",
                      "Every path is blocked or flooded. I will try again as soon as a road changes.",
                      level="warning", order=order)
            return False

        sufficient = [c for c in cands if c["sufficient"]]
        ordered = sufficient or sorted(cands, key=lambda c: (sum(c["missing"].values()), c["km"]))
        partial = not sufficient
        notes = []
        chosen = vehicle = None
        llm_note = ""
        if self.llm_enabled and sufficient:
            pick = await self._llm_choose(shelter, need, sufficient)
            if pick:
                chosen = next(c for c in sufficient if c["warehouse"]["id"] == pick[0])
                vehicle = self.world["vehicles"][pick[1]]
                llm_note = pick[2]
        if not chosen:
            for c in ordered:
                items = need if not partial else {k: min(need[k], c["warehouse"]["stock"][k]) for k in ITEMS}
                v, msg = self.fleet.select(c["warehouse"]["id"], load_kg(items), c["km"])
                notes.append(msg)
                if v:
                    chosen, vehicle = c, v
                    break
        if not chosen:
            order["hold_reason"] = "No truck is free for this delivery yet"
            self._say("fleet", f"No truck is available for {sname} right now.", " ".join(notes) +
                      " I will assign one as soon as a truck is free.", level="warning", order=order)
            return False

        w = chosen["warehouse"]
        items = need if not partial else {k: min(need[k], w["stock"][k]) for k in ITEMS}
        if partial and not any(items.values()):
            order["hold_reason"] = "Warehouses are out of stock"
            self._say("inventory", f"No warehouse has stock for {sname}.", self.inventory.explain_candidates(cands),
                      level="warning", order=order)
            return False
        order["items"], order["load_kg"], order["partial"] = items, load_kg(items), partial
        skipped = [c for c in cands if c["km"] < chosen["km"] and not c["sufficient"]]
        self._say("inventory",
                  f"Sending from {w['name']} ({chosen['km']:.1f} km by road)"
                  + (", the nearest depot with enough stock." if not partial else ", the best-stocked depot. Part of the need stays open."),
                  self.inventory.explain_candidates(cands) + (" Nearer depots were skipped because they cannot supply the full load." if skipped else ""),
                  order=order)
        if narrate:
            await asyncio.sleep(0.25)
        if llm_note:
            self._say("fleet", f"{vehicle['name']} selected (AI-assisted).", llm_note, order=order)
        else:
            _, msg = self.fleet.select(w["id"], order["load_kg"], chosen["km"])
            self._say("fleet", f"{vehicle['name']} is assigned to this delivery.", msg, order=order)
        if narrate:
            await asyncio.sleep(0.25)

        route = self.route.plan(w["id"], shelter["id"])
        if not route:
            order["hold_reason"] = "No safe road right now"
            self._say("route", f"No safe road from {w['name']} to {sname}.", "All paths are blocked or flooded.",
                      level="warning", order=order)
            return False
        avoided = [rid for rid, r in self.world["roads"].items() if not usable(r)]
        self._say("route",
                  f"Route planned: {self.route.describe(route)}, {route['distance_km']:.1f} km, about {route['time_min']:.0f} min.",
                  "A* search on the road graph, weighing each road by travel time. "
                  + (f"Left out unsafe roads: {self._road_names(avoided)}." if avoided else "No roads are currently unsafe."),
                  order=order)

        self.inventory.reserve(w["id"], items)
        self.fleet.reserve(vehicle["id"], order["id"])
        order.update({
            "depot_id": w["id"], "depot_name": w["name"], "vehicle_id": vehicle["id"], "vehicle_name": vehicle["name"],
            "route": route, "progress_km": 0.0, "status": "pending", "hold_reason": "",
        })
        self._say("orchestrator",
                  f"Proposal ready: {vehicle['name']} carries {fmt_items(items)} from {w['name']} to {sname}. "
                  f"ETA {route['time_min']:.0f} min. Needs your approval.",
                  "I combined water, food and medicine into one trip so the shelter gets everything together. "
                  "Stock and the truck are held for you but nothing moves until you approve.", level="success", order=order)
        return True

    async def retry_waiting(self) -> None:
        for o in [o for o in self.orders if o["status"] == "waiting"]:
            if o["vehicle_id"]:  # truck is already held, only the route was missing
                route = self.route.plan(o["depot_id"], o["shelter_id"])
                if route:
                    o["route"], o["status"], o["hold_reason"] = route, "pending", ""
                    self._say("route", f"A safe road is open again for {o['shelter_name']}: "
                              f"{self.route.describe(route)}, {route['distance_km']:.1f} km.", "", "success", o)
            else:
                if await self.assign(o):
                    self._say("orchestrator", f"A truck and route are now available for {o['shelter_name']}.", "", "success", o)

    # ---- human decisions --------------------------------------------------
    async def approve(self, order_id: str) -> dict[str, Any]:
        o = self._order(order_id)
        if not o:
            return {"ok": False, "message": "That delivery proposal was not found."}
        if o["status"] != "pending":
            return {"ok": False, "message": f"This proposal is already '{STATUS_LABEL.get(o['status'], o['status'])}'."}
        if self.route.broken_ahead(o["route"], 0):
            return {"ok": False, "message": "The planned road just became unsafe. The Route agent is re-planning."}
        o["status"], o["approved_at"], o["progress_km"] = "in_transit", time.time(), 0.0
        self.fleet.dispatch(o["vehicle_id"])
        self._say("human", f"You approved the delivery to {o['shelter_name']}.", "Human decision.", "success", o)
        self._say("orchestrator", f"Dispatching {o['vehicle_name']} from {o['depot_name']}. ETA {o['route']['time_min']:.0f} min.",
                  "Approved by a person. I will follow the truck and ask the Route agent to re-plan if a road changes.",
                  order=o)
        self.emit_state()
        return {"ok": True, "message": "Delivery dispatched."}

    async def reject(self, order_id: str) -> dict[str, Any]:
        o = self._order(order_id)
        if not o:
            return {"ok": False, "message": "That delivery proposal was not found."}
        if o["status"] not in ("pending", "waiting"):
            return {"ok": False, "message": "This truck is already on the road, so it can no longer be rejected."}
        self._release(o)
        o["status"] = "rejected"
        self._say("human", f"You rejected the delivery to {o['shelter_name']}.", "Human decision.", "warning", o)
        self._say("orchestrator", f"Proposal for {o['shelter_name']} cancelled. Stock and truck are free again.",
                  "Press Trigger flood again if you want the agents to plan a new proposal for this shelter.", order=o)
        await self.retry_waiting()
        self.emit_state()
        return {"ok": True, "message": "Proposal rejected."}

    def _release(self, o: dict[str, Any]) -> None:
        if o["vehicle_id"] and o["depot_id"]:
            self.inventory.release(o["depot_id"], o["items"])
            self.fleet.release(o["vehicle_id"])
        o["vehicle_id"] = o["vehicle_name"] = None

    # ---- roads ------------------------------------------------------------
    async def block_road(self, road_id: str) -> dict[str, Any]:
        r = self.world["roads"].get(road_id)
        if not r:
            return {"ok": False, "message": "That road was not found."}
        if r["blocked"]:
            return {"ok": True, "message": f"{r['name']} is already blocked."}
        r["blocked"] = True
        self.human_blocks += 1
        self.bus.publish("human", f"You blocked {r['name']}.", "A road was reported impassable (for example a collapsed bridge or deep water).",
                         level="alert")
        self.bus.publish("hazard", f"{r['name']} is now closed to traffic.", "Reported by a person on the ground. "
                         "I passed it to the Route agent.", level="warning")
        await self.on_roads_changed()
        self.emit_state()
        return {"ok": True, "message": f"{r['name']} blocked."}

    async def unblock_road(self, road_id: str) -> dict[str, Any]:
        r = self.world["roads"].get(road_id)
        if not r:
            return {"ok": False, "message": "That road was not found."}
        if not r["blocked"]:
            return {"ok": True, "message": f"{r['name']} is already open."}
        r["blocked"] = False
        self.bus.publish("human", f"You re-opened {r['name']}.", "Road reported clear again.", level="success")
        await self.on_roads_changed()
        self.emit_state()
        return {"ok": True, "message": f"{r['name']} re-opened."}

    async def on_roads_changed(self) -> None:
        """Re-plan any proposal or moving truck whose route now crosses an unsafe road."""
        roads = self.world["roads"]
        for o in list(self.orders):
            if o["status"] == "pending" and o["route"]:
                bad = self.route.broken_ahead(o["route"], 0)
                if bad:
                    route = self.route.plan(o["depot_id"], o["shelter_id"])
                    if route:
                        old = o["route"]
                        route["version"], route["rerouted"] = old["version"] + 1, True
                        o["old_points"], o["route"] = old["points"], route
                        o["reroutes"] += 1
                        self._say("route", f"Proposal for {o['shelter_name']} re-planned before dispatch: {roads[bad]['name']} is unsafe.",
                                  f"New path {self.route.describe(route)} is {route['distance_km']:.1f} km (was {old['distance_km']:.1f} km), "
                                  f"about {route['time_min']:.0f} min (was {old['time_min']:.0f} min).", "warning", o)
                    else:
                        o["status"], o["hold_reason"] = "waiting", "No safe road right now"
                        self._say("route", f"No safe road to {o['shelter_name']} after {roads[bad]['name']} closed.",
                                  "The proposal is on hold. Truck and stock stay reserved until a road reopens.", "warning", o)
            elif o["status"] == "in_transit" and o["route"]:
                bad = self.route.broken_ahead(o["route"], o["progress_km"])
                if bad or o["stuck"]:
                    if bad:
                        self._reroute_moving(o, bad)
                    else:
                        self._reroute_moving(o, None)
        await self.retry_waiting()

    def _reroute_moving(self, o: dict[str, Any], bad: str | None) -> None:
        roads = self.world["roads"]
        old = o["route"]
        old_eta = self.route.eta_remaining(old, o["progress_km"])
        seg = self.route.segment_at(old, o["progress_km"])
        on_bad = roads[old["seg_roads"][seg]]
        new = self.route.replan(old, o["progress_km"], o["shelter_id"])
        name = roads[bad]["name"] if bad else "a closed road"
        why_state = "blocked" if bad and roads[bad]["blocked"] else "flooded"
        if not new:
            o["stuck"] = True
            self._say("route", f"{o['vehicle_name']} is waiting: there is no safe road to {o['shelter_name']} after {name} closed.",
                      "I removed every blocked or flooded road from the graph and found no path from the truck's position. "
                      "I will search again whenever a road changes.", "alert", o)
            return
        turn = (not usable(on_bad))
        o["old_points"] = old["points"]
        o["route"], o["progress_km"], o["stuck"] = new, 0.0, False
        o["reroutes"] += 1
        self.last_reroute_at = time.time()
        self._say("route",
                  f"{o['vehicle_name']} re-routed around {name}. New ETA {new['time_min']:.0f} min (was {old_eta:.0f} min).",
                  f"{name} became {why_state} while the truck was heading to {o['shelter_name']}. I removed it from the road graph "
                  f"and ran A* again from the truck's current position"
                  f"{', turning it back because it was on the closed road' if turn else ''}. "
                  f"New path: {self.route.describe(new) if len(new['points']) < 8 else str(len(new['points']) - 1) + ' road segments'}, "
                  f"{new['distance_km']:.1f} km remaining.", "warning", o)
        self._say("orchestrator", f"Noted: {o['vehicle_name']} is on a new route to {o['shelter_name']}.",
                  "I kept the same load and truck, only the path changed.", order=o)

    # ---- simulation -------------------------------------------------------
    async def tick(self, dt: float = 1.0) -> None:
        speed_mult = float(self.settings.get("sim_speed", 20))
        changed = False
        for o in list(self.orders):
            if o["status"] != "in_transit" or o["stuck"]:
                continue
            route = o["route"]
            seg = self.route.segment_at(route, o["progress_km"])
            kmh = self.world["roads"][route["seg_roads"][seg]]["speed"]
            step = kmh / 3600.0 * speed_mult * dt
            o["progress_km"] += step
            o["km_driven"] += step
            if o["progress_km"] >= route["cum_km"][-1] - 1e-6:
                self._complete(o)
                changed = True
        if changed:
            await self.retry_waiting()
            self.emit_state()
        elif any(o["status"] == "in_transit" for o in self.orders) or time.time() - self.last_reroute_at < 13:
            self.bus.emit("tick", {"banner": self.banner(), "trucks": self._trucks()})

    def _complete(self, o: dict[str, Any]) -> None:
        o["status"], o["delivered_at"] = "delivered", time.time()
        self.inventory.deliver(o["shelter_id"], o["items"])
        self.fleet.release(o["vehicle_id"], used_km=o["km_driven"] * 2)
        self._say("orchestrator", f"Delivered! {o['shelter_name']} received {fmt_items(o['items'])}.",
                  f"{o['vehicle_name']} arrived after {o['km_driven']:.1f} km and is heading back to the depot, "
                  "so it is available again (fuel updated for the round trip).", "success", o)
        self._say("inventory", f"{o['shelter_name']} stock updated.", f"Now holding {fmt_items(self.world['shelters'][o['shelter_id']]['stock'])}.", order=o)

    # ---- serialisation ----------------------------------------------------
    def _trucks(self) -> list[dict[str, Any]]:
        out = []
        for o in self.orders:
            if o["status"] == "in_transit" and o["route"]:
                out.append({
                    "order_id": o["id"], "vehicle_name": o["vehicle_name"], "stuck": o["stuck"],
                    "pos": self.route.position(o["route"], o["progress_km"]),
                    "eta_min": self.route.eta_remaining(o["route"], o["progress_km"]),
                    "progress_pct": round(min(100.0, o["progress_km"] / max(0.01, o["route"]["cum_km"][-1]) * 100), 1),
                    "rerouted": o["route"]["rerouted"],
                })
        return out

    def _order_view(self, o: dict[str, Any]) -> dict[str, Any]:
        v = {k: o[k] for k in ("id", "shelter_id", "shelter_name", "zone_id", "risk", "status", "items", "load_kg", "depot_id",
                               "depot_name", "vehicle_id", "vehicle_name", "stuck", "created_at", "approved_at",
                               "delivered_at", "reroutes", "partial", "hold_reason", "reasoning", "old_points")}
        r = o["route"]
        v["route"] = None
        if r:
            seg = self.route.segment_at(r, o["progress_km"])
            v["route"] = {
                "points": r["points"], "distance_km": r["distance_km"], "time_min": r["time_min"],
                "version": r["version"], "rerouted": r["rerouted"], "via": self.route.describe(r) if len(r["points"]) < 9 else "",
                "road_ids_ahead": r["seg_roads"][seg:] if o["status"] == "in_transit" else r["seg_roads"],
                "road_ids": r["seg_roads"],
            }
            v["eta_min"] = self.route.eta_remaining(r, o["progress_km"]) if o["status"] == "in_transit" else r["time_min"]
            v["progress_pct"] = round(min(100.0, o["progress_km"] / max(0.01, r["cum_km"][-1]) * 100), 1)
            v["position"] = self.route.position(r, o["progress_km"])
            v["distance_km"] = r["distance_km"]
        return v

    def state(self, include_events: bool = False) -> dict[str, Any]:
        w = self.world
        shelters = []
        for s in w["shelters"].values():
            z = w["zones"][s["zone"]]
            shelters.append({**s, "level": self.inventory.level(s["id"]), "risk": z["risk"],
                             "lat": w["nodes"][s["id"]]["lat"], "lng": w["nodes"][s["id"]]["lng"],
                             "need": self.inventory.shortage(s["id"])})
        warehouses = [{**x, "lat": w["nodes"][x["id"]]["lat"], "lng": w["nodes"][x["id"]]["lng"]} for x in w["warehouses"].values()]
        zones = [{k: z[k] for k in ("id", "name", "center", "polygon", "rain", "risk", "live_rain", "radius_m")} for z in w["zones"].values()]
        roads = [{k: r[k] for k in ("id", "a", "b", "name", "class", "km", "blocked", "flooded")} for r in w["roads"].values()]
        st = {
            "banner": self.banner(), "epoch": self.epoch,
            "flood_active": self.flood_active, "planning": self.planning,
            "weather": {"source": self.hazard.source, "label": "Live weather" if self.hazard.source == "live" else "Simulated weather",
                        "reason": self.hazard.fallback_reason, "updated_at": self.hazard.updated_at},
            "ai": {"enabled": self.llm_enabled, "label": "Claude + rules" if self.llm_enabled else "Built-in rules"},
            "settings": self.settings, "districts": DISTRICTS,
            "nodes": list(w["nodes"].values()), "roads": roads, "zones": zones,
            "shelters": shelters, "warehouses": warehouses, "vehicles": list(w["vehicles"].values()),
            "orders": [self._order_view(o) for o in self.orders],
            "trucks": self._trucks(),
            "counts": {s: sum(1 for o in self.orders if o["status"] == s) for s in ("pending", "in_transit", "delivered", "rejected", "waiting")},
            "human_blocks": self.human_blocks,
            "server_time": time.time(),
        }
        if include_events:
            st["events"] = self.bus.recent(300)
        return st

    def report(self) -> dict[str, Any]:
        done = [o for o in self.orders if o["status"] == "delivered"]
        shelters = self.world["shelters"]
        return {
            "flood_active": self.flood_active,
            "proposals": len(self.orders),
            "delivered": len(done),
            "in_transit": sum(1 for o in self.orders if o["status"] == "in_transit"),
            "rejected": sum(1 for o in self.orders if o["status"] == "rejected"),
            "people_helped": sum(shelters[o["shelter_id"]]["people"] for o in done),
            "water_litres": sum(o["items"]["water"] for o in done),
            "food_packs": sum(o["items"]["food"] for o in done),
            "medicine_kits": sum(o["items"]["medicine"] for o in done),
            "km_driven": round(sum(o["km_driven"] for o in self.orders), 1),
            "reroutes": sum(o["reroutes"] for o in self.orders),
            "roads_blocked": sum(1 for r in self.world["roads"].values() if r["blocked"]),
            "roads_flooded": sum(1 for r in self.world["roads"].values() if r["flooded"]),
            "decisions_logged": len(self.bus.events),
            "deliveries": [{"id": o["id"], "shelter": o["shelter_name"], "depot": o["depot_name"], "truck": o["vehicle_name"],
                            "status": o["status"], "items": o["items"], "reroutes": o["reroutes"]} for o in self.orders],
        }

    def emit_state(self) -> None:
        self.bus.emit("state", self.state())

    # ---- optional: Claude with tool calling -------------------------------
    async def _llm_choose(self, shelter: dict[str, Any], need: dict[str, int], sufficient: list[dict[str, Any]]) -> tuple[str, str, str] | None:
        """Let Claude pick the depot and truck via tool calls. Returns (depot_id, vehicle_id, rationale) or None.
        Any problem (no SDK, network, invalid answer) returns None and the rule-based logic takes over."""
        try:
            import anthropic
            client = anthropic.AsyncAnthropic(timeout=20.0)
            tools = [
                {"name": "list_depots", "description": "Depots with enough stock for this delivery, nearest first, with road distance in km.",
                 "input_schema": {"type": "object", "properties": {}}},
                {"name": "list_trucks", "description": "Trucks at a depot with capacity, fuel and whether each can do the job.",
                 "input_schema": {"type": "object", "properties": {"depot_id": {"type": "string"}}, "required": ["depot_id"]}},
                {"name": "submit_plan", "description": "Submit the final choice of depot and truck.",
                 "input_schema": {"type": "object", "properties": {"depot_id": {"type": "string"}, "vehicle_id": {"type": "string"},
                                                                    "rationale": {"type": "string"}},
                                  "required": ["depot_id", "vehicle_id", "rationale"]}},
            ]
            by_id = {c["warehouse"]["id"]: c for c in sufficient}
            load = load_kg(need)

            def run_tool(name: str, args: dict[str, Any]) -> str:
                if name == "list_depots":
                    return json.dumps([{"depot_id": c["warehouse"]["id"], "name": c["warehouse"]["name"], "km": c["km"]} for c in sufficient])
                if name == "list_trucks":
                    c = by_id.get(args.get("depot_id", ""))
                    if not c:
                        return "Unknown depot"
                    res = []
                    for v in self.world["vehicles"].values():
                        if v["depot"] == c["warehouse"]["id"]:
                            problem = self.fleet.check(v, load, c["km"])
                            res.append({"vehicle_id": v["id"], "name": v["name"], "capacity_kg": v["capacity_kg"],
                                        "fuel_pct": v["fuel_pct"], "can_do_job": problem is None, "problem": problem})
                    return json.dumps(res)
                return "ok"

            msgs: list[dict[str, Any]] = [{"role": "user", "content": (
                f"Plan a flood-relief delivery to {shelter['name']}: {need} ({load:.0f} kg total, one truck). "
                "Use list_depots and list_trucks, prefer the nearest depot and the smallest truck that fits, then call submit_plan.")}]
            for _ in range(6):
                resp = await client.messages.create(model=MODEL, max_tokens=600, tools=tools, messages=msgs,
                                                    system="You are the dispatch planner of a disaster-relief system. Be brief.")
                msgs.append({"role": "assistant", "content": resp.content})
                results = []
                for block in resp.content:
                    if block.type != "tool_use":
                        continue
                    if block.name == "submit_plan":
                        a = block.input
                        c = by_id.get(a.get("depot_id", ""))
                        v = self.world["vehicles"].get(a.get("vehicle_id", ""))
                        if c and v and v["depot"] == a["depot_id"] and self.fleet.check(v, load, c["km"]) is None:
                            return a["depot_id"], a["vehicle_id"], str(a.get("rationale", ""))[:500]
                        return None
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": run_tool(block.name, block.input)})
                if not results:
                    return None
                msgs.append({"role": "user", "content": results})
        except Exception:
            return None
        return None
