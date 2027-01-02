// Starts one of the repo's GitHub Actions right now. Netlify's timers run on time; GitHub's own run 3 to 8 hours late.
// Needs GH_DISPATCH_TOKEN (see social-trigger.mjs). If this fails, GitHub's own timer still runs the job later that day.
export async function startAction(workflow, name) {
  const token = process.env.GH_DISPATCH_TOKEN;
  if (!token) {
    console.error(`${name}: GH_DISPATCH_TOKEN not set`);
    return new Response("GH_DISPATCH_TOKEN not set");
  }
  const r = await fetch(`https://api.github.com/repos/livelouder/livelouder/actions/workflows/${workflow}/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "User-Agent": "livelouder-start-action" },
    body: JSON.stringify({ ref: "main" }),
  });
  const result = `${name} requested: ${r.status} ${r.ok ? "" : await r.text()}`.trim();
  if (r.ok) console.log(result);
  else console.error(result);
  return new Response(result);
}
