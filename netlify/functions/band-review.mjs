// Mick's review page for an "Is this your band?" submission, opened from the email.
// GET shows the photo, bio and links with Approve / Reject buttons; the button press (POST) does it.
// Approving replaces any earlier approved update for the same artist. It shows on the site after the next build.
import crypto from "node:crypto";
import { db, eq, esc, SITE } from "../lib/photos.mjs";
import { sig, photoUrl, ROLES } from "../lib/bands.mjs";

const page = (title, body) => new Response(`<!doctype html><html lang="en-AU"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${esc(title)} | Live Louder</title>
<style>body{margin:0;background:#f6f5f2;color:#141414;font:16px/1.5 Helvetica,Arial,sans-serif}header{background:#141414;padding:16px 24px;font:700 24px Impact,Arial Narrow,sans-serif;color:#fff}header b{color:#d4341b;font-weight:700}
main{max-width:680px;margin:0 auto;padding:24px}img{max-width:100%;border-radius:10px;border:1px solid #ddd}form{display:inline}button{min-height:46px;padding:0 20px;margin:6px 8px 6px 0;border-radius:8px;border:1px solid #cfcac1;background:#fff;font:700 15px Helvetica,Arial,sans-serif;cursor:pointer}
button.ok{background:#d4341b;border-color:#d4341b;color:#fff}.note{color:#6b665e;font-size:14px}.bio{white-space:pre-wrap;background:#fff;border:1px solid #e2ded6;border-radius:10px;padding:14px 16px}input{width:100%;min-height:40px;border:1px solid #cfcac1;border-radius:8px;padding:0 10px;font:15px Helvetica,Arial,sans-serif;margin:4px 0 10px}</style></head>
<body><header>LIVE <b>LOUDER</b></header><main>${body}</main></body></html>`, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex" } });
const same = (a, b) => a.length === b.length && crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b));

export default async (req) => {
  const q = req.method === "POST" ? new URLSearchParams(await req.text()) : new URL(req.url).searchParams;
  const id = q.get("id") || "", s = q.get("s") || "";
  if (!/^[0-9a-f-]{36}$/.test(id) || !same(s, sig(id))) return page("Link not valid", "<h1>That link isn't valid</h1><p>Open the review button from the email again.</p>");
  const { data: r } = await db.one("band_submissions", `select=*&id=${eq(id)}`);
  if (!r) return page("Not found", "<h1>That update has been removed</h1>");
  if (req.method === "POST") {
    const a = q.get("a");
    if (a === "approve") {
      const slug = (q.get("slug") || r.artist_slug || "").toLowerCase().replace(/[^a-z0-9-]/g, "");
      if (!slug) return page("Which artist?", "<h1>Which artist page is this for?</h1><p>Go back and fill in the artist page name.</p>");
      await db.update("band_submissions", `artist_slug=${eq(slug)}&status=eq.approved`, { status: "replaced" });
      await db.update("band_submissions", `id=${eq(id)}`, { status: "approved", artist_slug: slug, reviewed_at: new Date().toISOString() });
      return page("Approved", `<h1>Approved</h1><p>${esc(r.artist_name)}'s photo and bio will be on <a href="${SITE}/artists/${esc(slug)}.html">their artist page</a> after tomorrow morning's update.</p><p class="note">Reply to the email to let ${esc(r.name)} know.</p>`);
    }
    if (a === "reject") {
      await db.update("band_submissions", `id=${eq(id)}`, { status: "rejected", reviewed_at: new Date().toISOString() });
      return page("Rejected", `<h1>Not used</h1><p>Nothing from this update will show on the site.</p>`);
    }
  }
  const links = Object.values(r.links || {}).filter(Boolean).map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`).join("<br>");
  const img = photoUrl(r.photo_path);
  const hidden = `<input type="hidden" name="id" value="${esc(id)}"><input type="hidden" name="s" value="${esc(s)}">`;
  return page(`Check ${r.artist_name}`, `<h1>${esc(r.artist_name)}</h1>
<p class="note">From ${esc(r.name)} (${esc(ROLES[r.role] || r.role)}), <a href="mailto:${esc(r.email)}">${esc(r.email)}</a> · ${esc(new Date(r.created_at).toLocaleString("en-AU", { timeZone: "Australia/Sydney" }))} · now <b>${esc(r.status)}</b></p>
${img ? `<p><img src="${esc(img)}" alt=""></p>${r.photo_credit ? `<p class="note">Photo by ${esc(r.photo_credit)}</p>` : ""}` : "<p class=\"note\">No photo sent.</p>"}
${r.bio ? `<div class="bio">${esc(r.bio)}</div>` : "<p class=\"note\">No bio sent.</p>"}
${links ? `<p>${links}</p>` : ""}
<p class="note">Before approving: is the photo of this act, good quality, and something they can share? Does the email look like it's really from them (their own domain, or matches their socials)?</p>
<form method="post">${hidden}<input type="hidden" name="a" value="approve">
<label>Artist page (livelouder.com.au/artists/<b>…</b>)<input name="slug" value="${esc(r.artist_slug || "")}" placeholder="e.g. hockey-dad"></label>
<button class="ok">Approve: use on the artist page</button></form>
<form method="post">${hidden}<input type="hidden" name="a" value="reject"><button>Reject</button></form>`);
};
