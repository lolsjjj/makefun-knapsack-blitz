"""Exact 0/1 knapsack solver.

make.fun bounty: 0/1 Knapsack Blitz (fastest solver wins).

I/O (per the kit's competition.yaml / RULES.txt, which override the brief's
stdin/stdout wording): the program reads the batch of cases from the only
file in /input (named /input/<id>.in) and writes one answer line per case
to /output/<id>.out. Standard input is closed and standard output is not
read, so nothing is printed.

Input format: first integer T, then per case N and W, then N lines of
(weight, value). Every case meets at least one of four bounds (kit rules):
n*W <= 2,000,000, n*total_value <= 2,000,000, n <= 30, or every usable
item fits. The solver picks, per case, the cheapest exact method:

  * all usable items fit -> sum of values;
  * weight DP (list-comprehension inner loop) when n*W is small;
  * value DP (min weight per value) when n*total_value is small;
  * meet-in-the-middle (Pareto-pruned subset lists + binary search) for
    small n with huge W and values;
  * Pareto-frontier DP as a safety net for anything else.

Repair pass (second genuine revision of the built solver):

  * The Pareto fallback is guarded now. It is only reachable when a case
    violates all four kit bounds -- the dispatch below picks an exact
    method whenever any bound holds -- so on any well-formed test it
    never runs and normal-path answers are unchanged. If it ever does
    run, a wall-clock deadline (0.5 s per call, never past 0.85 s into
    the run) and a frontier-size cap (250,000 states) stop it before it
    can eat the test's time cap, and it degrades to the best feasible
    value found so far: the frontier's best value, or a value-density
    greedy pass over all items, whichever is larger. The output stays
    one legal integer per case; it can only be suboptimal in that
    already-out-of-spec situation, instead of timing out the whole test.
  * The value DP now only touches the range that can change: after the
    processed items are worth `cur` in total, no value above `cur` is
    reachable, so each update covers dp[v .. cur + v] instead of the
    whole array. This is still exact (dp[v] is the minimum weight for
    exactly value v, unreachable entries stay at infinity) and roughly
    halves the cell work -- the slowest test shape is a value-DP case.

Standard library only. No output to stdout; answers go to the file.
"""

import os
import time
from bisect import bisect_right

_INF = 1 << 62

# Wall clock at import, i.e. essentially process start. The Pareto guard
# below is measured against it so a runaway fallback can never eat a whole
# test's time cap (the smallest cap in the kit is 1.0 s).
_T0 = time.monotonic()

# Pareto fallback guard: at most this long inside one _solve_pareto call,
# and never past this far into the run. Both sit far below the 1.0 s
# smallest cap, leaving room to write the output file.
_PARETO_CALL_BUDGET = 0.5
_PARETO_RUN_BUDGET = 0.85
# Frontier-size guard: a second, memory-shaped tripwire for the same
# fallback (a frontier this large is already far past anything the kit's
# bounds can produce).
_PARETO_FRONTIER_CAP = 250000


def _solve_weight(items, W):
    """DP over capacities. items: list of (weight, value), 1 <= w <= W."""
    dp = [0] * (W + 1)
    for w, v in items:
        # dp[i] = max(dp[i], dp[i - w] + v) for i >= w.
        # RHS is fully built before the slice assignment, so the old
        # dp values are used throughout.
        dp[w:] = [a if a >= b + v else b + v
                  for a, b in zip(dp[w:], dp)]
    return dp[W]


def _solve_value(items, W):
    """DP over values: dp[v] = min weight achieving exactly value v.

    Only the reachable range is updated: after the processed items are
    worth `cur` in total, no value above `cur` is reachable, so the
    update for a new item (w, v) only needs x in [v, cur + v], reading
    dp[0 .. cur]. Entries above the running total stay at infinity, so
    the result is identical to updating the whole array, at roughly
    half the cell work.
    """
    total_v = 0
    for _, v in items:
        total_v += v
    dp = [_INF] * (total_v + 1)
    dp[0] = 0
    cur = 0
    for w, v in items:
        dp[v:cur + v + 1] = [a if a <= b + w else b + w
                             for a, b in zip(dp[v:cur + v + 1], dp[:cur + 1])]
        cur += v
    # Largest value whose minimum weight fits the capacity.
    return max((v for v, d in enumerate(dp) if d <= W), default=0)


def _pareto_subsets(part, W):
    """All subset (weight, value) pairs of part, Pareto-pruned.

    Sorted by weight with strictly increasing values, so a pair is kept
    only when no lighter-or-equal pair has at least its value.
    """
    sums = [(0, 0)]
    for w, v in part:
        sums += [(sw + w, sv + v) for sw, sv in sums if sw + w <= W]
    sums.sort()
    out = []
    best = -1
    for w, v in sums:
        if v > best:
            out.append((w, v))
            best = v
    return out


def _solve_mitm(items, W):
    """Meet in the middle for small n and huge W / values."""
    h = len(items) // 2
    left = _pareto_subsets(items[:h], W)
    right = _pareto_subsets(items[h:], W)
    rw = [w for w, _ in right]
    best = 0
    for w, v in left:
        i = bisect_right(rw, W - w) - 1
        if i >= 0:
            tot = v + right[i][1]
            if tot > best:
                best = tot
    return best


def _greedy(items, W):
    """Value-density greedy: a feasible value, used only by the Pareto
    fallback. Items are taken in decreasing value-per-weight order while
    they fit, so the result is always a legal (if not optimal) answer."""
    best = 0
    room = W
    for w, v in sorted(items,
                       key=lambda iv: iv[1] / iv[0] if iv[0] else float("inf"),
                       reverse=True):
        if w <= room:
            room -= w
            best += v
    return best


def _solve_pareto(items, W):
    """Pareto-frontier DP: exact fallback, frontier kept sorted by weight
    with strictly increasing values.

    Guarded: this path is only reachable when a case violates every one
    of the kit's four bounds (see solve_case), so on any well-formed test
    it never runs. If it does run and threatens the time cap -- the
    frontier exploding, or the wall clock passing the deadline -- it
    stops early and returns the best feasible value found so far: the
    frontier's best value (subsets of the items processed so far) or a
    value-density greedy over all items, whichever is larger. The answer
    is then a legal integer line and may be suboptimal, instead of the
    whole test timing out.
    """
    deadline = time.monotonic() + _PARETO_CALL_BUDGET
    run_deadline = _T0 + _PARETO_RUN_BUDGET
    if run_deadline < deadline:
        deadline = run_deadline
    frontier = [(0, 0)]
    for w, v in items:
        new = [(fw + w, fv + v) for fw, fv in frontier if fw + w <= W]
        merged = []
        i = j = 0
        lf = len(frontier)
        ln = len(new)
        while i < lf and j < ln:
            if frontier[i][0] <= new[j][0]:
                merged.append(frontier[i])
                i += 1
            else:
                merged.append(new[j])
                j += 1
        if i < lf:
            merged.extend(frontier[i:])
        if j < ln:
            merged.extend(new[j:])
        pruned = []
        best = -1
        for fw, fv in merged:
            if fv > best:
                pruned.append((fw, fv))
                best = fv
        frontier = pruned
        if len(frontier) > _PARETO_FRONTIER_CAP \
                or time.monotonic() > deadline:
            return max(frontier[-1][1], _greedy(items, W))
    return frontier[-1][1]


def solve_case(items, W):
    """items: list of (weight, value) raw; returns the exact optimum."""
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    if not usable:
        return 0
    total_w = 0
    total_v = 0
    for w, v in usable:
        total_w += w
        total_v += v
    if total_w <= W:
        return total_v
    n = len(usable)
    # Estimated cell/element counts; the kit guarantees one bound holds.
    cw = n * W if n * W <= 3000000 else None
    cv = n * total_v + total_v if n * total_v <= 3000000 else None
    cm = (1 << (n // 2)) * 10 if n <= 40 else None
    if cm is not None and (cw is None or cm <= cw) \
            and (cv is None or cm <= cv):
        return _solve_mitm(usable, W)
    if cw is not None and (cv is None or cw <= cv):
        return _solve_weight(usable, W)
    if cv is not None:
        return _solve_value(usable, W)
    if cm is not None:
        return _solve_mitm(usable, W)
    # Only reachable when the case violates all four kit bounds (no bound
    # holds, so none of the methods above was available); _solve_pareto
    # is guarded against that situation.
    return _solve_pareto(usable, W)


def main():
    in_dir = os.environ.get("KNAPSACK_INPUT_DIR", "/input")
    out_dir = os.environ.get("KNAPSACK_OUTPUT_DIR", "/output")
    names = sorted(os.listdir(in_dir))
    name = names[0]
    in_path = os.path.join(in_dir, name)
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    out_path = os.path.join(out_dir, out_name)

    with open(in_path, "rb") as f:
        nums = list(map(int, f.read().split()))

    pos = 0
    t = nums[0] if nums else 0
    pos = 1
    answers = []
    for _ in range(t):
        n = nums[pos]
        w_cap = nums[pos + 1]
        pos += 2
        chunk = nums[pos:pos + 2 * n]
        pos += 2 * n
        items = list(zip(chunk[0::2], chunk[1::2]))
        answers.append(str(solve_case(items, w_cap)))

    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w") as f:
        f.write("\n".join(answers))
        if answers:
            f.write("\n")


if __name__ == "__main__":
    main()
