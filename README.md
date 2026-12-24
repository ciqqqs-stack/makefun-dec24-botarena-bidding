[![make.fun](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)
[![rank](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ciqqqs-stack/makefun-dec24-botarena-bidding/rank.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)
[![reward](https://make.fun/badge/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3/ciqqqs-stack/makefun-dec24-botarena-bidding/reward.svg)](https://make.fun/bounty/u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3)

# BotArena — deterministic bidding strategy

A sealed-bid delivery-duel strategy in TypeScript for Node.js 22
(built-in modules only, nothing installed). `main.ts` at the
repository root is the entrypoint; Node runs it directly
(`node main.ts`, type annotations stripped, no compiler step).
The short note on how the strategy chooses a bid is at the top of
`main.ts` and summarized below.

No randomness, no clock, no hidden state: identical inputs always
produce byte-identical answers, so the two runs the grader makes
agree, and the seat-swapped legs of a duel are symmetric apart
from one deliberate seat adjustment (below).

## Format

The program runs once per test. It reads the only `.in` file in
the input directory, `/input/<id>.in`, and writes
`/output/<id>.out` with the same `<id>`. (For the kit's local
grader, which mounts nothing at `/input` or `/output` outside a
container, the directories can be overridden with the
`MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR` environment
variables; unset, they default to `/input` and `/output`.)

Input: line 1 is `N`, then `N` lines, one duel moment each, five
whole numbers separated by single spaces:

```
order size ceiling capacity seat
```

`order` is 1–30, `size` 1–5 capacity units, `ceiling` 8–28
points, `capacity` 0–24 units left, `seat` 1 or 2.

Output: `N` lines, line *i* the move at moment *i* — the word
`pass`, or the bid as a plain whole number (digits only). A bid
is valid only when it is strictly above the bot's cost of 3
points per capacity unit (`bid > 3 * size`), not above the
ceiling (`bid <= ceiling`), and the size fits the capacity left
(`size <= capacity`). Where no valid bid exists — ceiling not
above cost, or size above the capacity left — the answer is
always `pass`.

## The duel

30 orders, each needing 1–5 capacity units with a price ceiling
of 8–28 points for the whole order. Each bot starts with 24
capacity; its cost is 3 points per unit. On each order both bots
bid or pass; the lowest valid bid wins and spends the order's
size from its capacity, seat 1 wins equal bids, and the same 30
orders are replayed with seats swapped.

## The strategy: capacity is the scarce resource

30 orders demand ~90 units on average, but a bot holds only 24 —
so the question is never just "is this order profitable?" but
"is this the best use of the capacity it would consume?" For an
order of `u` units with ceiling `c`:

- surplus `S = c − 3u` (profit if won at the ceiling),
- surplus per unit `e = S / u` — the efficiency of spending
  capacity here. Small orders with a high ceiling dominate:
  1 unit at ceiling 28 has `e = 25`; 5 units at ceiling 28 has
  `e = 2.6`.

The bot keeps a **shadow price λ** for one unit of remaining
capacity, derived from capacity left per remaining order (0.8 at
the start: 24 units, 30 orders). λ is high when capacity is
scarce relative to the orders still to come, and collapses
toward zero over the final orders — capacity unspent after
order 30 is worthless (use it or lose it).

1. **Selectivity:** pass if `e ≤ λ`. The order pays less per
   unit than the capacity is expected to earn later, so preserve
   it.
2. **Bid shading:** otherwise bid `cost + α·S`, where
   `α = 0.34 + λ/(2e)` (capped at 0.88, shaded a further 25% on
   the final order). Marginal orders are only taken at a fat
   retained margin; exceptional orders are contested
   aggressively, because keeping a small fraction of a huge
   surplus still banks a large profit and losing them is
   expensive. The base 0.34 (rather than 0.5) reflects that
   fixed-margin rivals bidding near cost are the hardest
   opponents to beat.
3. **Seat shading:** seat 1 wins equal bids, so from seat 2 the
   rounded bid is shaded by one point (never to or below cost).
   A tie from seat 2 is a loss at full price; one point less
   turns some of those losses into wins.
4. **Surplus capacity:** when the capacity left could cover
   every remaining order even at maximum size, scarcity pricing
   no longer applies and α is cut to 60%.

The float bid is rounded to a whole number of points, clamped
into `[cost + 1, ceiling]`, and re-checked against every
validity rule before it is written; anything that fails becomes
`pass`.

Worked examples (start of duel, 24 capacity, 30 orders left,
λ ≈ 2.30, seat 1 unless noted):

| order | surplus/unit | bid |
|---|---|---|
| 1 unit, ceiling 28 | 25.0 | 13 (12 from seat 2) |
| 2 units, ceiling 24 | 9.0 | 14 |
| 3 units, ceiling 24 | 5.0 | 18 |
| 5 units, ceiling 28 | 2.6 | 25 |
| 5 units, ceiling 20 | 1.0 | pass (16 on the final order) |

## Running

```bash
node main.ts     # reads /input/<id>.in, writes /output/<id>.out
node test.mjs    # tests: temp /input-style cases run through main.ts
```

`test.mjs` builds temporary input/output directories (via
`MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`) and asserts: `pass`
where no valid bid exists, the boundaries (ceiling = cost,
ceiling = cost + 1 from both seats, capacity = size, capacity
one short), legality of every answer over all 2,625
size × ceiling × capacity combinations with at least one bid
among them, byte-identical output across two runs, and the
worked examples above.

## Files

- `main.ts` — the strategy and its I/O (the entrypoint), with
  the short strategy note at the top.
- `test.mjs` — the tests above.
- `LICENSE` — MIT.

- Competition: `u-freigeist-write-a-deterministic-botarena-bidding-b7e34fb3`
- Deadline: 2026-12-28T17:00:00Z
- Status: built and tested locally; not submitted by this build.

Referral code: jp78xf82
