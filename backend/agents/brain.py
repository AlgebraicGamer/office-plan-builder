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
from collections import Counter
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
- Give every person a desk, an office_chair, and a monitor.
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


def _fallback_plan(order: Order) -> PlanResponse:
    """A simple, deterministic arrangement used when Claude is unavailable.

    Lays desks out in tidy rows, then adds the extras implied by the wishes.
    """
    width = order.room_width
    length = order.room_length
    people = max(order.people_count, 0)

    placed: List[PlacedItem] = []

    # Desks (each with a chair tucked in front) arranged in rows.
    desk_w, desk_d = 5.0, 2.0
    gap_x, gap_y = 1.0, 3.0  # space between desks and room for the chair/aisle
    per_row = max(1, int((width + gap_x) // (desk_w + gap_x)))

    for i in range(people):
        row, col = divmod(i, per_row)
        x = 1.0 + col * (desk_w + gap_x)
        y = 1.0 + row * (desk_d + gap_y)
        if y + desk_d > length:
            break
        placed.append(PlacedItem(item="desk", x=round(x, 1), y=round(y, 1), width=desk_w, depth=desk_d))
        placed.append(
            PlacedItem(item="office_chair", x=round(x + 1.5, 1), y=round(y + desk_d, 1), width=2.0, depth=2.0)
        )
        placed.append(PlacedItem(item="monitor", x=round(x + 1.5, 1), y=round(y, 1), width=2.0, depth=0.5))

    wishes = order.wishes.lower()

    # Meeting area(s).
    meeting_areas = 2 if ("two" in wishes and "meeting" in wishes) else (1 if "meeting" in wishes else 0)
    for m in range(meeting_areas):
        mx = max(0.0, width - 8.0)
        my = min(length - 4.0, 6.0 + m * 5.0)
        if my < 0:
            my = 0.0
        placed.append(PlacedItem(item="meeting_table", x=round(mx, 1), y=round(my, 1), width=6.0, depth=3.0))
        placed.append(PlacedItem(item="whiteboard", x=round(mx, 1), y=round(max(my - 1.0, 0.0), 1), width=4.0, depth=0.5))

    # Coffee corner.
    if "coffee" in wishes:
        placed.append(
            PlacedItem(item="coffee_machine", x=2.0, y=round(max(length - 4.0, 0.0), 1), width=2.0, depth=2.0)
        )

    # Shopping list = counts of each kind of placed item.
    counts = Counter(p.item for p in placed)
    items = [ShoppingListItem(item=name, quantity=qty) for name, qty in counts.items()]

    room_map = RoomMap(room_width=width, room_length=length, placed_items=placed)
    return PlanResponse(room_map=room_map, shopping_list=ShoppingList(items=items))
