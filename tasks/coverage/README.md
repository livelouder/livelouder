# Coverage tasks (Dec 2026)

One scheduled task per capital (metro gigs) and one per state for regional and rural areas. Each scheduled task's
prompt only says which file here to follow, so the rules live in one place: change a file here and the next run uses it.

Main job since 20 Dec 2026 (searches focused on the next 7 days; later gigs found along the way are still added): find real gigs listed elsewhere (Moshtix above all, which the fetcher can't read, and
local gig guides) but missing from Live Louder, and add them with proper ticket links; then start times; then
venues with no readable listing. Search budget per run: about 60 for the big capitals (Sydney, Melbourne, Brisbane, Perth, Adelaide) and regional NSW, VIC and QLD; about 40 for the rest. Since 20 Dec 2026 tasks also note ticket prices they see on pages they already have open, as "price_seen" (not shown on the site yet). New venues come from those real gigs rather than from guessing names.

Scorecard: `python3 scripts/coverage.py` (a line per capital and per state's regional areas).

Reading list (24 Dec 2026): the aim is for the free GitHub fetcher to read as many venues as possible, so these tasks search less over time. Step 1 records a venue's own listing page when one is already open for a gig, and step 3 now starts with venues whose only upcoming gigs were found by hand (source "... coverage") and that have no page the fetcher can read. Known gap: Humanitix host pages (events.humanitix.com/host/...) load their events with scripts, so the fetcher reads no gigs from them yet.

New Zealand (26 Dec 2026): New_Zealand.md covers Auckland, Wellington, Christchurch and the other main centres in one task. Its gigs and venues live in data/nz/ and show at /nz/, made by the same build (src/nz.py). To launch it: set "live" to true in data/nz/config.json (adds New Zealand to the Gigs menu and the sitemap, and lets Google list it), and add livelouder.co.nz to the site in Netlify as a domain alias (the redirects are already in netlify.toml).
