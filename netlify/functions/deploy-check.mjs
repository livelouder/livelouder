// Morning check that the 7am rebuild (daily-rebuild.mjs) actually went live. Netlify sometimes fails to reach
// GitHub or times out, and the site then quietly keeps yesterday's version.
// 8am: if the live site's build stamp (site/build.json, written by build.py) is older than 3 hours, asks for the
//      build again through the same build hook. Only on a failure, so a normal day is still one deploy.
// 9am: if it's still old after that retry, emails Mick so he knows to look. Sends nothing when all is well.
// Needs BUILD_HOOK_URL and RESEND_API_KEY; the email goes to MODERATION_EMAIL (default Mick's address).
import { SITE } from "../lib/photos.mjs";

const FROM = "Live Louder <hello@livelouder.com.au>";
const TO = () => process.env.MODERATION_EMAIL || "mick@heathenrecords.com.au";
const STALE_MS = 3 * 60 * 60 * 1000;

async function builtAt() {
  try {
    const r = await fetch(`${SITE}/build.json?t=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) return null;
    const t = Date.parse((await r.json()).built);
    return Number.isNaN(t) ? null : t;
  } catch {
    return null;
  }
}

export default async () => {
  const built = await builtAt();
  if (built && Date.now() - built < STALE_MS) return new Response(`live build is fresh (${new Date(built).toISOString()})`);
  const when = built ? new Date(built).toLocaleString("en-AU", { timeZone: "Australia/Sydney", dateStyle: "medium", timeStyle: "short" }) : "unknown";

  if (new Date().getUTCHours() === 21) {
    // First check: try the build once more.
    const hook = process.env.BUILD_HOOK_URL;
    if (!hook) return new Response("stale, but BUILD_HOOK_URL not set");
    const r = await fetch(hook, { method: "POST" });
    return new Response(`live build stale (last ${when}); rebuild requested: ${r.status}`);
  }

  // Second check: the retry didn't go live either, so tell Mick.
  const html = `<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;color:#141414">
<p style="font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#e2391f;font-weight:bold">Live Louder · this morning's update didn't go live</p>
<p>The 7am rebuild didn't make it onto the site, and the automatic retry at 8am didn't either. The site is still showing the version built ${when} (Sydney time).</p>
<p>Nothing is down: visitors just see the older gigs and news. The deploy list shows the reason; Retry there, or tomorrow's 7am build will catch up.</p>
<a href="https://app.netlify.com/projects/livelouder/deploys" style="display:inline-block;background:#e2391f;color:#fff;font-weight:bold;text-decoration:none;padding:10px 20px;border-radius:999px">Open Netlify deploys</a></div>`;
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${process.env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({ from: FROM, to: [TO()], subject: "Live Louder: this morning's update didn't go live", html }),
  });
  return new Response(`live build still stale (last ${when}); emailed: ${r.status}`);
};

export const config = { schedule: "0 21,22 * * *" }; // 21:00 and 22:00 UTC = 8am and 9am AEDT (7am/8am AEST)
