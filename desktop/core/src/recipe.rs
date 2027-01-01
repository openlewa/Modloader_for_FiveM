use serde::Deserialize;

use crate::error::{CoreError, Result};
use crate::types::{RecipeParseResult, RecipeResource, ResourceSource};

#[derive(Debug, Deserialize)]
struct RawRecipe {
    name: Option<String>,
    version: Option<String>,
    author: Option<String>,
    #[serde(default)]
    tasks: Vec<serde_yaml::Value>,
}

/// Extract resource name from a dest path such as `./resources/[category]/name`.
pub fn resource_name_from_dest(dest: &str) -> String {
    dest.trim_start_matches("./")
        .trim_end_matches('/')
        .split('/')
        .last()
        .unwrap_or(dest)
        .to_string()
}

/// Try to extract a GitHub release tag from a release-zip URL.
pub fn release_tag_from_url(url: &str) -> Option<String> {
    let marker = "/releases/download/";
    let pos = url.find(marker)?;
    let after = &url[pos + marker.len()..];
    let tag = after.split('/').next()?;
    if tag.is_empty() {
        None
    } else {
        Some(tag.to_string())
    }
}

fn parse_tasks(tasks: &[serde_yaml::Value], warnings: &mut Vec<String>) -> Vec<RecipeResource> {
    let mut resources: Vec<RecipeResource> = Vec::new();
    let mut pending_zips: std::collections::HashMap<String, (String, Option<String>)> =
        std::collections::HashMap::new();

    for task in tasks {
        let map = match task.as_mapping() {
            Some(m) => m,
            None => continue,
        };

        let action = map
            .get("action")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();

        match action.as_str() {
            "download_github" => {
                let src = map
                    .get("src")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                let git_ref = map
                    .get("ref")
                    .and_then(|v| v.as_str())
                    .unwrap_or("master")
                    .to_string();
                let subpath = map
                    .get("subpath")
                    .and_then(|v| v.as_str())
                    .map(|s| s.to_string());
                let dest = match map.get("dest").and_then(|v| v.as_str()) {
                    Some(d) => d.to_string(),
                    None => {
                        warnings.push(format!("download_github task missing dest: {src}"));
                        continue;
                    }
                };

                if src.is_empty() {
                    warnings.push("download_github task missing src".to_string());
                    continue;
                }

                let repo = src
                    .trim_start_matches("https://github.com/")
                    .trim_start_matches("http://github.com/")
                    .trim_end_matches('/')
                    .to_string();

                resources.push(RecipeResource {
                    name: resource_name_from_dest(&dest),
                    dest: dest.clone(),
                    source: ResourceSource::DownloadGithub {
                        repo,
                        git_ref,
                        subpath,
                        dest,
                    },
                });
            }

            "download_file" => {
                let url = match map.get("url").and_then(|v| v.as_str()) {
                    Some(u) => u.to_string(),
                    None => continue,
                };
                let path = map
                    .get("path")
                    .and_then(|v| v.as_str())
                    .map(|s| s.to_string());

                let release_tag = release_tag_from_url(&url);

                if let Some(p) = &path {
                    pending_zips.insert(p.clone(), (url, release_tag));
                } else {
                    let dest = url.split('/').last().unwrap_or("unknown").to_string();
                    resources.push(RecipeResource {
                        name: resource_name_from_dest(&dest),
                        dest: dest.clone(),
                        source: ResourceSource::DownloadFile {
                            url,
                            dest,
                            unzipped: false,
                            release_tag,
                        },
                    });
                }
            }

            "unzip" => {
                let src = map
                    .get("src")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                let dest = match map.get("dest").and_then(|v| v.as_str()) {
                    Some(d) => d.to_string(),
                    None => continue,
                };

                if let Some((url, release_tag)) = pending_zips.remove(&src) {
                    resources.push(RecipeResource {
                        name: resource_name_from_dest(&dest),
                        dest: dest.clone(),
                        source: ResourceSource::DownloadFile {
                            url,
                            dest,
                            unzipped: true,
                            release_tag,
                        },
                    });
                } else {
                    warnings.push(format!("unzip step without matching download_file: {src}"));
                }
            }

            _ => {}
        }
    }

    for (path, (url, release_tag)) in pending_zips {
        resources.push(RecipeResource {
            name: resource_name_from_dest(&path),
            dest: path.clone(),
            source: ResourceSource::DownloadFile {
                url,
                dest: path,
                unzipped: false,
                release_tag,
            },
        });
    }

    resources
}

/// Parse a txAdmin recipe YAML string.
pub fn parse_recipe_yaml(text: &str) -> Result<RecipeParseResult> {
    let raw: RawRecipe = serde_yaml::from_str(text)?;
    let mut warnings = Vec::new();
    let resources = parse_tasks(&raw.tasks, &mut warnings);

    Ok(RecipeParseResult {
        recipe_name: raw.name,
        recipe_version: raw.version,
        recipe_author: raw.author,
        resources,
        warnings,
    })
}

/// Load recipe from a local file path.
pub fn parse_recipe_file(path: &str) -> Result<RecipeParseResult> {
    let text = std::fs::read_to_string(path)?;
    parse_recipe_yaml(&text)
}

/// Load recipe from an HTTP(S) URL.
pub async fn parse_recipe_url(url: &str) -> Result<RecipeParseResult> {
    let client = reqwest::Client::builder()
        .user_agent("OLFW-Mod-Loader/0.1")
        .build()?;
    let text = client
        .get(url)
        .send()
        .await?
        .error_for_status()?
        .text()
        .await?;
    parse_recipe_yaml(&text)
}

/// Unified entry: `source_type` is `"file"` or `"url"`.
pub async fn parse_recipe(
    source_type: &str,
    path: Option<&str>,
    url: Option<&str>,
) -> Result<RecipeParseResult> {
    match source_type {
        "file" => {
            let path = path.ok_or_else(|| CoreError::Other("path required".into()))?;
            parse_recipe_file(path)
        }
        "url" => {
            let url = url.ok_or_else(|| CoreError::Other("url required".into()))?;
            parse_recipe_url(url).await
        }
        other => Err(CoreError::Other(format!(
            "unknown source type: {other}; use 'file' or 'url'"
        ))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    pub const RECIPE_MINIMAL: &str = r##"
name: Test Recipe
version: "1.0"
author: tester
tasks:
  - action: download_github
    src: https://github.com/citizenfx/cfx-server-data
    ref: master
    subpath: resources
    dest: ./resources/[default]
  - action: download_file
    url: https://github.com/overextended/ox_lib/releases/download/v3.29.0/ox_lib.zip
    path: ./tmp/ox_lib.zip
  - action: unzip
    src: ./tmp/ox_lib.zip
    dest: ./resources/[dependencies]/ox_lib
  - action: download_github
    src: AvarianKnight/pma-voice
    ref: main
    dest: ./resources/[dependencies]/pma-voice
  - action: write_file
    file: ./server.cfg
    data: "# sample server cfg"
"##;

    #[test]
    fn parse_minimal_recipe() {
        let result = parse_recipe_yaml(RECIPE_MINIMAL).unwrap();
        assert_eq!(result.recipe_name.as_deref(), Some("Test Recipe"));
        assert_eq!(result.resources.len(), 3, "expected 3 resources");

        let gh = result
            .resources
            .iter()
            .find(|r| r.dest.contains("[default]"))
            .expect("missing cfx-server-data resource");
        match &gh.source {
            ResourceSource::DownloadGithub {
                repo,
                git_ref,
                subpath,
                ..
            } => {
                assert_eq!(repo, "citizenfx/cfx-server-data");
                assert_eq!(git_ref, "master");
                assert_eq!(subpath.as_deref(), Some("resources"));
            }
            _ => panic!("wrong source type for cfx-server-data"),
        }

        let ox = result
            .resources
            .iter()
            .find(|r| r.name == "ox_lib")
            .expect("missing ox_lib");
        match &ox.source {
            ResourceSource::DownloadFile {
                url,
                unzipped,
                release_tag,
                ..
            } => {
                assert!(url.contains("ox_lib.zip"));
                assert!(*unzipped);
                assert_eq!(release_tag.as_deref(), Some("v3.29.0"));
            }
            _ => panic!("wrong source type for ox_lib"),
        }

        let voice = result
            .resources
            .iter()
            .find(|r| r.name == "pma-voice")
            .expect("missing pma-voice");
        match &voice.source {
            ResourceSource::DownloadGithub { repo, .. } => {
                assert_eq!(repo, "AvarianKnight/pma-voice");
            }
            _ => panic!("wrong source type for pma-voice"),
        }
    }

    #[test]
    fn release_tag_extraction() {
        assert_eq!(
            release_tag_from_url(
                "https://github.com/owner/repo/releases/download/v1.2.3/file.zip"
            ),
            Some("v1.2.3".to_string())
        );
        assert_eq!(
            release_tag_from_url("https://example.com/latest/download/something.zip"),
            None
        );
    }

    #[test]
    fn resource_name_extraction() {
        assert_eq!(
            resource_name_from_dest("./resources/[deps]/ox_lib"),
            "ox_lib"
        );
        assert_eq!(
            resource_name_from_dest("./resources/[default]"),
            "[default]"
        );
        assert_eq!(resource_name_from_dest("resources/pma-voice"), "pma-voice");
    }

    #[test]
    fn parse_warns_on_missing_dest() {
        let yaml = r#"
name: Broken
tasks:
  - action: download_github
    src: https://github.com/owner/repo
    ref: main
"#;
        let result = parse_recipe_yaml(yaml).unwrap();
        assert_eq!(result.resources.len(), 0);
        assert!(!result.warnings.is_empty());
    }

    #[test]
    fn download_file_without_unzip_is_kept() {
        let yaml = r#"
name: File Only
tasks:
  - action: download_file
    url: https://example.com/logo.png
    path: ./logo.png
"#;
        let result = parse_recipe_yaml(yaml).unwrap();
        assert_eq!(result.resources.len(), 1);
        match &result.resources[0].source {
            ResourceSource::DownloadFile { unzipped, .. } => assert!(!unzipped),
            _ => panic!("expected DownloadFile"),
        }
    }
}
