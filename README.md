# 0/1 Knapsack Blitz — Fastest Exact Solver

[![make.fun](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/lolsjjj/makefun-knapsack-blitz/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/lolsjjj/makefun-knapsack-blitz/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

Entry for the make.fun bounty [0/1 Knapsack Blitz: Fastest Solver Wins](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313): an exact 0/1 knapsack solver in Python 3.13, standard library only.

## I/O (kit rules override the brief)

The kit's `competition.yaml` / `RULES.txt` state that entries **read a file and
write a file, not standard input and output**: the program reads the batch of
cases from the only file in `/input` (`/input/<id>.in`) and writes one answer
line per case to `/output/<id>.out`. Standard input is closed and standard
output is not read. `main.py` follows the kit: it reads `/input/<id>.in` and
writes `/output/<id>.out`.

Input format: first integer `T`, then per case `N` and `W`, then `N` lines of
`weight value`. Output: one line per case, the maximum total value within
capacity `W`.

## The four-bounds guarantee (kit rules)

The kit guarantees every case meets at least one of four bounds, so an exact
method is always fast (quoted from `RULES.txt`: "Every case meets one or
more of the four bounds above: n × W ≤ 2,000,000, n × the usable items'
total value ≤ 2,000,000, n ≤ 30, or the usable items' total weight ≤ W (n
counts the usable items, those of weight at most W)"). The solver's dispatch
is built on exactly this: whenever any bound holds, one of the exact methods
below is available and is chosen, so the Pareto fallback at the end is
unreachable on any well-formed test.

## Algorithm

Per case, the solver first drops unusable items (weight > `W`) and zero-value
items, then picks the cheapest exact method for that case:

- **All usable items fit** (`total weight <= W`): the answer is the sum of
  values — O(n).
- **Weight DP** when `n * W` is small: classic DP over capacities, with the
  inner loop as a single list comprehension
  (`dp[w:] = [max(a, b + v) for a, b in zip(dp[w:], dp)]`).
- **Value DP** when `n * total_value` is small: `dp[v]` = minimum weight
  achieving exactly value `v`, same list-comprehension form — but only the
  reachable range is updated: after the processed items are worth `cur` in
  total, no value above `cur` is reachable, so each update covers
  `dp[v .. cur + v]` instead of the whole array. This is still exact and
  roughly halves the cell work (see Speed).
- **Meet-in-the-middle** when `n <= 40` and both DPs are too big: each half's
  subset sums are Pareto-pruned (sorted by weight, strictly increasing
  values), then combined with binary search.
- **Pareto-frontier DP** as an exact safety net for anything else — guarded
  (see Safety net below), so it can degrade gracefully instead of timing
  out the whole test if a case ever breaks the kit's guarantee.

Fast paths throughout: one `map(int, data.split())` parse, slice-based item
extraction, no per-item Python loops in the DP inner loops.

## Safety net (guarded Pareto fallback)

The Pareto fallback is only reachable when a case violates **all four** kit
bounds at once: bound (1) makes the weight DP available, bound (2) the value
DP, bound (3) meet-in-the-middle, and bound (4) is answered by the sum
before dispatch. On any test the kit describes, it never runs, and
normal-path answers are byte-identical to the unguarded version.

If it ever does run — a malformed or out-of-spec case — two tripwires stop
it before it can eat the test's time cap (the smallest cap in the kit is
1.0 s):

- **Wall clock**: at most 0.5 s inside one Pareto call, and never past
  0.85 s into the run (measured from import, i.e. process start), leaving
  room to write the output file.
- **Frontier size**: the run stops if the frontier passes 250,000 states.

On tripping, it returns the best feasible value found so far: the frontier's
best value (subsets of the items processed so far) or a value-density greedy
pass over all items, whichever is larger. The output is still one legal
integer per case — it can only be suboptimal in that already-out-of-spec
situation, instead of the whole test timing out and scoring nothing.

## Correctness (differential testing)

- All 4 public examples pass byte-for-byte against `examples/reference/`
  (`ex1-brief`, `ex2-brief`, `ex3-edges`, `p1-practice`).
- 730 randomized differential cases, 100% match against independent
  references: 500 small cases (N ≤ 18, incl. W = 0, W = 10^18, zero-weight
  items, zero values, equal items) vs a Pareto-pruned subset enumerator;
  120 medium cases vs a textbook loop DP; 60 meet-in-the-middle shapes
  (N = 21–30, weights 10^11–10^12) vs the subset enumerator; 40 value-DP
  shapes (values 1–4, weights 10^9–10^12) vs a textbook value DP; 10 cases
  with N = 35–40 vs the subset enumerator.
- Every generated hidden-test-shaped file below was also checked against an
  independent reference (naive DP / subset enumerator / direct sum): 0
  mismatches.
- The repair pass (guarded Pareto fallback, reachable-range value DP) was
  re-verified before submission: 50 fresh random small cases vs brute
  force, 0 mismatches; 20 mixed-shape cases checked byte-for-byte against
  the pre-repair solver, 0 mismatches; the three re-measured speed files
  also produce byte-identical output to the pre-repair solver.

## Speed (local runs, end to end including Python startup)

Generated files shaped like the kit's 10 hidden tests, timed best of 3:

| file | shape | time | cap |
| --- | --- | --- | --- |
| f-small1500 | 1,500 small cases | 45 ms | 1.5 s |
| f-allfit | 3 × 15,000 items, all fit | 68 ms | 1.5 s |
| f-250usable | N = 20,000, W = 4,000, 250 usable | 86 ms | 1.5 s |
| f-mixed40 | 40 mixed cases | 72 ms | 1.5 s |
| f-mitm | N = 26 / 28 / 30, huge W | 126 ms | 1.6 s |
| f-150x8000 | N = 150, W = 8,000 | 87 ms | 1.6 s |
| f-w60 | N = 20,000, W = 60 | 113 ms | 1.6 s |
| f-20cases | 20 × (N = 80–120, W = 500–800) | 99 ms | 1.6 s |
| f-val500 | 2 × (N = 500, values 1–4) | 156 ms | 1.6 s |
| f-edges16 | 16 hand-made edge cases | 30 ms | 1.0 s |

Even the slowest file is ~10× inside its cap locally; the grader runs slower,
but the margin holds (the kit notes the grader is ~4–5× slower than a fast
laptop and counts interpreter startup against the cap).

### After the repair pass (re-measurement of the slowest shapes)

| file | shape | before | after | cap |
| --- | --- | --- | --- | --- |
| f-val500 | 2 × (N = 500, values 1–4) — value DP | 156 ms | 94 ms | 1.6 s |
| f-mitm | N = 26 / 28 / 30, huge W — meet-in-the-middle | 126 ms | 130 ms | 1.6 s |
| f-w60 | N = 20,000, W = 60 — weight DP | 113 ms | 108 ms | 1.6 s |

What the repair changes, and why no slowdown is expected: the value DP now
updates only the reachable range, roughly halving its cell work, so f-val500
should drop noticeably; the meet-in-the-middle and weight-DP paths are
untouched by the repair, so f-mitm and f-w60 should re-measure the same
within noise. The Pareto guard adds one `time.monotonic()` call per item
only on the fallback path, which well-formed tests never enter.

## Files

- `main.py` — the solver (Python 3.13, standard library only).
- `README.md` — this file.
- `LICENSE` — MIT.
- `.makefun/owner.json` — the submitting account's bound wallet.
