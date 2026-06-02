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
import re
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
- Honor the wishes literally. They may ask for amenities (add them), more or
  fewer of something ("two meeting rooms", "lots of storage"), or to leave
  something out ("no coffee") — follow exactly what they say.
- Use snake_case item names like: desk, office_chair, monitor, meeting_table,
  whiteboard, coffee_machine, storage_cabinet, reception_desk, lounge_sofa,
  plant.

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


# How big each kind of furniture is (width, depth in feet) — used to draw it.
_FOOTPRINTS = {
    "desk": (5.0, 2.0),
    "office_chair": (2.0, 2.0),
    "monitor": (2.0, 0.5),
    "meeting_table": (6.0, 3.0),
    "whiteboard": (4.0, 0.5),
    "coffee_machine": (2.0, 2.0),
    "storage_cabinet": (3.0, 1.5),
    "reception_desk": (5.0, 2.5),
    "lounge_sofa": (5.0, 2.5),
    "plant": (1.5, 1.5),
}

# Words that name a quantity in the wishes ("two meeting rooms", "no coffee").
_NUMBER_WORDS = {
    "no": 0, "zero": 0, "without": 0, "not": 0,
    "a": 1, "an": 1, "one": 1, "single": 1,
    "two": 2, "couple": 2, "three": 3, "few": 3,
    "four": 4, "several": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
# Vague "a lot" words that mean "scale it up".
_MANY_WORDS = {"lots", "many", "plenty", "bunch", "loads", "tons", "multiple"}


def _amount(tokens: List[str], keywords: List[str], *, absent: int, mentioned: int, many: int) -> int:
    """Decide how many of one amenity the wishes ask for.

    Reading the few words just before the first matching keyword, returns:
      - ``absent``     when no keyword appears at all,
      - ``0``          when the keyword is negated ("no coffee corner"),
      - an exact count when a number precedes it ("two meeting rooms"),
      - ``many``       for vague large amounts ("lots of plants"),
      - ``mentioned``  when the keyword appears with no number ("a coffee bar").
    """
    for i, tok in enumerate(tokens):
        if any(tok == k or tok.startswith(k) for k in keywords):
            window = tokens[max(0, i - 3):i]
            if any(w in ("no", "zero", "without", "not") for w in window):
                return 0
            for w in reversed(window):
                if w in _MANY_WORDS:
                    return many
                if w.isdigit():
                    return max(0, int(w))
                if w in _NUMBER_WORDS:
                    return _NUMBER_WORDS[w]
            return mentioned
    return absent


def _intuitive_quantities(order: Order) -> List[ShoppingListItem]:
    """How many of each thing to buy — intuition, adjusted by the wishes.

    Staples scale with headcount (one desk, office_chair and monitor per person).
    Amenities are read from the free-text wishes: some are on by default unless
    turned off (meeting tables, whiteboards, coffee), others are added only when
    asked for (storage, reception, lounge, plants). Counts honor numbers and
    negations in the text, e.g. "two meeting rooms, no coffee, lots of plants".
    """
    people = max(order.people_count, 0)
    tokens = re.findall(r"[a-z0-9]+", order.wishes.lower())

    # Staples: one of each per person.
    quantities: List[tuple[str, int]] = [
        ("desk", people),
        ("office_chair", people),
        ("monitor", people),
    ]

    # Default-on amenities — present unless the wishes turn them off.
    meeting = _amount(
        tokens, ["meeting", "conference", "boardroom"],
        absent=max(1, math.ceil(people / 8)), mentioned=max(1, math.ceil(people / 8)),
        many=max(2, math.ceil(people / 4)),
    )
    whiteboard = _amount(
        tokens, ["whiteboard"],
        absent=meeting, mentioned=max(1, meeting), many=max(2, meeting),
    )
    coffee = _amount(
        tokens, ["coffee", "espresso", "barista", "kitchen"],
        absent=max(1, math.ceil(people / 20)), mentioned=max(1, math.ceil(people / 20)),
        many=max(2, math.ceil(people / 10)),
    )

    # Opt-in amenities — added only when the wishes ask for them.
    storage = _amount(
        tokens, ["storage", "cabinet", "shelf", "shelves", "shelving", "filing", "locker", "cupboard"],
        absent=0, mentioned=max(1, math.ceil(people / 4)), many=max(2, math.ceil(people / 3)),
    )
    reception = _amount(
        tokens, ["reception", "lobby", "welcome"],
        absent=0, mentioned=1, many=2,
    )
    lounge = _amount(
        tokens, ["lounge", "sofa", "couch", "breakout"],
        absent=0, mentioned=max(1, math.ceil(people / 12)), many=max(2, math.ceil(people / 6)),
    )
    plant = _amount(
        tokens, ["plant", "greenery", "foliage", "succulent"],
        absent=0, mentioned=max(2, math.ceil(people / 6)), many=max(4, math.ceil(people / 3)),
    )

    quantities += [
        ("reception_desk", reception),
        ("meeting_table", meeting),
        ("whiteboard", whiteboard),
        ("lounge_sofa", lounge),
        ("storage_cabinet", storage),
        ("coffee_machine", coffee),
        ("plant", plant),
    ]

    # Drop anything that came out as zero.
    return [ShoppingListItem(item=name, quantity=q) for name, q in quantities if q > 0]


# The order amenities are laid out in (and listed in the drawing).
_AMENITY_ORDER = [
    "reception_desk",
    "meeting_table",
    "whiteboard",
    "lounge_sofa",
    "storage_cabinet",
    "coffee_machine",
    "plant",
]


def _fallback_plan(order: Order) -> PlanResponse:
    """A simple, deterministic arrangement used when Claude is unavailable.

    The Shopping List comes from _intuitive_quantities (desks = people, amenities
    read from the wishes). The Room Map then draws those same items: desks in
    tidy rows from the top, then every amenity the wishes asked for flowing
    left-to-right through the open space below — so changing the wishes changes
    the picture, not just the counts.
    """
    width = order.room_width
    length = order.room_length

    quantities = _intuitive_quantities(order)
    qty = {q.item: q.quantity for q in quantities}

    placed: List[PlacedItem] = []

    # Desks (each with a chair tucked in front and a monitor) arranged in rows.
    desk_w, desk_d = _FOOTPRINTS["desk"]
    gap_x, gap_y = 1.0, 3.0  # space between desks and room for the chair/aisle
    per_row = max(1, int((width + gap_x) // (desk_w + gap_x)))

    desks_bottom = 1.0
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
        desks_bottom = max(desks_bottom, y + desk_d + 2.0)  # include the chair

    # Amenities flow left-to-right through the open space below the desks,
    # wrapping to a new row when they reach the right wall.
    x_cur = 1.0
    y_cur = round(min(desks_bottom + 1.0, max(length - 4.0, 1.0)), 1)
    row_h = 0.0
    for item in _AMENITY_ORDER:
        w, d = _FOOTPRINTS[item]
        for _ in range(qty.get(item, 0)):
            if x_cur + w > max(width - 1.0, 1.0 + w):
                x_cur = 1.0
                y_cur = round(y_cur + row_h + 1.0, 1)
                row_h = 0.0
            y_draw = round(min(y_cur, max(length - d, 0.0)), 1)
            placed.append(PlacedItem(item=item, x=round(x_cur, 1), y=y_draw, width=w, depth=d))
            x_cur += w + 1.0
            row_h = max(row_h, d)

    room_map = RoomMap(room_width=width, room_length=length, placed_items=placed)
    return PlanResponse(room_map=room_map, shopping_list=ShoppingList(items=quantities))
