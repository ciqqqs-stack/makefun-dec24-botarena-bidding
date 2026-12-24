"""Simulator and tests for the BotArena bidding strategy.

    python3 test_main.py     # simulation table, then the test suite
    python3 -m unittest -v   # tests only

The simulator enforces the listing's rules rather than trusting the
bots: 30 orders (1-5 units, ceiling 8-28 for the whole order), 24
starting capacity each, valid bids strictly above the 3-per-unit
cost and at or below the ceiling, lowest valid bid wins and spends
capacity, ties go to a fixed seat, and every order set is replayed
with seats swapped.  Baselines: greedy-low (a hair above cost),
ceiling (always the ceiling), seeded random, and fixed-margin bots
at 2 and 4 points per unit.  Only the strategy under test must be
deterministic; the random baseline is seeded for reproducibility.
"""

from __future__ import annotations

import random
import statistics
import unittest
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from main import BotArenaStrategy, bid, shadow_price

COST_PER_UNIT = 3.0
STARTING_CAPACITY = 24.0
TOTAL_ORDERS = 30

Order = Tuple[int, float]  # (units, ceiling)
# A bot sees (units, ceiling, capacity_left, orders_remaining incl. current).
Bot = Callable[[int, float, float, int], Optional[float]]


# ---------------------------------------------------------------------------
# Baseline opponents
# ---------------------------------------------------------------------------
def our_bot(units, ceiling, capacity, remaining):
    return bid((units, ceiling), capacity, remaining)


def greedy_low(units, ceiling, capacity, remaining):
    amount = COST_PER_UNIT * units + 0.05 * units
    return amount if capacity >= units and amount <= ceiling else None


def ceiling_bot(units, ceiling, capacity, remaining):
    if capacity >= units and ceiling > COST_PER_UNIT * units:
        return ceiling
    return None


def margin_bot(margin_per_unit: float) -> Bot:
    def bot(units, ceiling, capacity, remaining):
        amount = (COST_PER_UNIT + margin_per_unit) * units
        return amount if capacity >= units and amount <= ceiling else None
    return bot


def random_bot(seed: int) -> Bot:
    rng = random.Random(seed)

    def bot(units, ceiling, capacity, remaining):
        cost = COST_PER_UNIT * units
        if capacity < units or ceiling <= cost:
            return None
        return rng.uniform(cost + 0.01, ceiling)
    return bot


# Factories, so stateful baselines start fresh in every leg.
BASELINES: Dict[str, Callable[[int], Bot]] = {
    "greedy-low": lambda seed: greedy_low,
    "ceiling": lambda seed: ceiling_bot,
    "random-seeded": lambda seed: random_bot(seed),
    "margin-2": lambda seed: margin_bot(2.0),
    "margin-4": lambda seed: margin_bot(4.0),
}


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------
@dataclass
class _Seat:
    capacity: float = STARTING_CAPACITY
    profit: float = 0.0
    wins: int = 0


@dataclass
class DuelResult:
    seats: List[_Seat] = field(default_factory=lambda: [_Seat(), _Seat()])

    @property
    def profit(self) -> List[float]:
        return [seat.profit for seat in self.seats]

    @property
    def wins(self) -> List[int]:
        return [seat.wins for seat in self.seats]


def generate_orders(rng: random.Random) -> List[Order]:
    return [(rng.randint(1, 5), round(rng.uniform(8.0, 28.0), 2))
            for _ in range(TOTAL_ORDERS)]


def play_duel(orders: List[Order], bot_a: Bot, bot_b: Bot, tie_seat: int) -> DuelResult:
    """Play one leg; ``tie_seat`` (0 or 1) wins ties."""
    bots = (bot_a, bot_b)
    result = DuelResult()
    for index, (units, ceiling) in enumerate(orders):
        remaining = TOTAL_ORDERS - index
        candidates = []
        for i in (0, 1):
            seat = result.seats[i]
            amount = bots[i](units, ceiling, seat.capacity, remaining)
            if amount is None:
                continue
            assert amount > COST_PER_UNIT * units, f"bid {amount} not above cost"
            assert amount <= ceiling, f"bid {amount} above ceiling {ceiling}"
            assert seat.capacity >= units, "bid without enough capacity"
            # Sort by amount, then tie priority, then seat for stability.
            candidates.append((amount, 0 if i == tie_seat else 1, i))
        if candidates:
            amount, _, winner = min(candidates)
            seat = result.seats[winner]
            seat.capacity -= units
            seat.profit += amount - COST_PER_UNIT * units
            seat.wins += 1
            assert seat.capacity >= 0
    return result


_STATS_CACHE: Optional[Dict[str, dict]] = None


def simulate_all(order_sets: int = 800) -> Dict[str, dict]:
    """800 seeded order sets x 2 seat-swapped legs per opponent (cached)."""
    global _STATS_CACHE
    if _STATS_CACHE is not None:
        return _STATS_CACHE
    stats: Dict[str, dict] = {}
    for name, factory in BASELINES.items():
        our_profit, opp_profit, our_wins = [], [], []
        duel_wins = legs = 0
        for seed in range(order_sets):
            orders = generate_orders(random.Random(10_000 + seed))
            for tie_seat in (0, 1):
                result = play_duel(
                    orders, our_bot, factory(seed * 2 + tie_seat), tie_seat)
                our_profit.append(result.profit[0])
                opp_profit.append(result.profit[1])
                our_wins.append(result.wins[0])
                duel_wins += result.profit[0] > result.profit[1]
                legs += 1
        stats[name] = {
            "legs": legs,
            "our_profit": statistics.mean(our_profit),
            "opp_profit": statistics.mean(opp_profit),
            "diff": statistics.mean(our_profit) - statistics.mean(opp_profit),
            "our_wins": statistics.mean(our_wins),
            "duel_win_rate": duel_wins / legs,
        }
    _STATS_CACHE = stats
    return stats


def print_stats(stats: Dict[str, dict]) -> None:
    print("BotArena simulation: 800 seeded order sets x 2 seat-swapped "
          "legs per opponent")
    print(f"{'opponent':<15} {'our profit':>11} {'opp profit':>11} "
          f"{'diff':>8} {'orders won':>11} {'duel win%':>10}")
    for name, row in stats.items():
        print(f"{name:<15} {row['our_profit']:>11.2f} {row['opp_profit']:>11.2f} "
              f"{row['diff']:>+8.2f} {row['our_wins']:>11.2f} "
              f"{row['duel_win_rate'] * 100:>9.1f}%")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestBidRules(unittest.TestCase):
    def test_every_returned_bid_is_valid(self):
        for units in range(1, 6):
            for ceiling_x2 in range(16, 57):  # 8.0 .. 28.0 in 0.5 steps
                ceiling = ceiling_x2 / 2.0
                for capacity in (0, 1, 3, 5, 12, 24):
                    for remaining in (1, 2, 3, 10, 30):
                        amount = bid((units, ceiling), capacity, remaining)
                        if amount is None:
                            continue
                        self.assertGreater(amount, COST_PER_UNIT * units)
                        self.assertLessEqual(amount, ceiling)
                        self.assertGreaterEqual(capacity, units)

    def test_passes_when_unprofitable_or_out_of_capacity(self):
        self.assertIsNone(bid((5, 15.0), 24, 30))   # ceiling == cost
        self.assertIsNone(bid((5, 8.0), 24, 30))    # ceiling below cost
        self.assertIsNone(bid((3, 28.0), 2, 30))    # not enough capacity
        self.assertIsNone(bid((0, 28.0), 24, 30))   # invalid order
        self.assertIsNone(bid("nonsense", 24, 30))  # invalid order

    def test_deterministic(self):
        cases = [((1, 28.0), 24, 30), ((2, 20.0), 10, 12),
                 ((5, 28.0), 24, 30), ((3, 18.0), 6, 3), ((4, 26.0), 24, 1)]
        for order, capacity, remaining in cases:
            first = bid(order, capacity, remaining)
            for _ in range(50):
                self.assertEqual(bid(order, capacity, remaining), first)

    def test_order_input_shapes_agree(self):
        expected = bid((2, 24.0), 24, 30)
        self.assertEqual(bid({"units": 2, "ceiling": 24.0}, 24, 30), expected)
        self.assertEqual(bid({"size": 2, "price_ceiling": 24.0}, 24, 30), expected)
        self.assertEqual(bid([2, 24.0], 24, 30), expected)
        self.assertEqual(BotArenaStrategy().bid((2, 24.0), 24, 30), expected)
        # order_index 0 of 30 means 30 orders remaining.
        self.assertEqual(
            bid((2, 24.0), 24,
                round_context={"order_index": 0, "total_orders": 30}),
            expected,
        )


class TestStrategyBehaviour(unittest.TestCase):
    def test_exceptional_small_order_is_contested_aggressively(self):
        # 1 unit, ceiling 28: surplus 25.  Keep well under half of it,
        # so passive rivals are beaten while the margin stays large.
        amount = bid((1, 28.0), 24, 30)
        self.assertIsNotNone(amount)
        self.assertGreater(amount, 3.0)
        self.assertLess(amount, 3.0 + 0.5 * 25.0)

    def test_bulky_low_ceiling_order_is_passed_early(self):
        # 5 units at ceiling 20 pays 1 point of surplus per unit of
        # scarce capacity early: pass.  On the last turn, take it.
        self.assertIsNone(bid((5, 20.0), 24, 30))
        self.assertIsNotNone(bid((5, 20.0), 24, 1))

    def test_scarce_capacity_demands_more_margin(self):
        plenty = bid((3, 24.0), 24, 15)
        scarce = bid((3, 24.0), 3, 15)
        self.assertIsNotNone(plenty)
        self.assertTrue(scarce is None or scarce > plenty)

    def test_shadow_price_falls_in_endgame_and_with_abundance(self):
        self.assertGreater(shadow_price(24, 30), shadow_price(24, 1))
        self.assertGreater(shadow_price(3, 15), shadow_price(24, 15))
        self.assertEqual(shadow_price(24, 1), 0.0)


class TestSimulation(unittest.TestCase):
    def test_seat_swap_symmetry_of_ties(self):
        # Identical bots: only tie priority separates the legs, so the
        # pair of results must mirror each other.
        orders = generate_orders(random.Random(7))
        leg_a = play_duel(orders, our_bot, our_bot, tie_seat=0)
        leg_b = play_duel(orders, our_bot, our_bot, tie_seat=1)
        self.assertAlmostEqual(leg_a.profit[0], leg_b.profit[1])
        self.assertAlmostEqual(leg_a.profit[1], leg_b.profit[0])

    def test_profitable_against_all_baselines(self):
        for name, row in simulate_all().items():
            self.assertGreater(row["our_profit"], 0.0, name)
            self.assertGreater(row["our_wins"], 0.0, name)

    def test_beats_passive_and_wasteful_baselines(self):
        # Greedy-low burns capacity for ~no margin, ceiling only wins
        # orders we pass on, random wastes both.  A selective strategy
        # must out-earn all three widely.  Fixed low-margin bots are
        # the hard case and get no such assertion (see the table).
        stats = simulate_all()
        for name in ("greedy-low", "ceiling", "random-seeded"):
            self.assertGreater(stats[name]["diff"], 10.0, name)


if __name__ == "__main__":
    print_stats(simulate_all())
    unittest.main(verbosity=2)
