/* ReliefLink shared layout: header, mobile bottom nav, footer, and shared component CSS.
   Pages only add <div id="rl-header"></div>, <div id="rl-footer"></div>, <div id="rl-mobile-nav"></div>. */
(function () {
  const NAV = [
    { href: '/', label: 'Home', icon: 'home', key: 'home' },
    { href: '/dashboard', label: 'Dashboard', icon: 'map', key: 'dashboard' },
    { href: '/proposals', label: 'Proposals', icon: 'local_shipping', key: 'proposals' },
    { href: '/activity', label: 'Activity', icon: 'history', key: 'activity' },
    { href: '/how-it-works', label: 'How it works', icon: 'help', key: 'how' },
    { href: '/settings', label: 'Settings', icon: 'settings', key: 'settings' },
  ];
  const path = location.pathname.replace(/\/$/, '') || '/';
  const isActive = (n) => (n.href === '/' ? path === '/' : path === n.href);

  // ---- shared fonts + icon font ------------------------------------------------------------
  const head = document.head;
  [
    ['preconnect', 'https://fonts.googleapis.com'],
    ['preconnect', 'https://fonts.gstatic.com', true],
    ['stylesheet', 'https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@500;600;700&family=Mulish:wght@400;500;600;700;800&family=Spline+Sans+Mono:wght@400;500;600&display=swap'],
    ['stylesheet', 'https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,400,0..1,0&display=swap'],
  ].forEach(([rel, href, cors]) => {
    const l = document.createElement('link');
    l.rel = rel; l.href = href; if (cors) l.crossOrigin = '';
    head.appendChild(l);
  });

  const fav = document.createElement('link');
  fav.rel = 'icon'; fav.href = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%230b5cad'/%3E%3Cpath d='M16 6a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9a2 2 0 1 1 0-4 2 2 0 0 1 0 4z' fill='white'/%3E%3C/svg%3E";
  head.appendChild(fav);
  const meta = document.createElement('meta'); meta.name = 'theme-color'; meta.content = '#0b5cad'; head.appendChild(meta);

  // ---- shared component CSS (colours come from tailwind-config.js) -------------------------------
  const C = (window.tailwind && tailwind.config.theme.extend.colors) || {};
  const css = `
  :root{${Object.entries(C).map(([k, v]) => `--c-${k}:${v}`).join(';')}}
  html{scroll-behavior:smooth}
  body{font-family:Mulish,system-ui,sans-serif;background:var(--c-background);color:var(--c-on-surface);-webkit-font-smoothing:antialiased}
  h1,h2,h3,h4{font-family:'Instrument Sans',system-ui,sans-serif}
  .material-symbols-outlined{font-family:'Material Symbols Outlined';font-weight:normal;font-style:normal;font-size:20px;line-height:1;letter-spacing:normal;text-transform:none;display:inline-block;white-space:nowrap;direction:ltr;font-feature-settings:'liga';-webkit-font-smoothing:antialiased;vertical-align:middle;user-select:none}
  .no-icons .material-symbols-outlined{font-size:0!important;width:0;overflow:hidden}
  .icon-fill{font-variation-settings:'FILL' 1}
  :focus-visible{outline:3px solid var(--c-primary);outline-offset:2px;border-radius:6px}
  .skip-link{position:absolute;left:-999px;top:8px;background:var(--c-primary);color:#fff;padding:8px 14px;border-radius:8px;z-index:2000}
  .skip-link:focus{left:8px}
  .rl-card{background:var(--c-surface);border:1px solid var(--c-outline-variant);border-radius:.75rem;box-shadow:0 1px 2px rgba(23,28,34,.06),0 2px 8px rgba(23,28,34,.06)}
  :where(.rl-btn,.rl-chip,.filter-chip){display:inline-flex}
  .rl-btn{align-items:center;justify-content:center;gap:.4rem;min-height:44px;padding:.5rem 1.1rem;border-radius:.5rem;font-weight:700;font-size:.9rem;line-height:1.1;border:1px solid transparent;cursor:pointer;transition:background-color .2s,box-shadow .2s,opacity .2s;text-decoration:none;white-space:nowrap}
  .rl-btn:disabled,.rl-btn[aria-disabled=true]{opacity:.5;cursor:not-allowed}
  .rl-btn-primary{background:var(--c-primary);color:var(--c-on-primary)}
  .rl-btn-primary:hover:not(:disabled){background:#094c8f;box-shadow:0 2px 8px rgba(11,92,173,.35)}
  .rl-btn-secondary{background:var(--c-surface);color:var(--c-primary);border-color:var(--c-outline-variant)}
  .rl-btn-secondary:hover:not(:disabled){background:var(--c-primary-container)}
  .rl-btn-danger{background:var(--c-surface);color:var(--c-error);border-color:var(--c-error)}
  .rl-btn-danger:hover:not(:disabled){background:var(--c-error-container)}
  .rl-btn-sm{min-height:36px;padding:.35rem .8rem;font-size:.8rem}
  .rl-chip{align-items:center;gap:.3rem;padding:.2rem .6rem;border-radius:9999px;font-size:.75rem;font-weight:700;line-height:1.2;white-space:nowrap;border:1px solid transparent}
  .chip-pending{background:var(--c-risk-medium-container);color:#5c4100;border-color:#e8c766}
  .chip-in_transit{background:var(--c-primary-container);color:var(--c-on-primary-container);border-color:#a9c6f0}
  .chip-delivered{background:var(--c-risk-low-container);color:#124a16;border-color:#9ccf9f}
  .chip-rejected{background:var(--c-surface-container-high);color:var(--c-on-surface-variant);border-color:var(--c-outline-variant)}
  .chip-waiting,.chip-stuck{background:var(--c-risk-high-container);color:#7a3000;border-color:#f0b98f}
  .chip-low{background:var(--c-risk-low-container);color:#124a16}
  .chip-medium{background:var(--c-risk-medium-container);color:#5c4100}
  .chip-high{background:var(--c-risk-high-container);color:#7a3000}
  .chip-critical{background:var(--c-risk-critical-container);color:#7a1010}
  .filter-chip{align-items:center;gap:.35rem;min-height:36px;padding:.3rem .8rem;border-radius:9999px;border:1px solid var(--c-outline-variant);background:var(--c-surface);font-weight:700;font-size:.8rem;cursor:pointer;color:var(--c-on-surface-variant);transition:background-color .2s}
  .filter-chip:hover{background:var(--c-surface-container)}
  .filter-chip[aria-pressed=true]{background:var(--c-primary);color:#fff;border-color:var(--c-primary)}
  .skeleton{background:linear-gradient(90deg,var(--c-surface-container) 25%,var(--c-surface-container-high) 37%,var(--c-surface-container) 63%);background-size:400% 100%;animation:rl-shimmer 1.4s ease infinite;border-radius:.5rem}
  @keyframes rl-shimmer{0%{background-position:100% 50%}100%{background-position:0 50%}}
  .rl-toasts{position:fixed;right:1rem;bottom:5.5rem;z-index:3000;display:flex;flex-direction:column;gap:.5rem;max-width:min(92vw,360px)}
  @media(min-width:1024px){.rl-toasts{left:1rem;right:auto;bottom:4.5rem}}
  .rl-toast{background:var(--c-on-surface);color:#fff;padding:.7rem 1rem;border-radius:.5rem;box-shadow:0 4px 16px rgba(23,28,34,.25);font-size:.875rem;font-weight:600;animation:rl-in .25s ease}
  .rl-toast.error{background:var(--c-error)} .rl-toast.success{background:var(--c-secondary)}
  @keyframes rl-in{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}
  .pulse-dot{width:10px;height:10px;border-radius:9999px;background:var(--c-risk-low);box-shadow:0 0 0 0 rgba(46,125,50,.6);animation:rl-pulse 1.8s infinite}
  .pulse-dot.off{background:var(--c-outline);animation:none}
  @keyframes rl-pulse{70%{box-shadow:0 0 0 8px rgba(46,125,50,0)}100%{box-shadow:0 0 0 0 rgba(46,125,50,0)}}
  .rl-tip{position:relative}
  /* map markers (Leaflet divIcons) */
  .rl-pin{display:flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:9999px;color:#fff;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35)}
  .rl-pin .material-symbols-outlined{font-size:20px}
  .rl-shelter{display:flex;flex-direction:column;align-items:center;gap:2px}
  .rl-bars{display:flex;gap:2px;background:#fff;border:1px solid var(--c-outline-variant);border-radius:6px;padding:3px;box-shadow:0 1px 4px rgba(0,0,0,.25)}
  .rl-bar{width:8px;height:22px;background:var(--c-surface-container-high);border-radius:2px;position:relative;overflow:hidden}
  .rl-bar>i{position:absolute;left:0;right:0;bottom:0;display:block}
  .rl-truck{width:32px;height:32px;border-radius:9999px;background:var(--c-fleet,#0b5cad);color:#fff;border:2px solid #fff;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 8px rgba(0,0,0,.4);animation:rl-bob 1s ease-in-out infinite}
  .rl-truck.rerouted{background:var(--c-tertiary)} .rl-truck.stuck{background:var(--c-risk-high);animation:none}
  .rl-truck .material-symbols-outlined{font-size:18px}
  @keyframes rl-bob{50%{transform:translateY(-2px)}}
  .leaflet-container{font-family:Mulish,system-ui,sans-serif}
  .leaflet-container a{color:inherit}
  /* motion */
  @keyframes rl-fade-up{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
  @keyframes rl-march{to{stroke-dashoffset:-20}}
  @keyframes rl-zone{0%,100%{fill-opacity:.22}50%{fill-opacity:.42}}
  @keyframes rl-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}
  @keyframes rl-ring{0%{transform:scale(.6);opacity:.9}100%{transform:scale(2.2);opacity:0}}
  @keyframes rl-pop{0%{transform:scale(.6);opacity:0}60%{transform:scale(1.08)}100%{transform:scale(1);opacity:1}}
  @keyframes rl-confetti{0%{transform:translate(0,0) rotate(0);opacity:1}100%{transform:translate(var(--dx),var(--dy)) rotate(540deg);opacity:0}}
  @keyframes rl-type{0%,8%{opacity:0;transform:translateY(8px)}14%,30%{opacity:1;transform:none}36%,100%{opacity:0;transform:translateY(-8px)}}
  main{animation:rl-fade-up .45s ease both}
  .reveal{opacity:0;transform:translateY(18px);transition:opacity .6s ease,transform .6s ease}
  .reveal.in{opacity:1;transform:none}
  .rl-hover{transition:transform .25s ease,box-shadow .25s ease,border-color .25s ease}
  .rl-hover:hover{transform:translateY(-4px);box-shadow:0 10px 28px rgba(23,28,34,.14);border-color:var(--c-primary)}
  .rl-btn:active:not(:disabled){transform:scale(.97)}
  .rl-flow{stroke-dasharray:12 10;animation:rl-march .7s linear infinite}
  .leaflet-container path.rl-zone-hot{animation:rl-zone 2.2s ease-in-out infinite}
  .rl-ring{position:absolute;inset:0;border-radius:9999px;border:3px solid var(--c-risk-low);animation:rl-ring 1.4s ease-out 3}
  .rl-tile{animation:rl-pop .4s ease both}
  .rl-new{animation:rl-fade-up .4s ease both}
  .rl-confetti{position:fixed;width:9px;height:14px;z-index:4000;pointer-events:none;border-radius:2px;animation:rl-confetti 1.6s ease-out forwards}
  .rl-blob{position:absolute;border-radius:9999px;filter:blur(60px);opacity:.45;animation:rl-float 8s ease-in-out infinite;pointer-events:none}
  .rl-progress{transition:width 1s linear}
  #banner{transition:background-color .5s ease,border-color .5s ease}
  @media(prefers-reduced-motion:reduce){*{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}
  `;
  const st = document.createElement('style');
  st.textContent = css;
  head.appendChild(st);

  // If the icon font cannot load (offline), hide icon names instead of showing them as text.
  const iconCheck = () => { if (document.fonts && !document.fonts.check('20px "Material Symbols Outlined"')) document.documentElement.classList.add('no-icons'); else document.documentElement.classList.remove('no-icons'); };
  if (document.fonts && document.fonts.ready) { document.fonts.load('20px "Material Symbols Outlined"').then(iconCheck, iconCheck); setTimeout(iconCheck, 4000); }

  // ---- header --------------------------------------------------------------------------------
  const link = (n) => `<a href="${n.href}" ${isActive(n) ? 'aria-current="page"' : ''} class="px-3 py-2 rounded-lg text-body-sm font-bold transition ${isActive(n) ? 'bg-primary-container text-on-primary-container' : 'text-on-surface-variant hover:bg-surface-container'}">${n.label}</a>`;
  const header = `
  <a href="#main" class="skip-link">Skip to content</a>
  <header class="sticky top-0 z-[1100] bg-surface/95 backdrop-blur border-b border-outline-variant">
    <div class="max-w-container mx-auto px-gutter md:px-margin h-16 flex items-center justify-between gap-4">
      <a href="/" class="flex items-center gap-2 rounded-lg" aria-label="ReliefLink home">
        <span class="w-9 h-9 rounded-lg bg-primary text-on-primary flex items-center justify-center"><span class="material-symbols-outlined icon-fill">emergency_share</span></span>
        <span class="font-heading text-title-md font-bold text-on-surface">ReliefLink</span>
      </a>
      <nav class="hidden md:flex items-center gap-1" aria-label="Main">${NAV.slice(1).map(link).join('')}</nav>
      <a href="/dashboard" class="rl-btn rl-btn-primary rl-btn-sm hidden sm:inline-flex" title="Open the live map and start the demo"><span class="material-symbols-outlined">play_arrow</span>Open dashboard</a>
    </div>
  </header>`;

  // ---- mobile nav ----------------------------------------------------------------------------
  const mobile = `
  <nav class="md:hidden fixed bottom-0 inset-x-0 z-[1100] bg-surface border-t border-outline-variant shadow-raised" aria-label="Mobile">
    <ul class="grid grid-cols-5">
      ${['/', '/dashboard', '/proposals', '/activity', '/settings'].map((h) => {
        const n = NAV.find((x) => x.href === h);
        const a = isActive(n);
        return `<li><a href="${n.href}" ${a ? 'aria-current="page"' : ''} class="relative flex flex-col items-center justify-center gap-0.5 py-2 min-h-[56px] text-label-sm font-bold ${a ? 'text-primary' : 'text-on-surface-variant'}">
          <span class="material-symbols-outlined ${a ? 'icon-fill' : ''}">${n.icon}</span>${n.label}
          ${n.key === 'proposals' ? '<span data-badge-proposals class="hidden absolute top-1 left-1/2 ml-2 min-w-[18px] h-[18px] px-1 rounded-full bg-error text-on-primary text-[11px] leading-[18px] text-center font-bold"></span>' : ''}
        </a></li>`;
      }).join('')}
    </ul>
  </nav>`;

  // ---- footer --------------------------------------------------------------------------------
  const footer = `
  <footer class="bg-surface border-t border-outline-variant mt-section mb-14 md:mb-0">
    <div class="max-w-container mx-auto px-gutter md:px-margin py-10 grid gap-8 md:grid-cols-3">
      <div>
        <div class="flex items-center gap-2 mb-2"><span class="material-symbols-outlined text-primary icon-fill">emergency_share</span><span class="font-heading font-bold text-title-md">ReliefLink</span></div>
        <p class="text-body-sm text-on-surface-variant">AI agents that plan relief deliveries during floods, with a person always in control.</p>
      </div>
      <nav aria-label="Footer"><h2 class="font-mono text-label-sm uppercase text-outline mb-2">Pages</h2>
        <ul class="grid grid-cols-2 gap-1 text-body-sm">${NAV.map((n) => `<li><a class="text-on-surface-variant hover:text-primary underline-offset-2 hover:underline" href="${n.href}">${n.label}</a></li>`).join('')}</ul></nav>
      <div><h2 class="font-mono text-label-sm uppercase text-outline mb-2">Good to know</h2>
        <p class="text-body-sm text-on-surface-variant">Demo data for Hyderabad, India. Map tiles by OpenStreetMap contributors. Weather by Open-Meteo, with a simulated fallback.</p></div>
    </div>
  </footer>`;

  // scroll reveal
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: 0.12 });
    window.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.reveal').forEach((el) => io.observe(el)));
    setTimeout(() => document.querySelectorAll('.reveal:not(.in)').forEach((el) => io.observe(el)), 100);
  } else document.querySelectorAll('.reveal').forEach((el) => el.classList.add('in'));

  const put = (id, html) => { const el = document.getElementById(id); if (el) el.outerHTML = html; };
  put('rl-header', header);
  put('rl-mobile-nav', mobile);
  put('rl-footer', footer);
  const toasts = document.createElement('div');
  toasts.className = 'rl-toasts'; toasts.id = 'rl-toasts'; toasts.setAttribute('aria-live', 'polite');
  document.body.appendChild(toasts);
})();
