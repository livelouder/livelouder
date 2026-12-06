// Starts the daily social post (the "Social post" GitHub Action) at 6:30pm Sydney, with a
// retry at 8:30pm. GitHub's own timer was running it hours late, so Netlify's timer starts it
// instead. The Action skips anything already posted, so the retry never doubles up.
// Needs GH_DISPATCH_TOKEN: a GitHub fine-grained token for livelouder/livelouder with
// "Actions: Read and write" permission.
export default async () => {
  const token = process.env.GH_DISPATCH_TOKEN;
  if (!token) return new Response("GH_DISPATCH_TOKEN not set");
  const r = await fetch(
    "https://api.github.com/repos/livelouder/livelouder/actions/workflows/social-post.yml/dispatches",
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "livelouder-social-trigger",
      },
      body: JSON.stringify({ ref: "main", inputs: { check_only: false } }),
    },
  );
  return new Response(`social post requested: ${r.status} ${r.ok ? "" : await r.text()}`);
};

export const config = { schedule: "30 7,9 * * *" }; // 7:30 and 9:30 UTC = 6:30pm and 8:30pm AEDT (5:30/7:30pm AEST)
