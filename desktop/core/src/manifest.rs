use crate::types::FxManifest;

/// Parse key fields from a `fxmanifest.lua` or legacy `__resource.lua`.
///
/// Line-based extraction is enough — fxmanifest files have a regular structure.
pub fn parse_fxmanifest(text: &str) -> FxManifest {
    let mut manifest = FxManifest::default();

    for line in text.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with("--") {
            continue;
        }

        if let Some(value) = extract_string_field(trimmed, "name") {
            manifest.name = Some(value);
        } else if let Some(value) = extract_string_field(trimmed, "version") {
            manifest.version = Some(value);
        } else if let Some(value) = extract_string_field(trimmed, "author") {
            manifest.author = Some(value);
        } else if let Some(value) = extract_string_field(trimmed, "fx_version") {
            manifest.fx_version = Some(value);
        } else if let Some(value) = extract_string_field(trimmed, "lua54") {
            manifest.lua54 = Some(value);
        } else if let Some(value) = extract_string_field(trimmed, "description") {
            manifest.description = Some(value);
        }
    }

    manifest
}

/// Extract a Lua string assignment like `key 'value'` or `key "value"`.
fn extract_string_field(line: &str, key: &str) -> Option<String> {
    let rest = line.strip_prefix(key)?;
    let rest = rest.trim_start();

    let rest = if let Some(inner) = rest.strip_prefix('(') {
        inner.trim_start().trim_end().trim_end_matches(')')
    } else {
        rest
    };

    if let Some(inner) = rest.strip_prefix('\'') {
        return Some(inner.trim_end_matches('\'').to_string());
    }
    if let Some(inner) = rest.strip_prefix('"') {
        return Some(inner.trim_end_matches('"').to_string());
    }

    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_fxmanifest_basic() {
        let text = r#"
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'ox_lib'
version '3.29.0'
author 'overextended'
description 'Utility library for FiveM'
"#;
        let m = parse_fxmanifest(text);
        assert_eq!(m.name.as_deref(), Some("ox_lib"));
        assert_eq!(m.version.as_deref(), Some("3.29.0"));
        assert_eq!(m.author.as_deref(), Some("overextended"));
        assert_eq!(m.fx_version.as_deref(), Some("cerulean"));
        assert_eq!(m.lua54.as_deref(), Some("yes"));
    }

    #[test]
    fn parse_fxmanifest_double_quotes() {
        let text = r#"
fx_version "cerulean"
name "my-resource"
version "2.0.1"
"#;
        let m = parse_fxmanifest(text);
        assert_eq!(m.name.as_deref(), Some("my-resource"));
        assert_eq!(m.version.as_deref(), Some("2.0.1"));
    }

    #[test]
    fn parse_fxmanifest_missing_fields() {
        let text = r#"
fx_version 'cerulean'
game 'gta5'
"#;
        let m = parse_fxmanifest(text);
        assert!(m.name.is_none());
        assert!(m.version.is_none());
        assert!(m.author.is_none());
    }

    #[test]
    fn parse_ignores_comments() {
        let text = r#"
-- name 'fake'
name 'real'
version '1.0'
"#;
        let m = parse_fxmanifest(text);
        assert_eq!(m.name.as_deref(), Some("real"));
    }
}
