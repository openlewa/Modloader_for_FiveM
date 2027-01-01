use std::io::{Read, Write};
use std::path::{Path, PathBuf};

use chrono::Utc;
use serde::Deserialize;
use sha2::{Digest, Sha256};

use crate::error::{CoreError, Result};
use crate::lockfile::{LockEntry, Lockfile};
use crate::types::{
    ConfigFileDiff, InstalledResource, RecipeResource, ResourceSource, ResourceVersionInfo,
    UpdatePlan, UpdateResult, UpdateStatus,
};

/// Default keep-list for user config files during updates.
pub const DEFAULT_KEEP_PATTERNS: &[&str] = &[
    "config.lua",
    "config.js",
    "config.json",
    "settings.json",
    "*.cfg",
    "data/",
];

pub fn matches_keep_pattern(file_name: &str, patterns: &[&str]) -> bool {
    for pat in patterns {
        if pat.ends_with('/') {
            if file_name.starts_with(pat) || file_name.contains(&format!("/{pat}")) {
                return true;
            }
        } else if let Some(ext) = pat.strip_prefix('*') {
            if file_name.ends_with(ext) {
                return true;
            }
        } else if file_name == *pat || file_name.ends_with(&format!("/{pat}")) {
            return true;
        }
    }
    false
}

// ─── Version comparison (pure, testable without network) ──────────────────────

/// Compare one installed resource against recipe metadata and a resolved latest version.
pub fn compare_versions(
    name: &str,
    dest: &str,
    source: &ResourceSource,
    installed: Option<&InstalledResource>,
    latest: Option<&str>,
    note: Option<String>,
) -> ResourceVersionInfo {
    let installed_version: Option<String> = installed.and_then(|r| {
        r.lockfile_entry
            .as_ref()
            .and_then(|lf| lf.commit_sha.clone().or_else(|| lf.release_tag.clone()))
            .or_else(|| r.manifest.version.clone())
    });

    let status = match (installed, latest, &installed_version) {
        (None, _, _) => UpdateStatus::NotInstalled,
        (_, None, _) => UpdateStatus::Unknown,
        (Some(_), Some(latest_v), Some(installed_v)) => {
            let a = short_id(installed_v);
            let b = short_id(latest_v);
            if a == b || installed_v == latest_v {
                UpdateStatus::Current
            } else {
                UpdateStatus::UpdateAvailable
            }
        }
        (Some(_), Some(_), None) => UpdateStatus::Unknown,
    };

    ResourceVersionInfo {
        name: name.to_string(),
        dest: dest.to_string(),
        installed_version,
        latest_version: latest.map(|s| short_id(s)),
        status,
        source: Some(source.clone()),
        note,
    }
}

fn short_id(v: &str) -> String {
    // Prefer short SHA display for 40-char hex commits; keep tags as-is.
    if v.len() == 40 && v.chars().all(|c| c.is_ascii_hexdigit()) {
        v[..7].to_string()
    } else {
        v.to_string()
    }
}

/// Pure compare of a full recipe set vs installed set, given pre-resolved latest versions.
pub fn build_version_report(
    recipe_resources: &[RecipeResource],
    installed_resources: &[InstalledResource],
    latest_by_name: &std::collections::HashMap<String, Option<(String, Option<String>)>>,
) -> Vec<ResourceVersionInfo> {
    let mut results = Vec::new();

    for recipe_res in recipe_resources {
        let installed = installed_resources.iter().find(|r| {
            r.name == recipe_res.name
                || r.path.ends_with(&recipe_res.name)
                || recipe_res.dest.contains(&r.name)
        });

        let (latest, note) = match latest_by_name.get(&recipe_res.name) {
            Some(Some((ver, note))) => (Some(ver.as_str()), note.clone()),
            Some(None) => (None, Some("Could not resolve latest version".into())),
            None => (None, Some("No latest version queried".into())),
        };

        results.push(compare_versions(
            &recipe_res.name,
            &recipe_res.dest,
            &recipe_res.source,
            installed,
            latest,
            note,
        ));
    }

    for installed in installed_resources {
        let in_recipe = recipe_resources.iter().any(|r| r.name == installed.name);
        if !in_recipe {
            results.push(ResourceVersionInfo {
                name: installed.name.clone(),
                dest: installed.path.clone(),
                installed_version: installed.manifest.version.clone(),
                latest_version: None,
                status: UpdateStatus::Untracked,
                source: None,
                note: Some("Not in recipe — manually installed or extra resource".into()),
            });
        }
    }

    results
}

// ─── GitHub API helpers ───────────────────────────────────────────────────────

#[derive(Debug, Deserialize)]
struct GitHubCommit {
    sha: String,
}

#[derive(Debug, Deserialize)]
struct GitHubRelease {
    tag_name: String,
}

pub async fn github_latest_commit(
    client: &reqwest::Client,
    repo: &str,
    git_ref: &str,
) -> Option<String> {
    let url = format!("https://api.github.com/repos/{repo}/commits/{git_ref}");
    let resp = client
        .get(&url)
        .header("Accept", "application/vnd.github.v3+json")
        .send()
        .await
        .ok()?;
    if !resp.status().is_success() {
        return None;
    }
    let commit: GitHubCommit = resp.json().await.ok()?;
    Some(commit.sha)
}

pub async fn github_latest_release(client: &reqwest::Client, repo: &str) -> Option<String> {
    let url = format!("https://api.github.com/repos/{repo}/releases/latest");
    let resp = client
        .get(&url)
        .header("Accept", "application/vnd.github.v3+json")
        .send()
        .await
        .ok()?;
    if !resp.status().is_success() {
        return None;
    }
    let release: GitHubRelease = resp.json().await.ok()?;
    Some(release.tag_name)
}

pub fn github_zipball_url(repo: &str, git_ref: &str) -> String {
    format!("https://api.github.com/repos/{repo}/zipball/{git_ref}")
}

pub fn extract_github_repo_from_url(url: &str) -> Option<String> {
    let path = url
        .trim_start_matches("https://github.com/")
        .trim_start_matches("http://github.com/");
    let parts: Vec<&str> = path.splitn(3, '/').collect();
    if parts.len() >= 2 && !parts[0].is_empty() && !parts[1].is_empty() {
        // Avoid matching non-github URLs that still strip to something.
        if url.contains("github.com/") {
            Some(format!("{}/{}", parts[0], parts[1]))
        } else {
            None
        }
    } else {
        None
    }
}

pub async fn check_updates(
    recipe_resources: Vec<RecipeResource>,
    installed_resources: Vec<InstalledResource>,
) -> Result<Vec<ResourceVersionInfo>> {
    let client = reqwest::Client::builder()
        .user_agent("OLFW-Mod-Loader/0.1")
        .build()?;

    let mut latest_by_name: std::collections::HashMap<String, Option<(String, Option<String>)>> =
        std::collections::HashMap::new();

    for recipe_res in &recipe_resources {
        let entry = match &recipe_res.source {
            ResourceSource::DownloadGithub { repo, git_ref, .. } => {
                github_latest_commit(&client, repo, git_ref)
                    .await
                    .map(|sha| (sha, None))
            }
            ResourceSource::DownloadFile { url, .. } => {
                if let Some(repo) = extract_github_repo_from_url(url) {
                    github_latest_release(&client, &repo)
                        .await
                        .map(|tag| (tag, None))
                } else {
                    None
                }
            }
        };
        latest_by_name.insert(recipe_res.name.clone(), entry);
    }

    Ok(build_version_report(
        &recipe_resources,
        &installed_resources,
        &latest_by_name,
    ))
}

// ─── Plan / execute local updates ─────────────────────────────────────────────

pub fn collect_keep_files(resource_path: &Path, patterns: &[&str]) -> Vec<String> {
    let mut result = Vec::new();
    if !resource_path.exists() {
        return result;
    }
    for entry in walkdir::WalkDir::new(resource_path)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let rel = entry
            .path()
            .strip_prefix(resource_path)
            .unwrap_or(entry.path());
        let rel_str = rel.to_string_lossy().replace('\\', "/");
        if matches_keep_pattern(&rel_str, patterns) {
            result.push(rel_str);
        }
    }
    result
}

pub async fn resolve_latest_version_and_url(source: &ResourceSource) -> Result<(String, String)> {
    let client = reqwest::Client::builder()
        .user_agent("OLFW-Mod-Loader/0.1")
        .build()?;

    match source {
        ResourceSource::DownloadGithub { repo, git_ref, .. } => {
            let sha = github_latest_commit(&client, repo, git_ref)
                .await
                .unwrap_or_else(|| git_ref.clone());
            let url = github_zipball_url(repo, &sha);
            Ok((sha, url))
        }
        ResourceSource::DownloadFile { url, .. } => {
            if let Some(repo) = extract_github_repo_from_url(url) {
                let tag = github_latest_release(&client, &repo)
                    .await
                    .unwrap_or_else(|| "latest".to_string());
                let file_name = url.split('/').last().unwrap_or("release.zip");
                let new_url =
                    format!("https://github.com/{repo}/releases/download/{tag}/{file_name}");
                Ok((tag, new_url))
            } else {
                Ok(("latest".to_string(), url.clone()))
            }
        }
    }
}

fn resolve_resource_path(server_path: &str, dest: &str) -> PathBuf {
    let mut acc = PathBuf::from(server_path);
    for c in Path::new(dest).components() {
        use std::path::Component;
        match c {
            Component::CurDir => {}
            other => acc.push(other.as_os_str()),
        }
    }
    acc
}

pub async fn plan_update(
    resource: &RecipeResource,
    installed: &InstalledResource,
    server_path: &str,
    extra_keep: &[String],
    dry_run: bool,
) -> Result<UpdatePlan> {
    let server_root = PathBuf::from(server_path);
    let resource_path = PathBuf::from(&installed.path);

    let timestamp = Utc::now().format("%Y%m%d_%H%M%S");
    let backup_path = server_root
        .join("olfw-backups")
        .join(format!("{}_{}.zip", resource.name, timestamp));

    let mut keep_patterns: Vec<&str> = DEFAULT_KEEP_PATTERNS.to_vec();
    let extra: Vec<&str> = extra_keep.iter().map(|s| s.as_str()).collect();
    keep_patterns.extend(extra.iter().copied());

    let keep_files = collect_keep_files(&resource_path, &keep_patterns);

    let (to_version, download_url) = resolve_latest_version_and_url(&resource.source).await?;

    let config_diffs: Vec<ConfigFileDiff> = keep_files
        .iter()
        .filter_map(|rel| {
            let abs = resource_path.join(rel);
            let old_content = std::fs::read_to_string(&abs).unwrap_or_default();
            if old_content.is_empty() {
                None
            } else {
                Some(ConfigFileDiff {
                    path: rel.clone(),
                    old_content,
                    new_content: "(available after download)".to_string(),
                })
            }
        })
        .collect();

    let mut steps = vec![
        format!("1. Backup {} → {}", resource.name, backup_path.display()),
        format!("2. Download {download_url}"),
        format!("3. Extract to {}", installed.path),
        format!(
            "4. Preserve {} config file(s): {}",
            keep_files.len(),
            keep_files.join(", ")
        ),
        "5. Update olfw-lock.json".to_string(),
        format!(
            "6. Run `refresh` and `ensure {}` on the FiveM server (manual or via RCON)",
            resource.name
        ),
    ];
    if dry_run {
        steps.insert(0, "[DRY RUN — no files will be changed]".to_string());
    }

    let from_version = installed
        .lockfile_entry
        .as_ref()
        .and_then(|lf| lf.commit_sha.clone().or_else(|| lf.release_tag.clone()))
        .or_else(|| installed.manifest.version.clone());

    Ok(UpdatePlan {
        resource_name: resource.name.clone(),
        dest: resource.dest.clone(),
        from_version,
        to_version,
        backup_path: backup_path.to_string_lossy().to_string(),
        keep_files,
        config_diffs,
        steps,
        dry_run,
    })
}

pub async fn execute_update(
    plan: &UpdatePlan,
    server_path: &str,
    recipe_resource: &RecipeResource,
) -> Result<UpdateResult> {
    if plan.dry_run {
        return Ok(UpdateResult {
            resource_name: plan.resource_name.clone(),
            success: true,
            message: format!(
                "[DRY RUN] Plan for '{}': {} step(s). No files changed.",
                plan.resource_name,
                plan.steps.len()
            ),
            backup_path: Some(plan.backup_path.clone()),
            updated_files: vec![],
            kept_files: plan.keep_files.clone(),
        });
    }

    let resource_path = resolve_resource_path(server_path, &plan.dest);

    let backup_path = PathBuf::from(&plan.backup_path);
    if let Some(parent) = backup_path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    if resource_path.exists() {
        create_zip_backup(&resource_path, &backup_path)?;
    }

    let client = reqwest::Client::builder()
        .user_agent("OLFW-Mod-Loader/0.1")
        .build()?;

    let (new_version, download_url) =
        resolve_latest_version_and_url(&recipe_resource.source).await?;

    let bytes = client
        .get(&download_url)
        .send()
        .await?
        .error_for_status()?
        .bytes()
        .await?;

    let tmp_dir = tempfile::tempdir()?;
    let mut kept_files = Vec::new();
    for rel in &plan.keep_files {
        let src = resource_path.join(rel);
        if src.exists() {
            let dst = tmp_dir.path().join(rel);
            if let Some(parent) = dst.parent() {
                std::fs::create_dir_all(parent)?;
            }
            std::fs::copy(&src, &dst)?;
            kept_files.push(rel.clone());
        }
    }

    if resource_path.exists() {
        std::fs::remove_dir_all(&resource_path)?;
    }
    std::fs::create_dir_all(&resource_path)?;

    let updated_files = extract_zip_to_dir(&bytes, &resource_path)?;

    for rel in &kept_files {
        let src = tmp_dir.path().join(rel);
        let dst = resource_path.join(rel);
        if let Some(parent) = dst.parent() {
            std::fs::create_dir_all(parent)?;
        }
        std::fs::copy(&src, &dst)?;
    }

    let server_root = Path::new(server_path);
    let mut lockfile = Lockfile::load(server_root)?.unwrap_or_default();

    let file_hashes = compute_file_hashes(&resource_path);
    let (repo, git_ref, commit_sha, release_tag) = match &recipe_resource.source {
        ResourceSource::DownloadGithub { repo, git_ref, .. } => (
            Some(repo.clone()),
            Some(git_ref.clone()),
            Some(new_version.clone()),
            None,
        ),
        ResourceSource::DownloadFile { .. } => (None, None, None, Some(new_version.clone())),
    };

    lockfile.resources.insert(
        plan.resource_name.clone(),
        LockEntry {
            repo,
            git_ref,
            commit_sha,
            release_tag,
            install_date: Utc::now(),
            dest_path: plan.dest.clone(),
            file_hashes,
        },
    );
    lockfile.save(server_root)?;

    Ok(UpdateResult {
        resource_name: plan.resource_name.clone(),
        success: true,
        message: format!(
            "Updated '{}' to {} — {} file(s) replaced, {} config file(s) preserved.",
            plan.resource_name,
            new_version,
            updated_files.len(),
            kept_files.len()
        ),
        backup_path: Some(plan.backup_path.clone()),
        updated_files,
        kept_files,
    })
}

// ─── ZIP helpers ──────────────────────────────────────────────────────────────

pub fn create_zip_backup(source_dir: &Path, dest_zip: &Path) -> Result<()> {
    let file = std::fs::File::create(dest_zip)?;
    let mut zip = zip::ZipWriter::new(file);
    let options: zip::write::FileOptions<'_, ()> =
        zip::write::FileOptions::default().compression_method(zip::CompressionMethod::Deflated);

    for entry in walkdir::WalkDir::new(source_dir)
        .into_iter()
        .filter_map(|e| e.ok())
    {
        let path = entry.path();
        let rel = match path.strip_prefix(source_dir) {
            Ok(r) => r,
            Err(_) => continue,
        };
        let rel_str = rel.to_string_lossy().replace('\\', "/");

        if path.is_dir() {
            if !rel_str.is_empty() {
                zip.add_directory(&rel_str, options)
                    .map_err(|e| CoreError::ZipIo(e.to_string()))?;
            }
        } else {
            zip.start_file(&rel_str, options)
                .map_err(|e| CoreError::ZipIo(e.to_string()))?;
            let mut f = std::fs::File::open(path)?;
            let mut buf = Vec::new();
            f.read_to_end(&mut buf)?;
            zip.write_all(&buf)?;
        }
    }
    zip.finish()
        .map_err(|e| CoreError::ZipIo(e.to_string()))?;
    Ok(())
}

pub fn extract_zip_to_dir(bytes: &[u8], dest_dir: &Path) -> Result<Vec<String>> {
    use std::io::Cursor;
    let cursor = Cursor::new(bytes);
    let mut archive = zip::ZipArchive::new(cursor)?;

    let names: Vec<String> = (0..archive.len())
        .filter_map(|i| archive.by_index(i).ok().map(|f| f.name().to_string()))
        .collect();

    let prefix = {
        let tops: Vec<&str> = names
            .iter()
            .filter_map(|n| n.split('/').next())
            .filter(|s| !s.is_empty())
            .collect();
        if tops.is_empty() {
            None
        } else {
            let first = tops[0];
            if tops.iter().all(|t| *t == first) {
                Some(format!("{first}/"))
            } else {
                None
            }
        }
    };

    let mut extracted = Vec::new();

    for i in 0..archive.len() {
        let mut file = archive.by_index(i)?;
        let raw_name = file.name().to_string();

        let rel = if let Some(ref pfx) = prefix {
            raw_name.strip_prefix(pfx.as_str()).unwrap_or(&raw_name)
        } else {
            &raw_name
        };

        if rel.is_empty() {
            continue;
        }

        let out_path = dest_dir.join(rel);
        if raw_name.ends_with('/') {
            std::fs::create_dir_all(&out_path)?;
        } else {
            if let Some(parent) = out_path.parent() {
                std::fs::create_dir_all(parent)?;
            }
            let mut out_file = std::fs::File::create(&out_path)?;
            let mut buf = Vec::new();
            file.read_to_end(&mut buf)?;
            out_file.write_all(&buf)?;
            extracted.push(rel.to_string());
        }
    }

    Ok(extracted)
}

fn compute_file_hashes(dir: &Path) -> std::collections::HashMap<String, String> {
    let mut hashes = std::collections::HashMap::new();
    for entry in walkdir::WalkDir::new(dir)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let rel = entry
            .path()
            .strip_prefix(dir)
            .unwrap_or(entry.path())
            .to_string_lossy()
            .replace('\\', "/");
        if let Ok(bytes) = std::fs::read(entry.path()) {
            let hash = hex::encode(Sha256::digest(&bytes));
            hashes.insert(rel, hash);
        }
    }
    hashes
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::FxManifest;

    #[test]
    fn keep_pattern_matching() {
        let patterns = DEFAULT_KEEP_PATTERNS;
        assert!(matches_keep_pattern("config.lua", patterns));
        assert!(matches_keep_pattern("server.cfg", patterns));
        assert!(matches_keep_pattern("settings.json", patterns));
        assert!(matches_keep_pattern("data/shops.lua", patterns));
        assert!(!matches_keep_pattern("client.lua", patterns));
        assert!(!matches_keep_pattern("server.lua", patterns));
    }

    #[test]
    fn extract_github_repo_from_url_cases() {
        assert_eq!(
            extract_github_repo_from_url(
                "https://github.com/overextended/ox_lib/releases/latest/download/ox_lib.zip"
            ),
            Some("overextended/ox_lib".to_string())
        );
        assert_eq!(
            extract_github_repo_from_url("https://example.com/file.zip"),
            None
        );
    }

    #[test]
    fn compare_detects_update_available() {
        let source = ResourceSource::DownloadGithub {
            repo: "owner/repo".into(),
            git_ref: "main".into(),
            subpath: None,
            dest: "./resources/[x]/foo".into(),
        };
        let installed = InstalledResource {
            name: "foo".into(),
            path: "/tmp/foo".into(),
            manifest: FxManifest {
                version: Some("1.0.0".into()),
                ..Default::default()
            },
            lockfile_entry: Some(LockEntry {
                repo: Some("owner/repo".into()),
                git_ref: Some("main".into()),
                commit_sha: Some("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa".into()),
                release_tag: None,
                install_date: Utc::now(),
                dest_path: "./resources/[x]/foo".into(),
                file_hashes: Default::default(),
            }),
        };

        let info = compare_versions(
            "foo",
            "./resources/[x]/foo",
            &source,
            Some(&installed),
            Some("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"),
            None,
        );
        assert_eq!(info.status, UpdateStatus::UpdateAvailable);
        assert_eq!(info.installed_version.as_deref(), Some("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"));
        assert_eq!(info.latest_version.as_deref(), Some("bbbbbbb"));
    }

    #[test]
    fn compare_current_when_sha_matches() {
        let source = ResourceSource::DownloadGithub {
            repo: "owner/repo".into(),
            git_ref: "main".into(),
            subpath: None,
            dest: "./resources/[x]/foo".into(),
        };
        let sha = "abcdef0123456789abcdef0123456789abcdef01";
        let installed = InstalledResource {
            name: "foo".into(),
            path: "/tmp/foo".into(),
            manifest: FxManifest::default(),
            lockfile_entry: Some(LockEntry {
                repo: Some("owner/repo".into()),
                git_ref: Some("main".into()),
                commit_sha: Some(sha.into()),
                release_tag: None,
                install_date: Utc::now(),
                dest_path: "./resources/[x]/foo".into(),
                file_hashes: Default::default(),
            }),
        };
        let info = compare_versions(
            "foo",
            "./resources/[x]/foo",
            &source,
            Some(&installed),
            Some(sha),
            None,
        );
        assert_eq!(info.status, UpdateStatus::Current);
    }

    #[test]
    fn compare_not_installed() {
        let source = ResourceSource::DownloadFile {
            url: "https://github.com/a/b/releases/download/v1/x.zip".into(),
            dest: "./resources/[x]/bar".into(),
            unzipped: true,
            release_tag: Some("v1".into()),
        };
        let info = compare_versions(
            "bar",
            "./resources/[x]/bar",
            &source,
            None,
            Some("v2"),
            None,
        );
        assert_eq!(info.status, UpdateStatus::NotInstalled);
    }

    #[test]
    fn build_version_report_marks_untracked() {
        let recipe = vec![RecipeResource {
            name: "tracked".into(),
            dest: "./resources/tracked".into(),
            source: ResourceSource::DownloadGithub {
                repo: "a/b".into(),
                git_ref: "main".into(),
                subpath: None,
                dest: "./resources/tracked".into(),
            },
        }];
        let installed = vec![
            InstalledResource {
                name: "tracked".into(),
                path: "/srv/resources/tracked".into(),
                manifest: FxManifest {
                    version: Some("1".into()),
                    ..Default::default()
                },
                lockfile_entry: None,
            },
            InstalledResource {
                name: "extra".into(),
                path: "/srv/resources/extra".into(),
                manifest: FxManifest {
                    version: Some("9".into()),
                    ..Default::default()
                },
                lockfile_entry: None,
            },
        ];
        let mut latest = std::collections::HashMap::new();
        latest.insert("tracked".into(), Some(("abc".into(), None)));

        let report = build_version_report(&recipe, &installed, &latest);
        assert!(report.iter().any(|r| r.name == "extra" && r.status == UpdateStatus::Untracked));
        assert!(report.iter().any(|r| r.name == "tracked"));
    }

    #[test]
    fn zip_roundtrip() {
        let tmp = tempfile::tempdir().unwrap();
        let src = tmp.path().join("resource");
        std::fs::create_dir_all(&src).unwrap();
        std::fs::write(src.join("fxmanifest.lua"), b"fx_version 'cerulean'\n").unwrap();
        std::fs::write(src.join("config.lua"), b"Config = {}\n").unwrap();

        let backup = tmp.path().join("backup.zip");
        create_zip_backup(&src, &backup).unwrap();
        assert!(backup.exists());

        let bytes = std::fs::read(&backup).unwrap();
        let dest = tmp.path().join("extracted");
        std::fs::create_dir_all(&dest).unwrap();
        let files = extract_zip_to_dir(&bytes, &dest).unwrap();
        assert!(files.iter().any(|f| f.contains("fxmanifest.lua")));
        assert!(dest.join("config.lua").exists());
    }

    #[test]
    fn dry_run_execute_does_not_touch_files() {
        let rt = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        let plan = UpdatePlan {
            resource_name: "foo".into(),
            dest: "./resources/foo".into(),
            from_version: Some("1".into()),
            to_version: "2".into(),
            backup_path: "/tmp/backup.zip".into(),
            keep_files: vec!["config.lua".into()],
            config_diffs: vec![],
            steps: vec!["step".into()],
            dry_run: true,
        };
        let resource = RecipeResource {
            name: "foo".into(),
            dest: "./resources/foo".into(),
            source: ResourceSource::DownloadGithub {
                repo: "a/b".into(),
                git_ref: "main".into(),
                subpath: None,
                dest: "./resources/foo".into(),
            },
        };
        let result = rt
            .block_on(execute_update(&plan, "/tmp", &resource))
            .unwrap();
        assert!(result.success);
        assert!(result.message.contains("DRY RUN"));
    }
}
