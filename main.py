"""ReliefLink API + pages.  Run:  uvicorn main:app --reload --port 8000"""
from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any

import hmac
import re
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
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
            if orch.flood_active:
                orch.hazard.assess_roads()
                await orch.on_roads_changed()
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


# ---- security ---------------------------------------------------------------
# Optional admin key: if RELIEFLINK_TOKEN is set, every action (POST) needs it. Reading stays open.
ADMIN_TOKEN = os.environ.get("RELIEFLINK_TOKEN", "")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
RATE_LIMIT, RATE_WINDOW = 90, 60          # max POSTs per IP per minute
MAX_SSE = 60                               # max simultaneous live connections
MAX_BODY = 4096
_hits: dict[str, deque] = defaultdict(deque)
_sse_open = 0

CSP = ("default-src 'self'; "
       "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.tailwindcss.com https://unpkg.com; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com; "
       "font-src https://fonts.gstatic.com; "
       "img-src 'self' data: https://*.basemaps.cartocdn.com https://*.tile.openstreetmap.org https://tile.openstreetmap.org https://unpkg.com; "
       "connect-src 'self' https://router.project-osrm.org; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")

app = FastAPI(title="ReliefLink", version="1.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


# Pages hosted elsewhere (Vercel/Netlify) may call this server: list their addresses, comma separated.
_origins = [o.strip().rstrip("/") for o in os.environ.get("RELIEFLINK_CORS_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-Relief-Token"], max_age=600)


@app.middleware("http")
async def security(request: Request, call_next):
    if request.method == "POST":
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()   # behind Render's proxy
        ip = fwd or (request.client.host if request.client else "?")
        now = time.time()
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return JSONResponse({"ok": False, "message": "Too many actions. Please wait a moment."}, status_code=429)
        q.append(now)
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"ok": False, "message": "Request too large."}, status_code=413)
        if ADMIN_TOKEN and not hmac.compare_digest(request.headers.get("x-relief-token", "").encode(), ADMIN_TOKEN.encode()):
            return JSONResponse({"ok": False, "message": "Admin key required.", "auth": True}, status_code=401)
    resp = await call_next(request)
    resp.headers.update({
        "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin", "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    })
    return resp


def _bad_id(value: str) -> JSONResponse | None:
    return None if ID_RE.match(value) else JSONResponse({"ok": False, "message": "Invalid id."}, status_code=400)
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
    if (e := _bad_id(road_id)): return e
    res = await orch.block_road(road_id)
    return JSONResponse(res, status_code=200 if res["ok"] else 404)


@app.post("/unblock_road/{road_id}")
async def unblock_road(road_id: str):
    if (e := _bad_id(road_id)): return e
    res = await orch.unblock_road(road_id)
    return JSONResponse(res, status_code=200 if res["ok"] else 404)


@app.post("/orders/{order_id}/approve")
async def approve(order_id: str):
    if (e := _bad_id(order_id)): return e
    return _result(await orch.approve(order_id))


@app.post("/orders/{order_id}/reject")
async def reject(order_id: str):
    if (e := _bad_id(order_id)): return e
    return _result(await orch.reject(order_id))


@app.post("/reset")
async def reset():
    await orch.reset()
    return {"ok": True, "message": "Demo reset."}


@app.get("/settings")
async def get_settings():
    return {"settings": orch.settings, "districts": orch.state()["districts"], "ai": orch.llm_enabled,
            "locked": bool(ADMIN_TOKEN)}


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
    global _sse_open
    if _sse_open >= MAX_SSE:
        return JSONResponse({"ok": False, "message": "Too many live viewers right now."}, status_code=503)
    _sse_open += 1
    q = bus.subscribe()

    async def gen():
        global _sse_open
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
            _sse_open -= 1
            bus.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/report")
async def report():
    """Mission summary: what was delivered, to whom, and how much re-planning happened."""
    return orch.report()


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    from fastapi.responses import Response
    return Response(status_code=204)


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"ok": True}
