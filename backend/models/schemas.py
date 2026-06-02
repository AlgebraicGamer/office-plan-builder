"""
The Five Cards — the shared data contract for Office Plan Builder.

These models are the rulebook described in the Team Reference Sheet. Every
field name here matches the sheet exactly (same spelling, same wording) so the
frontend and backend always agree on what is being passed around.

Card 1 — The Order          (the screen  → the brain)
Card 2 — The Room Map       (the brain   → the screen)
Card 3 — The Shopping List  (the brain   → the product-finding step)
Card 4 — The Found Products (Tavily      → the screen)
Card 5 — The Receipt        (x402        → the screen)
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel


class Priority(str, Enum):
    """What matters most: price, speed, or quality."""

    PRICE = "price"
    SPEED = "speed"
    QUALITY = "quality"


# ── Card 1 — The Order ──────────────────────────────────────────────
# Passed from the screen the user fills in → to the brain.
class Order(BaseModel):
    room_width: float  # how wide the room is, in feet
    room_length: float  # how long the room is, in feet
    blueprint_image: Optional[str] = None  # link to an uploaded blueprint, or empty
    people_count: int  # how many people will work there
    wishes: str  # what they want, in plain words
    budget: Optional[float] = None  # the most they want to spend, or empty
    priority: Priority  # price, speed, or quality


# ── Card 2 — The Room Map ───────────────────────────────────────────
# Passed from the brain → to the screen, so it can draw the plan.
class PlacedItem(BaseModel):
    item: str  # what it is, e.g. "desk"
    x: float  # how many feet from the left wall
    y: float  # how many feet from the top wall
    width: float  # how wide the item is, in feet
    depth: float  # how deep the item is, in feet


class RoomMap(BaseModel):
    room_width: float  # same as the Order
    room_length: float  # same as the Order
    placed_items: List[PlacedItem]  # one entry per piece of furniture


# ── Card 3 — The Shopping List ──────────────────────────────────────
# Passed from the brain → to the product-finding step.
class ShoppingListItem(BaseModel):
    item: str  # name, e.g. "desk"
    quantity: int  # how many are needed


class ShoppingList(BaseModel):
    items: List[ShoppingListItem]


# ── Card 4 — The Found Products ─────────────────────────────────────
# Passed from the product-finding step (Tavily) → to the screen.
# For each item on the Shopping List, a list of 1–3 options.
class FoundProduct(BaseModel):
    item: str  # which shopping-list thing this is for
    name: str  # the product's name
    price: float  # the price in dollars
    store: str  # which shop it's from
    link: str  # clickable web address
    rating: Optional[float] = None  # star rating, if available
    ships_in_days: Optional[int] = None  # how fast it arrives, if available


class FoundProducts(BaseModel):
    products: List[FoundProduct]  # 1–3 options per shopping-list item


# ── Card 5 — The Receipt ────────────────────────────────────────────
# Passed from the payment step (x402) → to the screen.
class Receipt(BaseModel):
    fee_charged: float  # what the site charged for this plan, in dollars
    confirmation_code: str  # proof the payment went through
    total_spent: float  # running total this user has spent


# ── Request / response envelopes that carry the cards over HTTP ─────
class PlanResponse(BaseModel):
    """The brain's reply: a Room Map (Card 2) and a Shopping List (Card 3)."""

    room_map: RoomMap
    shopping_list: ShoppingList


class ProductsRequest(BaseModel):
    """Hand the Shopping List (Card 3) to the product-finding step."""

    shopping_list: ShoppingList
    priority: Priority = Priority.QUALITY
    budget: Optional[float] = None


class CheckoutRequest(BaseModel):
    """Ask the payment step (x402) to charge for this plan."""

    prior_total: float = 0.0  # running total this user has spent so far
