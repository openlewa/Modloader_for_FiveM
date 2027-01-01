use serde::Deserialize;

use olfw_core::lockfile::Lockfile;
use olfw_core::types::{
    InstalledResource, RecipeParseResult, RecipeResource, ResourceVersionInfo, ServerScanResult,
    UpdatePlan, UpdateResult,
};
use olfw_core::{CoreError, Result};

#[derive(Debug, Deserialize)]
pub struct RecipeSource {
    #[serde(rename = "type")]
    pub source_type: String,
    pub path: Option<String>,
    pub url: Option<String>,
}

#[tauri::command]
pub async fn parse_recipe(source: RecipeSource) -> Result<RecipeParseResult> {
    olfw_core::recipe::parse_recipe(
        &source.source_type,
        source.path.as_deref(),
        source.url.as_deref(),
    )
    .await
}

#[tauri::command]
pub async fn scan_server_folder(server_path: String) -> Result<ServerScanResult> {
    olfw_core::server::scan_server_folder(&server_path)
}

#[tauri::command]
pub async fn read_lockfile(server_path: String) -> Result<Option<Lockfile>> {
    Lockfile::load(std::path::Path::new(&server_path))
}

#[derive(Debug, Deserialize)]
pub struct CheckUpdatesInput {
    pub recipe_resources: Vec<RecipeResource>,
    pub installed_resources: Vec<InstalledResource>,
}

#[tauri::command]
pub async fn check_updates(input: CheckUpdatesInput) -> Result<Vec<ResourceVersionInfo>> {
    olfw_core::update::check_updates(input.recipe_resources, input.installed_resources).await
}

#[derive(Debug, Deserialize)]
pub struct PlanUpdateInput {
    pub resource: RecipeResource,
    pub installed: InstalledResource,
    pub server_path: String,
    #[serde(default)]
    pub extra_keep: Vec<String>,
    pub dry_run: bool,
}

#[tauri::command]
pub async fn plan_update(input: PlanUpdateInput) -> Result<UpdatePlan> {
    olfw_core::update::plan_update(
        &input.resource,
        &input.installed,
        &input.server_path,
        &input.extra_keep,
        input.dry_run,
    )
    .await
}

#[derive(Debug, Deserialize)]
pub struct ExecuteUpdateInput {
    pub plan: UpdatePlan,
    pub server_path: String,
    pub recipe_resource: RecipeResource,
}

#[tauri::command]
pub async fn execute_update(input: ExecuteUpdateInput) -> Result<UpdateResult> {
    olfw_core::update::execute_update(&input.plan, &input.server_path, &input.recipe_resource)
        .await
}

// Re-export so Tauri can serialize CoreError from commands.
pub type AppResult<T> = std::result::Result<T, CoreError>;
