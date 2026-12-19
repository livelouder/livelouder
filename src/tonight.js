// Tonight near me (Dec 2026): the gig guide set to tonight, around where you are, closest first.
// Opened by the "Tonight" button in the phone bar, /tonight, the "Tonight near me" tile in the guide's date strip,
// and the homepage's Gigs near you. Lives inside the gig guide page (gigs/index.html?tonight=1), not a page of its own.
// Shows when each gig starts (or that it's on now), how far it is on foot, tickets and directions, and a map.
// Your spot is the same one the homepage uses (localStorage "llLoc"), kept on this device only.
document.addEventListener('DOMContentLoaded', () => {
  const guide = document.getElementById('guide'), box = document.getElementById('tn');
  if (!guide || !box) return;
  const params = new URLSearchParams(location.search);
  if (params.get('tonight') !== '1') return;
  const root = document.body.dataset.root || '/';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const p2 = n => String(n).padStart(2, '0'), iso = x => `${x.getFullYear()}-${p2(x.getMonth() + 1)}-${p2(x.getDate())}`;
  const rad = x => x * Math.PI / 180;
  const kmBetween = (a, b, c, d) => { const h = Math.sin(rad(c - a) / 2) ** 2 + Math.cos(rad(a)) * Math.cos(rad(c)) * Math.sin(rad(d - b) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
  const nice = t => window.LLTIME ? LLTIME(t) : t;

  // The page becomes the Tonight view: heading, no search/filter bar, the guide's own list hidden.
  document.documentElement.classList.add('tnon');
  document.title = 'Tonight near you | Live Louder';
  const pt = document.querySelector('.page-title .wrap');
  if (pt) pt.innerHTML = `<h1>Tonight near you</h1><p>What's on around you tonight, when it starts and how to get there. <a href="${root}gigs/">Every gig →</a></p>`;
  document.querySelectorAll('.tabbar a').forEach(a => {
    if (a.classList.contains('tbtn')) a.setAttribute('aria-current', 'page'); else if (a.getAttribute('aria-current')) a.removeAttribute('aria-current');
  });

  const KMS = [['2', 'Walking distance'], ['5', 'Within 5 km'], ['10', 'Within 10 km'], ['25', 'Within 25 km'], ['50', 'Within 50 km']];
  box.innerHTML = `<div class="tnbar">
<button class="locbtn" id="tnLoc" type="button" aria-expanded="false" aria-controls="tnBox"><i class=ic-pin aria-hidden=true></i> <span id="tnWhere">Set your spot</span> <small>Change</small></button>
<select id="tnKm" aria-label="How far you'll go">${KMS.map(([v, t]) => `<option value="${v}" data-t="${t}">${t}</option>`).join('')}</select>
<div class="tnview" role="group" aria-label="Show as"><button type="button" data-v="list" aria-pressed="true"><i class=ic-list aria-hidden=true></i> List</button><button type="button" data-v="map" aria-pressed="false"><i class=ic-map aria-hidden=true></i> Map</button></div></div>
<div class="locbox" id="tnBox" hidden><button class="btn" id="tnGps" type="button"><i class=ic-pin aria-hidden=true></i> Use my location</button>
<form id="tnForm" class="locform"><input name="q" placeholder="Or type a suburb or postcode, e.g. Newtown" aria-label="Suburb or postcode" autocomplete="address-level2"><button class="btn ghost">Set</button></form>
<p class="note" id="tnMsg">Your location stays on this device. We only use it to find gigs near you.</p></div>
<p class="note tnsum" id="tnSum" aria-live="polite"></p>
<ul class="gigs tnlist sklist" id="tnList" aria-busy="true">${'<li><span class="sk"></span><span class="sk"></span><div><span class="sk" style="height:14px;width:55%"></span><span class="sk" style="height:12px;width:35%"></span></div><span class="sk" style="height:36px"></span></li>'.repeat(4)}</ul>
<div class="tnnext" id="tnNext" hidden></div>
<div class="tnmap" id="tnMap" hidden role="region" aria-label="Map of tonight's gigs near you"></div>
<div class="tnapp" id="tnApp" hidden></div>
<p class="note addgig">Know a gig on tonight that we're missing? <a href="${root}submit-a-gig.html">Add it to the guide →</a></p>`;
  box.hidden = false;
  const $ = id => document.getElementById(id);
  const nextEl = $('tnNext'), where = $('tnWhere'), km = $('tnKm'), sum = $('tnSum'), list = $('tnList'), mapEl = $('tnMap'), msg = $('tnMsg'), lbox = $('tnBox'), lbtn = $('tnLoc');

  let loc = null, all = null, pics = {a: {}, v: {}}, view = 'list', kmMine = false, map = null, layer = null;
  try { loc = JSON.parse(localStorage.getItem('llLoc') || 'null'); } catch (e) {}
  try { const k = localStorage.getItem('llTnKm'); if (k && KMS.some(([v]) => v === k)) { km.value = k; kmMine = true; } } catch (e) {}
  const saveLoc = l => { loc = l; try { localStorage.setItem('llLoc', JSON.stringify(l)); } catch (e) {} };
  const openBox = on => { lbox.hidden = !on; lbtn.setAttribute('aria-expanded', String(on)); };

  // Where you are. If you've let the site use your location before, refresh it quietly (you might be out, not at home).
  function gps(quiet) {
    if (!navigator.geolocation) { if (!quiet) msg.textContent = "Your browser can't share your location. Type a suburb instead."; return; }
    if (!quiet) msg.textContent = 'Finding you…';
    navigator.geolocation.getCurrentPosition(async p => {
      const l = {lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4), label: 'you', gps: 1, at: Date.now()};
      try {
        const r = await (await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&zoom=14&lat=${l.lat}&lon=${l.lon}`)).json();
        const a = r.address || {}; l.label = a.suburb || a.town || a.village || a.city || a.hamlet || 'you';
      } catch (e) {}
      saveLoc(l); openBox(false); msg.textContent = 'Your location stays on this device. We only use it to find gigs near you.'; render();
    }, () => { if (!quiet) msg.textContent = "We couldn't get your location. Type a suburb or postcode instead."; openBox(true); },
    {timeout: 10000, maximumAge: 120000, enableHighAccuracy: true});
  }
  $('tnGps').addEventListener('click', () => gps(false));
  lbtn.addEventListener('click', () => openBox(lbox.hidden));
  $('tnForm').addEventListener('submit', async e => {
    e.preventDefault();
    const q = e.target.q.value.trim(); if (!q) { msg.textContent = 'Type a suburb or postcode.'; return; }
    msg.textContent = 'Looking that up…';
    try {
      const r = await (await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=au&addressdetails=1&q=${encodeURIComponent(q)}`)).json();
      if (!r.length) { msg.textContent = `We couldn't find "${q}". Try a suburb name or a 4-digit postcode.`; return; }
      const a = r[0].address || {};
      const label = a.suburb || a.town || a.village || a.city || q.replace(/\b\w/g, c => c.toUpperCase());
      e.target.q.value = ''; saveLoc({lat: +(+r[0].lat).toFixed(4), lon: +(+r[0].lon).toFixed(4), label}); openBox(false);
      msg.textContent = 'Your location stays on this device. We only use it to find gigs near you.'; render();
    } catch (err) { msg.textContent = "Couldn't look that up right now. Try again in a moment."; }
  });
  km.addEventListener('change', () => { kmMine = true; try { localStorage.setItem('llTnKm', km.value); } catch (e) {} render(); });
  $('tn').querySelector('.tnview').addEventListener('click', ev => {
    const b = ev.target.closest('button'); if (!b) return;
    view = b.dataset.v; b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    render();
  });

  // Tonight's gigs: today's, plus last night's late ones until 4am. Gone once they've been going three hours.
  function tonight() {
    // After midnight (before 5am) "tonight" is the night you're still out in: last night's late gigs, not today's
    // (a Sunday-afternoon show at 1am is tomorrow's, and goes under "Coming up").
    const now = new Date(), late = now.getHours() < 5;
    const dates = late ? [iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)), iso(now)] : [iso(now)];
    const out = [];
    for (const s of all) {
      if (!dates.includes(s[0]) || s[15] == null) continue;
      if (late && s[0] === iso(now) && !(s[1] && s[1] < '05:00')) continue;
      let start = null, state = 'tbc';
      if (s[1]) {
        const [y, m, d] = s[0].split('-').map(Number), [h, mi] = s[1].split(':').map(Number);
        start = new Date(y, m - 1, d, h, mi);
        const mins = (now - start) / 6e4;
        if (mins > 180) continue;                       // finished (or as good as)
        state = mins >= 0 ? 'now' : 'later';
      } else if (late) continue;                        // after midnight with no start time: can't tell if it's still on
      out.push({s, start, state, d: kmBetween(loc.lat, loc.lon, s[15], s[16]), approx: s[17]});
    }
    return out;
  }
  // The next 14 days after tonight, for "Coming up near you" when tonight is quiet (or late at night, once most gigs are over).
  function upcoming() {
    const now = new Date(), late = now.getHours() < 5, from = iso(now), to = iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 14)), out = [];
    for (const s of all) {
      if (s[0] < from || (s[0] === from && !late) || s[0] > to || s[15] == null) continue;
      if (late && s[0] === from && s[1] && s[1] < '05:00') continue;   // already under tonight
      out.push({s, start: null, state: 'day', d: kmBetween(loc.lat, loc.lon, s[15], s[16]), approx: s[17]});
    }
    return out;
  }
  const inKm = (x, v) => x.d <= v && !(v <= 10 && x.approx === 2);   // a town-centre guess is too rough for a short walk
  const walk = x => {
    if (x.approx === 2) return `about ${Math.max(1, Math.round(x.d))} km`;
    if (x.approx && x.d < 1.5) return `in ${esc(x.s[5] || x.s[6])}`;   // only the suburb is known: don't pretend it's a 1-minute walk
    const mins = Math.max(1, Math.round(x.d * 16));      // on foot, allowing for streets that don't go in straight lines
    return x.d <= 3 ? `${x.approx ? 'about ' : ''}${mins} min walk` : `${x.d < 10 ? x.d.toFixed(1) : Math.round(x.d)} km away`;
  };
  const dirUrl = x => {
    const s = x.s, exact = !x.approx, dest = exact ? `${s[15]},${s[16]}` : `${s[4]}, ${s[5] || s[6]}`;
    const onFoot = x.d <= 3;
    if (window.LLAPP && LLAPP.ios()) return `https://maps.apple.com/?daddr=${encodeURIComponent(dest)}&dirflg=${onFoot ? 'w' : 'd'}`;
    return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}${onFoot ? '&travelmode=walking' : ''}`;
  };
  const when = x => {
    if (x.state === 'now') return '<div class="gd tnt now"><b>On</b><small>now</small></div>';
    if (x.state === 'day') {
      const [y, m, d] = x.s[0].split('-').map(Number), dt = new Date(y, m - 1, d);
      return `<div class="gd tnt"><b>${d}</b><small>${dt.toLocaleDateString('en-AU', {weekday: 'short'})}</small></div>`;
    }
    if (x.state === 'tbc') return '<div class="gd tnt"><b>TBC</b><small>time</small></div>';
    const t = nice(x.s[1]), m = /^(\d+(?::\d+)?)(am|pm)$/.exec(t) || [t, t, ''];
    return `<div class="gd tnt"><b>${esc(m[1])}</b><small>${esc(m[2])}</small></div>`;
  };
  const soon = x => { if (x.state !== 'later') return ''; const m = Math.round((x.start - Date.now()) / 6e4); return m <= 90 ? `<span class="tag soon">Starts in ${m} min</span>` : ''; };
  const pic = u => !u ? '' : u.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${u.slice(3)}/120x120-000000-80-0-0.jpg` : u;

  function row(x) {
    const s = x.s, gp = esc(s[14] || (root + 'artists/' + s[3])), G = window.LLGUIDE;
    const u = pic(pics.a[s[3]] || pics.v[s[11]]);
    const th = u ? `<a class="gth" href="${gp}" tabindex="-1" aria-hidden="true"><img src="${esc(u)}" alt="" loading="lazy" width="58" height="58"></a>` : (window.LLPOSTER ? LLPOSTER.small(s[2], s[12], gp) : '');
    const t = G ? G.tix(s) : null;
    return `<li class="gig th tng">${when(x)}${th}<div class="gi"><a class="gname" href="${gp}">${esc(s[2])}</a>` +
      (s[8] ? `<span class="gsup">with ${esc(s[8])}</span>` : '') +
      `<span class="gw">${x.state === 'day' ? `${new Date(x.s[0] + 'T00:00').toLocaleDateString('en-AU', {month: 'short'})}${x.s[1] ? ' ' + esc(nice(x.s[1])) : ''} · ` : ''}<a class="vlink" href="${root}venues/${esc(s[11])}.html">${esc(s[4])}</a>, ${esc(s[5] || s[6])} · <b class="kmtag">${walk(x)}</b></span>` +
      (t ? G.tixTags(t) : '') + soon(x) + `</div>` +
      `<div class="ga">${t ? G.buy(s, gp, t) : ''}<span class="ga2"><a class="dir" href="${esc(dirUrl(x))}" target="_blank" rel="noopener" data-tk="directions" data-artist="${esc(s[2])}" data-venue="${esc(s[4])}"><i class=ic-nav aria-hidden=true></i> Directions</a>` +
      `<button class="save" type="button" data-gig="${esc(JSON.stringify({id: s[13], d: s[0], tm: s[1], a: s[2], s: s[3], v: s[4], c: s[6], u: s[7], vs: s[11], p: s[14]}))}" aria-pressed="false" title="Save to My gigs" aria-label="Save to My gigs"><i class=ic-heart aria-hidden=true></i></button></span></div></li>`;
  }

  function render() {
    if (all || !loc) { list.classList.remove('sklist'); list.removeAttribute('aria-busy'); }
    where.textContent = loc ? (loc.label === 'you' ? 'Where you are' : loc.label) : 'Set your spot';
    if (!loc) {
      sum.innerHTML = 'Tap <b>Use my location</b>, or type a suburb, to see what\'s on around you tonight.';
      list.innerHTML = ''; mapEl.hidden = true; openBox(true); return;
    }
    if (!all) return;
    const pool = tonight();
    // How far: what you picked, else walking distance if there's enough on, stepping out until there is.
    if (!kmMine) km.value = (KMS.find(([v]) => pool.filter(x => inKm(x, +v)).length >= 3) || KMS[KMS.length - 1])[0];
    [...km.options].forEach(o => { o.textContent = `${o.dataset.t} (${pool.filter(x => inKm(x, +o.value)).length})`; });
    const R = +km.value, label = loc.label === 'you' ? 'you' : loc.label;
    const rows = pool.filter(x => inKm(x, R)).sort((a, b) => {
      const o = {now: 0, later: 1, tbc: 2};
      return (o[a.state] - o[b.state]) || (a.start && b.start ? a.start - b.start : 0) || a.d - b.d;
    });
    const span = R === 2 ? `within walking distance of ${esc(label)}` : `within ${R} km of ${esc(label)}`;
    const stepped = !kmMine && R > 2 ? `Not much on within walking distance, so here's ${R} km. ` : '';
    if (!rows.length) {
      const late = new Date().getHours() >= 22 || new Date().getHours() < 4;
      sum.innerHTML = late ? `Tonight's gigs ${span} have finished, as far as we know.` : `Nothing we know of tonight ${span}.`;
      list.innerHTML = ''; mapEl.hidden = true; drawNext(0, R); return;
    }
    const n = rows.filter(x => x.state === 'now').length;
    sum.innerHTML = stepped + `<b>${rows.length} ${rows.length === 1 ? 'gig' : 'gigs'}</b> tonight ${span}` + (n ? `, ${n} on now.` : '.') +
      (loc.gps ? '' : ' <button type="button" class="linkish" id="tnHere">Use where I am now</button>');
    const here = $('tnHere'); if (here) here.addEventListener('click', () => gps(false));
    list.hidden = view !== 'list'; mapEl.hidden = view !== 'map';
    if (view === 'list') { list.innerHTML = rows.map(row).join(''); if (window.MY) MY.paint(); }
    else drawMap(rows);
    drawNext(rows.length, R);
    appCard();
  }

  // Coming up near you: shown when tonight has fewer than 5 gigs nearby, so the page is never a dead end.
  function drawNext(nTonight, R) {
    if (nTonight >= 5 || view !== 'list') { nextEl.hidden = true; nextEl.innerHTML = ''; return; }
    const pool = upcoming();
    const r = [R, 5, 10, 25, 50].find(v => v >= R && pool.filter(x => inKm(x, v)).length >= 4) || 50;
    const rows = pool.filter(x => inKm(x, r)).sort((a, b) => a.s[0].localeCompare(b.s[0]) || (a.s[1] || '99').localeCompare(b.s[1] || '99') || a.d - b.d).slice(0, 8);
    if (!rows.length) { nextEl.hidden = true; nextEl.innerHTML = ''; return; }
    const span = r === 2 ? 'within walking distance' : `within ${r} km`;
    nextEl.innerHTML = `<h2 class="tnh">Coming up near you</h2><p class="note">The next gigs ${span} of ${esc(loc.label === 'you' ? 'you' : loc.label)}.</p><ul class="gigs tnlist">${rows.map(row).join('')}</ul>` +
      `<p class="note"><a href="${root}gigs/">See every gig →</a></p>`;
    nextEl.hidden = false;
    if (window.MY) MY.paint();
  }

  // Map: loads only when someone taps Map (Leaflet is the same map the festivals page uses).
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
      L.circleMarker([loc.lat, loc.lon], {radius: 8, color: '#fff', weight: 3, fillColor: '#1d47e6', fillOpacity: 1}).bindTooltip('You').addTo(layer);
      // Gigs at the same venue share one pin.
      const byV = {};
      rows.forEach(x => { (byV[x.s[11]] = byV[x.s[11]] || []).push(x); });
      const pts = [[loc.lat, loc.lon]];
      Object.values(byV).sort((a, b) => a.some(x => x.state === 'now') - b.some(x => x.state === 'now')).forEach(xs => {   // on-now pins on top
        const s = xs[0].s, ll = [s[15], s[16]]; pts.push(ll);
        const on = xs.some(x => x.state === 'now');
        const html = `<div class="tnpop"><b>${esc(s[4])}</b><small>${walk(xs[0])}</small>` + xs.map(x =>
          `<p><span class="tnptime">${x.state === 'now' ? 'On now' : x.state === 'tbc' ? 'Time TBC' : esc(nice(x.s[1]))}</span> <a href="${esc(x.s[14] || (root + 'artists/' + x.s[3]))}">${esc(x.s[2])}</a></p>`).join('') +
          `<p class="tnpa">${window.LLGUIDE ? LLGUIDE.buy(s, '', LLGUIDE.tix(s)) : ''} <a href="${esc(dirUrl(xs[0]))}" target="_blank" rel="noopener">Directions ↗</a></p></div>`;
        L.circleMarker(ll, {radius: on ? 11 : 9, color: '#fff', weight: 2, fillColor: on ? '#d4341b' : '#141414', fillOpacity: 1}).bindPopup(html, {maxWidth: 260}).addTo(layer);
      });
      setTimeout(() => { map.invalidateSize(); map.fitBounds(L.latLngBounds(pts).pad(0.15), {maxZoom: 16}); }, 0);
    }).catch(() => { mapEl.innerHTML = '<p class="note" style="padding:16px">The map couldn\'t load. Try the list instead.</p>'; });
  }

  // After someone finds tonight's gigs: offer to put Live Louder on their home screen (once; easy to dismiss).
  function appCard() {
    const c = $('tnApp'); if (!c || !window.LLAPP || LLAPP.installed()) return;
    try { if (localStorage.getItem('llTnApp')) return; } catch (e) {}
    const how = LLAPP.canPrompt() ? '<button class="btn installbtn" type="button"><i class=ic-phone aria-hidden=true></i> Add to home screen</button>'
      : LLAPP.ios() ? '<p>In Safari, tap <b>Share</b>, then <b>Add to Home Screen</b>.</p>' : '';
    if (!how) return;
    c.innerHTML = `<div><b>One tap to tonight's gigs</b><p>Put Live Louder on your home screen and it opens like an app.</p>${how}</div><button type="button" class="bfclose" aria-label="Not now"><i class=ic-x aria-hidden=true></i></button>`;
    c.hidden = false;
    c.querySelector('.bfclose').addEventListener('click', () => { c.hidden = true; try { localStorage.setItem('llTnApp', '1'); } catch (e) {} });
  }

  Promise.all([fetch(root + 'gigs.json').then(r => r.json()), fetch(root + 'data/pics.json').then(r => r.json()).catch(() => null)])
    .then(([d, p]) => { all = d; if (p) pics = p; render(); })
    .catch(() => { sum.textContent = 'Could not load tonight\'s gigs. Try refreshing the page.'; list.innerHTML = ''; });
  render();
  // Already let us use your location? Get a fresh fix, since you're probably not at home.
  if (navigator.permissions && navigator.geolocation) navigator.permissions.query({name: 'geolocation'}).then(r => {
    if (r.state === 'granted' && !(loc && loc.gps && Date.now() - (loc.at || 0) < 15 * 6e4)) gps(true);
  }).catch(() => {});
});
