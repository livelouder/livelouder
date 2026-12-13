// Welcome for new accounts: six quick, skippable steps that set the account up and get people using the site.
//   1 Where you are and how far you'd go   2 Gigs, vinyl or both   3 Genres   4 Artists to follow
//   5 Gigs you've already got tickets to   6 Alerts (the weekly email for your city, Live Louder on your phone)
// Opened by account.js the first time a new account signs in (and from "Finish setting up" on My gigs, ?welcome=1).
// Everything is skippable; the X closes it for good. What people choose is kept on the device (llLoc, llKm, llMode,
// llTaste via LLRANK) and in their account (Supabase user details), and follows go to their account as usual.
(function () {
  const root = document.body.dataset.root || '';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const norm = s => String(s).toLowerCase().replace(/^the\s+/, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
  const ls = {get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }};
  const pic = u => !u ? '' : u.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${u.slice(3)}/250x250-000000-80-0-0.jpg` : u;
  const hue = n => { let h = 0; for (const ch of String(n)) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
  const initials = n => (String(n).match(/[A-Za-z0-9]+/g) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase();
  const rad = x => x * Math.PI / 180;
  const dist = (a, b, c, d) => { const h = Math.sin(rad(c - a) / 2) ** 2 + Math.cos(rad(a)) * Math.cos(rad(c)) * Math.sin(rad(d - b) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
  const STEPS = ['where', 'mode', 'genres', 'artists', 'tickets', 'alerts'];
  const KMS = [[2, 'Walking distance'], ['sub', 'Just my suburb'], [5, '5 km'], [10, '10 km'], [25, '25 km'], [50, '50 km']];

  let setup = null, arts = null, fol = null, gigs = null, d = null, i = 0, busy = '', msg = '', q = '', tq = '', lfm = '';
  const W = (() => { try { return JSON.parse(ls.get('llWelcome') || '{}'); } catch (e) { return {}; } })();
  W.done = W.done || [];
  const saveW = () => ls.set('llWelcome', JSON.stringify(W));
  const loc = () => { try { return JSON.parse(ls.get('llLoc') || 'null'); } catch (e) { return null; } };
  const meta = o => { if (window.ACC && ACC.meta) ACC.meta(o); };
  const get = p => fetch(root + p).then(r => r.ok ? r.json() : null).catch(() => null);

  function nearestCity(l) {
    let best = null, bd = 1e9;
    (setup.cities || []).forEach(c => { if (c.lat == null) return; const x = dist(l.lat, l.lon, c.lat, c.lon); if (x < bd) { bd = x; best = c.name; } });
    return {city: best, far: bd};
  }
  async function setLoc(l) {
    const n = nearestCity(l); l.city = n.city;
    ls.set('llLoc', JSON.stringify(l));
    if (n.city && window.LL && LL.setCity) LL.setCity(n.city);
    // Starting distance: 5 km in a city, 25 km out of town (they can change it below or any time on the homepage).
    if (!W.kmSet) ls.set('llKm', String(n.far < 25 ? 5 : 25));
    meta({place: l.label, city: n.city});
    msg = ''; draw();
  }

  // ------------------------------------------------------------ steps
  function stepWhere() {
    const l = loc(), km = ls.get('llKm') || '5';
    return `<h2>Where do you go to gigs?</h2><p class="wsub">So we can show you what's on near you.</p>
      ${l ? `<p class="wloc">📍 <b>${esc(l.label)}</b>${l.city ? ` <span>(${esc(l.city)} edition)</span>` : ''} <button type="button" class="linkish" data-w="reloc">Change</button></p>` : `
      <button type="button" class="btn" data-w="gps">📍 Use my location</button>
      <form class="wform" data-wf="town"><input name="q" placeholder="Or type your suburb, town or postcode" aria-label="Suburb, town or postcode" autocomplete="off"><button class="btn ghost">Set</button></form>`}
      ${msg ? `<p class="note">${msg}</p>` : ''}
      <h3>How far would you go?</h3>
      <div class="wchips" role="group" aria-label="Distance">${KMS.map(([v, t]) => `<button type="button" class="wchip" data-km="${v}" aria-pressed="${String(v) === km}">${t}</button>`).join('')}</div>
      <p class="note">Your location stays on this device. We only use it to sort gigs by distance.</p>`;
  }
  function stepMode() {
    const m = ls.get('llMode') || '';
    const o = (v, ic, t, s) => `<button type="button" class="wbig" data-mode="${v}" aria-pressed="${m === v}"><span aria-hidden="true">${ic}</span><b>${t}</b><small>${s}</small></button>`;
    return `<h2>What are you here for?</h2><p class="wsub">We'll put that first. You can change it any time.</p>
      <div class="wbigs">${o('gigs', '🎤', 'Gigs', 'What\'s on, tours, tickets')}${o('vinyl', '💿', 'Vinyl', 'New releases, your collection')}${o('both', '🎸', 'Both', 'The lot')}</div>`;
  }
  function stepGenres() {
    const on = new Set(W.genres || []);
    return `<h2>What do you listen to?</h2><p class="wsub">Pick as many as you like. We'll show you more of it.</p>
      <div class="wchips big">${(setup.genres || []).map(([n, s]) => `<button type="button" class="wchip" data-genre="${esc(s)}" aria-pressed="${on.has(s)}">${esc(n)}</button>`).join('')}</div>`;
  }
  function artistTile(sl, name, ph) {
    const on = !!MY.get().artists[sl], u = pic(ph);
    return `<button type="button" class="wart" data-follow="${esc(sl)}" data-name="${esc(name)}" aria-pressed="${on}">
      ${u ? `<span class="wph" style="background-image:url(&quot;${esc(u)}&quot;)"></span>` : `<span class="wph poster" style="--h:${hue(name)}"><b>${esc(initials(name))}</b></span>`}
      <span class="wan">${esc(name)}</span><span class="wfol">${on ? '✓ Following' : '+ Follow'}</span></button>`;
  }
  function suggestions() {
    const gnames = new Set((setup.genres || []).filter(([, s]) => (W.genres || []).includes(s)).map(([n]) => n));
    const city = (loc() || {}).city || (window.LL && LL.city && LL.city()) || '';
    const list = Object.entries(arts || {}).filter(([, a]) => a[3]).map(([sl, a]) => {
      let sc = Math.log(1 + (a[5] || 0)) + (a[1] ? 2 : 0) + (a[4] === city ? 2 : 0);
      if (gnames.size) sc += gnames.has(a[2]) ? 6 : -4;
      return [sl, a, sc];
    }).sort((x, y) => y[2] - x[2]);
    return list.slice(0, 18);
  }
  function stepArtists() {
    let tiles;
    if (q.length >= 2) {
      const k = norm(q), seen = new Set(), res = [];
      Object.entries(arts || {}).forEach(([sl, a]) => { if (norm(a[0]).includes(k) && res.length < 24) { res.push([sl, a[0], a[1], a[3] ? 1 : 0]); seen.add(sl); } });
      (fol || []).forEach(r => { if (!seen.has(r[1]) && norm(r[0]).includes(k) && res.length < 24) res.push([r[1], r[0], '', 0]); });
      res.sort((x, y) => (norm(x[1]).startsWith(k) ? 0 : 1) - (norm(y[1]).startsWith(k) ? 0 : 1) || y[3] - x[3]);
      tiles = res.length ? res.map(r => artistTile(r[0], r[1], r[2])).join('') : `<p class="note">No one called "${esc(q)}" yet. Try another spelling.</p>`;
    } else tiles = suggestions().map(([sl, a]) => artistTile(sl, a[0], a[1])).join('');
    const n = Object.keys(MY.get().artists).length;
    return `<h2>Follow a few artists</h2><p class="wsub">We'll put their gigs first and email you when they announce a tour or tickets go on sale.</p>
      <input class="wsearch" data-wq="art" value="${esc(q)}" placeholder="Search for an artist" aria-label="Search for an artist" autocomplete="off">
      <div class="warts">${arts ? tiles : '<p class="note">Loading artists…</p>'}</div>
      ${n ? `<p class="wcount">You're following <b>${n}</b> ${n === 1 ? 'artist' : 'artists'}.</p>` : ''}
      <details class="wmore"><summary>Use Last.fm? Follow your top artists in one go</summary>
        <form class="wform" data-wf="lastfm"><input name="u" placeholder="Your Last.fm username" aria-label="Last.fm username" autocomplete="off" autocapitalize="off" spellcheck="false"><button class="btn ghost">${busy === 'lfm' ? 'Looking…' : 'Follow my top artists'}</button></form>
        ${lfm ? `<p class="note">${lfm}</p>` : '<p class="note">Works with Spotify and Apple Music too, if you scrobble to Last.fm.</p>'}</details>`;
  }
  function stepTickets() {
    const st = MY.get(), today = MY.today, mine = Object.values(st.gigs).filter(g => g.going && g.d >= today);
    let rows = '';
    if (tq.length >= 2 && gigs) {
      const k = norm(tq), l = loc();
      const res = gigs.filter(s => s[0] >= today && (norm(s[2]).includes(k) || norm(s[4]).includes(k))).slice(0, 400);
      if (l) res.sort((a, b) => ((a[15] != null ? dist(l.lat, l.lon, a[15], a[16]) : 9e3) > 300) - ((b[15] != null ? dist(l.lat, l.lon, b[15], b[16]) : 9e3) > 300) || a[0].localeCompare(b[0]));
      rows = res.slice(0, 8).map(s => {
        const on = !!(st.gigs[s[13]] && st.gigs[s[13]].going);
        const [y, m, dd] = s[0].split('-').map(Number), day = new Date(y, m - 1, dd).toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'});
        return `<div class="wgig"><div><b>${esc(s[2])}</b><span>${esc(day)} · ${esc(s[4])}, ${esc(s[6])}</span></div><button type="button" class="wchip" data-going="${esc(s[13])}" aria-pressed="${on}">${on ? '✓ Going' : "I'm going"}</button></div>`;
      }).join('') || `<p class="note">No upcoming gigs match "${esc(tq)}".</p>`;
    }
    return `<h2>Got tickets to anything?</h2><p class="wsub">Add the gigs you're going to. We'll remind you the day before and keep them in your gig history.</p>
      <input class="wsearch" data-wq="gig" value="${esc(tq)}" placeholder="Search by artist or venue" aria-label="Search gigs by artist or venue" autocomplete="off">
      <div class="wgigs">${gigs ? rows : (tq ? '<p class="note">Loading gigs…</p>' : '')}</div>
      ${mine.length ? `<p class="wcount">Going to <b>${mine.length}</b> ${mine.length === 1 ? 'gig' : 'gigs'}.</p>` : ''}`;
  }
  function stepAlerts() {
    const city = (loc() || {}).city || (window.LL && LL.city && LL.city()) || '';
    const n = Object.keys(MY.get().artists).length, email = window.ACC && ACC.user() && ACC.user().email;
    const app = !window.LLAPP || LLAPP.installed() ? '' : `<div class="walert"><span aria-hidden="true">📲</span><div><b>Put Live Louder on your phone</b>
      <p>It opens like an app, with your gigs ready to go even with no signal at the venue.</p>
      ${LLAPP.canPrompt() ? '<button type="button" class="btn ghost installbtn">Install Live Louder</button>' : LLAPP.ios() ? '<p class="note">On iPhone: tap <b>Share</b> in Safari, then <b>Add to Home Screen</b>.</p>' : '<p class="note">In Chrome on Android: ⋮ menu, then <b>Add to Home screen</b>.</p>'}</div></div>`;
    return `<h2>Stay in the loop</h2><p class="wsub">Here's what we'll send to ${email ? `<b>${esc(email)}</b>` : 'your email'}. Nothing else.</p>
      <div class="walert"><span aria-hidden="true">🔔</span><div><b>Your artists</b><p>${n ? `When any of the ${n} artists you follow announce` : 'When artists you follow announce'} Australian dates, plus presale and on-sale times.</p></div></div>
      <div class="walert"><span aria-hidden="true">🎟️</span><div><b>Gig reminders</b><p>The day before each gig you're going to, with set times when we have them.</p></div></div>
      <label class="walert wcheck"><input type="checkbox" data-weekly ${W.weekly === false ? '' : 'checked'}><div><b>Live Louder Weekly${city ? `: the ${esc(city)} edition` : ''}</b><p>Every Thursday: what's on this week, new tours and on-sales. Unsubscribe any time.</p></div></label>
      ${app}`;
  }
  const BODY = {where: stepWhere, mode: stepMode, genres: stepGenres, artists: stepArtists, tickets: stepTickets, alerts: stepAlerts};

  // ------------------------------------------------------------ dialog
  function draw(keepFocus) {
    const s = STEPS[i], last = i === STEPS.length - 1;
    const act = document.activeElement, wq = act && act.dataset && act.dataset.wq, pos = wq ? act.selectionStart : 0;
    d.innerHTML = `<button type="button" class="wx" data-w="close" aria-label="Close">×</button>
      <div class="wdots" aria-hidden="true">${STEPS.map((_, k) => `<span class="${k <= i ? 'on' : ''}"></span>`).join('')}</div>
      <p class="wstep">Step ${i + 1} of ${STEPS.length}</p>
      <div class="wbody">${BODY[s]()}</div>
      <div class="wfoot">${i ? '<button type="button" class="linkish" data-w="back">← Back</button>' : '<span></span>'}
        <span><button type="button" class="linkish" data-w="skip">${last ? '' : 'Skip'}</button>
        <button type="button" class="btn" data-w="next">${last ? 'Done' : 'Next'}</button></span></div>`;
    if (keepFocus && wq) { const el = d.querySelector(`[data-wq="${wq}"]`); if (el) { el.focus(); try { el.setSelectionRange(pos, pos); } catch (e) {} } }
  }
  function finishStep(skipped) {
    const s = STEPS[i];
    if (!skipped && !W.done.includes(s)) W.done.push(s);
    if (s === 'alerts' && !skipped) weekly();
    saveW();
  }
  function weekly() {
    const box = d.querySelector('[data-weekly]'), u = window.ACC && ACC.user();
    W.weekly = !!(box && box.checked);
    if (!W.weekly || !u || !u.email || W.weeklySent) return;
    const city = (loc() || {}).city || (window.LL && LL.city && LL.city()) || '';
    const body = new URLSearchParams({'form-name': 'newsletter', email: u.email, city, interest: ls.get('llMode') || ''});
    fetch('/', {method: 'POST', headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body}).catch(() => {});
    W.weeklySent = 1;
  }
  function close(forGood) {
    saveW();
    if (forGood) { ls.set('llWelcomed', '1'); meta({welcomed: true, welcome_done: W.done}); }
    d.close(); d.remove();
    if (window.MYPAGE) MYPAGE();
    if (W.done.length) {
      const t = document.createElement('div'); t.className = 'toast';
      t.innerHTML = `You're set. <a href="${root}my-gigs.html">Your gigs and artists →</a>`;
      document.body.appendChild(t); setTimeout(() => t.classList.add('on'), 20); setTimeout(() => { t.classList.remove('on'); setTimeout(() => t.remove(), 400); }, 5000);
    }
  }
  function go(n) { i = Math.max(0, Math.min(STEPS.length - 1, n)); msg = ''; draw(); d.scrollTop = 0; if (STEPS[i] === 'tickets' && !gigs) get('gigs.json').then(g => { gigs = g || []; if (STEPS[i] === 'tickets') draw(); }); }

  function follow(sl, name) {
    const st = MY.get(), had = !!st.artists[sl];
    if (had) delete st.artists[sl]; else st.artists[sl] = name;
    MY.save(); MY.paint(); MY.push('artist', had ? 'remove' : 'add', {slug: sl, name});
    if (!had && window.LLRANK) LLRANK.bump('a', sl, 4);
  }
  function going(id) {
    const s = (gigs || []).find(x => x[13] === id); if (!s) return;
    const st = MY.get(), cur = st.gigs[id];
    if (cur && cur.going) { cur.going = false; MY.save(); MY.push('gig', 'going', cur); }
    else {
      const x = cur || {id, d: s[0], tm: s[1] || '', a: s[2], s: s[3], v: s[4], c: s[6], u: s[7], vs: s[11], p: s[14] || ''};
      x.going = true; st.gigs[id] = x; MY.save(); MY.push('gig', cur ? 'going' : 'add', x);
    }
    MY.paint();
  }
  async function lastfm(u) {
    busy = 'lfm'; lfm = ''; draw();
    let j = {};
    try { j = await (await fetch('/.netlify/functions/lastfm?u=' + encodeURIComponent(u))).json(); } catch (e) { j = {error: "Couldn't reach Last.fm. Try again."}; }
    busy = '';
    if (j.error) { lfm = esc(j.error); draw(); return; }
    const byName = {}; Object.entries(arts || {}).forEach(([sl, a]) => { byName[norm(a[0])] = sl; }); (fol || []).forEach(r => { byName[norm(r[0])] = byName[norm(r[0])] || r[1]; });
    const st = MY.get(), add = [];
    (j.artists || []).slice(0, 150).forEach(a => { const sl = byName[norm(a.name)]; if (sl && !st.artists[sl]) { st.artists[sl] = a.name; add.push({slug: sl, name: a.name}); } });
    MY.save(); MY.paint(); if (add.length) MY.push('artists', 'add', add);
    lfm = `Following <b>${add.length}</b> of your top artists.`; draw();
  }

  function onClick(e) {
    const b = e.target.closest('button'); if (!b || !d.contains(b)) return;
    const w = b.dataset.w;
    if (w === 'close') { close(true); return; }
    if (w === 'next') { finishStep(false); if (i === STEPS.length - 1) close(true); else go(i + 1); return; }
    if (w === 'skip') { finishStep(true); go(i + 1); return; }
    if (w === 'back') { go(i - 1); return; }
    if (w === 'reloc') { ls.set('llLoc', 'null'); try { localStorage.removeItem('llLoc'); } catch (x) {} draw(); return; }
    if (w === 'gps') {
      if (!navigator.geolocation) { msg = "Your browser can't share your location. Type your suburb instead."; draw(); return; }
      msg = 'Finding you…'; draw();
      navigator.geolocation.getCurrentPosition(async p => {
        const l = {lat: +p.coords.latitude.toFixed(3), lon: +p.coords.longitude.toFixed(3), label: 'you'};
        try { const r = await (await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&zoom=14&lat=${l.lat}&lon=${l.lon}`)).json(); const a = r.address || {}; l.label = a.suburb || a.town || a.village || a.city || a.hamlet || 'you'; } catch (x) {}
        setLoc(l);
      }, () => { msg = "We couldn't get your location. Type your suburb or postcode instead."; draw(); }, {timeout: 10000, maximumAge: 600000});
      return;
    }
    if (b.dataset.km) { ls.set('llKm', b.dataset.km); W.kmSet = 1; saveW(); meta({km: b.dataset.km}); draw(); return; }
    if (b.dataset.mode) { ls.set('llMode', b.dataset.mode); meta({mode: b.dataset.mode}); draw(); return; }
    if (b.dataset.genre) {
      const g = b.dataset.genre, set = new Set(W.genres || []);
      if (set.has(g)) set.delete(g); else { set.add(g); if (window.LLRANK) LLRANK.bump('g', g, 6); }
      W.genres = [...set]; saveW(); meta({genres: W.genres}); draw(); return;
    }
    if (b.dataset.follow) { follow(b.dataset.follow, b.dataset.name); draw(); return; }
    if (b.dataset.going) { going(b.dataset.going); draw(); return; }
  }
  async function onSubmit(e) {
    const f = e.target.closest('form[data-wf]'); if (!f) return;
    e.preventDefault();
    if (f.dataset.wf === 'lastfm') { const u = f.u.value.trim(); if (u) lastfm(u); return; }
    const qq = f.q.value.trim(); if (!qq) { msg = 'Type a suburb, town or postcode.'; draw(); return; }
    msg = 'Looking that up…'; draw();
    try {
      const r = await (await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=au&addressdetails=1&q=${encodeURIComponent(qq)}`)).json();
      if (!r.length) { msg = `We couldn't find "${esc(qq)}". Try a suburb name or a 4-digit postcode.`; draw(); return; }
      const a = r[0].address || {};
      setLoc({lat: +(+r[0].lat).toFixed(3), lon: +(+r[0].lon).toFixed(3), label: a.suburb || a.town || a.village || a.city || qq});
    } catch (x) { msg = "Couldn't look that up right now. Try again in a moment."; draw(); }
  }
  let tmr = 0;
  function onInput(e) {
    const el = e.target; if (!el.dataset || !el.dataset.wq) return;
    clearTimeout(tmr);
    tmr = setTimeout(() => { if (el.dataset.wq === 'art') q = el.value.trim(); else tq = el.value.trim(); draw(true); }, 180);
  }

  async function open(start) {
    if (document.getElementById('welcome')) return;
    if (!window.MY) return;
    d = document.createElement('dialog'); d.id = 'welcome'; d.className = 'welcome'; d.setAttribute('aria-label', 'Set up your account');
    document.body.appendChild(d);
    d.addEventListener('click', onClick); d.addEventListener('submit', onSubmit); d.addEventListener('input', onInput);
    d.addEventListener('cancel', ev => { ev.preventDefault(); close(true); });
    i = Math.max(0, STEPS.indexOf(start)); if (i < 0) i = 0;
    setup = setup || await get('data/setup.json') || {cities: [], genres: []};
    draw(); d.showModal();
    if (!arts) Promise.all([get('data/artists.json'), get('data/followable.json')]).then(([a, f]) => { arts = a || {}; fol = f || []; if (STEPS[i] === 'artists') draw(); });
  }
  // The steps still to do, for "Finish setting up" on My gigs.
  const left = () => STEPS.filter(s => !W.done.includes(s));
  window.WELCOME = {open, left, steps: STEPS};
  if (window.WELCOME_OPEN) open(window.WELCOME_OPEN);
})();
