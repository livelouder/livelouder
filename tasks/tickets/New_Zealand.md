New Zealand ticket link check for livelouder.co.nz, the New Zealand side of Live Louder, Mick Wells's gig guide. On 28 Dec 2026 Mick asked for this: every "Get tickets" button must open somewhere that sells tickets to that exact show. It publishes automatically. Nobody is watching: don't ask questions, make sensible calls. "Today" is the date in Pacific/Auckland.

SETUP: call add_repo for owner "livelouder", repo "livelouder" with access "push", git clone --depth 1, work on main. Commit as user.name "Mick Wells", user.email "livelouder@users.noreply.github.com". DEPLOYS COST MONEY: every commit message MUST end with "[skip netlify]" (the 7am and 6:30pm Sydney rebuilds publish it). `git pull --rebase origin main` right before writing data files, re-read, apply, push; if rejected, pull and re-apply. Write JSON with indent=1, ensure_ascii=False, trailing newline.

READING PAGES: use WebFetch first, asking for one line: act, date, venue, and whether tickets are on sale, sold out, cancelled, postponed or free. If it fails, is rate-limited or shows only a loading screen (Eventfinda, Flicket, San Fran, Ticketek), open the page in the cloud browser (mcp__remote-browser__ tools; load with ToolSearch) if you have it; Flicket needs about 3 seconds to load. This task does NOT need Mick's computer. Ticketmaster can't be opened from here: search the web for the act, venue and "Ticketmaster" instead, and leave the link alone unless there's clear news. A page you couldn't read is "not checked": never call it good or bad, and never try to get round a block or a robot check. Moshtix pages carry a hidden "Tickets no longer available" message on every event: ignore it. "Allocation Exhausted" on every general ticket type means sold out.

EACH RUN
1. `NO_GEOCODE=1 python3 -W ignore build.py` (must print "built:" and "built nz:"), then `python3 scripts/ticket_link_list.py`, `python3 scripts/ticket_audit.py site/nz`.
2. OPEN the links it lists (up to 45, soonest first). For each, check: right act, date and venue; tickets really sold there (not a home page, news, a general what's-on page or a gig guide); not cancelled, postponed, sold out or free.
3. UNDER THE RADAR: fetch https://www.undertheradar.co.nz/utr/ticket and compare it with the script's list (ticket number, date, act). Open the page of any that's missing or different.
4. FIX in data/nz/gigs_found.json (or data/nz/festivals.json):
   - Cancelled: remove the gig, and fix any story in data/nz/news.json that still says it's on. Postponed with a new date: change the date. Confirm it on the seller's or venue's own page.
   - Sold out: "soldout": true. Back on sale: false.
   - Free or door sales only: use the venue's or festival's own page as "url" with "linktype": "venue", and "info": "Free entry" or "Door sales only".
   - Wrong show, or not a seller: find the seller's page for that show from the act's, venue's or promoter's own page and use that. If you can't find one, use the venue's page with "linktype": "venue".
   - Not live music (comedy, podcasts, theatre): remove it.
   - Festival: "tickets" must be the seller's page. Free or not on sale yet: "no_tickets": true, which hides the button. When it goes on sale, remove "no_tickets" and add "tickets".
   Never guess a URL: only use ones you saw. Never link resale sites.
5. WRONG ACTS: for links the script lists under "Address names a different act" or as SHARED (both countries), open the first link (the bit.ly, frntr.co or venue page), see where it really goes, and set data/ticket_links.json "<first link>": {"to": "<seller page for that act>" or null if it isn't clear, "at": "<today>", "v": 4}. Some are fine (an event's name can differ from the act's): leave those.
6. TICKETEK: ticketek.com.au links earn commission through the Impact link, which build.py adds by itself. ticketek.co.nz links go straight to Ticketek for now: Ticketek NZ is a separate Impact program that Mick hasn't joined yet. Never put a ticketek.co.nz link through the Australian tracking link: it shows an error page.
7. RECORD every link you opened in data/nz/ticket_checks.json: {"<link exactly as the script printed it>": {"at": "<today>", "ok": true/false, "why": "<a few words>"}}. Don't record ones you couldn't read. Drop entries older than 60 days.
8. Rebuild, run the audit again ("Broken rules" must be none), commit ("NZ ticket check: N opened, M fixed [skip netlify]") and push.

FINISH with one short message for Mick's phone. All good: "NZ tickets: 45 links checked, all good." Otherwise say what was wrong and what you did, by act (at most 6), then how many couldn't be opened. If something urgent is still wrong, put it first.
