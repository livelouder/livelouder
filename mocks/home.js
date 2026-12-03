// Homepage redesign mock-up (Live Nation-style): full-width daily banner, one button per slide, 16:9 tiles. Not part of the site.
(async function () {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const D = window.__HOME;
  const [A, P, G] = await Promise.all(['/data/artists.json', '/data/pics.json', '/gigs.json'].map(u => fetch(u).then(r => r.json()).catch(() => ({}))));
  const slug = s => String(s || '').toLowerCase().replace(/&/g, 'and').replace(/'/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const pic = (s, big) => { const v = (P.a || {})[s] || (A[s] || [])[1] || ''; if (!v) return '';
    const u = v.startsWith('dz:') ? `https://cdn-images.dzcdn.net/images/artist/${v.slice(3)}/1000x1000-000000-80-0-0.jpg` : String(v);
    return big ? u.replace('/500x500-', '/1000x1000-') : u.replace('/1000x1000-', '/500x500-'); };
  const fdate = x => new Date(x + 'T12:00').toLocaleDateString('en-AU', {weekday: 'short', day: 'numeric', month: 'short'});
  const cover = async (a, t) => { try { const r = await fetch('/.netlify/functions/discogs-user?q=' + encodeURIComponent(a + ' ' + t)).then(r => r.json()); const m = (r.results || [])[0]; return m && (m.img || m.cover) || ''; } catch (e) { return ''; } };
  // festival acts without a photo on the site: look them up on Deezer (the real build would do this at build time)
  const jp = q => new Promise(res => { const cb = 'hm' + Math.random().toString(36).slice(2); window[cb] = d => { res(d); delete window[cb]; };
    const sc = document.createElement('script'); sc.src = 'https://api.deezer.com/search/artist?q=' + encodeURIComponent(q) + '&output=jsonp&callback=' + cb; sc.onerror = () => res(null); document.body.appendChild(sc); setTimeout(() => res(null), 5000); });
  const EXTRA = {};
  const need = [...new Set([...D.fests, ...D.slides.filter(s => s.kind === 'festival')].flatMap(f => f.acts).filter(a => !pic(slug(a))))].slice(0, 60);
  await Promise.all(need.map(async a => { const d = await jp(a); const h = d && d.data && d.data[0]; if (h && h.picture_xl && !/\/artist\/\//.test(h.picture_xl)) EXTRA[slug(a)] = h.picture_xl; }));
  const picX = (s, big) => pic(s, big) || (EXTRA[s] ? (big ? EXTRA[s] : EXTRA[s].replace('/1000x1000-', '/500x500-')) : '');
  const withPic = acts => { const w = acts.filter(a => picX(slug(a))); return w.length ? w : acts; };
  const recs = D.recs.slice(0, 8);
  const covers = await Promise.all(recs.map(r => cover(r.artist, r.album)));
  const slideRec = D.slides.find(s => s.kind === 'record');
  const recCover = slideRec ? (await cover(slideRec.artist, slideRec.album)) : '';

  const css = `
  body.hm main>*:not(#hm){display:none!important}
  #hm{background:#0e0e0e;color:#f2efe9}
  .hmhero{position:relative;width:100%;height:min(62vw,600px);overflow:hidden;background:#000}
  .hms{position:absolute;inset:0;opacity:0;transition:opacity .6s;display:block;color:#fff;text-decoration:none}.hms.on{opacity:1;z-index:1}
  .hms .bg{position:absolute;inset:0;background:#222 center 22%/cover}
  .hms .sh{position:absolute;inset:0;background:linear-gradient(90deg,rgba(0,0,0,.82) 0%,rgba(0,0,0,.45) 42%,rgba(0,0,0,0) 70%),linear-gradient(0deg,rgba(0,0,0,.55),rgba(0,0,0,0) 40%)}
  .hms .col{position:absolute;inset:0;display:grid;grid-template-columns:repeat(4,1fr);grid-template-rows:1fr 1fr}.hms .col div{background:#222 center 25%/cover}
  .hms .rec{position:absolute;inset:0;display:flex;justify-content:flex-end;align-items:center;padding-right:8vw}.hms .rec img{height:84%;aspect-ratio:1;object-fit:cover;box-shadow:0 30px 80px rgba(0,0,0,.6);border-radius:4px}
  .hms .tx{position:absolute;left:max(40px,calc((100vw - 1240px)/2));bottom:70px;max-width:640px;z-index:2}
  .hms .k{display:inline-block;font:700 12px Archivo;letter-spacing:.08em;text-transform:uppercase;color:#fff;background:#e2391f;padding:4px 9px;border-radius:4px;margin-bottom:12px}
  .hms h2{font:400 clamp(40px,6vw,82px)/.95 Anton,sans-serif;margin:0 0 12px;color:#fff;text-shadow:0 2px 20px rgba(0,0,0,.4)}
  .hms p{font-size:18px;margin:0 0 20px;color:#eee;max-width:560px}
  .hms .go{display:inline-block;background:#e2391f;color:#fff;font:700 15px Archivo;padding:12px 22px;border-radius:6px}
  .hmdots{position:absolute;z-index:3;bottom:24px;left:max(40px,calc((100vw - 1240px)/2));display:flex;gap:8px}.hmdots i{width:26px;height:4px;border-radius:2px;background:rgba(255,255,255,.35);cursor:pointer}.hmdots i.on{background:#fff}
  .hmarr{position:absolute;z-index:3;top:50%;transform:translateY(-50%);width:44px;height:44px;border-radius:50%;background:rgba(0,0,0,.45);color:#fff;border:0;font-size:22px;cursor:pointer}.hmarr.l{left:16px}.hmarr.r{right:16px}
  .hmwrap{max-width:1240px;margin:0 auto;padding:0 40px}
  .hmsearch{display:flex;gap:10px;align-items:center;padding:22px 0;border-bottom:1px solid #222}
  .hmsearch input{flex:1;max-width:520px;background:#1b1b1b;border:1px solid #333;color:#fff;border-radius:6px;padding:13px 16px;font:15px Archivo}
  .hmsearch .q{display:flex;gap:18px;margin-left:auto}.hmsearch .q a{color:#cfcac2;font-weight:700;text-decoration:none;font-size:14px}
  .hmrow{padding:34px 0 6px}.hmrow .h{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:14px}
  .hmrow h3{font:400 30px Anton,sans-serif;margin:0;color:#fff}.hmrow .h a{color:#cfcac2;font-weight:700;text-decoration:none;font-size:14px}
  .hmtiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
  .hmt{color:#fff;text-decoration:none;display:block}.hmt .im{position:relative;aspect-ratio:16/9;border-radius:6px;overflow:hidden;background:#222 center 25%/cover}
  .hmt .im .col{position:absolute;inset:0;display:grid;grid-template-columns:1fr 1fr 1fr;grid-template-rows:1fr 1fr}.hmt .im .col div{background:#222 center 25%/cover}
  .hmt .im .cv{position:absolute;inset:0;display:flex;align-items:center;justify-content:center}.hmt .im .cv img{height:86%;aspect-ratio:1;object-fit:cover;border-radius:3px;box-shadow:0 8px 20px rgba(0,0,0,.5)}
  .hmt b{display:block;font-size:16px;margin:10px 0 2px;line-height:1.25}.hmt span{color:#a9a49c;font-size:13.5px}
  .hmt:hover .im{filter:brightness(1.12)}
  .hmnote{position:fixed;right:16px;bottom:16px;z-index:9999;background:#f0c24b;color:#2a1f00;font:700 13px Archivo;padding:8px 12px;border-radius:8px}
  @media(max-width:900px){.hmtiles{grid-template-columns:repeat(2,minmax(0,1fr))}.hmhero{height:78vw;min-height:420px}.hmwrap{padding:0 18px}.hms .tx{left:18px;right:18px;bottom:56px}.hmdots{left:18px}.hmsearch .q{display:none}.hms .rec{padding-right:0;justify-content:center;align-items:flex-start;padding-top:24px}.hms .rec img{height:52%}.hmarr{display:none}}
  `;
  if (!document.getElementById('hmcss')) { const s = document.createElement('style'); s.id = 'hmcss'; s.textContent = css; document.head.appendChild(s); }
  // simpler header: drop the tagline strip if any
  const kinds = {tour: 'Tour', news: 'News', festival: 'Festival', story: 'Story', record: 'New on vinyl'};
  const bgFor = s => {
    if (s.kind === 'festival') return `<div class="col">${(acts => Array.from({length: 8}, (_, i) => acts[i % acts.length]))(withPic(s.acts)).map(a => `<div style="background-image:url('${esc(picX(slug(a), true))}')"></div>`).join('')}</div>`;
    if (s.kind === 'record') return `<div class="bg" style="background:linear-gradient(110deg,#141414 30%,#3a1d14 75%,#5b2a17)"></div><div class="rec">${recCover ? `<img src="${esc(recCover)}" alt="">` : ''}</div>`;
    return `<div class="bg" style="background-image:url('${esc(pic(s.slug, true))}')"></div>`;
  };
  const slides = D.slides.map((s, i) => `<a class="hms${i ? '' : ' on'}" href="${esc(s.href)}">${bgFor(s)}<div class="sh"></div><div class="tx"><span class="k">${kinds[s.kind]}</span><h2>${esc(s.title)}</h2><p>${esc(s.line)}</p><span class="go">${esc(s.btn)}</span></div></a>`).join('');
  const tile = (img, title, sub, href, inner) => `<a class="hmt" href="${esc(href)}"><div class="im" ${img ? `style="background-image:url('${esc(img)}')"` : ''}>${inner || ''}</div><b>${esc(title)}</b><span>${esc(sub)}</span></a>`;
  const row = (h, link, tiles) => `<section class="hmrow"><div class="h"><h3>${h}</h3><a href="${link}">See all →</a></div><div class="hmtiles">${tiles}</div></section>`;
  // gigs near you (Sydney + Blue Mountains for the mock)
  const seen = new Set();
  const near = (Array.isArray(G) ? G : []).filter(g => /Sydney|Katoomba|Penrith|Blackheath/.test(g[6]) && pic(g[3]) && !seen.has(g[3]) && seen.add(g[3])).slice(0, 8);
  const html = `<div id="hm">
    <div class="hmhero">${slides}<button class="hmarr l" aria-label="Previous">‹</button><button class="hmarr r" aria-label="Next">›</button><div class="hmdots">${D.slides.map((_, i) => `<i class="${i ? '' : 'on'}" data-i="${i}"></i>`).join('')}</div></div>
    <div class="hmwrap">
      <div class="hmsearch"><input placeholder="Search artists, venues or towns"><div class="q"><a href="/gigs/index.html">Gig guide</a><a href="/this-weekend.html">This weekend</a><a href="/on-sale.html">On sale</a><a href="/my-gigs.html">My gigs</a></div></div>
      ${row('Gigs near you', '/gigs/index.html', near.map(g => tile(pic(g[3], true), g[2], `${fdate(g[0])} · ${g[4]}`, g[14] || `/artists/${g[3]}.html`)).join(''))}
      ${row('Just announced', '/tours.html', D.just.map(t => tile(pic(t.slug, true), t.title, `From ${fdate(t.date)}`, t.href)).join(''))}
      ${row('Big tours', '/tours.html', D.big.map(t => tile(pic(t.slug, true), t.title, `From ${fdate(t.date)}`, t.href)).join(''))}
      ${row('Festivals', '/festivals/index.html', D.fests.map(f => tile('', f.title, f.line.split(' · ')[0], f.href, `<div class="col">${(acts => Array.from({length: 6}, (_, i) => acts[i % acts.length]))(withPic(f.acts)).map(a => `<div style="background-image:url('${esc(picX(slug(a)))}')"></div>`).join('')}</div>`)).join(''))}
      ${row('Latest news', '/news/index.html', D.news.map(n => tile(pic(n.slug, true), n.title, n.line, n.href)).join(''))}
      ${row('Out on vinyl', '/out-soon.html', recs.map((r, i) => tile('', `${r.artist} – ${r.album}`, `Out ${fdate(r.date)}`, '/out-soon.html', `<div class="cv" style="background:linear-gradient(135deg,#222,#3a2a22)">${covers[i] ? `<img src="${esc(covers[i])}" alt="">` : ''}</div>`)).join(''))}
      <div style="height:40px"></div>
    </div></div><div class="hmnote">Mock-up</div>`;
  document.getElementById('hm')?.remove();
  document.querySelector('main').insertAdjacentHTML('afterbegin', html);
  document.body.classList.add('hm');
  let cur = 0; const all = [...document.querySelectorAll('.hms')], dots = [...document.querySelectorAll('.hmdots i')];
  const go = i => { cur = (i + all.length) % all.length; all.forEach((x, j) => x.classList.toggle('on', j === cur)); dots.forEach((x, j) => x.classList.toggle('on', j === cur)); };
  document.querySelector('.hmarr.l').onclick = e => { e.preventDefault(); go(cur - 1); };
  document.querySelector('.hmarr.r').onclick = e => { e.preventDefault(); go(cur + 1); };
  dots.forEach(d => d.onclick = () => go(+d.dataset.i));
  window.HMGO = go;
  scrollTo(0, 0);
})();
