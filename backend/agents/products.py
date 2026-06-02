"""
The product-finding step (Tavily) — turns Card 3 (The Shopping List) into
Card 4 (The Found Products).

For each item on the shopping list it tries to find 1–3 real options. When a
TAVILY_API_KEY is configured it searches the web with Tavily and lets Claude
structure the results into the exact Card 4 shape. Without those keys it falls
back to plausible example options so the app keeps working end-to-end.

The chosen options lean toward the customer's priority:
  - price   -> cheaper options first
  - speed   -> faster-shipping options first
  - quality -> higher-rated options first
"""

import json
import os
from typing import List, Optional

import anthropic
import httpx

from models.schemas import (
    FoundProduct,
    FoundProducts,
    Priority,
    ShoppingList,
)

TAVILY_URL = "https://api.tavily.com/search"

STRUCTURE_PROMPT = """You turn raw web search results into clean product
options for an office shopping list item.

You are given the item name and a few web search results (title, url, snippet).
Produce 1 to 3 realistic options. For each option return:
  name (string), price (number, dollars), store (string, e.g. the shop name),
  link (string url), rating (number 0-5 or null), ships_in_days (integer or null).

Respond with ONLY a JSON array, e.g.:
[
  {"name": "OakLine Desk", "price": 240, "store": "Wayfair",
   "link": "https://...", "rating": 4.5, "ships_in_days": 3}
]
"""

GENERATE_PROMPT = """You are a procurement assistant. For the given office item
you propose 1 to 3 realistic purchase options (made-up but plausible — clearly
example data). For each option return:
  name (string), price (number, dollars), store (string), link (string url),
  rating (number 0-5 or null), ships_in_days (integer or null).

Respond with ONLY a JSON array of option objects.
"""


def _strip_code_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


async def find_products(
    shopping_list: ShoppingList,
    priority: Priority = Priority.QUALITY,
    budget: Optional[float] = None,
) -> FoundProducts:
    """Card 3 → Card 4."""
    products: List[FoundProduct] = []

    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY"))
    has_tavily = bool(os.getenv("TAVILY_API_KEY"))

    for entry in shopping_list.items:
        options: List[FoundProduct] = []
        try:
            if has_tavily and has_anthropic:
                options = await _tavily_then_structure(entry.item)
            elif has_anthropic:
                options = _generate_with_claude(entry.item)
        except Exception as e:  # pragma: no cover - network/parse safety net
            print(f"Products: lookup failed for {entry.item} ({e}); using fallback.")
            options = []

        if not options:
            options = _fallback_options(entry.item)

        options = _rank_by_priority(options, priority)[:3]
        products.extend(options)

    return FoundProducts(products=products)


async def _tavily_then_structure(item: str) -> List[FoundProduct]:
    """Search the web with Tavily, then let Claude structure the hits."""
    query = f"buy office {item.replace('_', ' ')} price store"
    async with httpx.AsyncClient(timeout=20.0) as http:
        resp = await http.post(
            TAVILY_URL,
            json={
                "api_key": os.getenv("TAVILY_API_KEY"),
                "query": query,
                "max_results": 5,
                "include_answer": False,
            },
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])

    if not results:
        return []

    trimmed = [
        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")[:400]}
        for r in results
    ]

    client = anthropic.Anthropic()
    message = (
        f"Shopping list item: {item}\n\n"
        f"Web search results:\n{json.dumps(trimmed, indent=2)}\n\n"
        "Produce the JSON array of options."
    )
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        system=STRUCTURE_PROMPT,
        messages=[{"role": "user", "content": message}],
    )
    raw = _strip_code_fences(response.content[0].text)
    return _to_products(item, json.loads(raw))


def _generate_with_claude(item: str) -> List[FoundProduct]:
    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        system=GENERATE_PROMPT,
        messages=[{"role": "user", "content": f"Item: {item}"}],
    )
    raw = _strip_code_fences(response.content[0].text)
    return _to_products(item, json.loads(raw))


def _to_products(item: str, raw_options: list) -> List[FoundProduct]:
    products: List[FoundProduct] = []
    for opt in raw_options[:3]:
        try:
            products.append(
                FoundProduct(
                    item=item,
                    name=str(opt["name"]),
                    price=float(opt["price"]),
                    store=str(opt.get("store", "")),
                    link=str(opt.get("link", "")),
                    rating=_opt_float(opt.get("rating")),
                    ships_in_days=_opt_int(opt.get("ships_in_days")),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return products


def _opt_float(v) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _opt_int(v) -> Optional[int]:
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# A tiny catalogue of example options used when no API keys are available.
# Prices/ratings are made up to show the shape — not real listings.
_FALLBACK_CATALOGUE = {
    "desk": [
        ("OakLine Height-Adjustable Desk", 240, "Wayfair", "https://example.com/oakline", 4.5, 3),
        ("BasicWork Desk", 150, "IKEA", "https://example.com/basicwork", 4.1, 7),
    ],
    "office_chair": [
        ("ErgoPro Mesh Chair", 180, "Staples", "https://example.com/ergopro", 4.6, 4),
        ("ComfyTask Chair", 120, "Amazon", "https://example.com/comfytask", 4.2, 2),
    ],
    "monitor": [
        ("ClearView 27-inch Monitor", 160, "Amazon", "https://example.com/clearview", 4.4, 2),
        ("BudgetView 24-inch Monitor", 110, "Best Buy", "https://example.com/budgetview", 4.0, 3),
    ],
    "meeting_table": [
        ("Conference Table 6ft", 520, "Wayfair", "https://example.com/conf6", 4.3, 10),
    ],
    "whiteboard": [
        ("WideBoard 4ft", 70, "Amazon", "https://example.com/wideboard", 4.7, 2),
    ],
    "coffee_machine": [
        ("BrewMaster 12-cup", 90, "Target", "https://example.com/brewmaster", 4.2, 3),
    ],
    "storage_cabinet": [
        ("SteelLine 4-Shelf Cabinet", 180, "Staples", "https://example.com/steelline", 4.3, 5),
        ("StashAway Filing Cabinet", 130, "IKEA", "https://example.com/stashaway", 4.1, 6),
    ],
    "reception_desk": [
        ("WelcomeDesk Reception Counter", 640, "Wayfair", "https://example.com/welcomedesk", 4.2, 12),
    ],
    "lounge_sofa": [
        ("LoungeCo 3-Seat Sofa", 480, "IKEA", "https://example.com/loungeco", 4.4, 9),
        ("CloudRest Loveseat", 320, "Amazon", "https://example.com/cloudrest", 4.2, 6),
    ],
    "plant": [
        ("Faux Fiddle-Leaf Plant 5ft", 60, "Amazon", "https://example.com/fiddleleaf", 4.6, 3),
        ("Snake Plant in Pot", 35, "Home Depot", "https://example.com/snakeplant", 4.5, 4),
    ],
}


def _fallback_options(item: str) -> List[FoundProduct]:
    rows = _FALLBACK_CATALOGUE.get(
        item,
        [(f"{item.replace('_', ' ').title()} (standard)", 100, "Office Depot", "https://example.com/generic", 4.0, 5)],
    )
    return [
        FoundProduct(
            item=item, name=name, price=float(price), store=store, link=link, rating=rating, ships_in_days=ships
        )
        for (name, price, store, link, rating, ships) in rows
    ]


def _rank_by_priority(options: List[FoundProduct], priority: Priority) -> List[FoundProduct]:
    if priority == Priority.PRICE:
        return sorted(options, key=lambda p: p.price)
    if priority == Priority.SPEED:
        return sorted(options, key=lambda p: (p.ships_in_days is None, p.ships_in_days or 0))
    # quality
    return sorted(options, key=lambda p: (p.rating is None, -(p.rating or 0)))
