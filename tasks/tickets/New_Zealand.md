New Zealand ticket link check for livelouder.co.nz, the New Zealand side of Live Louder, Mick Wells's gig guide. On 28 Dec 2026 Mick asked for this: every "Get tickets" button must open somewhere that sells tickets to that exact show. It publishes automatically. Nobody is watching: don't ask questions, make sensible calls. "Today" is the date in Pacific/Auckland.

SETUP: call add_repo for owner "livelouder", repo "livelouder" with access "push", git clone --depth 1, work on main. Commit as user.name "Mick Wells", user.email "livelouder@users.noreply.github.com". DEPLOYS COST MONEY: every commit message MUST end with "[skip netlify]" (the 7am and 6:30pm Sydney rebuilds publish it). `git pull --rebase origin main` right before writing data files, re-read, apply, push; if rejected, pull and re-apply. Write JSON with indent=1, ensure_ascii=False, trailing newline.

READING PAGES (changed 28 Dec 2026: this task now runs with the built-in browser on Mick's laptop, which opens sellers the web tools can't)
MAIN METHOD: the built-in browser on Mick's computer, the mcp__remote-devices__Claude_Browser__ tools. Load them all at once with ToolSearch (query "mcp__remote-devices__Claude_Browser__", max_results 64). Open the links exactly as scripts/ticket_link_list.py prints them: no searching needed.
a. TRY ONE link before sending a batch. Then about 4 pages per browser_batch (a batch has roughly 50 seconds): navigate, then javascript_tool (javascript_exec):
   await new Promise(r=>setTimeout(r,3500));[location.href,document.title,document.body.innerText.replace(/\s+/g,' ').slice(0,600),[...document.querySelectorAll('a,button')].filter(b=>/buy|ticket|sold out|waitlist|cancel|postpone/i.test(b.innerText||'')).map(b=>b.innerText.trim().slice(0,30)).slice(0,8)]
   Flicket needs the 3 seconds. If the text doesn't settle it, read the whole page with get_page_text.
b. Only read pages: never sign in, choose tickets, fill in a form or press a buy button.
c. TICKETMASTER: open these one at a time, not in a batch. The page may answer 401 and then load by itself: wait 5 seconds and read it once more. If it still isn't the event page, it is "not checked".
d. If a site shows a robot check, a block or an approval request, leave it alone, count it as "not checked" and carry on. Never try to get round one.
e. ORDER: gigs in the next 7 days first, whatever their seller, then the rest soonest first.
f. If the browser drops out partway, keep and record what you had read, then use the backup for the rest.
BACKUP, only when the laptop's browser can't be reached: WebSearch for the act, venue and seller, limited to the seller's site (allowed_domains, e.g. moshtix.co.nz), then WebFetch the result that is that exact show.
- WebFetch only opens addresses that came from a WebSearch result. Links from the script, a file, this task's prompt or a page it has opened are refused with PROVENANCE_REQUIRED (tested on 28 Dec). If WebFetch is only available through a helper agent, the SAME helper must do the search and then open the result.
- Try one link before sending a batch. After the first PROVENANCE_REQUIRED error, stop: don't send that link again or others got the same way.
- At most 100 web calls a run (every WebFetch and WebSearch, including failed ones); stop at 95. Never more than 2 calls on one link that won't open.
- Flicket, Eventfinda and Ticketmaster can't be read this way: leave them "not checked".
- Seeing a show in the search results is not opening its page: it stays "not checked".
- WebFetch sometimes returns an old saved copy, with a note giving the date. If it is more than 2 days old, add "saved copy from <date>" to "why" in the record, and don't mark a gig cancelled, sold out or back on sale from it alone.
Say in the final message if the laptop's browser couldn't be reached, and name any unchecked gigs in the next 7 days.
A page you couldn't read is "not checked": never call it good or bad. Moshtix pages carry a hidden "Tickets no longer available" message on every event: ignore it. "Allocation Exhausted" on every general ticket type means sold out.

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
