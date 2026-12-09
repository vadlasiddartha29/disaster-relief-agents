"""FastAPI entry point for the disaster relief coordination demo."""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from contextlib import suppress
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import networkx as nx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from event_bus import EventBus
from hazard_agent import HazardAgent
from inventory_agent import InventoryAgent
from fleet_agent import FleetAgent
from route_agent import RouteAgent
from orchestrator import Orchestrator
from seed_data import build_seed_state

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "relief_demo.db"


class Demo:
    def __init__(self) -> None:
        self.bus = EventBus()
        self.state: dict[str, Any] = {}
        self.graph = nx.Graph()
        self.hazard = HazardAgent(self.bus)
        self.inventory = InventoryAgent(self.bus)
        self.fleet = FleetAgent(self.bus)
        self.routes = RouteAgent(self.bus)
        self.orchestrator = Orchestrator(self.bus, self.inventory, self.fleet, self.routes)
        self.started = False
        self.stage = "waiting"
        self.banner_override = ""
        self.banner_override_until = 0.0
        self.reset_count = 0
        self.db = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS decision_log (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)")
        self.db.commit()
        self.reset()

    def reset(self) -> None:
        self.state, self.graph = build_seed_state()
        self.started = False
        self.stage = "waiting"
        self.banner_override = ""
        self.banner_override_until = 0.0
        self.reset_count += 1
        self.db.execute("DELETE FROM orders")
        self.db.execute("DELETE FROM decision_log")
        self.db.commit()
        self.bus.clear()
        self.orchestrator.reset()
        self.bus.publish("system", "Demo reset", "Seeded 3 warehouses, 5 shelters, 6 vehicles and a 25-node road network.")

    def persist(self) -> None:
        self.db.execute("DELETE FROM orders")
        self.db.executemany("INSERT INTO orders(id,payload) VALUES(?,?)", [(o["id"], json.dumps(o)) for o in self.state["orders"]])
        self.db.execute("DELETE FROM decision_log")
        self.db.executemany("INSERT INTO decision_log(payload) VALUES(?)", [(json.dumps(e),) for e in self.bus.events])
        self.db.commit()

    def snapshot(self) -> dict[str, Any]:
        active = [o for o in self.state["orders"] if o["status"] == "en_route"]
        awaiting = [o for o in self.state["orders"] if o["status"] == "awaiting_approval"]
        if time.monotonic() < self.banner_override_until:
            banner = self.banner_override
        elif self.stage == "waiting":
            banner = "Waiting for flood alert"
        elif self.stage == "planning":
            banner = "Flood detected, agents planning"
        elif active:
            banner = "Deliveries in progress"
        elif awaiting:
            banner = "Flood detected · review proposed deliveries"
        elif self.state["orders"] and all(o["status"] in {"delivered", "rejected", "delayed"} for o in self.state["orders"]):
            banner = "Delivery round complete"
        else:
            banner = "Flood detected · no delivery proposals yet"
        return {**self.state, "started": self.started, "events": list(self.bus.events), "weather_mode": self.state.get("weather_mode", "simulated"), "agent_mode": "rule-based demo" if not os.getenv("ANTHROPIC_API_KEY") else "Anthropic-assisted demo", "status_banner": banner, "reset_count": self.reset_count}


demo = Demo()


async def fetch_weather() -> tuple[dict[str, Any], str]:
    """Try Open-Meteo for the fictional district coordinates; keep demo available offline."""
    lat, lon = 17.385, 78.4867
    url = "https://api.open-meteo.com/v1/forecast"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(url, params={"latitude": lat, "longitude": lon, "current": "precipitation,rain,showers"})
            response.raise_for_status()
            current = response.json().get("current", {})
            return {"rain_mm": float(current.get("precipitation", 0)), "source": "Open-Meteo"}, "open-meteo"
    except (httpx.HTTPError, ValueError, TypeError):
        return {"rain_mm": 20.0, "source": "Simulated flood warning"}, "simulated"


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(delivery_clock())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    demo.db.close()


async def delivery_clock():
    """Advance each approved delivery one road node at a time for the live demo."""
    while True:
        await asyncio.sleep(2.5)
        changed = False
        for order in demo.state["orders"]:
            if order["status"] != "en_route":
                continue
            order["progress"] += 1
            vehicle = next(v for v in demo.state["vehicles"] if v["id"] == order["vehicle_id"])
            position = min(order["progress"], len(order["path"]) - 1)
            vehicle["node"] = order["path"][position]
            node = next(n for n in demo.state["nodes"] if n["id"] == vehicle["node"])
            vehicle["lat"], vehicle["lon"] = node["lat"], node["lon"]
            changed = True
            if position >= len(order["path"]) - 1:
                demo.orchestrator.complete_delivery(demo.state, order)
        if changed:
            demo.persist()


app = FastAPI(title="ReliefLink | Emergency Response Demo", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
async def home() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/state")
async def get_state() -> dict[str, Any]:
    return demo.snapshot()


@app.post("/trigger_flood")
async def trigger_flood() -> dict[str, Any]:
    if demo.started:
        return {"message": "Flood scenario is already active.", "state": demo.snapshot()}
    demo.started = True
    demo.stage = "planning"
    demo.bus.publish("orchestrator", "Flood detected · response planning started", "Hazard, inventory, fleet and route agents are checking the district before dispatch proposals are shown.")
    weather, mode = await fetch_weather()
    demo.state["weather"] = weather
    demo.state["weather_mode"] = mode
    risks = demo.hazard.assess(demo.state["zones"], weather)
    demo.state["zones"] = risks
    unsafe = demo.hazard.unsafe_roads(demo.state["roads"], risks)
    demo.state["roads"] = [dict(r, unsafe=(r["id"] in unsafe)) for r in demo.state["roads"]]
    for edge in demo.state["roads"]:
        demo.graph.edges[edge["from"], edge["to"]]["unsafe"] = edge["unsafe"]
    demo.orchestrator.create_relief_orders(demo.state, demo.graph)
    demo.stage = "review"
    demo.persist()
    return {"message": "Flood warning assessed; shortages matched to safe supply and vehicles. Approve dispatches in Orders.", "state": demo.snapshot()}


@app.post("/block_road/{road_id}")
async def block_road(road_id: str) -> dict[str, Any]:
    road = next((r for r in demo.state["roads"] if r["id"] == road_id), None)
    if road is None:
        raise HTTPException(404, "Road not found")
    road["blocked"] = True
    a, b = road["from"], road["to"]
    if demo.graph.has_edge(a, b):
        demo.graph[a][b]["blocked"] = True
    road["blocked"] = True
    demo.bus.publish("hazard_agent", f"Road blocked: {road['name']}", "A field update marked this segment impassable. Active deliveries are being checked.")
    changed = demo.orchestrator.reroute_active_orders(demo.state, demo.graph, road_id)
    demo.banner_override = "Rerouting around blocked road"
    demo.banner_override_until = time.monotonic() + 8
    demo.persist()
    return {"message": f"Road blocked. Re-routed {changed} active delivery(s).", "state": demo.snapshot()}


@app.post("/orders/{order_id}/approve")
async def approve_order(order_id: str) -> dict[str, Any]:
    order = demo.orchestrator.set_order_decision(demo.state, order_id, "approved", demo.graph)
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.get("status") != "en_route":
        raise HTTPException(409, "Order is not awaiting approval")
    demo.persist()
    return {"message": "Dispatch approved and vehicle en route.", "state": demo.snapshot()}


@app.post("/orders/{order_id}/reject")
async def reject_order(order_id: str) -> dict[str, Any]:
    order = demo.orchestrator.set_order_decision(demo.state, order_id, "rejected", demo.graph)
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.get("status") != "rejected":
        raise HTTPException(409, "Order is not awaiting approval")
    demo.persist()
    return {"message": "Dispatch rejected; stock reservation released.", "state": demo.snapshot()}


@app.post("/reset")
async def reset() -> dict[str, Any]:
    demo.reset()
    return {"message": "Demo reset to its seeded state.", "state": demo.snapshot()}


@app.get("/events")
async def events():
    """Server-Sent Events stream; sends an initial snapshot then new decision messages."""
    async def stream():
        cursor = 0
        yield f"event: snapshot\ndata: {json.dumps(demo.snapshot())}\n\n"
        cursor = len(demo.bus.events)
        while True:
            new = demo.bus.events[cursor:]
            for event in new:
                yield f"event: decision\ndata: {json.dumps(event)}\n\n"
            cursor += len(new)
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}
