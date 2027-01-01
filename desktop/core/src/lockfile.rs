use std::collections::HashMap;
use std::path::Path;

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};

use crate::error::Result;

pub const LOCKFILE_NAME: &str = "olfw-lock.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LockEntry {
    pub repo: Option<String>,
    #[serde(rename = "ref")]
    pub git_ref: Option<String>,
    pub commit_sha: Option<String>,
    pub release_tag: Option<String>,
    pub install_date: DateTime<Utc>,
    pub dest_path: String,
    pub file_hashes: HashMap<String, String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Lockfile {
    pub version: u32,
    pub resources: HashMap<String, LockEntry>,
}

impl Lockfile {
    pub fn new() -> Self {
        Lockfile {
            version: 1,
            resources: HashMap::new(),
        }
    }

    pub fn load(server_path: &Path) -> Result<Option<Self>> {
        let path = server_path.join(LOCKFILE_NAME);
        if !path.exists() {
            return Ok(None);
        }
        let text = std::fs::read_to_string(&path)?;
        let lf: Lockfile = serde_json::from_str(&text)?;
        Ok(Some(lf))
    }

    pub fn save(&self, server_path: &Path) -> Result<()> {
        let path = server_path.join(LOCKFILE_NAME);
        let text = serde_json::to_string_pretty(self)?;
        std::fs::write(path, text)?;
        Ok(())
    }
}

impl Default for Lockfile {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_lockfile() {
        let tmp = tempfile::tempdir().unwrap();
        let mut lf = Lockfile::new();
        lf.resources.insert(
            "ox_lib".into(),
            LockEntry {
                repo: Some("overextended/ox_lib".into()),
                git_ref: None,
                commit_sha: None,
                release_tag: Some("v3.29.0".into()),
                install_date: Utc::now(),
                dest_path: "./resources/[dependencies]/ox_lib".into(),
                file_hashes: HashMap::new(),
            },
        );
        lf.save(tmp.path()).unwrap();
        let loaded = Lockfile::load(tmp.path()).unwrap().unwrap();
        assert_eq!(loaded.version, 1);
        assert_eq!(
            loaded.resources["ox_lib"].release_tag.as_deref(),
            Some("v3.29.0")
        );
    }

    #[test]
    fn missing_lockfile_returns_none() {
        let tmp = tempfile::tempdir().unwrap();
        assert!(Lockfile::load(tmp.path()).unwrap().is_none());
    }
}
