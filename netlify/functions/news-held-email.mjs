// Each morning after the 7am build, emails Mick any news briefs held back for his OK (stories
// about lawsuits, allegations, arrests, court cases and similar; see NEWS_RISK in build.py).
// Sends nothing when nothing's waiting. A brief keeps appearing until he decides, for up to 7 days.
// Needs RESEND_API_KEY; goes to MODERATION_EMAIL (default Mick's address).
import { esc, SITE } from "../lib/photos.mjs";
import { signNews } from "../lib/messages.mjs";

const FROM = "Live Louder <hello@livelouder.com.au>";
const TO = () => process.env.MODERATION_EMAIL || "mick@heathenrecords.com.au";

export default async () => {
  const held = await fetch(`${SITE}/email/held-news.json`, { cache: "no-store" }).then((r) => r.ok ? r.json() : []).catch(() => []);
  if (!held.length) return new Response("nothing held");
  const items = held.map((n) => {
    const link = `${SITE}/.netlify/functions/news-review?n=${encodeURIComponent(n.slug)}&s=${signNews(n.slug)}`;
    return `<div style="border-top:1px solid #e6e2dc;padding:14px 0">
<p style="margin:0 0 4px;font-weight:bold;font-size:17px">${esc(n.title)}</p>
<p style="margin:0 0 10px;color:#6b6b6b;font-size:14px">${esc(n.date)} · mentions: ${esc((n.flags || []).join(", "))} · source: ${esc(n.sourceName || "")}</p>
<a href="${link}" style="display:inline-block;background:#e2391f;color:#fff;font-weight:bold;text-decoration:none;padding:10px 20px;border-radius:999px">Review</a></div>`;
  }).join("");
  const html = `<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;color:#141414">
<p style="font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#e2391f;font-weight:bold">Live Louder · news waiting for your OK</p>
<p>${held.length === 1 ? "This story is" : `These ${held.length} stories are`} about a lawsuit, allegation, arrest or court case, so ${held.length === 1 ? "it's" : "they're"} held back until you check ${held.length === 1 ? "it" : "them"}. Approved stories go live with the next 7am update. Anything not checked within a week is dropped.</p>
${items}</div>`;
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${process.env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({ from: FROM, to: [TO()], subject: `Live Louder: ${held.length} news ${held.length === 1 ? "story" : "stories"} waiting for your OK`, html }),
  });
  return new Response(`emailed ${held.length}: ${r.status}`);
};

export const config = { schedule: "45 20 * * *" }; // 20:45 UTC = 7:45am AEDT (6:45am AEST), after the 7am build
