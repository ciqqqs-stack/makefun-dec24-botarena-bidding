"""Deterministic bidding for the BotArena sealed-bid delivery duel.

The duel, briefly: 30 orders arrive one at a time, each needing 1-5
capacity units with a price ceiling of 8-28 points for the whole
order.  Each bot starts with 24 capacity.  A valid bid sits strictly
above cost (3 points per unit), at or below the ceiling, and needs
enough capacity behind it; the lowest valid bid wins and spends the
capacity.  The same 30 orders are replayed with seats swapped, so
fixed tie priority washes out over the pair.

Why capacity, not profit, is the decision
-----------------------------------------
Thirty orders demand roughly 90 units in total; a bot holds 24.  So
the question is never merely "is this order profitable?" but "is
this the best use of the capacity it consumes?"  For an order of
``u`` units with ceiling ``c``:

* surplus ``S = c - 3u`` -- profit if won at the ceiling;
* efficiency ``e = S / u`` -- surplus earned per unit of capacity.

Small, high-ceiling orders dominate: 1 unit at ceiling 28 has
``e = 25``, while 5 units at ceiling 28 has ``e = 2.6``.

The strategy prices capacity with a shadow price ``lambda`` derived
from capacity left per remaining order.  It passes when ``e`` does
not beat ``lambda`` (the capacity should earn more later), and
otherwise bids ``cost + alpha * S`` with
``alpha = 0.34 + lambda / (2e)``: marginal orders are only taken at
a fat retained margin, exceptional ones are contested hard, because
a small slice of a huge surplus is still a large profit.  Over the
final orders ``lambda`` collapses to zero -- capacity left after
order 30 is worthless, so thin margins beat idle capacity.

Everything here is a pure function of its inputs: no randomness, no
clock, no hidden state, no I/O.  Identical inputs give identical
bids, which keeps the seat-swapped legs symmetric.

Public API
----------
``bid(order, capacity_left, orders_remaining=None, round_context=None)``
    Bid in points as a float, or ``None`` to pass.  ``order`` may be
    a ``(units, ceiling)`` pair, a dict, or an object with matching
    fields.  ``orders_remaining`` counts the current order (30..1)
    and may instead arrive via ``round_context``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

__all__ = ["bid", "strategy", "decide_bid", "BotArenaStrategy", "shadow_price"]

# Duel constants, straight from the listing.
COST_PER_UNIT = 3.0
STARTING_CAPACITY = 24
TOTAL_ORDERS = 30

# Tuned parameters (grid-searched over the simulator in test_main.py,
# favouring average profit across opponent types over beating any one
# rival).  BASE_ALPHA sits below 0.5 because fixed-margin rivals bid
# near cost: winning an exceptional order at 34% of a large surplus
# beats losing it while asking for half.
BASE_ALPHA = 0.34
LAMBDA_SCALE = 1.6          # larger = pickier early, hoards capacity
MAX_ALPHA = 0.88            # a near-ceiling bid only wins uncontested
FINAL_ORDER_ALPHA_FACTOR = 0.75  # last order: shade harder, use it or lose it
DEFAULT_ORDERS_REMAINING = 15    # assumed mid-duel state if unspecified

_UNIT_FIELDS = ("units", "size", "capacity", "capacity_units", "quantity")
_CEILING_FIELDS = ("ceiling", "price_ceiling", "max_price", "ceiling_price", "price")
_REMAINING_FIELDS = ("orders_remaining", "remaining", "orders_left")


@dataclass(frozen=True)
class _Order:
    units: float
    ceiling: float

    @property
    def cost(self) -> float:
        return COST_PER_UNIT * self.units

    @property
    def surplus(self) -> float:
        return self.ceiling - self.cost

    @property
    def efficiency(self) -> float:
        """Surplus earned per unit of capacity this order consumes."""
        return self.surplus / self.units


def shadow_price(capacity_left: float, orders_remaining: int) -> float:
    """Value, in points, of holding one unit of capacity.

    Capacity per remaining order starts at 0.8 (24 units, 30 orders).
    The price falls as capacity grows abundant relative to the orders
    left, and is forced toward zero over the final three orders.
    """
    remaining = max(1, int(orders_remaining))
    ratio = max(0.0, float(capacity_left)) / remaining
    price = LAMBDA_SCALE * max(0.2, 3.2 - 2.2 * ratio)
    if remaining <= 3:
        price = min(price, 0.3 * (remaining - 1))
    return price


def _finite_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _first_field(source: Any, fields: tuple) -> Any:
    """First present field, whether source is a dict or an object."""
    for field in fields:
        if isinstance(source, dict):
            if field in source:
                return source[field]
        elif hasattr(source, field):
            return getattr(source, field)
    return None


def _parse_order(order: Any) -> Optional[_Order]:
    if isinstance(order, (tuple, list)):
        if len(order) != 2:
            return None
        raw_units, raw_ceiling = order
    else:
        raw_units = _first_field(order, _UNIT_FIELDS)
        raw_ceiling = _first_field(order, _CEILING_FIELDS)
    units = _finite_float(raw_units)
    ceiling = _finite_float(raw_ceiling)
    if units is None or ceiling is None or units <= 0 or ceiling <= 0:
        return None
    return _Order(units=units, ceiling=ceiling)


def _parse_orders_remaining(orders_remaining: Any, round_context: Any) -> int:
    """Resolve orders remaining including the current one, clamped 1..30."""
    value = orders_remaining
    if value is None and round_context is not None:
        if isinstance(round_context, (int, float)):
            value = round_context
        else:
            value = _first_field(round_context, _REMAINING_FIELDS)
            if value is None and isinstance(round_context, dict):
                index = round_context.get("order_index", round_context.get("round"))
                if index is not None:
                    total = _finite_float(
                        round_context.get("total_orders", TOTAL_ORDERS))
                    index = _finite_float(index)
                    # order_index is 0-based: index 0 of 30 means 30 remain.
                    if total is not None and index is not None:
                        value = total - index
    number = _finite_float(value)
    if number is None:
        return DEFAULT_ORDERS_REMAINING
    return min(max(1, int(round(number))), TOTAL_ORDERS)


def _legalise(amount: float, order: _Order) -> Optional[float]:
    """Round to cents, then re-check the duel rules on the result."""
    amount = round(amount, 2)
    if amount <= order.cost:
        amount = round(order.cost + 0.01, 2)
    if amount > order.ceiling:
        amount = round(order.ceiling, 2)
    if amount <= order.cost or amount > order.ceiling:
        return None
    return amount


def bid(
    order: Any,
    capacity_left: float,
    orders_remaining: Optional[int] = None,
    round_context: Any = None,
) -> Optional[float]:
    """Return a deterministic bid in points, or ``None`` to pass.

    Any returned bid is guaranteed legal: strictly above cost, at or
    below the ceiling, and backed by enough remaining capacity.
    Invalid or unprofitable orders are passed on, never bid illegally.
    """
    parsed = _parse_order(order)
    capacity = _finite_float(capacity_left)
    if parsed is None or capacity is None or capacity < parsed.units:
        return None
    if parsed.surplus <= 0:
        return None  # even the ceiling cannot beat cost

    remaining = _parse_orders_remaining(orders_remaining, round_context)
    lam = shadow_price(capacity, remaining)
    if parsed.efficiency <= lam:
        # This order pays less per unit than the capacity is expected
        # to earn later; preserve the capacity for a better order.
        return None

    # Fraction of the surplus to try to keep.  The lambda/(2e) term is
    # the capacity correction: scarce capacity (high lambda) spent on
    # a thin order (low e) demands more margin, while exceptional
    # orders are contested aggressively.
    alpha = BASE_ALPHA + lam / (2.0 * parsed.efficiency)
    if remaining == 1:
        alpha *= FINAL_ORDER_ALPHA_FACTOR
    alpha = min(alpha, MAX_ALPHA)
    return _legalise(parsed.cost + alpha * parsed.surplus, parsed)


# Aliases: wire the strategy up under whichever name a harness expects.
strategy = bid
decide_bid = bid


class BotArenaStrategy:
    """Stateless object wrapper around :func:`bid` (same decisions)."""

    def bid(
        self,
        order: Any,
        capacity_left: float,
        orders_remaining: Optional[int] = None,
        round_context: Any = None,
    ) -> Optional[float]:
        return bid(order, capacity_left, orders_remaining, round_context)

    __call__ = bid
