// "Scene" section mock-up (front page + a label page). Needs nw.js loaded first for shared styles.
(async function () {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const [A, P, HS, G] = await Promise.all(['/data/artists.json', '/data/pics.json', '/data/heathen.json', '/gigs.json'].map(u => fetch(u).then(r => r.json()).catch(() => ({}))));
  const pic = s => { const v = (P.a || {})[s] || (A[s] || [])[1] || ''; return !v ? '' : v.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${v.slice(3)}/500x500-000000-80-0-0.jpg` : String(v).replace('/1000x1000-', '/500x500-'); };
  const norm = s => String(s).toLowerCase().replace(/^the\s+/, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
  const gigs = Array.isArray(G) ? G : [];
  const gigsOf = s => gigs.filter(g => g[3] === s);
  const d = x => new Date(x + 'T12:00');
  const fdate = x => d(x).toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'});
  const ex = '<span class="nwex">Example text</span>';
  const name = s => (A[s] || [s])[0];
  const css = `
  .scnav{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 26px}.scnav span{padding:9px 15px;border-radius:99px;border:1px solid #3a3530;color:#e8e4dc;font:700 14px Archivo}.scnav span.on{background:#e2391f;border-color:#e2391f;color:#fff}
  .sccity{display:flex;gap:6px;flex-wrap:wrap;margin:-12px 0 26px;font-size:13px;color:#a9a49c;align-items:center}.sccity span{padding:5px 11px;border-radius:99px;border:1px solid #2e2c29;color:#cfcac2;font-weight:700}.sccity span.on{background:#f6f5f2;color:#141414}
  .otwrow{display:grid;grid-template-columns:minmax(0,1.6fr) repeat(3,minmax(0,1fr));gap:14px}
  .otwbig{position:relative;border-radius:16px;overflow:hidden;min-height:330px;background:#222 center 25%/cover;display:flex;align-items:flex-end}
  .otwbig::after{content:'';position:absolute;inset:0;background:linear-gradient(transparent 40%,rgba(0,0,0,.88))}
  .otwbig .in{position:relative;z-index:1;padding:18px;color:#fff}.otwbig b.n{position:absolute;top:14px;left:14px;z-index:1;background:#e2391f;color:#fff;font:400 34px/1 Anton;padding:6px 11px;border-radius:10px}
  .otwbig h3{font-size:36px;margin:6px 0 4px;color:#fff;line-height:1}.otwbig p{margin:0;font-size:14px;color:#e8e4dc}
  .trow{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
  .tcard{display:flex;gap:14px;background:#1c1b19;border:1px solid #2e2c29;border-radius:14px;padding:12px;color:#e8e4dc}
  .tcard img{width:96px;height:96px;border-radius:10px;object-fit:cover;flex:none}.tcard .t{flex:1;display:flex;flex-direction:column;gap:5px;min-width:0}
  .tcard b.nm{font:400 22px/1.05 Anton;color:#fff}.tcard .when{font-size:13.5px;color:#cfcac2}
  .tcard .cities{display:flex;gap:5px;flex-wrap:wrap}.tcard .cities span{font-size:11.5px;font-weight:700;background:#2a2622;border-radius:99px;padding:3px 8px;color:#e8e4dc}
  .tbadge{align-self:flex-start;font:700 11px Archivo;text-transform:uppercase;letter-spacing:.04em;padding:3px 8px;border-radius:6px;background:#3ccf6e;color:#0d1f13}.tbadge.y{background:#f0c24b;color:#2a1f00}.tbadge.r{background:#e2391f;color:#fff}
  .rise{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.risec{background:#1c1b19;border:1px solid #2e2c29;border-radius:14px;overflow:hidden;color:#e8e4dc}
  .risec .ph{aspect-ratio:4/3;background:#222 center 25%/cover}.risec .bd{padding:10px 12px 12px;display:flex;flex-direction:column;gap:5px}.risec b{color:#fff;font:400 20px/1.05 Anton}.risec small{color:#a9a49c;font-size:12.5px}
  .arrow{color:#3ccf6e;font-weight:700;font-size:13px}
  .feat3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.fc{color:#e8e4dc}.fc .ph{aspect-ratio:16/10;border-radius:12px;background:#222 center 25%/cover;margin-bottom:10px}
  .fc b{display:block;color:#fff;font:400 24px/1.05 Anton;margin:6px 0 4px}.fc p{margin:0;font-size:14px;color:#cfcac2}
  .lbmini{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
  .crumb{font-size:13px;color:#a9a49c;margin:0 0 14px}.crumb a{color:#e8e4dc}
  .lhead{display:flex;gap:20px;align-items:center;flex-wrap:wrap;background:#1c1b19;border:1px solid #2e2c29;border-radius:18px;padding:20px;margin-bottom:26px;color:#e8e4dc}
  .lhead .lblogo{width:96px;height:96px;font-size:38px;border-radius:20px}.lhead h2{font-size:52px;margin:0;color:#fff;line-height:1}.lhead .nwbtns{margin:0 0 0 auto}
  .lstats{display:flex;gap:22px;margin-top:8px;font-size:14px;color:#a9a49c}.lstats b{color:#fff;font:400 22px Anton;display:block}
  .lgrid{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:24px}
  .lroster{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.lroster div{color:#e8e4dc;font-size:13.5px}.lroster img,.lroster i{display:block;width:100%;aspect-ratio:1;border-radius:50%;object-fit:cover;background:#2a2622;margin-bottom:8px}
  .lroster b{display:block;color:#fff;font-size:14px}.lroster small{color:#ff9a7a;font-weight:700}
  .ldisc{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.ldisc div{font-size:13px;color:#a9a49c}.ldisc img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px;box-shadow:0 8px 18px rgba(0,0,0,.4);display:block;margin-bottom:7px}.ldisc b{display:block;color:#fff;font-size:14px}
  .aside{background:#1c1b19;border:1px solid #2e2c29;border-radius:14px;padding:16px;color:#e8e4dc;margin-bottom:16px}.aside h3{margin:0 0 10px;font-size:22px;color:#fff}
  .dg{font-size:12px;color:#a9a49c;margin-top:10px}.dg a{color:#cfcac2}
  @media(max-width:900px){.otwrow,.trow,.rise,.feat3,.lbmini,.lgrid{grid-template-columns:1fr 1fr}.otwbig{grid-column:1/-1}.lgrid{grid-template-columns:1fr}.lroster,.ldisc{grid-template-columns:repeat(3,1fr)}}
  @media(max-width:560px){.trow,.rise,.feat3,.lbmini{grid-template-columns:1fr}}
  `;
  if (!document.getElementById('sccss')) { const s = document.createElement('style'); s.id = 'sccss'; s.textContent = css; document.head.appendChild(s); }
  // sub-nav: News · Stories · Scene
  const sub = [...document.querySelectorAll('a')].filter(a => a.textContent.trim() === 'Stories').find(a => a.parentNode.children.length <= 4);
  document.getElementById('nwtab1')?.remove(); document.getElementById('nwtab2')?.remove();
  if (sub && !document.getElementById('sctab')) sub.insertAdjacentHTML('afterend', `<a id="sctab" class="${sub.className}" href="#scene">Scene</a>`);
  const setTab = () => { [...sub.parentNode.querySelectorAll('a')].forEach(a => a.removeAttribute('aria-current')); document.getElementById('sctab').setAttribute('aria-current', 'page'); };
  const main = document.querySelector('main');
  const band = (img, h, p) => `<section class="page-title pb pb-blur"><div class="pbg" aria-hidden="true" style="background-image:url('${esc(img)}')"></div><img class="pbsharp" src="${esc(img)}" alt="" aria-hidden="true"><div class="wrap"><h1>${esc(h)}</h1><p>${esc(p)}</p></div></section>`;
  const sec = (h, link) => `<div class="nwsec"><h2>${h}</h2>${link ? `<a>${link} →</a>` : ''}</div>`;
  const scnav = on => `<div class="scnav">${['Overview', 'Ones to Watch', 'Small-room tours', 'Labels', 'Features'].map(x => `<span class="${x === on ? 'on' : ''}">${x}</span>`).join('')}</div>`;

  // Under-the-radar acts with tours on the site (the real version picks these by Deezer fan count).
  const UR = ['quivers', 'c-o-f-f-i-n', 'clamm', 'chasing-abbey', 'fangz', 'samara-cyn', 'the-kill-devil-hills', 'babe-rainbow', 'last-dinosaurs', 'the-belair-lip-bombs'];
  const tours = UR.map(s => [s, gigsOf(s)]).filter(([, g]) => g.length >= 2).sort((a, b) => b[1].length - a[1].length);
  const badges = {'quivers': ['First national tour', ''], 'c-o-f-f-i-n': ['Just announced', 'r'], 'clamm': ['Back from overseas', 'y'], 'chasing-abbey': ['Just announced', 'r'], 'fangz': ['East coast run', 'y'], 'samara-cyn': ['First headline tour', '']};

  window.SC = {
    scene() {
      setTab();
      const otw = [['the-belair-lip-bombs', 'Scrappy, sing-along guitar songs with big hooks.'], ['quivers', 'Warm, wistful guitar pop.'], ['clamm', 'A wall of noise with something to say.'], ['samara-cyn', 'Sharp, confident rap.']];
      const tcard = ([s, g]) => { const b = badges[s] || ['On tour', 'y']; const c = [...new Set(g.map(x => x[6]))];
        return `<div class="tcard"><img src="${esc(pic(s))}" alt=""><div class="t"><span class="tbadge ${b[1]}">${esc(b[0])}</span><b class="nm">${esc(name(s))}</b><span class="when">${g.length} dates · ${esc(fdate(g[0][0]))} to ${esc(fdate(g[g.length - 1][0]))}</span><div class="cities">${c.map(x => `<span>${esc(x)}</span>`).join('')}</div></div></div>`; };
      const rise = [['the-array', 'First headline show', 'Support slots → own show'], ['evening-elephants', 'Bigger rooms', 'Band room → 400-cap venue'], ['the-kill-devil-hills', 'New city', 'First Fremantle show on the site'], ['wheres-the-pope', 'Back on the road', 'First dates in a while']];
      const rel = (Array.isArray(HS) ? HS : []).filter(x => ['courtney barnett', 'amyl and the sniffers', 'hilltop hoods', 'the jungle giants', 'genesis owusu'].includes(x[0].toLowerCase())).filter((x, i, a) => a.findIndex(y => norm(y[1]) === norm(x[1])) === i).slice(0, 4);
      main.innerHTML = `${band(pic('c-o-f-f-i-n') || pic('clamm'), 'Scene', "Australia's up-and-coming bands, the labels behind them, and the small-room tours worth getting to before everyone else does.")}<section class="band"><div class="wrap">
        ${scnav('Overview')}
        <div class="sccity">Show me: <span class="on">All of Australia</span><span>Sydney</span><span>Melbourne</span><span>Brisbane</span><span>Perth</span><span>Adelaide</span><span>Hobart</span><span>Canberra</span></div>
        ${sec('Ones to Watch · December', 'The full list')}
        <div class="otwrow">${otw.map(([s, w], i) => i === 0
          ? `<div class="otwbig" style="background-image:url('${esc(pic(s))}')"><b class="n">#1</b><div class="in"><span class="ntag">Top pick</span><h3>${esc(name(s))}</h3><p>${esc(w)} ${ex}</p></div></div>`
          : `<div class="nwc"><div class="ph" style="background-image:url('${esc(pic(s))}')"><b>${i + 1}</b></div><div class="bd"><h3>${esc(name(s))}</h3><p>${esc(w)}</p><div class="ft"><span>${gigsOf(s).length} gigs coming up</span><span class="fb">♡ Follow</span></div></div></div>`).join('')}</div>
        ${sec('Small rooms, big tours', 'All small-room tours')}
        <p class="nwmeta" style="margin:-6px 0 14px">Tours from Australian acts who aren't household names yet. This list fills itself from the gig guide. <span class="nwex">Badges are examples</span></p>
        <div class="trow">${tours.slice(0, 6).map(tcard).join('')}</div>
        ${sec('On the rise')}
        <p class="nwmeta" style="margin:-6px 0 14px">Bands moving up: bigger rooms, new cities, first headline shows. Spotted automatically from the gig guide. ${ex}</p>
        <div class="rise">${rise.map(([s, b, w]) => `<div class="risec"><div class="ph" style="background-image:url('${esc(pic(s))}')"></div><div class="bd"><span class="tbadge">${esc(b)}</span><b>${esc(name(s))}</b><span class="arrow">↗ ${esc(w)}</span></div></div>`).join('')}</div>
        ${sec('Label Watch', 'All Aussie labels')}
        <div class="lbmini"><div class="lbc" onclick="SC.label()" style="cursor:pointer"><div class="top"><span class="lblogo" style="background:#7a3fb0">FL</span><div><h3>Flightless</h3><span class="city">Melbourne · label of the month</span></div></div>
          <span class="roster">Home of <b>King Gizzard &amp; The Lizard Wizard</b>, <b>Amyl and the Sniffers</b> and more. Their roster has <b>${gigsOf('amyl-and-the-sniffers').length} gigs</b> coming up.</span><div class="ft"><span class="lbtour">Open the label page →</span><span class="nwb" style="min-height:32px;padding:0 12px;font-size:12.5px">♡ Follow label</span></div></div>
          <div><div class="lbrel" style="grid-template-columns:repeat(4,1fr)">${rel.map(x => `<a><img src="${esc(x[3])}" alt=""><b>${esc(x[1])}</b><small>${esc(x[0])}</small><small class="lbstock">In stock at Heathen</small></a>`).join('')}</div><p class="nwmeta" style="margin:10px 0 0">New releases from Australian labels</p></div></div>
        ${sec('Features', 'All features')}
        <div class="feat3">${[['clamm', 'Interview', 'CLAMM on making noise that means something'], ['quivers', 'Band profile', 'Quivers and the art of the sad, happy song'], ['the-kill-devil-hills', 'Scene report', "Perth's best small rooms, and who's playing them"]].map(([s, t, h]) => `<div class="fc"><div class="ph" style="background-image:url('${esc(pic(s))}')"></div><span class="ntag">${t}</span><b>${esc(h)}</b><p>${ex}</p></div>`).join('')}</div>
        ${sec('Graduates')}<div class="nwgrad">${['spacey-jane', 'amyl-and-the-sniffers', 'the-chats', 'hockey-dad'].map(s => `<div><img src="${esc(pic(s))}" alt=""><span><b>${esc(name(s))}</b>Picked Mar 2025 ${''}</span></div>`).join('')}<span class="nwex" style="align-self:center">Example</span></div>
        <div class="nwmail"><div><h3>Run a label or manage a band?</h3><p>Send us your releases and tour dates and we'll get them in front of the right people.</p></div><div class="in"><span class="go">Send us your news</span></div></div></div></section>`;
      scrollTo(0, 0);
    },
    async label() {
      setTab();
      const roster = [['King Gizzard & The Lizard Wizard', 'king gizzard lizard wizard'], ['Amyl and the Sniffers', 'amyl and the sniffers'], ['The Murlocs', 'the murlocs'], ['ORB', 'orb australia'], ['Stonefield', 'stonefield'], ['Leah Senior', 'leah senior'], ['Babe Rainbow', 'babe rainbow'], ['The Babe Rainbow', '']];
      roster.length = 7;
      const dg = async q => { try { const r = await fetch('/.netlify/functions/discogs-user?q=' + encodeURIComponent(q)).then(r => r.json()); return (r.results || []); } catch (e) { return []; } };
      const res = await Promise.all(roster.map(r => dg(r[1])));
      const keep = (r, list) => list.filter(x => norm(x.a).startsWith(norm(r[0]).slice(0, 8)));
      const disc = roster.flatMap((r, i) => keep(r, res[i]).slice(0, 3)).filter(x => x.img && x.y).sort((a, b) => b.y - a.y).slice(0, 8);
      const am = gigsOf('amyl-and-the-sniffers'), br = gigsOf('babe-rainbow');
      const onroad = [...am.map(g => ['amyl-and-the-sniffers', g]), ...br.map(g => ['babe-rainbow', g])].sort((a, b) => a[1][0].localeCompare(b[1][0]));
      const face = (r, i) => { const s = Object.keys(A).find(k => norm(A[k][0]) === norm(r[0])); const im = (s && pic(s)) || (keep(r, res[i])[0] || {}).img || ''; const n = s ? gigsOf(s).length : 0;
        return `<div>${im ? `<img src="${esc(im)}" alt="">` : '<i></i>'}<b>${esc(r[0])}</b>${n ? `<small>🎟 ${n} gigs</small>` : ''}</div>`; };
      const hero = (disc[0] || {}).img || pic('amyl-and-the-sniffers');
      main.innerHTML = `${band(hero, 'Flightless', 'Label Watch · Melbourne')}<section class="band"><div class="wrap">
        <div class="crumb"><a>Scene</a> › <a>Labels</a> › Flightless</div>
        <div class="lhead"><span class="lblogo" style="background:#7a3fb0">FL</span><div><h2>Flightless</h2><span class="nwmeta">Independent label · Melbourne</span>
          <div class="lstats"><span><b>${roster.length}</b>artists on the roster</span><span><b>${onroad.length}</b>gigs coming up</span><span><b>214</b>followers ${ex}</span></div></div>
          <div class="nwbtns"><span class="nwb red">♡ Follow label</span><span class="nwb">Share</span></div></div>
        <div class="lgrid"><div>
          <h2 style="font-size:30px;color:#fff;margin:0 0 10px">The story</h2><p class="nwwhy" style="color:#e8e4dc">A Melbourne label that grew up around one of the hardest-working bands in the country and became home to a whole corner of Australian psych and garage rock. The label story is written once, by hand. ${ex}</p>
          ${sec('The roster')}<div class="lroster">${roster.map(face).join('')}</div>
          ${sec('Releases', 'Full discography')}<div class="ldisc">${disc.map(x => `<div><img src="${esc(x.img)}" alt="" loading="lazy"><b>${esc(x.t)}</b>${esc(x.a)} · ${x.y}</div>`).join('')}</div>
          <p class="dg">Release data provided by <a>Discogs</a>. Updates by itself.</p>
        </div><div>
          <div class="aside"><h3>Roster on the road</h3>${onroad.length ? `<ul class="nwlist" style="border:0">${onroad.slice(0, 6).map(([s, g]) => `<li style="padding:10px 0"><span class="d"><b>${d(g[0]).getDate()}</b><small>${d(g[0]).toLocaleDateString('en-AU', {month: 'short'})}</small></span><span class="t"><b>${esc(name(s))}</b><small>${esc(g[4])}, ${esc(g[6])}</small></span></li>`).join('')}</ul>` : '<p>No dates right now.</p>'}<p class="nwmeta" style="margin:6px 0 0">Fills itself from the gig guide.</p></div>
          <div class="aside"><h3>Follow Flightless</h3><p style="margin:0;font-size:14px">Get an email when a roster band announces a tour or the label puts out a new record.</p><span class="nwb red" style="margin-top:12px">♡ Follow label</span></div>
          <div class="aside"><h3>Elsewhere on Live Louder</h3><p style="margin:0;font-size:14px">Interview: inside the Flightless family ${ex}</p></div>
        </div></div></div></section>`;
      scrollTo(0, 0);
    },
  };
})();
