#!/usr/bin/env python3
"""Read a txAdmin recipe YAML and print a compact summary."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECIPES = (
    ROOT / "recipe" / "nd-pvp.yaml",
    ROOT / "recipe" / "nd-pvp-enhanced.yaml",
)


def load_recipe(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a recipe mapping")
    return data


def summarize_recipe(recipe: dict) -> dict:
    tasks = recipe.get("tasks") or []
    actions: list[str] = []
    downloads: list[str] = []
    write_files: list[str] = []

    for task in tasks:
        if not isinstance(task, dict):
            continue
        action = str(task.get("action") or "")
        if action and action not in actions:
            actions.append(action)
        if action == "download_github" and task.get("src"):
            downloads.append(str(task["src"]))
        if action == "download_file" and task.get("url"):
            downloads.append(str(task["url"]))
        if action == "write_file" and task.get("file"):
            write_files.append(str(task["file"]))

    return {
        "name": recipe.get("name"),
        "version": recipe.get("version"),
        "author": recipe.get("author"),
        "engine": recipe.get("$engine"),
        "onesync": recipe.get("$onesync"),
        "task_count": len(tasks),
        "actions": actions,
        "downloads": downloads,
        "write_files": write_files,
    }


def summarize_recipe_file(path: Path) -> dict:
    summary = summarize_recipe(load_recipe(path))
    summary["path"] = str(path)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Read and summarize ND-PvP txAdmin recipes.")
    parser.add_argument("recipes", nargs="*", type=Path, help="Recipe YAML files")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    args = parser.parse_args()

    paths = args.recipes or list(DEFAULT_RECIPES)
    summaries = [summarize_recipe_file(path) for path in paths]

    if args.json:
        print(json.dumps(summaries, indent=2))
        return

    for summary in summaries:
        print(f"{summary['name']} ({summary['path']})")
        print(f"  engine={summary['engine']} onesync={summary['onesync']} tasks={summary['task_count']}")
        print(f"  actions: {', '.join(summary['actions'])}")
        print(f"  downloads: {len(summary['downloads'])}")
        print(f"  write_file: {', '.join(summary['write_files'])}")


if __name__ == "__main__":
    main()
