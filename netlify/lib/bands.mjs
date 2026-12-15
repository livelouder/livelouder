// Shared bits for "Is this your band?" submissions (band-submit, band-review, band-approved).
import crypto from "node:crypto";
import { SB_URL } from "./photos.mjs";

// Review links are signed, so only someone with Mick's email can approve or reject.
export const sig = (id) => crypto.createHmac("sha256", process.env.SUPABASE_SECRET_KEY || "x").update(`band-review|${id}`).digest("hex").slice(0, 40);
export const photoUrl = (path) => (path ? `${SB_URL}/storage/v1/object/public/profile/${path}` : "");
export const ROLES = { member: "Band member / the artist", manager: "Manager", label: "Label", publicist: "Publicist / agent", other: "Other" };
