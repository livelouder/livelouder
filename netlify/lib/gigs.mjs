// The "gig submitted" email to Mick, sent by submission-created.mjs each time someone uses the Submit a gig form.
// It says whether the gig will go live by itself or is held back, and why. heldBecause() follows the same checks as
// build.py (search "sub_held"), which has the final say. TRUSTED is a copy of TRUSTED_TICKETS in build.py: the build log
// says so if the two ever differ. Needs RESEND_API_KEY; goes to MODERATION_EMAIL (default Mick's address).
import { esc, SITE } from "./photos.mjs";

const FROM = "Live Louder <hello@livelouder.com.au>";
const TO = () => process.env.MODERATION_EMAIL || "mick@heathenrecords.com.au";
export const TRUSTED = [
  "ticketek.co.nz", "ticketmaster.co.nz", "moshtix.co.nz", "eventfinda.co.nz", "undertheradar.co.nz",
  "iticket.co.nz", "oztix.com.au", "moshtix.com.au", "ticketmaster.com.au", "ticketek.com.au",
  "humanitix.com", "eventbrite.com", "eventbrite.com.au", "trybooking.com", "megatix.com.au",
  "dice.fm", "ticketebo.com.au", "stickytickets.com.au", "eventfinda.com.au", "ticketfairy.com",
  "showclix.com", "tix.com.au", "livenation.com.au", "frontiertouring.com", "teglive.com.au",
  "chuggentertainment.com", "secretsounds.com", "destroyalllines.com", "handsometours.com", "premier.ticketek.com.au",
  "qtix.com.au", "ticketsearch.com", "eventflo.io", "venuetix.com.au", "tickets.oztix.com.au",
];

const sydney = (d) => d.toLocaleDateString("en-CA", { timeZone: "Australia/Sydney" });

export function heldBecause(g, now = new Date()) {
  const why = [];
  const day = /^\d{4}-\d{2}-\d{2}$/.test(g.date) ? g.date : "";
  if (!day) why.push("the date can't be read");
  else if (day < sydney(now)) why.push("the date has already passed");
  else if (day > sydney(new Date(now.getTime() + 550 * 864e5))) why.push("the date is more than 18 months away");
  const host = ((/^https:\/\/([^/]+)/.exec(g.ticket_url || "") || [])[1] || "").toLowerCase().replace(/^www\./, "");
  if (!g.ticket_url) why.push("there's no ticket link");
  else if (!host) why.push("the ticket link isn't a secure https:// link");
  else if (!TRUSTED.some((t) => host === t || host.endsWith("." + t))) why.push(`the ticket link (${host}) isn't a ticket seller on the trusted list`);
  if (g.artist.length < 2 || g.artist.length >= 80) why.push("the artist name is too short or too long");
  if (g.venue.length < 2 || g.venue.length >= 100) why.push("the venue name is too short or too long");
  if (/https?:\/\/|<|>/.test(g.artist + g.venue)) why.push("there's a link or code in the artist or venue name");
  const listed = g.city && g.city !== "other";
  if (!listed && !g.town) why.push("there's no town");
  if (!listed && !g.state) why.push("there's no state");
  return why;
}

export function gigEmail(g, saveError = "") {
  const why = heldBecause(g);
  const place = [...new Set([g.town, g.city === "other" ? "" : g.city, g.state].filter(Boolean))].join(", ");
  const d = new Date(g.date + "T12:00:00Z");
  const when = Number.isNaN(d.getTime()) ? g.date : d.toLocaleDateString("en-AU", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const status = saveError ? `It couldn't be saved (${saveError}), so it won't go live. The details below are the only copy outside Netlify's form list.`
    : why.length ? `Held back, not going live: ${why.join("; ")}.`
    : "It passed the checks, so it goes live by itself with the next site update (7am or 6:30pm), unless it's already listed.";
  const link = /^https?:\/\//i.test(g.ticket_url || "") ? `<a href="${esc(g.ticket_url)}">${esc(g.ticket_url)}</a>` : esc(g.ticket_url);
  const rows = [["Artist", esc(g.artist)], ["Support", esc(g.support)], ["Date", esc(when)], ["Time", esc(g.time)], ["Venue", esc(g.venue)], ["Where", esc(place)],
    ["Genre", esc(g.genre)], ["Tickets", link], ["Sent by", esc([g.role, g.email].filter(Boolean).join(" · "))], ["Notes", esc(g.notes)]]
    .filter(([, v]) => v).map(([k, v]) => `<tr><td style="padding:6px 14px 6px 0;color:#6b6b6b;vertical-align:top">${k}</td><td style="padding:6px 0;word-break:break-word">${v}</td></tr>`).join("");
  const bad = saveError || why.length;
  const html = `<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;color:#141414">
<p style="font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#e2391f;font-weight:bold">Live Louder · gig submitted</p>
<p style="border-left:4px solid ${bad ? "#e2391f" : "#2e8b57"};padding:6px 12px;background:#f6f5f2">${esc(status)}</p>
<table style="border-collapse:collapse;font-size:15px">${rows}</table>
<p style="color:#6b6b6b;font-size:13px">Replying to this email writes to the person who sent the gig in. <a href="${SITE}/gigs/">Gig guide</a></p></div>`;
  const line = (s) => String(s).replace(/\s+/g, " ").trim();
  const mail = { from: FROM, to: [TO()], subject: line(`Gig ${bad ? "held back" : "submitted"}: ${g.artist}, ${g.venue}, ${g.date}`), html };
  if (/^[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+$/.test(g.email || "")) mail.reply_to = g.email;
  return mail;
}

// Never throws: a gig must still be saved if the email can't go.
export async function emailGig(g, saveError = "") {
  if (!process.env.RESEND_API_KEY) return "no RESEND_API_KEY";
  try {
    const r = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { authorization: `Bearer ${process.env.RESEND_API_KEY}`, "content-type": "application/json" },
      body: JSON.stringify(gigEmail(g, saveError)),
    });
    return r.ok ? "emailed" : `email failed ${r.status} ${(await r.text()).slice(0, 160)}`;
  } catch (e) { return "email failed " + e.message; }
}
