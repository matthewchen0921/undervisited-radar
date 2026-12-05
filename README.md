# Undervisited Radar — a spike-cleaned trend forecaster for Roblox breakouts

Entry for **Undervisited Radar: Rank the Next Roblox Breakout**
(make.fun competition `u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4`).

`main.py` is a Python 3.13 standard-library-only program. It reads one
snapshot of Roblox game records from `/input/<id>.in` and writes
`{"ranked": [...]}` — at most 10 game ids, likeliest breakout first —
to `/output/<id>.out`. Only games with under 25,000 total visits are
eligible. An empty list is written when no game looks like a breakout.

## Method

The parameters were fitted on the kit's 12 public practice snapshots,
which carry the true 30-day outcomes for every game.

1. **Spike-clean** each game's 14 daily counts: any day above 3x the
   series median is replaced by the median. A one-day spike (a game
   that jumps to 10,000 visits for a day and then fades) carries no
   signal; what matters is the sustained trend underneath it.
2. **Fit a log-linear trend** to the cleaned daily counts and take the
   fitted level at the snapshot day plus the daily growth rate.
   Games with more than half their days at zero (brand-new launches
   with 1–3 days of history) have a zero median, so the cleaning
   zeroes them and they project to nothing.
3. **Persistence**: a game's growth is scaled by how many of its
   visits became favorites and by its average session length — the
   two staying-power signals the brief names. Persistence is
   `clip(1 + 6·(fav_ratio − 0.05) + 0.05·(session_min − 13), 0.4, 1.6)`.
4. **Project 30 days** as `level · exp(growth · t)` with the growth
   rate halving every 60 days, sum it, and divide by the visits still
   needed to reach 100,000. That ratio is the game's breakout
   coverage.
5. **Rank** eligible games by coverage, keep the top 10 with coverage
   at least 2.0, and write them. If none reaches 2.0, write an empty
   list.

Fitted parameters: daily log-growth capped at 0.25/day, floored at
−0.02/day; growth halflife 60 days; coverage threshold 2.0. The fitted
model is not knife-edge: it still passes all 13 public cases at their
bars with growth cap 0.20–0.30, favorites weight 4–8, threshold 2.0–2.2.

## Verification (kit's own checker)

`node examples/reference/checker/pack/main.ts <input> <reference> <answer>`

All 13 public cases pass their bars (scores re-verified on this
recorded rebuild — see the build status file for the exact numbers):

- Worked example (ex1): 1.0000 (bar 1.0)
- Practice breakout weeks p01–p09: 0.45–0.77 (bar 0.4)
- Practice nothing-broke-out weeks p10–p12: 1.0000 each (empty list
  is the right answer)

Runtime is about 0.04 s on a 340-game snapshot (cap 2 s). Two runs
produce identical bytes: deterministic, no randomness, no network.

## Honest limits

Brand-new launches and flat games that rise only after the snapshot
cannot be seen in the data and are not chased — practice data shows a
1-day-old game's first-day count does not predict breakout (828 visits
on day one led to 428k total; 1,544 on day one led to 13k). Picking
them would be lottery tickets that dilute the ranking and risk a pick
in a nothing-broke-out week.

## Run it

    python3 main.py <snapshot.json> <answer.json>

With no arguments it reads the snapshot the grader mounts at
`/input/<id>.in` and writes `/output/<id>.out` (snapshot on stdin and
answer on stdout as a local fallback).
