/* ReliefLink browser engine: the same five agents as the Python server (hazard, inventory, fleet, route,
   orchestrator), running inside the page. Used automatically when no server is reachable, so the whole app can
   be hosted as static files on Vercel or Netlify. State is saved in localStorage and the truck simulation
   catches up on elapsed time, so it keeps going across page navigations. */
(function () {
  'use strict';
  const KEY = 'rl-engine-v1', REVKEY = 'rl-engine-rev';
  const RISK_ORDER = ['low', 'medium', 'high', 'critical'];
  const RISK_LABEL = { low: 'Low', medium: 'Medium', high: 'High', critical: 'Critical' };
  const ITEMS = ['water', 'food', 'medicine'];
  const UNIT_LABEL = { water: 'L of water', food: 'food packs', medicine: 'medicine kits' };
  const UNIT_KG = { water: 1, food: 1, medicine: 2 };
  const RISK_FACTOR = { low: 0, medium: 0.6, high: 0.85, critical: 1 };
  const SPEED = { highway: 50, arterial: 35, local: 25 }, MAX_SPEED = 50, CIRCUITY = 1.25, TANK_RANGE = 350;
  const DISTRICTS = ['All Hyderabad', 'Old City & Musi', 'Secunderabad & Hussain Sagar', 'Kukatpally & West'];
  const DEFAULTS = { district: 'All Hyderabad', trucks: 6, shelters: 5, weather_mode: 'live', sim_speed: 20 };
  const STATUS_LABEL = { pending: 'Needs approval', in_transit: 'In transit', delivered: 'Delivered', rejected: 'Rejected', waiting: 'Waiting' };

  // ------------------------------------------------------------------ seed data (same as seed_data.py)
  const NODES = {
    W1: ['Secunderabad Central Depot', 17.4399, 78.4983, 'warehouse'], W2: ['Gachibowli Logistics Hub', 17.4401, 78.3489, 'warehouse'],
    W3: ['LB Nagar Relief Store', 17.3457, 78.5522, 'warehouse'], S1: ['Chaderghat Community Hall', 17.3753, 78.5000, 'shelter'],
    S2: ['Amberpet Government School', 17.3950, 78.5190, 'shelter'], S3: ['Khairatabad Primary School', 17.4140, 78.4620, 'shelter'],
    S4: ['KPHB Community Centre', 17.4948, 78.3996, 'shelter'], S5: ['Charminar Relief Camp', 17.3616, 78.4747, 'shelter'],
    J1: ['Paradise Circle', 17.4416, 78.4866], J2: ['Begumpet', 17.4440, 78.4676], J3: ['Ameerpet', 17.4375, 78.4483],
    J4: ['Panjagutta', 17.4260, 78.4510], J5: ['Jubilee Hills Check Post', 17.4326, 78.4071], J6: ['Madhapur', 17.4486, 78.3908],
    J7: ['HITEC City', 17.4435, 78.3772], J8: ['Mehdipatnam', 17.3950, 78.4390], J9: ['Koti', 17.3850, 78.4800],
    J10: ['Dilsukhnagar', 17.3688, 78.5247], J11: ['Uppal', 17.4058, 78.5591], J12: ['Tarnaka', 17.4270, 78.5330],
    J13: ['Malakpet', 17.3750, 78.5160], J14: ['Nampally', 17.3920, 78.4690], J15: ['Lakdikapul', 17.4040, 78.4630],
    J16: ['Tolichowki', 17.4020, 78.4120], J17: ['Kukatpally Y Junction', 17.4849, 78.4138],
  };
  const ROADS = [
    ['W1', 'J1', 'Secunderabad - Paradise Road', 'arterial', 0], ['J1', 'J2', 'SP Road', 'arterial', 0],
    ['J2', 'J3', 'Begumpet - Ameerpet Road', 'arterial', 0], ['J3', 'J4', 'Ameerpet - Panjagutta Road', 'arterial', 0],
    ['J4', 'S3', 'Panjagutta - Khairatabad Road', 'local', 1], ['S3', 'J15', 'Khairatabad - Lakdikapul Road', 'local', 1],
    ['J1', 'J15', 'Tank Bund Road', 'arterial', 1], ['J15', 'J14', 'Lakdikapul - Nampally Road', 'arterial', 0],
    ['J14', 'J9', 'Nampally - Koti Road', 'arterial', 1], ['J14', 'J8', 'Nampally - Mehdipatnam Road', 'arterial', 0],
    ['J9', 'S1', 'Koti - Chaderghat Road', 'local', 1], ['S1', 'J13', 'Chaderghat - Malakpet Road', 'local', 1],
    ['J13', 'J10', 'Malakpet - Dilsukhnagar Road', 'arterial', 1], ['J10', 'W3', 'Dilsukhnagar - LB Nagar Road', 'highway', 0],
    ['J9', 'S5', 'Koti - Charminar Road', 'arterial', 1], ['S5', 'J13', 'Charminar - Malakpet Road', 'local', 1],
    ['S5', 'J10', 'Charminar - Dilsukhnagar Road', 'arterial', 1], ['J1', 'J12', 'Paradise - Tarnaka Road', 'arterial', 0],
    ['J12', 'S2', 'Tarnaka - Amberpet Road', 'local', 1], ['S2', 'J13', 'Amberpet - Malakpet Road', 'local', 1],
    ['S2', 'J9', 'Amberpet - Koti Road', 'arterial', 1], ['J12', 'J11', 'Tarnaka - Uppal Road', 'arterial', 0],
    ['J11', 'J10', 'Uppal - Dilsukhnagar (NH65)', 'highway', 0], ['J4', 'J5', 'Panjagutta - Jubilee Hills Road', 'arterial', 0],
    ['J5', 'J6', 'Jubilee Hills - Madhapur Road', 'arterial', 0], ['J6', 'J7', 'Madhapur - HITEC City Road', 'arterial', 0],
    ['J7', 'W2', 'HITEC City - Gachibowli Road', 'highway', 0], ['J5', 'J16', 'Jubilee Hills - Tolichowki Road', 'local', 0],
    ['J16', 'J8', 'Tolichowki - Mehdipatnam Road', 'arterial', 0], ['J16', 'W2', 'Tolichowki - Gachibowli Road', 'arterial', 0],
    ['J6', 'J17', 'Madhapur - Kukatpally Road', 'arterial', 0], ['J17', 'S4', 'Kukatpally - KPHB Road', 'local', 1],
    ['J17', 'J3', 'Kukatpally - Ameerpet Road', 'arterial', 0], ['J8', 'J4', 'Mehdipatnam - Panjagutta Road', 'arterial', 0],
    ['J5', 'J3', 'Jubilee Hills - Ameerpet Road', 'local', 0], ['J2', 'J4', 'Begumpet - Panjagutta Link', 'local', 0],
  ];
  const ZONES = [
    ['Z1', 'Musi River Basin', [17.3780, 78.4950], 2900, 1.2, 62.0], ['Z2', 'Hussain Sagar Catchment', [17.4200, 78.4700], 2200, 0.8, 31.0],
    ['Z3', 'Kukatpally Nala', [17.4900, 78.4050], 2600, 0.5, 14.0], ['Z4', 'Amberpet-Tarnaka Lowlands', [17.4050, 78.5250], 2300, 1.0, 38.0],
    ['Z5', 'Old City Lowlands', [17.3616, 78.4747], 1800, 1.5, 55.0],
  ];
  const SHELTER_META = { S1: ['Z1', 'Old City & Musi', 450], S5: ['Z5', 'Old City & Musi', 520], S3: ['Z2', 'Secunderabad & Hussain Sagar', 380],
    S2: ['Z4', 'Secunderabad & Hussain Sagar', 320], S4: ['Z3', 'Kukatpally & West', 260] };
  const SHELTER_ORDER = ['S1', 'S3', 'S5', 'S2', 'S4'];
  const WAREHOUSES = { W1: { water: 9000, food: 4200, medicine: 150 }, W2: { water: 7000, food: 3000, medicine: 120 }, W3: { water: 5000, food: 2500, medicine: 14 } };
  const VEHICLES = [['V1', 'Truck T-01', 'W1', 'Large truck', 5000, 92], ['V2', 'Truck T-02', 'W2', 'Large truck', 5000, 85], ['V3', 'Truck T-03', 'W3', 'Medium truck', 3000, 64],
    ['V4', 'Truck T-04', 'W1', 'Medium truck', 3000, 78], ['V5', 'Van T-05', 'W2', 'Light van', 1500, 100], ['V6', 'Van T-06', 'W3', 'Light van', 1500, 88]];

  // ------------------------------------------------------------------ helpers
  const rad = (d) => d * Math.PI / 180;
  const hav = (a, b) => { const dp = rad(b[0] - a[0]), dl = rad(b[1] - a[1]); const h = Math.sin(dp / 2) ** 2 + Math.cos(rad(a[0])) * Math.cos(rad(b[0])) * Math.sin(dl / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
  const riskForRain = (mm) => (mm < 8 ? 'low' : mm < 20 ? 'medium' : mm < 45 ? 'high' : 'critical');
  const rank = (r) => RISK_ORDER.indexOf(r);
  const num = (n) => Number(n).toLocaleString('en-US');
  const now = () => Date.now() / 1000;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const mulberry = (a) => () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const polygon = (c, r, seed, n = 22) => { const rnd = mulberry(seed); const out = []; for (let i = 0; i < n; i++) { const ang = 2 * Math.PI * i / n, rr = r * (0.85 + 0.25 * rnd()); out.push([+(c[0] + rr * Math.cos(ang) / 111320).toFixed(6), +(c[1] + rr * Math.sin(ang) / (111320 * Math.cos(rad(c[0])))).toFixed(6)]); } return out; };
  const fmtItems = (it) => ITEMS.filter((k) => it[k]).map((k) => `${num(it[k])} ${UNIT_LABEL[k]}`).join(', ');
  const loadKg = (it) => Math.round(ITEMS.reduce((a, k) => a + it[k] * UNIT_KG[k], 0) * 10) / 10;

  let S = null;                       // all engine state, plain JSON so it can be saved
  const listeners = [];
  const emit = (name, data) => listeners.forEach((f) => { try { f(name, data); } catch (e) { console.error(e); } });

  function buildWorld(settings) {
    const s = { ...DEFAULTS, ...settings };
    const nodes = {}; Object.entries(NODES).forEach(([id, n]) => { nodes[id] = { id, name: n[0], lat: n[1], lng: n[2], kind: n[3] || 'junction' }; });
    const roads = {};
    ROADS.forEach((r, i) => {
      const id = 'R' + String(i + 1).padStart(2, '0'), pa = [nodes[r[0]].lat, nodes[r[0]].lng], pb = [nodes[r[1]].lat, nodes[r[1]].lng];
      roads[id] = { id, a: r[0], b: r[1], name: r[2], class: r[3], low_lying: !!r[4], km: Math.round(hav(pa, pb) * CIRCUITY * 100) / 100, speed: SPEED[r[3]],
        mid: [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2], blocked: false, flooded: false };
    });
    const zones = {};
    ZONES.forEach((z, i) => { zones[z[0]] = { id: z[0], name: z[1], center: z[2], radius_m: z[3], polygon: polygon(z[2], z[3], i + 7), base_rain: z[4], storm_rain: z[5], rain: z[4], live_rain: null, risk: riskForRain(z[4]) }; });
    const chosen = SHELTER_ORDER.filter((id) => s.district === 'All Hyderabad' || SHELTER_META[id][1] === s.district).slice(0, Math.max(1, +s.shelters));
    const rnd = mulberry(42), shelters = {};
    chosen.forEach((id) => {
      const [zone, district, people] = SHELTER_META[id];
      const target = { water: people * 3, food: people, medicine: Math.max(1, Math.ceil(people / 30)) };
      const u = (a, b) => a + (b - a) * rnd();
      shelters[id] = { id, name: nodes[id].name, zone, district, people, target, stock: { water: Math.floor(target.water * u(0.10, 0.22)), food: Math.floor(target.food * u(0.10, 0.22)), medicine: Math.floor(target.medicine * u(0.05, 0.2)) } };
    });
    const warehouses = {}; Object.entries(WAREHOUSES).forEach(([id, st]) => { warehouses[id] = { id, name: nodes[id].name, stock: { ...st }, initial: { ...st } }; });
    const vehicles = {}; VEHICLES.slice(0, Math.max(1, +s.trucks)).forEach((v) => { vehicles[v[0]] = { id: v[0], name: v[1], depot: v[2], type: v[3], capacity_kg: v[4], fuel_pct: v[5], status: 'available', order_id: null }; });
    return { nodes, roads, zones, shelters, warehouses, vehicles };
  }

  function newState(settings, epoch) {
    return { world: buildWorld(settings), settings: { ...DEFAULTS, ...settings }, orders: [], seq: 0, flood_active: false, planning: false, last_reroute_at: 0,
      human_blocks: 0, epoch: epoch || 1, rev: 0, lastTick: now(), events: [], next_event_id: 1,
      hz: { storm: false, source: 'simulated', updated_at: null, fallback_reason: '', announced: false } };
  }

  // ------------------------------------------------------------------ persistence
  function save() { S.rev = (S.rev || 0) + 1; try { localStorage.setItem(KEY, JSON.stringify(S)); localStorage.setItem(REVKEY, String(S.rev)); } catch (e) { /* storage full: keep running in memory */ } }
  function sync() {
    try { const r = +localStorage.getItem(REVKEY) || 0; if (r > S.rev) { const st = JSON.parse(localStorage.getItem(KEY)); if (st) { const epochChanged = st.epoch !== S.epoch; S = st; emit('state', state()); return epochChanged; } } } catch (e) { /* ignore */ }
    return false;
  }

  // ------------------------------------------------------------------ event bus
  function publish(agent, text, reasoning = '', level = 'info', orderId = null) {
    const d = new Date(), p = (n) => String(n).padStart(2, '0');
    const ev = { id: S.next_event_id++, ts: now(), time: `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`, agent, text, reasoning, level, order_id: orderId };
    S.events.push(ev); if (S.events.length > 500) S.events = S.events.slice(-500);
    emit('message', ev); return ev;
  }
  function say(agent, text, why = '', level = 'info', order = null) { publish(agent, text, why, level, order ? order.id : null); if (order) order.reasoning.push({ agent, text, why }); }

  // ------------------------------------------------------------------ route agent
  const usable = (r) => !r.blocked && !r.flooded;
  const coord = (id) => [S.world.nodes[id].lat, S.world.nodes[id].lng];
  function nodePath(src, dst) {
    if (src === dst) return [src];
    const adj = {};
    Object.values(S.world.roads).forEach((r) => { if (usable(r)) { const w = r.km / r.speed * 60; (adj[r.a] = adj[r.a] || []).push([r.b, w]); (adj[r.b] = adj[r.b] || []).push([r.a, w]); } });
    if (!adj[src] || !adj[dst]) return null;
    const g = { [src]: 0 }, f = { [src]: hav(coord(src), coord(dst)) / MAX_SPEED * 60 }, prev = {}, open = new Set([src]), closed = new Set();
    while (open.size) {
      let u = null; open.forEach((n) => { if (u === null || f[n] < f[u]) u = n; });
      if (u === dst) { const p = [u]; while (prev[p[0]]) p.unshift(prev[p[0]]); return p; }
      open.delete(u); closed.add(u);
      (adj[u] || []).forEach(([v, w]) => { if (closed.has(v)) return; const ng = g[u] + w; if (g[v] === undefined || ng < g[v]) { g[v] = ng; prev[v] = u; f[v] = ng + hav(coord(v), coord(dst)) / MAX_SPEED * 60; open.add(v); } });
    }
    return null;
  }
  const roadBetween = (a, b) => Object.values(S.world.roads).find((r) => (r.a === a && r.b === b) || (r.a === b && r.b === a)).id;
  function buildRoute(points, nodes, segRoads) {
    const cum = [0], segMin = [];
    segRoads.forEach((rid, i) => { const r = S.world.roads[rid]; const full = nodes[i] !== null && nodes[i + 1] !== null; const km = full ? r.km : hav(points[i], points[i + 1]) * CIRCUITY; segMin.push(km / r.speed * 60); cum.push(cum[cum.length - 1] + km); });
    return { nodes, points, seg_roads: segRoads, cum_km: cum.map((c) => Math.round(c * 1000) / 1000), seg_min: segMin, distance_km: Math.round(cum[cum.length - 1] * 100) / 100, time_min: Math.round(segMin.reduce((a, b) => a + b, 0) * 10) / 10, version: 1, rerouted: false };
  }
  function plan(src, dst) {
    const path = nodePath(src, dst); if (!path || path.length < 2) return null;
    const seg = []; for (let i = 0; i < path.length - 1; i++) seg.push(roadBetween(path[i], path[i + 1]));
    return buildRoute(path.map(coord), path.slice(), seg);
  }
  const distanceKm = (a, b) => { const r = plan(a, b); return r ? r.distance_km : null; };
  function describeRoute(route) { const n = route.nodes.filter(Boolean).map((id) => S.world.nodes[id].name); return n.length <= 4 ? n.join(' → ') : [n[0], n[1], '…', n[n.length - 2], n[n.length - 1]].join(' → '); }
  function segAt(route, p) { const c = route.cum_km; for (let i = 0; i < c.length - 1; i++) if (p < c[i + 1]) return i; return Math.max(0, c.length - 2); }
  function position(route, p) {
    const c = route.cum_km, pts = route.points; if (p <= 0) return pts[0].slice(); if (p >= c[c.length - 1]) return pts[pts.length - 1].slice();
    const i = segAt(route, p), f = (p - c[i]) / ((c[i + 1] - c[i]) || 1e-9);
    return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f];
  }
  function etaRemaining(route, p) {
    let t = 0; route.seg_min.forEach((m, i) => { const len = route.cum_km[i + 1] - route.cum_km[i]; if (p >= route.cum_km[i + 1]) return; const fr = p <= route.cum_km[i] ? 1 : (route.cum_km[i + 1] - p) / (len || 1e-9); t += m * fr; });
    return Math.round(t * 10) / 10;
  }
  function brokenAhead(route, p) { const st = segAt(route, p); for (const rid of route.seg_roads.slice(st)) if (!usable(S.world.roads[rid])) return rid; return null; }
  function replan(route, p, dest) {
    const roads = S.world.roads, i = segAt(route, p), cur = position(route, p), curRid = route.seg_roads[i], road = roads[curRid], next = route.nodes[i + 1];
    const prev = road.b === next ? road.a : road.b, options = []; if (usable(road)) options.push(next); options.push(prev);
    const cands = [];
    options.forEach((start) => { const path = nodePath(start, dest); if (!path) return; const seg = [curRid]; for (let k = 0; k < path.length - 1; k++) seg.push(roadBetween(path[k], path[k + 1])); cands.push(buildRoute([cur].concat(path.map(coord)), [null].concat(path), seg)); });
    if (!cands.length) return null;
    const best = cands.reduce((a, b) => (b.time_min < a.time_min ? b : a)); best.version = route.version + 1; best.rerouted = true; return best;
  }

  // ------------------------------------------------------------------ hazard agent
  async function refreshWeather() {
    const zones = Object.values(S.world.zones), mode = S.settings.weather_mode, ep = S.epoch; let live = null;
    if (mode === 'live') {
      try {
        const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 5000);
        const url = `https://api.open-meteo.com/v1/forecast?latitude=${zones.map((z) => z.center[0].toFixed(4)).join(',')}&longitude=${zones.map((z) => z.center[1].toFixed(4)).join(',')}&current=precipitation&timezone=auto`;
        const r = await fetch(url, { signal: ctl.signal }); clearTimeout(to);
        let j = await r.json(); if (!Array.isArray(j)) j = [j];
        live = j.map((d) => +d.current.precipitation); if (live.length !== zones.length || live.some(isNaN)) throw new Error('bad data');
        S.hz.source = 'live'; S.hz.fallback_reason = '';
      } catch (e) {
        S.hz.fallback_reason = 'Open-Meteo could not be reached';
        if (!S.hz.announced && S.epoch === ep) { publish('hazard', 'Live weather is unavailable, so I am using simulated rainfall.', `The Open-Meteo request failed (${e.name}). Falling back to simulated weather so planning can continue. The dashboard shows a 'Simulated weather' badge.`, 'warning'); S.hz.announced = true; }
      }
    } else { S.hz.source = 'simulated'; S.hz.fallback_reason = 'Simulated weather chosen in Settings'; }
    if (S.epoch !== ep) return;
    if (!live) S.hz.source = 'simulated';
    zones.forEach((z, i) => { z.live_rain = live ? live[i] : null; }); S.hz.updated_at = now(); applyRain();
  }
  function applyRain() { Object.values(S.world.zones).forEach((z) => { const base = z.live_rain !== null && z.live_rain !== undefined ? z.live_rain : z.base_rain; z.rain = Math.round((base + (S.hz.storm ? z.storm_rain : 0)) * 10) / 10; z.risk = riskForRain(z.rain); }); }
  function zoneOfPoint(lat, lng) { let best = null; Object.values(S.world.zones).forEach((z) => { if (hav([lat, lng], z.center) * 1000 <= z.radius_m && (!best || rank(z.risk) > rank(best.risk))) best = z; }); return best; }
  function assessRoads() {
    const newly = [], nodes = S.world.nodes;
    Object.values(S.world.roads).forEach((r) => {
      const touches = nodes[r.a].kind !== 'junction' || nodes[r.b].kind !== 'junction', z = zoneOfPoint(r.mid[0], r.mid[1]); let flood = false;
      if (z && !touches && r.class !== 'highway') flood = z.risk === 'critical' || (z.risk === 'high' && r.low_lying);
      if (flood && !r.flooded) newly.push(r.id); r.flooded = flood;
    });
    return newly;
  }
  async function triggerStorm() {
    const ep = S.epoch; S.hz.storm = true; await refreshWeather(); if (S.epoch !== ep) return;
    const zones = Object.values(S.world.zones).sort((a, b) => b.rain - a.rain), worst = zones[0];
    const src = S.hz.source === 'live' ? 'live readings plus a storm scenario' : 'simulated rainfall';
    publish('hazard', `Flood alert! Heavy rain over ${worst.name} (${Math.round(worst.rain)} mm/h): risk is ${RISK_LABEL[worst.risk].toUpperCase()}.`,
      `Rainfall per zone is ${zones.map((z) => `${z.name} ${Math.round(z.rain)} mm/h`).join(', ')} (from ${src}). Risk bands: under 8 mm/h low, 8-20 medium, 20-45 high, above 45 critical.`, 'alert');
    const newly = assessRoads();
    if (newly.length) { const names = newly.map((r) => S.world.roads[r].name); publish('hazard', `${newly.length} road(s) are unsafe because of flooding: ${names.slice(0, 4).join(', ')}${names.length > 4 ? '…' : ''}.`, 'A road is marked unsafe when it lies in a critical-risk zone, or in a high-risk zone and is low-lying. Access roads to shelters and depots stay open because they sit on higher ground. The Route agent will avoid every unsafe road.', 'warning'); }
    else publish('hazard', 'No roads are flooded yet, but I am watching the rising water.', 'No road met the flooding rule.');
  }
  const exposedShelters = () => Object.values(S.world.shelters).filter((s) => rank(S.world.zones[s.zone].risk) >= 1).sort((a, b) => rank(S.world.zones[b.zone].risk) - rank(S.world.zones[a.zone].risk));

  // ------------------------------------------------------------------ inventory + fleet
  function shortage(sid) { const s = S.world.shelters[sid], f = RISK_FACTOR[S.world.zones[s.zone].risk], o = {}; ITEMS.forEach((k) => { o[k] = Math.max(0, Math.ceil((s.target[k] - s.stock[k]) * f)); }); return o; }
  const covered = (sid) => S.orders.some((o) => o.shelter_id === sid && ['pending', 'in_transit', 'waiting'].includes(o.status));
  function candidates(sid, need) {
    const out = [];
    Object.values(S.world.warehouses).forEach((w) => { const d = distanceKm(w.id, sid); if (d === null) return; const missing = {}; ITEMS.forEach((k) => { missing[k] = Math.max(0, need[k] - w.stock[k]); }); out.push({ warehouse: w, km: d, missing, sufficient: !ITEMS.some((k) => missing[k]) }); });
    return out.sort((a, b) => a.km - b.km);
  }
  const explain = (c) => c.map((x) => x.sufficient ? `${x.warehouse.name} (${x.km.toFixed(1)} km) has enough of everything` : `${x.warehouse.name} (${x.km.toFixed(1)} km) is short of ${ITEMS.filter((k) => x.missing[k]).map((k) => `${x.missing[k]} ${UNIT_LABEL[k]}`).join(', ')}`).join('; ') + '.';
  const adjust = (wid, it, sign) => ITEMS.forEach((k) => { S.world.warehouses[wid].stock[k] += sign * it[k]; });
  const level = (sid) => { const s = S.world.shelters[sid]; const fr = ITEMS.map((k) => Math.min(1, s.stock[k] / Math.max(1, s.target[k]))); return Math.round(fr.reduce((a, b) => a + b, 0) / fr.length * 100) / 100; };
  const rangeKm = (v) => v.fuel_pct / 100 * TANK_RANGE;
  function fleetCheck(v, load, trip) {
    if (v.status === 'maintenance') return `${v.name} is in maintenance`;
    if (v.status !== 'available') return `${v.name} is already on a delivery`;
    if (v.capacity_kg < load) return `${v.name} carries only ${Math.round(v.capacity_kg)} kg but the load is ${Math.round(load)} kg`;
    if (rangeKm(v) < trip * 2) return `${v.name} has fuel for ${Math.round(rangeKm(v))} km but the round trip is ${Math.round(trip * 2)} km`;
    return null;
  }
  function fleetSelect(depot, load, trip) {
    const here = Object.values(S.world.vehicles).filter((v) => v.depot === depot), dn = S.world.warehouses[depot].name;
    if (!here.length) return [null, `There are no trucks based at ${dn}.`];
    const ok = [], why = []; here.forEach((v) => { const r = fleetCheck(v, load, trip); if (r) why.push(r); else ok.push(v); });
    if (!ok.length) return [null, `No truck at ${dn} can take this: ${why.join('; ')}.`];
    ok.sort((a, b) => a.capacity_kg - b.capacity_kg || b.fuel_pct - a.fuel_pct); const b = ok[0];
    return [b, `${b.name} (${b.type}, ${Math.round(b.capacity_kg)} kg, ${Math.round(b.fuel_pct)}% fuel) is the smallest truck at ${dn} that fits the ${Math.round(load)} kg load and the ${Math.round(trip * 2)} km round trip.` + (why.length ? ` Ruled out: ${why.join('; ')}.` : '')];
  }

  // ------------------------------------------------------------------ orchestrator
  const orderById = (id) => S.orders.find((o) => o.id === id);
  const roadNames = (ids) => ids.map((r) => S.world.roads[r].name).join(', ');
  async function nap(ms, ep) { await sleep(ms); if (S.epoch !== ep) throw new Error('cancelled'); }

  function banner() {
    const tr = S.orders.filter((o) => o.status === 'in_transit'), pe = S.orders.some((o) => o.status === 'pending'), wa = S.orders.some((o) => o.status === 'waiting');
    if (S.planning) return { key: 'planning', text: 'Flood detected, agents planning', tone: 'alert' };
    if (tr.length && now() - S.last_reroute_at < 12) return { key: 'rerouting', text: 'Rerouting around blocked road', tone: 'warning' };
    if (tr.length) return { key: 'delivering', text: 'Deliveries in progress', tone: 'ok' };
    if (pe) return { key: 'review', text: 'Proposals are ready. Waiting for your approval', tone: 'alert' };
    if (wa) return { key: 'waiting', text: 'Some deliveries are waiting for a truck or a safe road', tone: 'warning' };
    if (S.flood_active && S.orders.length) return S.orders.some((o) => o.status === 'delivered') ? { key: 'done', text: 'Deliveries complete. Shelters are resupplied', tone: 'ok' } : { key: 'idle_rejected', text: 'No deliveries approved. Trigger the flood again to re-plan', tone: 'idle' };
    return { key: 'idle', text: 'Waiting for flood alert', tone: 'idle' };
  }

  async function runFlood(ep) {
    try {
      await triggerStorm(); if (S.epoch !== ep) return; emitState(); await nap(500, ep);
      await onRoadsChanged(); await planAll(ep);
    } catch (e) {
      if (S.epoch !== ep) return;
      publish('orchestrator', 'Something went wrong while planning, so I stopped safely.', `Internal error: ${e.name}. You can press Trigger flood again.`, 'warning');
    } finally { if (S.epoch === ep) { S.planning = false; emitState(); } }
  }
  async function planAll(ep) {
    const exposed = exposedShelters().filter((s) => !covered(s.id));
    if (!exposed.length) { say('orchestrator', 'Every exposed shelter already has a delivery plan.', 'Nothing new to propose.'); return; }
    say('inventory', `${exposed.length} shelter(s) in flood zones are short of supplies.`, 'Shortage = (target stock - current stock) x share by risk (medium 60%, high 85%, critical 100%). Targets are 3 L of water, 1 food pack and 1/30 medicine kit per person. ' + exposed.map((s) => `${s.name}: ${fmtItems(shortage(s.id)) || 'nothing'}`).join('; ') + '.');
    await nap(500, ep);
    for (const s of exposed) { await planShelter(s, ep); emitState(); await nap(300, ep); }
    const n = S.orders.filter((o) => o.status === 'pending').length;
    say('orchestrator', n ? `${n} delivery proposal(s) are ready for your review.` : 'I could not prepare a ready-to-send proposal. See the notes on each shelter.', 'One proposal per shelter, each combining water, food and medicine in a single truck. Nothing leaves the depot until a person approves it.', n ? 'success' : 'warning');
  }
  async function planShelter(shelter, ep) {
    const need = shortage(shelter.id), risk = S.world.zones[shelter.zone].risk;
    if (!ITEMS.some((k) => need[k])) { say('inventory', `${shelter.name} already has enough stock.`, 'No shortage to cover.'); return; }
    S.seq += 1;
    const o = { id: 'ORD-' + String(S.seq).padStart(3, '0'), shelter_id: shelter.id, shelter_name: shelter.name, zone_id: shelter.zone, risk, status: 'waiting', items: need, load_kg: loadKg(need), depot_id: null, depot_name: null, vehicle_id: null, vehicle_name: null, route: null, old_points: null, progress_km: 0, km_driven: 0, stuck: false, created_at: now(), approved_at: null, delivered_at: null, reroutes: 0, partial: false, hold_reason: '', reasoning: [] };
    S.orders.push(o); await assign(o, true, ep);
  }
  async function assign(o, narrate, ep) {
    const shelter = S.world.shelters[o.shelter_id], need = shortage(shelter.id);
    if (!ITEMS.some((k) => need[k])) { o.status = 'rejected'; o.hold_reason = 'Shelter no longer needs supplies'; return false; }
    const cands = candidates(shelter.id, need); o.items = need; o.load_kg = loadKg(need);
    const sname = shelter.name, riskTxt = RISK_LABEL[S.world.zones[shelter.zone].risk].toLowerCase();
    say('inventory', `${sname} needs ${fmtItems(need)} (about ${num(Math.round(o.load_kg))} kg).`, `${shelter.people} people shelter there. Current stock is ${fmtItems(shelter.stock)}. The flood risk around it is ${riskTxt}, which sets how much of the gap I cover.`, 'info', o);
    if (!cands.length) { o.hold_reason = 'No depot can reach this shelter by a safe road right now'; say('route', `No safe road leads to ${sname} from any depot at the moment.`, 'Every path is blocked or flooded. I will try again as soon as a road changes.', 'warning', o); return false; }
    const sufficient = cands.filter((c) => c.sufficient), partial = !sufficient.length;
    const ordered = partial ? cands.slice().sort((a, b) => ITEMS.reduce((s, k) => s + a.missing[k], 0) - ITEMS.reduce((s, k) => s + b.missing[k], 0) || a.km - b.km) : sufficient;
    const notes = []; let chosen = null, vehicle = null;
    for (const c of ordered) {
      const items = partial ? Object.fromEntries(ITEMS.map((k) => [k, Math.min(need[k], c.warehouse.stock[k])])) : need;
      const [v, msg] = fleetSelect(c.warehouse.id, loadKg(items), c.km); notes.push(msg); if (v) { chosen = c; vehicle = v; break; }
    }
    if (!chosen) { o.hold_reason = 'No truck is free for this delivery yet'; say('fleet', `No truck is available for ${sname} right now.`, notes.join(' ') + ' I will assign one as soon as a truck is free.', 'warning', o); return false; }
    const w = chosen.warehouse, items = partial ? Object.fromEntries(ITEMS.map((k) => [k, Math.min(need[k], w.stock[k])])) : need;
    if (partial && !ITEMS.some((k) => items[k])) { o.hold_reason = 'Warehouses are out of stock'; say('inventory', `No warehouse has stock for ${sname}.`, explain(cands), 'warning', o); return false; }
    o.items = items; o.load_kg = loadKg(items); o.partial = partial;
    const skipped = cands.some((c) => c.km < chosen.km && !c.sufficient);
    say('inventory', `Sending from ${w.name} (${chosen.km.toFixed(1)} km by road)` + (partial ? ', the best-stocked depot. Part of the need stays open.' : ', the nearest depot with enough stock.'), explain(cands) + (skipped ? ' Nearer depots were skipped because they cannot supply the full load.' : ''), 'info', o);
    if (narrate) await nap(250, ep);
    say('fleet', `${vehicle.name} is assigned to this delivery.`, fleetSelect(w.id, o.load_kg, chosen.km)[1], 'info', o);
    if (narrate) await nap(250, ep);
    const route = plan(w.id, shelter.id);
    if (!route) { o.hold_reason = 'No safe road right now'; say('route', `No safe road from ${w.name} to ${sname}.`, 'All paths are blocked or flooded.', 'warning', o); return false; }
    const avoided = Object.values(S.world.roads).filter((r) => !usable(r)).map((r) => r.id);
    say('route', `Route planned: ${describeRoute(route)}, ${route.distance_km.toFixed(1)} km, about ${Math.round(route.time_min)} min.`, 'A* search on the road graph, weighing each road by travel time. ' + (avoided.length ? `Left out unsafe roads: ${roadNames(avoided)}.` : 'No roads are currently unsafe.'), 'info', o);
    adjust(w.id, items, -1); vehicle.status = 'reserved'; vehicle.order_id = o.id;
    Object.assign(o, { depot_id: w.id, depot_name: w.name, vehicle_id: vehicle.id, vehicle_name: vehicle.name, route, progress_km: 0, status: 'pending', hold_reason: '' });
    say('orchestrator', `Proposal ready: ${vehicle.name} carries ${fmtItems(items)} from ${w.name} to ${sname}. ETA ${Math.round(route.time_min)} min. Needs your approval.`, 'I combined water, food and medicine into one trip so the shelter gets everything together. Stock and the truck are held for you but nothing moves until you approve.', 'success', o);
    return true;
  }
  async function retryWaiting() {
    for (const o of S.orders.filter((x) => x.status === 'waiting')) {
      if (o.vehicle_id) { const r = plan(o.depot_id, o.shelter_id); if (r) { o.route = r; o.status = 'pending'; o.hold_reason = ''; say('route', `A safe road is open again for ${o.shelter_name}: ${describeRoute(r)}, ${r.distance_km.toFixed(1)} km.`, '', 'success', o); } }
      else if (await assign(o, false, S.epoch)) say('orchestrator', `A truck and route are now available for ${o.shelter_name}.`, '', 'success', o);
    }
  }
  function release(o) { if (o.vehicle_id && o.depot_id) { adjust(o.depot_id, o.items, 1); const v = S.world.vehicles[o.vehicle_id]; v.status = 'available'; v.order_id = null; } o.vehicle_id = o.vehicle_name = null; }
  async function approve(id) {
    const o = orderById(id); if (!o) return { ok: false, message: 'That delivery proposal was not found.' };
    if (o.status !== 'pending') return { ok: false, message: `This proposal is already '${STATUS_LABEL[o.status] || o.status}'.` };
    if (brokenAhead(o.route, 0)) return { ok: false, message: 'The planned road just became unsafe. The Route agent is re-planning.' };
    o.status = 'in_transit'; o.approved_at = now(); o.progress_km = 0; S.world.vehicles[o.vehicle_id].status = 'in_transit';
    say('human', `You approved the delivery to ${o.shelter_name}.`, 'Human decision.', 'success', o);
    say('orchestrator', `Dispatching ${o.vehicle_name} from ${o.depot_name}. ETA ${Math.round(o.route.time_min)} min.`, 'Approved by a person. I will follow the truck and ask the Route agent to re-plan if a road changes.', 'info', o);
    emitState(); return { ok: true, message: 'Delivery dispatched.' };
  }
  async function reject(id) {
    const o = orderById(id); if (!o) return { ok: false, message: 'That delivery proposal was not found.' };
    if (!['pending', 'waiting'].includes(o.status)) return { ok: false, message: 'This truck is already on the road, so it can no longer be rejected.' };
    release(o); o.status = 'rejected';
    say('human', `You rejected the delivery to ${o.shelter_name}.`, 'Human decision.', 'warning', o);
    say('orchestrator', `Proposal for ${o.shelter_name} cancelled. Stock and truck are free again.`, 'Press Trigger flood again if you want the agents to plan a new proposal for this shelter.', 'info', o);
    await retryWaiting(); emitState(); return { ok: true, message: 'Proposal rejected.' };
  }
  async function setBlocked(id, blocked) {
    const r = S.world.roads[id]; if (!r) return { ok: false, status: 404, message: 'That road was not found.' };
    if (r.blocked === blocked) return { ok: true, message: `${r.name} is already ${blocked ? 'blocked' : 'open'}.` };
    r.blocked = blocked;
    if (blocked) { S.human_blocks += 1; publish('human', `You blocked ${r.name}.`, 'A road was reported impassable (for example a collapsed bridge or deep water).', 'alert'); publish('hazard', `${r.name} is now closed to traffic.`, 'Reported by a person on the ground. I passed it to the Route agent.', 'warning'); }
    else publish('human', `You re-opened ${r.name}.`, 'Road reported clear again.', 'success');
    await onRoadsChanged(); emitState(); return { ok: true, message: `${r.name} ${blocked ? 'blocked' : 're-opened'}.` };
  }
  async function onRoadsChanged() {
    const roads = S.world.roads;
    for (const o of S.orders.slice()) {
      if (o.status === 'pending' && o.route) {
        const bad = brokenAhead(o.route, 0);
        if (bad) {
          const route = plan(o.depot_id, o.shelter_id);
          if (route) { const old = o.route; route.version = old.version + 1; route.rerouted = true; o.old_points = old.points; o.route = route; o.reroutes += 1; say('route', `Proposal for ${o.shelter_name} re-planned before dispatch: ${roads[bad].name} is unsafe.`, `New path ${describeRoute(route)} is ${route.distance_km.toFixed(1)} km (was ${old.distance_km.toFixed(1)} km), about ${Math.round(route.time_min)} min (was ${Math.round(old.time_min)} min).`, 'warning', o); }
          else { o.status = 'waiting'; o.hold_reason = 'No safe road right now'; say('route', `No safe road to ${o.shelter_name} after ${roads[bad].name} closed.`, 'The proposal is on hold. Truck and stock stay reserved until a road reopens.', 'warning', o); }
        }
      } else if (o.status === 'in_transit' && o.route) { const bad = brokenAhead(o.route, o.progress_km); if (bad || o.stuck) rerouteMoving(o, bad); }
    }
    await retryWaiting();
  }
  function rerouteMoving(o, bad) {
    const roads = S.world.roads, old = o.route, oldEta = etaRemaining(old, o.progress_km), seg = segAt(old, o.progress_km), onBad = roads[old.seg_roads[seg]];
    const nu = replan(old, o.progress_km, o.shelter_id), name = bad ? roads[bad].name : 'a closed road', state = bad && roads[bad].blocked ? 'blocked' : 'flooded';
    if (!nu) { o.stuck = true; say('route', `${o.vehicle_name} is waiting: there is no safe road to ${o.shelter_name} after ${name} closed.`, "I removed every blocked or flooded road from the graph and found no path from the truck's position. I will search again whenever a road changes.", 'alert', o); return; }
    const turn = !usable(onBad); o.old_points = old.points; o.route = nu; o.progress_km = 0; o.stuck = false; o.reroutes += 1; S.last_reroute_at = now();
    say('route', `${o.vehicle_name} re-routed around ${name}. New ETA ${Math.round(nu.time_min)} min (was ${Math.round(oldEta)} min).`, `${name} became ${state} while the truck was heading to ${o.shelter_name}. I removed it from the road graph and ran A* again from the truck's current position${turn ? ', turning it back because it was on the closed road' : ''}. New path: ${nu.points.length < 8 ? describeRoute(nu) : (nu.points.length - 1) + ' road segments'}, ${nu.distance_km.toFixed(1)} km remaining.`, 'warning', o);
    say('orchestrator', `Noted: ${o.vehicle_name} is on a new route to ${o.shelter_name}.`, 'I kept the same load and truck, only the path changed.', 'info', o);
  }
  function complete(o) {
    o.status = 'delivered'; o.delivered_at = now();
    ITEMS.forEach((k) => { S.world.shelters[o.shelter_id].stock[k] += o.items[k]; });
    const v = S.world.vehicles[o.vehicle_id]; v.status = 'available'; v.order_id = null; v.fuel_pct = Math.round(Math.max(5, v.fuel_pct - o.km_driven * 2 / TANK_RANGE * 100) * 10) / 10;
    say('orchestrator', `Delivered! ${o.shelter_name} received ${fmtItems(o.items)}.`, `${o.vehicle_name} arrived after ${o.km_driven.toFixed(1)} km and is heading back to the depot, so it is available again (fuel updated for the round trip).`, 'success', o);
    say('inventory', `${o.shelter_name} stock updated.`, `Now holding ${fmtItems(S.world.shelters[o.shelter_id].stock)}.`, 'info', o);
  }
  function trucks() {
    return S.orders.filter((o) => o.status === 'in_transit' && o.route).map((o) => ({ order_id: o.id, vehicle_name: o.vehicle_name, stuck: o.stuck, pos: position(o.route, o.progress_km), eta_min: etaRemaining(o.route, o.progress_km),
      progress_pct: Math.round(Math.min(100, o.progress_km / Math.max(0.01, o.route.cum_km[o.route.cum_km.length - 1]) * 100) * 10) / 10, rerouted: o.route.rerouted }));
  }
  function orderView(o) {
    const v = {}; ['id', 'shelter_id', 'shelter_name', 'zone_id', 'risk', 'status', 'items', 'load_kg', 'depot_id', 'depot_name', 'vehicle_id', 'vehicle_name', 'stuck', 'created_at', 'approved_at', 'delivered_at', 'reroutes', 'partial', 'hold_reason', 'reasoning', 'old_points'].forEach((k) => { v[k] = o[k]; });
    const r = o.route; v.route = null;
    if (r) {
      const seg = segAt(r, o.progress_km), total = r.cum_km[r.cum_km.length - 1];
      v.route = { points: r.points, distance_km: r.distance_km, time_min: r.time_min, version: r.version, rerouted: r.rerouted, via: r.points.length < 9 ? describeRoute(r) : '', road_ids_ahead: o.status === 'in_transit' ? r.seg_roads.slice(seg) : r.seg_roads, road_ids: r.seg_roads };
      v.eta_min = o.status === 'in_transit' ? etaRemaining(r, o.progress_km) : r.time_min; v.progress_pct = Math.round(Math.min(100, o.progress_km / Math.max(0.01, total) * 100) * 10) / 10; v.position = position(r, o.progress_km); v.distance_km = r.distance_km;
    }
    return v;
  }
  function state(includeEvents) {
    const w = S.world;
    const shelters = Object.values(w.shelters).map((s) => ({ ...s, level: level(s.id), risk: w.zones[s.zone].risk, lat: w.nodes[s.id].lat, lng: w.nodes[s.id].lng, need: shortage(s.id) }));
    const st = {
      banner: banner(), epoch: S.epoch, flood_active: S.flood_active, planning: S.planning,
      weather: { source: S.hz.source, label: S.hz.source === 'live' ? 'Live weather' : 'Simulated weather', reason: S.hz.fallback_reason, updated_at: S.hz.updated_at },
      ai: { enabled: false, label: 'Built-in rules' }, settings: S.settings, districts: DISTRICTS,
      nodes: Object.values(w.nodes), roads: Object.values(w.roads).map((r) => ({ id: r.id, a: r.a, b: r.b, name: r.name, class: r.class, km: r.km, blocked: r.blocked, flooded: r.flooded })),
      zones: Object.values(w.zones).map((z) => ({ id: z.id, name: z.name, center: z.center, polygon: z.polygon, rain: z.rain, risk: z.risk, live_rain: z.live_rain, radius_m: z.radius_m })),
      shelters, warehouses: Object.values(w.warehouses).map((x) => ({ ...x, lat: w.nodes[x.id].lat, lng: w.nodes[x.id].lng })), vehicles: Object.values(w.vehicles),
      orders: S.orders.map(orderView), trucks: trucks(),
      counts: Object.fromEntries(['pending', 'in_transit', 'delivered', 'rejected', 'waiting'].map((s) => [s, S.orders.filter((o) => o.status === s).length])),
      human_blocks: S.human_blocks, server_time: now(),
    };
    if (includeEvents) st.events = S.events.slice(-300);
    return st;
  }
  function emitState() { save(); emit('state', state()); }
  function report() {
    const done = S.orders.filter((o) => o.status === 'delivered'), sum = (f) => done.reduce((a, o) => a + f(o), 0);
    return { flood_active: S.flood_active, proposals: S.orders.length, delivered: done.length, in_transit: S.orders.filter((o) => o.status === 'in_transit').length, rejected: S.orders.filter((o) => o.status === 'rejected').length,
      people_helped: sum((o) => S.world.shelters[o.shelter_id].people), water_litres: sum((o) => o.items.water), food_packs: sum((o) => o.items.food), medicine_kits: sum((o) => o.items.medicine),
      km_driven: Math.round(S.orders.reduce((a, o) => a + o.km_driven, 0) * 10) / 10, reroutes: S.orders.reduce((a, o) => a + o.reroutes, 0),
      roads_blocked: Object.values(S.world.roads).filter((r) => r.blocked).length, roads_flooded: Object.values(S.world.roads).filter((r) => r.flooded).length, decisions_logged: S.events.length,
      deliveries: S.orders.map((o) => ({ id: o.id, shelter: o.shelter_name, depot: o.depot_name, truck: o.vehicle_name, status: o.status, items: o.items, reroutes: o.reroutes })) };
  }

  // ------------------------------------------------------------------ simulation
  function stepSim(dt) {
    let changed = false; const mult = +S.settings.sim_speed || 20;
    S.orders.forEach((o) => {
      if (o.status !== 'in_transit' || o.stuck) return;
      const r = o.route, seg = segAt(r, o.progress_km), kmh = S.world.roads[r.seg_roads[seg]].speed, step = kmh / 3600 * mult * dt;
      o.progress_km += step; o.km_driven += step;
      if (o.progress_km >= r.cum_km[r.cum_km.length - 1] - 1e-6) { complete(o); changed = true; }
    });
    return changed;
  }
  let ticking = false;
  async function tick() {
    if (ticking || !S) return; ticking = true;
    try {
      sync();
      const t = now(); let dt = Math.min(t - S.lastTick, 900); S.lastTick = t; let changed = false;
      while (dt > 0.0001) { const step = Math.min(1, dt); if (stepSim(step)) changed = true; dt -= step; }
      if (changed) { await retryWaiting(); emitState(); }
      else if (S.orders.some((o) => o.status === 'in_transit') || t - S.last_reroute_at < 13) { save(); emit('tick', { banner: banner(), trucks: trucks() }); }
    } finally { ticking = false; }
  }

  // ------------------------------------------------------------------ public API
  const Engine = {
    subscribe(fn) { listeners.push(fn); },
    async start() {
      let loaded = null; try { loaded = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { loaded = null; }
      let settings = null; try { settings = JSON.parse(localStorage.getItem('rl-settings') || 'null'); } catch (e) { settings = null; }
      if (loaded && loaded.world) { S = loaded; const resume = S.planning; S.planning = false; if (resume && S.flood_active) { S.planning = true; const ep = S.epoch; planAll(ep).catch(() => {}).finally(() => { if (S.epoch === ep) { S.planning = false; emitState(); } }); } }
      else {
        S = newState(settings || {}, 1);
        publish('system', "ReliefLink is ready. Click 'Trigger flood' to start the demo.", 'Four specialist agents (Hazard, Inventory, Fleet, Route) report to the Orchestrator, which proposes deliveries. Nothing is dispatched until you approve it. Running with built-in rule-based logic (no AI key needed).');
        save();
      }
      S.lastTick = Math.min(S.lastTick, now()); // catch up on time spent on other pages
      setInterval(tick, 1000); refreshWeather().then(() => emitState());
    },
    async handle(method, path, body) {
      const ok = (data, status = 200) => ({ status, data });
      if (method === 'GET' && path === '/state') return ok(state(true));
      if (method === 'GET' && path === '/report') return ok(report());
      if (method === 'GET' && path === '/settings') return ok({ settings: S.settings, districts: DISTRICTS, ai: false, locked: false });
      if (method === 'GET' && path === '/healthz') return ok({ ok: true });
      if (method !== 'POST') return ok({ ok: false, message: 'Not found.' }, 404);
      let m;
      if (path === '/trigger_flood') {
        if (S.planning) return ok({ status: 'busy', message: 'The agents are already planning.' });
        S.planning = true; S.flood_active = true; emitState(); const ep = S.epoch; runFlood(ep); return ok({ status: 'started' });
      }
      if (path === '/reset') { await Engine.reset(); return ok({ ok: true, message: 'Demo reset.' }); }
      if (path === '/settings') {
        if (!body || typeof body !== 'object') return ok({ ok: false, message: 'Those settings are not valid.' }, 422);
        const s = { ...S.settings };
        if (DISTRICTS.includes(body.district)) s.district = body.district;
        if (body.trucks !== undefined) { const n = parseInt(body.trucks, 10); if (isNaN(n)) return ok({ ok: false, message: 'Those settings are not valid.' }, 422); s.trucks = Math.max(1, Math.min(6, n)); }
        if (body.shelters !== undefined) { const n = parseInt(body.shelters, 10); if (isNaN(n)) return ok({ ok: false, message: 'Those settings are not valid.' }, 422); s.shelters = Math.max(1, Math.min(5, n)); }
        if (['live', 'simulated'].includes(body.weather_mode)) s.weather_mode = body.weather_mode;
        if ([5, 10, 20, 40, 60].includes(+body.sim_speed)) s.sim_speed = +body.sim_speed;
        try { localStorage.setItem('rl-settings', JSON.stringify(s)); } catch (e) { /* ignore */ }
        await Engine.reset(s); return ok({ ok: true, settings: s });
      }
      if ((m = path.match(/^\/orders\/([\w-]{1,20})\/(approve|reject)$/))) { const r = await (m[2] === 'approve' ? approve(m[1]) : reject(m[1])); return ok(r, r.ok ? 200 : 409); }
      if ((m = path.match(/^\/(block_road|unblock_road)\/([\w-]{1,20})$/))) { const r = await setBlocked(m[2], m[1] === 'block_road'); return ok(r, r.ok ? 200 : 404); }
      return ok({ ok: false, message: 'Not found.' }, 404);
    },
    async reset(newSettings) {
      const epoch = (S ? S.epoch : 0) + 1, settings = newSettings || (S ? S.settings : {});
      S = newState(settings, epoch); S.rev = (+localStorage.getItem(REVKEY) || 0) + 1;
      publish('system', 'Demo reset. Everything is back to the starting point.', 'Stock, trucks, roads and proposals were restored from the seed data.');
      emitState(); await refreshWeather(); emitState();
    },
  };
  window.RLEngine = Engine;
})();
