# ReliefLink — Disaster Response Prototype

A mobile-friendly emergency supply coordination demo. Five focused Python agents assess hazards, find stock, assign vehicles, route deliveries, and coordinate human-approved dispatch. It works without an AI key or external weather service; Open-Meteo is tried on flood trigger and falls back to simulated rainfall. Agent decisions use deterministic rules so the demo is repeatable and works offline. If `ANTHROPIC_API_KEY` is set, the orchestrator also makes one optional Anthropic tool call to add a short stock-gap note to the decision log; a failed call falls back silently to the deterministic plan. The default model name is `claude-sonnet-5-5` and can be changed with `ANTHROPIC_MODEL`.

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

Open <http://127.0.0.1:8000>. The OpenStreetMap tiles need an internet connection; the map and controls still load if weather lookup fails. SQLite data is stored in `relief_demo.db` beside `main.py` and is reset by the Reset button.

## Five-step demo

1. Click **Trigger flood**. The hazard agent scores each zone and flags unsafe roads; inventory, fleet, and route agents propose feasible shipments.
2. Review the proposals and decision log. Click **Approve** on a dispatch to send its truck, or **Reject** to release its reserved stock.
3. Click **Block a road** while a truck is moving. The route agent recalculates a path from the truck's current node around the closure.
4. Watch the live map, truck progress, shelter stocks, and agent log update over Server-Sent Events.
5. Click **Reset** to restore the seeded district and start again.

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
