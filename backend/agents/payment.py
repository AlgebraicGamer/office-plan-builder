"""
The payment step (x402) — produces Card 5 (The Receipt).

The site charges a small fee for generating the plan. This simulates an x402
micropayment: it returns what was charged (fee_charged), a confirmation code
proving the payment went through, and the running total this user has spent.
"""

import os
import uuid

from models.schemas import Receipt


def _plan_fee() -> float:
    """What the site charges per plan, in dollars (configurable via env)."""
    try:
        return float(os.getenv("PLAN_FEE_USD", "1.50"))
    except ValueError:
        return 1.50


async def charge_for_plan(prior_total: float = 0.0) -> Receipt:
    """Charge the plan fee via x402 and return the Receipt (Card 5)."""
    fee_charged = round(_plan_fee(), 2)
    confirmation_code = f"x402-{uuid.uuid4().hex[:6].upper()}"
    total_spent = round(prior_total + fee_charged, 2)

    return Receipt(
        fee_charged=fee_charged,
        confirmation_code=confirmation_code,
        total_spent=total_spent,
    )
