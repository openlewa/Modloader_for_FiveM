"""Pure ND-PvP gameplay rules used by tests and mirrored in Lua resources."""

from __future__ import annotations

FOOD_ITEMS = {"burger", "testburger", "mustard"}
WATER_ITEMS = {"water", "sprunk"}

RESPAWN_COST = 15
REVIVE_COST = 50
FREEDOMSTRIKE_BANK_REWARD = 150
FOOD_HEAL = 25
WATER_STAMINA = 100
FOCUS_DURATION_MS = 8000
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
    if name in WATER_ITEMS:
        return {
            "kind": "water",
            "stamina": WATER_STAMINA,
            "focus_ms": FOCUS_DURATION_MS,
            "timescale": FOCUS_TIMESCALE,
            "hunger": 0,
            "thirst": 0,
        }
    return None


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
