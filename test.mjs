// Tests for main.ts, the deterministic BotArena bidding strategy.
//
// The grader shows the program duel moments (order size ceiling
// capacity seat), one per line in /input/<id>.in, and checks every
// answer in /output/<id>.out: "pass", or a whole-number bid above
// cost (3 * size), at or below the ceiling, with size no more than
// the capacity left.  It runs every test twice and requires
// byte-identical output, and on an every-combination test the
// strategy must bid at least once.  These tests mirror that:
//
//   1. pass wherever no valid bid exists;
//   2. boundary cases (ceiling = cost + 1, capacity = size);
//   3. legality over every size x ceiling x capacity combination,
//      with at least one bid among them;
//   4. byte-identical output across two runs;
//   5. the worked examples from the README, including seat-2
//      tie shading (seat 1 wins equal bids, so seat 2 bids one
//      point less, never to or below cost);
//   6. a single-moment input.
//
// Inputs are built in temp directories and passed through
// MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR, which default to /input
// and /output in the grader.  Run with: node test.mjs

import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const mainTs = join(here, "main.ts");

let failures = 0;
function check(name, condition, detail = "") {
  if (condition) {
    console.log(`ok - ${name}`);
  } else {
    failures += 1;
    console.log(`FAIL - ${name}${detail ? ` (${detail})` : ""}`);
  }
}

// Run main.ts once on the given moments ([order, size, ceiling,
// capacity, seat] rows) and return the raw output text plus the
// parsed answer lines.
function run(moments, id = "case") {
  const root = mkdtempSync(join(tmpdir(), "botarena-test-"));
  const inputDir = join(root, "input");
  const outputDir = join(root, "output");
  mkdirSync(inputDir);
  mkdirSync(outputDir);
  const input =
    `${moments.length}\n` + moments.map((m) => m.join(" ")).join("\n") + "\n";
  writeFileSync(join(inputDir, `${id}.in`), input, "utf8");
  execFileSync(process.execPath, [mainTs], {
    env: {
      ...process.env,
      MAKEFUN_INPUT_DIR: inputDir,
      MAKEFUN_OUTPUT_DIR: outputDir,
    },
    stdio: "pipe",
  });
  const raw = readFileSync(join(outputDir, `${id}.out`), "utf8");
  const lines = raw.endsWith("\n") ? raw.slice(0, -1).split("\n") : raw.split("\n");
  return { raw, lines };
}

function isValidAnswer(answer, [, size, ceiling, capacity]) {
  if (answer === "pass") return true;
  if (!/^[0-9]+$/.test(answer)) return false;
  const bid = Number(answer);
  return (
    Number.isInteger(bid) &&
    String(bid) === answer && // no leading zero / sign / decimal point
    bid > 3 * size &&
    bid <= ceiling &&
    size <= capacity
  );
}

function hasValidBid([, size, ceiling, capacity]) {
  return ceiling > 3 * size && size <= capacity;
}

// 1. No valid bid exists -> must pass: ceiling at or below cost,
//    size above the capacity left, and both at once.
{
  const moments = [
    [1, 3, 9, 24, 1], // ceiling == cost (9)
    [1, 3, 8, 24, 2], // ceiling below cost
    [30, 5, 15, 24, 1], // ceiling == cost (15)
    [30, 5, 28, 4, 1], // capacity 4 < size 5
    [30, 5, 28, 0, 2], // no capacity at all
    [15, 4, 12, 2, 1], // ceiling == cost and capacity short
  ];
  const { lines } = run(moments);
  check(
    "pass where no valid bid exists",
    lines.length === moments.length && lines.every((a) => a === "pass"),
    lines.join(","),
  );
}

// 2. Boundaries: ceiling one above cost leaves exactly one valid
//    bid (cost + 1 == ceiling) from either seat; capacity exactly
//    the size can bid, one short cannot.
{
  const moments = [
    [30, 3, 10, 3, 1], // only bid 10 is valid; last order, capacity == size
    [30, 3, 10, 3, 2], // same from seat 2: shading must not break it
    [30, 3, 10, 2, 1], // capacity one short -> pass
    [1, 1, 28, 24, 1], // exceptional order -> a bid well inside (3, 28]
    [30, 5, 20, 5, 2], // final order, capacity == size -> bid in (15, 20]
  ];
  const { lines } = run(moments);
  check("ceiling = cost + 1 bids exactly the ceiling", lines[0] === "10", lines[0]);
  check("seat-2 shading never bids at or below cost", lines[1] === "10", lines[1]);
  check("capacity one short of size passes", lines[2] === "pass", lines[2]);
  check(
    "exceptional first order gets a legal bid",
    lines[3] !== "pass" && isValidAnswer(lines[3], moments[3]),
    lines[3],
  );
  check(
    "final order with capacity == size gets a legal bid",
    lines[4] !== "pass" && isValidAnswer(lines[4], moments[4]),
    lines[4],
  );
}

// 3. Every combination (size 1-5 x ceiling 8-28 x capacity 0-24,
//    seats alternating): every answer legal, pass wherever no
//    valid bid exists, and at least one bid overall -- a bidding
//    strategy bids.
{
  const moments = [];
  for (let size = 1; size <= 5; size += 1) {
    for (let ceiling = 8; ceiling <= 28; ceiling += 1) {
      for (let capacity = 0; capacity <= 24; capacity += 1) {
        // An order number this capacity can be reached at.
        const spent = 24 - capacity;
        const order = Math.min(30, Math.floor(spent / 5) + 1);
        moments.push([order, size, ceiling, capacity, (size + ceiling + capacity) % 2 + 1]);
      }
    }
  }
  const { lines } = run(moments, "sweep");
  check("every-combination answer count", lines.length === moments.length);
  const illegal = moments.filter((m, i) => !isValidAnswer(lines[i], m));
  check(
    "every-combination answers all legal",
    illegal.length === 0,
    illegal.slice(0, 3).map((m) => m.join(" ")).join("; "),
  );
  const forced = moments.filter((m, i) => !hasValidBid(m) && lines[i] !== "pass");
  check("every-combination passes where no bid exists", forced.length === 0);
  const bids = lines.filter((a) => a !== "pass").length;
  check("every-combination has at least one bid", bids >= 1, `${bids} bids`);
  console.log(`   (${bids} bids out of ${moments.length} combinations)`);
}

// 4. Determinism: two runs on the same 30-order input write
//    identical bytes, and every answer is legal.
{
  const moments = [];
  for (let order = 1; order <= 30; order += 1) {
    moments.push([order, (order % 5) + 1, 8 + ((order * 7) % 21), 24 - (order % 9), (order % 2) + 1]);
  }
  const first = run(moments, "duel");
  const second = run(moments, "duel");
  check("two runs write identical bytes", first.raw === second.raw);
  check(
    "duel answers all legal",
    moments.every((m, i) => isValidAnswer(first.lines[i], m)),
  );
}

// 5. Worked examples from the README (start of duel, 24 capacity,
//    30 orders left, lambda about 2.30), from seat 1 and seat 2.
//    Seat 2 shades one point because seat 1 wins equal bids.
{
  const moments = [
    [1, 1, 28, 24, 1], // surplus/unit 25.0 -> 13
    [1, 1, 28, 24, 2], // same, seat 2 -> 12
    [1, 2, 24, 24, 1], // surplus/unit 9.0 -> 14
    [1, 3, 24, 24, 1], // surplus/unit 5.0 -> 18
    [1, 5, 28, 24, 1], // surplus/unit 2.6 -> 25
    [1, 5, 20, 24, 1], // surplus/unit 1.0 -> pass (capacity is worth more)
    [30, 5, 20, 24, 1], // same order last -> 16 (use it or lose it)
  ];
  const expected = ["13", "12", "14", "18", "25", "pass", "16"];
  const { lines } = run(moments, "examples");
  check(
    "README worked examples",
    JSON.stringify(lines) === JSON.stringify(expected),
    lines.join(","),
  );
}

// 6. Single moment (N = 1): size 2, ceiling 8, capacity 2 -- cost
//    is 6, so the only valid bids are 7 and 8; either is legal.
{
  const moment = [30, 2, 8, 2, 1];
  const { lines } = run([moment]);
  check(
    "single moment answered legally",
    lines.length === 1 && isValidAnswer(lines[0], moment),
    lines[0],
  );
}

if (failures > 0) {
  console.log(`\n${failures} test(s) failed`);
  process.exit(1);
}
console.log("\nall tests passed");
