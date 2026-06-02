"""
The brain — turns Card 1 (The Order) into Card 2 (The Room Map) and
Card 3 (The Shopping List).

Given the room size, how many people will work there, and their wishes, the
brain arranges furniture inside the room (positions every piece without letting
them overlap the walls) and counts up how many of each thing to buy.

It asks Claude to do the arranging. If no ANTHROPIC_API_KEY is configured (or
the call fails), it falls back to a simple deterministic grid layout so the app
still produces a valid Room Map and Shopping List.
"""

import json
import math
import os
from typing import List

import anthropic

from models.schemas import (
    Order,
    PlacedItem,
    PlanResponse,
    RoomMap,
    ShoppingList,
    ShoppingListItem,
)

SYSTEM_PROMPT = """You are an office space planner. You are given a room (its
width and length in feet), how many people will work there, what the customer
wishes for, and what they care about most (price, speed, or quality).

Your job is to arrange furniture inside the room and produce two things:
1. placed_items — every piece of furniture, positioned so it fits inside the
   room and pieces do not overlap each other.
2. shopping_list — how many of each KIND of thing to buy.

Rules:
- The room spans x from 0 to room_width and y from 0 to room_length (feet).
- For each placed item: x + width <= room_width and y + depth <= room_length.
- Default to as many desks as there are people: give every person a desk, an
  office_chair, and a monitor.
- For shared items, pick sensible quantities by intuition: about one
  meeting_table per 8 people (each paired with a whiteboard) and about one
  coffee_machine per 20 people, adjusting up or down for the wishes.
- Honor the wishes (e.g. meeting areas -> meeting_table + whiteboard,
  coffee corner -> coffee_machine).
- Use snake_case item names like: desk, office_chair, monitor, meeting_table,
  whiteboard, coffee_machine.

Respond with ONLY valid JSON in exactly this shape:
{
  "placed_items": [
    {"item": "desk", "x": 3, "y": 4, "width": 5, "depth": 2}
  ],
  "shopping_list": [
    {"item": "desk", "quantity": 12}
  ]
}
"""


def _strip_code_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


async def build_plan(order: Order) -> PlanResponse:
    """Card 1 → (Card 2, Card 3)."""
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            return _from_claude(order)
        except Exception as e:  # pragma: no cover - network/parse safety net
            print(f"Brain: Claude planning failed ({e}); using fallback layout.")
    return _fallback_plan(order)


def _from_claude(order: Order) -> PlanResponse:
    client = anthropic.Anthropic()
    user_message = (
        f"room_width: {order.room_width}\n"
        f"room_length: {order.room_length}\n"
        f"people_count: {order.people_count}\n"
        f"wishes: {order.wishes}\n"
        f"priority: {order.priority.value}\n\n"
        "Arrange the furniture and produce the JSON."
    )

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    data = json.loads(_strip_code_fences(response.content[0].text))

    placed_items = [PlacedItem(**p) for p in data["placed_items"]]
    shopping_list = [ShoppingListItem(**s) for s in data["shopping_list"]]

    room_map = RoomMap(
        room_width=order.room_width,
        room_length=order.room_length,
        placed_items=placed_items,
    )
    return PlanResponse(
        room_map=room_map,
        shopping_list=ShoppingList(items=shopping_list),
    )


def _intuitive_quantities(order: Order) -> List[ShoppingListItem]:
    """How many of each thing to buy, by simple intuition.

    The default is one desk, one office_chair and one monitor per person. Shared
    items are sized to the headcount and nudged by the wishes:
      - meeting tables: about one per 8 people (at least 1)
      - whiteboards:    one per meeting table
      - coffee machines: about one per 20 people (at least 1)
    """
    people = max(order.people_count, 0)
    wishes = order.wishes.lower()

    # One of each per person.
    quantities: List[tuple[str, int]] = [
        ("desk", people),
        ("office_chair", people),
        ("monitor", people),
    ]

    # Meeting tables — ~one per 8 people, honoring an explicit count in the wishes.
    meeting_tables = max(1, math.ceil(people / 8))
    if "two" in wishes and "meeting" in wishes:
        meeting_tables = max(meeting_tables, 2)
    quantities.append(("meeting_table", meeting_tables))
    quantities.append(("whiteboard", meeting_tables))  # one whiteboard per table

    # Coffee machines — ~one per 20 people.
    quantities.append(("coffee_machine", max(1, math.ceil(people / 20))))

    # Drop anything that came out as zero (e.g. an order with zero people).
    return [ShoppingListItem(item=name, quantity=q) for name, q in quantities if q > 0]


def _fallback_plan(order: Order) -> PlanResponse:
    """A simple, deterministic arrangement used when Claude is unavailable.

    The Shopping List comes from _intuitive_quantities (desks = people, shared
    items by intuition). The Room Map then places those same items in tidy rows
    for the drawing — best effort: if the room is too small to draw every desk,
    the picture stops early but the Shopping List still counts them all.
    """
    width = order.room_width
    length = order.room_length

    quantities = _intuitive_quantities(order)
    qty = {q.item: q.quantity for q in quantities}

    placed: List[PlacedItem] = []

    # Desks (each with a chair tucked in front and a monitor) arranged in rows.
    desk_w, desk_d = 5.0, 2.0
    gap_x, gap_y = 1.0, 3.0  # space between desks and room for the chair/aisle
    per_row = max(1, int((width + gap_x) // (desk_w + gap_x)))

    for i in range(qty.get("desk", 0)):
        row, col = divmod(i, per_row)
        x = 1.0 + col * (desk_w + gap_x)
        y = 1.0 + row * (desk_d + gap_y)
        if y + desk_d > length:
            break  # out of room to draw more; the Shopping List still counts them
        placed.append(PlacedItem(item="desk", x=round(x, 1), y=round(y, 1), width=desk_w, depth=desk_d))
        placed.append(
            PlacedItem(item="office_chair", x=round(x + 1.5, 1), y=round(y + desk_d, 1), width=2.0, depth=2.0)
        )
        placed.append(PlacedItem(item="monitor", x=round(x + 1.5, 1), y=round(y, 1), width=2.0, depth=0.5))

    # Meeting areas — a table with a whiteboard above it, along the right wall.
    mx = max(0.0, width - 8.0)
    for m in range(qty.get("meeting_table", 0)):
        my = min(max(length - 4.0, 0.0), 6.0 + m * 5.0)
        placed.append(PlacedItem(item="meeting_table", x=round(mx, 1), y=round(my, 1), width=6.0, depth=3.0))
        placed.append(
            PlacedItem(item="whiteboard", x=round(mx, 1), y=round(max(my - 1.0, 0.0), 1), width=4.0, depth=0.5)
        )

    # Coffee corner(s) along the bottom wall.
    coffee_y = round(max(length - 4.0, 0.0), 1)
    for c in range(qty.get("coffee_machine", 0)):
        placed.append(PlacedItem(item="coffee_machine", x=round(2.0 + c * 3.0, 1), y=coffee_y, width=2.0, depth=2.0))

    room_map = RoomMap(room_width=width, room_length=length, placed_items=placed)
    return PlanResponse(room_map=room_map, shopping_list=ShoppingList(items=quantities))
