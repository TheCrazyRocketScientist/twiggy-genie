"""The single definition of "this dish is safe for this user".

Every path that shows or orders food (search, menu, add_to_cart,
preview_order, place_order) calls `block_reason`. Nothing here depends on
what a language model says.
"""

from dataclasses import dataclass
from typing import Optional

from app.constants import ALLERGENS

# diet -> veg_types it permits. Jain additionally requires jain_friendly.
DIET_ALLOWS = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


@dataclass(frozen=True)
class Block:
    code: str  # DIET_CONFLICT | ALLERGEN_CONFLICT
    message: str


def block_reason(dish, diet: str, allergens: list[str]) -> Optional[Block]:
    """None if the dish is allowed; otherwise why not. `dish` needs veg_type, jain_friendly, allergens, name."""
    if dish.veg_type not in DIET_ALLOWS[diet] or (diet == "jain" and not dish.jain_friendly):
        label = "not Jain-friendly" if diet == "jain" and dish.veg_type == "veg" else dish.veg_type
        return Block("DIET_CONFLICT", f"{dish.name} is {label}, which conflicts with your {diet} diet.")
    hit = sorted(set(dish.allergens) & set(allergens))
    if hit:
        return Block("ALLERGEN_CONFLICT", f"{dish.name} contains {', '.join(hit)}, which is in your allergen profile.")
    return None


def untracked_allergens(allergens: list[str]) -> list[str]:
    """Profile allergens the catalogue has no data for, so they cannot be checked."""
    return sorted(a for a in allergens if a not in ALLERGENS)
