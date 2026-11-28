// News section mock-ups: "Ones to Watch" and "Label Watch" tabs (not part of the site).
(async function () {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const [A, P, HS, G] = await Promise.all(['/data/artists.json', '/data/pics.json', '/data/heathen.json', '/gigs.json'].map(u => fetch(u).then(r => r.json()).catch(() => ({}))));
  const pic = s => { const v = (P.a || {})[s] || (A[s] || [])[1] || ''; return !v ? '' : v.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${v.slice(3)}/500x500-000000-80-0-0.jpg` : String(v).replace('/1000x1000-', '/500x500-'); };
  const norm = s => String(s).toLowerCase().replace(/^the\s+/, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
  const gigsOf = s => (Array.isArray(G) ? G : []).filter(g => g[3] === s).slice(0, 3);
  const fdate = d => new Date(d + 'T12:00').toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'});
  const ex = '<span class="nwex">Example text</span>';
  const css = `
  .nwhero{padding:46px 0 26px}.nwhero h1{font-size:clamp(44px,6vw,76px);line-height:.95;margin:8px 0 12px;color:#fff}.nwhero p{font-size:18px;color:#bdb8b0;max-width:640px;margin:0}
  .nwex{display:inline-block;background:#333;color:#bbb;font:600 11px Archivo,sans-serif;border-radius:99px;padding:2px 8px;margin-left:8px;vertical-align:middle;text-transform:none;letter-spacing:0}
  .nwmonths{display:flex;gap:6px;margin:18px 0 0}.nwmonths span{padding:8px 13px;border-radius:99px;border:1px solid #333;color:#ddd;font:700 13px Archivo}.nwmonths span.on{background:#f6f5f2;color:#141414}
  .nwfeat{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);background:#1c1b19;border:1px solid #2e2c29;border-radius:18px;overflow:hidden;margin:10px 0 30px}
  .nwfeat .ph{position:relative;min-height:420px;background:#222 center 25%/cover}.nwfeat .ph b{position:absolute;top:16px;left:16px;background:#e2391f;color:#fff;font:400 44px/1 Anton;padding:8px 14px;border-radius:12px}
  .nwfeat .tx{padding:26px 28px;color:#e8e4dc;display:flex;flex-direction:column;gap:12px}.nwfeat h2{font-size:48px;margin:0;line-height:1;color:#fff}
  .nwmeta{color:#a9a49c;font-size:15px}.nwwhy{font-size:16px;line-height:1.55}.nwwhy b{color:#fff}
  .nwsig{display:flex;flex-wrap:wrap;gap:6px}.nwsig span{background:#2a2622;border:1px solid #3a3530;border-radius:99px;padding:5px 10px;font-size:12.5px;color:#e8e4dc}
  .nwnext{background:#141414;border:1px solid #2e2c29;border-radius:12px;padding:10px 12px;font-size:14px}.nwnext b{color:#fff}.nwnext small{color:#a9a49c;display:block}
  .nwbtns{display:flex;gap:8px;flex-wrap:wrap;margin-top:auto}.nwb{display:inline-flex;align-items:center;min-height:40px;padding:0 16px;border-radius:99px;border:1.5px solid #f6f5f2;color:#f6f5f2;font:700 14px Archivo;text-decoration:none}.nwb.red{background:#e2391f;border-color:#e2391f;color:#fff}
  .nwgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
  .nwc{background:#1c1b19;border:1px solid #2e2c29;border-radius:14px;overflow:hidden;color:#e8e4dc;display:flex;flex-direction:column}
  .nwc .ph{position:relative;aspect-ratio:1;background:#222 center 25%/cover}.nwc .ph b{position:absolute;top:10px;left:10px;background:#e2391f;color:#fff;font:400 24px/1 Anton;padding:5px 9px;border-radius:8px}
  .nwc .ph em{position:absolute;bottom:8px;left:8px;font-style:normal;background:rgba(0,0,0,.75);color:#fff;font:700 11px Archivo;padding:4px 8px;border-radius:99px}
  .nwc .bd{padding:12px 14px 14px;display:flex;flex-direction:column;gap:6px;flex:1}.nwc h3{margin:0;font-size:22px;color:#fff;line-height:1.05}.nwc p{margin:0;font-size:13.5px;line-height:1.45;color:#cfcac2}
  .nwc .ft{display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:6px;font-size:12.5px;color:#a9a49c}.nwc .fb{border:1.5px solid #f6f5f2;border-radius:99px;padding:5px 11px;color:#fff;font:700 12px Archivo}
  .nwsec{display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 14px}.nwsec h2{font-size:32px;margin:0;color:#fff}.nwsec a{color:#e2391f;font-weight:700}
  .nwlist{list-style:none;margin:0;padding:0;background:#1c1b19;border:1px solid #2e2c29;border-radius:14px}.nwlist li{display:flex;gap:14px;align-items:center;padding:12px 16px;border-top:1px solid #2e2c29;color:#e8e4dc}.nwlist li:first-child{border-top:0}
  .nwlist .d{width:58px;text-align:center;flex:none}.nwlist .d b{display:block;font:400 26px/1 Anton;color:#fff}.nwlist .d small{color:#a9a49c;text-transform:uppercase;font-size:11px}
  .nwlist img{width:52px;height:52px;border-radius:8px;object-fit:cover}.nwlist .t{flex:1}.nwlist .t b{color:#fff;font-size:16px}.nwlist .t small{display:block;color:#a9a49c}
  .nwgrad{display:flex;gap:16px;flex-wrap:wrap}.nwgrad div{display:flex;gap:10px;align-items:center;background:#1c1b19;border:1px solid #2e2c29;border-radius:99px;padding:6px 16px 6px 6px;color:#e8e4dc;font-size:14px}.nwgrad img{width:46px;height:46px;border-radius:50%;object-fit:cover}.nwgrad b{color:#fff;display:block}
  .nwmail{display:flex;gap:16px;align-items:center;flex-wrap:wrap;background:#e2391f;color:#fff;border-radius:16px;padding:20px 22px;margin:40px 0 10px}.nwmail h3{font-size:28px;margin:0;color:#fff}.nwmail p{margin:4px 0 0;font-size:15px}.nwmail .in{margin-left:auto;display:flex;gap:8px}.nwmail input{border:0;border-radius:99px;padding:12px 16px;font:15px Archivo;min-width:240px}.nwmail .go{background:#141414;color:#fff;border-radius:99px;padding:12px 18px;font-weight:700}
  /* labels */
  .lbrel{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px}.lbrel a{color:#e8e4dc;text-decoration:none;font-size:13px}.lbrel img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px;box-shadow:0 8px 18px rgba(0,0,0,.4);display:block;margin-bottom:8px}
  .lbrel b{display:block;color:#fff;font-size:14px}.lbrel small{display:block;color:#a9a49c}.lbtag{display:inline-block;background:#2a2622;border-radius:99px;padding:2px 8px;font-size:11px;font-weight:700;color:#f0c24b;margin-top:4px}
  .lbstock{color:#3ccf6e!important;font-weight:700}
  .lbgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
  .lbc{background:#1c1b19;border:1px solid #2e2c29;border-radius:16px;padding:18px;color:#e8e4dc;display:flex;flex-direction:column;gap:10px}
  .lbc .top,.lbc .top>div{background:none}.lbc .top{display:flex;gap:14px;align-items:center}.lblogo{width:64px;height:64px;border-radius:14px;display:grid;place-items:center;font:400 26px/1 Anton;color:#fff;flex:none}
  .lbc h3{background:none;padding:0;margin:0;font-size:26px;color:#fff;line-height:1}.lbc .city{color:#a9a49c;font-size:13.5px}
  .lbfaces{display:flex}.lbfaces img{width:42px;height:42px;border-radius:50%;object-fit:cover;border:2px solid #1c1b19;margin-right:-10px}
  .lbc .roster{font-size:13.5px;color:#cfcac2}.lbc .roster b{color:#fff}.lbc .ft{display:flex;justify-content:space-between;align-items:center;font-size:13px;color:#a9a49c;margin-top:auto}
  .lbtour{color:#ff9a7a;font-weight:700}
  .lbspot{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:0;background:#1c1b19;border:1px solid #2e2c29;border-radius:18px;overflow:hidden;margin-top:10px}
  .lbspot .art{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr}.lbspot .art div{background:#222 center/cover;min-height:170px}
  .lbspot .tx{padding:24px 26px;color:#e8e4dc;display:flex;flex-direction:column;gap:12px}.lbspot h2{font-size:44px;margin:0;color:#fff;line-height:1}
  @media(max-width:900px){.nwfeat,.lbspot{grid-template-columns:1fr}.nwgrid{grid-template-columns:1fr 1fr}.lbgrid{grid-template-columns:1fr}.lbrel{grid-template-columns:repeat(3,1fr)}}
  `;
  if (!document.getElementById('nwcss')) { const s = document.createElement('style'); s.id = 'nwcss'; s.textContent = css; document.head.appendChild(s); }
  // sub-nav: add the two new tabs
  const sub = [...document.querySelectorAll('a')].filter(a => a.textContent.trim() === 'Stories').find(a => a.parentNode.children.length <= 3);
  if (sub && !document.getElementById('nwtab1')) {
    sub.insertAdjacentHTML('afterend', `<a id="nwtab1" class="${sub.className}" href="#ones">Ones to Watch</a><a id="nwtab2" class="${sub.className}" href="#labels">Label Watch</a>`);
  }
  const setTab = name => {
    const all = [...sub.parentNode.querySelectorAll('a')];
    all.forEach(a => { a.classList.remove('on'); a.removeAttribute('aria-current'); });
    const on = name === 'ones' ? document.getElementById('nwtab1') : document.getElementById('nwtab2');
    on.setAttribute('aria-current', 'page'); on.classList.add('on');
    const act = all.find(a => a.textContent.trim() === 'News'); if (act) act.setAttribute('aria-current', 'false');
  };
  const main = document.querySelector('main');
  const band = (img, h, p) => `<section class="page-title pb pb-blur"><div class="pbg" aria-hidden="true" style="background-image:url('${esc(img)}')"></div><img class="pbsharp" src="${esc(img)}" alt="" aria-hidden="true"><div class="wrap"><h1>${esc(h)}</h1><p>${esc(p)}</p></div></section>`;

  window.NW = {
    ones() {
      setTab('ones');
      const picks = [
        ['the-belair-lip-bombs', 'The Belair Lip Bombs', 'Indie rock', 'Scrappy, sing-along guitar songs with big hooks. Their shows keep getting bigger and the crowds keep knowing more of the words.', ['Rooms getting bigger', 'On tour now', 'Festival slots']],
        ['quivers', 'Quivers', 'Jangly indie pop', 'Warm, wistful guitar pop that sounds great on a Sunday morning and even better loud.', ['On tour now', 'Big on community radio']],
        ['clamm', 'CLAMM', 'Punk', 'A wall of noise with something to say. A live band people keep talking about.', ['Live favourite']],
        ['fangz', 'FANGZ', 'Punk', 'Loud, fast and a lot of fun. A band built for small sweaty rooms, and they are filling them.', ['On tour now']],
        ['samara-cyn', 'Samara Cyn', 'Hip hop', 'Sharp, confident rap with a sense of humour, and a live show that keeps winning people over.', ['Festival favourite', 'New single out']],
        ['a-swayze-and-the-ghosts', 'A. Swayze & the Ghosts', 'Punk', 'Wiry, high-energy punk that hits even harder live.', ['Back on the road']],
        ['chasing-abbey', 'Chasing Abbey', 'Dance', 'Club-ready electronic music with pop songs hiding inside it.', ['Festival season', 'Packed club shows']],
        ['the-array', 'The Array', 'Indie', 'Moody, melodic indie that rewards turning it up.', ['First headline show']],
      ];
      const card = (p, i) => { const g = gigsOf(p[0])[0];
        return `<div class="nwc"><div class="ph" style="background-image:url('${esc(pic(p[0]))}')"><b>${i + 1}</b>${g ? `<em>🎟 ${esc(fdate(g[0]))} · ${esc(g[5] || g[6])}</em>` : ''}</div><div class="bd"><h3>${esc(p[1])}</h3><span class="nwmeta">${esc(p[2])}</span><p>${esc(p[3])}</p><div class="ft"><span>${g ? esc(g[4]) : 'No dates yet'}</span><span class="fb">♡ Follow</span></div></div></div>`; };
      const f = picks[0], fg = gigsOf(f[0]);
      const upcoming = picks.flatMap(p => gigsOf(p[0]).map(g => [p, g])).sort((a, b) => a[1][0].localeCompare(b[1][0])).slice(0, 6);
      main.innerHTML = `${band(pic(f[0]), 'Ones to Watch', "Australian artists we reckon you'll be hearing a lot more of. Catch them in small rooms now, before everyone else does.")}<section class="band"><div class="wrap">
        <div class="nwmonths" style="margin:0 0 18px"><span class="on">December 2026</span><span>November</span><span>October</span><span>All picks</span></div>
        <div class="nwfeat"><div class="ph" style="background-image:url('${esc(pic(f[0]))}')"><b>#1</b></div><div class="tx"><span class="ntag" style="align-self:flex-start">This month's top pick</span><h2>${esc(f[1])}</h2><span class="nwmeta">${esc(f[2])}</span>
          <p class="nwwhy"><b>Why we're watching:</b> ${esc(f[3])} ${ex}</p><div class="nwsig">${f[4].map(s => `<span>${esc(s)}</span>`).join('')}</div>
          ${fg.length ? `<div class="nwnext"><b>Next gig: ${esc(fdate(fg[0][0]))}</b><small>${esc(fg[0][4])}, ${esc(fg[0][5] || fg[0][6])}</small></div>` : ''}
          <div class="nwbtns"><span class="nwb red">♡ Follow</span><span class="nwb">See their gigs</span><span class="nwb">▶ Listen</span></div></div></div>
        <div class="nwsec"><h2>The rest of the list</h2></div><div class="nwgrid">${picks.slice(1).map((p, i) => card(p, i + 1)).join('')}</div>
        ${upcoming.length ? `<div class="nwsec"><h2>Catch them before they blow up</h2><a>All their gigs →</a></div><ul class="nwlist">${upcoming.map(([p, g]) => `<li><span class="d"><b>${new Date(g[0] + 'T12:00').getDate()}</b><small>${new Date(g[0] + 'T12:00').toLocaleDateString('en-AU', {month: 'short'})}</small></span><img src="${esc(pic(p[0]))}" alt=""><span class="t"><b>${esc(p[1])}</b><small>${esc(g[4])}, ${esc(g[5] || g[6])}</small></span><span class="nwb" style="min-height:34px">Tickets</span></li>`).join('')}</ul>` : ''}
        <div class="nwsec"><h2>Graduates</h2><span class="nwmeta">Past picks who've gone on to big things ${ex}</span></div>
        <div class="nwgrad">${['spacey-jane', 'amyl-and-the-sniffers', 'the-chats', 'hockey-dad', 'ruby-fields'].map(s => `<div><img src="${esc(pic(s))}" alt=""><span><b>${esc((A[s] || [s])[0])}</b>Picked Mar 2025</span></div>`).join('')}</div>
        <div class="nwmail"><div><h3>Get Ones to Watch first</h3><p>The new list lands in Live Louder Weekly on the first Thursday of the month.</p></div><div class="in"><input placeholder="Your email"><span class="go">Sign me up</span></div></div></div></section>`;
      scrollTo(0, 0);
    },
    labels() {
      setTab('labels');
      const L = [
        ['Milk! Records', 'Melbourne', '#e2391f', ['Courtney Barnett', 'Jen Cloher']],
        ['Flightless', 'Melbourne', '#7a3fb0', ['King Gizzard & The Lizard Wizard', 'Amyl and the Sniffers']],
        ['I OH YOU', 'Sydney', '#1f6fd1', ['DMA\'S', 'Violent Soho']],
        ['Golden Era', 'Adelaide', '#b8860b', ['Hilltop Hoods']],
        ['Amplifire Music', 'Brisbane', '#1d8a5a', ['The Jungle Giants']],
        ['OURNESS', 'Canberra', '#c2185b', ['Genesis Owusu']],
      ];
      const slugOf = n => Object.keys(A).find(k => norm(A[k][0]) === norm(n)) || '';
      const onTour = names => names.map(slugOf).filter(s => s && A[s] && A[s][3]);
      const stockBy = names => { const seen = new Set(); return (Array.isArray(HS) ? HS : []).filter(x => names.some(n => norm(n) === norm(x[0])) && !seen.has(norm(x[1])) && seen.add(norm(x[1]))); };
      const per = L.map(l => stockBy(l[3]).slice(0, 4).map(x => [l, x]));
      const rel = []; for (let i = 0; i < 4 && rel.length < 6; i++) per.forEach(p => { if (p[i] && rel.length < 6) rel.push(p[i]); });
      const lc = l => { const t = onTour(l[3]), faces = l[3].map(slugOf).filter(s => pic(s)).slice(0, 4);
        return `<div class="lbc"><div class="top"><span class="lblogo" style="background:${l[2]}">${esc(l[0].replace(/[^A-Za-z!]/g, '').slice(0, 2).toUpperCase())}</span><div><h3>${esc(l[0])}</h3><span class="city">${esc(l[1])} · independent label</span></div></div>
          ${faces.length ? `<div class="lbfaces">${faces.map(s => `<img src="${esc(pic(s))}" alt="">`).join('')}</div>` : ''}
          <span class="roster">Home of <b>${l[3].map(esc).join('</b>, <b>')}</b> and more</span>
          <div class="ft">${t.length ? `<span class="lbtour">🎟 ${t.length} ${t.length === 1 ? 'artist' : 'artists'} on tour</span>` : '<span>No tours right now</span>'}<span class="nwb" style="min-height:32px;padding:0 12px;font-size:12.5px">♡ Follow label</span></div></div>`; };
      const sp = L[0], spT = onTour(sp[3]);
      main.innerHTML = `${band(pic('the-chats'), 'Label Watch', "The Aussie labels behind the music: what they're putting out, who's on their roster and who's on the road. Follow a label and we'll tell you about new releases and tours.")}<section class="band"><div class="wrap">
        ${rel.length ? `<div class="nwsec" style="margin-top:6px"><h2>New from the labels</h2><a>All new releases →</a></div><div class="lbrel">${rel.map(([l, x]) => `<a><img src="${esc(x[3])}" alt=""><b>${esc(x[1])}</b><small>${esc(x[0])}</small><span class="lbtag">${esc(l[0])}</span><small class="lbstock">In stock at Heathen</small></a>`).join('')}</div>` : ''}
        <div class="nwsec"><h2>Label of the month</h2></div>
        <div class="lbspot"><div class="art">${stockBy(sp[3]).slice(0, 4).map(x => `<div style="background-image:url('${esc(x[3])}')"></div>`).join('')}</div>
          <div class="tx"><span class="ntag" style="align-self:flex-start">${esc(sp[1])}</span><h2>${esc(sp[0])}</h2><p class="nwwhy">A small Melbourne label with a big influence on Australian guitar music. We look at the records that made its name and what's coming next. ${ex}</p>
          <div class="nwsig"><span>Australian guitar music</span><span>Independent</span>${spT.length ? `<span>${spT.length} on tour</span>` : ''}</div>
          <div class="nwbtns"><span class="nwb red">Read the story</span><span class="nwb">♡ Follow label</span><span class="nwb">Their records at Heathen</span></div></div></div>
        <div class="nwsec"><h2>Labels to follow</h2><a>All labels A–Z →</a></div><div class="lbgrid">${L.map(lc).join('')}</div>
        <div class="nwmail"><div><h3>Run a label?</h3><p>Send us your release schedule and roster, and we'll put your new records and tours in front of the right people.</p></div><div class="in"><span class="go">Get in touch</span></div></div></div></section>`;
      scrollTo(0, 0);
    },
  };
})();
