// Every Thursday morning: sends the Live Louder Weekly. Subscribers who picked a city get that
// city's edition (its gigs this week, tours coming to it, its on-sales); everyone else gets the
// national edition. The content is built into the site at /email/weekly.json by the daily rebuild.
// Each edition is only ever sent once.
import { kitReady, tagId, tagHasSubscribers, usedKeys, broadcast, siteJson } from "../lib/kit.mjs";

export default async () => {
  if (!kitReady()) return new Response("KIT_API_KEY not set");
  const w = await siteJson("email/weekly.json");
  const used = await usedKeys();
  const weeklyId = await tagId("Live Louder Weekly");
  const out = [];
  const cityIds = [];
  for (const ed of w.editions || []) {
    const cid = await tagId(`City: ${ed.city}`, false);
    if (!cid) continue;
    cityIds.push(cid);
    if (used.has(ed.key)) { out.push(`${ed.key} already done`); continue; }
    if (!(await tagHasSubscribers(cid))) { out.push(`${ed.city}: no subscribers`); continue; }
    const r = await broadcast({ subject: ed.subject, preview: ed.preview, html: ed.html, description: ed.key,
      filter: [{ all: [{ type: "tag", ids: [weeklyId] }, { type: "tag", ids: [cid] }] }] });
    out.push(`${ed.key}: broadcast ${r.id} ${r.sent ? "sending" : "saved as draft"}`);
  }
  if (used.has(w.key)) out.push(`${w.key} already done`);
  else if (await tagHasSubscribers(weeklyId)) {
    const filter = cityIds.length
      ? [{ all: [{ type: "tag", ids: [weeklyId] }], none: [{ type: "tag", ids: cityIds }] }]
      : [{ all: [{ type: "tag", ids: [weeklyId] }] }];
    const r = await broadcast({ subject: w.subject, preview: w.preview, html: w.html, description: w.key, filter });
    out.push(`${w.key}: broadcast ${r.id} ${r.sent ? "sending" : "saved as draft"}`);
  }
  return new Response(out.join("\n") || "nothing to send");
};

// 21:00 UTC Wednesday = 8am Thursday in Sydney during daylight saving (7am in winter)
export const config = { schedule: "0 21 * * 3" };
