/**
 * Server-Ressourcen page — Tauri 2 frontend JS.
 *
 * Uses window.__TAURI__.core.invoke() (injected by Tauri) with a browser
 * fallback for development outside Tauri.
 */

const invoke = window.__TAURI__?.core?.invoke ?? (() => Promise.reject('Tauri not available'));

async function pickDirectory() {
  const pluginOpen = window.__TAURI_PLUGIN_DIALOG__?.open;
  if (typeof pluginOpen === 'function') {
    return pluginOpen({ directory: true, multiple: false });
  }
  if (typeof window.__TAURI__?.dialog?.open === 'function') {
    return window.__TAURI__.dialog.open({ directory: true, multiple: false });
  }
  throw new Error('Dialog-Plugin nicht verfügbar');
}

// ─── State ────────────────────────────────────────────────────────────────────

const state = {
  serverPath: '',
  recipeSources: [],
  versionInfos: [],
  scanning: false,
  checking: false,
};

// ─── DOM helpers ──────────────────────────────────────────────────────────────

function $(id) { return document.getElementById(id); }

function log(msg, cls) {
  const el = $('sr-log');
  if (!el) return;
  const line = document.createElement('div');
  line.textContent = msg;
  if (cls) line.className = cls;
  el.appendChild(line);
  el.scrollTop = el.scrollHeight;
}

function setStatus(msg) {
  const el = $('sr-status');
  if (el) el.textContent = msg;
}

// ─── Render ───────────────────────────────────────────────────────────────────

function statusBadge(status) {
  const map = {
    current: { label: 'Aktuell', cls: 'badge-ok' },
    update_available: { label: 'Update verfügbar', cls: 'badge-warn' },
    not_installed: { label: 'Nicht installiert', cls: 'badge-info' },
    untracked: { label: 'Unbekannt', cls: 'badge-muted' },
    unknown: { label: '?', cls: 'badge-muted' },
  };
  const s = map[status] ?? map['unknown'];
  return `<span class="badge ${s.cls}">${s.label}</span>`;
}

function renderVersionTable(infos) {
  const tbody = $('sr-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';
  for (const info of infos) {
    const tr = document.createElement('tr');
    const installed = info.installed_version ?? '–';
    const latest = info.latest_version ?? '–';
    const note = info.note ? `<div class="row-note">${info.note}</div>` : '';
    tr.innerHTML = `
      <td class="mono">${info.name}</td>
      <td class="mono small">${installed}</td>
      <td class="mono small">${latest}</td>
      <td>${statusBadge(info.status)}</td>
      <td>
        ${info.status === 'update_available'
          ? `<button class="btn-update" data-name="${info.name}">Aktualisieren…</button>`
          : ''}
        ${note}
      </td>
    `;
    tbody.appendChild(tr);
  }
}

// ─── Actions ──────────────────────────────────────────────────────────────────

async function pickServerFolder() {
  try {
    const selected = await pickDirectory();
    if (selected) {
      state.serverPath = selected;
      $('sr-server-path').value = selected;
      log(`Server-Ordner: ${selected}`);
    }
  } catch (e) {
    log(`Ordner-Auswahl nicht verfügbar (Entwicklungsmodus): ${e}`, 'log-warn');
  }
}

async function scanResources() {
  const path = $('sr-server-path').value.trim();
  if (!path) { log('Bitte Server-Ordner angeben.', 'log-warn'); return; }
  state.serverPath = path;
  state.scanning = true;
  setStatus('Scanne Ressourcen…');
  try {
    const result = await invoke('scan_server_folder', { server_path: path });
    state.lastScan = result;
    log(`Scan abgeschlossen: ${result.resources.length} Ressource(n) gefunden.${result.lockfile_present ? ' (olfw-lock.json vorhanden)' : ''}`);
    setStatus(`${result.resources.length} Ressourcen gefunden`);
    renderInstalled(result.resources);
  } catch (e) {
    log(`Scan-Fehler: ${e}`, 'log-err');
    setStatus('Fehler beim Scannen');
  } finally {
    state.scanning = false;
  }
}

function renderInstalled(resources) {
  const div = $('sr-installed-list');
  if (!div) return;
  if (!resources.length) {
    div.textContent = 'Keine Ressourcen gefunden.';
    return;
  }
  div.innerHTML = `<div class="installed-count">${resources.length} Ressource(n)</div>` +
    resources.map(r => {
      const ver = r.manifest?.version ?? r.lockfile_entry?.commit_sha?.slice(0, 7) ?? '–';
      return `<div class="res-chip" title="${r.path}">
        <span class="res-name mono">${r.name}</span>
        <span class="res-ver">${ver}</span>
      </div>`;
    }).join('');
}

async function loadRecipe() {
  const recipeUrl = $('sr-recipe-url').value.trim();
  const recipeFile = $('sr-recipe-file').value.trim();

  let source;
  if (recipeUrl) {
    source = { type: 'url', url: recipeUrl };
  } else if (recipeFile) {
    source = { type: 'file', path: recipeFile };
  } else {
    log('Bitte Recipe-URL oder -Datei angeben.', 'log-warn');
    return;
  }

  setStatus('Lade Recipe…');
  try {
    const result = await invoke('parse_recipe', { source });
    state.lastRecipe = result;
    log(`Recipe geladen: "${result.recipe_name}" – ${result.resources.length} Ressource(n).`);
    if (result.warnings.length) {
      result.warnings.forEach(w => log(`  Warnung: ${w}`, 'log-warn'));
    }
    setStatus(`Recipe: ${result.recipe_name}`);
  } catch (e) {
    log(`Recipe-Fehler: ${e}`, 'log-err');
    setStatus('Fehler beim Laden');
  }
}

async function checkUpdates() {
  if (!state.lastScan || !state.lastRecipe) {
    log('Bitte zuerst Server scannen und Recipe laden.', 'log-warn');
    return;
  }
  state.checking = true;
  setStatus('Prüfe Versionen (GitHub API)…');
  try {
    const infos = await invoke('check_updates', {
      input: {
        recipe_resources: state.lastRecipe.resources,
        installed_resources: state.lastScan.resources,
      },
    });
    state.versionInfos = infos;
    const updates = infos.filter(i => i.status === 'update_available').length;
    log(`Versionscheck: ${updates} Update(s) verfügbar.`);
    setStatus(`${updates} Update(s) verfügbar`);
    renderVersionTable(infos);
    $('sr-results').hidden = false;
  } catch (e) {
    log(`Versionscheck-Fehler: ${e}`, 'log-err');
    setStatus('Fehler beim Versionscheck');
  } finally {
    state.checking = false;
  }
}

async function openUpdateModal(resourceName) {
  const info = state.versionInfos.find(i => i.name === resourceName);
  const installed = state.lastScan?.resources?.find(r => r.name === resourceName);
  const recipeRes = state.lastRecipe?.resources?.find(r => r.name === resourceName);
  if (!info || !recipeRes) { log('Ressource nicht gefunden.', 'log-warn'); return; }

  const serverPath = $('sr-server-path').value.trim();

  setStatus('Erstelle Update-Plan…');
  try {
    const plan = await invoke('plan_update', {
      input: {
        resource: recipeRes,
        installed: installed ?? { name: resourceName, path: serverPath + '/resources/' + resourceName, manifest: {}, lockfile_entry: null },
        server_path: serverPath,
        extra_keep: [],
        dry_run: true,
      },
    });

    // Show modal.
    const modal = $('sr-modal');
    $('sr-modal-title').textContent = `Update: ${resourceName}`;
    $('sr-modal-from').textContent = plan.from_version ?? '(unbekannt)';
    $('sr-modal-to').textContent = plan.to_version;
    $('sr-modal-steps').innerHTML = plan.steps.map(s => `<li>${s}</li>`).join('');
    $('sr-modal-keep').textContent = plan.keep_files.join(', ') || '–';
    modal.hidden = false;

    $('sr-modal-execute').onclick = async () => {
      modal.hidden = true;
      await runUpdate(plan, recipeRes, serverPath);
    };
  } catch (e) {
    log(`Plan-Fehler: ${e}`, 'log-err');
    setStatus('Fehler beim Planen');
  }
}

async function runUpdate(plan, recipeResource, serverPath) {
  setStatus('Führe Update durch…');
  log(`Update "${plan.resource_name}": ${plan.from_version ?? '?'} → ${plan.to_version}`);
  const dryRunPlan = { ...plan, dry_run: false };
  try {
    const result = await invoke('execute_update', {
      input: { plan: dryRunPlan, server_path: serverPath, recipe_resource: recipeResource },
    });
    log(result.message, result.success ? 'log-ok' : 'log-err');
    setStatus(result.success ? 'Update erfolgreich' : 'Update fehlgeschlagen');
    if (result.success) await checkUpdates();
  } catch (e) {
    log(`Update-Fehler: ${e}`, 'log-err');
    setStatus('Fehler beim Update');
  }
}

// ─── Bootstrap ────────────────────────────────────────────────────────────────

function init() {
  const root = $('sr-root');
  if (!root) return;

  root.innerHTML = `
<div class="sr-page">
  <div class="sr-card">
    <h2>Server-Ressourcen</h2>
    <p class="hint">
      Scanne einen lokalen FiveM-Server-Ordner, lade ein txAdmin-Recipe und vergleiche
      installierte Ressourcen mit den neuesten Versionen auf GitHub.
    </p>
    <div class="sr-row">
      <input id="sr-server-path" placeholder="Server-Ordner (z.B. /srv/fivem/txData/Qbox.base)" style="flex:1" />
      <button id="sr-pick-folder" class="btn-secondary">Ordner…</button>
      <button id="sr-scan-btn">Scannen</button>
    </div>
    <div id="sr-installed-list" class="installed-list"></div>
  </div>

  <div class="sr-card">
    <h3>txAdmin-Recipe</h3>
    <div class="sr-row">
      <input id="sr-recipe-url"
        placeholder="Recipe-URL (z.B. https://raw.githubusercontent.com/openlewa/txadmin-recipe/main/nd-main.yaml)"
        style="flex:1" />
    </div>
    <div class="sr-row" style="margin-top:8px">
      <input id="sr-recipe-file" placeholder="… oder lokaler Pfad zur Recipe-YAML" style="flex:1" />
      <button id="sr-recipe-load-btn">Recipe laden</button>
    </div>
  </div>

  <div class="sr-card">
    <div class="sr-row" style="margin-bottom:8px">
      <button id="sr-check-btn">Versionen prüfen (GitHub API)</button>
      <span id="sr-status" class="hint" style="margin-left:12px"></span>
    </div>

    <div id="sr-results" hidden>
      <table class="sr-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Installiert</th>
            <th>Verfügbar</th>
            <th>Status</th>
            <th>Aktion</th>
          </tr>
        </thead>
        <tbody id="sr-tbody"></tbody>
      </table>
    </div>
  </div>

  <div class="sr-card">
    <h3>LOG</h3>
    <div id="sr-log" class="sr-log"></div>
  </div>
</div>

<!-- Update modal -->
<div id="sr-modal" class="modal-overlay" hidden>
  <div class="modal-box">
    <h3 id="sr-modal-title">Update</h3>
    <p><strong>Von:</strong> <span id="sr-modal-from"></span></p>
    <p><strong>Auf:</strong> <span id="sr-modal-to"></span></p>
    <p><strong>Erhaltene Dateien:</strong> <span id="sr-modal-keep"></span></p>
    <h4>Schritte</h4>
    <ol id="sr-modal-steps"></ol>
    <div class="modal-btns">
      <button id="sr-modal-execute">Update durchführen</button>
      <button id="sr-modal-cancel" class="btn-secondary">Abbrechen</button>
    </div>
  </div>
</div>

<style>
  .sr-page { max-width: 1280px; margin: 0 auto; padding: 16px; }
  .sr-card { background: #171c25; border: 1px solid #2b3445; border-radius: 10px; padding: 16px; margin-bottom: 14px; }
  .sr-card h2 { margin: 0 0 8px; }
  .sr-card h3 { margin: 0 0 8px; font-size: 15px; }
  .hint { color: #98a9c7; font-size: 12px; line-height: 1.5; }
  .sr-row { display: flex; gap: 8px; align-items: center; }
  input { background: #0d1320; border: 1px solid #34435d; color: #e9edf5; border-radius: 8px; padding: 9px 10px; font-size: 13px; }
  button { cursor: pointer; border: none; background: #1b4cff; color: #fff; font-weight: 700; border-radius: 8px; padding: 9px 14px; font-size: 13px; }
  button.btn-secondary { background: #2a3548; }
  button:hover { filter: brightness(1.1); }
  .installed-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  .res-chip { background: #0d1320; border: 1px solid #334059; border-radius: 6px; padding: 4px 8px; display: flex; gap: 6px; align-items: center; font-size: 12px; }
  .res-name { font-family: ui-monospace, monospace; }
  .res-ver { color: #7a91b9; }
  .installed-count { width: 100%; font-size: 12px; color: #98a9c7; margin-bottom: 4px; }
  .mono { font-family: ui-monospace, monospace; font-size: 12px; }
  .small { font-size: 11px; }
  .sr-table { width: 100%; border-collapse: collapse; font-size: 13px; }
  .sr-table th { text-align: left; padding: 6px 10px; border-bottom: 1px solid #2b3445; color: #98a9c7; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; }
  .sr-table td { padding: 6px 10px; border-bottom: 1px solid #1e2636; vertical-align: top; }
  .badge { display: inline-block; border-radius: 4px; padding: 2px 7px; font-size: 11px; font-weight: 700; }
  .badge-ok { background: #1a3d2b; color: #6ce7a7; }
  .badge-warn { background: #3d2e0a; color: #ffd38d; }
  .badge-info { background: #0d2340; color: #84b9ff; }
  .badge-muted { background: #1e2636; color: #7a91b9; }
  .btn-update { background: #3d2e0a; color: #ffd38d; border: 1px solid #5c4820; border-radius: 6px; padding: 4px 10px; font-size: 12px; cursor: pointer; font-weight: 700; }
  .btn-update:hover { background: #5c4820; }
  .row-note { font-size: 11px; color: #7a91b9; margin-top: 2px; }
  .sr-log { background: #0d1320; border: 1px solid #334059; border-radius: 8px; padding: 10px; min-height: 100px; max-height: 200px; overflow-y: auto; font-family: ui-monospace, monospace; font-size: 12px; line-height: 1.6; }
  .log-ok { color: #6ce7a7; }
  .log-warn { color: #ffd38d; }
  .log-err { color: #ff8f8f; }
  .modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.7); display: flex; align-items: center; justify-content: center; z-index: 100; }
  .modal-box { background: #171c25; border: 1px solid #2b3445; border-radius: 12px; padding: 24px; max-width: 600px; width: 90%; }
  .modal-box h3 { margin: 0 0 12px; }
  .modal-box h4 { margin: 12px 0 6px; }
  .modal-box ol { padding-left: 20px; font-size: 13px; line-height: 1.8; }
  .modal-btns { display: flex; gap: 10px; margin-top: 16px; }
</style>
`;

  // Event wiring.
  $('sr-pick-folder')?.addEventListener('click', pickServerFolder);
  $('sr-scan-btn')?.addEventListener('click', scanResources);
  $('sr-recipe-load-btn')?.addEventListener('click', loadRecipe);
  $('sr-check-btn')?.addEventListener('click', checkUpdates);
  $('sr-modal-cancel')?.addEventListener('click', () => { $('sr-modal').hidden = true; });

  // Delegated click for update buttons.
  $('sr-tbody')?.addEventListener('click', e => {
    const btn = e.target.closest('.btn-update');
    if (btn) openUpdateModal(btn.dataset.name);
  });

  // Pre-fill well-known recipe URLs.
  $('sr-recipe-url').value =
    'https://raw.githubusercontent.com/openlewa/txadmin-recipe/main/nd-main.yaml';
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
