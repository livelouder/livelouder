// An old saved copy of a page (phones sometimes reopen one) breaks with today's scripts: "undefined" in lists, old layout.
// Every page says which version of the site made it (ll-build). If it isn't this one, get the page fresh and, only when the
// fresh copy really is this version, reload. Once per page per visit at most, so it can never loop.
(function () {
  const now = '__LL_BUILD__', m = document.querySelector('meta[name="ll-build"]');
  if (!/^[0-9a-f]{12}$/.test(now) || !m || m.content === now || !/^https?:$/.test(location.protocol)) return;   // no tag yet (pages get it a quarter at a time): leave it
  const key = 'llFresh:' + now + location.pathname;
  try { if (sessionStorage.getItem(key)) return; } catch (e) { return; }
  let busy = false;   // never reload under someone who has started typing
  document.addEventListener('input', () => { busy = true; }, {once: true, capture: true});
  fetch(location.href.split('#')[0], {cache: 'reload'}).then(r => r.ok ? r.text() : '').then(t => {
    if (busy || !t.includes('<meta name="ll-build" content="' + now + '">')) return;
    sessionStorage.setItem(key, '1');
    location.reload();
  }).catch(() => {});
})();

// "Tonight" / "Today" (before 5pm) / "Tomorrow" for a gig's date, else null. Used on gig rows and cards.
function llDay(iso, time) {
  const p = n => String(n).padStart(2, '0'), f = x => `${x.getFullYear()}-${p(x.getMonth() + 1)}-${p(x.getDate())}`;
  const t = new Date(), tm = new Date(t.getFullYear(), t.getMonth(), t.getDate() + 1);
  if (iso === f(t)) return time && time < '17:00' ? 'Today' : 'Tonight';
  return iso === f(tm) ? 'Tomorrow' : null;
}
function llDays(root) { (root || document).querySelectorAll('.wd[data-d]').forEach(w => { const x = llDay(w.dataset.d, w.dataset.t); if (x) w.textContent = x; }); }
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => llDays()); else llDays();
// '19:30' -> '7:30pm': the one time format for the whole site (same as nice_time() in build.py)
function niceTime(x) { const m = /^(\d{1,2}):(\d{2})$/.exec(String(x || '').trim()); if (!m) return x || '';
  const h = +m[1]; return `${h % 12 || 12}${m[2] === '00' ? '' : ':' + m[2]}${h < 12 ? 'am' : 'pm'}`; }
window.LLTIME = niceTime;
// Ticket links: same rules as link_kind() in build.py. 'tickets' = buy here, 'resale' (Tixel etc.), 'info' = listing/news page.
// Which country's pages this is (used all through this file). livelouder.co.nz shows the pages in /nz/.
const LLROOT = document.body.dataset.root || '', cc = document.body.dataset.cc || '', nzHost = /(^|\.)livelouder\.co\.nz$/.test(location.hostname),
  croot = nzHost ? '/' : LLROOT + cc, droot = LLROOT + cc;   // croot: this country's gig pages (New Zealand's are under nz/)
const gpath = p => nzHost && p ? p.replace(/^\/nz\//, '/') : p;   // gig pages are /gig/... on livelouder.co.nz, /nz/gig/... on livelouder.com.au
const CN = cc ? 'New Zealand' : 'Australia', CC2 = cc ? 'nz' : 'au';

window.LLLINK = (() => {
  const RESALE = ['tixel.com', 'viagogo.com', 'viagogo.com.au', 'stubhub.com', 'stubhub.com.au', 'twickets.live', 'ticketswap.com'];
  const INFO = ['songkick.com', 'jambase.com', 'allevents.in', 'musick.com.au', 'tasguide.com.au', 'pubsandevents.com.au', 'russh.com',
    'bandsintown.com', 'concertarchives.org', 'setlist.fm', 'whatson.com.au', 'timeout.com', 'themusic.com.au', 'musicfeeds.com.au',
    'rollingstone.com', 'au.rollingstone.com', 'variety.com', 'au.variety.com', 'theaureview.com', 'happymag.tv', 'abc.net.au',
    'beat.com.au', 'tonedeaf.thebrag.com', 'thebrag.com', 'concertful.com', 'songkick.net', 'facebook.com', 'instagram.com',
    'visitnsw.com', 'visitvictoria.com', 'concerty.com', 'ents24.com', 'livemusic.com.au', 'gigguide.com.au',
    'ma.to', 'entertainmentcairns.com', 'sydneymusic.net', 'southcoastfm.au', 'southcoastfm.com.au', 'visitbroome.com.au', 'visitmorningtonpeninsula.org', 'mackayandwhitsundaylife.com'];
  const host = u => { const m = /^https?:\/\/([^/]+)/i.exec(u || ''); return m ? m[1].toLowerCase().replace(/^www\./, '') : ''; };
  const is = (h, list) => list.some(x => h === x || h.endsWith('.' + x));
  const kind = u => { const h = host(u); return !h ? 'info' : is(h, RESALE) ? 'resale' : is(h, INFO) || (h === 'undertheradar.co.nz' && !u.includes('/ticket/')) ? 'info' : 'tickets'; };
  // Tag ticket links so sellers' and venues' own dashboards show the sale came from Live Louder (same as add_utm in build.py).
  // Ticketek links go through Live Louder's Impact tracking link so sales earn commission (same as impact_link in build.py).
  const impact = (u, c = 'gig') => { const h = host(u);
    return (h === 'ticketek.com.au' || h.endsWith('.ticketek.com.au')) && !h.startsWith('marketplace.')
      ? `https://ticketekau.pxf.io/c/8359723/1070554/13713?u=${encodeURIComponent(u)}&partnerpropertyid=9249738&subId1=${encodeURIComponent(c)}` : u; };
  const utm = (u, c = 'gig') => { if (!u || kind(u) === 'info' || host(u).endsWith('pxf.io')) return u;
    if (/utm_source=/.test(u)) return impact(u, c);
    const [b, f] = u.split('#'); return impact(`${b}${b.includes('?') ? '&' : '?'}utm_source=livelouder&utm_medium=referral&utm_campaign=${c}` + (f ? '#' + f : ''), c); };
  return {host, kind, utm};
})();

// Gig-poster artwork for acts with no photo, styled by genre (same rules as build.py's poster()).
// Google Calendar link for a gig row from gigs.json (row[10] is the gig's time zone). Built here rather than stored
// in gigs.json, which halves the file every gig page downloads.
function calUrl(s) {
  const p = n => String(n).padStart(2, '0'), [y, m, d] = s[0].split('-').map(Number);
  const ymd = x => x.getUTCFullYear() + p(x.getUTCMonth() + 1) + p(x.getUTCDate());
  let dates;
  if (s[1]) {
    const [h, mi] = s[1].split(':').map(Number), st = new Date(Date.UTC(y, m - 1, d, h, mi)), en = new Date(st.getTime() + 3 * 36e5);
    const f = x => ymd(x) + 'T' + p(x.getUTCHours()) + p(x.getUTCMinutes()) + '00';
    dates = f(st) + '/' + f(en);
  } else {
    const st = new Date(Date.UTC(y, m - 1, d));
    dates = ymd(st) + '/' + ymd(new Date(st.getTime() + 864e5));
  }
  const q = {action: 'TEMPLATE', text: s[2] + ' live', dates, location: s[4] + ', ' + s[5], details: 'Tickets and info: ' + (window.LLLINK && LLLINK.kind(s[7]) === 'info' ? 'https://livelouder.com.au/' + String(s[14] || '').replace(/^\//, '') : s[7])};
  if (s[10] && s[1]) q.ctz = s[10];
  return 'https://calendar.google.com/calendar/render?' + Object.keys(q).map(k => k + '=' + encodeURIComponent(q[k])).join('&');
}

// ---------------------------------------------------------------- What this visitor likes (kept on this device only)
// Learns from what people already do: artists they follow, gigs they save, the artist, gig and venue pages they open,
// and the genres they filter by. Every gig also carries a general score from the build (gigs.json row[19]: popular
// artists and tours up, tribute acts, events and residencies down). LLRANK.score() adds the two, so lists can put
// the best gigs for this person first. Nothing leaves the device.
// Distances for "near you": walking distance (2 km), just my suburb ("sub", matched by suburb name), or km.
window.LLKM = {
  label: (v, place) => v === 'sub' ? `in ${place}` : +v === 2 ? `within walking distance of ${place}` : `within ${v} km of ${place}`,
  short: v => v === 'sub' ? 'my suburb' : +v === 2 ? 'walking distance' : `${v} km`,
  norm: s => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, ''),
  // Is gig row s in range of loc? d = its distance in km (or null when the venue has no map position).
  // row[17] says how sure the venue's position is: 0 exact, 1 its suburb, 2 only its town or city centre. Walking
  // distance needs exact; 5 and 10 km leave out town-centre guesses (they could be anywhere in town).
  hit: (s, loc, v, d) => v === 'sub' ? LLKM.norm(s[5] || s[6]) === LLKM.norm(loc.label)
    : d != null && d <= +v && !(+v <= 2 && s[17]) && !(+v <= 10 && s[17] === 2),
  get: () => { try { return localStorage.getItem('llKm') || localStorage.getItem('llKmAuto') || '25'; } catch (e) { return '25'; } },
};
window.LLRANK = (() => {
  const KEY = 'llTaste', day = new Date().toISOString().slice(0, 10);
  let T;
  try { T = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { T = {}; }
  T = Object.assign({a: {}, g: {}, v: {}, d: ''}, T);
  if (T.d && T.d !== day) {   // interests fade slowly (about half after a month) so the picks keep up with you
    const f = Math.pow(0.978, Math.min(120, (Date.parse(day) - Date.parse(T.d)) / 864e5));
    ['a', 'g', 'v'].forEach(k => { for (const x in T[k]) { T[k][x] *= f; if (T[k][x] < 0.3) delete T[k][x]; } });
  }
  T.d = day;
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(T)); } catch (e) {} };
  const bump = (k, x, w) => { if (!x || !T[k]) return; T[k][x] = Math.min(30, (T[k][x] || 0) + (w || 1)); save(); };
  const m = document.querySelector('meta[name="ll-taste"]');   // artist, gig and venue pages say what they're about
  if (m) m.content.split(';').forEach(p => { const [k, v] = p.split('='); if (v) bump(k, v, k === 'a' ? 2 : 1); });
  save();
  let rel = null, relP = null;
  const root = document.body.dataset.root || '';
  const loadRel = () => relP || (relP = fetch(root + 'data/related.json').then(r => r.json()).catch(() => ({})).then(j => { rel = j; return j; }));
  const mine = () => { try { return JSON.parse(localStorage.getItem('llMy') || '{}'); } catch (e) { return {}; } };
  function context() {
    const st = mine(), fol = st.artists || {}, saved = st.gigs || {}, likes = {};
    Object.keys(fol).forEach(k => { likes[k] = (likes[k] || 0) + 10; });
    Object.values(saved).forEach(g => { if (g && g.s) likes[g.s] = (likes[g.s] || 0) + 4; });
    for (const k in T.a) likes[k] = (likes[k] || 0) + T.a[k];
    const near = {};   // acts similar to the ones they like
    if (rel) for (const k in likes) (rel[k] || []).forEach((r, i) => { near[r] = (near[r] || 0) + likes[k] * (1 - i / 12); });
    return {fol, saved, near, ven: st.venues || {}, any: Object.keys(likes).length > 0 || Object.keys(T.g).length > 0 || Object.keys(st.venues || {}).length > 0};
  }
  function score(s, c) {
    let p = s[19] == null ? 40 : s[19];
    if (c.fol[s[3]]) p += 60;
    if (c.saved[s[13]]) p += 40;
    if (c.ven && c.ven[s[11]]) p += 30;   // a venue they follow
    p += Math.min(25, (T.a[s[3]] || 0) * 4) + Math.min(18, (c.near[s[3]] || 0) * 1.2);
    p += Math.min(15, (T.g[s[12]] || 0) * 3) + Math.min(10, (T.v[s[11]] || 0) * 2.5);
    return p;
  }
  // The best n gigs from a pool: one tile per artist (their next show; out.n[slug] says how many shows they have in
  // the pool, so the tile can say "+2 more dates"), no more than two from one venue, then put back in date order.
  function pick(pool, n, c) {
    c = c || context();
    const out = [], perV = {}, seen = {}, cnt = {};
    pool.forEach(s => { cnt[s[3]] = (cnt[s[3]] || 0) + 1; });
    for (const x of pool.map(s => ({s, k: score(s, c)})).sort((a, b) => b.k - a.k || a.s[0].localeCompare(b.s[0]))) {
      if (seen[x.s[3]] || (perV[x.s[11]] || 0) >= 2) continue;
      seen[x.s[3]] = 1; perV[x.s[11]] = (perV[x.s[11]] || 0) + 1; out.push(x.s);
      if (out.length >= n) break;
    }
    out.sort((a, b) => a[0].localeCompare(b[0]) || (a[1] || '').localeCompare(b[1] || ''));
    out.n = cnt;
    return out;
  }
  // Same day: best first. Different days: date order.
  const byDayThenBest = c => { const m = new Map(), k = s => { let v = m.get(s); if (v === undefined) m.set(s, v = score(s, c)); return v; };
    return (a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : k(b) - k(a)); };
  const knows = () => { const st = mine(); return Object.keys(st.artists || {}).length + Object.keys(st.venues || {}).length + Object.keys(st.gigs || {}).length + Object.keys(T.a).length + Object.keys(T.g).length > 0; };
  return {bump, score, pick, context, loadRel, byDayThenBest, knows};
})();

window.LLPOSTER = (() => {
  const byGenre = {'rock': 'grit', 'metal-and-heavy': 'grit', 'punk': 'grit', 'country-and-folk': 'paper', 'soul-blues-and-jazz': 'paper',
    'electronic-and-dance': 'neon', 'hip-hop-and-randb': 'neon', 'pop': 'pop', 'indie-and-alternative': 'pop'};
  const hue = n => { let h = 0; for (const ch of n) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
  const esc = t => String(t).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const style = (name, g) => byGenre[g] || ['grit', 'paper', 'pop', 'neon'][hue(name) % 4];
  const big = (name, g) => { const n = name.length, sz = n <= 9 ? 's' : n <= 18 ? 'm' : n <= 30 ? 'l' : 'xl';
    return `<span class="gcpic poster ps ps-${style(name, g)} pl-${sz}" style="--h:${hue(name)}" aria-hidden="true"><span class="pn">${esc(name)}</span><span class="plive">Live</span></span>`; };
  const small = (name, g, href) => { const ini = (name.match(/[A-Za-z0-9]+/g) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase();
    return `<a class="gth poster ps ps-${style(name, g)}" href="${href}" tabindex="-1" aria-hidden="true" style="--h:${hue(name)}"><span class="pn">${esc(ini)}</span></a>`; };
  return {big, small};
})();

// Remembers the visitor's city (on this device only) so the site shows their gigs first.
// The New Zealand section keeps its own city and spot (llCityNZ, llLocNZ), so looking at one country never changes the other.
window.LLSPOT = document.body.dataset.cc ? {loc: 'llLocNZ', city: 'llCityNZ'} : {loc: 'llLoc', city: 'llCity'};
window.LL = (function () {
  const zones = {'Australia/Perth': 'Perth', 'Australia/Adelaide': 'Adelaide', 'Australia/Darwin': 'Darwin', 'Australia/Brisbane': 'Brisbane',
    'Australia/Lindeman': 'Brisbane', 'Australia/Hobart': 'Hobart', 'Australia/Melbourne': 'Melbourne', 'Australia/Sydney': 'Sydney',
    'Australia/Canberra': 'Canberra', 'Australia/ACT': 'Canberra', 'Pacific/Auckland': 'Auckland'};
  const get = () => { try { return localStorage.getItem(LLSPOT.city) || ''; } catch (e) { return ''; } };
  // Best guess without asking: the rough location the homepage got from /.netlify/functions/geo this visit, else the time zone.
  const guess = () => { try { return sessionStorage.getItem('llGeoCity') || zones[Intl.DateTimeFormat().resolvedOptions().timeZone] || ''; } catch (e) { return ''; } };
  // Every part of the page that shows "your city" (the banner's gig near you, Gigs near you) listens for 'llcity',
  // so changing it in one place changes it everywhere straight away.
  const tell = (c, saved) => { try { document.dispatchEvent(new CustomEvent('llcity', {detail: {city: c, saved}})); } catch (e) {} };
  return {city: get, guess: guess, tell, setCity: c => { try { localStorage.setItem(LLSPOT.city, c); } catch (e) {} tell(c, true); }};
})();
// The menu (Dec 2026): one header menu. Desktop: each item opens a full-width panel (click, or hover with a short grace
// period). Phone: Menu (header or bottom bar) opens a full-screen menu with search at the top and the sections as an accordion.
{
  const top = document.querySelector('.top'), btns = [...document.querySelectorAll('.top .menu, .tbmenu')];
  const items = [...document.querySelectorAll('.top nav .nd')];
  const phone = () => matchMedia('(max-width:760px)').matches;
  const setItem = (nd, on) => { nd.classList.toggle('open', on); const b = nd.querySelector('.ndx'); if (b) b.setAttribute('aria-expanded', on); };
  const closeAll = except => items.forEach(nd => nd !== except && setItem(nd, false));
  const setMenu = on => {
    top.classList.toggle('open', on); document.documentElement.classList.toggle('menuon', on);
    btns.forEach(b => b.setAttribute('aria-expanded', on));
    if (on && phone()) { const cur = items.find(nd => nd.querySelector('.ndt[aria-current]')); if (cur) setItem(cur, true); }
    if (!on) closeAll();
  };
  btns.forEach(b => b.addEventListener('click', () => setMenu(!top.classList.contains('open'))));
  items.forEach(nd => {
    const x = nd.querySelector('.ndx'); let t;
    if (!x) return;
    x.addEventListener('click', e => { e.stopPropagation(); const on = !nd.classList.contains('open'); if (!phone()) closeAll(nd); setItem(nd, on); });
    nd.addEventListener('mouseenter', () => { if (phone() || !matchMedia('(hover:hover)').matches) return; clearTimeout(t); closeAll(nd); setItem(nd, true); });
    nd.addEventListener('mouseleave', () => { if (phone()) return; t = setTimeout(() => setItem(nd, false), 220); });
  });
  document.addEventListener('click', e => { if (!phone() && !e.target.closest('.top nav')) closeAll(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (top.classList.contains('open')) setMenu(false); else closeAll(); } });
  // A same-page link (Near me) should still close the menu
  top.addEventListener('click', e => { if (e.target.closest('nav a') && phone()) setMenu(false); });
}
// Pre-fill the city on the newsletter signup.
{
  const c = LL.city() || LL.guess();
  document.querySelectorAll('form[name="newsletter"] select[name="city"]').forEach(sel => {
    if (c && [...sel.options].some(o => o.value === c || o.text === c)) sel.value = c;
  });
}
{
  const pad = n => String(n).padStart(2, '0');
  const iso = x => `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
  const now = new Date(), today = iso(now);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const root = LLROOT;

  // Hide shows that have already happened (the site is rebuilt daily, this covers the gap).
  document.querySelectorAll('[data-date]').forEach(el => {
    if (el.dataset.date < today) { if (el.classList.contains('stub') || el.classList.contains('gig') || el.classList.contains('gcard')) el.remove(); else el.classList.add('past'); }
  });

  // Ticket-stub carousel arrows.
  const stubs = document.querySelector('.stubs');
  if (stubs) {
    const go = n => stubs.scrollBy({left: n * stubs.clientWidth * 0.8, behavior: 'smooth'});
    document.querySelectorAll('[data-go]').forEach(b => b.addEventListener('click', () => go(+b.dataset.go)));
    stubs.addEventListener('keydown', ev => { if (ev.key === 'ArrowRight') go(1); if (ev.key === 'ArrowLeft') go(-1); });
  }

  // Tours page city filter.
  const tf = document.querySelector('.filters[aria-label="Filter by city"]');
  if (tf) tf.addEventListener('click', ev => {
    const b = ev.target.closest('button'); if (!b) return;
    tf.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
    const c = b.dataset.city;
    document.querySelectorAll('.tour').forEach(tr => {
      const rows = [...tr.querySelectorAll('tbody tr')];
      let any = !rows.length && (c === 'all' || tr.dataset.cities.includes(c));
      rows.forEach(r => { const ok = c === 'all' || r.dataset.city === c; r.hidden = !ok; if (ok) any = true; });
      tr.hidden = !any;
    });
  });

  // Gig guide (gigs/index.html and the city pages): one page for every way in (Dec 2026). The Gigs tab, /tonight
  // (?tonight=1), the homepage's Gigs near you (?near=1). On top: where (your spot, a city, or all of Australia), how
  // far, List or Map, the same controls as the homepage. Then search and Filters, then the date strip (Tonight first).
  // Rows show the start time (the day is the heading), and near you, how far away it is and directions.
  const guide = document.getElementById('guide');
  if (guide) {
    const $ = id => document.getElementById(id);
    const q = $('q'), city = $('city'), out = $('results'), genre = $('genre');
    const count = $('count'), more = $('moreBtn'), head = $('gHead');
    const where = $('gWhere'), kmSel = $('gKm'), lbox = $('gBox'), lbtn = $('gLoc'), msg = $('gMsg'), mapEl = $('gMap'), nextEl = $('gNext');
    const params = new URLSearchParams(location.search);
    const MSG = 'Your location stays on this device. We only use it to find gigs near you.';
    q.value = params.get('q') || '';
    if (genre && params.get('genre')) genre.value = params.get('genre');
    // Under-18s welcome / Free (gigs.json row[21] age code, row[22] free; see src/gigfacts.py)
    const fAge = $('fAge'), fFree = $('fFree');
    let ageOn = params.get('age') === '1', freeOn = params.get('free') === '1';
    if (fAge) fAge.setAttribute('aria-pressed', ageOn); if (fFree) fFree.setAttribute('aria-pressed', freeOn);

    // Where: NEAR (your spot, localStorage llLoc, shared with the homepage), a city, or '' for all of Australia.
    const NEAR = '__near';
    let loc = null; try { loc = JSON.parse(localStorage.getItem(LLSPOT.loc) || 'null'); } catch (e) {}
    const o = document.createElement('option'); o.value = NEAR; o.textContent = 'Near me'; city.insertBefore(o, city.options[1] || null);
    let place = '';
    if (params.get('city')) place = params.get('city');
    else if (guide.dataset.city) place = guide.dataset.city;                       // a city page (/gigs/sydney) stays on its city
    else if (loc && (params.get('near') === '1' || params.get('tonight') === '1' || !params.get('q'))) place = NEAR;   // the Gigs tab: near you, when we know where you are
    else if (window.LL && LL.city() && [...city.options].some(x => x.value === LL.city())) place = LL.city();
    if (place === NEAR && !loc) place = '';
    // How far: what you picked (llKm, shared with the homepage), else the smallest distance with enough on.
    const KMS = [...kmSel.options].map(x => x.value);
    let km = '25', kmMine = false;
    try { const k = localStorage.getItem('llKm'); if (k && KMS.includes(k)) { km = k; kmMine = true; } } catch (e) {}
    let view = 'list', map = null, layer = null;

    const rad = x => x * Math.PI / 180;
    const kmTo = (a, b) => { const h = Math.sin(rad(a - loc.lat) / 2) ** 2 + Math.cos(rad(loc.lat)) * Math.cos(rad(a)) * Math.sin(rad(b - loc.lon) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
    let dist = {};   // gig id -> km from your spot (cleared when the spot changes)
    const dOf = s => s[15] == null ? null : (dist[s[13]] ??= kmTo(s[15], s[16]));
    const inR = (s, v) => { const d = dOf(s); return d != null && d <= +v && !(+v <= 2 && s[17]) && !(+v <= 10 && s[17] === 2); };
    const inPlace = s => !place || (place === NEAR ? inR(s, km) : s[6] === place);
    const spotName = () => !loc ? 'you' : loc.label === 'you' ? 'you' : loc.label;
    const kmWords = v => +v === 2 ? 'within walking distance' : `within ${v} km`;

    // Tonight: after midnight (before 5am) it's still last night, until its late gigs finish. A gig drops off three
    // hours after it starts. Late at night, a gig with no start time can't be shown as still on.
    const late = now.getHours() < 5;
    const night = late ? iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)) : today;
    const startOf = s => { if (!s[1]) return null; const [y, m, d] = s[0].split('-').map(Number), [h, mi] = s[1].split(':').map(Number); return new Date(y, m - 1, d, h, mi); };
    const stateOf = s => {   // 'now', 'later', 'tbc', 'gone' (tonight only), or '' (another day)
      if (s[0] !== night && !(late && s[0] === today && s[1] && s[1] < '05:00')) return '';
      const st = startOf(s);
      if (!st) return late ? 'gone' : 'tbc';
      const mins = (now - st) / 6e4;
      return mins > 180 ? 'gone' : mins >= 0 ? 'now' : 'later';
    };

    const AGE = {a: 'All ages', g: 'Under-18s with a parent', u: 'Usually all ages', 18: '18+'};
    let when = params.get('tonight') === '1' ? 'd:' + night : 'all', shown = 80, all = [], pics = {a: {}, v: {}};
    const pic = u => !u ? '' : u.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${u.slice(3)}/250x250-000000-80-0-0.jpg` : u;
    const addDays = n => { const x = new Date(now); x.setDate(x.getDate() + n); return iso(x); };
    const weekend = () => { const dow = now.getDay(); return [[5, 6, 0].includes(dow) ? today : addDays(5 - dow), addDays((7 - dow) % 7)]; };
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    // Ticket wording: the same rules and words as tix() in build.py, so a gig reads the same in every list and on its own page.
    const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const onsaleWhen = o => { const [y, m, dd] = o.slice(0, 10).split('-').map(Number), x = new Date(y, m - 1, dd);
      const tm = o.length >= 16 && o.slice(11, 16) !== '00:00' ? ', ' + niceTime(o.slice(11, 16)) : '';
      return `${DOW[x.getDay()]} ${dd} ${months[m - 1]}${tm}`; };
    const tix = s => {
      let k = LLLINK.kind(s[7]);
      if (s[23] === 'v' && k === 'tickets') k = 'venue';
      const tags = s[22] === 1 ? [['free', 'Free']] : [];
      if (s[18] === 'sold out') {
        const rs = Array.isArray(s[25]) ? s[25] : null;
        if (!rs && (k === 'info' || k === 'venue')) return {tags: [['soldout', 'Sold out']], kind: 'info', ext: false, url: croot + 'venues/' + s[11] + '.html', label: 'Venue info'};
        return {tags: [['soldout', 'Sold out']], kind: rs || k === 'resale' ? 'resale' : k, ext: true, url: rs ? rs[1] : LLLINK.utm(s[7]),
                label: rs ? 'Resale: ' + rs[0] : k === 'resale' ? 'Resale tickets' : 'Check for resale'};
      }
      if (k === 'venue') return {tags, kind: k, ext: true, url: LLLINK.utm(s[7]), label: 'Venue info'};
      if (k === 'tickets') return {tags, kind: k, ext: true, url: LLLINK.utm(s[7]), label: s[24] ? 'On sale ' + onsaleWhen(s[24]) : 'Get tickets'};
      if (k === 'resale') return {tags, kind: k, ext: true, url: LLLINK.utm(s[7]), label: 'Resale tickets'};
      return {tags, kind: 'info', ext: false, url: croot + 'venues/' + s[11] + '.html', label: 'Venue info'};
    };
    const tixTags = t => t.tags.map(([c, x]) => `<span class="tag ${c}">${x}</span>`).join('');
    const buy = (s, gp, t) => {
      t = t || tix(s);
      if (!t.ext) return `<a href="${esc(t.url)}">${t.label} →</a>`;
      const tk = `data-tk="${t.kind}" data-seller="${esc(LLLINK.host(t.url))}" data-artist="${esc(s[2])}" data-venue="${esc(s[4])}" data-city="${esc(s[6])}"`;
      return `<a${t.kind === 'resale' ? ' class="resale"' : ''} href="${esc(t.url)}" target="_blank" rel="noopener" ${tk}>${esc(t.label)} ↗</a>` +
        (s[18] === 'sold out' ? `<a class="safe" href="${root}safe-tickets.html">Buying safely →</a>` : '');
    };
    window.LLGUIDE = {tix, tixTags, buy};
    // How far, in words: minutes on foot up to 3 km, else km. Only a rough guess when we only know the suburb or town.
    const walk = s => {
      const d = dOf(s); if (d == null) return '';
      if (s[17] === 2) return `about ${Math.max(1, Math.round(d))} km`;
      if (s[17] && d < 1.5) return `in ${esc(s[5] || s[6])}`;
      return d <= 3 ? `${s[17] ? 'about ' : ''}${Math.max(1, Math.round(d * 16))} min walk` : `${d < 10 ? d.toFixed(1) : Math.round(d)} km away`;
    };
    const dirUrl = s => {
      const d = loc ? dOf(s) : null, dest = s[15] != null && !s[17] ? `${s[15]},${s[16]}` : `${s[4]}, ${s[5] || s[6]}`, foot = d != null && d <= 3;
      if (window.LLAPP && LLAPP.ios()) return `https://maps.apple.com/?daddr=${encodeURIComponent(dest)}&dirflg=${foot ? 'w' : 'd'}`;
      return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}${foot ? '&travelmode=walking' : ''}`;
    };
    // The time block at the start of each row (the day is the heading above it).
    const timeBlock = (s, st) => {
      if (st === 'now') return '<div class="gd tnt now"><b>On</b><small>now</small></div>';
      if (!s[1]) return '<div class="gd tnt"><b>TBC</b><small>time</small></div>';
      const t = niceTime(s[1]), m = /^(\d+(?::\d+)?)(am|pm)$/.exec(t) || [t, t, ''];
      return `<div class="gd tnt"><b>${esc(m[1])}</b><small>${esc(m[2])}</small></div>`;
    };
    const soon = (s, st) => { if (st !== 'later') return ''; const m = Math.round((startOf(s) - Date.now()) / 6e4); return m <= 90 ? `<span class="tag soon">Starts in ${m} min</span>` : ''; };
    const near = () => place === NEAR && loc;
    function row(s, dayTag) {
      const st = stateOf(s), u = pic(pics.a[s[3]] || pics.v[s[11]]).replace('/500x500-', '/120x120-'), gp = esc(gpath(s[14]) || (croot + 'artists/' + s[3])), t = tix(s);
      const th = u ? `<a class="gth" href="${gp}" tabindex="-1" aria-hidden="true"><img src="${esc(u)}" alt="" loading="lazy" width="58" height="58"></a>` : LLPOSTER.small(s[2], s[12], gp);
      const far = near() ? walk(s) : '';
      return `<li class="gig th tng">${timeBlock(s, st)}${th}<div class="gi"><a class="gname" href="${gp}">${esc(s[2])}</a>` +
        (s[8] ? `<span class="gsup">with ${esc(s[8])}</span>` : '') +
        `<span class="gw">${dayTag ? esc(dayTag) + ' · ' : ''}<a class="vlink" href="${croot}venues/${esc(s[11])}.html">${esc(s[4])}</a>, ${esc(place && place !== '' ? (s[5] || s[6]) : s[6])}${far ? ` · <b class="kmtag">${far}</b>` : ''}</span>` +
        tixTags(t) + soon(s, st) + (s[21] && (ageOn || s[21] !== 'u') ? `<span class="tag age age-${esc(s[21])}" title="${s[21] === 'u' || s[21] === 'g' ? 'From the venue, not the listing. Check the ticket page.' : 'From the listing'}">${AGE[s[21]]}</span>` : '') + `</div>` +
        `<div class="ga">${buy(s, gp, t)}<span class="ga2">` +
        (near() && s[0] <= addDays(1) ? `<a class="dir" href="${esc(dirUrl(s))}" target="_blank" rel="noopener" data-tk="directions" data-artist="${esc(s[2])}" data-venue="${esc(s[4])}" title="Directions" aria-label="Directions"><i class=ic-nav aria-hidden=true></i></a>`
          : `<a class="cal" href="${esc(calUrl(s))}" target="_blank" rel="noopener" title="Add to calendar" aria-label="Add to calendar"><i class=ic-cal aria-hidden=true></i></a>`) +
        `<button class="save" type="button" data-gig="${esc(JSON.stringify({id: s[13], d: s[0], tm: s[1], a: s[2], s: s[3], v: s[4], c: s[6], u: s[7], vs: s[11], p: s[14]}))}" aria-pressed="false" title="Save to My gigs" aria-label="Save to My gigs"><i class=ic-heart aria-hidden=true></i></button></span></div></li>`;
    }

    const strip = document.querySelector('#gbar .filters');
    const tonightEl = $('tonight');
    // Date tiles: Any time, Tonight, then the next 9 days with how many gigs each, then This weekend and Next 30 days.
    function paintStrip(base) {
      const n = {}; base.forEach(s => { n[s[0]] = (n[s[0]] || 0) + 1; });
      const nTn = base.filter(s => { const st = stateOf(s); return st && st !== 'gone'; }).length;
      let h = `<button data-when="all" aria-pressed="${when === 'all'}"><small>Any</small><b>All</b><small>time</small></button>` +
        `<button data-when="d:${night}" class="tntile" aria-pressed="${when === 'd:' + night}"><small>Tonight</small><b>${+night.slice(8)}</b><small>${nTn} ${nTn === 1 ? 'gig' : 'gigs'}</small></button>`;
      for (let i = 1; i < 10; i++) {
        const dIso = addDays(late ? i - 1 : i); if (dIso === night) continue;
        const [y, m, dd] = dIso.split('-').map(Number);
        const lab = dIso === addDays(1) && !late ? 'Tomorrow' : new Date(y, m - 1, dd).toLocaleDateString('en-AU', {weekday: 'short'});
        h += `<button data-when="d:${dIso}" aria-pressed="${when === 'd:' + dIso}"><small>${lab}</small><b>${dd}</b><small>${n[dIso] || 0} ${n[dIso] === 1 ? 'gig' : 'gigs'}</small></button>`;
      }
      h += `<button data-when="weekend" aria-pressed="${when === 'weekend'}"><small>This</small><b>Wknd</b><small>Fri–Sun</small></button>` +
        `<button data-when="month" aria-pressed="${when === 'month'}"><small>Next</small><b>30</b><small>days</small></button>`;
      strip.innerHTML = h;
      const on = strip.querySelector('[aria-pressed=true]'); if (on && on.dataset.when !== 'all' && on.scrollIntoView && !strip.dataset.sc) { strip.dataset.sc = 1; strip.scrollLeft = on.offsetLeft - 60; }
    }
    // "Tonight in <city>": picture cards for today's gigs, on the Any-time view of a city or all of Australia.
    const t12 = t => { let [h, mi] = t.split(':').map(Number); const ap = h >= 12 ? 'pm' : 'am'; h = h % 12 || 12; return h + (mi ? ':' + String(mi).padStart(2, '0') : '') + ap; };
    function paintTonight(term, list) {
      if (!tonightEl) return;
      if (term || when !== 'all' || near() || view !== 'list') { tonightEl.innerHTML = ''; return; }
      const tn = list.filter(s => { const st = stateOf(s); return st && st !== 'gone'; });
      const ph = s => pics.a[s[3]] || pics.v[s[11]] ? 1 : 0;
      const top = tn.slice().sort((a, b) => ph(b) - ph(a)).slice(0, 8);
      if (!top.length) { tonightEl.innerHTML = ''; return; }
      const big = u => !u ? '' : u.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${u.slice(3)}/500x500-000000-80-0-0.jpg` : u;
      tonightEl.innerHTML = `<div class="ghead"><h2>Tonight ${place ? 'in ' + esc(place) : 'around ' + CN}</h2>${tn.length > top.length ? `<button type="button" class="linkish" data-tonight>All ${tn.length} tonight →</button>` : ''}</div><div class="gcgrid">` +
        top.map(s => { const u = big(pics.a[s[3]] || pics.v[s[11]]); const face = u ? `<span class="gcpic" style="background-image:url(&quot;${esc(u)}&quot;)"></span>` : LLPOSTER.big(s[2], s[12]);
          return `<a class="gcard" href="${esc(gpath(s[14]) || (croot + 'artists/' + s[3]))}">${face}<span class="gcd"><b>${s[1] ? t12(s[1]) : 'Today'}</b></span>` +
            `<span class="gcin"><strong>${esc(s[2])}</strong><span>${esc(s[4])}, ${esc(s[5] && s[5] !== s[6] ? s[5] : s[6])}</span></span></a>`; }).join('') + '</div>';
    }
    if (tonightEl) tonightEl.addEventListener('click', ev => { if (ev.target.closest('[data-tonight]')) { when = 'd:' + night; shown = 80; render(); } });

    // The bar: where you are, how far, List or Map.
    const openBox = on => { lbox.hidden = !on; lbtn.setAttribute('aria-expanded', String(on)); };
    function paintBar(dayPool) {
      where.textContent = place === NEAR ? (loc.label === 'you' ? 'Near you' : 'Near ' + loc.label) : place || 'All of ' + CN;
      kmSel.hidden = place !== NEAR;
      if (place === NEAR) {
        const narrow = matchMedia('(max-width:760px)').matches;
        [...kmSel.options].forEach(x => { x.textContent = `${narrow ? (x.value === '2' ? 'Walking' : x.value + ' km') : x.dataset.t} (${dayPool.filter(s => inR(s, x.value)).length})`; });
        kmSel.value = km;
      }
      $('gCity').value = place === NEAR ? '-' : place;
      const h1 = document.querySelector('.page-title h1');
      if (h1 && !guide.dataset.city) h1.textContent = place === NEAR ? `Gigs near ${spotName()}` : place ? `${place} gig guide` : 'Gig guide';
    }
    // Where you are is one setting for the whole site (this device): the homepage, this page, the banner and the
    // artist pages all read the same llLoc (your spot) and llCity. Same rules as the homepage: picking a city
    // replaces your spot; setting a spot also sets your nearest city. "All of Australia" is just a view, saved nowhere.
    const nearestCity = l => { let best = '', bd = 1e9; [...$('gCity').options].forEach(x => { if (!x.dataset.lat) return;
      const a = +x.dataset.lat, b = +x.dataset.lon, h = Math.sin(rad(a - l.lat) / 2) ** 2 + Math.cos(rad(l.lat)) * Math.cos(rad(a)) * Math.sin(rad(b - l.lon) / 2) ** 2, d = 12742 * Math.asin(Math.sqrt(h));
      if (d < bd) { bd = d; best = x.value; } }); return best; };
    function setPlace(p) {
      place = p; city.value = p; shown = 80; openBox(false);
      if (p && p !== NEAR) { loc = null; dist = {}; try { localStorage.removeItem(LLSPOT.loc); } catch (e) {} if (window.LL) LL.setCity(p); }
      render();
    }
    function setLoc(l) {
      loc = l; dist = {}; try { localStorage.setItem(LLSPOT.loc, JSON.stringify(l)); } catch (e) {} msg.textContent = MSG;
      const c = nearestCity(l); if (c && window.LL) LL.setCity(c);
      setPlace(NEAR);
    }
    function gps(quiet) {
      if (!navigator.geolocation) { if (!quiet) msg.textContent = "Your browser can't share your location. Type a suburb instead."; return; }
      if (!quiet) msg.textContent = 'Finding you…';
      navigator.geolocation.getCurrentPosition(async p => {
        const l = {lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4), label: 'you', gps: 1, at: Date.now()};
        try { const r = await (await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&zoom=14&lat=${l.lat}&lon=${l.lon}`)).json();
          const a = r.address || {}; l.label = a.suburb || a.town || a.village || a.city || a.hamlet || 'you'; } catch (e) {}
        if (quiet && place !== NEAR) { loc = l; dist = {}; try { localStorage.setItem(LLSPOT.loc, JSON.stringify(l)); } catch (e) {} return; }
        setLoc(l);
      }, () => { if (!quiet) { msg.textContent = "We couldn't get your location. Type a suburb or postcode instead."; openBox(true); } },
      {timeout: 10000, maximumAge: 120000, enableHighAccuracy: true});
    }
    $('gGps').addEventListener('click', () => gps(false));
    lbtn.addEventListener('click', () => openBox(lbox.hidden));
    $('gForm').addEventListener('submit', async ev => {
      ev.preventDefault();
      const v = ev.target.q.value.trim(); if (!v) { msg.textContent = 'Type a suburb or postcode.'; return; }
      msg.textContent = 'Looking that up…';
      try {
        const r = await (await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=${CC2}&addressdetails=1&q=${encodeURIComponent(v)}`)).json();
        if (!r.length) { msg.textContent = `We couldn't find "${v}". Try a suburb name or a 4-digit postcode.`; return; }
        const a = r[0].address || {};
        ev.target.q.value = '';
        setLoc({lat: +(+r[0].lat).toFixed(4), lon: +(+r[0].lon).toFixed(4), label: a.suburb || a.town || a.village || a.city || v.replace(/\b\w/g, c => c.toUpperCase())});
      } catch (err) { msg.textContent = "Couldn't look that up right now. Try again in a moment."; }
    });
    $('gCity').addEventListener('change', ev => setPlace(ev.target.value));
    kmSel.addEventListener('change', () => { km = kmSel.value; kmMine = true; try { localStorage.setItem('llKm', km); } catch (e) {} shown = 80; render(); });
    document.querySelector('#gbar .tnview').addEventListener('click', ev => {
      const b = ev.target.closest('button'); if (!b) return;
      view = b.dataset.v; b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      render();
    });

    function render() {
      const term = q.value.trim().toLowerCase(), g = genre ? genre.value : '';
      let lo = late ? night : today, hi = '9999';
      if (when === 'month') hi = addDays(30); else if (when === 'weekend') [lo, hi] = weekend();
      else if (when.startsWith('d:')) lo = hi = when.slice(2);
      const tnight = when === 'd:' + night;
      // Everything that passes search and filters (any place), for the distance counts and date strip.
      const base = all.filter(s => (s[0] >= (late ? night : today)) && stateOf(s) !== 'gone' && (!g || s[12] === g) &&
        (!ageOn || ['a', 'g', 'u'].includes(s[21])) && (!freeOn || s[22] === 1) &&
        (!term || (s[2] + ' ' + s[4] + ' ' + s[5] + ' ' + s[6] + ' ' + s[8]).toLowerCase().includes(term)));
      const inDays = s => tnight ? stateOf(s) !== '' : s[0] >= lo && s[0] <= hi;
      const dayPool = base.filter(inDays);
      if (place === NEAR && !kmMine) km = KMS.find(v => dayPool.filter(s => inR(s, v)).length >= (tnight ? 3 : 8)) || KMS[KMS.length - 1];
      const list = dayPool.filter(inPlace);
      if (near()) {   // near you: each day in start-time order (on now first), then closest
        const o = {now: 0, later: 1, tbc: 2, '': 1};
        list.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0) || (o[stateOf(a)] - o[stateOf(b)]) || (a[1] || '99').localeCompare(b[1] || '99') || dOf(a) - dOf(b));
      } else list.sort(LLRANK.byDayThenBest(LLRANK.context()));   // each day's best gigs first (see LLRANK)
      paintBar(dayPool);
      paintStrip(base.filter(inPlace));
      paintTonight(term, list);
      const span = place === NEAR ? `${kmWords(km)} of ${esc(spotName())}` : place ? 'in ' + esc(place) : 'around ' + CN;
      const nNow = tnight ? list.filter(s => stateOf(s) === 'now').length : 0;
      head.textContent = tnight ? 'Tonight' : when === 'all' ? 'Coming up' : 'Gigs';
      count.innerHTML = list.length ? `<b>${list.length.toLocaleString()} ${list.length === 1 ? 'gig' : 'gigs'}</b> ${tnight ? 'tonight ' : ''}${span}${nNow ? `, ${nNow} on now` : ''}.`
        : tnight && late ? `Tonight's gigs ${span} have finished, as far as we know.` : `Nothing we know of ${tnight ? 'tonight ' : ''}${span}${term || g || ageOn || freeOn ? ' that matches' : ''}.`;
      mapEl.hidden = view !== 'map'; out.hidden = view !== 'list';
      if (view === 'map') { more.hidden = true; drawMap(list.slice(0, 400)); drawNext(list, tnight); return; }
      let html = '', day = '';
      const perDay = {}; list.forEach(s => { perDay[s[0]] = (perDay[s[0]] || 0) + 1; });
      for (const s of list.slice(0, shown)) {
        const dk = tnight ? night : s[0];
        if (dk !== day) { const [y, m, dd] = dk.split('-').map(Number);
          const lab = dk === night ? 'Tonight' : dk === addDays(1) && !late ? 'Tomorrow' : new Date(y, m - 1, dd).toLocaleDateString('en-AU', {weekday: 'long', day: 'numeric', month: 'long'});
          html += (day ? '</ul>' : '') + (tnight ? '' : `<h3 class="month gday">${lab} <span class="gdn">${perDay[dk]} ${perDay[dk] === 1 ? 'gig' : 'gigs'}</span></h3>`) + '<ul class="gigs">'; day = dk; }
        html += row(s);
      }
      out.innerHTML = html + (day ? '</ul>' : '');
      if (window.MY) MY.paint();
      more.hidden = list.length <= shown;
      drawNext(list, tnight);
    }
    // Coming up near you: under a quiet Tonight near you, so the page is never a dead end.
    function drawNext(list, tnight) {
      if (!tnight || !near() || list.length >= 5 || view !== 'list') { nextEl.hidden = true; nextEl.innerHTML = ''; return; }
      const pool = all.filter(s => s[0] > night && s[0] <= addDays(14) && !stateOf(s));
      const r = KMS.find(v => +v >= +km && pool.filter(s => inR(s, v)).length >= 4) || KMS[KMS.length - 1];
      const rows = pool.filter(s => inR(s, r)).sort((a, b) => a[0].localeCompare(b[0]) || (a[1] || '99').localeCompare(b[1] || '99') || dOf(a) - dOf(b)).slice(0, 8);
      if (!rows.length) { nextEl.hidden = true; nextEl.innerHTML = ''; return; }
      const tag = s => { const [y, m, d] = s[0].split('-').map(Number); return new Date(y, m - 1, d).toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'}); };
      nextEl.innerHTML = `<div class="ghead"><h2>Coming up near you</h2><p class="count">The next gigs ${kmWords(r)} of ${esc(spotName())}.</p></div><ul class="gigs">${rows.map(s => row(s, tag(s))).join('')}</ul>`;
      nextEl.hidden = false;
      if (window.MY) MY.paint();
    }
    // Map: loads only when someone taps Map. Gigs at the same venue share one pin; tonight's on-now pins are red.
    function leaflet() {
      if (window.L) return Promise.resolve();
      return new Promise((ok, no) => {
        const c = document.createElement('link'); c.rel = 'stylesheet'; c.href = root + 'vendor/leaflet/leaflet.css'; document.head.appendChild(c);
        const s = document.createElement('script'); s.src = root + 'vendor/leaflet/leaflet.js'; s.onload = ok; s.onerror = no; document.head.appendChild(s);
      });
    }
    function drawMap(rows) {
      leaflet().then(() => {
        const L = window.L;
        if (!map) {
          map = L.map(mapEl, {zoomControl: true, scrollWheelZoom: false});
          L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
          const dark = document.documentElement.dataset.theme === 'dark' || (document.documentElement.dataset.theme !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches);
          if (dark) mapEl.classList.add('fdark');
        }
        if (layer) layer.remove();
        layer = L.layerGroup().addTo(map);
        const pts = [];
        if (near()) { pts.push([loc.lat, loc.lon]); L.circleMarker([loc.lat, loc.lon], {radius: 8, color: '#fff', weight: 3, fillColor: '#1d47e6', fillOpacity: 1}).bindTooltip('You').addTo(layer); }
        const byV = {};
        rows.filter(s => s[15] != null && (near() || s[17] !== 2)).forEach(s => { (byV[s[11]] = byV[s[11]] || []).push(s); });
        Object.values(byV).sort((a, b) => a.some(s => stateOf(s) === 'now') - b.some(s => stateOf(s) === 'now')).forEach(xs => {
          const s = xs[0], ll = [s[15], s[16]]; pts.push(ll);
          const on = xs.some(x => stateOf(x) === 'now');
          const dl = x => { const st = stateOf(x); if (st === 'now') return 'On now'; const [y, m, d] = x[0].split('-').map(Number);
            const dd = st ? '' : new Date(y, m - 1, d).toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric'}) + ' '; return dd + (x[1] ? niceTime(x[1]) : st ? 'Time TBC' : ''); };
          const html = `<div class="tnpop"><b>${esc(s[4])}</b>${near() ? `<small>${walk(s)}</small>` : ''}` + xs.slice(0, 6).map(x =>
            `<p><span class="tnptime">${esc(dl(x))}</span> <a href="${esc(gpath(x[14]) || (croot + 'artists/' + x[3]))}">${esc(x[2])}</a></p>`).join('') +
            (xs.length > 6 ? `<p><a href="${croot}venues/${esc(s[11])}.html">+${xs.length - 6} more →</a></p>` : '') +
            `<p class="tnpa">${buy(s, '', tix(s))} <a href="${esc(dirUrl(s))}" target="_blank" rel="noopener" data-tk="directions" data-artist="${esc(s[2])}" data-venue="${esc(s[4])}">Directions ↗</a></p></div>`;
          L.circleMarker(ll, {radius: on ? 11 : 9, color: '#fff', weight: 2, fillColor: on ? '#d4341b' : '#141414', fillOpacity: 1}).bindPopup(html, {maxWidth: 260}).addTo(layer);
        });
        setTimeout(() => { map.invalidateSize(); if (pts.length) map.fitBounds(L.latLngBounds(pts).pad(0.15), {maxZoom: 16}); else map.setView([-28, 134], 4); }, 0);
      }).catch(() => { mapEl.innerHTML = '<p class="note" style="padding:16px">The map couldn\'t load. Try the list instead.</p>'; });
    }

    strip.addEventListener('click', ev => {
      const b = ev.target.closest('button'); if (!b) return;
      when = b.dataset.when; shown = 80; render();
    });
    let t; q.addEventListener('input', () => { clearTimeout(t); t = setTimeout(() => { shown = 80; render(); }, 120); });
    if (genre) genre.addEventListener('change', () => { shown = 80; LLRANK.bump('g', genre.value); render(); });
    if (fAge) fAge.addEventListener('click', () => { ageOn = !ageOn; fAge.setAttribute('aria-pressed', ageOn); shown = 80; render(); });
    if (fFree) fFree.addEventListener('click', () => { freeOn = !freeOn; fFree.setAttribute('aria-pressed', freeOn); shown = 80; render(); });
    more.addEventListener('click', () => { shown += 120; render(); });
    city.value = place;
    if (params.get('tonight') === '1' && !loc) openBox(true);   // Tonight near me, but we don't know where you are yet
    Promise.all([fetch(droot + 'gigs.json').then(r => r.json()), fetch(droot + 'data/pics.json').then(r => r.json()).catch(() => null)])
      .then(([d, p]) => { all = d; if (p) pics = p; render(); if (LLRANK.knows()) LLRANK.loadRel().then(render); })
      .catch(() => { count.textContent = 'Could not load the gig list. Try refreshing the page.'; });
    // Already let us use your location? Get a fresh fix, since you're probably out, not at home.
    if (place === NEAR && navigator.permissions && navigator.geolocation) navigator.permissions.query({name: 'geolocation'}).then(r => {
      if (r.state === 'granted' && loc && loc.gps && Date.now() - (loc.at || 0) > 15 * 6e4) gps(true);
    }).catch(() => {});
  }
}
{
  // Countdowns to the next show / festival.
  const pad = n => String(n).padStart(2, '0');
  const t = new Date(); const today = new Date(t.getFullYear(), t.getMonth(), t.getDate());
  document.querySelectorAll('[data-countdown]').forEach(el => {
    const [y, m, dd] = el.dataset.countdown.split('-').map(Number);
    const days = Math.round((new Date(y, m - 1, dd) - today) / 86400000);
    const num = el.querySelector('.cd-num'), lab = el.querySelector('.cd-lab');
    if (days > 1) { num.textContent = days; lab.textContent = 'days to go'; }
    else if (days === 1) { num.textContent = '1'; lab.textContent = 'day to go'; }
    else if (days === 0) { num.textContent = 'Tonight'; lab.textContent = ''; num.style.fontSize = '44px'; }
    else el.remove();
  });
}

// Links to other websites (including ones added by the gig guide) open in a new tab.
document.addEventListener("click", function (ev) {
  var a = ev.target.closest && ev.target.closest("a[href]");
  if (!a || a.target || ev.defaultPrevented) return;
  if (a.host && a.host !== location.host && /^https?:/.test(a.protocol) && !/(^|\.)livelouder\.(com\.au|co\.nz)$/.test(a.hostname)) {   // the two country sites count as one
    a.target = "_blank";
    a.rel = (a.rel ? a.rel + " " : "") + "noopener";
  }
});

// Homepage: gigs near you. Set your spot (location, a town/postcode, or a city) and see gigs by distance.
// Your spot is kept on this device only (localStorage "llLoc"); town lookups use OpenStreetMap.
{
  const sel = document.getElementById('nearCity'), list = document.getElementById('nearList');
  if (sel && list) {
    const root = document.body.dataset.root || '';
    const $ = id => document.getElementById(id);
    const box = $('locBox'), btn = $('nearLoc'), km = $('nearKm'), sum = $('nearSum'), msg = $('locMsg');
    const has = c => [...sel.options].some(o => o.value === c);
    const startCity = [LL.city(), LL.guess()].find(c => c && has(c));
    if (startCity) sel.value = startCity;
    const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const t = new Date(), pad = n => String(n).padStart(2, '0');
    const today = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`;
    const rad = x => x * Math.PI / 180;
    const dist = (a, b, c, d) => { const h = Math.sin(rad(c - a) / 2) ** 2 + Math.cos(rad(a)) * Math.cos(rad(c)) * Math.sin(rad(d - b) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
    let all = null, loc = null;
    try { loc = JSON.parse(localStorage.getItem(LLSPOT.loc) || 'null'); } catch (e) {}
    let kmMine = false;   // until someone picks a distance, we pick one that suits where they are (see autoKm)
    try { const k = localStorage.getItem('llKm'); if (k && [...km.options].some(o => o.value === k)) { km.value = k; kmMine = true; } } catch (e) {}
    const saveLoc = l => { loc = l; try { l ? localStorage.setItem(LLSPOT.loc, JSON.stringify(l)) : localStorage.removeItem(LLSPOT.loc); } catch (e) {} };
    // The nearest big city, for the "This weekend in…" links and for other pages.
    function nearestCity(l) {
      let best = null, bd = 1e9;
      [...sel.options].forEach(o => { if (!o.dataset.lat) return; const dd = dist(l.lat, l.lon, +o.dataset.lat, +o.dataset.lon); if (dd < bd) { bd = dd; best = o.value; } });
      return best;
    }
    // Picture cards: the artist's photo, else the venue's photo, else a colourful poster with their initials.
    let pics = {a: {}, v: {}};
    const pic = u => !u ? '' : u.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${u.slice(3)}/500x500-000000-80-0-0.jpg` : u;
    const hueOf = n => { let h = 0; for (const ch of n) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
    function stub(s, d, approx, n) {
      const [y, m, dd] = s[0].split('-').map(Number);
      const day = llDay(s[0], s[1]) || new Date(y, m - 1, dd).toLocaleDateString('en-AU', {weekday: 'short'});
      const far = d == null ? '' : `<em class="km">${approx ? 'about ' : ''}${d < 1 ? 'under 1' : d < 10 ? d.toFixed(0) : Math.round(d / 5) * 5} km</em>`;
      const town = s[5] && s[5] !== s[6] ? s[5] : s[6];
      const u = pic(pics.a[s[3]] || pics.v[s[11]]);
      const face = u ? `<span class="gcpic" style="background-image:url(&quot;${esc(u)}&quot;)"></span>` : LLPOSTER.big(s[2], s[12]);
      // An artist with several shows gets one tile that opens their page, where all the dates and venues are.
      const multi = n > 1, href = multi ? croot + 'artists/' + s[3] : (gpath(s[14]) || (croot + 'artists/' + s[3]));
      return `<a class="gcard" href="${esc(href)}">${face}<span class="gcd"><b>${dd}</b><small>${months[m - 1]}</small></span>` +
        `<span class="gcin"><strong>${esc(s[2])}</strong><span>${day} · ${esc(s[4])}${loc ? ', ' + esc(town) : ''}</span>` +
        `${multi ? `<em class="gmore">+${n - 1} more ${n === 2 ? 'date' : 'dates'}</em>` : ''}${far}</span></a>`;
    }
    function links(c) {
      const o = [...sel.options].find(x => x.value === c) || sel.options[0];
      document.querySelectorAll('#near .nc').forEach(x => x.textContent = o.value);
      $('nearWk').href = `${croot}gigs/${o.dataset.slug}-this-weekend.html`;
      $('nearAll').href = loc ? `${croot}gigs/index.html?near=1` : `${croot}gigs/index.html?city=${encodeURIComponent(o.value)}`;   // the main gig guide: near your spot, or set to this city
    }
    function render() {
      km.hidden = !loc;
      $('nearWhere').textContent = loc ? loc.label : sel.value;
      links(loc ? (loc.city || sel.value) : sel.value);
      if (!all) return;
      const ctx = LLRANK.context();
      // The pick of the next two weeks (longer if it's quiet), plus anything by artists they follow or gigs they saved.
      const window_ = (xs, get) => {
        for (const days of [14, 30, 90, 9999]) {
          const hi = new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);
          const p = xs.filter(x => { const s = get(x); return s[0] <= hi || ((ctx.fol[s[3]] || ctx.saved[s[13]]) && s[0] <= new Date(Date.now() + 120 * 864e5).toISOString().slice(0, 10)); });
          if (p.length >= 16 || days === 9999) return [p, days];
        }
      };
      const when_ = days => days === 14 ? ' in the next two weeks' : days === 30 ? ' this month' : days === 90 ? ' coming up' : '';
      const pickLine = (days, n, where) => (LLRANK.knows() ? 'Picked for you from ' : 'The pick of ') + `${n.toLocaleString()} gigs ${where}${when_(days)}.`;
      if (!loc) {
        if ($('nearSuggest')) $('nearSuggest').hidden = true;
        const cityRows = all.filter(s => s[6] === sel.value && s[0] >= today);
        const [pool, days] = window_(cityRows, s => s);
        const rows = LLRANK.pick(pool, 8, ctx);
        sum.textContent = rows.length ? pickLine(days, pool.length, 'in ' + sel.value) : '';
        list.innerHTML = rows.length ? rows.map(s => stub(s, null, false, rows.n[s[3]])).join('') : `<p class="note">No shows listed in ${esc(sel.value)} right now. Try another city.</p>`;
        return;
      }
      const sug = $('nearSuggest');
      const soon = all.filter(s => s[0] >= today && s.length > 16 && (s[15] != null || s[5]))
        .map(s => ({s, d: s[15] != null ? dist(loc.lat, loc.lon, s[15], s[16]) : null, a: !!s[17]}));
      const inR = v => soon.filter(x => LLKM.hit(x.s, loc, v, x.d));
      // No distance chosen yet: the smallest that has a good number of gigs in the next two months
      // (5 km in the middle of a city, 25 km or more out of town).
      if (!kmMine) {
        const in60 = new Date(Date.now() + 60 * 864e5).toISOString().slice(0, 10);
        const pickV = ['5', '10', '25', '50', '100'].find(v => inR(v).filter(x => x.s[0] <= in60).length >= 12) || '200';
        km.value = pickV; try { localStorage.setItem('llKmAuto', pickV); } catch (e) {}
      }
      // Counts on each choice: "Walking distance (3)", "5 km (24)".
      [...km.options].forEach(o => { o.textContent = `${o.dataset.t} (${inR(o.value).length})`; });
      const R = km.value, where = LLKM.label(R, loc.label);
      const near = inR(R).sort((a, b) => a.s[0].localeCompare(b.s[0]) || (a.d || 0) - (b.d || 0));
      if (sug) {
        sug.hidden = near.length >= 3;
        const tIn = sug.querySelector('input[name=town]');
        if (tIn && !tIn.dataset.touched && loc.label !== 'you') tIn.value = loc.label;
        if (tIn) tIn.oninput = () => { tIn.dataset.touched = '1'; };
      }
      if (near.length >= 3) {
        const [pool, days] = window_(near, x => x.s), info = new Map(pool.map(x => [x.s, x]));
        const rows = LLRANK.pick(pool.map(x => x.s), innerWidth < 600 ? 6 : 12, ctx);
        sum.textContent = `${near.length} ${near.length === 1 ? 'gig' : 'gigs'} ${where}. ` + (LLRANK.knows() ? 'Picked for you' : 'Here\'s the pick') + `${when_(days)}.`;
        list.innerHTML = rows.map(s => { const x = info.get(s); return stub(s, x.d, x.a, rows.n[s[3]]); }).join('');
      } else if (R === 'sub' || +R < 25) {
        // A small area with hardly anything on: say so, and show the next distance up that has some.
        const vals = [...km.options].map(o => o.value).filter(v => v !== 'sub' && +v > (R === 'sub' ? 0 : +R));
        const nx = vals.find(v => inR(v).length >= 3) || vals[vals.length - 1];
        const wider = inR(nx), [pool, days] = window_(wider, x => x.s), info = new Map(pool.map(x => [x.s, x]));
        const rows = LLRANK.pick(pool.map(x => x.s), innerWidth < 600 ? 6 : 12, ctx);
        sum.textContent = `${near.length ? 'Only ' + near.length : 'Nothing'} ${where}${near.length ? '' : ' yet'}, so here's ${LLKM.short(nx)} too${when_(days)}.`;
        list.innerHTML = rows.map(s => { const x = info.get(s); return stub(s, x.d, x.a, rows.n[s[3]]); }).join('');
      } else {
        const in60 = new Date(Date.now() + 60 * 864e5).toISOString().slice(0, 10);
        const geo = soon.filter(x => x.d != null);
        const pool = geo.filter(x => x.s[0] <= in60).length >= 8 ? geo.filter(x => x.s[0] <= in60) : geo;
        // Nearest first, but treat venues within ~15 km of each other as the same distance and show the soonest of those first.
        const seenA = {}, cnt = {};
        pool.forEach(x => { cnt[x.s[3]] = (cnt[x.s[3]] || 0) + 1; });
        const close = pool.sort((a, b) => (Math.round(a.d / 15) - Math.round(b.d / 15)) || a.s[0].localeCompare(b.s[0]))
          .filter(x => !seenA[x.s[3]] && (seenA[x.s[3]] = 1)).slice(0, innerWidth < 600 ? 6 : 8);   // one tile per artist
        sum.textContent = near.length ? `Only ${near.length} ${where} so far, so here are the closest gigs.` : `Nothing listed ${where} yet, so here are the closest gigs. More local venues are being added every day.`;
        list.innerHTML = close.map(x => stub(x.s, x.d, x.a, cnt[x.s[3]])).join('');
      }
    }
    function setLoc(l) { l.city = nearestCity(l); saveLoc(l); if (l.city) { sel.value = l.city; LL.setCity(l.city); } box.hidden = true; btn.setAttribute('aria-expanded', 'false'); render(); }
    btn.addEventListener('click', () => { box.hidden = !box.hidden; btn.setAttribute('aria-expanded', String(!box.hidden)); if (!box.hidden && loc) sel.value = ''; });
    // "<i class=ic-pin aria-hidden=true></i> Gigs near me" in the top banner: jump down, and ask where you are if we don't know yet.
    document.querySelectorAll('[data-nearme]').forEach(a => a.addEventListener('click', e => {
      e.preventDefault();
      document.getElementById('near').scrollIntoView({behavior: 'smooth', block: 'start'});
      if (!loc) { box.hidden = false; btn.setAttribute('aria-expanded', 'true'); }
    }));
    if (location.hash === '#near' && !loc) { box.hidden = false; btn.setAttribute('aria-expanded', 'true'); }
    km.addEventListener('change', () => { kmMine = true; try { localStorage.setItem('llKm', km.value); } catch (e) {} render(); });
    sel.addEventListener('change', () => { if (!sel.value) return; saveLoc(null); LL.setCity(sel.value); box.hidden = true; render(); });
    document.addEventListener('llcity', ev => {   // changed on the banner, or this visit's location guess arrived
      const {city, saved} = ev.detail || {};
      if (!city || !has(city) || sel.value === city) return;
      if (!saved && (LL.city() || loc)) return;   // a guess never overrides a city or spot they chose
      if (saved) saveLoc(null);
      sel.value = city; render();
    });
    $('locGps').addEventListener('click', () => {
      if (!navigator.geolocation) { msg.textContent = "Your browser can't share your location. Type your town instead."; return; }
      msg.textContent = 'Finding you…';
      navigator.geolocation.getCurrentPosition(async p => {
        const l = {lat: +p.coords.latitude.toFixed(3), lon: +p.coords.longitude.toFixed(3), label: 'you'};
        try {
          const r = await (await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&zoom=14&lat=${l.lat}&lon=${l.lon}`)).json();
          const a = r.address || {};
          l.label = a.suburb || a.town || a.village || a.city || a.hamlet || 'you';
        } catch (e) {}
        msg.textContent = 'Your location stays on this device. We only use it to sort gigs by distance.';
        setLoc(l);
      }, () => { msg.textContent = "We couldn't get your location. Type your town or postcode instead."; }, {timeout: 10000, maximumAge: 600000});
    });
    $('locForm').addEventListener('submit', async e => {
      e.preventDefault();
      const q = e.target.q.value.trim();
      if (!q) { if (sel.value) sel.dispatchEvent(new Event('change')); else msg.textContent = 'Type a town or postcode, or pick a city.'; return; }
      msg.textContent = 'Looking that up…';
      try {
        const r = await (await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=${CC2}&addressdetails=1&q=${encodeURIComponent(q)}`)).json();
        if (!r.length) { msg.textContent = `We couldn't find "${q}". Try a town name or a 4-digit postcode.`; return; }
        const a = r[0].address || {};
        const label = /^\d{4}$/.test(q) ? (a.suburb || a.town || a.village || a.city || q) : (a.suburb || a.town || a.village || a.city || q.replace(/\b\w/g, c => c.toUpperCase()));
        msg.textContent = 'Your location stays on this device. We only use it to sort gigs by distance.';
        e.target.q.value = '';
        setLoc({lat: +(+r[0].lat).toFixed(3), lon: +(+r[0].lon).toFixed(3), label});
      } catch (err) { msg.textContent = "Couldn't look that up right now. Try again in a moment."; }
    });
    render();
    Promise.all([fetch(droot + 'gigs.json').then(r => r.json()), fetch(droot + 'data/pics.json').then(r => r.json()).catch(() => null)])
      .then(([d, p]) => { all = d; if (p) pics = p; render(); if (LLRANK.knows()) LLRANK.loadRel().then(render); }).catch(() => {});
  }
}

// Submit a gig: show town and state when the city isn't in the list.
{
  const c = document.getElementById('gcity'), o = document.getElementById('gother');
  if (c && o) c.addEventListener('change', () => { o.hidden = c.value !== 'other'; o.querySelector('input').required = c.value === 'other'; });
}

// ---------------------------------------------------------------- My gigs (saved on this device only)
window.MY = (function () {
  const KEY = 'llMy';
  const blank = () => ({gigs: {}, artists: {}, venues: {}, discogs: '', records: {}, wants: {}});
  const load = () => { try { return Object.assign(blank(), JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { return blank(); } };
  let st = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} badge(); };
  const pad = n => String(n).padStart(2, '0'), t = new Date();
  const today = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`;
  // drop gigs that have happened
  Object.keys(st.gigs).forEach(k => { if (st.gigs[k].d < today && !st.gigs[k].going) delete st.gigs[k]; }); // gigs you went to stay, as your history
  function badge() {
    const n = Object.values(st.gigs).filter(g => g.d >= today).length;  // upcoming saved gigs (shown in the account menu)
    document.querySelectorAll('.mycount').forEach(b => { b.textContent = n; b.hidden = !n; });
  }
  function paint() {
    document.querySelectorAll('button.save[data-gig]').forEach(b => {
      let id = ''; try { id = JSON.parse(b.dataset.gig).id; } catch (e) {}
      const on = !!st.gigs[id];
      b.setAttribute('aria-pressed', on);
      if (!b.querySelector('i')) b.innerHTML = '<i class=ic-heart aria-hidden=true></i>'; b.title = on ? 'Saved to My gigs' : 'Save to My gigs';
    });
    document.querySelectorAll('button.saveartist').forEach(b => {
      const on = !!st.artists[b.dataset.artist];
      b.setAttribute('aria-pressed', on); b.innerHTML = on ? '<span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Following' : '<span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Follow';
    });
    // Venues people follow: their gigs go up the lists, show on My gigs, and new gigs there are emailed.
    document.querySelectorAll('button.savevenue').forEach(b => {
      const on = !!(st.venues || {})[b.dataset.venue];
      b.setAttribute('aria-pressed', on); b.innerHTML = `<i class=ic-heart aria-hidden=true></i> ${on ? 'Following' : 'Follow venue'}`;
    });
  }
  // Saving needs an account. Signed out: open the sign-in box, remember what they tapped, and save it
  // for them as soon as they're signed in (see "pending" below).
  function gate(el, pending, title, text) {
    if (!window.ACC || ACC.user()) return false;
    let was = null; try { was = localStorage.getItem('llSignedIn'); } catch (e) {}
    if (was && !el.dataset.gated) { el.dataset.gated = '1'; ACC.session().then(u => { if (u) el.click(); else gate(el, pending, title); delete el.dataset.gated; }); return true; }
    try { localStorage.setItem('llPending', JSON.stringify(pending)); } catch (e) {}
    ACC.open({title, text: text || 'Create a free account (or sign in) and we\'ll save it for you. Your gigs and records stay on all your devices, and you get a reminder before the show.'});
    return true;
  }
  function toast(html) {
    const t = document.createElement('div'); t.className = 'toast'; t.innerHTML = html; document.body.appendChild(t);
    setTimeout(() => t.classList.add('on'), 20); setTimeout(() => { t.classList.remove('on'); setTimeout(() => t.remove(), 400); }, 5000);
  }
  function runPending() {
    if (!window.ACC || !ACC.user()) return;
    let p = null; try { p = JSON.parse(localStorage.getItem('llPending') || 'null'); localStorage.removeItem('llPending'); } catch (e) {}
    if (!p) return;
    const root = document.body.dataset.root || '';
    if (p.k === 'gig' && p.x && !st.gigs[p.x.id]) { st.gigs[p.x.id] = Object.assign(p.x, {going: false}); save(); push('gig', 'add', st.gigs[p.x.id]); toast(`<i class=ic-heart aria-hidden=true></i> Saved <b>${String(p.x.a).replace(/</g, '&lt;')}</b> to <a href="${root}my-gigs.html#gigs">your gigs</a>.`); }
    if (p.k === 'artist' && p.slug && !st.artists[p.slug]) { st.artists[p.slug] = p.name; save(); push('artist', 'add', {slug: p.slug, name: p.name}); toast(`<i class=ic-heart aria-hidden=true></i> You're following <b>${String(p.name).replace(/</g, '&lt;')}</b>.`); }
    if (p.k === 'venue' && p.slug && !st.venues[p.slug]) { st.venues[p.slug] = p.name; save(); push('venue', 'add', {slug: p.slug, name: p.name}); toast(`<i class=ic-heart aria-hidden=true></i> You're following <b>${String(p.name).replace(/</g, '&lt;')}</b>. Its gigs are on <a href="${root}my-gigs.html#artists">My gigs</a>.`); }
    if (p.k === 'rec' && p.rec) { toggleRec(p.list, p.rec, true); toast(`✓ Added <b>${String(p.rec.t).replace(/</g, '&lt;')}</b> to your <a href="${root}my-gigs.html#${p.list === 'records' ? 'records' : 'wantlist'}">${p.list === 'records' ? 'collection' : 'wantlist'}</a>.`); }
    paint(); paintRecs(); if (window.MYPAGE) MYPAGE();
  }
  document.addEventListener('acc', () => setTimeout(runPending, 50));
  document.addEventListener('click', ev => {
    const g = ev.target.closest('button.save[data-gig]'), a = ev.target.closest('button.saveartist'), vb = ev.target.closest('button.savevenue');
    if (vb) {
      if (gate(vb, {k: 'venue', slug: vb.dataset.venue, name: vb.dataset.name}, `Follow ${vb.dataset.name}`,
        `Create a free account (or sign in) and we'll show ${vb.dataset.name}'s gigs on My gigs and email you when new ones are announced. No password needed.`)) return;
      const had = !!st.venues[vb.dataset.venue];
      if (had) delete st.venues[vb.dataset.venue]; else st.venues[vb.dataset.venue] = vb.dataset.name;
      save(); paint(); if (window.MYPAGE) MYPAGE(); push('venue', had ? 'remove' : 'add', {slug: vb.dataset.venue, name: vb.dataset.name});
      return;
    }
    if (g) { let x0 = {}; try { x0 = JSON.parse(g.dataset.gig); } catch (e) {} if (gate(g, {k: 'gig', x: x0}, `Save ${x0.a || 'this gig'} to your gigs`)) return; }
    if (a && gate(a, {k: 'artist', slug: a.dataset.artist, name: a.dataset.name}, `Follow ${a.dataset.name}`,
      `Create a free account (or sign in) and we'll email you as soon as ${a.dataset.name} announces Australian dates, plus presale and on-sale times. No password needed.`)) return;
    if (g) {
      const x = JSON.parse(g.dataset.gig), had = !!st.gigs[x.id];
      if (had) delete st.gigs[x.id]; else st.gigs[x.id] = Object.assign(x, {going: false});
      save(); paint(); if (window.MYPAGE) MYPAGE(); push('gig', had ? 'remove' : 'add', had ? x : st.gigs[x.id]);
    }
    if (a) {
      const had = !!st.artists[a.dataset.artist];
      if (had) delete st.artists[a.dataset.artist]; else st.artists[a.dataset.artist] = a.dataset.name;
      save(); paint(); if (window.MYPAGE) MYPAGE(); push('artist', had ? 'remove' : 'add', {slug: a.dataset.artist, name: a.dataset.name});
    }
  });
  // Changes go to the visitor's account too, when they're signed in (account.js).
  function push(kind, op, item) { if (window.ACC) ACC.push(kind, op, item); else if (op === 'add') nudge(); }
  function nudge() {}
  function replace(next) { st = Object.assign(blank(), next); save(); paint(); if (window.MYPAGE) MYPAGE(); }
  // Records: Live Louder's own collection and wantlist. Buttons anywhere with data-addrec='{"rid","a","t","y","img",...}' data-list="records|wants".
  function toggleRec(list, rec, force) {
    const had = !!st[list][rec.rid];
    const add = force === undefined ? !had : force;
    if (add === had) return false;
    if (add) st[list][rec.rid] = Object.assign({}, rec, {add: rec.add || new Date().toISOString().slice(0, 10)}); else delete st[list][rec.rid];
    if (add && list === 'records' && st.wants[rec.rid]) { delete st.wants[rec.rid]; push('rec', 'remove', {list: 'wants', rec}); }
    save(); push('rec', add ? 'add' : 'remove', {list, rec: add ? st[list][rec.rid] : rec});
    return true;
  }
  function paintRecs() {
    document.querySelectorAll('[data-addrec]').forEach(b => {
      let r; try { r = JSON.parse(b.dataset.addrec); } catch (e) { return; }
      const on = !!st[b.dataset.list][r.rid];
      b.setAttribute('aria-pressed', on);
      b.textContent = b.dataset.list === 'records' ? (on ? '✓ In my collection' : '+ Collection') : (on ? '✓ On wantlist' : '+ Wantlist');
    });
  }
  document.addEventListener('click', ev => {
    const b = ev.target.closest('[data-addrec]'); if (!b) return;
    ev.preventDefault(); ev.stopPropagation();
    if (window.ACC && !ACC.user()) { let r0 = {}; try { r0 = JSON.parse(b.dataset.addrec); } catch (e) {}
      if (gate(b, {k: 'rec', list: b.dataset.list, rec: r0}, b.dataset.list === 'records' ? `Add ${r0.t || 'this record'} to your collection` : `Add ${r0.t || 'this record'} to your wantlist`)) return; }
    toggleRec(b.dataset.list, JSON.parse(b.dataset.addrec)); paintRecs(); if (window.MYPAGE) MYPAGE();
  }, true);
  badge(); paint(); paintRecs();
  return {get: () => st, save: save, paint: () => { paint(); paintRecs(); }, today: today, replace: replace, push: push, toggleRec: toggleRec};
})();


// Homepage first slide: the biggest gig near you this week. Uses the city you picked in the gig guide (llCity), else a
// rough guess from /.netlify/functions/geo (no location popup; asked once per visit). "Not in Sydney? Change" lets you fix it.
{
  const tpl = document.getElementById('hxlocal');
  if (tpl && document.querySelector('.hxlocal')) {
    const cities = window.LLCITIES || {}, btn = document.querySelector('.hxcity');
    const show = c => {
      const src = tpl.content.querySelector(`.hxlocal[data-city="${CSS.escape(c)}"]`); if (!src) return false;
      document.querySelectorAll('.hx .hxlocal').forEach(el => {
        el.innerHTML = src.innerHTML; el.href = src.getAttribute('href'); el.dataset.city = c;
        el.querySelectorAll('img.hmbg[data-src]').forEach(im => { if (im.dataset.srcset) im.srcset = im.dataset.srcset; im.src = im.dataset.src; im.removeAttribute('data-src'); });
      });
      if (btn) { btn.querySelector('b').textContent = c; btn.hidden = false; }
      return true;
    };
    const near = (lat, lon) => { let best = '', bd = 250; const r = x => x * Math.PI / 180;
      for (const [c, [la, lo]] of Object.entries(cities)) { const d = 6371 * Math.acos(Math.min(1, Math.sin(r(lat)) * Math.sin(r(la)) + Math.cos(r(lat)) * Math.cos(r(la)) * Math.cos(r(lo - lon)))); if (d < bd) { bd = d; best = c; } }
      return best; };
    let spot = null; try { spot = JSON.parse(localStorage.getItem(LLSPOT.loc) || 'null'); } catch (e) {}
    const saved = LL.city() || (spot && spot.city) || '';
    document.addEventListener('llcity', ev => { const c = (ev.detail || {}).city; if (c) show(c); });
    if (!(saved && show(saved))) {
      show(LL.guess());   // straight away: this visit's location guess, or the time zone (same city as "Gigs near you")
      let asked = null; try { asked = sessionStorage.getItem('llGeoCity'); } catch (e) {}
      if (asked === null) fetch('/.netlify/functions/geo').then(r => r.ok ? r.json() : null).then(g => {
        const c = g && g.lat != null ? near(+g.lat, +g.lon) : '';
        try { sessionStorage.setItem('llGeoCity', c); } catch (e) {}
        if (c && !LL.city()) LL.tell(c, false);   // updates the banner and Gigs near you together
      }).catch(() => {});
    }
    if (btn) btn.addEventListener('click', () => {
      const sel = document.createElement('select'); sel.className = 'hxcitysel'; sel.setAttribute('aria-label', 'Your city');
      sel.innerHTML = '<option value="">Pick your city</option>' + Object.keys(cities).map(c => `<option>${c}</option>`).join('');
      btn.replaceWith(sel); sel.focus();
      sel.addEventListener('change', () => { if (!sel.value) return; LL.setCity(sel.value); sel.replaceWith(btn); show(sel.value); });
    });
  }
}

// Homepage banner carousel: the slide nearest the middle is "on" (bright) and the next ones peek in either side.
// It loops: copies of the last two slides sit before the first and copies of the first two after the last, and
// when you land on a copy it quietly jumps to the real one. Swipe, arrows and dots. It doesn't move by itself
// (Dec 2026: people kept losing the slide they were reading), so the first slide, the gig near you, stays put.
{
  const track = document.querySelector('.hxtrack');
  if (track) {
    const real = [...track.children], n = real.length, dots = [...document.querySelectorAll('.hx .cdot')];
    if (n > 1) {
      const copy = el => { const c = el.cloneNode(true); c.classList.add('copy'); c.setAttribute('aria-hidden', 'true'); c.tabIndex = -1; return c; };
      real.slice(-2).reverse().forEach(el => track.prepend(copy(el)));
      real.slice(0, 2).forEach(el => track.append(copy(el)));
    }
    const all = [...track.children], off = n > 1 ? 2 : 0;
    let cur = off, timer = null, paused = false;
    const left = el => el.offsetLeft - (track.clientWidth - el.offsetWidth) / 2;
    const jump = k => { track.style.scrollBehavior = 'auto'; track.scrollLeft = left(all[k]); track.style.scrollBehavior = ''; };
    const nearest = () => { const mid = track.scrollLeft + track.clientWidth / 2; let best = 0, bd = Infinity;
      all.forEach((s, j) => { const d = Math.abs(s.offsetLeft + s.offsetWidth / 2 - mid); if (d < bd) { bd = d; best = j; } }); return best; };
    const mark = () => {
      cur = nearest();
      const r = ((cur - off) % n + n) % n;
      all.forEach((s, j) => { const on = j === cur || (s.classList.contains('copy') && ((j - off) % n + n) % n === r && j === cur); s.classList.toggle('on', on); if (!s.classList.contains('copy')) s.tabIndex = j === cur ? 0 : -1; });
      dots.forEach((d, j) => d.setAttribute('aria-current', j === r));
      const cb = document.querySelector('.hx .hxcity');   // the city pill belongs to the gig-near-you slide only
      if (cb) cb.style.visibility = all[cur] && all[cur].classList.contains('hxlocal') ? '' : 'hidden';
      // The slide on show and the ones either side load their picture straight away, even if the rest of the page
      // (and so the lazy banner pictures) is still loading on a slow phone connection.
      [cur - 1, cur, cur + 1].forEach(j => { const im = all[j] && all[j].querySelector('img.hmbg[data-src]');
        if (im) { if (im.dataset.srcset) im.srcset = im.dataset.srcset; im.src = im.dataset.src; im.removeAttribute('data-src'); } });
    };
    // After scrolling stops on a copy, swap to the real slide (looks identical, so you don't notice).
    const settle = () => { mark(); if (all[cur].classList.contains('copy')) { const r = ((cur - off) % n + n) % n; jump(off + r); mark(); } };
    let raf, st;
    track.addEventListener('scroll', () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(mark); clearTimeout(st); st = setTimeout(settle, 140); }, {passive: true});
    const go = k => track.scrollTo({left: left(all[k])});
    document.querySelectorAll('.hxgo').forEach(b => b.addEventListener('click', () => { go(cur + +b.dataset.hx); restart(); }));
    dots.forEach((d, j) => d.addEventListener('click', () => { go(off + j); restart(); }));
    // Tapping a dimmed side slide brings it to the middle instead of opening it.
    all.forEach((s, j) => s.addEventListener('click', ev => { if (j !== cur) { ev.preventDefault(); go(j); restart(); } }));
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const restart = () => { clearInterval(timer); };   // no auto-advance
    const box = document.querySelector('.hx');
    ['mouseenter', 'focusin', 'touchstart'].forEach(e => box.addEventListener(e, () => { paused = true; }, {passive: true}));
    ['mouseleave', 'focusout'].forEach(e => box.addEventListener(e, () => { paused = false; }));
    box.addEventListener('touchend', () => setTimeout(() => { paused = false; }, 4000), {passive: true});
    // Position the slider just before the first paint rather than while the script loads: measuring it here forced
    // the whole homepage to be laid out mid-load, which was the biggest freeze on the homepage.
    requestAnimationFrame(() => { jump(off); mark(); });
    addEventListener('resize', () => { jump(cur); });
    restart();
  }
}

// "How far is it from me?" on venue and gig pages (uses the visitor's location only when they tap, never stored).
document.addEventListener('click', ev => {
  const b = ev.target.closest('.distbtn'); if (!b) return;
  const out = b.parentElement.querySelector('.distout');
  if (!navigator.geolocation) { out.textContent = "Your browser can't share your location."; return; }
  out.textContent = 'Finding you…';
  navigator.geolocation.getCurrentPosition(p => {
    const R = 6371, rad = x => x * Math.PI / 180, la1 = rad(p.coords.latitude), la2 = rad(+b.dataset.lat);
    const dLa = la2 - la1, dLo = rad(+b.dataset.lon - p.coords.longitude);
    const km = 2 * R * Math.asin(Math.sqrt(Math.sin(dLa / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLo / 2) ** 2));
    out.innerHTML = `About <b>${km < 10 ? km.toFixed(1) : Math.round(km).toLocaleString()} km</b> away, as the crow flies.`;
  }, () => { out.textContent = "Couldn't get your location. Check your browser lets this site use it."; }, {timeout: 10000, maximumAge: 600000});
});

// ---------------------------------------------------------------- app install (phones and desktops)
// The service worker (sw.js) makes the site installable and keeps My gigs working with no signal.
(function () {
  if ('serviceWorker' in navigator && location.protocol === 'https:') {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
  }
  let prompt = null;
  const show = on => document.querySelectorAll('.installbtn').forEach(b => { b.hidden = !on; });
  window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); prompt = e; show(true); });
  window.addEventListener('appinstalled', () => { prompt = null; show(false); try { localStorage.setItem('llApp', '1'); } catch (x) {} });
  document.addEventListener('click', async e => {
    const b = e.target.closest('.installbtn');
    if (!b || !prompt) return;
    prompt.prompt();
    await prompt.userChoice.catch(() => {});
    prompt = null; show(false);
  });
  window.LLAPP = {
    installed: () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true,
    canPrompt: () => !!prompt,
    ios: () => /iphone|ipad|ipod/i.test(navigator.userAgent),
  };
})();

// Gig pages: "On your shelf". For people with a record collection on Live Louder: the records they own by
// this artist, wantlist records that are in stock at Heathen Records, and what's missing from their shelf.
document.addEventListener('DOMContentLoaded', () => {
  const acts = document.querySelector('.gp-acts'), b = acts && acts.querySelector('.save[data-gig]');
  if (!b || !window.MY) return;
  let g; try { g = JSON.parse(b.dataset.gig); } catch (e) { return; }
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const norm = s => String(s).toLowerCase().replace(/^the\s+/, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
  const root = document.body.dataset.root || '';
  // The account sync fires 'acc' several times when the page opens; each paint waits on the stock list, so only the
  // latest paint may draw, and the old box is removed at draw time (otherwise the box showed up 3 or 4 times).
  let gen = 0, stockP = null;
  function paint() {
    const my = ++gen;
    const st = MY.get(), ka = norm(g.a), by = r => String(r.a || '').split(' & ').some(x => norm(x) === ka);
    const all = Object.values(st.records || {}), mine = all.filter(by), wants = Object.values(st.wants || {}).filter(by);
    const old = document.getElementById('gpShelf'); if (old) old.remove();
    if (!all.length && !wants.length) return;   // only for people who keep their records here
    const seen = Object.values(st.gigs || {}).filter(x => x.going && x.d < MY.today && norm(x.a) === ka).length;
    stockP = stockP || fetch(root + 'data/heathen.json').then(r => r.ok ? r.json() : []).catch(() => []);
    stockP.then(hs => {
      if (my !== gen) return;
      const key = (a, t) => norm(a) + '|' + norm(String(t).replace(/\s*\([^)]*\)\s*$/, ''));
      const owned = new Set([...mine, ...wants].map(r => key(String(r.a).split(' & ')[0], r.t)));
      const shop = x => `https://heathenrecords.com.au/products/${encodeURIComponent(x[2])}?utm_source=livelouder&utm_medium=referral&utm_campaign=gig-shelf`;
      const stock = (hs || []).filter(x => norm(x[0]) === ka);
      const wantIn = wants.map(r => [r, stock.find(x => key(x[0], x[1]) === key(String(r.a).split(' & ')[0], r.t))]).filter(x => x[1]);
      const missing = stock.filter(x => !owned.has(key(x[0], x[1]))).slice(0, 2);
      if (!mine.length && !wantIn.length && !missing.length) return;
      const row = (img, html, btn) => `<div class="gsrow">${img ? `<img src="${esc(img)}" alt="">` : '<span class="gsno"><i class=ic-disc aria-hidden=true></i></span>'}<div>${html}</div>${btn || ''}</div>`;
      let h = '';
      if (mine.length) h += row(mine[0].img, `<b>You own ${mine.slice(0, 3).map(r => esc(r.t)).join(', ')}${mine.length > 3 ? ` and ${mine.length - 3} more` : ''}</b><small>${seen ? `You've seen ${esc(g.a)} live${seen > 1 ? ' ' + seen + ' times' : ''} · ` : ''}<a href="${root}my-gigs.html#records">Your collection</a></small>`);
      wantIn.slice(0, 2).forEach(([r, x]) => { h += row(x[3] || r.img, `<b>On your wantlist: ${esc(r.t)}</b><small>In stock at Heathen Records</small>`, `<a class="gsbtn" href="${esc(shop(x))}" target="_blank" rel="noopener">Get it →</a>`); });
      missing.forEach(x => { h += row(x[3], `<b>${mine.length ? 'Missing from your shelf' : 'For your shelf'}: ${esc(x[1])}</b><small>${esc(x[5] || x[1])} · in stock at Heathen Records</small>`, `<a class="gsbtn" href="${esc(shop(x))}" target="_blank" rel="noopener">Get it →</a>`); });
      document.querySelectorAll('#gpShelf').forEach(x => x.remove());
      acts.insertAdjacentHTML('afterend', `<div class="gpshelf" id="gpShelf"><h3>On your shelf</h3>${h}</div>`);
    });
  }
  paint();
  document.addEventListener('acc', () => setTimeout(paint, 300));
});
// After someone saves a gig or follows an artist, offer the Thursday email once (not if they've signed up or said no).
{
  const KEY = 'llWeeklyAsk';
  let st = ''; try { st = localStorage.getItem(KEY) || ''; } catch (e) {}
  const show = () => {
    if (st || document.querySelector('.lltoast')) return;
    st = 'shown'; try { localStorage.setItem(KEY, 'shown'); } catch (e) {}
    const city = (window.LL && (LL.city() || LL.guess())) || '';
    const t = document.createElement('div'); t.className = 'lltoast'; t.setAttribute('role', 'dialog'); t.setAttribute('aria-label', 'Get gigs by email');
    t.innerHTML = '<button class="llx" type="button" aria-label="No thanks">×</button><b>Want gigs like this every Thursday?</b>'
      + '<p>' + (city ? 'What’s on in ' + city.replace(/[<>&"]/g, '') + ' this week' : 'What’s on near you') + ', new tours and on-sales. Free, easy to unsubscribe.</p>'
      + '<form><input type="email" required placeholder="Your email" aria-label="Email address"><button>Sign me up</button></form>';
    document.body.appendChild(t);
    t.querySelector('.llx').onclick = () => { try { localStorage.setItem(KEY, 'no'); } catch (e) {} t.remove(); };
    t.querySelector('form').onsubmit = async ev => {
      ev.preventDefault();
      const body = new URLSearchParams({ 'form-name': 'newsletter', email: t.querySelector('input').value, city });
      try { await fetch('/', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body }); } catch (e) {}
      try { localStorage.setItem(KEY, 'yes'); } catch (e) {}
      t.innerHTML = '<b>You’re in.</b><p>Your first email arrives on Thursday.</p>'; setTimeout(() => t.remove(), 4000);
    };
  };
  document.addEventListener('click', ev => {
    const b = ev.target.closest('button.save, #follow, .saveartist');
    if (b) setTimeout(() => { if (b.getAttribute('aria-pressed') === 'true') show(); }, 300);
  });
  document.addEventListener('submit', ev => { if (ev.target.matches('form[name="newsletter"]')) { try { localStorage.setItem(KEY, 'yes'); } catch (e) {} } }, true);
}
// Homepage for people who said "vinyl" in the welcome (llMode): put "Out on vinyl" straight after Gigs near you.
{
  let mode = ''; try { mode = localStorage.getItem('llMode') || ''; } catch (e) {}
  const near = document.getElementById('near');
  if (mode === 'vinyl' && near) {
    const row = [...document.querySelectorAll('section.hrow')].find(x => /^\s*Out on vinyl/.test((x.querySelector('h2') || {}).textContent || ''));
    if (row) near.after(row);
  }
}

// Phone gig guide: city, genre and the toggles live in a sheet behind one "Filters" button, so gigs start near the top
// of the screen. On wider screens the sheet is just part of the bar (CSS display:contents), and none of this shows.
(() => {
  const box = document.getElementById('gfx'), open = document.getElementById('gfOpen');
  if (!box || !open) return;
  const n = document.getElementById('gfN'), done = document.getElementById('gfDone'), cnt = document.getElementById('count');
  const set = on => { box.classList.toggle('open', on); open.setAttribute('aria-expanded', on); document.documentElement.classList.toggle('sheeton', on); };
  const paint = () => {
    const c = document.getElementById('city'), g = document.getElementById('genre');
    const k = (g && g.value ? 1 : 0) + box.querySelectorAll('[aria-pressed=true]').length;
    n.textContent = k; n.hidden = !k;
    const m = cnt && cnt.textContent.match(/^[\d,]+/);
    if (done) done.textContent = m ? `Show ${m[0]} ${m[0] === '1' ? 'gig' : 'gigs'}` : 'Show gigs';
  };
  open.addEventListener('click', () => { paint(); set(true); });
  box.addEventListener('click', ev => { if (ev.target === box || ev.target.closest('#gfClose,#gfDone')) set(false); setTimeout(paint, 60); });
  box.addEventListener('change', () => setTimeout(paint, 60));
  if (cnt) new MutationObserver(paint).observe(cnt, {childList: true, characterData: true, subtree: true});
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && box.classList.contains('open')) set(false); });
  paint();
})();

// Artist page, arriving from Tours ("Dates & tickets", #dates): if you've picked a city (?c=Sydney from Tours, or your saved
// city), that city's next show is pinned above the full run, which stays in date order underneath.
(() => {
  const box = document.querySelector('.ycity');
  if (!box) return;
  let c = '';
  try { c = new URLSearchParams(location.search).get('c') || localStorage.getItem(LLSPOT.city) || ''; } catch (e) {}
  if (!c) return;
  const list = box.nextElementSibling;
  if (!list) return;
  const rows = [...list.querySelectorAll('li.gig')].filter(li => (li.dataset.city || '').toLowerCase() === c.toLowerCase());
  const all = list.querySelectorAll('li.gig');
  if (!rows.length || all.length < 2 || all[0] === rows[0]) return;   // nothing to pin, or it's already first
  const ul = document.createElement('ul'); ul.className = 'gigs';
  ul.appendChild(rows[0].cloneNode(true));
  box.innerHTML = `<p class="ycl"><i class=ic-pin aria-hidden=true></i> Next in ${c.replace(/[<>&"]/g, '')}` +
    (rows.length > 1 ? ` <span>· ${rows.length - 1} more ${rows.length === 2 ? 'show' : 'shows'} there below</span>` : '') + '</p>';
  box.appendChild(ul);
  box.hidden = false;
})();

// Share buttons: the phone's own share sheet (Messages, WhatsApp, Instagram...) where there is one, else copy the link.
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-share]'); if (!b) return;
  ev.preventDefault();
  const m = n => (document.querySelector(`meta[property="${n}"]`) || {}).content || '';
  const url = (document.querySelector('link[rel=canonical]') || {}).href || location.href.split('#')[0];
  const title = m('og:title') || document.title;
  if (navigator.share) { try { await navigator.share({title, url}); } catch (e) {} return; }
  let ok = false; try { await navigator.clipboard.writeText(url); ok = true; } catch (e) {}
  const t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status');
  t.textContent = ok ? 'Link copied. Paste it anywhere to share.' : url;
  document.body.appendChild(t); setTimeout(() => t.classList.add('on'), 20);
  setTimeout(() => { t.classList.remove('on'); setTimeout(() => t.remove(), 400); }, 3500);
});

// Gig pages on phones: a slim "Get tickets" bar above the menu once the main button has scrolled out of view.
(function () {
  const btn = document.querySelector('.gp-acts > a.btn.big'), sv = document.querySelector('.gp-acts .gp-save[data-gig]');
  if (!btn || !('IntersectionObserver' in window)) return;
  let g = {}; try { g = JSON.parse(sv ? sv.dataset.gig : '{}'); } catch (e) {}
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  let when = '';
  if (g.d) { const [y, m, d] = g.d.split('-').map(Number); when = (window.llDay && llDay(g.d, g.tm)) || (x => `${x.toLocaleDateString('en-AU', {weekday: 'short'})} ${d} ${x.toLocaleDateString('en-AU', {month: 'short'})}`)(new Date(y, m - 1, d)); if (g.tm) when += ' ' + niceTime(g.tm); }
  const name = (document.querySelector('.gp-in h1') || {}).textContent || g.a || '';
  const bar = document.createElement('div'); bar.className = 'gpbar'; bar.setAttribute('aria-hidden', 'true');
  bar.innerHTML = `<div><b>${esc(name)}</b><span>${esc([when, g.v].filter(Boolean).join(' · '))}</span></div>`;
  const b2 = btn.cloneNode(true); b2.classList.remove('big'); b2.tabIndex = -1;
  if (/^https?:/.test(b2.getAttribute('href') || '')) { b2.target = '_blank'; b2.rel = 'noopener'; }
  bar.appendChild(b2); document.body.appendChild(bar);
  new IntersectionObserver(([en]) => {
    const past = !en.isIntersecting && en.boundingClientRect.top < 0;
    bar.classList.toggle('on', past); document.body.classList.toggle('gpbaron', past);
  }).observe(btn);
})();

// Two countries, one site (Dec 2026): the AU | NZ switch in the header, and one line under it for someone who looks to be in
// the other country. Never moves anyone by itself. The dates blocks on artist and gig pages are made in src/crosslink.py.
{
  const NZL = !!cc || nzHost, other = NZL ? 'https://livelouder.com.au' : 'https://livelouder.co.nz', otherName = NZL ? 'Australia' : 'New Zealand';
  // The same page on the other site: this artist's dates there, else the same section, else its home page.
  const twin = () => {
    const x = document.querySelector('[data-xc]'); if (x) return x.dataset.xc;
    const p = location.pathname.replace(/^\/nz(?=\/)/, '').replace(/index\.html$/, '').replace(/\.html$/, ''), top = p.split('/')[1] || '';
    if (NZL && top === 'news' && /co\.nz/.test((document.querySelector('link[rel=canonical]') || {}).href || '')) return '/news/';   // a story only this site has
    if (/^(news|stories|u|about|contact|for-venues|how-we-work|messages|most-wanted|my-gigs|out-soon|photo-credits|picks|privacy|search|submit-a-gig|terms|this-weekend|tours)$/.test(top)) return p + location.search + location.hash;
    if (top === 'gigs' || top === 'gig') return '/gigs/' + (/regional$/.test(p) ? 'regional' : '');
    return top === 'artists' || top === 'venues' || top === 'festivals' ? `/${top}/` : '/';
  };
  const bar = document.querySelector('.top .wrap'), before = bar && bar.querySelector('.mylink');
  if (before) {
    const s = document.createElement('div'); s.className = 'ccsw'; s.setAttribute('role', 'group'); s.setAttribute('aria-label', 'Country');
    const on = (t, n) => `<span class="on" aria-current="true"><abbr title="${n}">${t}</abbr></span>`, off = (t, n) => `<a href="${other}${twin().replace(/"/g, '%22')}" aria-label="Switch to Live Louder ${n}" title="Live Louder ${n}">${t}</a>`;
    s.innerHTML = NZL ? off('AU', 'Australia') + on('NZ', 'New Zealand') : on('AU', 'Australia') + off('NZ', 'New Zealand');
    before.before(s);
    const a = s.querySelector('a'), fresh = () => { a.href = other + twin(); };   // searches change the address without a new page
    a.addEventListener('pointerdown', fresh); a.addEventListener('focus', fresh);
  }
  // Links between the two sites open in the same tab, like any other Live Louder link.
  document.addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('a[target=_blank]');
    if (a && /(^|\.)livelouder\.(com\.au|co\.nz)$/.test(a.hostname)) a.removeAttribute('target');
  }, true);
  // Which country they're in, from the device's time zone (nothing is looked up or sent). Closing it, or choosing a site, is remembered.
  let zone = '', seen = '1';
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) {}
  const KEY = 'llCountryAsked', keep = () => { try { localStorage.setItem(KEY, '1'); } catch (e) {} };
  try { seen = localStorage.getItem(KEY) || ''; } catch (e) {}
  if (/^https:\/\/(www\.)?livelouder\.(com\.au|co\.nz)(\/|$)/.test(document.referrer) && new URL(document.referrer).hostname !== location.hostname) { keep(); seen = '1'; }
  const there = NZL ? /^Australia\//.test(zone) : /^(Pacific\/(Auckland|Chatham)|Antarctica\/McMurdo|NZ)/.test(zone);
  const head = document.querySelector('header.top');
  if (there && !seen && head) {
    const b = document.createElement('div'); b.className = 'ccask'; b.setAttribute('role', 'region'); b.setAttribute('aria-label', 'Choose your country');
    b.innerHTML = `<p>Looks like you're in ${otherName}. <a href="${other}${twin().replace(/"/g, '%22')}">See ${otherName} gigs →</a></p><button type="button" aria-label="Stay on this site">✕</button>`;
    head.after(b);
    b.addEventListener('click', ev => { if (ev.target.closest('a,button')) keep(); if (ev.target.closest('button')) b.remove(); });
  }
}
