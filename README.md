[![make.fun](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)
[![rank](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ciqqqs-stack/makefun-dec24-botarena-bidding/rank.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)
[![reward](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ciqqqs-stack/makefun-dec24-botarena-bidding/reward.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)

# BotArena — deterministic bidding strategy

A sealed-bid delivery-duel strategy in pure Python (standard library
only). One pure function does the work:

```python
from main import bid

bid((units, ceiling), capacity_left, orders_remaining)  # -> float | None
```

It returns the bid in points, or `None` to pass. `order` also accepts
a dict (`{"units": ..., "ceiling": ...}`) or an object with those
attributes, and `orders_remaining` (counting the current order,
30 → 1) may come via a `round_context` dict instead. No randomness,
no clock, no hidden state: identical inputs always produce the
identical bid, so the two seat-swapped legs of a duel are symmetric
and only tie priority differs.

## The duel

30 orders, each needing 1–5 capacity units with a price ceiling of
8–28 points for the whole order. Each bot starts with 24 capacity.
A valid bid is strictly above cost (3 points per unit), at or below
the ceiling, and backed by enough remaining capacity; the lowest
valid bid wins and spends the capacity. Every bid returned here is
re-checked against those rules after rounding, and unprofitable or
unservable orders are passed on.

## The idea: capacity is the scarce resource

30 orders demand ~90 units on average, but a bot holds only 24 — so
the question is never just "is this order profitable?" but "is this
the best use of the capacity it would consume?" For an order of `u`
units with ceiling `c`:

- surplus `S = c − 3u` (profit if won at the ceiling),
- surplus per unit `e = S / u` — the efficiency of spending capacity
  here. Small orders with a high ceiling dominate: 1 unit at ceiling
  28 has `e = 25`; 5 units at ceiling 28 has `e = 2.6`.

The bot keeps a **shadow price λ** for one unit of remaining
capacity, based on capacity left per remaining order (0.8 at the
start). λ is high when capacity is scarce relative to the orders
still to come, and falls to zero over the final orders — capacity
unspent after order 30 is worthless (use it or lose it).

1. **Selectivity:** pass if `e ≤ λ`. The order pays less per unit
   than the capacity is expected to earn later, so preserve it.
2. **Bid shading:** otherwise bid `cost + α·S`, where
   `α = 0.34 + λ/(2e)` (capped at 0.88, shaded a further 25% on the
   final order). Marginal orders are only taken at a fat retained
   margin; exceptional orders are contested aggressively, because
   keeping a small fraction of a huge surplus still banks a large
   profit and losing them is expensive. The base 0.34 (rather than
   0.5) reflects that fixed-margin rivals bidding near cost are the
   hardest opponents to beat.

Worked examples (start of duel, 24 capacity, 30 orders left, λ ≈ 2.30):

| order | surplus/unit | bid |
|---|---|---|
| 1 unit, ceiling 28 | 25.0 | 12.65 |
| 2 units, ceiling 24 | 9.0 | 14.42 |
| 3 units, ceiling 24 | 5.0 | 17.56 |
| 5 units, ceiling 28 | 2.6 | 25.18 |
| 5 units, ceiling 20 | 1.0 | pass (but 16.27 on the final order) |

## Simulation

`test_main.py` holds a rule-enforcing simulator (including
seat-swapped replay of every order set) plus unit tests for
validity, determinism and the behaviours above:

```bash
python3 test_main.py        # simulation table + tests
python3 -m unittest -v      # tests only
```

800 seeded order sets × 2 seat-swapped legs per baseline opponent
(orders: units uniform 1–5, ceiling uniform 8–28):

| opponent | our avg profit | opp avg profit | diff | orders won | duel win % |
|---|---:|---:|---:|---:|---:|
| greedy-low (cost + ε) | 59.40 | 1.20 | +58.20 | 9.61 | 100.0% |
| ceiling (always bids ceiling) | 91.13 | 41.22 | +49.91 | 12.12 | 98.6% |
| random-seeded (uniform cost→ceiling) | 73.24 | 23.81 | +49.43 | 10.81 | 100.0% |
| margin-2 (bids 5/unit) | 37.38 | 45.46 | −8.08 | 7.12 | 19.2% |
| margin-4 (bids 7/unit) | 58.48 | 40.04 | +18.43 | 8.60 | 87.7% |

Honest weakness: a disciplined low-margin rival (margin-2) contests
every good order cheaply and out-earns this strategy; shading harder
to beat it would surrender far more profit against every other
opponent type, so the parameters sit at the robust middle rather
than overfitting one rival. Parameters were chosen by grid search
over this simulator family, favouring average profit and average
margin across opponent types.

## Files

- `main.py` — the strategy (`bid`, plus `strategy`/`decide_bid`
  aliases and a stateless `BotArenaStrategy` wrapper).
- `test_main.py` — simulator, baseline bots and tests (11 tests).
- `LICENSE` — MIT.

- Competition: `u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3`
- Deadline: 2026-12-29 01:00 CST
- Status: built locally only; not submitted.

Referral code: jp78xf82
