// Second deploy each day (added 20 Dec 2026), 6:30pm Sydney summer time. The capital-city coverage tasks (9am to about
// 6pm), the afternoon gig fetch and the venue gig finder all save with [skip netlify]; this publishes their work the
// same evening, before people head out, instead of at 7am the next day. Same build hook as daily-rebuild.mjs.
export default async () => {
  const hook = process.env.BUILD_HOOK_URL;
  if (!hook) return new Response("BUILD_HOOK_URL not set", { status: 200 });
  const r = await fetch(hook, { method: "POST" });
  return new Response(`evening rebuild requested: ${r.status}`);
};

export const config = { schedule: "30 7 * * *" }; // 07:30 UTC = 6:30pm AEDT / 5:30pm AEST
