// Rough visitor location for the homepage's "Big this week near you" slide: Netlify already knows roughly where a
// request comes from, so there's no location popup. Returns only a city-level guess; nothing is stored.
export default async (req, context) => {
  const g = (context && context.geo) || {};
  return new Response(JSON.stringify({ city: g.city || "", lat: g.latitude ?? null, lon: g.longitude ?? null, country: (g.country || {}).code || "" }),
    { headers: { "content-type": "application/json", "cache-control": "private, no-store" } });
};
