// "Add all dates to calendar" for an artist: /cal/<artist>.ics, made on request from gigs.json
// (one file per artist used to be built every morning: 3,000 files that slowed every deploy).
const SITE = "https://livelouder.com.au";
const pad = (n) => String(n).padStart(2, "0");
const ymd = (d) => `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}`;
const esc = (s) => String(s || "").replace(/\\/g, "\\\\").replace(/[,;]/g, (c) => "\\" + c).replace(/\n/g, " ");

export default async (req) => {
  // Reached through the /cal/<artist>.ics redirect, the request keeps its own address, so read the name from that.
  const u = new URL(req.url);
  const slug = (u.searchParams.get("a") || u.pathname.split("/").pop() || "").replace(/\.ics$/, "").toLowerCase().replace(/[^a-z0-9-]/g, "");
  if (!slug) return new Response("Not found", { status: 404 });
  let rows = [];
  try { rows = await (await fetch(`${SITE}/gigs.json`)).json(); } catch (e) { return new Response("Try again soon", { status: 503 }); }
  const mine = rows.filter((s) => s[3] === slug);
  const name = mine[0] ? mine[0][2] : slug;
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Live Louder//livelouder.com.au//EN", `X-WR-CALNAME:${esc(name)} – Live Louder`];
  for (const s of mine) {
    const d = new Date(s[0] + "T00:00:00Z"), d2 = new Date(d.getTime() + 864e5);
    lines.push("BEGIN:VEVENT", `UID:${s[13]}@livelouder.com.au`, "DTSTAMP:20260101T000000Z", `DTSTART;VALUE=DATE:${ymd(d)}`, `DTEND;VALUE=DATE:${ymd(d2)}`,
      `SUMMARY:${esc(name)} live`, `LOCATION:${esc(s[4])}\\, ${esc(s[5] || s[6])}`, `URL:${s[7] || SITE + s[14]}`, "END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return new Response(lines.join("\r\n") + "\r\n", { headers: { "content-type": "text/calendar; charset=utf-8",
    "content-disposition": `attachment; filename="${slug}.ics"`, "cache-control": "public, max-age=3600" } });
};
