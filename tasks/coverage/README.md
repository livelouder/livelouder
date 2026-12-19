# Coverage tasks (Dec 2026)

One scheduled task per capital (metro gigs) and one per state for regional and rural areas. Each scheduled task's
prompt only says which file here to follow, so the rules live in one place: change a file here and the next run uses it.

Main job since 20 Dec 2026 (searches focused on the next 7 days; later gigs found along the way are still added): find real gigs listed elsewhere (Moshtix above all, which the fetcher can't read, and
local gig guides) but missing from Live Louder, and add them with proper ticket links; then start times; then
venues with no readable listing. New venues come from those real gigs rather than from guessing names.

Scorecard: `python3 scripts/coverage.py` (a line per capital and per state's regional areas).
