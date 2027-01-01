# OLFW Mod-Loader (Desktop)

Tauri-2-Desktop-App für FiveM-Server-Management: txAdmin-Recipes lesen, installierte Ressourcen scannen, Versionen vergleichen und lokal aktualisieren.

Die bestehende WebApp (`mod_loader_WebApp.html`) bleibt unverändert nutzbar und ist in der Desktop-App als Tab eingebettet.

## Struktur

```
desktop/
├── core/           # Pure-Rust-Logik (ohne Tauri) – hier laufen Unit-Tests
├── src-tauri/      # Tauri-2-Shell + dünne Command-Wrapper
├── ui/             # Frontend (Server-Ressourcen + eingebettete WebApp)
└── README.md
```

## Design: Versionserkennung

`fxmanifest.lua` enthält oft **keine** zuverlässige `version`. Deshalb:

1. **Primär: `olfw-lock.json`** im Server-Datenordner  
   Pro Ressource: `repo`, `ref`, `commit_sha`, `release_tag`, `install_date`, `dest_path`, `file_hashes`.
2. **Fallback: fxmanifest `version`**, falls vorhanden.
3. **Fallback: Content-Hash** der installierten Dateien vs. GitHub-Tarball (über `file_hashes` im Lockfile).

Beim Versionscheck gegen ein Recipe:

| Quelle | „Aktuell“ |
|--------|-----------|
| `download_github` | Commit-SHA des Recipe-`ref` (GitHub Commits API) |
| `download_file` (Release-ZIP) | Latest Release Tag (GitHub Releases API) |

## Design: Ersetzen / Update (lokal)

1. **Dry-Run-Plan** mit Schritten, Keep-Liste und Config-Diff-Hinweis.
2. **Backup** als timestamped ZIP unter `olfw-backups/`.
3. Download (GitHub Zipball des Commits bzw. Release-Asset).
4. Ersetzen der Ressource, **Preserve** von Config-Dateien (Default-Keep-Liste: `config.lua`, `*.cfg`, `data/`, `settings.json`, … – erweiterbar).
5. Lockfile aktualisieren.
6. Hinweis: auf dem Server `refresh` + `ensure <name>` / `restart <name>` ausführen.

### Remote (nächste Schritte – noch nicht implementiert)

- **SFTP/SSH**: Dateien auf Remote-Server schreiben, dann RCON.
- **txAdmin Web-Panel**: Update/Restart über txAdmin-API/UI.
- **RCON**: `refresh` / `ensure` / `restart` nach lokalem oder remote Replace.

Keine Secrets/Credentials in dieser PR.

## Entwicklung

Voraussetzungen: Rust ≥ 1.85, Node (optional für `@tauri-apps/cli`), Systemdeps für Tauri (WebKitGTK auf Linux).

```bash
# Nur Core-Logik (ohne WebKit / Tauri-UI)
cd desktop
cargo test -p olfw-core

# Desktop-App (braucht Tauri-Systemdeps)
cd desktop
npm install
npm run dev      # oder: cargo tauri dev
npm run build    # Windows NSIS / Linux Deb+AppImage
```

Die reine WebApp im Repo-Root funktioniert weiter ohne Desktop-Build.

## CI

`.github/workflows/desktop.yml` baut:

- **Core-Tests** auf Ubuntu
- **Windows** NSIS-Installer
- **Linux** Deb/AppImage

## Beispiel-Recipes

- https://raw.githubusercontent.com/openlewa/txadmin-recipe/main/nd-main.yaml
- https://raw.githubusercontent.com/openlewa/txadmin-recipe/main/nd-enhanced.yaml
