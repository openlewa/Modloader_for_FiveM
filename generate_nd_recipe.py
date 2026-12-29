#!/usr/bin/env python3
"""Generate recipe/nd-pvp.yaml and recipe/nd-pvp-enhanced.yaml from cfg and patch files."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / "recipe"

LEGACY_VMENU_ZIP = (
    "https://github.com/TomGrobbe/vMenu/releases/download/enhanced-v1.0.23/"
    "vMenu-Enhanced-Legacy-v1.0.23.zip"
)
ENHANCED_VMENU_ZIP = (
    "https://github.com/TomGrobbe/vMenu/releases/download/enhanced-v1.0.23/"
    "vMenu-Enhanced-v1.0.23.zip"
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_file_task(dest: str, source: Path) -> str:
    data = read(source).rstrip() + "\n"
    indented = "\n".join(("      " + line) if line else "" for line in data.splitlines())
    return (
        f"  - action: write_file\n"
        f"    file: {dest}\n"
        f"    data: |\n"
        f"{indented}\n"
    )


def yaml_block(text: str) -> str:
    if not text.endswith("\n"):
        text += "\n"
    return "".join(("      " + line if line.strip() else "\n") for line in text.splitlines(True))


def shared_resource_tasks(vmenu_zip: str) -> str:
    return f"""  - action: download_file
    url: https://github.com/andyyy7666/screenshot-basic/releases/latest/download/screenshot-basic.zip
    path: ./tmp/screenshot-basic.zip
  - action: unzip
    src: ./tmp/screenshot-basic.zip
    dest: ./resources/[dependencies]

  - action: download_github
    src: https://github.com/AvarianKnight/pma-voice
    ref: main
    dest: ./resources/[dependencies]/pma-voice

  - action: download_file
    url: https://github.com/overextended/ox_lib/releases/latest/download/ox_lib.zip
    path: ./tmp/ox_lib.zip
  - action: unzip
    src: ./tmp/ox_lib.zip
    dest: ./resources/[dependencies]

  - action: download_file
    url: https://github.com/overextended/oxmysql/releases/latest/download/oxmysql.zip
    path: ./tmp/oxmysql.zip
  - action: unzip
    src: ./tmp/oxmysql.zip
    dest: ./resources/[dependencies]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Core/releases/latest/download/ND_Core.zip
    path: ./tmp/ND_Core.zip
  - action: unzip
    src: ./tmp/ND_Core.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/Andyyy7666/fivem-appearance/releases/latest/download/fivem-appearance.zip
    path: ./tmp/fivem-appearance.zip
  - action: unzip
    src: ./tmp/fivem-appearance.zip
    dest: ./resources/[dependencies]

  - action: download_file
    url: https://github.com/overextended/ox_target/releases/latest/download/ox_target.zip
    path: ./tmp/ox_target.zip
  - action: unzip
    src: ./tmp/ox_target.zip
    dest: ./resources/[dependencies]

  - action: download_file
    url: https://github.com/overextended/ox_doorlock/releases/latest/download/ox_doorlock.zip
    path: ./tmp/ox_doorlock.zip
  - action: unzip
    src: ./tmp/ox_doorlock.zip
    dest: ./resources/[dependencies]

  - action: download_file
    url: https://github.com/overextended/ox_inventory/releases/latest/download/ox_inventory.zip
    path: ./tmp/ox_inventory.zip
  - action: unzip
    src: ./tmp/ox_inventory.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/project-error/npwd/releases/latest/download/npwd.zip
    path: ./tmp/npwd.zip
  - action: unzip
    src: ./tmp/npwd.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Characters/releases/latest/download/ND_Characters.zip
    path: ./tmp/ND_Characters.zip
  - action: unzip
    src: ./tmp/ND_Characters.zip
    dest: ./resources/[scripts]

  - action: download_github
    src: https://github.com/ND-Framework/ND_AppearanceShops
    ref: main
    dest: ./resources/[scripts]/ND_AppearanceShops

  - action: download_file
    url: https://github.com/ND-Framework/ND_Dealership/releases/latest/download/ND_Dealership.zip
    path: ./tmp/ND_Dealership.zip
  - action: unzip
    src: ./tmp/ND_Dealership.zip
    dest: ./resources/[scripts]

  - action: download_github
    src: https://github.com/ND-Framework/ND_Casino
    ref: main
    dest: ./resources/[scripts]/ND_Casino

  - action: download_github
    src: https://github.com/ND-Framework/ND_Blackjack
    ref: master
    dest: ./resources/[scripts]/ND_Blackjack

  - action: download_file
    url: https://github.com/ND-Framework/ND_Nitro/releases/latest/download/ND_Nitro.zip
    path: ./tmp/ND_Nitro.zip
  - action: unzip
    src: ./tmp/ND_Nitro.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Status/releases/latest/download/ND_Status.zip
    path: ./tmp/ND_Status.zip
  - action: unzip
    src: ./tmp/ND_Status.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Banking/releases/latest/download/ND_Banking.zip
    path: ./tmp/ND_Banking.zip
  - action: unzip
    src: ./tmp/ND_Banking.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_MDT/releases/latest/download/ND_MDT.zip
    path: ./tmp/ND_MDT.zip
  - action: unzip
    src: ./tmp/ND_MDT.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Police/releases/latest/download/ND_Police.zip
    path: ./tmp/ND_Police.zip
  - action: unzip
    src: ./tmp/ND_Police.zip
    dest: ./resources/[scripts]

  - action: download_file
    url: https://github.com/ND-Framework/ND_Ambulance/releases/latest/download/ND_Ambulance.zip
    path: ./tmp/ND_Ambulance.zip
  - action: unzip
    src: ./tmp/ND_Ambulance.zip
    dest: ./resources/[scripts]

  - action: download_github
    src: https://github.com/OmesDev/vi-hud
    ref: main
    dest: ./resources/[standalone]/vi-hud

  - action: download_file
    url: https://github.com/JemmaSinclair/DriveV_Fivem_port/releases/download/7.4/DriveV.zip
    path: ./tmp/DriveV.zip
  - action: unzip
    src: ./tmp/DriveV.zip
    dest: ./tmp/DriveV-unpack
  - action: move_path
    src: ./tmp/DriveV-unpack/DriveV
    dest: ./resources/[standalone]/DriveV

  - action: download_github
    src: https://github.com/Weilher420/InversePower_FiveM_Port
    ref: main
    subpath: InversePower
    dest: ./resources/[standalone]/InversePower

  - action: download_file
    url: {vmenu_zip}
    path: ./tmp/vMenu.zip
  - action: unzip
    src: ./tmp/vMenu.zip
    dest: ./resources/vMenu.Enhanced

  - action: download_file
    url: https://github.com/TomGrobbe/vMenu/releases/download/enhanced-v1.0.23/txadmin-files.zip
    path: ./tmp/vmenu-txadmin-files.zip
  - action: unzip
    src: ./tmp/vmenu-txadmin-files.zip
    dest: ./tmp/vmenu-txadmin-files
  - action: move_path
    src: ./tmp/vmenu-txadmin-files/txadmin-vmenu-enhanced-permissions.cfg
    dest: ./resources/vMenu.Enhanced/config/permissions.cfg
    overwrite: true
  - action: move_path
    src: ./tmp/vmenu-txadmin-files/txadmin-vmenu-enhanced-configuration.cfg
    dest: ./resources/vMenu.Enhanced/config/configuration.cfg
    overwrite: true
"""


def patch_tasks(include_shared_cfgs: bool = True) -> str:
    ox_items_search = "\t['scrapmetal'] = {\n\t\tlabel = 'Scrap Metal',\n\t\tweight = 80,\n\t},\n}\n"
    ox_items_replace = (RECIPE / "patches" / "ox_inventory_drink_items.lua").read_text(encoding="utf-8")
    shared = ""
    if include_shared_cfgs:
        shared = (
            write_file_task("./ndcore.cfg", RECIPE / "ndcore.cfg")
            + write_file_task("./inventory.cfg", RECIPE / "inventory.cfg")
            + write_file_task("./resources.cfg", RECIPE / "resources.cfg")
        )
    return (
        shared
        + write_file_task("./resources/[scripts]/ND_Status/config.lua", RECIPE / "patches" / "nd_status_config.lua")
        + write_file_task("./resources/[scripts]/ND_Ambulance/data/death.lua", RECIPE / "patches" / "nd_ambulance_death.lua")
        + write_file_task("./resources/[scripts]/ND_Characters/data/configuration.lua", RECIPE / "patches" / "nd_characters_configuration.lua")
        + write_file_task("./resources/[standalone]/vi-hud/config.lua", RECIPE / "patches" / "vi_hud_config.lua")
        + write_file_task("./resources/[standalone]/InversePower/config.lua", RECIPE / "patches" / "inversepower_drivev_config.lua")
        + write_file_task("./resources/[scripts]/npwd/config.json", RECIPE / "patches" / "npwd_config.json")
        + "  - action: replace_string\n"
        "    file: ./resources/[scripts]/ox_inventory/data/items.lua\n"
        "    mode: literal\n"
        "    search: |\n"
        + yaml_block(ox_items_search)
        + "    replace: |\n"
        + yaml_block(ox_items_replace)
        + """  - action: replace_string
    file: ./resources/[dependencies]/ox_lib/resource/interface/client/notify.lua
    mode: literal
    search: "function lib.notify(data)"
    replace: "function lib.notify(data) if GetResourceState('vi-hud') == 'started' and pcall(function() exports['vi-hud']:Notify(data) end) then return end"

  - action: connect_database

  - action: remove_path
    path: ./tmp
"""
    )


def write_legacy_recipe() -> None:
    chunks = [
        """$engine: 3
$onesync: "on"
$minFxVersion: 7290
name: ND-PvP
version: 0.1.403-beta
author: openlewa
description: ND_Core recipe with PvP loops, vi-hud, hospital respawn and in-place revive.

tasks:
  - action: download_github
    src: https://github.com/citizenfx/cfx-server-data
    ref: master
    subpath: resources
    dest: ./resources/[default]

""",
        shared_resource_tasks(LEGACY_VMENU_ZIP),
        """
  - action: download_file
    url: https://raw.githubusercontent.com/ND-Framework/txadmin-recipe/main/logo.png
    path: ./logo.png

  - action: ensure_dir
    path: ./resources/[nd-pvp]

  - action: remove_path
    path: ./resources/[standalone]/vi-hud/ox_inventory
""",
        write_file_task("./server.cfg", RECIPE / "server.cfg"),
        write_file_task("./ndcore.cfg", RECIPE / "ndcore.cfg"),
        write_file_task("./inventory.cfg", RECIPE / "inventory.cfg"),
        write_file_task("./resources.cfg", RECIPE / "resources.cfg"),
        write_file_task("./permissions.cfg", RECIPE / "permissions.cfg"),
        patch_tasks(include_shared_cfgs=False),
    ]
    (RECIPE / "nd-pvp.yaml").write_text("".join(chunks), encoding="utf-8")
    print("wrote", RECIPE / "nd-pvp.yaml")


def write_enhanced_recipe() -> None:
    chunks = [
        """$engine: 3
name: ND-PvP Enhanced
version: 0.1.403-beta
author: openlewa
description: ND_Core recipe for FiveM for GTAV Enhanced, with PvP loops, vi-hud, hospital respawn and in-place revive.

tasks:
  - action: download_github
    src: https://github.com/citizenfx/cfx-server-data
    ref: master
    subpath: resources
    dest: ./tmp/cfx

  - action: ensure_dir
    path: ./resources

  - action: move_path
    src: ./tmp/cfx/[gamemodes]/basic-gamemode/
    dest: ./resources/basic-gamemode/

  - action: move_path
    src: ./tmp/cfx/[managers]/mapmanager/
    dest: ./resources/mapmanager/

  - action: move_path
    src: ./tmp/cfx/[managers]/spawnmanager/
    dest: ./resources/spawnmanager/

""",
        shared_resource_tasks(ENHANCED_VMENU_ZIP),
        """
  - action: ensure_dir
    path: ./resources/[nd-pvp]

  - action: remove_path
    path: ./resources/[standalone]/vi-hud/ox_inventory
""",
        write_file_task("./server.cfg", RECIPE / "server.enhanced.cfg"),
        write_file_task("./permissions.cfg", RECIPE / "permissions.enhanced.cfg"),
        patch_tasks(),
    ]
    (RECIPE / "nd-pvp-enhanced.yaml").write_text("".join(chunks), encoding="utf-8")
    print("wrote", RECIPE / "nd-pvp-enhanced.yaml")


def main() -> None:
    write_legacy_recipe()
    write_enhanced_recipe()


if __name__ == "__main__":
    main()
