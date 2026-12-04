"""Páginas HTML/PWA nativas e leves (Ponytail: zero framework frontend/build)."""

from __future__ import annotations

import json


def render_manifest(base_path: str) -> dict[str, object]:
    prefix = base_path.rstrip("/")
    start_url = f"{prefix}/" if prefix else "/"
    return {
        "name": "Agrocenter Rastreio · C.Vale",
        "short_name": "Rastreio",
        "start_url": start_url,
        "display": "standalone",
        "background_color": "#f6f8f6",
        "theme_color": "#1d7a46",
        "icons": [],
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
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="theme-color" content="#1d7a46" />
  <link rel="manifest" href="{prefix}/manifest.json" />
  <title>Rastreio de Entrega · Agrocenter C.Vale</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #f6f8f6; color: #1b2a1f; }}
    header {{ background: #1d7a46; color: #fff; padding: 0.9rem 1rem; display: flex; justify-content: space-between; align-items: center; }}
    header h1 {{ margin: 0; font-size: 1.05rem; }}
    .badge {{ background: rgba(255,255,255,0.2); padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.8rem; font-weight: 700; text-transform: uppercase; }}
    #map {{ width: 100%; height: 55vh; min-height: 280px; background: #e5ebe6; }}
    .panel {{ max-width: 720px; margin: 1rem auto; padding: 0 1rem; }}
    .card {{ background: #fff; border: 1px solid #dce5de; border-radius: 12px; padding: 1rem; }}
    .row {{ display: flex; justify-content: space-between; gap: 0.75rem; padding: 0.35rem 0; border-bottom: 1px solid #eef2ef; font-size: 0.95rem; }}
    .row:last-child {{ border-bottom: none; }}
    .muted {{ color: #5a6b5e; }}
    .expired {{ background: #fef3c7; color: #78350f; padding: 1rem; border-radius: 12px; font-weight: 600; text-align: center; }}
  </style>
</head>
<body>
  <header>
    <h1>Agrocenter · Rastreio</h1>
    <span id="status-badge" class="badge">Carregando...</span>
  </header>
  <div id="map"></div>
  <main class="panel">
    <div id="expired-box" class="expired" style="display:none;">
      Este voucher de rastreio expirou ou já foi encerrado.
    </div>
    <div id="info-card" class="card">
      <div class="row"><span class="muted">Origem</span><strong id="origem">-</strong></div>
      <div class="row"><span class="muted">Destino</span><strong id="destino">-</strong></div>
      <div class="row"><span class="muted">Data</span><strong id="data-exec">-</strong></div>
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
    let marker = null;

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
        document.getElementById('origem').textContent = d.origem || '-';
        document.getElementById('destino').textContent = d.destino || '-';
        document.getElementById('data-exec').textContent = d.data_execucao || '-';
        if (d.ultima_posicao) {{
          const {{ lat, lng, velocidade, recebida_em }} = d.ultima_posicao;
          document.getElementById('velocidade').textContent = Math.round(velocidade || 0) + ' km/h';
          document.getElementById('atualizado').textContent = recebida_em ? new Date(recebida_em).toLocaleTimeString('pt-BR') : '-';
          if (!marker) {{
            marker = L.marker([lat, lng]).addTo(map);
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


def render_portal_html(base_path: str) -> str:
    prefix = base_path.rstrip("/")
    prefix_json = json.dumps(prefix)
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="manifest" href="{prefix}/manifest.json" />
  <title>Telemetria &amp; Vouchers · Agrocenter C.Vale</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #f6f8f6; color: #1b2a1f; }}
    header {{ background: #1d7a46; color: #fff; padding: 0.9rem 1.25rem; display: flex; justify-content: space-between; align-items: center; }}
    header h1 {{ margin: 0; font-size: 1.1rem; }}
    main {{ max-width: 960px; margin: 1.5rem auto; padding: 0 1rem; display: grid; gap: 1rem; }}
    .card {{ background: #fff; border: 1px solid #dce5de; border-radius: 12px; padding: 1.25rem; }}
    h2 {{ margin: 0 0 0.9rem; font-size: 1.1rem; }}
    label {{ display: block; font-size: 0.85rem; font-weight: 600; margin: 0.6rem 0 0.25rem; }}
    input, select {{ width: 100%; padding: 0.55rem 0.7rem; border: 1px solid #cbd5cd; border-radius: 8px; font-size: 0.95rem; }}
    button {{ background: #1d7a46; color: #fff; border: none; border-radius: 8px; padding: 0.6rem 1rem; font-weight: 600; cursor: pointer; margin-top: 0.8rem; }}
    button.secondary {{ background: #475569; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.75rem; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{ text-align: left; padding: 0.5rem; border-bottom: 1px solid #eef2ef; }}
    .msg {{ margin-top: 0.6rem; font-size: 0.9rem; font-weight: 600; }}
    .role-pill {{ background: rgba(255,255,255,0.2); padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.8rem; }}
  </style>
</head>
<body>
  <header>
    <h1>Agrocenter · Telemetria &amp; Vouchers</h1>
    <div id="user-bar" style="display:none; gap:0.6rem; align-items:center;">
      <span id="user-info" class="role-pill"></span>
      <button class="secondary" style="margin:0; padding:0.35rem 0.7rem;" onclick="logout()">Sair</button>
    </div>
  </header>

  <main>
    <!-- Login -->
    <section id="login-card" class="card" style="max-width:420px; margin:2rem auto; width:100%;">
      <h2>Acesso Restrito</h2>
      <form onsubmit="doLogin(event)">
        <label for="usr">Usuário</label>
        <input id="usr" autocomplete="username" required />
        <label for="pwd">Senha</label>
        <input id="pwd" type="password" autocomplete="current-password" required />
        <button type="submit">Entrar</button>
        <div id="login-msg" class="msg"></div>
      </form>
    </section>

    <!-- Painel autenticado -->
    <div id="app" style="display:none; gap:1rem;">
      <!-- Supervisor / Admin: Emitir Voucher -->
      <section id="supervisor-card" class="card" style="display:none;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
          <h2 style="margin:0;">Emitir Voucher de Rastreio</h2>
          <button class="secondary" style="margin:0;" onclick="syncCatalogs()">Sincronizar Frota/Cercas</button>
        </div>
        <form onsubmit="createVoucher(event)">
          <div class="grid-2">
            <div>
              <label for="ativo">Caminhão</label>
              <select id="ativo" required></select>
            </div>
            <div>
              <label for="origem">Origem (Fábrica)</label>
              <select id="origem" required></select>
            </div>
            <div>
              <label for="destino">Destino (Granja)</label>
              <select id="destino" required></select>
            </div>
            <div>
              <label for="data-exec">Data de Execução</label>
              <input id="data-exec" type="date" required />
            </div>
          </div>
          <button type="submit">Gerar Voucher</button>
          <div id="voucher-msg" class="msg"></div>
        </form>
      </section>

      <!-- User / Supervisor / Admin: Lista de Vouchers -->
      <section class="card">
        <h2>Entregas &amp; Vouchers Recentes</h2>
        <table>
          <thead><tr><th>Placa</th><th>Origem &rarr; Destino</th><th>Data</th><th>Status</th><th>Link Produtor</th></tr></thead>
          <tbody id="vouchers-body"></tbody>
        </table>
      </section>

      <!-- Admin: Gestão de Usuários -->
      <section id="admin-card" class="card" style="display:none;">
        <h2>Administração de Usuários (RBAC)</h2>
        <form onsubmit="createUser(event)" class="grid-2">
          <div><label for="new-usr">Novo Usuário</label><input id="new-usr" required /></div>
          <div><label for="new-pwd">Senha (min 6)</label><input id="new-pwd" type="password" minlength="6" required /></div>
          <div>
            <label for="new-role">Nível</label>
            <select id="new-role">
              <option value="user">user (consulta)</option>
              <option value="supervisor">supervisor (expedição)</option>
              <option value="admin">admin (total)</option>
            </select>
          </div>
          <div style="display:flex; align-items:end;"><button type="submit" style="width:100%;">Criar Usuário</button></div>
        </form>
        <div id="admin-msg" class="msg"></div>
        <table style="margin-top:0.8rem;">
          <thead><tr><th>Usuário</th><th>Nível</th><th>Ativo</th></tr></thead>
          <tbody id="users-body"></tbody>
        </table>
      </section>
    </div>
  </main>

  <script>
    const BASE = {prefix_json};
    let CURRENT_USER = null;

    async function api(path, opts = {{}}) {{
      const resp = await fetch(BASE + path, {{
        credentials: 'same-origin',
        headers: {{ 'Content-Type': 'application/json', ...(opts.headers || {{}}) }},
        ...opts,
      }});
      const data = await resp.json().catch(() => ({{}}));
      if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
      return data;
    }}

    async function boot() {{
      try {{
        CURRENT_USER = await api('/api/v1/auth/me');
        showApp();
      }} catch (_) {{
        document.getElementById('login-card').style.display = 'block';
        document.getElementById('app').style.display = 'none';
        document.getElementById('user-bar').style.display = 'none';
      }}
    }}

    async function doLogin(e) {{
      e.preventDefault();
      const msg = document.getElementById('login-msg');
      msg.textContent = '';
      try {{
        CURRENT_USER = await api('/api/v1/auth/login', {{
          method: 'POST',
          body: JSON.stringify({{
            username: document.getElementById('usr').value,
            password: document.getElementById('pwd').value,
          }}),
        }});
        showApp();
      }} catch (err) {{
        msg.textContent = err.message;
      }}
    }}

    async function logout() {{
      await api('/api/v1/auth/logout', {{ method: 'POST' }});
      location.reload();
    }}

    async function showApp() {{
      document.getElementById('login-card').style.display = 'none';
      document.getElementById('app').style.display = 'grid';
      document.getElementById('user-bar').style.display = 'flex';
      document.getElementById('user-info').textContent = CURRENT_USER.username + ' (' + CURRENT_USER.role + ')';
      document.getElementById('data-exec').value = new Date().toISOString().slice(0, 10);

      const isSup = CURRENT_USER.role === 'supervisor' || CURRENT_USER.role === 'admin';
      const isAdm = CURRENT_USER.role === 'admin';
      document.getElementById('supervisor-card').style.display = isSup ? 'block' : 'none';
      document.getElementById('admin-card').style.display = isAdm ? 'block' : 'none';

      await loadVouchers();
      if (isSup) await loadCatalogs();
      if (isAdm) await loadUsers();
    }}

    async function loadVouchers() {{
      const list = await api('/api/v1/vouchers');
      const tbody = document.getElementById('vouchers-body');
      tbody.innerHTML = list.map(v => `
        <tr>
          <td>${{v.ativo_placa || '-'}}</td>
          <td>${{v.origem_nome}} &rarr; ${{v.destino_nome}}</td>
          <td>${{v.data_execucao}}</td>
          <td>${{v.status}}</td>
          <td><a href="${{BASE}}/r/${{v.voucher_token}}" target="_blank">Abrir PWA</a></td>
        </tr>
      `).join('');
    }}

    async function loadCatalogs() {{
      const data = await api('/api/v1/catalogs');
      document.getElementById('ativo').innerHTML = data.ativos.map(a =>
        `<option value="${{a.wikidados_id}}">${{a.placa}} - ${{a.descricao}}</option>`
      ).join('');
      const fabricas = data.cercas.filter(c => (c.categoria || '').includes('FABRICA'));
      const granjas = data.cercas.filter(c => (c.categoria || '').includes('AVICULTURA'));
      document.getElementById('origem').innerHTML = (fabricas.length ? fabricas : data.cercas).map(c =>
        `<option value="${{c.wikidados_id}}">${{c.nome}}</option>`
      ).join('');
      document.getElementById('destino').innerHTML = (granjas.length ? granjas : data.cercas).map(c =>
        `<option value="${{c.wikidados_id}}">${{c.nome}}</option>`
      ).join('');
    }}

    async function syncCatalogs() {{
      const msg = document.getElementById('voucher-msg');
      msg.textContent = 'Sincronizando...';
      try {{
        const res = await api('/api/v1/sync', {{ method: 'POST' }});
        msg.textContent = `Sincronizado: ${{res.ativos_sincronizados}} ativos, ${{res.cercas_sincronizadas}} cercas.`;
        await loadCatalogs();
      }} catch (err) {{
        msg.textContent = err.message;
      }}
    }}

    async function createVoucher(e) {{
      e.preventDefault();
      const msg = document.getElementById('voucher-msg');
      msg.textContent = 'Gerando voucher...';
      try {{
        const res = await api('/api/v1/vouchers', {{
          method: 'POST',
          body: JSON.stringify({{
            ativo_wikidados_id: document.getElementById('ativo').value,
            cerca_origem_id: document.getElementById('origem').value,
            cerca_destino_id: document.getElementById('destino').value,
            data_execucao: document.getElementById('data-exec').value,
          }}),
        }});
        msg.innerHTML = `Voucher criado! Link Pub/Sub: <a href="${{res.tracking_url}}" target="_blank">${{res.tracking_url}}</a>`;
        await loadVouchers();
      }} catch (err) {{
        msg.textContent = err.message;
      }}
    }}

    async function loadUsers() {{
      const users = await api('/api/v1/users');
      document.getElementById('users-body').innerHTML = users.map(u => `
        <tr><td>${{u.username}}</td><td>${{u.role}}</td><td>${{u.ativo ? 'Sim' : 'Não'}}</td></tr>
      `).join('');
    }}

    async function createUser(e) {{
      e.preventDefault();
      const msg = document.getElementById('admin-msg');
      try {{
        await api('/api/v1/users', {{
          method: 'POST',
          body: JSON.stringify({{
            username: document.getElementById('new-usr').value,
            password: document.getElementById('new-pwd').value,
            role: document.getElementById('new-role').value,
          }}),
        }});
        msg.textContent = 'Usuário criado.';
        await loadUsers();
      }} catch (err) {{
        msg.textContent = err.message;
      }}
    }}

    boot();
  </script>
</body>
</html>"""
