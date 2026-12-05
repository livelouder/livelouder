// Small helper for the Kit (ConvertKit) v4 API. Needs KIT_API_KEY in Netlify's
// Keys and secrets. Emails are only sent for real when KIT_AUTO_SEND is "yes";
// otherwise they are saved as drafts in Kit so you can check them first.
const API = "https://api.kit.com/v4";
export const SITE = "https://livelouder.com.au";

export function kitReady() {
  return Boolean(process.env.KIT_API_KEY);
}
export function autoSend() {
  return (process.env.KIT_AUTO_SEND || "").toLowerCase() === "yes";
}

export async function kit(path, { method = "GET", body } = {}) {
  let r;
  // Kit allows about 120 requests a minute; on "429 Retry later" wait and try again.
  for (let attempt = 0; ; attempt++) {
    r = await fetch(API + path, {
      method,
      headers: {
        "X-Kit-Api-Key": process.env.KIT_API_KEY,
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (r.status !== 429 || attempt >= 2) break;
    const wait = Math.min(Number(r.headers.get("retry-after")) || 5 * (attempt + 1), 10);
    await new Promise((ok) => setTimeout(ok, wait * 1000));
  }
  const text = await r.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { raw: text }; }
  if (!r.ok) throw new Error(`Kit ${method} ${path} -> ${r.status}: ${text.slice(0, 300)}`);
  return data;
}

// Finds a tag by name, creating it if needed. Returns its id.
// The tag list is read from Kit once per run and kept, so a run that checks many
// artists doesn't page through every tag for each one (that hit Kit's rate limit).
let tagCache = null, tagCacheAt = 0;
async function allTags() {
  if (tagCache && Date.now() - tagCacheAt < 2 * 60 * 1000) return tagCache;
  const map = new Map();
  let after = "";
  for (let i = 0; i < 20; i++) {
    const page = await kit(`/tags?per_page=1000${after ? "&after=" + encodeURIComponent(after) : ""}`);
    for (const t of page.tags || []) map.set(t.name.toLowerCase(), t.id);
    if (!page.pagination?.has_next_page) break;
    after = page.pagination.end_cursor;
  }
  tagCache = map;
  tagCacheAt = Date.now();
  return map;
}

export async function tagId(name, create = true) {
  const tags = await allTags();
  const hit = tags.get(name.toLowerCase());
  if (hit) return hit;
  if (!create) return null;
  const made = await kit("/tags", { method: "POST", body: { name } });
  tags.set(name.toLowerCase(), made.tag.id);
  return made.tag.id;
}

export async function tagHasSubscribers(id) {
  const r = await kit(`/tags/${id}/subscribers?per_page=1`);
  return (r.subscribers || []).length > 0;
}

// Every broadcast description we've used, so nothing is ever sent twice.
export async function usedKeys() {
  const keys = new Set();
  let after = "";
  for (let i = 0; i < 20; i++) {
    const page = await kit(`/broadcasts?per_page=1000&slim=true${after ? "&after=" + encodeURIComponent(after) : ""}`);
    for (const b of page.broadcasts || []) {
      for (const k of (b.description || "").split(/[\s,]+/)) if (k) keys.add(k);
    }
    if (!page.pagination?.has_next_page) break;
    after = page.pagination.end_cursor;
  }
  return keys;
}

// Creates the broadcast. Sends in two minutes when auto-send is on, otherwise saves a draft.
export async function broadcast({ subject, preview, html, description, tagIds, filter }) {
  const send_at = autoSend() ? new Date(Date.now() + 2 * 60 * 1000).toISOString() : null;
  const r = await kit("/broadcasts", {
    method: "POST",
    body: {
      subject,
      preview_text: preview,
      content: html,
      description,
      public: false,
      send_at,
      subscriber_filter: filter || [{ all: [{ type: "tag", ids: tagIds }] }],
    },
  });
  return { id: r.broadcast?.id, sent: Boolean(send_at) };
}

export async function siteJson(path) {
  const r = await fetch(`${SITE}/${path}?v=${Date.now()}`);
  if (!r.ok) throw new Error(`fetch ${path} -> ${r.status}`);
  return r.json();
}
