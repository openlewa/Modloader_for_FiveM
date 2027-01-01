//! OLFW Mod-Loader core library (no Tauri dependency).
//!
//! Modules:
//! - [`recipe`] – parse txAdmin recipe YAML into resource sources
//! - [`manifest`] – parse `fxmanifest.lua` / `__resource.lua`
//! - [`server`] – scan a FiveM server data folder
//! - [`lockfile`] – read/write `olfw-lock.json`
//! - [`update`] – compare installed vs recipe/latest; plan + execute local updates

pub mod error;
pub mod lockfile;
pub mod manifest;
pub mod recipe;
pub mod server;
pub mod types;
pub mod update;

pub use error::{CoreError, Result};
pub use types::*;
