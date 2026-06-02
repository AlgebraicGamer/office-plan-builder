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


# Largest item footprint (a meeting table is the widest; a desk cluster is the
# deepest). Grid cells are kept at least this big so neighbours never overlap.
_MAX_ITEM_W = 6.0
_MAX_ITEM_D = 4.0


def _place_unit(kind: str, cx: float, cy: float, width: float, length: float, placed: List[PlacedItem]) -> None:
    """Center one placement unit at (cx, cy), clamped inside the room.

    A desk is placed as a small cluster — the desk with its monitor on top and a
    chair tucked in front — so a "desk" stays one unit that never sits adjacent
    to another desk. Every other item is a single rectangle.
    """
    def put(item: str, w: float, d: float, ix: float, iy: float) -> None:
        ix = min(max(ix, 0.0), max(width - w, 0.0))
        iy = min(max(iy, 0.0), max(length - d, 0.0))
        placed.append(PlacedItem(item=item, x=round(ix, 1), y=round(iy, 1), width=w, depth=d))

    if kind == "desk":
        # Cluster bounding box: 5 wide x 4 deep (desk 2 + chair 2).
        left, top = cx - 2.5, cy - 2.0
        put("desk", 5.0, 2.0, left, top)
        put("monitor", 2.0, 0.5, left + 1.5, top)
        put("office_chair", 2.0, 2.0, left + 1.5, top + 2.0)
    else:
        w, d = _FOOTPRINTS[kind]
        put(kind, w, d, cx - w / 2, cy - d / 2)


def _fallback_plan(order: Order) -> PlanResponse:
    """A deterministic layout used when Claude is unavailable.

    Quantities come from _intuitive_quantities (desks = people, amenities from
    the wishes). Every item is then spread evenly across the room on a uniform
    grid — one item per cell — so furniture is distributed through the whole
    space, no two desks sit next to each other, and desks never overlap meeting
    tables. (Even distribution is the default; explicit wishes only change which
    items and how many.)
    """
    width = order.room_width
    length = order.room_length

    quantities = _intuitive_quantities(order)
    qty = {q.item: q.quantity for q in quantities}

    # One placement "unit" per item; a desk unit carries its chair + monitor.
    units: List[str] = ["desk"] * qty.get("desk", 0)
    for item in _AMENITY_ORDER:
        units += [item] * qty.get(item, 0)

    placed: List[PlacedItem] = []
    total = len(units)
    if total:
        # Choose a column count that both matches the room's aspect ratio and
        # keeps every cell at least as large as the biggest item, so adjacent
        # units (desks, meeting tables, …) can never overlap.
        cols_cap = max(1, int(width // _MAX_ITEM_W))
        cols = max(1, round(math.sqrt(total * width / max(length, 1.0))))
        cols = min(cols, cols_cap, total)
        rows = math.ceil(total / cols)
        cell_w = width / cols
        cell_h = length / rows

        for k, kind in enumerate(units):
            r, c = divmod(k, cols)
            cx = (c + 0.5) * cell_w
            cy = (r + 0.5) * cell_h
            _place_unit(kind, cx, cy, width, length, placed)

    room_map = RoomMap(room_width=width, room_length=length, placed_items=placed)
    return PlanResponse(room_map=room_map, shopping_list=ShoppingList(items=quantities))
