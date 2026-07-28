#!/usr/bin/env python3
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8791

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_DEFAULT = REPO_ROOT / "txData" / "Qbox.base"
RESOURCES_DEFAULT = BASE_DEFAULT / "resources"

LUA_EXTENSIONS = {".lua"}
MANIFEST_NAMES = {"fxmanifest.lua", "__resource.lua"}


def discover_base_candidates():
    roots = [Path("/workspace"), Path.home()]
    out = []
    seen = set()
    for root in roots:
        if not root.exists():
            continue
        for current, dirs, files in os.walk(root):
            current_path = Path(current)
            depth = len(current_path.parts) - len(root.parts)
            if depth > 6:
                dirs[:] = []
                continue
            if "server.cfg" in files and "resources" in dirs:
                key = str(current_path)
                if key not in seen:
                    seen.add(key)
                    out.append(key)
    return sorted(out)


def _safe_rel_path(path: Path, root: Path):
    try:
        return path.relative_to(root).as_posix()
    except Exception:
        return path.as_posix()


def parse_manifest_dependencies(manifest_path: Path):
    deps = set()
    if not manifest_path.exists():
        return deps
    try:
        text = manifest_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return deps

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("dependency "):
            # dependency 'name'
            quote = "'" if "'" in line else '"'
            parts = line.split(quote)
            if len(parts) >= 3 and parts[1].strip():
                deps.add(parts[1].strip())
        elif line.startswith("dependencies "):
            # dependencies { 'a', 'b' }
            block = line
            if "{" in line and "}" not in line:
                j = i + 1
                while j < len(lines):
                    block += "\n" + lines[j]
                    if "}" in lines[j]:
                        break
                    j += 1
                i = j
            for quote in ("'", '"'):
                parts = block.split(quote)
                for k in range(1, len(parts), 2):
                    item = parts[k].strip()
                    if item and item not in {"{", "}"}:
                        deps.add(item)
        i += 1
    return deps


def scan_mods(base_path: Path):
    resources_root = base_path / "resources"
    if not resources_root.exists():
        return {"mods": [], "warnings": [f"resources path not found: {resources_root}"]}

    mods = []
    for category in sorted(resources_root.iterdir(), key=lambda p: p.name.lower()):
        if not category.is_dir():
            continue
        if not category.name.startswith("[") or not category.name.endswith("]"):
            continue
        for mod_dir in sorted(category.iterdir(), key=lambda p: p.name.lower()):
            if not mod_dir.is_dir():
                continue
            rel_mod_path = _safe_rel_path(mod_dir, base_path)

            manifest_path = None
            for manifest_name in MANIFEST_NAMES:
                candidate = mod_dir / manifest_name
                if candidate.exists():
                    manifest_path = candidate
                    break

            lua_files = []
            try:
                for file_path in mod_dir.rglob("*"):
                    if file_path.is_file() and file_path.suffix.lower() in LUA_EXTENSIONS:
                        lua_files.append(_safe_rel_path(file_path, base_path))
            except Exception:
                pass

            if not lua_files and not manifest_path:
                continue

            dependencies = sorted(parse_manifest_dependencies(manifest_path) if manifest_path else set())

            mods.append({
                "id": mod_dir.name,
                "category": category.name,
                "path": rel_mod_path,
                "manifest": _safe_rel_path(manifest_path, base_path) if manifest_path else None,
                "luaFiles": sorted(lua_files),
                "dependencies": dependencies,
            })

    return {"mods": mods, "warnings": []}


def generate_modsldr(base_path: Path, selected_mod_paths, group_name: str | None = None):
    resources_root = base_path / "resources"
    by_name = {}
    by_path = {}

    scan = scan_mods(base_path)
    for mod in scan["mods"]:
        by_name[mod["id"]] = mod
        by_path[mod["path"]] = mod

    selected = []
    for rel_path in selected_mod_paths:
        if rel_path in by_path:
            selected.append(by_path[rel_path])

    selected_names = {m["id"] for m in selected}
    merged_dependencies = set()
    missing_dependencies = set()

    for mod in selected:
        for dep in mod["dependencies"]:
            merged_dependencies.add(dep)
            if dep not in selected_names and dep not in by_name:
                missing_dependencies.add(dep)

    # if dep exists as local mod, include automatically
    auto_included = []
    for dep in sorted(merged_dependencies):
        if dep in by_name and dep not in selected_names:
            selected.append(by_name[dep])
            selected_names.add(dep)
            auto_included.append(dep)

    if not group_name:
        # Prefer category of first selected mod.
        group_name = selected[0]["category"] if selected else "[pack]"

    pack_id = group_name.strip("[]")
    sections_lines = []
    for i, mod in enumerate(sorted(selected, key=lambda m: (m["category"].lower(), m["id"].lower()))):
        requires = [d for d in mod["dependencies"] if d not in selected_names]
        comma = "," if i < len(selected) - 1 else ""
        notes = ""
        missing_for_mod = [d for d in mod["dependencies"] if d in missing_dependencies]
        if missing_for_mod:
            notes = f'      notes: "Missing deps: {", ".join(missing_for_mod)}",\n'
        requires_literal = ", ".join(f'"{d}"' for d in requires)
        sections_lines.append(
            "    {\n"
            f'      id: "{mod["id"]}",\n'
            f'      label: "{mod["id"]}",\n'
            "      enabled: true,\n"
            f'      resources: ["{mod["id"]}"],\n'
            "      dependsOn: [],\n"
            f"      requires: [{requires_literal}],\n"
            f"{notes}"
            f"    }}{comma}"
        )

    external_list = ", ".join(f'"{d}"' for d in sorted(missing_dependencies))
    content = (
        "{\n"
        "  // modsldr.JSON5 — Pack-Manifest (NICHT von FiveM ausgeführt)\n"
        "  // generated by mod_loader_WebApp\n"
        "  // Runtime-Start: ensure <ensureGroup> in server.cfg\n"
        '  format: "modsldr.JSON5",\n'
        "  version: 1,\n"
        "\n"
        "  pack: {\n"
        f'    id: "{pack_id}",\n'
        f'    label: "{group_name}",\n'
        f'    path: "resources/{group_name}",\n'
        f'    ensureGroup: "{group_name}",\n'
        "  },\n"
        "\n"
        f"  externalRequires: [{external_list}],\n"
        "\n"
        "  sections: [\n"
        + "\n".join(sections_lines)
        + "\n"
        "  ],\n"
        "\n"
        "  recommendedEnsureOrder: [\n"
        f'    "ensure {group_name}",\n'
        "  ],\n"
        "}\n"
    )

    out_dir = resources_root / group_name
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "modsldr.JSON5"
    out_path.write_text(content, encoding="utf-8")

    return {
        "outputPath": str(out_path),
        "relativeOutputPath": f"resources/{group_name}/modsldr.JSON5",
        "selectedCount": len(selected),
        "autoIncludedDependencies": auto_included,
        "mergedDependencies": sorted(merged_dependencies),
        "missingDependencies": sorted(missing_dependencies),
        "content": content,
    }


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload, code=200):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/base-candidates":
            self._json({"candidates": discover_base_candidates(), "defaultBase": str(BASE_DEFAULT)})
            return
        self._json({"error": "Not found"}, code=404)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length or 0)
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            self._json({"ok": False, "error": "invalid json body"}, code=400)
            return

        if self.path == "/api/scan-mods":
            base = Path(payload.get("basePath") or str(BASE_DEFAULT))
            result = scan_mods(base)
            self._json({"ok": True, **result})
            return

        if self.path == "/api/generate-modsldr":
            base = Path(payload.get("basePath") or str(BASE_DEFAULT))
            selected = payload.get("selectedModPaths") or []
            group_name = payload.get("groupName")
            if not isinstance(selected, list):
                self._json({"ok": False, "error": "selectedModPaths must be list"}, code=400)
                return
            try:
                result = generate_modsldr(base, [str(x) for x in selected], group_name=group_name)
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)}, code=500)
                return
            self._json({"ok": True, **result})
            return

        self._json({"error": "Not found"}, code=404)


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"mod_loader_WebApp API on http://{HOST}:{PORT}")
    print(f"default base: {BASE_DEFAULT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
