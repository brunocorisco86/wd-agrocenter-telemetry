"""Páginas HTML/PWA Mobile-First na paleta 60/30/10 C.Vale (Branco 60%, Azul Cobalto+Ciano 30%, Ouro Velho 10%)."""

from __future__ import annotations

import html
import json


def render_manifest(base_path: str) -> dict[str, object]:
    prefix = base_path.rstrip("/")
    start_url = f"{prefix}/" if prefix else "/"
    return {
        "name": "C.Vale Telemetria & Rastreio",
        "short_name": "C.Vale Frota",
        "start_url": start_url,
        "display": "standalone",
        "background_color": "#F8FAFC",
        "theme_color": "#0047AB",
        "icons": [
            {"src": f"{prefix}/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": f"{prefix}/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }


def render_sw_js() -> str:
    return (
        "self.addEventListener('install', () => self.skipWaiting());\n"
        "self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));\n"
    )


def render_pwa_html(base_path: str, voucher_token: str) -> str:
    prefix = base_path.rstrip("/")
    token_json = json.dumps(voucher_token)
    prefix_json = json.dumps(prefix)
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#0047AB" />
  <link rel="icon" type="image/svg+xml" href="{prefix}/favicon.svg" />
  <link rel="apple-touch-icon" href="{prefix}/icon-192.png" />
  <link rel="manifest" href="{prefix}/manifest.json" />
  <title>C.Vale • Rastreio de Entrega</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #F8FAFC; color: #0F172A; }}
    header {{ background: #0047AB; color: #FFF; padding: 0.9rem 1rem; display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #D4A017; }}
    header h1 {{ margin: 0; font-size: 1.05rem; }}
    .badge {{ background: #00A8E8; color: #0F172A; padding: 0.25rem 0.7rem; border-radius: 999px; font-size: 0.78rem; font-weight: 800; text-transform: uppercase; }}
    #map {{ width: 100%; height: 54dvh; min-height: 280px; background: #E2E8F0; }}
    .panel {{ max-width: 720px; margin: 1rem auto; padding: 0 1rem; }}
    .card {{ background: #FFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 1rem; box-shadow: 0 1px 3px rgba(15,23,42,.06); }}
    .row {{ display: flex; justify-content: space-between; gap: 0.75rem; padding: 0.45rem 0; border-bottom: 1px solid #F1F5F9; font-size: 0.95rem; }}
    .row:last-child {{ border-bottom: none; }}
    .muted {{ color: #475569; }}
    .expired {{ background: #FEF3C7; color: #B8860B; padding: 1rem; border-radius: 12px; font-weight: 700; text-align: center; border: 1px solid #D4A017; }}
  </style>
</head>
<body>
  <header>
    <h1>C.Vale • Rastreio</h1>
    <span id="status-badge" class="badge">Carregando...</span>
  </header>
  <div id="map"></div>
  <main class="panel">
    <div id="expired-box" class="expired" style="display:none;">
      Este voucher de rastreio expirou ou já foi encerrado.
    </div>
    <div id="info-card" class="card">
      <div class="row"><span class="muted">Veículo</span><strong id="placa">-</strong></div>
      <div class="row"><span class="muted">Origem</span><strong id="origem">-</strong></div>
      <div class="row"><span class="muted">Destinatário(s)</span><strong id="destinatarios">-</strong></div>
      <div class="row"><span class="muted">Núcleo(s) / Aviário(s)</span><strong id="aviarios-info">-</strong></div>
      <div class="row"><span class="muted">Extensionista</span><strong id="extensionista">-</strong></div>
      <div class="row"><span class="muted">Validade do Link</span><strong id="validade">-</strong></div>
      <div class="row"><span class="muted">Velocidade</span><strong id="velocidade">-</strong></div>
      <div class="row"><span class="muted">Última atualização</span><strong id="atualizado">-</strong></div>
    </div>
  </main>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const BASE = {prefix_json};
    const TOKEN = {token_json};
    if ('serviceWorker' in navigator) {{
      navigator.serviceWorker.register(BASE + '/sw.js').catch(() => {{}});
    }}
    const map = L.map('map').setView([-24.28, -53.84], 11);
    L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap'
    }}).addTo(map);
    let marker = null, routeLine = null;

    async function refresh() {{
      if (document.visibilityState !== 'visible') return;
      try {{
        const resp = await fetch(BASE + '/api/v1/vouchers/' + encodeURIComponent(TOKEN));
        if (resp.status === 410 || resp.status === 404) {{
          document.getElementById('status-badge').textContent = 'EXPIRADO';
          document.getElementById('expired-box').style.display = 'block';
          document.getElementById('info-card').style.display = 'none';
          return;
        }}
        if (!resp.ok) return;
        const d = await resp.json();
        document.getElementById('status-badge').textContent = d.status || '-';
        document.getElementById('placa').textContent = d.placa || '-';
        document.getElementById('origem').textContent = d.origem || '-';
        const dests = Array.isArray(d.destinatarios) ? d.destinatarios : [];
        const respTxt = dests.map(x => x.responsavel).filter(Boolean).join(', ') || d.responsavel || d.destino || '-';
        const extTxt = [...new Set(dests.map(x => x.extensionista).filter(Boolean))].join(', ') || d.extensionista || '-';
        const nucsTxt = (Array.isArray(d.nucleos) && d.nucleos.length ? d.nucleos.map(n => 'N' + n).join(', ') : (d.nucleo ? 'N' + d.nucleo : d.destino || '-'));
        const avsTxt = (Array.isArray(d.aviarios) && d.aviarios.length) ? ' • Aviários: ' + d.aviarios.join(', ') : '';
        document.getElementById('destinatarios').textContent = respTxt;
        document.getElementById('aviarios-info').textContent = nucsTxt + avsTxt;
        document.getElementById('extensionista').textContent = extTxt;
        document.getElementById('validade').textContent = d.expires_at ? new Date(d.expires_at).toLocaleString('pt-BR') : '-';
        if (Array.isArray(d.route_points) && d.route_points.length > 1) {{
          const pts = d.route_points.map(p => [p.lat, p.lng]);
          if (routeLine) map.removeLayer(routeLine);
          routeLine = L.polyline(pts, {{ color: '#0047AB', weight: 4 }}).addTo(map);
        }}
        if (d.ultima_posicao) {{
          const {{ lat, lng, velocidade, recebida_em }} = d.ultima_posicao;
          document.getElementById('velocidade').textContent = Math.round(velocidade || 0) + ' km/h';
          document.getElementById('atualizado').textContent = recebida_em ? new Date(recebida_em).toLocaleTimeString('pt-BR') : '-';
          if (!marker) {{
            marker = L.circleMarker([lat, lng], {{ radius: 9, color: '#FFF', weight: 2, fillColor: '#D4A017', fillOpacity: 0.95 }}).addTo(map);
            map.setView([lat, lng], 13);
          }} else {{
            marker.setLatLng([lat, lng]);
          }}
        }} else {{
          document.getElementById('velocidade').textContent = 'Aguardando sinal';
          document.getElementById('atualizado').textContent = '-';
        }}
      }} catch (_) {{}}
    }}
    refresh();
    setInterval(refresh, 15000);
  </script>
</body>
</html>"""


def render_portal_html(base_path: str = "") -> str:
    safe_base = html.escape(base_path.rstrip("/"), quote=True)
    return _PORTAL_TEMPLATE.replace("__BASE_PATH__", safe_base)


_PORTAL_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0047AB">
<link rel="icon" type="image/svg+xml" href="__BASE_PATH__/favicon.svg">
<link rel="apple-touch-icon" href="__BASE_PATH__/icon-192.png">
<link rel="manifest" href="__BASE_PATH__/manifest.json">
<title>C.Vale • Telemetria &amp; Vouchers</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
  :root {
    --bg: #F8FAFC; --surface: #FFFFFF; --text: #0F172A; --muted: #475569; --border: #E2E8F0;
    --cobalt: #0047AB; --cyan: #00A8E8; --gold: #D4A017; --gold-dark: #B8860B;
    --nav-h: 64px; --radius: 12px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); padding-bottom: calc(var(--nav-h) + 16px); }
  .topbar { background: var(--cobalt); color: #FFF; padding: 12px 16px; display: flex; justify-content: space-between; align-items: center; position: sticky; top: 0; z-index: 900; border-bottom: 3px solid var(--gold); }
  .topbar h1 { font-size: 1.05rem; font-weight: 700; }
  .topbar small { color: #E0F2FE; font-size: .75rem; display: block; }
  .nav-tabs { position: fixed; bottom: 0; left: 0; right: 0; height: var(--nav-h); background: var(--surface); border-top: 2px solid var(--border); display: none; z-index: 1000; }
  .nav-btn { flex: 1; min-height: 44px; min-width: 44px; border: 0; background: none; color: var(--muted); font-size: .72rem; font-weight: 600; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; cursor: pointer; }
  .nav-btn.active { color: var(--cobalt); border-top: 3px solid var(--gold); background: #F0F7FF; }
  .container { max-width: 1280px; margin: 0 auto; padding: 12px; }
  .view { display: none; }
  .view.active { display: block; }
  .grid { display: grid; gap: 12px; grid-template-columns: 1fr; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px; box-shadow: 0 1px 3px rgba(15,23,42,.06); }
  .card h2 { font-size: 1rem; color: var(--cobalt); margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
  .kpi { border-left: 4px solid var(--gold); }
  .kpi-val { font-size: 1.75rem; font-weight: 800; color: var(--text); margin: 4px 0; }
  .kpi-sub { font-size: .8rem; color: var(--gold-dark); font-weight: 600; }
  .chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 8px; margin-bottom: 8px; }
  .chip { min-height: 44px; padding: 0 14px; border-radius: 999px; border: 1px solid var(--cobalt); background: var(--surface); color: var(--cobalt); font-weight: 600; font-size: .82rem; white-space: nowrap; cursor: pointer; }
  .chip.active { background: var(--cobalt); color: #FFF; }
  #map { width: 100%; height: calc(100dvh - 245px); min-height: 360px; border-radius: var(--radius); border: 1px solid var(--border); z-index: 1; }
  .legend { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; font-size: .78rem; color: var(--muted); }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 4px; }
  .btn { min-height: 44px; padding: 0 14px; border-radius: 8px; border: 0; font-weight: 600; cursor: pointer; font-size: .85rem; display: inline-flex; align-items: center; justify-content: center; white-space: nowrap; }
  .btn-primary { background: var(--cobalt); color: #FFF; }
  .btn-cyan { background: var(--cyan); color: #0F172A; }
  .btn-gold { background: var(--gold); color: #FFF; }
  .btn-sm { min-height: 34px; padding: 4px 10px; font-size: .76rem; }
  .form-row { display: grid; gap: 8px; margin-bottom: 10px; }
  label { font-size: .82rem; font-weight: 600; color: var(--muted); }
  input, select { width: 100%; min-height: 44px; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--bg); color: var(--text); font-size: .9rem; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: .84rem; }
  th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); }
  th { color: var(--cobalt); font-weight: 700; background: var(--bg); }
  .list-item { padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
  .badge { padding: 3px 8px; border-radius: 6px; font-size: .74rem; font-weight: 700; background: #E0F2FE; color: var(--cobalt); }
  .badge-warn { background: #FEF3C7; color: var(--gold-dark); }
  .alarm-pill { display: none; align-items: center; gap: 4px; min-height: 34px; padding: 4px 10px; border-radius: 999px; border: 1px solid #FCA5A5; background: #FEE2E2; color: #991B1B; font-size: .76rem; font-weight: 800; cursor: pointer; }
  .grid-kpi { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
  .grid-kpi .kpi { padding: 10px; }
  .grid-kpi .kpi h2 { font-size: .78rem; margin-bottom: 2px; }
  .grid-kpi .kpi-val { font-size: 1.3rem; margin: 2px 0; }
  .grid-kpi .kpi-sub { font-size: .68rem; }
  .kpi-map-wrap { position: relative; }
  .kpi-map-wrap.expanded { position: fixed; inset: 0; z-index: 2500; background: #FFF; padding: 10px; display: flex; flex-direction: column; }
  .kpi-map-wrap.expanded #kpi-map { height: calc(100dvh - 60px) !important; flex: 1; }
  .kpi-expand-btn { position: absolute; top: 10px; right: 10px; z-index: 600; box-shadow: 0 2px 6px rgba(15,23,42,.25); }
  th.sortable { cursor: pointer; user-select: none; }
  th.sortable:hover { background: #E0F2FE; }
  .msg { font-size: .85rem; font-weight: 600; color: var(--cobalt); margin-top: 6px; }
  .desktop-only { display: none; }
  .mobile-only { display: flex; }
  .seg-bar { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 6px; margin-bottom: 10px; }
  .seg-btn { min-height: 40px; padding: 0 12px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--muted); font-weight: 700; font-size: .82rem; white-space: nowrap; cursor: pointer; }
  .seg-btn.active { background: var(--cobalt); color: #FFF; border-color: var(--cobalt); }
  @media (min-width: 768px) {
    body { padding-bottom: 24px; }
    .desktop-only { display: flex; }
    .mobile-only { display: none !important; }
    .nav-tabs { position: sticky; top: 61px; height: auto; border-top: 0; border-bottom: 2px solid var(--border); padding: 0 16px; }
    .nav-btn { flex: 0 0 auto; flex-direction: row; padding: 10px 18px; font-size: .9rem; gap: 6px; }
    .nav-btn.active { border-top: 0; border-bottom: 3px solid var(--gold); }
    .grid-2 { grid-template-columns: repeat(2, 1fr); }
    .grid-3 { grid-template-columns: repeat(3, 1fr); }
    .grid-4 { grid-template-columns: repeat(4, 1fr); }
    #map { height: calc(100vh - 220px); }
  }
</style>
</head>
<body>
<header class="topbar">
  <div><h1>C.Vale • Telemetria</h1><small id="sync-status">Acesso restrito</small></div>
  <div id="header-actions" style="display:none; gap:8px; align-items:center;">
    <button id="alarm-btn" class="alarm-pill" type="button" onclick="openAlarmsView()" title="Veículos > 300 min na fila (Estacionado / Sensor)">🚨 <span id="alarm-count">0</span></button>
    <button class="btn btn-cyan btn-sm" onclick="refreshAll()">Atualizar</button>
    <button class="btn btn-gold btn-sm desktop-only" onclick="logout()">Sair</button>
  </div>
</header>

<nav id="nav-tabs" class="nav-tabs" aria-label="Navegação principal">
  <button class="nav-btn active" data-tab="mapa"><span>🗺️</span>Mapa</button>
  <button class="nav-btn" data-tab="dashboards"><span>📊</span>Dashboards</button>
  <button class="nav-btn" data-tab="kpis"><span>⚡</span>KPIs</button>
  <button class="nav-btn" data-tab="vouchers"><span>🎫</span>Vouchers</button>
  <button class="nav-btn desktop-only" data-tab="mdm"><span>🏡</span>MDM</button>
  <button class="nav-btn desktop-only" id="nav-admin-btn" data-tab="admin" style="display:none;"><span>⚙️</span>Admin</button>
  <button class="nav-btn mobile-only" data-tab="mais"><span>☰</span>Mais</button>
</nav>

<main class="container">
  <section id="login-card" class="card" style="max-width:420px; margin:2rem auto;">
    <h2>Acesso C.Vale</h2>
    <form onsubmit="doLogin(event)" class="form-row">
      <label for="usr">Usuário</label>
      <input id="usr" autocomplete="username" required>
      <label for="pwd">Senha</label>
      <input id="pwd" type="password" autocomplete="current-password" required>
      <button class="btn btn-primary" type="submit">Entrar</button>
      <div id="login-msg" class="msg"></div>
    </form>
  </section>

  <div id="app" style="display:none;">
    <section id="tab-mapa" class="view active">
      <div class="card">
        <h2>
          <span>Frota em Tempo Real (5 min)</span>
          <span style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" type="button" onclick="toggleFocusPanel()">Focar &#9662;</button>
            <a class="btn btn-cyan btn-sm" style="text-decoration:none;display:inline-flex;align-items:center;" href="__BASE_PATH__/api/v1/fleet/positions.kmz">KMZ</a>
            <button class="btn btn-gold btn-sm" type="button" onclick="downloadFleetPng()">PNG</button>
            <button id="btn-collect-now" class="btn btn-cyan btn-sm" style="display:none;" onclick="collectNow()">Coletar</button>
          </span>
        </h2>
        <div class="chips" id="profile-filters">
          <button class="chip active" data-profile="Todos">Todos</button>
          <button class="chip" data-profile="racao_frango">Ração Frango</button>
          <button class="chip" data-profile="racao_peixe">Ração Peixe</button>
          <button class="chip" data-profile="aves_vivas">Aves Vivas</button>
          <button class="chip" data-profile="peixe_vivo">Peixe Vivo</button>
          <button class="chip" data-profile="suinos">Suínos</button>
          <button class="chip" id="btn-granja-filter" data-profile="__granja__">Em Granjas</button>
        </div>
        <div id="map-focus-panel" class="form-row" style="display:none; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin-bottom:8px;">
          <div style="display:flex; gap:6px;">
            <select id="map-fabrica-sel" aria-label="Selecionar fábrica"></select>
            <button class="btn btn-primary btn-sm" type="button" onclick="focusMapGeofence('map-fabrica-sel')">Fábrica</button>
          </div>
          <div style="display:flex; gap:6px;">
            <select id="map-produtor-sel" aria-label="Selecionar produtor"></select>
            <button class="btn btn-gold btn-sm" type="button" onclick="focusMapGeofence('map-produtor-sel')">Núcleo</button>
          </div>
        </div>
        <div id="map"></div>
        <div class="legend">
          <span><i class="dot" style="background:#0047AB"></i>Ração Frango (Fáb. 2)</span>
          <span><i class="dot" style="background:#00A8E8"></i>Ração Peixe (Fáb. 3)</span>
          <span><i class="dot" style="background:#D4A017"></i>Aves Vivas</span>
          <span><i class="dot" style="background:#0F172A"></i>Abatedouro / Outros</span>
        </div>
      </div>
    </section>

    <section id="tab-dashboards" class="view">
      <div class="seg-bar" role="tablist">
        <button class="seg-btn active" onclick="switchDashSeg('queue', this)">Fila Fábrica</button>
        <button class="seg-btn" onclick="switchDashSeg('deliveries', this)">Entregas Ração</button>
        <button class="seg-btn" onclick="switchDashSeg('trips', this)">Viagens</button>
        <button class="seg-btn" onclick="switchDashSeg('rodagem', this)">Rodagem / Km</button>
        <button class="seg-btn" onclick="switchDashSeg('pois', this)">POIs</button>
        <button class="seg-btn" onclick="switchDashSeg('audit', this)">Auditoria</button>
        <button class="seg-btn" id="seg-btn-alarms" onclick="switchDashSeg('alarms', this)">🚨 Alarmes</button>
      </div>
      <div id="dash-seg-queue">
        <div class="chips" id="queue-filters" style="margin-bottom:8px;"></div>
        <div class="grid grid-2">
          <div class="card">
            <h2 id="queue-map-title">Mapa do Pátio</h2>
            <div id="queue-map" style="width:100%; height:320px; border-radius:12px; border:1px solid #E2E8F0;"></div>
          </div>
          <div class="card"><h2>Em Fila Agora (Ordem de Chegada)</h2><div id="list-queue-open"></div></div>
        </div>
        <div class="card" style="margin-top:14px;"><h2>Histórico de Saídas (Unidade Selecionada)</h2><div id="list-queue-closed"></div></div>
      </div>
      <div id="dash-seg-deliveries" class="card" style="display:none;">
        <h2>
          <span>Entregas de Ração (&ge;10 min em Granja)</span>
          <span style="display:flex; gap:6px; flex-wrap:wrap;">
            <select id="deliv-preset" onchange="loadDeliveries()" style="min-height:34px; padding:4px 8px; width:auto;">
              <option value="today">Hoje</option>
              <option value="24h">24h</option>
              <option value="7d" selected>7 dias</option>
              <option value="30d">30 dias</option>
            </select>
            <button class="btn btn-gold btn-sm" type="button" onclick="exportDeliveriesXlsx()">Planilha (.xlsx)</button>
          </span>
        </h2>
        <div class="form-row" style="grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); align-items:center;">
          <input id="deliv-search" placeholder="Pesquisar produtor, núcleo ou placa..." oninput="renderDeliveriesTable()" style="min-height:38px;">
          <input id="deliv-uid-input" placeholder="Extrair entrega por UID (ex: 8+ chars)..." style="min-height:38px;">
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" type="button" onclick="openByUid('delivery')">Mapa / PNG</button>
            <button class="btn btn-cyan btn-sm" type="button" onclick="downloadUidFile('delivery','kmz')">KMZ</button>
            <button class="btn btn-gold btn-sm" type="button" onclick="downloadUidFile('delivery','xlsx')">XLSX</button>
          </div>
        </div>
        <div class="chips" id="deliv-type-chips">
          <button class="chip active" type="button" onclick="setDelivType('Todos', this)">Todos</button>
          <button class="chip" type="button" onclick="setDelivType('racao_frango', this)">Ração Frango</button>
          <button class="chip" type="button" onclick="setDelivType('racao_peixe', this)">Ração Peixe</button>
          <button class="chip" type="button" onclick="setDelivType('outros', this)">Outros</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr>
              <th class="sortable" onclick="sortDeliveries('associado_nome')">Associado <span id="sort-associado_nome"></span></th>
              <th class="sortable" onclick="sortDeliveries('nucleo')">Núcleo <span id="sort-nucleo"></span></th>
              <th class="sortable" onclick="sortDeliveries('permanencia_min')">Permanência <span id="sort-permanencia_min"></span></th>
              <th class="sortable" onclick="sortDeliveries('placa')">Placa <span id="sort-placa"></span></th>
              <th class="sortable" onclick="sortDeliveries('municipio')">Município / Área / Cap. <span id="sort-municipio"></span></th>
              <th>UID</th>
            </tr></thead>
            <tbody id="list-deliveries"></tbody>
          </table>
        </div>
      </div>
      <div id="dash-seg-trips" class="card" style="display:none;">
        <h2>
          <span>Viagens (Balança a Balança)</span>
          <span style="display:flex; gap:6px; flex-wrap:wrap;">
            <select id="trip-preset" onchange="loadTrips()" style="min-height:34px; padding:4px 8px; width:auto;">
              <option value="today">Hoje</option>
              <option value="24h">24h</option>
              <option value="7d" selected>7 dias</option>
              <option value="30d">30 dias</option>
            </select>
            <button class="btn btn-gold btn-sm" type="button" onclick="exportTripsXlsx()">Planilha (.xlsx)</button>
          </span>
        </h2>
        <div class="form-row" style="grid-template-columns: 1fr auto auto auto; align-items:center;">
          <input id="trip-uid-input" placeholder="Extrair viagem por UID (ex: 8+ chars)..." style="min-height:38px;">
          <button class="btn btn-primary btn-sm" type="button" onclick="openByUid('trip')">Mapa / PNG</button>
          <button class="btn btn-cyan btn-sm" type="button" onclick="downloadUidFile('trip','kmz')">KMZ</button>
          <button class="btn btn-gold btn-sm" type="button" onclick="downloadUidFile('trip','xlsx')">XLSX</button>
        </div>
        <div id="list-trips"></div>
      </div>
      <div id="dash-seg-pois" class="card" style="display:none;">
        <h2>
          <span>Visitas a POI (por Tipo de Estabelecimento)</span>
          <span style="display:flex; gap:6px;">
            <select id="poi-preset" onchange="loadPois()" style="min-height:34px; padding:4px 8px; width:auto;">
              <option value="today">Hoje</option>
              <option value="24h">24h</option>
              <option value="7d" selected>7 dias</option>
              <option value="30d">30 dias</option>
            </select>
            <button class="btn btn-gold btn-sm" type="button" onclick="exportPoisXlsx()">XLSX</button>
          </span>
        </h2>
        <div id="list-pois"></div>
      </div>
      <div id="dash-seg-rodagem" class="card" style="display:none;">
        <h2>
          <span>Rodagem &amp; Quilometragem por Frota / Caminhão</span>
          <span style="display:flex; gap:6px; flex-wrap:wrap;">
            <select id="rodagem-preset" onchange="loadRodagem()" style="min-height:34px; padding:4px 8px; width:auto;">
              <option value="today">Hoje</option>
              <option value="24h">24h</option>
              <option value="7d" selected>7 dias</option>
              <option value="30d">30 dias</option>
            </select>
            <select id="rodagem-perfil" onchange="loadRodagem()" style="min-height:34px; padding:4px 8px; width:auto;">
              <option value="">Todas as frotas</option>
              <option value="racao_frango">Ração Frango</option>
              <option value="racao_peixe">Ração Peixe</option>
              <option value="aves_vivas">Aves Vivas</option>
              <option value="peixe_vivo">Peixe Vivo</option>
              <option value="suinos">Suínos</option>
              <option value="abatedouro">Abatedouro</option>
            </select>
          </span>
        </h2>
        <div class="grid grid-3" style="margin-bottom:12px;">
          <div class="card kpi"><h2>Km Total</h2><div class="kpi-val" id="rod-km-total">--</div><div class="kpi-sub">viagens válidas</div></div>
          <div class="card kpi"><h2>Total de Viagens</h2><div class="kpi-val" id="rod-viagens-total">--</div><div class="kpi-sub">no período</div></div>
          <div class="card kpi"><h2>Média Km / Viagem</h2><div class="kpi-val" id="rod-media-km">--</div><div class="kpi-sub">km por viagem</div></div>
        </div>
        <div class="grid grid-2">
          <div>
            <h3 style="margin:0 0 8px; font-size:.95rem; color:#0047AB;">Quilometragem por Tipo de Caminhão</h3>
            <div class="table-wrap"><table><thead><tr><th>Tipo de Frota</th><th>Viagens</th><th>Km Total</th><th>Média/Viagem</th></tr></thead><tbody id="rod-tipo-body"></tbody></table></div>
          </div>
          <div>
            <h3 style="margin:0 0 8px; font-size:.95rem; color:#0047AB;">Rodagem por Caminhão (clique p/ rota)</h3>
            <div class="table-wrap" style="max-height:340px; overflow:auto;"><table><thead><tr><th>Placa</th><th>Tipo</th><th>Viagens</th><th>Km Total</th><th>Média</th></tr></thead><tbody id="rod-truck-body"></tbody></table></div>
          </div>
        </div>
      </div>
      <div id="dash-seg-audit" class="card" style="display:none;">
        <h2>
          <span>Auditoria de Visitas (Entrada em Geocercas)</span>
          <button class="btn btn-gold btn-sm" type="button" onclick="exportAuditXlsx()">XLSX</button>
        </h2>
        <div class="form-row" style="grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));">
          <input id="audit-q" placeholder="Granja / Ponto (ex: N101)" oninput="loadAuditVisits()">
          <input id="audit-placa" placeholder="Placa (opcional)" oninput="loadAuditVisits()">
          <select id="audit-role" onchange="loadAuditVisits()">
            <option value="">Todos os pontos</option>
            <option value="granja">Granjas (Avicultura)</option>
            <option value="fabrica">Fábricas</option>
            <option value="balanca">Balanças</option>
            <option value="zona_interna">Zonas Internas</option>
            <option value="poi">POIs</option>
          </select>
          <select id="audit-preset" onchange="loadAuditVisits()">
            <option value="today">Hoje</option>
            <option value="24h">24h</option>
            <option value="7d" selected>7 dias</option>
            <option value="30d">30 dias</option>
          </select>
        </div>
        <div id="list-audit"></div>
      </div>
      <div id="dash-seg-alarms" class="card" style="display:none;">
        <h2>🚨 Alarmes de Pátio (&gt; 300 min • Estacionado / Inatividade de Sensor)</h2>
        <div id="list-alarms"></div>
      </div>
    </section>

    <!-- Modal Rota & Local do Veículo (Dashboards) -->
    <div id="route-modal" style="display:none; position:fixed; inset:0; background:rgba(15,23,42,.6); z-index:1500; padding:16px; align-items:center; justify-content:center;">
      <div class="card" style="width:100%; max-width:760px; max-height:90dvh; overflow:auto;">
        <h2>
          <span id="route-modal-title">Local &amp; Rota Percorrida</span>
          <span style="display:flex; gap:6px;">
            <a id="route-kmz-link" class="btn btn-cyan btn-sm" style="text-decoration:none;display:inline-flex;align-items:center;" href="#">KMZ</a>
            <a id="route-xlsx-link" class="btn btn-gold btn-sm" style="text-decoration:none;display:inline-flex;align-items:center;display:none;" href="#">XLSX</a>
            <button class="btn btn-primary btn-sm" type="button" onclick="downloadCurrentRoutePng()">PNG</button>
            <button class="btn btn-gold btn-sm" type="button" onclick="closeRouteModal()">Fechar</button>
          </span>
        </h2>
        <div id="route-map" style="width:100%; height:360px; border-radius:12px; border:1px solid #E2E8F0;"></div>
        <small id="route-modal-info" style="display:block; margin-top:8px; color:#475569;"></small>
      </div>
    </div>

    <section id="tab-kpis" class="view">
      <div class="card" style="margin-bottom:12px;">
        <div class="form-row" style="grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); margin-bottom:0;">
          <select id="kpi-preset" onchange="toggleCustomDates(); loadKpis()">
            <option value="24h">Últimas 24h</option>
            <option value="today">Hoje</option>
            <option value="7d">Últimos 7 dias</option>
            <option value="30d">Últimos 30 dias</option>
            <option value="custom">Personalizado</option>
          </select>
          <input id="kpi-start" type="date" style="display:none;" onchange="loadKpis()">
          <input id="kpi-end" type="date" style="display:none;" onchange="loadKpis()">
          <select id="kpi-perfil" onchange="loadKpis()">
            <option value="">Todas as frotas</option>
            <option value="racao_frango">Ração Frango</option>
            <option value="racao_peixe">Ração Peixe</option>
            <option value="aves_vivas">Aves Vivas</option>
            <option value="peixe_vivo">Peixe Vivo</option>
            <option value="suinos">Suínos</option>
          </select>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-primary btn-sm" type="button" onclick="exportKpis('kmz')" style="flex:1;">KMZ</button>
            <button class="btn btn-gold btn-sm" type="button" onclick="exportKpis('xlsx')" style="flex:1;">XLSX</button>
          </div>
        </div>
      </div>
      <div class="grid-kpi">
        <div class="card kpi" style="cursor:pointer; border-color:#0047AB;" onclick="selectKpiMetric('speed', this)"><h2>Velocidade Média</h2><div class="kpi-val" id="kpi-speed">--</div><div class="kpi-sub">km/h • maiores vel.</div></div>
        <div class="card kpi" style="cursor:pointer;" onclick="selectKpiMetric('brake', this)"><h2>Frenagem Brusca</h2><div class="kpi-val" id="kpi-brake">--</div><div class="kpi-sub">Aves Vivas • pontos</div></div>
        <div class="card kpi" style="cursor:pointer;" onclick="selectKpiMetric('security', this)"><h2>Eventos Segurança</h2><div class="kpi-val" id="kpi-sec">--</div><div class="kpi-sub">Heatmap de risco</div></div>
      </div>
      <div class="card" style="margin-top:10px;">
        <h2>
          <span>Mapa KPI — <span id="kpi-heat-title">Velocidade Média</span></span>
          <span class="seg-bar" style="margin:0; padding:0;">
            <button class="seg-btn active" id="btn-kpi-mode-heat" type="button" onclick="setKpiMapMode('heat', this)">Heatmap</button>
            <button class="seg-btn" id="btn-kpi-mode-pts" type="button" onclick="setKpiMapMode('points', this)">Pontos</button>
          </span>
        </h2>
        <div id="kpi-map-wrap" class="kpi-map-wrap">
          <button id="btn-kpi-expand" class="btn btn-primary btn-sm kpi-expand-btn" type="button" onclick="toggleKpiMapExpand()">Ampliar</button>
          <div id="kpi-map" style="width:100%; height:340px; border-radius:12px; border:1px solid #E2E8F0;"></div>
        </div>
        <div id="kpi-legend" class="legend">
          <span><i class="dot" style="background:#0047AB"></i>Velocidade: heatmap das maiores velocidades</span>
          <span><i class="dot" style="background:#D4A017"></i>Frenagem / Eventos: pontos exatos clicáveis</span>
          <span><i class="dot" style="background:#DC2626"></i>Segurança: concentração de ocorrências</span>
        </div>
      </div>
      <div class="card" style="margin-top:12px;">
        <h2>Categorias de Eventos (clique para ver no mapa)</h2>
        <div id="kpi-events-detail" class="grid grid-4"></div>
      </div>
    </section>

    <section id="tab-mdm" class="view">
      <div class="grid grid-2">
        <div class="card">
          <h2>
            <span>Auditoria MDM • Granjas (MTech &harr; N+Inteiro)</span>
            <span style="display:flex; gap:6px; flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm" id="btn-sync-mdm" type="button" onclick="syncGeofencesMdm()">Atualizar Geocercas</button>
              <label class="btn btn-cyan btn-sm" style="display:inline-flex; align-items:center; margin:0; cursor:pointer;">
                Importar MTech (.xlsx/.csv)<input type="file" accept=".xlsx,.csv,.txt" style="display:none;" onchange="importMdmCsv(this)">
              </label>
            </span>
          </h2>
          <div id="mdm-msg" class="msg"></div>
          <div style="display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap;">
            <span class="badge" id="mdm-total">0 núcleos</span>
            <span class="badge" id="mdm-ok">0 cadastrados</span>
            <span class="badge badge-warn" id="mdm-pend">0 pendentes</span>
          </div>
          <input id="mdm-filter" placeholder="Filtrar núcleo, nome ou status (pendente/cadastrado)..." oninput="renderMdmList()" style="margin-bottom:8px;">
          <div id="list-mdm" style="max-height:420px; overflow:auto;"></div>
        </div>
        <div class="card">
          <h2>Mapa da Granja &amp; Geocerca</h2>
          <div id="mdm-map" style="width:100%; height:440px; border-radius:12px; border:1px solid #E2E8F0;"></div>
          <small id="mdm-map-info" style="display:block; margin-top:8px; color:#475569;">Clique em um núcleo na lista para visualizar localização e geocerca.</small>
        </div>
      </div>
    </section>

    <section id="tab-vouchers" class="view">
      <div class="grid grid-2">
        <div class="card" id="voucher-create-card" style="display:none;">
          <h2>
            <span>Emitir Voucher de Rastreio</span>
            <button class="btn btn-cyan btn-sm" onclick="syncCatalogs()">Sincronizar Frota/Cercas</button>
          </h2>
          <form onsubmit="createVoucher(event)" class="form-row">
            <label for="ativo">Caminhão</label><select id="ativo" required></select>
            <label for="origem">Origem (Fábrica)</label><select id="origem" required></select>
            <label for="destino">Destino (Granja)</label><select id="destino" required></select>
            <label for="voucher-aviarios">Aviário(s) (opcional, ex: 1001, 1002)</label><input id="voucher-aviarios" placeholder="1001, 1002">
            <label for="data-exec">Data de Execução</label><input id="data-exec" type="date" required>
            <button class="btn btn-gold" type="submit">Gerar Voucher</button>
            <div id="voucher-msg" class="msg"></div>
          </form>
        </div>
        <div class="card">
          <h2>
            <span>Viagens &amp; Vouchers (TTL 24h)</span>
            <button id="btn-clear-vouchers" class="btn btn-sm" style="background:#FEE2E2; color:#991B1B; display:none;" type="button" onclick="clearAllVouchers()">Limpar Todos</button>
          </h2>
          <div class="table-wrap"><table><thead><tr><th>Placa / UID</th><th>Origem &rarr; Destino</th><th>Status</th><th>Ações / PWA</th></tr></thead><tbody id="vouchers-body"></tbody></table></div>
        </div>
      </div>
    </section>

    <section id="tab-admin" class="view">
      <div class="grid grid-2">
        <div class="card">
          <h2>Gestão de Usuários (RBAC 3 Níveis)</h2>
          <form onsubmit="createUser(event)" class="form-row">
            <input id="new-usr" placeholder="Usuário" required>
            <input id="new-pwd" type="password" placeholder="Senha (mín 6)" minlength="6" required>
            <select id="new-role"><option value="user">user (consulta)</option><option value="supervisor">supervisor (expedição)</option><option value="admin">admin (total)</option></select>
            <button class="btn btn-primary" type="submit">Criar Usuário</button>
            <div id="admin-msg" class="msg"></div>
          </form>
          <div id="list-users"></div>
          <hr style="border:0; border-top:1px solid #E2E8F0; margin:12px 0;">
          <h2>Regras de Viagem &amp; Fila</h2>
          <form onsubmit="saveAdminSettings(event)" class="form-row" style="grid-template-columns: 1fr 1fr auto; align-items:end;">
            <div>
              <label for="cfg-min-km">Distância mínima p/ viagem (km)</label>
              <input id="cfg-min-km" type="number" step="0.1" min="0" value="2.0" required>
            </div>
            <div>
              <label for="cfg-queue-unit">Unidade padrão Fila da Fábrica</label>
              <select id="cfg-queue-unit" required>
                <option value="EXPEDICAO FABRICA 2">EXPEDICAO FABRICA 2</option>
              </select>
            </div>
            <button class="btn btn-gold" type="submit">Salvar Regras</button>
          </form>
          <div id="cfg-msg" class="msg"></div>
        </div>
        <div class="card">
          <h2>
            <span>Caminhões por Garagem &amp; Planilha</span>
            <span style="display:flex; gap:6px; flex-wrap:wrap;">
              <a class="btn btn-cyan btn-sm" style="text-decoration:none; display:inline-flex; align-items:center;" href="__BASE_PATH__/api/v1/ativos/export.csv">Exportar CSV</a>
              <label class="btn btn-gold btn-sm" style="display:inline-flex; align-items:center; margin:0; cursor:pointer;">
                Importar CSV<input type="file" accept=".csv,.txt" style="display:none;" onchange="importFleetCsv(this)">
              </label>
            </span>
          </h2>
          <div class="form-row" style="grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));">
            <select id="bulk-garagem" onchange="renderTrucksAdmin()"></select>
            <select id="bulk-perfil">
              <option value="racao_frango">racao_frango</option>
              <option value="racao_peixe">racao_peixe</option>
              <option value="aves_vivas">aves_vivas</option>
              <option value="peixe_vivo">peixe_vivo</option>
              <option value="suinos">suinos</option>
              <option value="abatedouro">abatedouro</option>
              <option value="outros">outros</option>
            </select>
            <select id="bulk-base">
              <option value="">Sem base</option>
              <option value="Fábrica 2">Fábrica 2</option>
              <option value="Fábrica 3">Fábrica 3</option>
            </select>
            <button class="btn btn-primary btn-sm" type="button" onclick="applyBulkGaragem()">Aplicar na Garagem</button>
          </div>
          <div id="truck-admin-msg" class="msg"></div>
          <div id="list-trucks-admin" style="max-height:360px; overflow:auto;"></div>
        </div>
      </div>
    </section>
    <section id="tab-mais" class="view">
      <div class="card">
        <h2>Mais Opções</h2>
        <div class="form-row">
          <button class="btn btn-primary" type="button" onclick="openSubTab('mdm')">🏡 Auditoria MDM (Granjas)</button>
          <button id="mais-admin-btn" class="btn btn-cyan" type="button" style="display:none;" onclick="openSubTab('admin')">⚙️ Administração &amp; Frota</button>
          <button class="btn btn-gold" type="button" onclick="logout()">Sair da Conta</button>
        </div>
      </div>
    </section>
  </div>
</main>

<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js"></script>
<script src="https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"></script>
<script>
const BASE = "__BASE_PATH__";
const COLORS = { racao_frango: "#0047AB", racao_peixe: "#00A8E8", aves_vivas: "#D4A017", peixe_vivo: "#0E7490", suinos: "#7C3AED", abatedouro: "#0F172A", outros: "#64748B" };
let map, layerGroup, focusLayer, mdmMap, mdmLayer, routeMap, routeLayer, kpiMap, kpiHeatLayer, kpiPointsLayer;
let fleetData = [], mapGeofences = [], mdmData = [], trucksAdminData = [], deliveriesData = [], delivTypeFilter = "Todos", delivSort = { col: "chegada_at", asc: false }, queueData = { em_fila: [], historico_saidas: [], default_queue_unit: "EXPEDICAO FABRICA 2" }, queueFilter = "", queueMap = null, queueLayer = null, lastRoutePts = [], lastRouteLabel = "rota", activeProfile = "Todos", activeKpiMetric = "speed", kpiMapMode = "heat", lastKpiData = {}, CURRENT_USER = null;

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function api(path, opts = {}) {
  const r = await fetch(`${BASE}${path}`, { credentials: "same-origin", headers: {"Content-Type": "application/json", ...(opts.headers || {})}, ...opts });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
  return data;
}

function openSubTab(tabName) {
  document.querySelectorAll(".nav-btn, .view").forEach(el => el.classList.remove("active"));
  document.getElementById(`tab-${tabName}`).classList.add("active");
  if (tabName === "mdm") { initMdmMap(); setTimeout(() => mdmMap.invalidateSize(), 120); }
}

function toggleFocusPanel() {
  const el = document.getElementById("map-focus-panel");
  el.style.display = el.style.display === "none" ? "grid" : "none";
}

function switchDashSeg(seg, btnEl) {
  document.querySelectorAll("#tab-dashboards .seg-btn").forEach(b => b.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  ["queue", "deliveries", "trips", "rodagem", "pois", "audit", "alarms"].forEach(s => {
    document.getElementById(`dash-seg-${s}`).style.display = s === seg ? "block" : "none";
  });
  if (seg === "audit") loadAuditVisits();
  if (seg === "rodagem") loadRodagem();
  if (seg === "alarms") renderAlarmsSection();
  if (seg === "queue" && queueMap) setTimeout(() => { queueMap.invalidateSize(); renderQueueSections(); }, 120);
}

function openAlarmsView() {
  document.querySelectorAll(".nav-btn, .view").forEach(el => el.classList.remove("active"));
  document.querySelectorAll('.nav-btn[data-tab="dashboards"]').forEach(b => b.classList.add("active"));
  document.getElementById("tab-dashboards").classList.add("active");
  switchDashSeg("alarms", document.getElementById("seg-btn-alarms"));
}

document.querySelectorAll(".nav-btn").forEach(btn => btn.onclick = () => {
  document.querySelectorAll(".nav-btn, .view").forEach(el => el.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  if (btn.dataset.tab === "mapa" && map) setTimeout(() => map.invalidateSize(), 120);
  if (btn.dataset.tab === "dashboards") { initQueueMap(); setTimeout(() => { if (queueMap) { queueMap.invalidateSize(); renderQueueSections(); } }, 120); }
  if (btn.dataset.tab === "mdm") { initMdmMap(); setTimeout(() => mdmMap.invalidateSize(), 120); }
  if (btn.dataset.tab === "kpis") { initKpiMap(); setTimeout(() => kpiMap.invalidateSize(), 120); loadKpis(); }
});

document.querySelectorAll("#profile-filters .chip").forEach(chip => chip.onclick = () => {
  document.querySelectorAll("#profile-filters .chip").forEach(c => c.classList.remove("active"));
  chip.classList.add("active");
  activeProfile = chip.dataset.profile;
  renderMarkers();
});

function initMap() {
  if (map) return;
  map = L.map("map", { preferCanvas: true }).setView([-24.28, -53.84], 10);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM", crossOrigin: true }).addTo(map);
  layerGroup = L.layerGroup().addTo(map);
  focusLayer = L.layerGroup().addTo(map);
}

function renderMarkers() {
  if (!layerGroup) return;
  layerGroup.clearLayers();
  const filtered = fleetData.filter(v => {
    if (activeProfile === "__granja__") return v.cerca_atual_role === "granja";
    return activeProfile === "Todos" || v.perfil_frota === activeProfile;
  });
  filtered.forEach(v => {
    if (v.lat == null || v.lng == null) return;
    const extraMdm = (v.associado_nome ? `<br>Responsável: ${esc(v.associado_nome)}` : "") + (v.extensionista ? `<br>Extensionista: ${esc(v.extensionista)}` : "");
    L.circleMarker([v.lat, v.lng], { radius: 8, color: "#FFF", weight: 2, fillColor: COLORS[v.perfil_frota] || COLORS.outros, fillOpacity: .95 })
      .bindPopup(`<b>${esc(v.placa)}</b><br>${esc(v.perfil_frota)} • ${Math.round(v.velocidade || 0)} km/h<br>Cerca: ${esc(v.cerca_atual_nome || "Em rota")}${extraMdm}<br>GPS: ${esc(v.data_hora_gps)}`)
      .addTo(layerGroup);
  });
}

async function loadMapGeofences() {
  mapGeofences = await api("/api/v1/map/geofences").catch(() => []);
  const fabs = mapGeofences.filter(g => (g.categoria || "").toUpperCase().includes("FABRICA"));
  const prods = mapGeofences.filter(g => (g.categoria || "").toUpperCase().includes("AVICULTURA"));
  document.getElementById("map-fabrica-sel").innerHTML = fabs.map(f => `<option value="${esc(f.wikidados_id)}">${esc(f.nome)}</option>`).join("");
  document.getElementById("map-produtor-sel").innerHTML = prods.map(p => `<option value="${esc(p.wikidados_id)}">${esc(p.nome)}${p.associado_nome ? " • " + esc(p.associado_nome) : ""}</option>`).join("");
  const qSel = document.getElementById("cfg-queue-unit");
  if (qSel) {
    const cur = qSel.value || "EXPEDICAO FABRICA 2";
    const units = [...new Set(["EXPEDICAO FABRICA 2", ...mapGeofences.filter(g => { const c = (g.categoria || "").toUpperCase(); return c.includes("FABRICA") || c.includes("ABATEDOURO"); }).map(g => g.nome)])];
    qSel.innerHTML = units.map(u => `<option value="${esc(u)}">${esc(u)}</option>`).join("");
    qSel.value = cur;
  }
}

function focusMapGeofence(selectId) {
  const id = document.getElementById(selectId).value;
  const g = mapGeofences.find(x => x.wikidados_id === id);
  if (!g || !focusLayer) return;
  focusLayer.clearLayers();
  const popupHtml = `<b>${esc(g.nome)}</b>${g.associado_nome ? "<br>Responsável: " + esc(g.associado_nome) : ""}${g.extensionista ? "<br>Extensionista: " + esc(g.extensionista) : ""}`;
  if (g.geo_tipo === "circle" && g.lat_centro != null && g.raio_metros) {
    const c = L.circle([g.lat_centro, g.lng_centro], { radius: g.raio_metros, color: "#0047AB", fillColor: "#00A8E8", fillOpacity: 0.25 }).bindPopup(popupHtml).addTo(focusLayer);
    map.fitBounds(c.getBounds(), { padding: [30, 30] });
    c.openPopup();
  } else if (g.geo_tipo === "polygon" && g.geo_json && Array.isArray(g.geo_json.coordinates)) {
    const pts = g.geo_json.coordinates.map(p => Array.isArray(p) ? [p[0], p[1]] : [p.lat, p.lng]).filter(p => p[0] != null);
    if (pts.length) {
      const poly = L.polygon(pts, { color: "#0047AB", fillColor: "#D4A017", fillOpacity: 0.25 }).bindPopup(popupHtml).addTo(focusLayer);
      map.fitBounds(poly.getBounds(), { padding: [30, 30] });
      poly.openPopup();
    }
  } else if (g.lat_centro != null) {
    map.setView([g.lat_centro, g.lng_centro], 15);
  }
}

async function boot() {
  try {
    CURRENT_USER = await api("/api/v1/auth/me");
    showApp();
  } catch {
    document.getElementById("login-card").style.display = "block";
  }
}

async function doLogin(e) {
  e.preventDefault();
  const msg = document.getElementById("login-msg");
  msg.textContent = "";
  try {
    CURRENT_USER = await api("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ username: document.getElementById("usr").value, password: document.getElementById("pwd").value }) });
    showApp();
  } catch (err) { msg.textContent = err.message; }
}

async function logout() { await api("/api/v1/auth/logout", { method: "POST" }); location.reload(); }

function showApp() {
  const isSup = CURRENT_USER.role === "supervisor" || CURRENT_USER.role === "admin";
  const isAdm = CURRENT_USER.role === "admin";
  document.getElementById("login-card").style.display = "none";
  document.getElementById("app").style.display = "block";
  document.getElementById("nav-tabs").style.display = "flex";
  document.getElementById("header-actions").style.display = "flex";
  document.getElementById("voucher-create-card").style.display = isSup ? "block" : "none";
  document.getElementById("btn-collect-now").style.display = isSup ? "inline-block" : "none";
  document.getElementById("nav-admin-btn").style.display = isAdm ? "" : "none";
  document.getElementById("mais-admin-btn").style.display = isAdm ? "block" : "none";
  document.getElementById("data-exec").value = new Date().toISOString().slice(0, 10);
  initMap();
  refreshAll();
}

async function loadFleet() {
  try {
    fleetData = await api("/api/v1/fleet/positions");
    renderMarkers();
    document.getElementById("sync-status").textContent = `${CURRENT_USER.username} (${CURRENT_USER.role}) • ${fleetData.length} veículos • ${new Date().toLocaleTimeString("pt-BR")}`;
  } catch { document.getElementById("sync-status").textContent = "Erro ao carregar mapa"; }
}

async function collectNow() {
  await api("/api/v1/collector/run", { method: "POST" });
  refreshAll();
}

function _renderCanvasPng(pts, title, asLine) {
  const valid = pts.filter(p => p.lat != null && p.lng != null);
  if (!valid.length) { alert("Sem pontos para exportar PNG."); return; }
  const cvs = document.createElement("canvas");
  cvs.width = 960; cvs.height = 600;
  const ctx = cvs.getContext("2d");
  ctx.fillStyle = "#F8FAFC"; ctx.fillRect(0, 0, cvs.width, cvs.height);
  ctx.fillStyle = "#0047AB"; ctx.fillRect(0, 0, cvs.width, 46);
  ctx.fillStyle = "#FFFFFF"; ctx.font = "bold 18px system-ui"; ctx.fillText(`C.Vale • ${title}`, 16, 30);

  const lats = valid.map(p => p.lat), lngs = valid.map(p => p.lng);
  const minLat = Math.min(...lats), maxLat = Math.max(...lats), minLng = Math.min(...lngs), maxLng = Math.max(...lngs);
  const pad = 55, w = cvs.width - pad * 2, h = cvs.height - pad * 2 - 30;
  const toX = lng => pad + ((lng - minLng) / ((maxLng - minLng) || 0.01)) * w;
  const toY = lat => 56 + pad / 2 + (1 - (lat - minLat) / ((maxLat - minLat) || 0.01)) * h;

  if (asLine && valid.length >= 2) {
    ctx.strokeStyle = "#0047AB"; ctx.lineWidth = 4; ctx.beginPath();
    valid.forEach((p, i) => i === 0 ? ctx.moveTo(toX(p.lng), toY(p.lat)) : ctx.lineTo(toX(p.lng), toY(p.lat)));
    ctx.stroke();
  }
  valid.forEach((p, idx) => {
    const isLast = asLine && idx === valid.length - 1;
    ctx.fillStyle = isLast ? "#D4A017" : (asLine ? "#00A8E8" : (COLORS[p.perfil_frota] || "#0047AB"));
    ctx.beginPath(); ctx.arc(toX(p.lng), toY(p.lat), isLast ? 7 : 5, 0, Math.PI * 2); ctx.fill();
    if (!asLine && p.placa) {
      ctx.fillStyle = "#0F172A"; ctx.font = "11px system-ui"; ctx.fillText(p.placa, toX(p.lng) + 7, toY(p.lat) + 3);
    }
  });
  const a = document.createElement("a");
  a.href = cvs.toDataURL("image/png");
  a.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.png`;
  a.click();
}

async function captureElementPng(elId, filename, fallbackPts, fallbackTitle, asLine) {
  const el = document.getElementById(elId);
  if (el && typeof html2canvas === "function") {
    try {
      const cvs = await html2canvas(el, { useCORS: true, allowTaint: false, backgroundColor: "#F8FAFC" });
      const a = document.createElement("a");
      a.href = cvs.toDataURL("image/png");
      a.download = `${filename}.png`;
      a.click();
      return;
    } catch (_) {}
  }
  _renderCanvasPng(fallbackPts, fallbackTitle, asLine);
}

function downloadFleetPng() {
  const filtered = fleetData.filter(v => activeProfile === "__granja__" ? v.cerca_atual_role === "granja" : (activeProfile === "Todos" || v.perfil_frota === activeProfile));
  captureElementPng("map", `frota_${activeProfile}`, filtered, `Frota ${activeProfile}`, false);
}

function downloadCurrentRoutePng() {
  captureElementPng("route-map", lastRouteLabel, lastRoutePts, lastRouteLabel, true);
}

function setQueueFilter(unit) {
  queueFilter = unit || "";
  renderQueueSections();
}

function initQueueMap() {
  if (queueMap || !document.getElementById("queue-map")) return;
  queueMap = L.map("queue-map").setView([-24.28, -53.84], 15);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM" }).addTo(queueMap);
  queueLayer = L.layerGroup().addTo(queueMap);
}

function renderQueueSections() {
  const qOpen = queueData.em_fila || [];
  const qClosed = queueData.historico_saidas || [];
  const alarms = qOpen.filter(x => Number(x.tempo_atual_min || 0) > 300);
  const aBtn = document.getElementById("alarm-btn");
  if (aBtn) {
    aBtn.style.display = alarms.length ? "inline-flex" : "none";
    document.getElementById("alarm-count").textContent = String(alarms.length);
  }
  renderAlarmsSection();
  const geoUnits = mapGeofences.filter(g => {
    const cat = (g.categoria || "").toUpperCase();
    return cat.includes("FABRICA") || cat.includes("ABATEDOURO");
  }).map(g => g.nome);
  const units = [...new Set([queueData.default_queue_unit, ...geoUnits, ...qOpen.map(x => x.cerca_nome), ...qClosed.map(x => x.cerca_nome)].filter(Boolean))];
  if (!queueFilter || !units.includes(queueFilter)) {
    queueFilter = (queueData.default_queue_unit && units.includes(queueData.default_queue_unit))
      ? queueData.default_queue_unit
      : (units[0] || "EXPEDICAO FABRICA 2");
  }
  document.getElementById("queue-filters").innerHTML = units.map(u => `<button class="chip ${queueFilter === u ? "active" : ""}" data-unit="${esc(u)}" onclick="setQueueFilter(this.dataset.unit)">${esc(u)}</button>`).join("");
  document.getElementById("queue-map-title").textContent = `Mapa do Pátio • ${queueFilter}`;

  const openFiltered = qOpen.filter(x => x.cerca_nome === queueFilter);
  const closedFiltered = qClosed.filter(x => x.cerca_nome === queueFilter);

  document.getElementById("list-queue-open").innerHTML = openFiltered.length
    ? openFiltered.map((q, idx) => {
        const mins = Number(q.tempo_atual_min || 0);
        const isAlarm = mins > 300;
        const dt = `Entrada: ${new Date(q.entered_at).toLocaleTimeString("pt-BR")}`;
        const badgeStyle = isAlarm ? 'style="background:#FEE2E2;color:#991B1B;border:1px solid #FCA5A5;"' : "";
        return `<div class="list-item" style="cursor:pointer;" onclick="openVehicleRoute('${esc(q.ativo_wikidados_id)}','${esc(q.placa)}')"><div><span class="badge" style="margin-right:6px;">#${idx + 1}</span>${isAlarm ? "🚨 " : ""}<b>${esc(q.placa)}</b><br><small style="color:${isAlarm ? "#991B1B" : "#475569"}">${dt}${isAlarm ? " • Alerta (&gt;300m)" : ""}</small></div><span class="badge ${!isAlarm && mins >= 60 ? "badge-warn" : ""}" ${badgeStyle}>${esc(mins)} min</span></div>`;
      }).join("")
    : "<small>Nenhum veículo na fila desta unidade</small>";

  document.getElementById("list-queue-closed").innerHTML = closedFiltered.length
    ? closedFiltered.map(q => {
        const mins = Number(q.permanencia_min || 0);
        const dtObj = q.exited_at ? new Date(q.exited_at) : null;
        const dt = (dtObj && !isNaN(dtObj)) ? `Saída: ${dtObj.toLocaleTimeString("pt-BR")}` : "Saída recente";
        return `<div class="list-item" style="cursor:pointer;" onclick="openVehicleRoute('${esc(q.ativo_wikidados_id)}','${esc(q.placa)}')"><div><b>${esc(q.placa)}</b><br><small style="color:#475569">${dt}</small></div><span class="badge">${esc(mins)} min</span></div>`;
      }).join("")
    : "<small>Sem saídas recentes nesta unidade</small>";

  initQueueMap();
  if (!queueLayer) return;
  queueLayer.clearLayers();
  const geo = mapGeofences.find(g => g.nome === queueFilter);
  let fitted = false;
  if (geo) {
    if (geo.geo_tipo === "circle" && geo.lat_centro != null && geo.raio_metros) {
      const c = L.circle([geo.lat_centro, geo.lng_centro], { radius: geo.raio_metros, color: "#0047AB", fillColor: "#00A8E8", fillOpacity: 0.16, weight: 2 }).addTo(queueLayer);
      queueMap.fitBounds(c.getBounds(), { padding: [24, 24] });
      fitted = true;
    } else if (geo.geo_tipo === "polygon" && geo.geo_json && Array.isArray(geo.geo_json.coordinates)) {
      const pts = geo.geo_json.coordinates.map(p => Array.isArray(p) ? [p[0], p[1]] : [p.lat, p.lng]).filter(p => p[0] != null);
      if (pts.length) {
        const poly = L.polygon(pts, { color: "#0047AB", fillColor: "#00A8E8", fillOpacity: 0.16, weight: 2 }).addTo(queueLayer);
        queueMap.fitBounds(poly.getBounds(), { padding: [24, 24] });
        fitted = true;
      }
    }
  }
  const truckPts = [];
  openFiltered.forEach((q, idx) => {
    if (q.lat == null || q.lng == null) return;
    truckPts.push([q.lat, q.lng]);
    const isAlarm = Number(q.tempo_atual_min || 0) > 300;
    const pinBg = isAlarm ? "#DC2626" : "#0047AB";
    const icon = L.divIcon({
      className: "",
      html: `<div style="width:20px;height:20px;border-radius:50%;background:${pinBg};color:#fff;border:1.5px solid #fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(0,0,0,.35);">${idx + 1}</div>`,
      iconSize: [20, 20],
      iconAnchor: [10, 10],
    });
    L.marker([q.lat, q.lng], { icon })
      .bindPopup(`<b>${isAlarm ? "🚨 " : ""}#${idx + 1} • ${esc(q.placa)}</b><br>Entrada: ${new Date(q.entered_at).toLocaleTimeString("pt-BR")}<br>Espera: ${esc(q.tempo_atual_min)} min`)
      .addTo(queueLayer);
  });
  if (!fitted && truckPts.length) {
    queueMap.fitBounds(L.latLngBounds(truckPts), { padding: [30, 30], maxZoom: 16 });
  }
}

function renderAlarmsSection() {
  const el = document.getElementById("list-alarms");
  if (!el) return;
  const alarms = (queueData.em_fila || []).filter(x => Number(x.tempo_atual_min || 0) > 300);
  el.innerHTML = alarms.length
    ? alarms.map(q => `<div class="list-item" style="cursor:pointer;" onclick="openVehicleRoute('${esc(q.ativo_wikidados_id)}','${esc(q.placa)}')"><div><b>🚨 ${esc(q.placa)}</b> • ${esc(q.cerca_nome)}<br><small style="color:#991B1B">Entrada: ${new Date(q.entered_at).toLocaleString("pt-BR")} • Possível estacionado ou falha de sensor/hardware</small></div><span class="badge badge-warn">${Math.round(Number(q.tempo_atual_min || 0))} min</span></div>`).join("")
    : "<small>Nenhum veículo acima de 300 min em pátio.</small>";
}

async function loadPois() {
  const preset = document.getElementById("poi-preset").value;
  const pois = await api(`/api/v1/poi-visits?preset=${encodeURIComponent(preset)}`).catch(() => []);
  if (!pois.length) { document.getElementById("list-pois").innerHTML = "<small>Sem visitas a POI no período</small>"; return; }
  const groups = {};
  pois.forEach(p => { (groups[p.cerca_categoria || "OUTROS"] ||= []).push(p); });
  document.getElementById("list-pois").innerHTML = Object.entries(groups).map(([cat, rows]) => `
    <div style="margin-bottom:10px;">
      <div style="font-weight:700; color:#0047AB; margin-bottom:4px;">${esc(cat)} <span class="badge badge-warn">${rows.length}</span></div>
      ${rows.map(p => `<div class="list-item" style="cursor:pointer;" onclick="openVehicleRoute('${esc(p.ativo_wikidados_id)}','${esc(p.placa)}')"><div><b>${esc(p.placa)}</b> • ${esc(p.cerca_nome)}</div><span class="badge">${esc(p.permanencia_min ?? "-")} min</span></div>`).join("")}
    </div>`).join("");
}

function exportPoisXlsx() {
  const preset = document.getElementById("poi-preset").value;
  window.location.href = `${BASE}/api/v1/poi-visits/export.xlsx?preset=${encodeURIComponent(preset)}`;
}

function _auditQs() {
  return new URLSearchParams({
    preset: document.getElementById("audit-preset").value,
    q: document.getElementById("audit-q").value,
    placa: document.getElementById("audit-placa").value,
    role: document.getElementById("audit-role").value,
  }).toString();
}

async function loadAuditVisits() {
  const rows = await api(`/api/v1/audit/visits?${_auditQs()}`).catch(() => []);
  document.getElementById("list-audit").innerHTML = rows.map(r => {
    const ent = r.entered_at ? new Date(r.entered_at).toLocaleString("pt-BR") : "-";
    const sai = r.exited_at ? new Date(r.exited_at).toLocaleTimeString("pt-BR") : "Ainda no local";
    return `<div class="list-item" style="cursor:pointer;" onclick="openVehicleRoute('${esc(r.ativo_wikidados_id)}','${esc(r.placa)}')"><div><b>${esc(r.placa)}</b> • ${esc(r.cerca_nome)}${r.associado_nome ? " (" + esc(r.associado_nome) + ")" : ""} <span class="badge">${esc(r.cerca_role || r.cerca_categoria)}</span><br><small style="color:#475569">Entrada: ${ent} &rarr; Saída: ${sai}</small></div><span class="badge badge-warn">${esc(r.permanencia_min ?? "ativo")} min</span></div>`;
  }).join("") || "<small>Nenhuma entrada em geocerca encontrada para os filtros.</small>";
}

function exportAuditXlsx() {
  window.location.href = `${BASE}/api/v1/audit/visits/export.xlsx?${_auditQs()}`;
}

function setDelivType(tipo, btnEl) {
  delivTypeFilter = tipo;
  document.querySelectorAll("#deliv-type-chips .chip").forEach(c => c.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  renderDeliveriesTable();
}

function sortDeliveries(col) {
  if (delivSort.col === col) delivSort.asc = !delivSort.asc;
  else { delivSort.col = col; delivSort.asc = true; }
  renderDeliveriesTable();
}

function renderDeliveriesTable() {
  const q = (document.getElementById("deliv-search")?.value || "").toLowerCase().trim();
  const filtered = deliveriesData.filter(d => {
    if (delivTypeFilter !== "Todos" && (d.perfil_frota || "outros") !== delivTypeFilter) return false;
    if (!q) return true;
    return (`${d.associado_nome || ""} ${d.nucleo || ""} ${d.placa || ""} ${d.extensionista || ""}`).toLowerCase().includes(q);
  });
  filtered.sort((a, b) => {
    const va = a[delivSort.col] ?? "", vb = b[delivSort.col] ?? "";
    const cmp = (typeof va === "number" && typeof vb === "number") ? (va - vb) : String(va).localeCompare(String(vb), "pt-BR", { numeric: true });
    return delivSort.asc ? cmp : -cmp;
  });
  ["associado_nome", "nucleo", "permanencia_min", "placa", "municipio"].forEach(c => {
    const sp = document.getElementById(`sort-${c}`);
    if (sp) sp.textContent = delivSort.col === c ? (delivSort.asc ? "▲" : "▼") : "";
  });
  document.getElementById("list-deliveries").innerHTML = filtered.map(d => {
    const uid = String(d.delivery_uid || d.id || "");
    return `<tr style="cursor:pointer;" onclick="openRecordRoute('delivery','${esc(uid)}')">
      <td><b>${esc(d.associado_nome || "-")}</b><br><small style="color:#475569">${esc(d.extensionista || "")}</small></td>
      <td><span class="badge">N${esc(d.nucleo ?? "-")}</span></td>
      <td><b>${esc(d.permanencia_min)} min</b><br><small style="color:#475569">${d.chegada_at ? new Date(d.chegada_at).toLocaleTimeString("pt-BR") : ""}</small></td>
      <td>${esc(d.placa)}</td>
      <td>${esc(d.municipio || "-")}<br><small style="color:#475569">${esc(Math.round(d.area_total || 0))} m² • ${esc(d.capacidade_cabecas || 0)} cab.</small></td>
      <td><small>${esc(uid.slice(0, 8))}</small></td>
    </tr>`;
  }).join("") || `<tr><td colspan="6"><small>Sem entregas registradas no período</small></td></tr>`;
}

async function loadDeliveries() {
  const preset = document.getElementById("deliv-preset").value;
  deliveriesData = await api(`/api/v1/feed-deliveries?preset=${encodeURIComponent(preset)}`).catch(() => []);
  renderDeliveriesTable();
}

async function loadTrips() {
  const preset = document.getElementById("trip-preset").value;
  const trips = await api(`/api/v1/trips?preset=${encodeURIComponent(preset)}`).catch(() => []);
  const isSup = CURRENT_USER.role === "supervisor" || CURRENT_USER.role === "admin";
  document.getElementById("list-trips").innerHTML = trips.map(t => {
    const uid = String(t.trip_uid || t.id || "");
    const kmStr = Number(t.km_rodado || 0).toFixed(1);
    return `<div class="list-item"><div style="cursor:pointer;" onclick="openRecordRoute('trip','${esc(uid)}')"><b>${esc(t.placa)}</b> ${esc(t.origem_nome)} &rarr; ${esc(t.destino_nome || "Em rota")} (${kmStr} km) <span class="badge">${esc(uid.slice(0, 8))}</span> ${t.excecao_tipo ? `<span class="badge badge-warn">${esc(t.excecao_tipo)}</span>` : ""}</div>${isSup ? `<div><button class="btn btn-gold btn-sm" onclick="classifyTrip('${esc(uid)}','pernoite_casa')">Casa</button> <button class="btn btn-cyan btn-sm" onclick="classifyTrip('${esc(uid)}','reparo')">Reparo</button></div>` : ""}</div>`;
  }).join("") || "<small>Sem viagens registradas no período</small>";
}

function exportDeliveriesXlsx() {
  window.location.href = `${BASE}/api/v1/feed-deliveries/export.xlsx?preset=${encodeURIComponent(document.getElementById("deliv-preset").value)}`;
}
function exportTripsXlsx() {
  window.location.href = `${BASE}/api/v1/trips/export.xlsx?preset=${encodeURIComponent(document.getElementById("trip-preset").value)}`;
}
function downloadUidFile(kind, fmt) {
  const uid = document.getElementById(kind === "delivery" ? "deliv-uid-input" : "trip-uid-input").value.trim();
  if (uid.length < 8) { alert("Informe pelo menos 8 caracteres do UID."); return; }
  const ep = kind === "delivery" ? "feed-deliveries" : "trips";
  window.location.href = `${BASE}/api/v1/${ep}/${encodeURIComponent(uid)}/export.${fmt}`;
}
function openByUid(kind) {
  const uid = document.getElementById(kind === "delivery" ? "deliv-uid-input" : "trip-uid-input").value.trim();
  if (uid.length < 8) { alert("Informe pelo menos 8 caracteres do UID."); return; }
  openRecordRoute(kind, uid);
}

async function openRecordRoute(kind, uid) {
  const ep = kind === "delivery" ? "feed-deliveries" : "trips";
  const rec = await api(`/api/v1/${ep}/${encodeURIComponent(uid)}`).catch(() => null);
  if (!rec) { alert("UID não encontrado."); return; }
  document.getElementById("route-modal").style.display = "flex";
  const title = kind === "delivery"
    ? `${rec.associado_nome || ""} (N${rec.nucleo || "-"}) • ${rec.placa}`
    : `Viagem ${rec.placa} (${String(uid).slice(0, 8)})`;
  document.getElementById("route-modal-title").textContent = title;
  document.getElementById("route-kmz-link").href = `${BASE}/api/v1/${ep}/${encodeURIComponent(uid)}/export.kmz`;
  const xLink = document.getElementById("route-xlsx-link");
  xLink.href = `${BASE}/api/v1/${ep}/${encodeURIComponent(uid)}/export.xlsx`;
  xLink.style.display = "inline-flex";
  lastRouteLabel = `${kind}_${String(uid).slice(0, 8)}`;
  if (!routeMap) {
    routeMap = L.map("route-map", { preferCanvas: true }).setView([-24.28, -53.84], 11);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM", crossOrigin: true }).addTo(routeMap);
    routeLayer = L.layerGroup().addTo(routeMap);
  }
  setTimeout(() => routeMap.invalidateSize(), 100);
  routeLayer.clearLayers();
  const pts = rec.points || [];
  lastRoutePts = pts;
  if (!pts.length) {
    document.getElementById("route-modal-info").textContent = `UID: ${uid} • Sem pontos de GPS salvos nessa janela.`;
    return;
  }
  const line = L.polyline(pts.map(p => [p.lat, p.lng]), { color: "#0047AB", weight: 4 }).addTo(routeLayer);
  const last = pts[pts.length - 1];
  L.circleMarker([last.lat, last.lng], { radius: 9, color: "#FFF", weight: 2, fillColor: "#D4A017", fillOpacity: 1 })
    .bindPopup(`<b>${esc(rec.placa)}</b><br>${Math.round(last.velocidade || 0)} km/h • ${esc(last.cerca_atual_nome || "Em rota")}`)
    .addTo(routeLayer).openPopup();
  routeMap.fitBounds(line.getBounds(), { padding: [25, 25] });
  document.getElementById("route-modal-info").textContent = kind === "delivery"
    ? `UID: ${rec.delivery_uid} • Permanência: ${rec.permanencia_min} min • ${rec.municipio || ""} • Extensionista: ${rec.extensionista || "-"}`
    : `UID: ${rec.trip_uid} • Km: ${Number(rec.km_rodado || 0).toFixed(1)} • ${rec.origem_nome} → ${rec.destino_nome || "Em rota"}`;
}

async function loadDashboards() {
  const [queue] = await Promise.all([api("/api/v1/factory-queue")].map(p => p.catch(() => ({}))));
  queueData = (queue && queue.em_fila) ? queue : { em_fila: [], historico_saidas: [] };
  renderQueueSections();
  loadDeliveries();
  loadTrips();
  loadPois();
}

function closeRouteModal() { document.getElementById("route-modal").style.display = "none"; }

async function openVehicleRoute(ativoId, placa) {
  if (!ativoId) return;
  document.getElementById("route-modal").style.display = "flex";
  document.getElementById("route-modal-title").textContent = `Veículo ${placa} • Local & Rota (24h)`;
  document.getElementById("route-kmz-link").href = `${BASE}/api/v1/ativos/${encodeURIComponent(ativoId)}/route.kmz?hours=24`;
  document.getElementById("route-xlsx-link").style.display = "none";
  lastRouteLabel = `rota_${placa}`;
  if (!routeMap) {
    routeMap = L.map("route-map", { preferCanvas: true }).setView([-24.28, -53.84], 11);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM", crossOrigin: true }).addTo(routeMap);
    routeLayer = L.layerGroup().addTo(routeMap);
  }
  setTimeout(() => routeMap.invalidateSize(), 100);
  routeLayer.clearLayers();
  const pts = await api(`/api/v1/ativos/${encodeURIComponent(ativoId)}/route?hours=24`).catch(() => []);
  lastRoutePts = pts;
  if (!pts.length) {
    document.getElementById("route-modal-info").textContent = "Sem pontos salvos nas últimas 24h para este veículo.";
    return;
  }
  const latlngs = pts.map(p => [p.lat, p.lng]);
  const line = L.polyline(latlngs, { color: "#0047AB", weight: 4 }).addTo(routeLayer);
  const last = pts[pts.length - 1];
  L.circleMarker([last.lat, last.lng], { radius: 9, color: "#FFF", weight: 2, fillColor: "#D4A017", fillOpacity: 1 })
    .bindPopup(`<b>${esc(placa)} (Atual)</b><br>${Math.round(last.velocidade || 0)} km/h • ${esc(last.cerca_atual_nome || "Em rota")}`)
    .addTo(routeLayer).openPopup();
  routeMap.fitBounds(line.getBounds(), { padding: [25, 25] });
  document.getElementById("route-modal-info").textContent = `${pts.length} pontos capturados • Último GPS: ${last.data_hora_gps || "-"}`;
}

async function classifyTrip(id, excecao_tipo) {
  await api(`/api/v1/trips/${encodeURIComponent(id)}/exception`, { method: "PATCH", body: JSON.stringify({ excecao_tipo }) });
  loadDashboards();
}

function toggleCustomDates() {
  const custom = document.getElementById("kpi-preset").value === "custom";
  document.getElementById("kpi-start").style.display = custom ? "block" : "none";
  document.getElementById("kpi-end").style.display = custom ? "block" : "none";
}

function initKpiMap() {
  if (kpiMap) return;
  kpiMap = L.map("kpi-map").setView([-24.28, -53.84], 10);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM" }).addTo(kpiMap);
  kpiPointsLayer = L.layerGroup().addTo(kpiMap);
}

function toggleKpiMapExpand() {
  const wrap = document.getElementById("kpi-map-wrap");
  const btn = document.getElementById("btn-kpi-expand");
  if (!wrap || !btn) return;
  const exp = wrap.classList.toggle("expanded");
  btn.textContent = exp ? "Voltar ao normal" : "Ampliar";
  setTimeout(() => { if (kpiMap) kpiMap.invalidateSize(); }, 120);
}

function setKpiMapMode(mode, btnEl) {
  kpiMapMode = mode;
  document.getElementById("btn-kpi-mode-heat").classList.toggle("active", mode === "heat");
  document.getElementById("btn-kpi-mode-pts").classList.toggle("active", mode === "points");
  renderKpiMapLayer();
}

function selectKpiMetric(metric, cardEl) {
  activeKpiMetric = metric;
  document.querySelectorAll("#tab-kpis .kpi").forEach(c => c.style.borderColor = "#E2E8F0");
  if (cardEl) cardEl.style.borderColor = "#0047AB";
  const titles = { speed: "Velocidade Média (Maiores Velocidades)", brake: "Frenagem Brusca (Aves Vivas)", security: "Eventos de Segurança" };
  document.getElementById("kpi-heat-title").textContent = titles[metric] || metric.replace("cat:", "Evento: ");
  const autoMode = (metric === "speed" || metric === "security") ? "heat" : "points";
  kpiMapMode = autoMode;
  document.getElementById("btn-kpi-mode-heat").classList.toggle("active", autoMode === "heat");
  document.getElementById("btn-kpi-mode-pts").classList.toggle("active", autoMode === "points");
  loadKpis();
}

function _kpiQueryString() {
  const preset = document.getElementById("kpi-preset").value;
  const start = document.getElementById("kpi-start").value;
  const end = document.getElementById("kpi-end").value;
  const perfil = document.getElementById("kpi-perfil").value;
  const qs = new URLSearchParams({ preset, perfil_frota: perfil, metric: activeKpiMetric });
  if (preset === "custom" && start && end) { qs.set("start", start); qs.set("end", end); }
  return qs.toString();
}

function exportKpis(fmt) {
  window.location.href = `${BASE}/api/v1/kpis/export.${fmt}?${_kpiQueryString()}`;
}

function renderKpiMapLayer() {
  initKpiMap();
  if (kpiHeatLayer) { kpiMap.removeLayer(kpiHeatLayer); kpiHeatLayer = null; }
  if (kpiPointsLayer) kpiPointsLayer.clearLayers();
  const pts = lastKpiData.map_points || [];
  if (!pts.length) return;
  const latLngs = pts.map(p => [p.lat, p.lng]);
  if (kpiMapMode === "heat" && typeof L.heatLayer === "function") {
    kpiHeatLayer = L.heatLayer(pts.map(p => [p.lat, p.lng, p.weight || 0.8]), { radius: 18, blur: 14, max: 1.0, maxZoom: 14 }).addTo(kpiMap);
  } else {
    pts.forEach(p => {
      const dt = p.occurred_at ? new Date(p.occurred_at).toLocaleString("pt-BR") : "";
      L.circleMarker([p.lat, p.lng], { radius: 7, color: "#FFF", weight: 2, fillColor: "#D4A017", fillOpacity: 0.95 })
        .bindPopup(`<b>${esc(p.placa || "-")}</b><br>${esc(p.label)}<br>${Math.round(p.velocidade || 0)} km/h${dt ? "<br><small>" + esc(dt) + "</small>" : ""}`)
        .addTo(kpiPointsLayer);
    });
  }
  if (latLngs.length === 1) {
    kpiMap.setView(latLngs[0], 14);
  } else {
    kpiMap.fitBounds(L.latLngBounds(latLngs), { padding: [30, 30], maxZoom: 14 });
  }
}

async function loadRodagem() {
  const preset = document.getElementById("rodagem-preset").value;
  const perfil = document.getElementById("rodagem-perfil").value;
  const r = await api(`/api/v1/rodagem?preset=${encodeURIComponent(preset)}&perfil_frota=${encodeURIComponent(perfil)}`).catch(() => ({}));
  const tot = r.totais || {};
  document.getElementById("rod-km-total").textContent = `${tot.km_total ?? 0} km`;
  document.getElementById("rod-viagens-total").textContent = tot.total_viagens ?? 0;
  document.getElementById("rod-media-km").textContent = `${tot.media_km_viagem ?? 0} km`;
  document.getElementById("rod-tipo-body").innerHTML = (r.por_tipo || []).map(t =>
    `<tr><td><b>${esc(t.perfil_frota)}</b></td><td>${esc(t.qtd_viagens)}</td><td><b>${esc(t.km_total)} km</b></td><td>${esc(t.media_km)} km</td></tr>`
  ).join("") || "<tr><td colspan='4'><small>Sem viagens válidas no período</small></td></tr>";
  document.getElementById("rod-truck-body").innerHTML = (r.por_caminhao || []).map(c =>
    `<tr style="cursor:pointer;" onclick="openVehicleRoute('${esc(c.ativo_wikidados_id)}','${esc(c.placa)}')"><td><b>${esc(c.placa)}</b></td><td><span class="badge">${esc(c.perfil_frota)}</span></td><td>${esc(c.qtd_viagens)}</td><td><b>${esc(c.km_total)} km</b></td><td>${esc(c.media_km)} km</td></tr>`
  ).join("") || "<tr><td colspan='5'><small>Sem viagens válidas no período</small></td></tr>";
}

async function loadKpis() {
  const k = await api(`/api/v1/kpis?${_kpiQueryString()}`).catch(() => ({}));
  lastKpiData = k;
  document.getElementById("kpi-speed").textContent = k.velocidade_media_kmh ?? "--";
  document.getElementById("kpi-brake").textContent = k.frenagem_brusca_aves_24h ?? "--";
  document.getElementById("kpi-sec").textContent = k.eventos_seguranca_24h ?? "--";
  const cats = Object.entries(k.eventos_por_categoria_24h || {});
  document.getElementById("kpi-events-detail").innerHTML = cats.map(([c, q]) => {
    const activeBorder = activeKpiMetric === `cat:${c}` ? "border-color:#0047AB;" : "";
    return `<div class="card kpi" style="cursor:pointer; ${activeBorder}" onclick="selectKpiMetric('cat:${esc(c)}', this); document.getElementById('kpi-map').scrollIntoView({behavior:'smooth'});"><h2>${esc(c)}</h2><div class="kpi-val">${esc(q)}</div><div class="kpi-sub">ver ocorrências no mapa</div></div>`;
  }).join("") || "<small>Sem eventos no período</small>";
  renderKpiMapLayer();
}

async function linkVoucherPrompt(token) {
  const avStr = prompt("Código(s) do(s) Aviário(s) separados por vírgula (ex: 1001, 1002) ou deixe vazio para informar o Núcleo:");
  if (avStr === null) return;
  const aviarios = avStr.split(",").map(s => s.trim()).filter(Boolean);
  let nucleo = null;
  if (!aviarios.length) {
    const nucStr = prompt("Número do Núcleo do produtor (ex: 101):");
    if (nucStr === null) return;
    const n = parseInt(nucStr.replace(/\D/g, ""), 10);
    nucleo = isNaN(n) ? null : n;
  }
  const prod = prompt("Nome/Referência do destinatário (opcional, preenchido pelo MTech):") || null;
  await api(`/api/v1/vouchers/${encodeURIComponent(token)}/vincular`, { method: "PATCH", body: JSON.stringify({ nucleo, aviarios, produtor_ref: prod }) });
  loadVouchers();
}

async function deleteVoucher(token) {
  if (!confirm("Apagar este voucher?")) return;
  await api(`/api/v1/vouchers/${encodeURIComponent(token)}`, { method: "DELETE" });
  loadVouchers();
}

async function clearAllVouchers() {
  if (!confirm("Apagar TODOS os vouchers cadastrados?")) return;
  await api("/api/v1/vouchers", { method: "DELETE" });
  loadVouchers();
}

async function loadVouchers() {
  const rows = await api("/api/v1/vouchers").catch(() => []);
  const isSup = CURRENT_USER.role !== "user";
  const clearBtn = document.getElementById("btn-clear-vouchers");
  if (clearBtn) clearBtn.style.display = isSup ? "inline-flex" : "none";
  document.getElementById("vouchers-body").innerHTML = rows.map(v => {
    const uidShort = String(v.voucher_uid || "").slice(0, 8);
    const avs = Array.isArray(v.aviarios) && v.aviarios.length ? ` • Av: ${v.aviarios.join(", ")}` : "";
    const dests = Array.isArray(v.destinatarios) && v.destinatarios.length ? v.destinatarios.map(d => d.responsavel || ("N" + d.nucleo)).join(", ") : (v.responsavel || v.produtor_ref || "");
    const extraDest = (dests ? `<br><small style="color:#0047AB">${esc(dests)}${esc(avs)}</small>` : "") + (v.extensionista ? `<br><small style="color:#475569">Ext: ${esc(v.extensionista)}</small>` : "");
    const linkBtn = isSup ? `<button class="btn btn-cyan btn-sm" onclick="linkVoucherPrompt('${esc(v.voucher_token)}')">Vincular</button>` : "";
    const delBtn = isSup ? `<button class="btn btn-sm" style="background:#FEE2E2;color:#991B1B;" onclick="deleteVoucher('${esc(v.voucher_token)}')">Apagar</button>` : "";
    return `<tr><td><b>${esc(v.ativo_placa || "-")}</b><br><small style="color:#475569">${esc(uidShort)} ${v.auto_criado ? "• AUTO" : ""}</small></td><td>${esc(v.origem_nome)} &rarr; ${esc(v.destino_nome)}${extraDest}</td><td><span class="badge">${esc(v.status)}</span></td><td style="display:flex;gap:6px;flex-wrap:wrap;"><a class="btn btn-gold btn-sm" style="text-decoration:none;display:inline-flex;align-items:center;" href="${BASE}/r/${esc(v.voucher_token)}" target="_blank">PWA</a>${linkBtn}${delBtn}</td></tr>`;
  }).join("");
  if (CURRENT_USER.role !== "user") {
    const data = await api("/api/v1/catalogs").catch(() => ({ ativos: [], cercas: [] }));
    document.getElementById("ativo").innerHTML = data.ativos.map(a => `<option value="${esc(a.wikidados_id)}">${esc(a.placa)} - ${esc(a.descricao)}</option>`).join("");
    const fab = data.cercas.filter(c => (c.categoria || "").includes("FABRICA"));
    const gra = data.cercas.filter(c => (c.categoria || "").includes("AVICULTURA"));
    document.getElementById("origem").innerHTML = (fab.length ? fab : data.cercas).map(c => `<option value="${esc(c.wikidados_id)}">${esc(c.nome)}</option>`).join("");
    document.getElementById("destino").innerHTML = (gra.length ? gra : data.cercas).map(c => `<option value="${esc(c.wikidados_id)}">${esc(c.nome)}</option>`).join("");
  }
}

async function syncCatalogs() {
  const msg = document.getElementById("voucher-msg");
  msg.textContent = "Sincronizando...";
  const res = await api("/api/v1/sync", { method: "POST" });
  msg.textContent = `Sincronizado: ${res.ativos_sincronizados} ativos, ${res.cercas_sincronizadas} cercas.`;
  loadVouchers();
}

async function createVoucher(e) {
  e.preventDefault();
  const msg = document.getElementById("voucher-msg");
  try {
    const avs = (document.getElementById("voucher-aviarios").value || "").split(",").map(s => s.trim()).filter(Boolean);
    const res = await api("/api/v1/vouchers", { method: "POST", body: JSON.stringify({ ativo_wikidados_id: document.getElementById("ativo").value, cerca_origem_id: document.getElementById("origem").value, cerca_destino_id: document.getElementById("destino").value, data_execucao: document.getElementById("data-exec").value, aviarios: avs }) });
    msg.innerHTML = `Voucher: <a href="${esc(res.tracking_url)}" target="_blank">${esc(res.tracking_url)}</a>`;
    loadVouchers();
  } catch (err) { msg.textContent = err.message; }
}

async function loadAdmin() {
  if (CURRENT_USER.role !== "admin") return;
  const [users, trucks, cfg] = await Promise.all([api("/api/v1/users"), api("/api/v1/ativos/all"), api("/api/v1/admin/settings")].map(p => p.catch(() => [])));
  if (cfg && cfg.min_trip_km != null) document.getElementById("cfg-min-km").value = cfg.min_trip_km;
  if (cfg && cfg.default_queue_unit) document.getElementById("cfg-queue-unit").value = cfg.default_queue_unit;
  document.getElementById("list-users").innerHTML = users.map(u => `<div class="list-item"><span>${esc(u.username)}</span><span class="badge">${esc(u.role)}</span></div>`).join("");
  trucksAdminData = trucks;
  const garagens = [...new Set(trucks.map(t => t.garagem || "(Sem garagem)"))];
  document.getElementById("bulk-garagem").innerHTML = `<option value="">Todas as garagens (${trucks.length})</option>` + garagens.map(g => `<option value="${esc(g)}">${esc(g)}</option>`).join("");
  renderTrucksAdmin();
}

function renderTrucksAdmin() {
  const gFilter = document.getElementById("bulk-garagem").value;
  const list = gFilter ? trucksAdminData.filter(t => (t.garagem || "(Sem garagem)") === gFilter) : trucksAdminData;
  document.getElementById("list-trucks-admin").innerHTML = list.map(t => `<div class="list-item"><div><b>${esc(t.placa)}</b><br><small style="color:#475569">${esc(t.garagem || "Sem garagem")}</small></div><select onchange="updateTruck('${esc(t.wikidados_id)}',this.value,'${esc(t.base_cerca_id)}')"><option ${t.perfil_frota==="outros"?"selected":""} value="outros">outros</option><option ${t.perfil_frota==="racao_frango"?"selected":""} value="racao_frango">racao_frango</option><option ${t.perfil_frota==="racao_peixe"?"selected":""} value="racao_peixe">racao_peixe</option><option ${t.perfil_frota==="aves_vivas"?"selected":""} value="aves_vivas">aves_vivas</option><option ${t.perfil_frota==="peixe_vivo"?"selected":""} value="peixe_vivo">peixe_vivo</option><option ${t.perfil_frota==="suinos"?"selected":""} value="suinos">suinos</option><option ${t.perfil_frota==="abatedouro"?"selected":""} value="abatedouro">abatedouro</option></select><select onchange="updateTruck('${esc(t.wikidados_id)}','${esc(t.perfil_frota)}',this.value)"><option value="">Sem base</option><option ${t.base_cerca_id==="Fábrica 2"?"selected":""}>Fábrica 2</option><option ${t.base_cerca_id==="Fábrica 3"?"selected":""}>Fábrica 3</option></select></div>`).join("");
}

async function applyBulkGaragem() {
  const garagem = document.getElementById("bulk-garagem").value;
  if (!garagem) { alert("Selecione uma garagem específica."); return; }
  const res = await api("/api/v1/ativos/bulk-garagem", { method: "POST", body: JSON.stringify({ garagem, perfil_frota: document.getElementById("bulk-perfil").value, base_cerca_id: document.getElementById("bulk-base").value }) });
  document.getElementById("truck-admin-msg").textContent = `${res.atualizados} caminhões atualizados na garagem ${garagem}.`;
  loadAdmin();
}

function importFleetCsv(input) {
  const file = input.files[0]; if (!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    const res = await api("/api/v1/ativos/import.csv", { method: "POST", body: JSON.stringify({ csv_text: reader.result }) });
    document.getElementById("truck-admin-msg").textContent = `${res.atualizados} caminhões atualizados via planilha.`;
    loadAdmin();
  };
  reader.readAsText(file);
}

function initMdmMap() {
  if (mdmMap) return;
  mdmMap = L.map("mdm-map").setView([-24.28, -53.84], 10);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OSM" }).addTo(mdmMap);
  mdmLayer = L.layerGroup().addTo(mdmMap);
}

async function syncGeofencesMdm() {
  const msg = document.getElementById("mdm-msg");
  const btn = document.getElementById("btn-sync-mdm");
  if (btn) btn.disabled = true;
  if (msg) msg.textContent = "Sincronizando geocercas com a WikiDados...";
  try {
    const res = await api("/api/v1/sync", { method: "POST" });
    await Promise.all([loadMdm(), loadMapGeofences()]);
    if (msg) msg.textContent = `Geocercas atualizadas: ${res.cercas_sincronizadas} cercas sincronizadas.`;
  } catch (err) {
    if (msg) msg.textContent = err.message || "Erro ao sincronizar geocercas.";
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function loadMdm() {
  mdmData = await api("/api/v1/mdm/granjas").catch(() => []);
  const ok = mdmData.filter(x => x.status_cadastro === "cadastrado").length;
  document.getElementById("mdm-total").textContent = `${mdmData.length} núcleos`;
  document.getElementById("mdm-ok").textContent = `${ok} cadastrados`;
  document.getElementById("mdm-pend").textContent = `${mdmData.length - ok} pendentes`;
  renderMdmList();
}

async function createMdmGeofence(nucleo) {
  const g = mdmData.find(x => x.nucleo === nucleo);
  const resp = g ? (g.mtech_nome || "-") : "-";
  if (!confirm(`Cadastrar geocerca N${nucleo} (AVICULTURA, raio 200m) na WikiDados?\nResponsável: ${resp}`)) return;
  const msg = document.getElementById("mdm-msg");
  if (msg) msg.textContent = `Criando geocerca N${nucleo} na WikiDados...`;
  try {
    const res = await api(`/api/v1/mdm/granjas/${encodeURIComponent(nucleo)}/criar-cerca`, { method: "POST" });
    await Promise.all([loadMdm(), loadMapGeofences()]);
    if (msg) msg.textContent = `Geocerca ${res.descricao} (${res.radius}m) criada com sucesso.`;
    focusMdm(nucleo);
  } catch (err) {
    if (msg) msg.textContent = err.message || `Erro ao criar geocerca N${nucleo}.`;
  }
}

function renderMdmList() {
  const q = (document.getElementById("mdm-filter").value || "").toLowerCase();
  const isSup = CURRENT_USER && CURRENT_USER.role !== "user";
  const rows = mdmData.filter(g => !q || String(g.nucleo).includes(q) || (g.mtech_nome || "").toLowerCase().includes(q) || g.status_cadastro.includes(q));
  document.getElementById("list-mdm").innerHTML = rows.map((g) => {
    const canCreate = isSup && g.status_cadastro === "pendente" && g.mtech_lat != null && g.mtech_lng != null;
    const actionBtn = canCreate
      ? `<button class="btn btn-gold btn-sm" type="button" onclick="event.stopPropagation(); createMdmGeofence(${g.nucleo})">+ Cerca 200m</button>`
      : "";
    return `<div class="list-item" style="cursor:pointer;" onclick="focusMdm(${g.nucleo})"><div><b>N${esc(g.nucleo)}</b> • ${esc(g.mtech_nome || g.cerca_nome || "-")}<br><small style="color:#475569">${esc(g.municipio || "")} • ${esc(g.qtd_aviarios || 1)} aviário(s) • ${esc(Math.round(g.area_total || 0))} m²${g.extensionista ? " • Ext: " + esc(g.extensionista) : ""}</small></div><span style="display:flex;gap:6px;align-items:center;">${actionBtn}<span class="badge ${g.status_cadastro==="pendente"?"badge-warn":""}">${esc(g.status_cadastro)}</span></span></div>`;
  }).join("") || "<small>Importe a planilha do MTech (.xlsx/.csv) para auditar.</small>";
}

function focusMdm(nucleo) {
  initMdmMap();
  mdmLayer.clearLayers();
  const g = mdmData.find(x => x.nucleo === nucleo);
  if (!g) return;
  const lat = g.lat_centro ?? g.mtech_lat, lng = g.lng_centro ?? g.mtech_lng;
  if (lat != null && lng != null) {
    L.marker([lat, lng]).bindPopup(`<b>N${esc(g.nucleo)}</b><br>Responsável: ${esc(g.mtech_nome || g.cerca_nome || "-")}${g.extensionista ? "<br>Extensionista: " + esc(g.extensionista) : ""}`).addTo(mdmLayer).openPopup();
    if (g.geo_tipo === "circle" && g.raio_metros) {
      L.circle([lat, lng], { radius: g.raio_metros, color: "#0047AB", fillColor: "#00A8E8", fillOpacity: 0.25 }).addTo(mdmLayer);
      mdmMap.setView([lat, lng], 15);
    } else if (g.geo_tipo === "polygon" && g.geo_json && Array.isArray(g.geo_json.coordinates)) {
      const pts = g.geo_json.coordinates.map(p => Array.isArray(p) ? [p[0], p[1]] : [p.lat, p.lng]).filter(p => p[0] != null);
      if (pts.length) {
        const poly = L.polygon(pts, { color: "#0047AB", fillColor: "#D4A017", fillOpacity: 0.25 }).addTo(mdmLayer);
        mdmMap.fitBounds(poly.getBounds(), { padding: [20, 20] });
      }
    } else {
      mdmMap.setView([lat, lng], 14);
    }
    document.getElementById("mdm-map-info").textContent = `Núcleo ${g.nucleo}: ${g.status_cadastro.toUpperCase()} (${g.geo_tipo || "somente coordenada MTech"})`;
  } else {
    document.getElementById("mdm-map-info").textContent = `Núcleo ${g.nucleo}: pendente na WikiDados e sem lat/lng no MTech.`;
  }
}

function importMdmCsv(input) {
  const file = input.files[0]; if (!file) return;
  const reader = new FileReader();
  if (file.name.toLowerCase().endsWith(".xlsx")) {
    reader.onload = async () => {
      const b64 = btoa(String.fromCharCode(...new Uint8Array(reader.result)));
      await api("/api/v1/mdm/granjas/import", { method: "POST", body: JSON.stringify({ xlsx_base64: b64 }) });
      loadMdm();
    };
    reader.readAsArrayBuffer(file);
  } else {
    reader.onload = async () => {
      await api("/api/v1/mdm/granjas/import", { method: "POST", body: JSON.stringify({ csv_text: reader.result }) });
      loadMdm();
    };
    reader.readAsText(file);
  }
}

async function createUser(e) {
  e.preventDefault();
  const msg = document.getElementById("admin-msg");
  try {
    await api("/api/v1/users", { method: "POST", body: JSON.stringify({ username: document.getElementById("new-usr").value, password: document.getElementById("new-pwd").value, role: document.getElementById("new-role").value }) });
    msg.textContent = "Usuário criado.";
    loadAdmin();
  } catch (err) { msg.textContent = err.message; }
}

async function saveAdminSettings(e) {
  e.preventDefault();
  const val = parseFloat(document.getElementById("cfg-min-km").value);
  const unit = (document.getElementById("cfg-queue-unit").value || "").trim() || "EXPEDICAO FABRICA 2";
  await api("/api/v1/admin/settings", { method: "PATCH", body: JSON.stringify({ min_trip_km: val, default_queue_unit: unit }) });
  queueData.default_queue_unit = unit;
  queueFilter = unit;
  renderQueueSections();
  document.getElementById("cfg-msg").textContent = `Regras salvas: mín ${val} km • Fila padrão: ${unit}.`;
}

const updateTruck = (id, perfil_frota, base_cerca_id) => api(`/api/v1/ativos/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ perfil_frota, base_cerca_id }) });
const refreshAll = () => { loadFleet(); loadMapGeofences(); loadDashboards(); loadKpis(); loadMdm(); loadVouchers(); loadAdmin(); };

boot();
setInterval(() => { if (CURRENT_USER) loadFleet(); }, 300000);
</script>
</body>
</html>"""
