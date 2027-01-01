use std::path::Path;

use walkdir::WalkDir;

use crate::error::{CoreError, Result};
use crate::lockfile::Lockfile;
use crate::manifest::parse_fxmanifest;
use crate::types::{InstalledResource, ServerScanResult};

/// Scan a FiveM server data folder for resources.
///
/// Looks for directories containing `fxmanifest.lua` or `__resource.lua`
/// up to a few levels deep inside `resources/`.
pub fn scan_server_folder(server_path: &str) -> Result<ServerScanResult> {
    let root = Path::new(server_path);
    if !root.exists() {
        return Err(CoreError::Other(format!("Path not found: {server_path}")));
    }

    let lockfile_opt = Lockfile::load(root)?;
    let lockfile = lockfile_opt.as_ref();

    let resources_dir = root.join("resources");
    let scan_base = if resources_dir.exists() {
        &resources_dir
    } else {
        root
    };

    let mut resources: Vec<InstalledResource> = Vec::new();

    for entry in WalkDir::new(scan_base)
        .max_depth(4)
        .follow_links(false)
        .into_iter()
        .filter_map(|e| e.ok())
    {
        let file_name = entry.file_name().to_string_lossy();
        if file_name != "fxmanifest.lua" && file_name != "__resource.lua" {
            continue;
        }

        let manifest_path = entry.path();
        let resource_dir = match manifest_path.parent() {
            Some(p) => p,
            None => continue,
        };

        let resource_name = resource_dir
            .file_name()
            .map(|n| n.to_string_lossy().to_string())
            .unwrap_or_default();

        let manifest_text = std::fs::read_to_string(manifest_path).unwrap_or_default();
        let manifest = parse_fxmanifest(&manifest_text);

        let lockfile_entry = lockfile
            .and_then(|lf| lf.resources.get(&resource_name))
            .cloned();

        resources.push(InstalledResource {
            name: resource_name,
            path: resource_dir.to_string_lossy().to_string(),
            manifest,
            lockfile_entry,
        });
    }

    resources.sort_by(|a, b| a.name.cmp(&b.name));

    Ok(ServerScanResult {
        server_path: server_path.to_string(),
        resources,
        lockfile_present: lockfile.is_some(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lockfile::{LockEntry, Lockfile};
    use chrono::Utc;
    use std::collections::HashMap;

    fn write_resource(root: &Path, category: &str, name: &str, version: &str) {
        let dir = root.join("resources").join(category).join(name);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(
            dir.join("fxmanifest.lua"),
            format!(
                "fx_version 'cerulean'\nname '{name}'\nversion '{version}'\nauthor 'test'\n"
            ),
        )
        .unwrap();
    }

    #[test]
    fn scan_finds_resources_and_lockfile() {
        let tmp = tempfile::tempdir().unwrap();
        write_resource(tmp.path(), "[deps]", "ox_lib", "3.0.0");
        write_resource(tmp.path(), "[voice]", "pma-voice", "1.2.0");

        let mut lf = Lockfile::new();
        lf.resources.insert(
            "ox_lib".into(),
            LockEntry {
                repo: Some("overextended/ox_lib".into()),
                git_ref: None,
                commit_sha: None,
                release_tag: Some("v3.0.0".into()),
                install_date: Utc::now(),
                dest_path: "./resources/[deps]/ox_lib".into(),
                file_hashes: HashMap::new(),
            },
        );
        lf.save(tmp.path()).unwrap();

        let result = scan_server_folder(tmp.path().to_str().unwrap()).unwrap();
        assert!(result.lockfile_present);
        assert_eq!(result.resources.len(), 2);

        let ox = result.resources.iter().find(|r| r.name == "ox_lib").unwrap();
        assert_eq!(ox.manifest.version.as_deref(), Some("3.0.0"));
        assert!(ox.lockfile_entry.is_some());
        assert_eq!(
            ox.lockfile_entry
                .as_ref()
                .unwrap()
                .release_tag
                .as_deref(),
            Some("v3.0.0")
        );
    }

    #[test]
    fn scan_missing_path_errors() {
        let err = scan_server_folder("/tmp/olfw-does-not-exist-xyz").unwrap_err();
        assert!(err.to_string().contains("Path not found"));
    }
}
