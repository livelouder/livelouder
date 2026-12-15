// "Is this your band?" (/your-band.html): artists, managers and labels send a photo, a short bio and links.
// The photo is shrunk on the phone first (longest side 1600px, JPEG), then everything goes to band-submit.
// Nothing goes on the site until Mick approves it.
(() => {
  const f = document.getElementById('ybform');
  if (!f) return;
  const root = document.body.dataset.root || '/';
  const q = new URLSearchParams(location.search).get('a') || '';
  const $ = id => document.getElementById(id);
  const nameIn = $('ybartist'), slugIn = $('ybslug'), pick = $('ybpick'), msg = $('ybmsg'), prev = $('ybprev');
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/&/g, 'and').replace(/[^a-z0-9]+/g, ' ').trim();
  let arts = null;
  fetch(root + 'data/artists.json').then(r => r.json()).then(j => {
    arts = j;
    if (q && arts[q]) { nameIn.value = arts[q][0]; slugIn.value = q; show(); }
  }).catch(() => {});
  function show() {
    const sl = slugIn.value;
    pick.innerHTML = sl && arts && arts[sl] ? `For <a href="${root}artists/${sl}.html" target="_blank" rel="noopener"><b>${arts[sl][0].replace(/</g, '&lt;')}</b></a> on Live Louder` : '';
  }
  nameIn.addEventListener('input', () => {
    slugIn.value = '';
    const n = norm(nameIn.value);
    if (!arts || n.length < 2) { pick.innerHTML = ''; return; }
    const hits = Object.entries(arts).filter(([, v]) => norm(v[0]).startsWith(n)).slice(0, 6);
    pick.innerHTML = hits.map(([k, v]) => `<button type="button" class="chipbtn" data-sl="${k}">${v[0].replace(/</g, '&lt;')}</button>`).join('')
      + (hits.length ? '' : '<span class="note">Not on Live Louder yet? Send it anyway and we\'ll set up your page when your next gig is listed.</span>');
  });
  pick.addEventListener('click', ev => { const b = ev.target.closest('[data-sl]'); if (!b) return; slugIn.value = b.dataset.sl; nameIn.value = arts[b.dataset.sl][0]; show(); });
  let photo = '';
  $('ybphoto').addEventListener('change', async ev => {
    const file = ev.target.files[0]; photo = ''; prev.innerHTML = '';
    if (!file) return;
    if (!/^image\//.test(file.type) || file.size > 15e6) { prev.innerHTML = '<p class="note">Please choose a JPG or PNG under 15 MB.</p>'; return; }
    try {
      const img = await createImageBitmap(file);
      if (Math.min(img.width, img.height) < 500) { prev.innerHTML = '<p class="note">That photo is quite small. A bigger one (at least 1000 pixels wide) will look much better.</p>'; }
      const s = Math.min(1, 1600 / Math.max(img.width, img.height)), c = document.createElement('canvas');
      c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      photo = c.toDataURL('image/jpeg', 0.86);
      prev.insertAdjacentHTML('afterbegin', `<img src="${photo}" alt="Your photo">`);
    } catch (e) { prev.innerHTML = '<p class="note">We couldn\'t read that photo. Try a JPG.</p>'; }
  });
  f.addEventListener('submit', async ev => {
    ev.preventDefault();
    const d = Object.fromEntries(new FormData(f));
    const stop = t => { msg.textContent = t; return true; };
    if (!nameIn.value.trim() && stop('Which artist or band is this for?')) return;
    if (!photo && !(d.bio || '').trim() && stop('Add a photo, a bio, or both.')) return;
    if ((!(d.name || '').trim() || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(d.email || '')) && stop('Please add your name and email, so we can check with you.')) return;
    if (!d.consent && stop('Please tick the box to confirm you can share this photo and info.')) return;
    const btn = f.querySelector('button[type=submit]'); btn.disabled = true; btn.textContent = 'Sending…'; msg.textContent = '';
    try {
      const r = await fetch('/.netlify/functions/band-submit', {method: 'POST', headers: {'content-type': 'application/json'},
        body: JSON.stringify(Object.assign(d, {slug: slugIn.value, artist: nameIn.value, consent: !!d.consent, photo}))});
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) throw new Error(j.error || 'Something went wrong. Please try again.');
      f.hidden = true;
      $('ybdone').hidden = false;
      window.scrollTo({top: 0, behavior: 'smooth'});
    } catch (e) { msg.textContent = e.message; btn.disabled = false; btn.textContent = 'Send for checking'; }
  });
})();
