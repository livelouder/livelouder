// Thursday about 6:30am Sydney, before the 7am rebuild: counts the votes on Wednesday night's
// "this or that" post (the "Social post" GitHub Action with count_votes) so the results go into
// that morning's Live Louder Weekly. Uses the same GH_DISPATCH_TOKEN as social-trigger.mjs.
export default async () => {
  const token = process.env.GH_DISPATCH_TOKEN;
  if (!token) return new Response("GH_DISPATCH_TOKEN not set");
  const r = await fetch(
    "https://api.github.com/repos/livelouder/livelouder/actions/workflows/social-post.yml/dispatches",
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "User-Agent": "livelouder-vote-count" },
      body: JSON.stringify({ ref: "main", inputs: { count_votes: true } }),
    },
  );
  return new Response(`vote count requested: ${r.status} ${r.ok ? "" : await r.text()}`);
};

export const config = { schedule: "30 19 * * 3" }; // Wed 19:30 UTC = Thu 6:30am AEDT (5:30am AEST), before the 20:00 UTC rebuild
