/* ReliefLink shared client: API, live state (SSE), formatting, toasts and the Leaflet map kit.
   Every page loads this file; page-specific code lives in each page's own <script>. */
(function () {
  const COLORS = (window.tailwind && tailwind.config.theme.extend.colors) || {};
  const col = (k) => COLORS[k] || '#888';

  const RL = (window.RL = {
    state: null, events: [], epoch: null, connected: false, status: 'loading', error: '',
    _h: {}, _seen: new Set(), col,
  });

  try { const q = new URLSearchParams(location.search).get('api'); if (q !== null) { q ? localStorage.setItem('rl-api', q) : localStorage.removeItem('rl-api'); } } catch (e) { /* ignore */ }
  const API_BASE = ((window.RL_API_BASE || localStorage.getItem('rl-api') || '') + '').replace(/\/+$/, '');
  RL.url = (p) => API_BASE + p;
  // Mode: 'server' (Python backend answers) or 'browser' (engine.js runs everything in the page, e.g. on Vercel).
  RL.mode = null;
  const loadEngine = () => new Promise((res, rej) => {
    if (window.RLEngine) return res();
    const sc = document.createElement('script'); sc.src = '/static/engine.js'; sc.onload = res; sc.onerror = () => rej(new Error('engine'));
    document.head.appendChild(sc);
  });
  RL.ready = (async () => {
    if (API_BASE) { RL.mode = 'server'; return; }
    try {
      const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 2500);
      const r = await fetch('/healthz', { cache: 'no-store', signal: ctl.signal }); clearTimeout(to);
      const j = await r.json(); if (j && j.ok) { RL.mode = 'server'; return; }
    } catch (e) { /* no server here */ }
    RL.mode = 'browser';
    try { await loadEngine(); await window.RLEngine.start(); } catch (e) { RL.mode = 'server'; }
  })();

  RL.on = (evt, fn) => { (RL._h[evt] = RL._h[evt] || []).push(fn); };
  RL.emit = (evt, data) => (RL._h[evt] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } });
  RL.esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // ---- constants -------------------------------------------------------------------------------
  RL.AGENTS = {
    hazard: { label: 'Hazard agent', icon: 'thunderstorm', color: col('agent-hazard'), what: 'Watches rain and flood risk, marks unsafe roads' },
    inventory: { label: 'Inventory agent', icon: 'inventory_2', color: col('agent-inventory'), what: 'Tracks stock and finds the nearest depot with enough' },
    fleet: { label: 'Fleet agent', icon: 'local_shipping', color: col('agent-fleet'), what: 'Chooses a truck by capacity and fuel' },
    route: { label: 'Route agent', icon: 'alt_route', color: col('agent-route'), what: 'Plans and re-plans the safest fast road route' },
    orchestrator: { label: 'Orchestrator', icon: 'hub', color: col('agent-orchestrator'), what: 'Combines it all into one proposal per shelter' },
    human: { label: 'You', icon: 'person', color: col('agent-human'), what: 'Approve, reject or block a road' },
    system: { label: 'System', icon: 'info', color: col('agent-system'), what: 'Status messages' },
  };
  RL.STATUS = {
    pending: { label: 'Needs approval', icon: 'hourglass_top' },
    in_transit: { label: 'In transit', icon: 'local_shipping' },
    delivered: { label: 'Delivered', icon: 'check_circle' },
    rejected: { label: 'Rejected', icon: 'cancel' },
    waiting: { label: 'Waiting for truck or road', icon: 'pause_circle' },
    stuck: { label: 'On hold: no safe road', icon: 'warning' },
  };
  RL.RISK = { low: 'Low', medium: 'Medium', high: 'High', critical: 'Critical' };
  RL.ITEM = {
    water: { label: 'Water', unit: 'L', icon: 'water_drop' },
    food: { label: 'Food', unit: 'packs', icon: 'restaurant' },
    medicine: { label: 'Medicine', unit: 'kits', icon: 'medical_services' },
  };

  // ---- formatting ------------------------------------------------------------------------------
  RL.fmt = {
    num: (n) => Number(n || 0).toLocaleString('en-IN'),
    eta: (m) => {
      m = Math.max(0, Math.round(m || 0));
      return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min` : `${m} min`;
    },
    km: (k) => `${Number(k || 0).toFixed(1)} km`,
    time: (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
  };
  RL.statusKey = (o) => (o.status === 'in_transit' && o.stuck ? 'stuck' : o.status);
  RL.chip = (o) => {
    const k = RL.statusKey(o), s = RL.STATUS[k] || RL.STATUS.waiting;
    return `<span class="rl-chip chip-${k}"><span class="material-symbols-outlined" style="font-size:14px">${s.icon}</span>${s.label}</span>`;
  };
  RL.riskChip = (r) => `<span class="rl-chip chip-${r}">${RL.RISK[r] || r} risk</span>`;

  // ---- toasts + friendly errors ----------------------------------------------------------------
  RL.toast = (msg, type = 'info') => {
    const box = document.getElementById('rl-toasts');
    if (!box) return;
    const t = document.createElement('div');
    t.className = `rl-toast ${type}`; t.textContent = msg;
    box.appendChild(t);
    setTimeout(() => t.remove(), 4200);
  };
  const FRIENDLY = 'We could not reach the ReliefLink server. Check your connection and try again.';

  RL.api = async (path, method = 'GET', body, retried = false) => {
    await RL.ready;
    if (RL.mode === 'browser') {
      try {
        const r = await window.RLEngine.handle(method, path, body);
        const data = JSON.parse(JSON.stringify(r.data));
        return r.status >= 400 ? { ok: false, message: data.message || 'That did not work. Please try again.', data } : { ok: true, data, message: data.message };
      } catch (e) { return { ok: false, message: 'Something went wrong. Please try again.' }; }
    }
    let res;
    const headers = {};
    if (body) headers['Content-Type'] = 'application/json';
    const key = localStorage.getItem('rl-key'); if (key) headers['X-Relief-Token'] = key;
    try {
      res = await fetch(RL.url(path), { method, headers, body: body ? JSON.stringify(body) : undefined });
    } catch (e) { return { ok: false, message: FRIENDLY, network: true }; }
    if (res.status === 401 && !retried) {
      const k = window.prompt('This demo is protected. Enter the admin key to continue:');
      if (k) { localStorage.setItem('rl-key', k.trim()); return RL.api(path, method, body, true); }
      return { ok: false, message: 'An admin key is needed for this action.' };
    }
    if (res.status === 401) localStorage.removeItem('rl-key');
    let data = {};
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) return { ok: false, message: data.message || 'That did not work. Please try again.', data };
    return { ok: true, data, message: data.message };
  };
  // POST helper that shows a toast on failure
  RL.act = async (path, okMsg) => {
    const r = await RL.api(path, 'POST');
    if (!r.ok) RL.toast(r.message, 'error'); else if (okMsg) RL.toast(okMsg, 'success');
    return r;
  };

  // ---- live state ------------------------------------------------------------------------------
  const ingestEvents = (list) => {
    RL.events = []; RL._seen = new Set();
    (list || []).forEach((e) => { if (!RL._seen.has(e.id)) { RL._seen.add(e.id); RL.events.push(e); } });
  };
  RL.load = async () => {
    const r = await RL.api('/state');
    if (!r.ok) {
      RL.status = 'error'; RL.error = r.message; RL.emit('status', RL.status);
      return false;
    }
    RL.state = r.data; RL.epoch = r.data.epoch; ingestEvents(r.data.events);
    RL.status = 'ready'; RL.emit('status', RL.status); RL.emit('state', RL.state);
    RL.afterState();
    return true;
  };
  RL.afterState = () => {
    const n = (RL.state && RL.state.counts.pending) || 0;
    document.querySelectorAll('[data-badge-proposals]').forEach((b) => { b.textContent = n; b.classList.toggle('hidden', n === 0); });
  };

  let es = null;
  const onState = (s) => {
    if (RL.epoch !== null && s.epoch !== RL.epoch) { RL.load(); return; }  // demo was reset: reload everything
    RL.epoch = s.epoch;
    RL.state = { ...s, events: RL.events };
    if (RL.status !== 'ready') { RL.status = 'ready'; RL.emit('status', 'ready'); }
    RL.emit('state', RL.state); RL.afterState();
  };
  const onTick = (t) => {
    if (!RL.state) return;
    RL.state.banner = t.banner; RL.state.trucks = t.trucks;
    t.trucks.forEach((tr) => {
      const o = RL.state.orders.find((x) => x.id === tr.order_id);
      if (o) { o.eta_min = tr.eta_min; o.progress_pct = tr.progress_pct; o.position = tr.pos; }
    });
    RL.emit('tick', t);
  };
  const onMessage = (m) => {
    if (RL._seen.has(m.id)) return;
    RL._seen.add(m.id); RL.events.push(m);
    RL.emit('message', m);
  };
  RL.connect = () => {
    if (RL.mode === 'browser') {
      if (RL._sub) return; RL._sub = true; RL.connected = true; RL.emit('conn', true);
      window.RLEngine.subscribe((name, data) => { const d = JSON.parse(JSON.stringify(data)); if (name === 'state') onState(d); else if (name === 'tick') onTick(d); else if (name === 'message') onMessage(d); });
      return;
    }
    if (!window.EventSource) return;
    es = new EventSource(RL.url('/events'));
    es.onopen = () => { RL.connected = true; RL.emit('conn', true); };
    es.onerror = () => { RL.connected = false; RL.emit('conn', false); };
    es.addEventListener('state', (ev) => onState(JSON.parse(ev.data)));
    es.addEventListener('tick', (ev) => onTick(JSON.parse(ev.data)));
    es.addEventListener('message', (ev) => onMessage(JSON.parse(ev.data)));
  };
  // Start: load once (shows loading/error), then listen live. Retry quietly if the server is down.
  RL.start = async () => {
    await RL.ready;
    const ok = await RL.load();
    if (!ok) { const t = setInterval(async () => { if (await RL.load()) { clearInterval(t); RL.connect(); } }, 3000); }
    else RL.connect();
  };
  RL.retry = () => { RL.status = 'loading'; RL.emit('status', 'loading'); RL.load().then((ok) => ok && !es && !RL._sub && RL.connect()); };

  // Wire a standard loading / error / content switcher: shows [data-view=loading|error|content]
  RL.bindViews = (root = document) => {
    const apply = () => {
      root.querySelectorAll('[data-view]').forEach((el) => el.classList.toggle('hidden', el.dataset.view !== RL.status));
      root.querySelectorAll('[data-retry]').forEach((b) => (b.onclick = RL.retry));
      const m = root.querySelector('[data-error-text]'); if (m) m.textContent = RL.error || FRIENDLY;
    };
    RL.on('status', apply); apply();
  };

  // ---- real road geometry (OSRM on OpenStreetMap, no key). Falls back to straight lines. ---------
  const OSRM = 'https://router.project-osrm.org/route/v1/driving/';
  const snapKey = (pts) => pts.map((p) => p[0].toFixed(4) + ',' + p[1].toFixed(4)).join(';');
  let snapStore = {};
  try { snapStore = JSON.parse(localStorage.getItem('rl-snap-v1') || '{}'); } catch (e) { snapStore = {}; }
  const snapMem = {}, snapQueue = [], snapFail = {};
  let snapBusy = 0, snapDirty = false;
  const persistSnap = () => { try { localStorage.setItem('rl-snap-v1', JSON.stringify(snapStore)); } catch (e) { snapStore = {}; } };
  async function snapRun() {
    while (snapBusy < 2 && snapQueue.length) {
      const { key, pts } = snapQueue.shift(); snapBusy++;
      (async () => {
        try {
          const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 7000);
          const url = OSRM + pts.map((p) => p[1].toFixed(5) + ',' + p[0].toFixed(5)).join(';') + '?overview=full&geometries=geojson&continue_straight=true';
          const r = await fetch(url, { signal: ctl.signal }); clearTimeout(to);
          const j = await r.json();
          if (!j.routes || !j.routes[0]) throw new Error('no route');
          const coords = j.routes[0].geometry.coordinates.map((c) => [+c[1].toFixed(5), +c[0].toFixed(5)]);
          snapMem[key] = coords;
          if (pts.length === 2) { snapStore[key] = coords; persistSnap(); }
          if (!snapDirty) { snapDirty = true; requestAnimationFrame(() => { snapDirty = false; RL.emit('snap'); }); }
        } catch (e) { snapFail[key] = Date.now(); }
        snapBusy--; snapRun();
      })();
    }
  }
  // Returns the real-road polyline for these waypoints if known, otherwise null (and fetches it in the background).
  RL.snapGet = (pts) => {
    if (!pts || pts.length < 2) return null;
    const key = snapKey(pts);
    if (snapMem[key]) return snapMem[key];
    if (snapStore[key]) return (snapMem[key] = snapStore[key]);
    if (snapFail[key] && Date.now() - snapFail[key] < 60000) return null;
    if (!snapQueue.some((q) => q.key === key)) { snapQueue.push({ key, pts }); snapRun(); }
    return null;
  };
  // Point at a fraction (0..1) of the way along a polyline
  RL.alongPath = (coords, frac) => {
    const d = (a, b) => Math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 106.4);
    const segs = []; let total = 0;
    for (let i = 0; i < coords.length - 1; i++) { const l = d(coords[i], coords[i + 1]); segs.push(l); total += l; }
    let t = Math.max(0, Math.min(1, frac)) * total;
    for (let i = 0; i < segs.length; i++) {
      if (t <= segs[i] || i === segs.length - 1) { const f = segs[i] ? Math.min(1, t / segs[i]) : 0; return [coords[i][0] + (coords[i + 1][0] - coords[i][0]) * f, coords[i][1] + (coords[i + 1][1] - coords[i][1]) * f]; }
      t -= segs[i];
    }
    return coords[coords.length - 1];
  };
  // Where a truck should be drawn: on the real road if we have it
  RL.truckPos = (t) => {
    const o = RL.state && RL.state.orders.find((x) => x.id === t.order_id);
    const sn = o && o.route && RL.snapGet(o.route.points);
    return sn ? RL.alongPath(sn, (t.progress_pct || 0) / 100) : t.pos;
  };

  // ---- Leaflet map kit -------------------------------------------------------------------------
  const hasL = () => typeof window.L !== 'undefined';
  const RISKC = { low: col('risk-low'), medium: col('risk-medium'), high: col('risk-high'), critical: col('risk-critical') };
  RL.RISKC = RISKC;
  const pin = (icon, color, extra = '') => `<div class="rl-pin" style="background:${color}" ${extra}><span class="material-symbols-outlined icon-fill">${icon}</span></div>`;
  const barColor = (f) => (f < 0.35 ? col('risk-critical') : f < 0.7 ? col('risk-medium') : col('risk-low'));

  function baseMap(el, opts) {
    if (!hasL()) {
      el.innerHTML = '<div class="h-full flex flex-col items-center justify-center gap-2 p-6 text-center text-on-surface-variant"><span class="material-symbols-outlined" style="font-size:36px">map</span><p class="font-bold">The map could not load.</p><p class="text-body-sm">Check your internet connection and reload the page. Your data is safe.</p></div>';
      return null;
    }
    const map = L.map(el, { zoomControl: false, dragging: opts.interactive !== false, scrollWheelZoom: opts.interactive !== false && !opts.noWheel,
      doubleClickZoom: opts.interactive !== false, touchZoom: opts.interactive !== false, boxZoom: false, keyboard: opts.interactive !== false, attributionControl: opts.attribution !== false });
    L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { subdomains: 'abcd', maxZoom: 19, attribution: '&copy; OpenStreetMap contributors &copy; CARTO' }).addTo(map);
    if (opts.interactive !== false) L.control.zoom({ position: 'bottomright' }).addTo(map);
    map.setView([17.42, 78.47], 11);
    map.createPane('zones'); map.getPane('zones').style.zIndex = 350;
    return map;
  }

  // Smooth truck movement: glide between server ticks with requestAnimationFrame.
  class Trucks {
    constructor(map) { this.map = map; this.m = {}; this.raf = null; }
    set(trucks) {
      const now = performance.now(), alive = new Set();
      (trucks || []).forEach((t) => {
        t = { ...t, pos: RL.truckPos(t) };
        alive.add(t.order_id);
        let e = this.m[t.order_id];
        const cls = t.stuck ? 'stuck' : t.rerouted ? 'rerouted' : '';
        const html = `<div class="rl-truck ${cls}" title="${RL.esc(t.vehicle_name)}"><span class="material-symbols-outlined icon-fill">local_shipping</span></div>`;
        if (!e) {
          const marker = L.marker(t.pos, { icon: L.divIcon({ className: '', html, iconSize: [32, 32], iconAnchor: [16, 16] }), zIndexOffset: 1000, keyboard: false }).addTo(this.map);
          marker.bindTooltip(`${t.vehicle_name}`, { direction: 'top', offset: [0, -14] });
          e = this.m[t.order_id] = { marker, from: t.pos, to: t.pos, t0: now, cls };
        } else {
          const cur = e.marker.getLatLng();
          // a re-route snaps the route but the truck stays where it is; just glide from here to the new target
          e.from = [cur.lat, cur.lng]; e.to = t.pos; e.t0 = now;
          if (e.cls !== cls) { e.cls = cls; e.marker.setIcon(L.divIcon({ className: '', html, iconSize: [32, 32], iconAnchor: [16, 16] })); }
        }
        e.marker.setTooltipContent(`${t.vehicle_name}: about ${RL.fmt.eta(t.eta_min)} left`);
      });
      Object.keys(this.m).forEach((id) => { if (!alive.has(id)) { this.map.removeLayer(this.m[id].marker); delete this.m[id]; } });
      if (!this.raf && Object.keys(this.m).length) this.loop();
    }
    loop() {
      const step = (ts) => {
        const keys = Object.keys(this.m);
        keys.forEach((id) => {
          const e = this.m[id], f = Math.min(1, (performance.now() - e.t0) / 1000);
          e.marker.setLatLng([e.from[0] + (e.to[0] - e.from[0]) * f, e.from[1] + (e.to[1] - e.from[1]) * f]);
        });
        this.raf = keys.length ? requestAnimationFrame(step) : null;
      };
      this.raf = requestAnimationFrame(step);
    }
  }

  function drawRoutes(group, orders, onlyId) {
    group.clearLayers();
    orders.forEach((o) => {
      if (onlyId && o.id !== onlyId) return;
      if (!o.route || !['pending', 'in_transit', 'waiting'].includes(o.status)) return;
      const line = RL.snapGet(o.route.points) || o.route.points;
      if (o.old_points && o.reroutes) {
        L.polyline(RL.snapGet(o.old_points) || o.old_points, { color: col('outline'), weight: 4, opacity: 0.7, dashArray: '2 8', lineCap: 'round' }).bindTooltip('Old route (now unsafe)', { sticky: true }).addTo(group);
      }
      const re = o.route.rerouted;
      const color = re ? col('tertiary') : col('primary');
      L.polyline(line, { color: '#fff', weight: 9, opacity: 0.85 }).addTo(group);
      L.polyline(line, { color, weight: 5, opacity: 0.95, dashArray: o.status === 'in_transit' ? null : '10 8', className: o.status === 'in_transit' && !o.stuck ? 'rl-flow' : '' })
        .bindTooltip(`${o.vehicle_name || 'Planned route'} to ${o.shelter_name}${re ? ' (re-routed)' : ''}`, { sticky: true }).addTo(group);
    });
  }

  // Full relief-network map for the dashboard
  RL.ReliefMap = class {
    constructor(el, opts = {}) {
      this.el = el; this.opts = opts; this.map = baseMap(el, { noWheel: true });
      if (!this.map) return;
      const m = this.map;
      this.zones = {}; this.roads = {}; this.places = {};
      this.routes = L.layerGroup().addTo(m);
      this.trucks = new Trucks(m);
      m.on('popupopen', (e) => {
        const b = e.popup.getElement().querySelector('[data-road-action]');
        if (b) b.onclick = () => { m.closePopup(); opts.onRoadAction && opts.onRoadAction(b.dataset.roadId, b.dataset.roadAction); };
      });
      this.fitted = false;
      RL.on('snap', () => RL.state && this.update(RL.state));
    }
    update(s) {
      const m = this.map; if (!m) return;
      const node = Object.fromEntries(s.nodes.map((n) => [n.id, n]));
      s.zones.forEach((z) => {
        const style = { color: RISKC[z.risk], weight: 2, fillColor: RISKC[z.risk], fillOpacity: z.risk === 'low' ? 0.1 : 0.28, pane: 'zones', className: z.risk === 'critical' || z.risk === 'high' ? 'rl-zone-hot' : '' };
        const tip = `<b>${RL.esc(z.name)}</b><br>${RL.RISK[z.risk]} risk, ${z.rain.toFixed(0)} mm/h rain`;
        if (!this.zones[z.id]) { this.zones[z.id] = L.polygon(z.polygon, style).bindTooltip(tip, { sticky: true }).addTo(m); }
        else { this.zones[z.id].setStyle(style).setTooltipContent(tip); }
      });
      s.roads.forEach((r) => {
        const pts = [[node[r.a].lat, node[r.a].lng], [node[r.b].lat, node[r.b].lng]];
        const style = r.blocked ? { color: col('risk-critical'), weight: 6, opacity: 1, dashArray: null }
          : r.flooded ? { color: col('risk-high'), weight: 5, opacity: 0.95, dashArray: '6 6' }
          : { color: '#4b5563', weight: 3, opacity: 0.75, dashArray: null };
        const state = r.blocked ? 'Blocked' : r.flooded ? 'Flooded (unsafe)' : 'Open';
        const popup = `<div style="min-width:160px"><b>${RL.esc(r.name)}</b><br><span class="text-sm">${state} · ${r.km.toFixed(1)} km</span><br>
          ${r.flooded && !r.blocked ? '' : `<button class="rl-btn rl-btn-sm ${r.blocked ? 'rl-btn-secondary' : 'rl-btn-danger'}" style="margin-top:8px;min-height:36px" data-road-id="${r.id}" data-road-action="${r.blocked ? 'unblock' : 'block'}">${r.blocked ? 'Re-open this road' : 'Block this road'}</button>`}</div>`;
        let e = this.roads[r.id];
        if (!e) {
          const line = L.polyline(pts, style).addTo(m);
          const hit = L.polyline(pts, { weight: 20, opacity: 0, className: 'leaflet-interactive' }).addTo(m);
          hit.bindTooltip(RL.esc(r.name), { sticky: true });
          hit.bindPopup(popup);
          e = this.roads[r.id] = { line, hit };
        } else { e.line.setStyle(style); e.hit.setPopupContent(popup); }
        if (!e.snapped) { const sn = RL.snapGet(pts); if (sn) { e.line.setLatLngs(sn); e.hit.setLatLngs(sn); e.snapped = true; } }
        if (r.blocked) e.line.bringToFront();
      });
      const wh = s.warehouses, sh = s.shelters;
      wh.forEach((w) => {
        const html = `<div class="rl-shelter">${pin('warehouse', col('primary'))}</div>`;
        const tip = `<b>${RL.esc(w.name)}</b><br>Depot · water ${RL.fmt.num(w.stock.water)} L, food ${RL.fmt.num(w.stock.food)}, medicine ${w.stock.medicine}`;
        this.place('w' + w.id, [w.lat, w.lng], html, [34, 34], [17, 17], tip);
      });
      sh.forEach((x) => {
        const bars = ['water', 'food', 'medicine'].map((k) => {
          const f = Math.min(1, x.stock[k] / Math.max(1, x.target[k]));
          return `<div class="rl-bar" title="${RL.ITEM[k].label} ${Math.round(f * 100)}%"><i style="height:${Math.round(f * 100)}%;background:${barColor(f)}"></i></div>`;
        }).join('');
        const html = `<div class="rl-shelter">${pin('night_shelter', RISKC[x.risk])}<div class="rl-bars">${bars}</div></div>`;
        const tip = `<b>${RL.esc(x.name)}</b><br>Shelter for ${x.people} people · ${RL.RISK[x.risk]} flood risk<br>Stock (water / food / medicine): ${Math.round(100 * Math.min(1, x.stock.water / x.target.water))}% / ${Math.round(100 * Math.min(1, x.stock.food / x.target.food))}% / ${Math.round(100 * Math.min(1, x.stock.medicine / x.target.medicine))}%`;
        this.place('s' + x.id, [x.lat, x.lng], html, [40, 64], [20, 17], tip);
      });
      drawRoutes(this.routes, s.orders);
      this.trucks.set(s.trucks);
    }
    place(key, ll, html, size, anchor, tip) {
      const icon = L.divIcon({ className: '', html, iconSize: size, iconAnchor: anchor });
      if (!this.places[key]) this.places[key] = L.marker(ll, { icon, keyboard: false }).bindTooltip(tip, { direction: 'top', offset: [0, -16] }).addTo(this.map);
      else { this.places[key].setIcon(icon); this.places[key].setTooltipContent(tip); }
    }
    fit(s) {
      if (!this.map) return;
      this.map.invalidateSize();
      const pts = (s || RL.state).nodes.map((n) => [n.lat, n.lng]);
      this.map.fitBounds(pts, { padding: [36, 36], maxZoom: 13 });
    }
    // Forget places/roads that no longer exist (after a settings change) and refit
    resetLayers() {
      [this.zones, this.roads, this.places].forEach((g) => Object.values(g).forEach((e) => { (e.line ? [e.line, e.hit] : [e]).forEach((l) => this.map.removeLayer(l)); }));
      this.zones = {}; this.roads = {}; this.places = {};
    }
  };

  // Small non-interactive map for one proposal card
  RL.MiniMap = class {
    constructor(el, order, state) {
      this.map = baseMap(el, { interactive: false, attribution: false });
      if (!this.map) return;
      this.group = L.layerGroup().addTo(this.map);
      this.trucks = new Trucks(this.map);
      this.o = order;
      this.draw(order, state);
      RL.on('snap', () => { if (this.map.getContainer().isConnected && RL.state) { const cur = RL.state.orders.find((x) => x.id === this.o.id); if (cur) this.draw(cur, RL.state); } });
    }
    draw(o, s) {
      this.group.clearLayers();
      const node = Object.fromEntries(s.nodes.map((n) => [n.id, n]));
      s.roads.filter((r) => r.blocked || r.flooded).forEach((r) => {
        L.polyline(RL.snapGet([[node[r.a].lat, node[r.a].lng], [node[r.b].lat, node[r.b].lng]]) || [[node[r.a].lat, node[r.a].lng], [node[r.b].lat, node[r.b].lng]], { color: r.blocked ? col('risk-critical') : col('risk-high'), weight: 5, opacity: 0.8, dashArray: r.blocked ? null : '6 6' }).addTo(this.group);
      });
      const tmp = L.layerGroup().addTo(this.map); this.group.addLayer(tmp);
      if (o.route) {
        drawRoutes(tmp, [o], o.id);
        const dep = o.route.points[0], dst = o.route.points[o.route.points.length - 1];
        const mk = (ll, icon, color) => L.marker(ll, { icon: L.divIcon({ className: '', html: pin(icon, color), iconSize: [34, 34], iconAnchor: [17, 17] }), interactive: false }).addTo(this.group);
        const d = s.warehouses.find((w) => w.id === o.depot_id), sh = s.shelters.find((x) => x.id === o.shelter_id);
        if (d) mk([d.lat, d.lng], 'warehouse', col('primary'));
        if (sh) mk([sh.lat, sh.lng], 'night_shelter', RISKC[sh.risk]);
        this.map.invalidateSize();
        const bounds = L.latLngBounds((RL.snapGet(o.route.points) || o.route.points).concat(o.old_points || []));
        this.map.fitBounds(bounds, { padding: [24, 24] });
      } else if (!this.fitted) { const sh = s.shelters.find((x) => x.id === o.shelter_id); if (sh) this.map.setView([sh.lat, sh.lng], 13); }
      this.fitted = true;
      this.trucks.set(s.trucks.filter((t) => t.order_id === o.id));
    }
    truck(s, id) { this.trucks.set(s.trucks.filter((t) => t.order_id === id)); }
  };

  // ---- motion helpers
  RL.countUp = (el, to, ms = 700, suffix = '') => {
    if (!el) return;
    const from = Number(el.dataset.v || 0); el.dataset.v = to;
    if (from === to) { el.textContent = RL.fmt.num(to) + suffix; return; }
    const t0 = performance.now();
    const step = (t) => { const f = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - f, 3); el.textContent = RL.fmt.num(Math.round(from + (to - from) * e)) + suffix; if (f < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  };
  RL.confetti = (n = 36) => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const cols = [col('primary'), col('secondary'), col('tertiary'), col('risk-medium'), col('risk-high')];
    for (let i = 0; i < n; i++) {
      const d = document.createElement('i'); d.className = 'rl-confetti';
      d.style.left = (30 + Math.random() * 40) + 'vw'; d.style.top = '30vh'; d.style.background = cols[i % cols.length];
      d.style.setProperty('--dx', (Math.random() * 500 - 250) + 'px'); d.style.setProperty('--dy', (Math.random() * 420 - 80) + 'px');
      document.body.appendChild(d); setTimeout(() => d.remove(), 1700);
    }
  };

  // ---- small shared UI helpers -----------------------------------------------------------------
  RL.agentBadge = (a) => {
    const m = RL.AGENTS[a] || RL.AGENTS.system;
    return `<span class="inline-flex items-center gap-1 font-bold text-label-md" style="color:${m.color}"><span class="material-symbols-outlined icon-fill" style="font-size:18px">${m.icon}</span>${m.label}</span>`;
  };
  RL.weatherBadge = (w) => {
    const live = w.source === 'live';
    return `<span class="rl-chip ${live ? 'chip-low' : 'chip-medium'}" title="${live ? 'Rainfall is coming from the Open-Meteo weather service' : (RL.esc(w.reason) || 'Rainfall is simulated')}"><span class="material-symbols-outlined" style="font-size:14px">${live ? 'cloud_done' : 'cloud_sync'}</span>${w.label}</span>`;
  };
  RL.liveBadge = () => {
    const on = RL.connected;
    return `<span class="rl-chip" style="background:var(--c-surface-container);color:var(--c-on-surface-variant);border-color:var(--c-outline-variant)" title="${on ? 'Updates arrive instantly' : 'Reconnecting to live updates'}"><span class="pulse-dot ${on ? '' : 'off'}"></span>${on ? 'Live' : 'Reconnecting…'}</span>`;
  };
  // sessionStorage flag used by the guided steps ("you have looked at the proposals")
  RL.viewedProposals = () => sessionStorage.getItem('rl-viewed') === String(RL.epoch);
  RL.markViewed = () => { sessionStorage.setItem('rl-viewed', String(RL.epoch)); RL.emit('viewed'); };
})();
