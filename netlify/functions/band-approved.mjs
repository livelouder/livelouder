// The approved "Is this your band?" updates, for the build (build.py reads this each morning).
// Public info only: artist page, bio, links and photo. Never the sender's name or email.
import { db, json } from "../lib/photos.mjs";
import { photoUrl } from "../lib/bands.mjs";

export default async () => {
  const r = await db.select("band_submissions", "select=artist_slug,bio,links,photo_path,photo_credit,reviewed_at&status=eq.approved&order=reviewed_at.desc&limit=2000");
  if (r.error) return json({ error: "unavailable" }, 503);
  const out = {};
  for (const x of r.data || []) {
    if (!x.artist_slug || out[x.artist_slug]) continue;
    out[x.artist_slug] = { bio: x.bio || "", links: x.links || {}, photo: photoUrl(x.photo_path), credit: x.photo_credit || "", at: (x.reviewed_at || "").slice(0, 10) };
  }
  return json({ artists: out });
};
