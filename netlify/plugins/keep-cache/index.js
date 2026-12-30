// Keeps the build's lookup results (Deezer, setlist.fm, Discogs, Ticketmaster)
// between Netlify builds, so each build only looks up what's new or out of date.
// Also pulls gig submissions (from the "Submit a gig" form, stored in Netlify Blobs)
// into data/gig_submissions.json for build.py to check and publish.
const fs = require("fs");
const crypto = require("crypto");
const FILES = ["data/deezer.json", "data/scene_fans.json", "data/scene_mb.json", "data/scene_history.json", "data/deezer_checked.json", "data/setlists.json", "data/discogs.json", "data/discogs_releases.json", "data/ticketmaster.json", "data/geo.json", "data/gig_archive.json", "data/artists_seen.json", "data/followable_cache.json", "data/quiet_indexed.json", "data/deezer_albums.json", "data/deezer_related.json", "data/lastfm_tags.json", "data/mb_tags.json", "data/vote_pairs.json", "data/indexnow_seen.json", "data/venue_gigs_seen.json", "data/wiki_photos.json", "data/band_submissions.json", "data/nz/ticketmaster.json", "data/nz/geo.json", "data/nz/gig_archive.json"];

// Deletes an old submission. Netlify doesn't always let a build delete from this store (401, Dec 2026), and that error used to
// stop the whole pull, so no submitted gig went live. The old one is left out of the build either way.
async function tidy(store, key) {
  try { await store.delete(key); } catch (e) { console.log("old submission not deleted, left out: " + e.message.slice(0, 80)); }
}

async function pullSubmissions(constants) {
  try {
    const { getStore } = await import("@netlify/blobs");
    const opts = { name: "gig-submissions" };
    if (constants.SITE_ID && constants.NETLIFY_API_TOKEN) { opts.siteID = constants.SITE_ID; opts.token = constants.NETLIFY_API_TOKEN; }
    const store = getStore(opts);
    const { blobs } = await store.list();
    const today = new Date().toISOString().slice(0, 10);
    const out = [];
    for (const b of blobs) {
      const x = await store.get(b.key, { type: "json" });
      if (!x) continue;
      if (x.date && x.date < today) { await tidy(store, b.key); continue; } // show has happened: leave it out
      const { email, ...rest } = x; // emails stay private: only a hash goes to the build, for spam limits
      rest.key = b.key;
      rest.email_hash = email ? crypto.createHash("sha256").update(String(email).toLowerCase()).digest("hex").slice(0, 16) : "";
      out.push(rest);
    }
    fs.writeFileSync("data/gig_submissions.json", JSON.stringify(out));
    console.log(`gig submissions: ${out.length} pulled`);
  } catch (e) {
    console.log("gig submissions: skipped (" + e.message + ")");
  }
}

// "Tell us your local venues" suggestions -> data/venue_suggestions.json (no emails). Kept 120 days.
async function pullVenues(constants) {
  try {
    const { getStore } = await import("@netlify/blobs");
    const opts = { name: "venue-suggestions" };
    if (constants.SITE_ID && constants.NETLIFY_API_TOKEN) { opts.siteID = constants.SITE_ID; opts.token = constants.NETLIFY_API_TOKEN; }
    const store = getStore(opts);
    const { blobs } = await store.list();
    const cutoff = new Date(Date.now() - 120 * 864e5).toISOString();
    const out = [];
    for (const b of blobs) {
      const x = await store.get(b.key, { type: "json" });
      if (!x) continue;
      if ((x.received || "") < cutoff) { await tidy(store, b.key); continue; }
      const { email, ...rest } = x;
      out.push(rest);
    }
    fs.writeFileSync("data/venue_suggestions.json", JSON.stringify(out));
    console.log(`venue suggestions: ${out.length} pulled`);
  } catch (e) {
    console.log("venue suggestions: skipped (" + e.message + ")");
  }
}

module.exports = {
  async onPreBuild({ utils, constants }) {
    for (const f of FILES) {
      if (await utils.cache.restore(f)) console.log(`keep-cache: restored ${f}`);
    }
    await pullSubmissions(constants || {});
    await pullVenues(constants || {});
  },
  async onPostBuild({ utils }) {
    for (const f of FILES) {
      if (await utils.cache.save(f)) console.log(`keep-cache: saved ${f}`);
    }
  },
  // After the site is live: tell IndexNow (Bing and others) about today's new pages (site/indexnow.json, made by build.py).
  async onSuccess({ constants }) {
    try {
      const j = JSON.parse(fs.readFileSync((constants && constants.PUBLISH_DIR || "site") + "/indexnow.json", "utf8"));
      if (!j.urls || !j.urls.length) return;
      const r = await fetch("https://api.indexnow.org/indexnow", {
        method: "POST", headers: { "Content-Type": "application/json; charset=utf-8" },
        body: JSON.stringify({ host: "livelouder.com.au", key: j.key, keyLocation: `https://livelouder.com.au/${j.key}.txt`, urlList: j.urls }),
      });
      console.log(`indexnow: sent ${j.urls.length} pages, answer ${r.status}`);
    } catch (e) {
      console.log("indexnow: skipped (" + e.message + ")");
    }
  },
};
