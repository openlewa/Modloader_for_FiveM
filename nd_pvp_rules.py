"""Pure ND-PvP gameplay rules used by tests and mirrored in Lua resources."""

from __future__ import annotations

FOOD_ITEMS = {"burger", "testburger", "mustard"}
DRINK_ITEMS = {"water", "sprunk", "coffee", "grapejuice"}
ALCOHOL_ITEMS = {
    "beer": 15,
    "wine": 20,
    "whiskey": 25,
    "vodka": 30,
}

RESPAWN_COST = 15
REVIVE_COST = 50
FREEDOMSTRIKE_BANK_REWARD = 150
FOOD_HEAL = 25
WATER_STAMINA = 100
FOCUS_MAX = 100
FOCUS_DRAIN_PER_SECOND = 12.5
FOCUS_RECOVER_PER_SECOND = 5.0
FOCUS_TIMESCALE = 0.65


def consumable_effect(item_name: str) -> dict | None:
    name = str(item_name or "").lower()
    if name in FOOD_ITEMS:
        return {
            "kind": "food",
            "heal": FOOD_HEAL,
            "hunger": 0,
            "thirst": 0,
        }
    if name in DRINK_ITEMS:
        return {
            "kind": "drink",
            "stamina": WATER_STAMINA,
            "focus": FOCUS_MAX,
            "auto_slowmo": False,
            "hunger": 0,
            "thirst": 0,
        }
    if name in ALCOHOL_ITEMS:
        return {
            "kind": "alcohol",
            "alcohol": ALCOHOL_ITEMS[name],
            "hunger": 0,
            "thirst": 0,
        }
    return None


def tick_focus(value: float, active: bool, dt: float, recovering: bool) -> tuple[float, bool, bool]:
    """Return (value, active, recovering). Slow-mo only while active and value > 0."""
    value = max(0.0, min(float(FOCUS_MAX), float(value)))
    dt = max(0.0, float(dt))
    if active:
        value = max(0.0, value - FOCUS_DRAIN_PER_SECOND * dt)
        if value <= 0.0:
            return 0.0, False, True
        return value, True, False
    if recovering:
        value = min(float(FOCUS_MAX), value + FOCUS_RECOVER_PER_SECOND * dt)
        if value >= FOCUS_MAX:
            return float(FOCUS_MAX), False, False
        return value, False, True
    return value, False, False


def can_pay(cash: int, bank: int, cost: int) -> bool:
    return max(0, int(cash)) + max(0, int(bank)) >= int(cost)


def deduct_cost(cash: int, bank: int, cost: int) -> tuple[int, int, int]:
    """Take cash first, then bank. Returns (cash, bank, deducted)."""
    remaining = int(cost)
    cash = max(0, int(cash))
    bank = max(0, int(bank))
    take_cash = min(cash, remaining)
    cash -= take_cash
    remaining -= take_cash
    take_bank = min(bank, remaining)
    bank -= take_bank
    remaining -= take_bank
    return cash, bank, int(cost) - remaining


def death_action(action: str) -> dict:
    if action == "revive":
        return {
            "cost": REVIVE_COST,
            "keep_items": True,
            "drop_inventory": False,
            "destination": "death_location",
            "needs_ambulance": False,
        }
    if action == "respawn":
        return {
            "cost": RESPAWN_COST,
            "keep_items": False,
            "drop_inventory": True,
            "destination": "hospital",
            "needs_ambulance": False,
        }
    raise ValueError(f"unknown death action: {action}")


def freedomstrike_reward() -> dict:
    return {"account": "bank", "amount": FREEDOMSTRIKE_BANK_REWARD}


WANTED_ESCAPE_SECONDS = {1: 30, 2: 45, 3: 60, 4: 75, 5: 90}
STORE_POLICE_RESPONSE_SECONDS = 120
STORE_SILENT_ALARM_SECONDS = 60
STORE_RADIUS_METRES = 30.0


def wanted_escape_seconds(stars: int) -> int:
    stars = max(1, min(5, int(stars)))
    return WANTED_ESCAPE_SECONDS[stars]


def store_robbery_timer(violent: bool) -> int:
    return STORE_SILENT_ALARM_SECONDS if violent else STORE_POLICE_RESPONSE_SECONDS


def gasmask_ignores_smoke(wearing_gasmask: bool, inside_smoke: bool) -> bool:
    return bool(wearing_gasmask and inside_smoke)
