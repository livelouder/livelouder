// "Is this your band?" (/your-band.html): an artist, their manager or label sends a press photo, a short bio and links.
// Nothing shows on the site until Mick approves it from the email (band-review.mjs). Approved ones are picked up by
// the next morning's build (band-approved.mjs). Needs SUPABASE_SECRET_KEY and RESEND_API_KEY, and the band_submissions
// table (supabase/schema.sql). Photos go in the public "profile" bucket under bands/, at a random name.
import crypto from "node:crypto";
import { db, eq, json, esc, SITE } from "../lib/photos.mjs";
import { sig, photoUrl, ROLES } from "../lib/bands.mjs";

const FROM = "Live Louder <hello@livelouder.com.au>";
const TO = () => process.env.MODERATION_EMAIL || "mick@heathenrecords.com.au";
const clean = (s, n) => String(s || "").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").trim().slice(0, n);
const url = (s) => { const u = clean(s, 300); if (!u) return ""; try { const x = new URL(/^https?:\/\//i.test(u) ? u : "https://" + u); return /^https?:$/.test(x.protocol) ? x.href : ""; } catch (e) { return ""; } };

export default async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  let b;
  try { b = await req.json(); } catch (e) { return json({ error: "Something went wrong sending that. Please try again." }, 400); }
  if (b.website_hp) return json({ ok: true });   // honeypot: bots fill every box
  const slug = clean(b.slug, 120).toLowerCase().replace(/[^a-z0-9-]/g, "");
  const artist = clean(b.artist, 120), name = clean(b.name, 80), email = clean(b.email, 160).toLowerCase();
  const role = ROLES[b.role] ? b.role : "other", bio = clean(b.bio, 700), credit = clean(b.credit, 120);
  const links = { web: url(b.web), instagram: url(b.instagram), music: url(b.music) };
  if (!artist) return json({ error: "Which artist or band is this for?" }, 400);
  if (!name || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return json({ error: "Please add your name and email, so we can check with you." }, 400);
  if (!b.consent) return json({ error: "Please tick the box to confirm you can share this photo and info." }, 400);
  if (!b.photo && !bio) return json({ error: "Add a photo, a bio, or both." }, 400);

  const since = new Date(Date.now() - 864e5).toISOString();
  const recent = await db.count("band_submissions", `email=${eq(email)}&created_at=gte.${encodeURIComponent(since)}`);
  if (recent.error) return json({ error: "We couldn't save that right now. Please try again soon, or email hello@livelouder.com.au." }, 500);
  if (recent.count >= 5) return json({ error: "That's a lot of updates for one day. Try again tomorrow, or email hello@livelouder.com.au." }, 429);

  const id = crypto.randomUUID();
  let photo_path = "";
  if (b.photo) {
    const buf = Buffer.from(String(b.photo).replace(/^data:image\/\w+;base64,/, ""), "base64");
    const jpeg = buf[0] === 0xff && buf[1] === 0xd8;
    if (!jpeg || buf.length < 8000 || buf.length > 4_500_000) return json({ error: "That photo didn't come through. Try a JPG or PNG under 15 MB." }, 400);
    photo_path = `bands/${slug || "unknown"}/${id}.jpg`;
    const up = await db.upload(photo_path, buf);
    if (up.error) return json({ error: "We couldn't save the photo right now. Please try again soon." }, 500);
  }
  const row = { id, artist_slug: slug, artist_name: artist, role, name, email, bio, links, photo_path, photo_credit: credit, status: "pending" };
  const ins = await db.insert("band_submissions", row);
  if (ins.error) return json({ error: "We couldn't save that right now. Please try again soon, or email hello@livelouder.com.au." }, 500);

  if (process.env.RESEND_API_KEY) {
    const img = photoUrl(photo_path);
    const review = `${SITE}/.netlify/functions/band-review?id=${id}&s=${sig(id)}`;
    const html = `<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;color:#141414">
<p style="font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#e2391f;font-weight:bold">Live Louder · Is this your band?</p>
<h2 style="margin:6px 0 4px">${esc(artist)}</h2><p style="margin:0 0 12px;color:#555">From ${esc(name)} (${esc(ROLES[role])}), ${esc(email)}</p>
${img ? `<p><img src="${esc(img)}" alt="" style="max-width:100%;border-radius:8px;border:1px solid #ddd"></p>${credit ? `<p style="color:#555">Photo by ${esc(credit)}</p>` : ""}` : ""}
${bio ? `<p style="white-space:pre-wrap">${esc(bio)}</p>` : ""}
<p style="font-size:14px">${Object.values(links).filter(Boolean).map((u) => `<a href="${esc(u)}">${esc(u)}</a>`).join("<br>")}</p>
<p><a href="${review}" style="display:inline-block;background:#e2391f;color:#fff;font-weight:bold;text-decoration:none;padding:12px 22px;border-radius:8px">Review and approve</a></p>
<p style="font-size:13px;color:#777">Reply to this email to write back to ${esc(name)}.</p></div>`;
    await fetch("https://api.resend.com/emails", {
      method: "POST", headers: { authorization: `Bearer ${process.env.RESEND_API_KEY}`, "content-type": "application/json" },
      body: JSON.stringify({ from: FROM, to: [TO()], reply_to: email, subject: `Band update to check: ${artist}`, html }),
    }).catch(() => {});
  }
  return json({ ok: true });
};
