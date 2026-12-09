# ReliefLink

An AI-powered emergency response and supply-chain platform. Specialised agents coordinate relief
deliveries during a flood in Hyderabad, India, and **a person approves every dispatch**.

- **Hazard agent**: rainfall and flood risk per zone, marks unsafe roads
- **Inventory agent**: stock, shortages, nearest warehouse with enough stock
- **Fleet agent**: vehicles, capacity, fuel, truck selection (explains when none fits)
- **Route agent**: A* on the road graph (networkx), avoids blocked/flooded roads, re-plans live
- **Orchestrator**: one proposal per shelter (water + food + medicine), dispatch, approve/reject

Works fully **without an API key**. If `ANTHROPIC_API_KEY` is set, Claude (tool calling) helps the
Orchestrator choose depot and truck; on any failure it falls back to the built-in rules.
Weather uses Open-Meteo (no key) and falls back automatically to simulated rain with a visible
"Simulated weather" badge.

## Architecture

```
 Browser (static multi-page app: Tailwind CDN + vanilla JS + Leaflet/OSM)
   index / dashboard / proposals / activity / how-it-works / settings
   shared: tailwind-config.js, layout.js (header, nav, footer), app.js (API, SSE, map kit)
        |  REST (POST /trigger_flood, /orders/{id}/approve ...)     ^  SSE  GET /events
        v                                                           |  (message, state, tick)
 +-------------------------- main.py (FastAPI) -------------------------------+
 |                                                                            |
 |   orchestrator.py  ----------------------------------------------+        |
 |     |  owns world + truck simulation (1 s tick)                   |        |
 |     +-- hazard_agent.py     (Open-Meteo / simulated, flood roads) |        |
 |     +-- inventory_agent.py  (shortages, depots)                   v        |
 |     +-- fleet_agent.py      (trucks, fuel)                  event_bus.py   |
 |     +-- route_agent.py      (A*, re-plan)  ------------->  (every message: |
 |                                                             time, agent,   |
 |   seed_data.py  (25 nodes, 36 roads, 3 depots, 5 shelters,  text, reason)  |
 |                  6 vehicles, 5 flood zones)                    |           |
 +----------------------------------------------------------------|-----------+
                                                                  v
                                                    SQLite (relieflink.db): activity log + settings
```

## Run

Python 3.11+.

```bash
pip install -r requirements.txt
```

```bash
uvicorn main:app --port 8000
```

Open http://localhost:8000. Optional, to let Claude help choose depots and trucks:

```bash
export ANTHROPIC_API_KEY=your-key
```

Pages: `/`, `/dashboard`, `/proposals`, `/activity`, `/how-it-works`, `/settings`.
API: `GET /state`, `POST /trigger_flood`, `POST /block_road/{road_id}`, `POST /unblock_road/{road_id}`,
`POST /orders/{id}/approve`, `POST /orders/{id}/reject`, `GET /events` (SSE), `POST /reset`,
`GET|POST /settings`.

The browser needs internet for the Tailwind CDN, Leaflet, fonts and map tiles.

## Real road routes

The browser asks the public OSRM service (OpenStreetMap data, no key) to snap each road and route to real streets,
caches road shapes locally, and falls back to straight lines if OSRM is unreachable. Planning (distance, ETA,
blocked roads) still runs on the server graph. For heavy use, point `OSRM` in `static/app.js` at your own OSRM server.

## One-click demo and reports

- **Run auto demo** (dashboard): resets, triggers the flood, approves the proposals and blocks a road by itself, with on-screen narration. Ideal for judges.
- **Download CSV** (Activity page): the full decision log with reasoning.
- `GET /report`: JSON mission summary (deliveries, people helped, litres, km driven, re-routes).

## 5-step demo

1. Open **/dashboard**. The banner says "Waiting for flood alert". Click **Trigger flood**.
2. Watch the flood zones turn red/orange and the agents explain themselves in **Live decisions**.
   Five proposals appear, one per shelter. Click **Why this plan?** on one (note LB Nagar is skipped: no medicine).
3. Click **Approve all** (or approve one by one). Trucks start driving along their routes.
4. Click **Block a road**. The Route agent re-plans the moving truck: the new route turns purple,
   the ETA updates and the log explains why. You can also click any road on the map to block or re-open it.
5. Open **/activity** to filter by agent and read the reasoning, then **Reset demo** to start again.

## Notes

- Stock, trucks and proposals live in memory and reset on restart; settings and the activity log are stored in SQLite.
- Flooded roads: all non-highway roads in a Critical zone, and low-lying roads in a High zone. Shelter and depot access roads stay open (they sit on higher ground).
- The Claude tool-calling path is optional and was not exercised in development (no key available); the rule-based path is what the tests used.

## Deploy (Render, free)

1. Push this repo to GitHub. 2. On render.com choose New > Blueprint (or Web Service), pick the repo and branch.
3. Build: `pip install -r requirements.txt`. Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`. `render.yaml` and `Procfile` are included.

## Deploy: pages on Vercel/Netlify + server on a Python host

Vercel and Netlify cannot run the long-lived Python server (truck loop, live stream), so the app is deployed in two parts.

1. **Server** (Render, Railway or Fly.io; `render.yaml` and `Procfile` included). Set env vars:
   `RELIEFLINK_CORS_ORIGINS` = your Vercel/Netlify address (e.g. `https://relieflink.vercel.app`), optional `RELIEFLINK_TOKEN`.
2. **Pages** (Vercel or Netlify): import the repo and branch. `vercel.json` / `netlify.toml` publish the `static` folder.
   Set env var `RELIEFLINK_API` = the server address (e.g. `https://relieflink-xxxx.onrender.com`, no trailing slash).
   The build step writes it into `static/config.js`.
3. Quick test without rebuilding: open the pages with `?api=https://your-server` once; the browser remembers it.

## Security

- Optional admin key: set `RELIEFLINK_TOKEN` and every action (trigger, approve, block, reset, settings) requires it; viewing stays open. The browser asks for the key once and remembers it.
- Security headers on every response: CSP, `X-Frame-Options: DENY`, `nosniff`, no referrer, locked-down permissions.
- Input checks on all ids, request size limit, per-IP rate limit (90 actions/min), cap on live connections, API docs endpoints disabled.
- All text shown in the UI is HTML-escaped; no secrets are sent to the browser; the API key is read only from the environment.
