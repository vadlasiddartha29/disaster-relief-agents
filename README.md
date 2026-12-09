# ReliefLink — Disaster Response Prototype

A mobile-friendly emergency supply coordination demo. Five focused Python agents assess hazards, find stock, assign vehicles, route deliveries, and coordinate human-approved dispatch. It works without an AI key or external weather service; Open-Meteo is tried on flood trigger and falls back to simulated rainfall. Agent decisions use deterministic rules so the demo is repeatable and works offline. If `ANTHROPIC_API_KEY` is set, the orchestrator also makes one optional Anthropic tool call to add a short stock-gap note to the decision log; a failed call falls back silently to the deterministic plan. The default model name is `claude-sonnet-5-5` and can be changed with `ANTHROPIC_MODEL`.

## Project overview

ReliefLink demonstrates a response to a district flood warning. It scores flood exposure, checks shelter needs against warehouse stock, selects a suitable truck, plans a safe route, and asks a person to approve each proposed delivery. Approved trucks move across the map. If a road closes, active routes are recalculated and the map shows the detour.

## Architecture

```mermaid
flowchart LR
  UI[Leaflet map and guided controls] <-->|REST and SSE| API[FastAPI app]
  API --> BUS[Shared event bus and decision log]
  API --> DB[(SQLite state and log)]
  WX[Open-Meteo or simulated weather] --> H[Hazard agent]
  H --> I[Inventory agent]
  I --> F[Fleet agent]
  F --> R[Route agent]
  R --> O[Coordinator and human approval]
  O --> API
```

The agents use small Python classes with a single task. Planning is rules-based by default so the demo runs without a key. Weather uses Open-Meteo when available and a simulated warning if the request fails.

## Install and run

Requirements: Python 3.11 or newer.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

macOS / Linux:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Open <http://127.0.0.1:8000>. The OpenStreetMap tiles need an internet connection; the map and controls still load if weather lookup fails. SQLite data is stored in `relief_demo.db` beside `main.py` and is reset by the Reset button. You can use the page on a phone or laptop; the map, guided steps, decision log, proposals, and shelter stock adjust to the screen width.

## Five-step demo

1. Click **Trigger flood**. The hazard agent scores each zone and flags unsafe roads; inventory, fleet, and route agents prepare delivery proposals.
2. Review the deliveries grouped under each shelter. Use **How it works** if you want a quick explanation of the agents.
3. Click **Approve all** for a shelter to send its proposed deliveries. The trucks move on the map and the status banner changes.
4. Click **Block a road**, choose a road on an active truck route, and select **Block road and reroute**. Watch the route change colour and check the coordinator’s explanation in the log.
5. Click **Reset** to restore the starting supplies and run the scenario again.

To inspect the built-in seed counts directly, run `python seed_data.py` from this folder.

## API

- `GET /state` — current zones, shelters, warehouses, vehicles, roads, orders, and event log.
- `POST /trigger_flood` — assess weather and propose deliveries.
- `POST /block_road/{road_id}` — close a road and reroute active deliveries.
- `POST /orders/{id}/approve` and `/reject` — human dispatch decision.
- `GET /events` — Server-Sent Events stream.
- `POST /reset` — restore the seed data.
- `GET /health` — process health.

## Project files

Each agent has one responsibility and publishes timestamped reasoning through `event_bus.py`. `seed_data.py` creates a fictional 25-node Riverside District, 3 warehouses, 5 shelters, and 6 trucks. Orders and decision log snapshots are stored in SQLite. The frontend is a single static Leaflet page.
