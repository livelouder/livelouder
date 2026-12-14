// Mick's page for a news brief that was held back (it mentions a lawsuit, allegation, arrest,
// court case or similar), opened from the "News waiting for your OK" email.
// GET shows the brief; the button press (POST) starts the "News decision" GitHub Action, which
// marks it "approved" (goes live at the next 7am build) or "rejected" (never published).
// Buttons rather than plain links, so email scanners that open links can't trigger anything.
// Needs GH_DISPATCH_TOKEN (Actions: Read and write) and SUPABASE_SECRET_KEY (for signing links).
import { esc, SITE } from "../lib/photos.mjs";
import { signNews } from "../lib/messages.mjs";
import crypto from "node:crypto";
const same = (a, b) => a.length === b.length && crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b));

const page = (title, body) => new Response(`<!doctype html><html lang="en-AU"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${esc(title)} | Live Louder</title>
<style>body{margin:0;background:#f6f5f2;color:#141414;font:16px/1.5 Helvetica,Arial,sans-serif}header{background:#141414;border-bottom:6px solid #e2391f;padding:16px 24px;font:700 24px Impact,Arial Narrow,sans-serif;color:#fff;letter-spacing:.02em}header b{color:#e2391f}
main{max-width:680px;margin:0 auto;padding:24px}form{display:inline}button{min-height:46px;padding:0 20px;margin:6px 8px 6px 0;border-radius:999px;border:2px solid #141414;background:#fff;font:700 15px Helvetica,Arial,sans-serif;cursor:pointer}
button.ok{background:#e2391f;border-color:#e2391f;color:#fff}.note{color:#6b665e;font-size:14px}.story{background:#fff;border-left:4px solid #e2391f;padding:4px 16px;border-radius:4px}.flag{display:inline-block;background:#fff3cd;color:#5a4500;padding:2px 8px;border-radius:4px;margin:0 4px 4px 0;font-size:14px}</style></head>
<body><header>LIVE <b>LOUDER</b></header><main>${body}</main></body></html>`, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex" } });

const decide = (slug, decision) => fetch(
  "https://api.github.com/repos/livelouder/livelouder/actions/workflows/news-decision.yml/dispatches",
  { method: "POST",
    headers: { Authorization: `Bearer ${process.env.GH_DISPATCH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "livelouder-news-review" },
    body: JSON.stringify({ ref: "main", inputs: { slug, decision } }) });

export default async (req) => {
  const q = req.method === "POST" ? new URLSearchParams(await req.text()) : new URL(req.url).searchParams;
  const slug = q.get("n") || "", sig = q.get("s") || "";
  if (!/^[a-z0-9-]{1,140}$/.test(slug) || !same(sig, signNews(slug))) return page("Link not valid", "<h1>That link isn't valid</h1><p>Open the review button from the email again.</p>");
  const held = await fetch(`${SITE}/email/held-news.json`, { cache: "no-store" }).then((r) => r.ok ? r.json() : []).catch(() => []);
  const n = held.find((x) => x.slug === slug);

  if (req.method === "POST") {
    const a = q.get("a");
    if (a !== "approve" && a !== "reject") return page("Not sure", "<h1>Nothing done</h1><p>Use one of the buttons on the review page.</p>");
    if (!process.env.GH_DISPATCH_TOKEN) return page("Can't save", "<h1>Couldn't save that</h1><p>GH_DISPATCH_TOKEN isn't set in Netlify.</p>");
    const r = await decide(slug, a === "approve" ? "approved" : "rejected");
    if (!r.ok) return page("Can't save", `<h1>Couldn't save that</h1><p>GitHub said ${r.status}. Try again in a minute.</p>`);
    return a === "approve"
      ? page("Approved", `<h1>Approved ✓</h1><p>It'll go live on Live Louder with tomorrow morning's 7am update.</p>`)
      : page("Kept off", `<h1>Kept off the site ✓</h1><p>This story won't be published.</p>`);
  }

  if (!n) return page("Already sorted", "<h1>Nothing waiting here</h1><p>This story has already been approved or kept off, or it's more than a week old and has dropped off the list.</p>");
  const hidden = `<input type="hidden" name="n" value="${esc(slug)}"><input type="hidden" name="s" value="${esc(sig)}">`;
  return page("Review news", `<p class="note">News brief held for your OK · ${esc(n.date)}</p>
<h1>${esc(n.title)}</h1>
<p>${(n.flags || []).map((f) => `<span class="flag">${esc(f)}</span>`).join("")}</p>
<p class="note">Held because it mentions the words above. Check the facts match the source, especially names and who did what to whom, before it goes live.</p>
<div class="story">${n.body}</div>
<p>Source: <a href="${esc(n.source)}" target="_blank" rel="noopener">${esc(n.sourceName || n.source)} ↗</a></p>
<form method="post">${hidden}<input type="hidden" name="a" value="approve"><button class="ok">Publish it</button></form>
<form method="post">${hidden}<input type="hidden" name="a" value="reject"><button>Keep it off the site</button></form>`);
};
