"""ReliefLink API + pages.  Run:  uvicorn main:app --reload --port 8000"""
from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from event_bus import EventBus, Store
from orchestrator import Orchestrator

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")

store = Store()
bus = EventBus(store)
orch = Orchestrator(bus, store)


async def _tick_loop() -> None:
    while True:
        await asyncio.sleep(1.0)
        try:
            await orch.tick(1.0)
        except Exception:
            pass  # the simulation must never die


async def _weather_loop() -> None:
    while True:
        await asyncio.sleep(600)
        try:
            await orch.hazard.refresh_weather()
            orch.hazard.assess_roads() if orch.flood_active else None
            orch.emit_state()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(_tick_loop()), asyncio.create_task(_weather_loop()),
             asyncio.create_task(orch.start())]
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="ReliefLink", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---- pages -----------------------------------------------------------------
def _page(name: str):
    def handler():
        return FileResponse(os.path.join(STATIC, name), headers={"Cache-Control": "no-cache"})
    return handler


for route, file in [("/", "index.html"), ("/dashboard", "dashboard.html"), ("/proposals", "proposals.html"),
                    ("/activity", "activity.html"), ("/how-it-works", "how-it-works.html"), ("/settings", "settings.html")]:
    app.add_api_route(route, _page(file), methods=["GET"], include_in_schema=False)


def _result(res: dict[str, Any]) -> JSONResponse:
    return JSONResponse(res, status_code=200 if res.get("ok", True) else 409)


# ---- API -------------------------------------------------------------------
@app.get("/state")
async def get_state():
    return orch.state(include_events=True)


@app.post("/trigger_flood")
async def trigger_flood():
    return await orch.trigger_flood()


@app.post("/block_road/{road_id}")
async def block_road(road_id: str):
    res = await orch.block_road(road_id)
    return JSONResponse(res, status_code=200 if res["ok"] else 404)


@app.post("/unblock_road/{road_id}")
async def unblock_road(road_id: str):
    res = await orch.unblock_road(road_id)
    return JSONResponse(res, status_code=200 if res["ok"] else 404)


@app.post("/orders/{order_id}/approve")
async def approve(order_id: str):
    return _result(await orch.approve(order_id))


@app.post("/orders/{order_id}/reject")
async def reject(order_id: str):
    return _result(await orch.reject(order_id))


@app.post("/reset")
async def reset():
    await orch.reset()
    return {"ok": True, "message": "Demo reset."}


@app.get("/settings")
async def get_settings():
    return {"settings": orch.settings, "districts": orch.state()["districts"], "ai": orch.llm_enabled}


@app.post("/settings")
async def post_settings(body: dict[str, Any]):
    try:
        s = await orch.update_settings(body)
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "message": "Those settings are not valid."}, status_code=422)
    return {"ok": True, "settings": s}


@app.get("/events")
async def events():
    """Server-Sent Events: 'message' (agent log), 'state' (full snapshot), 'tick' (truck positions)."""
    q = bus.subscribe()

    async def gen():
        try:
            yield "retry: 2000\n\n"
            yield f"event: state\ndata: {json.dumps(orch.state())}\n\n"
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: {item['event']}\ndata: {json.dumps(item['data'])}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"ok": True}
