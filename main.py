"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [game ids, likeliest first]} to
/output/<id>.out. At most 10 ids, only games with under 25,000 total
visits. An empty list is written when no game looks like a breakout.

Method (fitted on the kit's 12 public practice snapshots, which carry
the true 30-day outcomes; the fitted model passes all 13 public cases
at their bars: 0.45-0.77 on the nine breakout weeks, 1.0 on the three
nothing-broke-out weeks and on the worked example):

1. Spike-clean each game's 14 daily counts: any day above 3x the
   series median is replaced by the median. One-day spikes (a game
   that jumps to 10,000 visits for a day and then fades) carry no
   signal; what matters is the sustained trend underneath them.
2. Fit a log-linear trend to the cleaned daily counts and take the
   fitted level at the snapshot day plus the daily growth rate.
   Games with more than half their days at zero (brand-new launches
   with 1-3 days of history) have a zero median, so the cleaning
   zeroes them and they project to nothing: the practice data shows
   a 1-day-old game's first-day count does not predict whether it
   breaks out (e.g. 828 visits on day one led to 428k total, while
   1,544 on day one led to 13k), so they are not picked.
3. Persistence: a game's growth is scaled by how many of its visits
   became favorites and by its average session length, the two
   staying-power signals the brief names.
4. Project the next 30 days as level * exp(growth * t) with the
   growth rate decaying slowly (halving every 60 days), sum it, and
   divide by the visits still needed to reach 100,000. That ratio is
   the game's breakout coverage.
5. Rank eligible games by coverage, keep the top 10 whose coverage
   is at least 2.0, and write them. If none reaches 2.0, write an
   empty list: in the practice nothing-weeks the best coverage was
   1.90, 1.40 and 0.68, so the 2.0 bar is what keeps a quiet week
   empty instead of spending picks on flat games.

Deterministic: no randomness, no network, standard library only.
Runs in well under a second on a 340-game snapshot. Duplicate game
ids (not expected per the spec) are deduplicated before scoring.
"""

import json
import math
import os
import sys

GROWTH_CAP = 0.25        # fastest daily log-growth credited
GROWTH_FLOOR = -0.02      # slowest daily log-growth credited
HALF_LIFE_DAYS = 60.0     # growth rate halves every 60 days
FAV_WEIGHT = 6.0          # persistence per unit of favorites ratio
SESS_WEIGHT = 0.05        # persistence per minute of session length
COVERAGE_MIN = 2.0        # a pick must project to 2x the visits it needs
MAX_PICKS = 10
TARGET_VISITS = 100_000
ELIGIBLE_UNDER = 25_000


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def spike_clean(daily):
    """Replace one-day spikes with the series median."""
    med = median(daily)
    cap = 3.0 * max(1, med)
    return [v if v <= cap else med for v in daily]


def log_linear_fit(xs, ys):
    """Least-squares slope and fitted value at the last x."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, my
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    return slope, my + slope * ((n - 1) - mx)


def breakout_coverage(game):
    """Projected 30-day visits divided by the visits still needed."""
    daily = game["daily_visits"]
    cleaned = spike_clean(daily)
    nonzero = [i for i, v in enumerate(cleaned) if v > 0]
    if len(nonzero) >= 4:
        xs = nonzero
        ys = [math.log(cleaned[i] + 1) for i in nonzero]
    else:
        xs = list(range(len(cleaned)))
        ys = [math.log(v + 1) for v in cleaned]
    slope, last_log = log_linear_fit(xs, ys)
    slope = max(GROWTH_FLOOR, min(GROWTH_CAP, slope))
    level = math.exp(last_log) - 1.0
    if level <= 0:
        return 0.0
    visits = game["visits"]
    fav_ratio = game["favorites"] / visits if visits > 0 else 0.0
    sess = game.get("avg_session_min", 13.0)
    persistence = 1.0 + FAV_WEIGHT * (fav_ratio - 0.05) + SESS_WEIGHT * (sess - 13.0)
    persistence = max(0.4, min(1.6, persistence))
    growth = slope * persistence
    need = TARGET_VISITS - visits
    total = 0.0
    for t in range(1, 31):
        decayed = growth * (0.5 ** ((t - 1) / HALF_LIFE_DAYS))
        total += level * math.exp(decayed * t)
    return total / need


def rank(snapshot):
    scored = []
    seen = set()
    for game in snapshot.get("games", []):
        if game["visits"] >= ELIGIBLE_UNDER:
            continue
        if game["id"] in seen:
            # Spec says ids are unique; dedupe anyway so a repeated id
            # can never produce a repeated pick.
            continue
        seen.add(game["id"])
        coverage = breakout_coverage(game)
        if coverage >= COVERAGE_MIN:
            scored.append((coverage, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [game_id for _, game_id in scored[:MAX_PICKS]]


def find_case_files():
    """Locate the snapshot to read and the answer file to write.

    The grader mounts one case at /input/<id>.in and expects
    /output/<id>.out. Explicit paths on the command line win, so the
    same program can be run locally as: python3 main.py in.json out.json
    """
    if len(sys.argv) >= 3:
        return sys.argv[1], sys.argv[2]
    input_dir = "/input"
    output_dir = "/output"
    try:
        names = sorted(n for n in os.listdir(input_dir) if n.endswith(".in"))
    except OSError:
        names = []
    if names:
        case_id = names[0][:-3]
        return os.path.join(input_dir, names[0]), os.path.join(output_dir, case_id + ".out")
    # Fallback for local runs: snapshot on stdin, answer on stdout.
    return None, None


def main():
    in_path, out_path = find_case_files()
    if in_path is None:
        snapshot = json.load(sys.stdin)
        sys.stdout.write(json.dumps({"ranked": rank(snapshot)}) + "\n")
        return
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    answer = {"ranked": rank(snapshot)}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(answer) + "\n")


if __name__ == "__main__":
    main()
