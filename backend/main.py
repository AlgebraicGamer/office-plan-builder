"""
Office Plan Builder API — FastAPI entry point.

The flow follows the Five Cards from the Team Reference Sheet:

  POST /api/upload    → save a blueprint picture, return its link (for Card 1)
  POST /api/plan      → the brain: Order (Card 1) → Room Map (Card 2) + Shopping List (Card 3)
  POST /api/products  → Tavily:    Shopping List (Card 3) → Found Products (Card 4)
  POST /api/checkout  → x402:      charge for the plan → Receipt (Card 5)
  GET  /api/health    → health check
"""

import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

load_dotenv()

from agents.brain import build_plan
from agents.payment import charge_for_plan
from agents.products import find_products
from models.schemas import CheckoutRequest, Order, ProductsRequest

UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Report which capabilities are available on startup.
    if os.getenv("ANTHROPIC_API_KEY"):
        print("✅ ANTHROPIC_API_KEY loaded — the brain will use Claude.")
    else:
        print("⚠️  No ANTHROPIC_API_KEY — the brain will use the fallback planner.")
    if os.getenv("TAVILY_API_KEY"):
        print("✅ TAVILY_API_KEY loaded — product search is live.")
    else:
        print("ℹ️  No TAVILY_API_KEY — product finding will use example options.")
    yield


app = FastAPI(
    title="Office Plan Builder API",
    description="Turns a room and a wish list into a furnished plan, products, and a receipt.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded blueprint pictures so blueprint_image links resolve.
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/api/health")
async def health():
    return {"status": "ok", "steps": ["plan", "products", "checkout"]}


@app.post("/api/upload")
async def upload_blueprint(blueprint: UploadFile = File(...)):
    """Save a blueprint picture and return a link to it (for Card 1's blueprint_image)."""
    suffix = Path(blueprint.filename or "").suffix or ".png"
    name = f"{uuid.uuid4().hex}{suffix}"
    dest = UPLOAD_DIR / name
    dest.write_bytes(await blueprint.read())
    return {"blueprint_image": f"/uploads/{name}"}


@app.post("/api/plan")
async def plan(order: Order):
    """The brain: Card 1 → Card 2 (Room Map) + Card 3 (Shopping List)."""
    try:
        return await build_plan(order)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/products")
async def products(request: ProductsRequest):
    """Tavily: Card 3 → Card 4 (Found Products)."""
    try:
        return await find_products(
            shopping_list=request.shopping_list,
            priority=request.priority,
            budget=request.budget,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/checkout")
async def checkout(request: CheckoutRequest):
    """x402: charge for the plan → Card 5 (Receipt)."""
    try:
        return await charge_for_plan(prior_total=request.prior_total)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
