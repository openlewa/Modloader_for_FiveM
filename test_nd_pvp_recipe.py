#!/usr/bin/env python3
"""Validate the ND-PvP txAdmin recipe, notices, and gameplay rules."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

from nd_pvp_rules import (
    can_pay,
    consumable_effect,
    death_action,
    deduct_cost,
    freedomstrike_reward,
    gasmask_ignores_smoke,
    hotzone_combat_log_penalty,
    hotzone_crate_count,
    hotzone_leave_allowed,
    store_robbery_timer,
    tick_focus,
    wanted_escape_seconds,
    wanted_outer_respot,
    wanted_search_zone,
)

ROOT = Path(__file__).resolve().parents[1]
RECIPE_DIR = ROOT / "recipe"
PACK_DIR = ROOT / "nd-pvp" / "resources" / "[nd-pvp]"
NOTICES = ROOT / "third-party-notices.md"

ALLOWED_ACTIONS = {
    "download_github",
    "download_file",
    "unzip",
    "move_path",
    "copy_path",
    "remove_path",
    "ensure_dir",
    "write_file",
    "replace_string",
    "connect_database",
    "query_database",
    "load_vars",
}


def load_recipe(name: str = "nd-pvp.yaml") -> dict:
    path = RECIPE_DIR / name
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise AssertionError("recipe root must be a mapping")
    return data


class RuleTests(unittest.TestCase):
    def test_food_heals_without_hunger(self):
        effect = consumable_effect("burger")
        self.assertIsNotNone(effect)
        self.assertEqual(effect["kind"], "food")
        self.assertGreater(effect["heal"], 0)
        self.assertEqual(effect["hunger"], 0)
        self.assertEqual(effect["thirst"], 0)

    def test_drinks_fill_stamina_and_focus_without_auto_slowmo(self):
        for item in ("water", "sprunk", "coffee", "grapejuice"):
            effect = consumable_effect(item)
            self.assertIsNotNone(effect, item)
            self.assertEqual(effect["kind"], "drink")
            self.assertEqual(effect["stamina"], 100)
            self.assertEqual(effect["focus"], 100)
            self.assertFalse(effect["auto_slowmo"])
            self.assertEqual(effect["thirst"], 0)

    def test_alcohol_uses_nd_status_value(self):
        effect = consumable_effect("beer")
        self.assertEqual(effect["kind"], "alcohol")
        self.assertGreater(effect["alcohol"], 0)
        self.assertIsNone(consumable_effect("lockpick"))

    def test_focus_drains_on_use_then_recovers(self):
        value, active, recovering = tick_focus(100, True, 2.0, False)
        self.assertTrue(active)
        self.assertLess(value, 100)
        value, active, recovering = tick_focus(1, True, 1.0, False)
        self.assertEqual(value, 0)
        self.assertFalse(active)
        self.assertTrue(recovering)
        value, active, recovering = tick_focus(0, False, 4.0, True)
        self.assertGreater(value, 0)
        self.assertFalse(active)
        self.assertTrue(recovering)

    def test_unknown_item_has_no_effect(self):
        self.assertIsNone(consumable_effect("lockpick"))

    def test_revive_keeps_items_at_death_location(self):
        action = death_action("revive")
        self.assertEqual(action["cost"], 50)
        self.assertTrue(action["keep_items"])
        self.assertFalse(action["drop_inventory"])
        self.assertEqual(action["destination"], "death_location")
        self.assertFalse(action["needs_ambulance"])

    def test_respawn_goes_to_hospital_and_drops(self):
        action = death_action("respawn")
        self.assertEqual(action["cost"], 15)
        self.assertFalse(action["keep_items"])
        self.assertTrue(action["drop_inventory"])
        self.assertEqual(action["destination"], "hospital")

    def test_payment_uses_cash_then_bank(self):
        self.assertTrue(can_pay(10, 10, 15))
        self.assertFalse(can_pay(5, 5, 15))
        cash, bank, deducted = deduct_cost(10, 20, 15)
        self.assertEqual((cash, bank, deducted), (0, 15, 15))

    def test_freedomstrike_pays_bank(self):
        reward = freedomstrike_reward()
        self.assertEqual(reward["account"], "bank")
        self.assertGreater(reward["amount"], 0)

    def test_wanted_escape_uses_base_game_unseen_times(self):
        self.assertEqual(wanted_escape_seconds(1), 30)
        self.assertEqual(wanted_escape_seconds(3), 60)
        self.assertEqual(wanted_escape_seconds(5), 90)

    def test_wanted_inner_and_outer_search_rules(self):
        self.assertEqual(wanted_escape_seconds(1, inside_inner=True), 60)
        self.assertEqual(wanted_escape_seconds(2, inside_inner=True), 80)
        self.assertEqual(wanted_escape_seconds(3, inside_inner=True), 100)
        self.assertEqual(wanted_escape_seconds(4, inside_inner=True), 150)
        self.assertEqual(wanted_escape_seconds(5, inside_inner=True), 180)
        self.assertEqual(wanted_search_zone(1, 217.5), "inner")
        self.assertEqual(wanted_search_zone(1, 217.6), "outer")
        self.assertTrue(wanted_outer_respot(3.0))
        self.assertFalse(wanted_outer_respot(3.1))

    def test_store_robbery_timer_shortens_on_violence(self):
        self.assertEqual(store_robbery_timer(False), 120)
        self.assertEqual(store_robbery_timer(True), 60)

    def test_gasmask_ignores_smoke_only_when_worn_inside_cloud(self):
        self.assertTrue(gasmask_ignores_smoke(True, True))
        self.assertFalse(gasmask_ignores_smoke(True, False))
        self.assertFalse(gasmask_ignores_smoke(False, True))

    def test_hotzone_loot_leave_and_combat_log_rules(self):
        self.assertEqual(hotzone_crate_count(15), 4)
        self.assertEqual(hotzone_crate_count(8), 2)
        self.assertTrue(hotzone_leave_allowed(0))
        self.assertEqual(hotzone_combat_log_penalty(True), 0)


class RecipeTests(unittest.TestCase):
    def test_recipe_file_exists_and_has_metadata(self):
        recipe = load_recipe()
        self.assertEqual(recipe.get("$engine"), 3)
        self.assertIn(recipe.get("$onesync"), ("on", True))
        self.assertTrue(recipe.get("name"))
        self.assertTrue(recipe.get("author"))
        self.assertIsInstance(recipe.get("tasks"), list)
        self.assertGreater(len(recipe["tasks"]), 10)

    def test_tasks_use_known_actions_and_download_targets(self):
        recipe = load_recipe()
        github_downloads = 0
        for index, task in enumerate(recipe["tasks"], start=1):
            self.assertIsInstance(task, dict, f"task {index} must be a mapping")
            action = task.get("action")
            self.assertIn(action, ALLOWED_ACTIONS, f"task {index} has unknown action {action}")
            if action == "download_file":
                self.assertTrue(task.get("url"), f"task {index} missing url")
                path = str(task.get("path") or "")
                self.assertTrue(path.startswith("./"), f"task {index} path must be relative")
                self.assertFalse(path.endswith("/"), f"task {index} path must be a file")
            if action == "download_github":
                github_downloads += 1
                self.assertTrue(task.get("src"), f"task {index} missing src")
                self.assertTrue(task.get("dest"), f"task {index} missing dest")
                self.assertTrue(task.get("ref"), f"task {index} should pin ref")
            if action == "write_file":
                self.assertTrue(task.get("file"), f"task {index} missing file")
                self.assertIn("data", task, f"task {index} missing data")
        self.assertGreaterEqual(github_downloads, 6)

    def test_recipe_includes_nd_stack_vihud_and_pvp_pack(self):
        text = (RECIPE_DIR / "nd-pvp.yaml").read_text(encoding="utf-8")
        for needle in (
            "ND_Core",
            "ox_inventory",
            "ox_lib",
            "ND_Ambulance",
            "ND_Status",
            "vi-hud",
            "[nd-pvp]",
            "npwd",
            "npwd_stats",
            "ox_inventory/data/items.lua",
            "grapejuice",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("pvp-dual-weaponwheel", text)
        self.assertNotIn("lemon-revive", text)
        self.assertNotIn("qbx_core", text)

    def test_legacy_recipe_keeps_legacy_vmenu_and_gamebuild(self):
        text = (RECIPE_DIR / "nd-pvp.yaml").read_text(encoding="utf-8")
        server = (RECIPE_DIR / "server.cfg").read_text(encoding="utf-8")
        self.assertIn("vMenu-Enhanced-Legacy-v1.0.23.zip", text)
        self.assertNotIn("vMenu-Enhanced-v1.0.23.zip", text)
        self.assertIn("sv_enforceGameBuild 3095", server)
        self.assertIn("$minFxVersion: 7290", text)

    def test_recipes_download_drivev_and_inversepower(self):
        for name in ("nd-pvp.yaml", "nd-pvp-enhanced.yaml"):
            text = (RECIPE_DIR / name).read_text(encoding="utf-8")
            self.assertIn("JemmaSinclair/DriveV_Fivem_port/releases/download/7.4/DriveV.zip", text)
            self.assertIn("Weilher420/InversePower_FiveM_Port", text)
            self.assertIn("resources/[standalone]/DriveV", text)
            self.assertIn("resources/[standalone]/InversePower", text)
            self.assertNotIn("CombatTweaksNG.asi", text)

    def test_cfg_files_exist_and_match_nd_pvp_rules(self):
        server = (RECIPE_DIR / "server.cfg").read_text(encoding="utf-8")
        inventory = (RECIPE_DIR / "inventory.cfg").read_text(encoding="utf-8")
        resources = (RECIPE_DIR / "resources.cfg").read_text(encoding="utf-8")
        ndcore = (RECIPE_DIR / "ndcore.cfg").read_text(encoding="utf-8")

        self.assertIn("{{svLicense}}", server)
        self.assertIn("{{dbConnectionString}}", server)
        self.assertIn("exec ndcore.cfg", server)
        self.assertIn("exec inventory.cfg", server)
        self.assertIn("exec resources.cfg", server)
        self.assertIn('set npwd:framework ndcore', server)
        self.assertNotIn("secrets.cfg", server)

        self.assertIn('setr inventory:framework "nd"', inventory)
        self.assertIn("setr inventory:weaponWheelOverride false", inventory)

        self.assertIn("ensure ND_Core", resources)
        self.assertIn("ensure vi-hud", resources)
        self.assertIn("ensure InversePower", resources)
        self.assertIn("ensure DriveV", resources)
        self.assertIn("ensure [nd-pvp]", resources)
        self.assertLess(resources.find("ensure InversePower"), resources.find("ensure DriveV"))
        self.assertLess(resources.find("ensure DriveV"), resources.find("ensure [nd-pvp]"))
        self.assertLess(resources.find("ensure ND_Core"), resources.find("ensure vi-hud"))
        self.assertLess(resources.find("ensure ox_inventory"), resources.find("ensure vi-hud"))
        self.assertIn("ensure npwd_lostube", resources)
        self.assertIn("ensure npwd_stats", resources)
        lostube_at = resources.find("ensure npwd_lostube")
        ranks_at = resources.find("ensure npwd_stats")
        npwd_at = resources.find("\nensure npwd\n")
        self.assertGreaterEqual(npwd_at, 0)
        self.assertLess(lostube_at, npwd_at)
        self.assertLess(ranks_at, npwd_at)
        self.assertNotIn("pvp-dual-weaponwheel", resources)
        self.assertNotIn("qbx_core", resources)

        self.assertIn("core:groups", ndcore)
        self.assertNotIn("discordBotToken", ndcore.lower().replace(" ", ""))

    def test_custom_pack_contains_required_resources_only(self):
        required = {
            "nd-pvp-bridge",
            "nd-pvp-revive",
            "nd-pvp-consumables",
            "nd-pvp-vihud",
            "pvp-deathdrop",
            "pvp-freedomstrike-crypto",
            "pvp-vehicle-inventory",
            "npwd_lostube",
            "pvp-wanted-search",
            "pvp-store-robbery",
            "pvp-gasmask-smoke",
            "pvp-combat-hotzones-loot",
            "pvp-combat-hotzones-Enemies",
            "pvp-atv-dismount",
            "pvp-roadblocks",
            "pvp-swat-response",
            "npwd_stats",
            "pvp-fitness",
            "pvp-lung-capacity",
            "pvp-police-taser",
        }
        present = {path.name for path in PACK_DIR.iterdir() if path.is_dir()}
        missing = required - present
        self.assertFalse(missing, f"missing resources: {sorted(missing)}")
        self.assertNotIn("pvp-dual-weaponwheel", present)
        self.assertNotIn("lemon-revive", present)
        self.assertNotIn("qb-no-needs (This does not work)", present)

    def test_custom_lua_has_no_qbx_or_qbcore_hooks(self):
        leftovers = []
        for path in PACK_DIR.rglob("*.lua"):
            text = path.read_text(encoding="utf-8")
            if re.search(r"qbx_core|qbx_vehicles|qbx_medical|QBCore|qb-core", text):
                leftovers.append(str(path.relative_to(ROOT)))
        self.assertEqual(leftovers, [])

    def test_revive_and_consumable_lua_match_rules(self):
        revive = (PACK_DIR / "nd-pvp-revive" / "config.lua").read_text(encoding="utf-8")
        consumables = (PACK_DIR / "nd-pvp-consumables" / "config.lua").read_text(encoding="utf-8")
        freedom = (PACK_DIR / "pvp-freedomstrike-crypto" / "config.lua").read_text(encoding="utf-8")
        deathdrop = (PACK_DIR / "pvp-deathdrop" / "server.lua").read_text(encoding="utf-8")

        self.assertIn("RespawnCost = 15", revive)
        self.assertIn("ReviveCost = 50", revive)
        self.assertIn("burger", consumables)
        self.assertIn("water", consumables)
        self.assertIn("coffee", consumables)
        self.assertIn("grapejuice", consumables)
        self.assertIn("beer", consumables)
        self.assertIn("FocusKey", consumables)
        consumable_client = (PACK_DIR / "nd-pvp-consumables" / "client.lua").read_text(encoding="utf-8")
        self.assertIn("lib.addKeybind", consumable_client)
        self.assertNotIn("applyWater", consumable_client)
        self.assertIn("RewardAccount = 'bank'", freedom)
        self.assertIn("CreateDeathDrop", deathdrop)
        self.assertNotIn("baseevents:onPlayerDied", deathdrop)

        search = (PACK_DIR / "pvp-wanted-search" / "config.lua").read_text(encoding="utf-8")
        robbery = (PACK_DIR / "pvp-store-robbery" / "config.lua").read_text(encoding="utf-8")
        gasmask = (PACK_DIR / "pvp-gasmask-smoke" / "client.lua").read_text(encoding="utf-8")
        inverse = (RECIPE_DIR / "patches" / "inversepower_drivev_config.lua").read_text(encoding="utf-8")
        self.assertIn("OuterEscapeSeconds", search)
        self.assertIn("InnerEscapeSeconds", search)
        self.assertIn("[1] = 30", search)
        self.assertIn("[5] = 90", search)
        self.assertIn("[1] = 60", search)
        self.assertIn("[5] = 180", search)
        self.assertIn("OuterRespotMetres = 3.0", search)
        self.assertIn("PoliceResponseSeconds = 120", robbery)
        self.assertIn("SilentAlarmSeconds = 60", robbery)
        self.assertIn("pvp-smokegrenades", gasmask)
        self.assertIn("AngleEnd = 15", inverse)
        self.assertIn("SpeedStartTorqueMod = 2.0", inverse)

        zones = (PACK_DIR / "pvp-zones" / "config.lua").read_text(encoding="utf-8")
        hotzone = (PACK_DIR / "pvp-combat-hotzones" / "server.lua").read_text(encoding="utf-8")
        loot = (PACK_DIR / "pvp-combat-hotzones-loot" / "config.lua").read_text(encoding="utf-8")
        enemies = (PACK_DIR / "pvp-combat-hotzones-Enemies" / "config.lua").read_text(encoding="utf-8")
        robbery_client = (PACK_DIR / "pvp-store-robbery" / "client.lua").read_text(encoding="utf-8")
        search_cfg = (PACK_DIR / "pvp-wanted-search" / "config.lua").read_text(encoding="utf-8")
        self.assertEqual(zones.count("gang_attack_"), 50)
        self.assertIn("hot_airport", zones)
        self.assertNotIn("Verlassen erst nach", hotzone)
        self.assertNotIn("hotzone-combat-log", hotzone)
        self.assertIn("CashPerCrate = 50", loot)
        self.assertIn("WEAPON_COMBATMG", loot)
        self.assertIn("WEAPON_CARBINERIFLE", loot)
        self.assertIn("burger", loot)
        self.assertIn("MerryweatherModels", enemies)
        self.assertIn("HelperModels", enemies)
        self.assertIn("dispatchPoliceToStore", robbery_client)
        self.assertIn("EnableSearchHints = false", search_cfg)

        ranks_manifest = (PACK_DIR / "npwd_stats" / "fxmanifest.lua").read_text(encoding="utf-8")
        ranks_client = (PACK_DIR / "npwd_stats" / "client" / "client.lua").read_text(encoding="utf-8")
        npwd_cfg = (RECIPE_DIR / "patches" / "npwd_config.json").read_text(encoding="utf-8")
        self.assertIn("nui_callback_strict_mode 'false'", ranks_manifest)
        self.assertIn("pvp_stats:server:getLeaderboard", ranks_client)
        self.assertIn("pvp_stats:server:getPlayerStats", ranks_client)
        self.assertIn("npwd_stats", npwd_cfg)

        ranks_app = (PACK_DIR / "npwd_stats" / "src" / "App.tsx").read_text(encoding="utf-8")
        killfeed_client = (PACK_DIR / "pvp-killfeed-stats" / "client.lua").read_text(encoding="utf-8")
        for label in ("Kills", "Tode", "Assists", "Kopfschüsse", "Trefferquote"):
            self.assertIn(label, ranks_app)
            self.assertIn(label, killfeed_client)
        self.assertNotIn("K:", ranks_app)
        self.assertNotIn("ACC:", ranks_app)
        self.assertNotIn("K:%d", killfeed_client)
        self.assertNotIn("ACC:%s", killfeed_client)

        lung_cfg = (PACK_DIR / "pvp-lung-capacity" / "config.lua").read_text(encoding="utf-8")
        lung_client = (PACK_DIR / "pvp-lung-capacity" / "client.lua").read_text(encoding="utf-8")
        lung_server = (PACK_DIR / "pvp-lung-capacity" / "server.lua").read_text(encoding="utf-8")
        self.assertIn("StartSeconds", lung_cfg)
        self.assertIn("MaxSeconds = 80", lung_cfg)
        self.assertIn("UnlockEverySeconds", lung_cfg)
        self.assertIn("SetPedMaxTimeUnderwater", lung_client)
        self.assertIn("GetPlayerUnderwaterTimeRemaining", lung_client)
        self.assertIn("IsPedSwimmingUnderWater", lung_client)
        self.assertIn("Lungenvolumen", lung_client)
        self.assertIn("Luft:", lung_client)
        self.assertIn("pvp_lung_capacity", lung_server)

        taser_cfg = (PACK_DIR / "pvp-police-taser" / "config.lua").read_text(encoding="utf-8")
        taser_client = (PACK_DIR / "pvp-police-taser" / "client.lua").read_text(encoding="utf-8")
        self.assertIn("MaxWantedLevel = 2", taser_cfg)
        self.assertIn("WEAPON_STUNGUN", taser_client)
        self.assertIn("playerIsOnFoot", taser_client)
        self.assertIn("GetPlayerWantedLevel", taser_client)
        self.assertIn("SetPedCanSwitchWeapon", taser_client)
        self.assertIn("GetPedType(ped) == 6", taser_client)
        self.assertIn("MinLaterDamage = 66", taser_cfg)
        self.assertIn("MaxLaterDamage = 100", taser_cfg)
        self.assertIn("SetWeaponDamageModifierThisFrame", taser_client)
        self.assertIn("GetWeaponDamage", taser_client)
        self.assertIn("HasPedBeenDamagedByWeapon", taser_client)
        self.assertIn("ClearPedLastWeaponDamage", taser_client)
        self.assertIn("math.random", taser_client)
        self.assertIn("SetWeaponDamageModifier(taserHash, 1.0)", taser_client)
        self.assertIn("stars <= 0", taser_client)
        self.assertIn("resetTaserDamage", taser_client)

    def test_stats_app_and_fitness_rules(self):
        stats_dir = PACK_DIR / "npwd_stats"
        self.assertTrue(stats_dir.is_dir())
        self.assertFalse((PACK_DIR / "npwd_pvp_ranks").exists())

        app = (stats_dir / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn(">Stats<", app)
        self.assertIn("Fitness", app)
        self.assertIn("Hotzones Stats", app)
        self.assertIn("Laufen", app)
        self.assertIn("Fahren", app)
        self.assertIn("Schießen", app)
        self.assertIn("Schwimmen", app)
        self.assertIn("Lungenvolumen", app)
        self.assertIn("Tägliche Ziele", app)
        self.assertIn("Werte konnten nicht geladen werden.", app)
        self.assertIn("1000 m", app)
        self.assertIn("50 m", app)
        for label in ("Kills", "Tode", "Assists", "Kopfschüsse", "Trefferquote"):
            self.assertIn(label, app)

        fitness_cfg = (PACK_DIR / "pvp-fitness" / "config.lua").read_text(encoding="utf-8")
        self.assertIn("StartConstitution = 25", fitness_cfg)
        self.assertIn("MaxConstitution = 100", fitness_cfg)
        self.assertIn("GoalReward = 4", fitness_cfg)
        self.assertIn("RunMeters = 1000", fitness_cfg)
        self.assertIn("DriveMeters = 5000", fitness_cfg)
        self.assertIn("ShootHits = 40", fitness_cfg)
        self.assertIn("SwimMeters = 50", fitness_cfg)
        self.assertIn("DiveSeconds = 60", fitness_cfg)
        self.assertIn("MaxReportMeters = 80", fitness_cfg)
        self.assertIn("MaxReportHits = 4", fitness_cfg)
        self.assertIn("MaxReportDiveSeconds = 4", fitness_cfg)

        fitness_server = (PACK_DIR / "pvp-fitness" / "server.lua").read_text(encoding="utf-8")
        self.assertIn("Europe/Berlin", fitness_server)
        self.assertIn("pvp_fitness", fitness_server)
        self.assertIn("AddBonusSecond", fitness_server)
        self.assertIn("GetMaxSeconds", fitness_server)
        self.assertIn("< 80", fitness_server)
        self.assertIn("ClampConstitution", fitness_server)

        fitness_client = (PACK_DIR / "pvp-fitness" / "client.lua").read_text(encoding="utf-8")
        self.assertIn("SetSwimMultiplierForPlayer", fitness_client)
        self.assertIn("RestorePlayerStamina", fitness_client)
        self.assertIn("GetRecoilMultiplier", fitness_client)

        lung_server = (PACK_DIR / "pvp-lung-capacity" / "server.lua").read_text(encoding="utf-8")
        self.assertIn("exports('AddBonusSecond'", lung_server)
        self.assertIn("exports('GetMaxSeconds'", lung_server)
        self.assertIn("math.max(row.maxSeconds, maxFromDive(row.diveSeconds))", lung_server)

        balance = (PACK_DIR / "pvp-weapon-balance" / "client.lua").read_text(encoding="utf-8")
        self.assertIn("GetRecoilMultiplier", balance)
        self.assertIn("SetWeaponDamageModifierThisFrame(weapon, damageMultiplier)", balance)
        self.assertNotIn("SetWeaponDamageModifierThisFrame(weapon, damageMultiplier *", balance)

        for recipe_name in ("nd-pvp.yaml", "nd-pvp-enhanced.yaml"):
            recipe_text = (RECIPE_DIR / recipe_name).read_text(encoding="utf-8")
            self.assertIn("ensure npwd_stats", recipe_text)
            self.assertIn("ensure pvp-fitness", recipe_text)
            self.assertNotIn("npwd_pvp_ranks", recipe_text)

        resources = (RECIPE_DIR / "resources.cfg").read_text(encoding="utf-8")
        self.assertIn("ensure npwd_stats", resources)
        self.assertIn("ensure pvp-fitness", resources)
        self.assertNotIn("npwd_pvp_ranks", resources)
        self.assertLess(resources.find("ensure npwd_stats"), resources.find("\nensure npwd\n"))
        self.assertLess(resources.find("ensure pvp-fitness"), resources.find("ensure npwd_stats"))

        npwd_cfg = (RECIPE_DIR / "patches" / "npwd_config.json").read_text(encoding="utf-8")
        self.assertIn("npwd_stats", npwd_cfg)
        self.assertNotIn("npwd_pvp_ranks", npwd_cfg)

    def test_lua_files_parse(self):
        import subprocess

        failures = []
        for path in PACK_DIR.rglob("*.lua"):
            source = path.read_text(encoding="utf-8")
            # FiveM accepts `hash` literals; stock Lua does not.
            sanitized = __import__("re").sub(r"`[^`]*`", '"hash"', source)
            sanitized = sanitized.replace("+=", "=").replace("-=", "=").replace("*=", "=").replace("/=", "=")
            result = subprocess.run(
                ["lua", "-e", "assert(load(io.read('*a')))"],
                input=sanitized,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                failures.append(f"{path}: {result.stderr.strip()}")
        self.assertEqual(failures, [])


class EnhancedRecipeTests(unittest.TestCase):
    def test_enhanced_recipe_file_exists_and_has_metadata(self):
        recipe = load_recipe("nd-pvp-enhanced.yaml")
        self.assertEqual(recipe.get("$engine"), 3)
        self.assertNotIn("$minFxVersion", recipe)
        self.assertEqual(recipe.get("name"), "ND-PvP Enhanced")
        self.assertTrue(recipe.get("author"))
        self.assertIsInstance(recipe.get("tasks"), list)
        self.assertGreater(len(recipe["tasks"]), 10)

    def test_enhanced_tasks_use_known_actions(self):
        recipe = load_recipe("nd-pvp-enhanced.yaml")
        for index, task in enumerate(recipe["tasks"], start=1):
            self.assertIsInstance(task, dict, f"task {index} must be a mapping")
            action = task.get("action")
            self.assertIn(action, ALLOWED_ACTIONS, f"task {index} has unknown action {action}")
            if action == "download_file":
                self.assertTrue(task.get("url"), f"task {index} missing url")
                path = str(task.get("path") or "")
                self.assertTrue(path.startswith("./"), f"task {index} path must be relative")
                self.assertFalse(path.endswith("/"), f"task {index} path must be a file")
            if action == "write_file":
                self.assertTrue(task.get("file"), f"task {index} missing file")
                self.assertIn("data", task, f"task {index} missing data")

    def test_enhanced_recipe_uses_enhanced_vmenu_and_shared_stack(self):
        text = (RECIPE_DIR / "nd-pvp-enhanced.yaml").read_text(encoding="utf-8")
        for needle in (
            "ND_Core",
            "ox_inventory",
            "ox_lib",
            "ND_Ambulance",
            "ND_Status",
            "vi-hud",
            "[nd-pvp]",
            "npwd",
            "npwd_stats",
            "grapejuice",
            "vMenu-Enhanced-v1.0.23.zip",
            "mapmanager",
            "spawnmanager",
            "basic-gamemode",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("vMenu-Enhanced-Legacy-v1.0.23.zip", text)
        self.assertNotIn("pvp-dual-weaponwheel", text)
        self.assertNotIn("qbx_core", text)
        self.assertNotIn("sv_enforceGameBuild", text)
        self.assertNotIn("$minFxVersion", text)

    def test_enhanced_cfg_matches_cfx_server_rules(self):
        server = (RECIPE_DIR / "server.enhanced.cfg").read_text(encoding="utf-8")
        resources = (RECIPE_DIR / "resources.cfg").read_text(encoding="utf-8")
        permissions = (RECIPE_DIR / "permissions.enhanced.cfg").read_text(encoding="utf-8")

        self.assertIn("{{svLicense}}", server)
        self.assertIn("{{dbConnectionString}}", server)
        self.assertIn("{{serverEndpoints}}", server)
        self.assertIn("portal.cfx.re/servers", server)
        self.assertIn("voice_internal", server)
        self.assertIn("setr sv_mumble true", server)
        self.assertIn("set sv_syncTickRate 60", server)
        self.assertIn("ensure mapmanager", server)
        self.assertIn("ensure spawnmanager", server)
        self.assertIn("ensure basic-gamemode", server)
        self.assertIn("exec resources.cfg", server)
        self.assertIn("exec permissions.cfg", server)
        self.assertIn('set npwd:framework ndcore', server)
        self.assertNotIn("sv_enforceGameBuild", server)
        self.assertIsNone(re.search(r"(?m)^sv_hostname\b", server))
        self.assertIsNone(re.search(r"(?m)^sets sv_projectName\b", server))
        self.assertIsNone(re.search(r"(?m)^sets tags\b", server))
        self.assertIsNone(re.search(r"(?m)^sets locale\b", server))
        self.assertIsNone(re.search(r"(?m)^load_server_icon\b", server))
        self.assertNotIn("ensure chat", server)
        self.assertNotIn("ensure sessionmanager", server)
        self.assertNotIn("ensure hardcap", server)
        self.assertNotIn("secrets.cfg", server)

        self.assertIn("ensure ND_Core", resources)
        self.assertIn("ensure vi-hud", resources)
        self.assertIn("ensure [nd-pvp]", resources)
        self.assertIn("ensure vMenu.Enhanced", resources)

        self.assertIn('setr vMenu.Enhanced.KeyBindings.MenuToggleKey "F3"', permissions)
        self.assertIn("add_filesystem_permission vMenu.Enhanced write vMenu.Enhanced", permissions)

    def test_lostube_opts_out_of_enhanced_nui_strict_mode(self):
        manifest = (PACK_DIR / "npwd_lostube" / "fxmanifest.lua").read_text(encoding="utf-8")
        self.assertIn("nui_callback_strict_mode 'false'", manifest)

    def test_apply_script_selects_enhanced_permissions(self):
        script = (RECIPE_DIR / "apply-nd-pvp.sh").read_text(encoding="utf-8")
        self.assertIn("permissions.enhanced.cfg", script)
        self.assertIn("voice_internal", script)


class NoticesTests(unittest.TestCase):
    def test_third_party_notices_cover_credits_and_vihud_gpl(self):
        text = NOTICES.read_text(encoding="utf-8")
        for needle in (
            "ND_Core",
            "ox_inventory",
            "ox_lib",
            "NPWD",
            "pma-voice",
            "vMenu",
            "DriveV",
            "InversePower",
            "CombatTweaksNG",
            "PermissionToLand",
            "vi-hud",
            "GPL-3.0",
            "You're free to use, modify and redistribute it under the GPL-3.0",
            "escrow_ignore",
            "Keep it that way if you repackage vi-hud",
            "OmesDev",
            "Andyyy",
        ):
            self.assertIn(needle, text)


class RecipeInspectorTests(unittest.TestCase):
    def test_inspector_summarizes_legacy_and_enhanced_recipes(self):
        from inspect_nd_recipe import summarize_recipe_file

        legacy = summarize_recipe_file(RECIPE_DIR / "nd-pvp.yaml")
        enhanced = summarize_recipe_file(RECIPE_DIR / "nd-pvp-enhanced.yaml")
        self.assertEqual(legacy["name"], "ND-PvP")
        self.assertEqual(enhanced["name"], "ND-PvP Enhanced")
        self.assertEqual(legacy["engine"], 3)
        self.assertGreater(legacy["task_count"], 10)
        self.assertIn("download_github", legacy["actions"])
        self.assertIn("write_file", legacy["actions"])
        self.assertTrue(any("ND_Core" in item for item in legacy["downloads"]))
        self.assertTrue(any(path.endswith("server.cfg") for path in legacy["write_files"]))


class WebAppLicenseTests(unittest.TestCase):
    def test_webapp_exposes_licenses_dialog(self):
        html = (ROOT / "tools" / "mod_loader_WebApp.html").read_text(encoding="utf-8")
        self.assertIn('id="licensesBtn"', html)
        self.assertIn('id="licensesDialog"', html)
        self.assertIn("third-party-notices.md", html)
        self.assertIn("GPL-3.0", html)


if __name__ == "__main__":
    unittest.main()
