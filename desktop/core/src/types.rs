use serde::{Deserialize, Serialize};

/// A parsed resource entry from a txAdmin recipe.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "source_type", rename_all = "snake_case")]
pub enum ResourceSource {
    DownloadGithub {
        repo: String,
        #[serde(rename = "ref")]
        git_ref: String,
        subpath: Option<String>,
        dest: String,
    },
    DownloadFile {
        url: String,
        dest: String,
        unzipped: bool,
        release_tag: Option<String>,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RecipeResource {
    pub name: String,
    pub dest: String,
    pub source: ResourceSource,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RecipeParseResult {
    pub recipe_name: Option<String>,
    pub recipe_version: Option<String>,
    pub recipe_author: Option<String>,
    pub resources: Vec<RecipeResource>,
    pub warnings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct FxManifest {
    pub name: Option<String>,
    pub version: Option<String>,
    pub author: Option<String>,
    pub fx_version: Option<String>,
    pub lua54: Option<String>,
    pub description: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InstalledResource {
    pub name: String,
    pub path: String,
    pub manifest: FxManifest,
    pub lockfile_entry: Option<crate::lockfile::LockEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ServerScanResult {
    pub server_path: String,
    pub resources: Vec<InstalledResource>,
    pub lockfile_present: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum UpdateStatus {
    Current,
    UpdateAvailable,
    Untracked,
    NotInstalled,
    Unknown,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResourceVersionInfo {
    pub name: String,
    pub dest: String,
    pub installed_version: Option<String>,
    pub latest_version: Option<String>,
    pub status: UpdateStatus,
    pub source: Option<ResourceSource>,
    pub note: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConfigFileDiff {
    pub path: String,
    pub old_content: String,
    pub new_content: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpdatePlan {
    pub resource_name: String,
    pub dest: String,
    pub from_version: Option<String>,
    pub to_version: String,
    pub backup_path: String,
    pub keep_files: Vec<String>,
    pub config_diffs: Vec<ConfigFileDiff>,
    pub steps: Vec<String>,
    pub dry_run: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpdateResult {
    pub resource_name: String,
    pub success: bool,
    pub message: String,
    pub backup_path: Option<String>,
    pub updated_files: Vec<String>,
    pub kept_files: Vec<String>,
}
