// livelouder.co.nz is a second address for this same Netlify site. This shows the New Zealand pages (site/nz/, made by
// src/nz.py) at livelouder.co.nz/..., with the address staying on .co.nz. On livelouder.com.au it only moves /nz/... to the
// .co.nz address once data/nz/config.json says "live": true. (Netlify's own _redirects rules for a second domain were tried
// first, Dec 2026: they load without errors but are ignored.) If this ever fails, visitors get the normal page (onError: bypass).
import cfg from "../../data/nz/config.json" with { type: "json" };
import pages from "../nz-pages.json" with { type: "json" };   // written by the build (src/crosslink.py)

const AU = "https://livelouder.com.au", NZ = "https://livelouder.co.nz";
const DIRS = ["artists", "festivals", "gig", "gigs", "news", "stories", "venues"];                    // folders in site/nz/
const PAGES = ["about", "contact", "for-venues", "how-we-work", "messages", "most-wanted", "my-gigs", "out-soon", "photo-credits", "picks",
  "privacy", "search", "submit-a-gig", "terms", "this-weekend", "tours"];                                // pages in site/nz/
const AUSSIE = ["scene", "genres", "on-sale", "presales", "weekly", "your-band", "safe-tickets"];  // open livelouder.com.au

const nzHas = new Set(pages.nz), nzOnly = new Set(pages.only), auFests = new Set(pages.auFests || []);
// "/artists/peaches.html" -> "artists/peaches"; "" for anything that isn't an artist, festival, gig or venue page.
const key = p => { const m = /^\/(artists|festivals|gig|venues)\/([^/]+?)(\.html)?$/.exec(p); return m && m[2] !== "index" ? m[1] + "/" + decodeURIComponent(m[2]) : ""; };

// What to do with an address: null = nothing special, {to, status} = send them there, {show} = show that page, address unchanged.
function route(href, live) {
  const u = new URL(href), p = u.pathname;
  if (u.hostname === "livelouder.com.au") {
    if (live && nzOnly.has(key(p) || p.slice(1).replace(/\.html$/, ""))) return { to: NZ + p + u.search, status: 302 };      // an artist, venue or news story only New Zealand has
    return live && (p === "/nz" || p.startsWith("/nz/")) ? { to: NZ + (p.slice(3) || "/") + u.search, status: 301 } : null;
  }
  if (u.hostname === "www.livelouder.co.nz") return { to: NZ + p + u.search, status: 301 };
  if (u.hostname !== "livelouder.co.nz" || p.startsWith("/nz/")) return null;    // /nz/...: already the New Zealand page (this runs again after "show")
  if (p === "/" || p === "/index.html") return { show: "/nz/" + u.search };
  if (p === "/robots.txt" || p === "/sitemap.xml") return { show: "/nz" + p };
  const first = p.split("/")[1].replace(/\.html$/, "");
  if (AUSSIE.includes(first)) return { to: AU + p + u.search, status: 302 };
  // An Australian artist, venue or gig (say one saved in My gigs): open it on the Australian site. A gig that's been and gone stays put.
  const k = key(p), when = /-(20\d\d-\d\d-\d\d)-/.exec(p);
  if (live && nzHas.size && k && !nzHas.has(k) && (!k.startsWith("festivals/") || auFests.has(k.slice(10))) && !(when && when[1] < new Date(Date.now() - 864e5).toISOString().slice(0, 10))) return { to: AU + p + u.search, status: 302 };
  if (DIRS.includes(first)) return p === "/" + first ? { to: NZ + p + "/" + u.search, status: 301 } : { show: "/nz" + p.replace(/\/index\.html$/, "/") + u.search };
  if (PAGES.includes(first) && !p.slice(1).includes("/")) return { show: "/nz/" + first + u.search };
  return null;
}

export default async (request) => {
  if (request.method !== "GET" && request.method !== "HEAD") return;      // forms go through untouched
  const r = route(request.url, cfg.live === true);
  if (!r) return;
  return r.show ? new URL(r.show, request.url) : new Response(null, { status: r.status, headers: { location: r.to } });
};

export const config = {
  path: "/*",
  excludedPath: ["/.netlify/*", "/data/*", "/nz/data/*", "/img/*", "/social/*", "/vendor/*", "/*.js", "/*.css", "/*.json", "/*.png", "/*.jpg",
    "/*.jpeg", "/*.webp", "/*.svg", "/*.ico", "/*.webmanifest"],
  onError: "bypass",
};
