#!/usr/bin/env python3
"""Copy portable PvP resources into the ND pack and rewrite Qbox hooks."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "txData" / "Qbox.base" / "resources" / "[Qbox-Fast-Paced-PvP-Gameplay]"
DST = ROOT / "nd-pvp" / "resources" / "[nd-pvp]"

COPY = [
    "npwd_lostube",
    "player_detection",
    "pvp-combat-hotzones",
    "pvp-deathdrop",
    "pvp-freedomstrike-crypto",
    "pvp-killfeed-stats",
    "pvp-npc-retaliation",
    "pvp-police-vehicle-theft",
    "pvp-risk-reward",
    "pvp-shop-staff",
    "pvp-smokegrenades",
    "pvp-spawn-protection",
    "pvp-vehicle-inventory",
    "pvp-wanted-plus",
    "pvp-weapon-balance",
    "pvp-zones",
    "vehicle_limit",
]

SKIP_NAMES = {"node_modules", ".git"}


def copy_resource(name: str) -> None:
    src = SRC / name
    dst = DST / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns(*SKIP_NAMES, "*.map"),
    )


def rewrite_lua(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    original = text

    replacements = [
        ("exports.qbx_core:GetPlayer(src)", "exports['nd-pvp-bridge']:GetPlayer(src)"),
        ("exports.qbx_core:GetPlayer(partner)", "exports['nd-pvp-bridge']:GetPlayer(partner)"),
        ("exports.qbx_core:Notify(src, message, nType or 'inform')", "exports['nd-pvp-bridge']:Notify(src, message, nType or 'inform')"),
        ("exports.qbx_core:Notify(", "exports['nd-pvp-bridge']:Notify("),
        ("player.PlayerData.citizenid", "tostring(player.id)"),
        ("player.PlayerData.source", "player.source"),
        ("player.PlayerData.money.cash", "player.cash"),
        ("player.PlayerData.money.bank", "player.bank"),
        ("victimPlayer.PlayerData.citizenid", "tostring(victimPlayer.id)"),
        ("killerPlayer.PlayerData.citizenid", "tostring(killerPlayer.id)"),
        ("victimPlayer.PlayerData.money.cash", "victimPlayer.cash"),
        ("player.Functions.RemoveMoney('cash', take, reason)", "player.deductMoney('cash', take, reason)"),
        ("player.Functions.RemoveMoney('bank', take, reason)", "player.deductMoney('bank', take, reason)"),
        ("player.Functions.RemoveMoney('cash', cashTake, 'hotzone-combat-log')", "player.deductMoney('cash', cashTake, 'hotzone-combat-log')"),
        ("player.Functions.RemoveMoney('bank', bankTake, 'hotzone-combat-log')", "player.deductMoney('bank', bankTake, 'hotzone-combat-log')"),
        ("player.Functions.AddMoney('cash', share, 'hotzone-combat-log-reward')", "player.addMoney('cash', share, 'hotzone-combat-log-reward')"),
        ("killerPlayer.Functions.AddMoney('cash', reward, 'pvp-kill-reward')", "killerPlayer.addMoney('cash', reward, 'pvp-kill-reward')"),
        ("'qbx_core'", "'nd-pvp-bridge'"),
        ('"qbx_core"', '"nd-pvp-bridge"'),
        ("'qbx_vehicles'", "'ND_Core'"),
        ("QBCore:Server:PlayerLoaded", "ND:characterLoaded"),
        ("QBCore:Client:OnPlayerLoaded", "ND:characterLoaded"),
        ("qbx_medical:client:playerRevived", "nd-pvp-revive:client:revived"),
        ("qbx_medical:server:playerRespawned", "nd-pvp-revive:server:respawned"),
        ("lemon-revive:client:performAction", "nd-pvp-revive:client:performAction"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)

    if path.name == "fxmanifest.lua":
        text = text.replace("'qbx_core'", "'nd-pvp-bridge'")
        if "nd-pvp-bridge" not in text and path.parent.name not in {
            "npwd_lostube",
            "player_detection",
            "pvp-npc-retaliation",
            "pvp-shop-staff",
            "pvp-smokegrenades",
            "pvp-weapon-balance",
            "vehicle_limit",
            "pvp-wanted-plus",
            "pvp-zones",
        }:
            pass

    if text != original:
        path.write_text(text, encoding="utf-8")


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    for name in COPY:
        copy_resource(name)
        for lua in (DST / name).rglob("*.lua"):
            rewrite_lua(lua)
    print(f"copied {len(COPY)} resources into {DST}")


if __name__ == "__main__":
    main()
