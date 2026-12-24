/*
 * Deterministic bidding for the BotArena sealed-bid delivery duel.
 *
 * Short note on how the strategy chooses a bid
 * --------------------------------------------
 * A duel has 30 orders (size 1-5, ceiling 8-28); each bot starts
 * with 24 capacity and its cost is 3 points per capacity unit.  A
 * valid bid is a whole number strictly above cost (3 * size), at
 * or below the ceiling, and the size must fit the capacity left;
 * otherwise the answer is "pass".  The lowest valid bid wins the
 * order, seat 1 wins equal bids, and the same 30 orders are
 * replayed with the seats swapped.
 *
 * Capacity, not profit, is the scarce resource: 30 orders demand
 * roughly 90 units in total while a bot holds 24, so the question
 * is never just "is this order profitable?" but "is this order the
 * best use of the capacity it would consume?"  For an order of u
 * units with ceiling c:
 *   surplus    S = c - 3u   (profit if won at the ceiling)
 *   efficiency e = S / u    (surplus earned per unit of capacity)
 * Small, high-ceiling orders dominate: 1 unit at ceiling 28 has
 * e = 25, while 5 units at ceiling 28 has e = 2.6.
 *
 * Capacity is priced with a shadow price lambda derived from the
 * capacity left per remaining order (orders remaining including
 * this one = 31 - order).  The strategy passes when e does not
 * beat lambda -- the capacity should earn more on a later order --
 * and otherwise bids cost + alpha * S with
 * alpha = 0.34 + lambda / (2e), capped at 0.88: marginal orders
 * are only taken at a fat retained margin, exceptional ones are
 * contested hard, because a small slice of a huge surplus is
 * still a large profit and losing them is expensive.  The base
 * 0.34 (rather than 0.5) reflects that fixed-margin rivals
 * bidding near cost are the hardest opponents to beat.  Over the
 * final orders lambda collapses toward zero, since capacity left
 * after order 30 is worthless and thin margins beat idle
 * capacity; the final order's alpha is shaded a further 25%.
 *
 * Two refinements on top of that core:
 *   - Seat: seat 1 wins equal bids, so from seat 2 the rounded
 *     bid is shaded by one point (never to or below cost).  A tie
 *     from seat 2 is a loss at full price; one point less turns
 *     some of those losses into wins and costs a point on the
 *     wins that were already clear.
 *   - Surplus capacity: when the capacity left could cover every
 *     remaining order even at maximum size, hoarding has no value
 *     at all, so alpha is cut to 60% and the bot contests orders
 *     it would otherwise price for scarcity.
 *
 * The float bid is rounded to a whole number and clamped into
 * [cost + 1, ceiling], then re-checked against every validity
 * rule before it is written; anything that fails becomes "pass".
 * Moments with no valid bid (ceiling not above cost, or size
 * above the capacity left) are always passed on.
 *
 * Everything is a pure function of the input line: no randomness,
 * no clock, no hidden state.  Identical inputs give
 * byte-identical outputs, which keeps the two graded runs in
 * agreement and the seat-swapped legs symmetric apart from the
 * deliberate seat-2 shading above.
 *
 * I/O: reads the only .in file in the input directory (default
 * /input, overridable via MAKEFUN_INPUT_DIR for the kit's
 * grade-local driver) and writes the matching .out file in the
 * output directory (default /output, overridable via
 * MAKEFUN_OUTPUT_DIR).  Input line 1 is N; each of the next N
 * lines is "order size ceiling capacity seat".  Each answer line
 * is "pass" or a plain whole-number bid.
 */

import { readdirSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

// Duel constants, straight from the brief.
const COST_PER_UNIT: number = 3;
const TOTAL_ORDERS: number = 30;
const MAX_ORDER_SIZE: number = 5;

// Tuned parameters.  BASE_ALPHA sits below 0.5 because
// fixed-margin rivals bid near cost; winning an exceptional order
// at 34% of a large surplus beats losing it while asking for
// half.  LAMBDA_SCALE sets how picky the bot is early: larger
// hoards capacity for better orders.  MAX_ALPHA keeps even a
// marginal order's bid below the ceiling, where it could only win
// uncontested.  FINAL_ORDER_ALPHA_FACTOR spends leftover capacity
// on the last order instead of stranding it.
const BASE_ALPHA: number = 0.34;
const LAMBDA_SCALE: number = 1.6;
const MAX_ALPHA: number = 0.88;
const FINAL_ORDER_ALPHA_FACTOR: number = 0.75;
const SURPLUS_CAPACITY_ALPHA_FACTOR: number = 0.6;

interface Moment {
  order: number;
  size: number;
  ceiling: number;
  capacity: number;
  seat: number;
}

/**
 * Value, in points, of holding one unit of capacity.  Capacity
 * per remaining order starts at 0.8 (24 units, 30 orders).  The
 * price falls as capacity grows abundant relative to the orders
 * left, and is forced toward zero over the final three orders:
 * capacity unspent after order 30 is worthless, so late in the
 * duel almost any surplus beats holding out.
 */
function shadowPrice(capacityLeft: number, ordersRemaining: number): number {
  const remaining: number = Math.max(1, Math.trunc(ordersRemaining));
  const ratio: number = Math.max(0, capacityLeft) / remaining;
  let price: number = LAMBDA_SCALE * Math.max(0.2, 3.2 - 2.2 * ratio);
  if (remaining <= 3) {
    price = Math.min(price, 0.3 * (remaining - 1));
  }
  return price;
}

/**
 * Decide one moment: a whole-number bid, or null to pass.  Any
 * returned bid is guaranteed legal -- strictly above cost, at or
 * below the ceiling, and backed by enough remaining capacity.
 */
function decideBid(moment: Moment): number | null {
  const { order, size, ceiling, capacity, seat } = moment;
  if (
    !Number.isFinite(order) ||
    !Number.isFinite(size) ||
    !Number.isFinite(ceiling) ||
    !Number.isFinite(capacity) ||
    size <= 0 ||
    ceiling <= 0 ||
    capacity < size
  ) {
    return null;
  }
  const cost: number = COST_PER_UNIT * size;
  const surplus: number = ceiling - cost;
  if (surplus <= 0) {
    return null; // even the ceiling cannot beat cost
  }

  // Orders remaining including the current one, clamped to 1..30.
  const remaining: number = Math.min(
    Math.max(1, TOTAL_ORDERS + 1 - Math.trunc(order)),
    TOTAL_ORDERS,
  );
  const efficiency: number = surplus / size;
  const lambda: number = shadowPrice(capacity, remaining);
  if (efficiency <= lambda) {
    // This order pays less per unit than the capacity is expected
    // to earn later; preserve the capacity for a better order.
    return null;
  }

  // Fraction of the surplus to try to keep.  The lambda/(2e) term
  // is the capacity correction: scarce capacity (high lambda)
  // spent on a thin order (low e) demands more margin, while
  // exceptional orders are contested aggressively.
  let alpha: number = BASE_ALPHA + lambda / (2 * efficiency);
  if (capacity >= MAX_ORDER_SIZE * remaining) {
    // Capacity could cover every remaining order at maximum
    // size; scarcity pricing no longer applies.
    alpha *= SURPLUS_CAPACITY_ALPHA_FACTOR;
  }
  if (remaining === 1) {
    alpha *= FINAL_ORDER_ALPHA_FACTOR;
  }
  alpha = Math.min(alpha, MAX_ALPHA);

  // Round to a whole number of points, clamp into the legal
  // range, then shade one point from seat 2, which loses ties:
  // a tied bid from seat 2 pays full price for a loss.
  let bid: number = Math.round(cost + alpha * surplus);
  if (bid <= cost) {
    bid = cost + 1;
  }
  if (bid > ceiling) {
    bid = ceiling;
  }
  if (seat === 2 && bid > cost + 1) {
    bid -= 1;
  }

  // Final re-check against every validity rule in the brief.
  if (!Number.isInteger(bid) || bid <= cost || bid > ceiling || size > capacity) {
    return null;
  }
  return bid;
}

function main(): void {
  const inputDir: string = process.env.MAKEFUN_INPUT_DIR || "/input";
  const outputDir: string = process.env.MAKEFUN_OUTPUT_DIR || "/output";

  const inputName: string | undefined = readdirSync(inputDir)
    .filter((name: string): boolean => name.endsWith(".in"))
    .sort()[0];
  if (inputName === undefined) {
    throw new Error(`no .in file in ${inputDir}`);
  }
  const id: string = inputName.slice(0, -".in".length);
  const text: string = readFileSync(join(inputDir, inputName), "utf8");

  const lines: string[] = text.split("\n");
  const n: number = Number.parseInt((lines[0] ?? "").trim(), 10);
  const answers: string[] = [];
  for (let i = 0; i < n; i += 1) {
    const parts: number[] = (lines[i + 1] ?? "")
      .trim()
      .split(/\s+/)
      .map((part: string): number => Number(part));
    const moment: Moment = {
      order: parts[0] ?? NaN,
      size: parts[1] ?? NaN,
      ceiling: parts[2] ?? NaN,
      capacity: parts[3] ?? NaN,
      seat: parts[4] ?? NaN,
    };
    const bid: number | null = decideBid(moment);
    answers.push(bid === null ? "pass" : String(bid));
  }

  mkdirSync(outputDir, { recursive: true });
  writeFileSync(join(outputDir, `${id}.out`), answers.join("\n") + "\n", "utf8");
}

main();
