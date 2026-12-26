/* Tours page and Artists A–Z: city picker (shared with the rest of the site via window.LL), search and filters. */
document.addEventListener('DOMContentLoaded', function () {
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var root = document.body.dataset.root || '/', cc = document.body.dataset.cc || '', nzHost = /(^|\.)livelouder\.co\.nz$/.test(location.hostname),
    croot = nzHost ? '/' : root + cc, droot = root + cc;   // croot: this country's gig pages
  var getCity = function () { return (window.LL && window.LL.city()) || ''; };
  var setCity = function (c) { if (window.LL) window.LL.setCity(c); };
  // Keep the filter bar just under the site header.
  var top = document.querySelector('.top');
  var setH = function () { if (top) document.documentElement.style.setProperty('--hh', top.offsetHeight + 'px'); };
  setH(); window.addEventListener('resize', setH);
  // The header can change height after load (fonts arriving, the menu wrapping), so keep the bar's offset in step.
  if (top && window.ResizeObserver) new ResizeObserver(setH).observe(top);
  var thisYear = new Date().getFullYear();
  var D = function (s) { return new Date(s + 'T12:00:00'); };
  var dShort = function (s) { return D(s).toLocaleDateString('en-AU', { day: 'numeric', month: 'short' }); };
  var dLong = function (s) { return D(s).toLocaleDateString('en-AU', { weekday: 'short', day: 'numeric', month: 'short' }); };
  var mLabel = function (k, short) {
    if (k === '9999-99') return short ? 'TBA' : 'Dates to be announced';
    var d = new Date(+k.slice(0, 4), +k.slice(5) - 1, 1);
    if (short) return d.toLocaleDateString('en-AU', { month: 'short' }) + (d.getFullYear() !== thisYear ? ' ' + String(d.getFullYear()).slice(2) : '');
    return d.toLocaleDateString('en-AU', { month: 'long', year: 'numeric' });
  };
  var chipGroup = function (el, attr, cb) {
    el.addEventListener('click', function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      el.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); });
      cb(b.dataset[attr] || '', b);
    });
  };

  /* ---------------- Tours ---------------- */
  var tdata = document.getElementById('tourdata');
  if (tdata) {
    var T = JSON.parse(tdata.textContent);
    var list = document.getElementById('tlist'), sel = document.getElementById('tcity'), q = document.getElementById('tq');
    var months = document.getElementById('tmonths'), count = document.getElementById('tcount');
    var genre = '';
    var c0 = getCity();
    if (c0 && [].some.call(sel.options, function (o) { return o.value === c0; })) sel.value = c0;
    var card = function (x, city) {
      var my = city ? x.d.filter(function (r) { return r[1] === city; }) : [];
      var img = x.p ? '<a class="tc2i" href="' + croot + 'artists/' + x.s + '.html" style="background-image:url(&quot;' + esc(x.p) + '&quot;)" aria-hidden="true" tabindex="-1"></a>'
        : '<a class="tc2i tc2n" href="' + croot + 'artists/' + x.s + '.html" aria-hidden="true" tabindex="-1">' + (window.LLPOSTER ? LLPOSTER.big(x.n, x.gs) : '') + '</a>';
      var cs = []; x.d.forEach(function (r) { if (cs.indexOf(r[1]) < 0) cs.push(r[1]); });
      var when, more, btn;
      if (my.length) {
        when = '<b>' + esc(dLong(my[0][0])) + '</b> · ' + esc(my[0][2]) + (my.length > 1 ? ' <span class="tc2x">+' + (my.length - 1) + ' more ' + (my.length === 2 ? 'show' : 'shows') + '</span>' : '');
        var others = cs.filter(function (c) { return c !== city; });
        more = others.length ? 'Also ' + others.slice(0, 3).join(', ') + (others.length > 3 ? ' +' + (others.length - 3) : '') : 'Only ' + city + ' show';
        btn = my[0][3] ? '<a class="tc2btn" href="' + esc(my[0][3]) + '" target="_blank" rel="noopener" data-tk="tickets" data-artist="' + esc(x.n) + '" data-venue="' + esc(my[0][2]) + '" data-city="' + esc(city) + '">Get tickets ↗</a>'
          : '<a class="tc2btn" href="' + croot + 'artists/' + x.s + '.html' + (city ? '?c=' + encodeURIComponent(city) : '') + '#dates">Dates &amp; tickets →</a>';
      } else {
        when = x.d.length ? '<b>' + esc(dShort(x.d[0][0]) + (x.d[x.d.length - 1][0] !== x.d[0][0] ? ' – ' + dShort(x.d[x.d.length - 1][0]) : '')) + '</b>' : '<b>Dates to be announced</b>';
        more = x.d.length ? cs.length + (cs.length === 1 ? ' city: ' : ' cities: ') + cs.slice(0, 3).join(', ') + (cs.length > 3 ? ' +' + (cs.length - 3) : '') : '';
        btn = '<a class="tc2btn" href="' + croot + 'artists/' + x.s + '.html' + (city ? '?c=' + encodeURIComponent(city) : '') + '#dates">Dates &amp; tickets →</a>';
      }
      return '<article class="tc2">' + img + '<div class="tc2b"><h3><a href="' + croot + 'artists/' + x.s + '.html">' + esc(x.n) + '</a></h3><p class="tc2t">' + esc(x.t) +
        '</p><p class="tc2d">' + when + (x.so ? '<span class="tc2so">Sold out</span>' : '') + '</p><p class="tc2m">' + esc(more) + '</p>' + btn + '</div></article>';
    };
    var tjob = 0;
    var render = function () {
      var city = sel.value, text = q.value.trim().toLowerCase(), groups = {}, n = 0;
      T.forEach(function (x) {
        if (genre && x.g !== genre) return;
        var rows = city ? x.d.filter(function (r) { return r[1] === city; }) : x.d;
        if (city && !rows.length) return;
        if (text && (x.n + ' ' + x.t + ' ' + x.d.map(function (r) { return r[1] + ' ' + r[2]; }).join(' ')).toLowerCase().indexOf(text) < 0) return;
        var k = rows.length ? rows[0][0].slice(0, 7) : '9999-99';
        (groups[k] = groups[k] || []).push({ x: x, k: rows.length ? rows[0][0] : '9999' });
        n++;
      });
      var keys = Object.keys(groups).sort();
      // Month headings go in straight away; the cards are filled in a few at a time (one batch per frame),
      // so the page stays tappable while ~200 tour cards are drawn.
      var job = ++tjob, queue = [];
      list.innerHTML = keys.map(function (k) {
        var g = groups[k].sort(function (a, b) { return a.k < b.k ? -1 : a.k > b.k ? 1 : 0; });
        g.forEach(function (o) { queue.push([k, o]); });
        return '<section class="tmon" id="m-' + k + '"><h2>' + mLabel(k) + '</h2><div class="tgrid" data-k="' + k + '"></div></section>';
      }).join('') || '<p class="note">No tours match. Try another city or search.</p>';
      var grids = {}; list.querySelectorAll('.tgrid').forEach(function (el) { grids[el.dataset.k] = el; });
      (function fill() {
        if (job !== tjob) return;
        var batch = queue.splice(0, 24), parts = {};
        batch.forEach(function (it) { (parts[it[0]] = parts[it[0]] || []).push(card(it[1].x, city)); });
        Object.keys(parts).forEach(function (k) { grids[k].insertAdjacentHTML('beforeend', parts[k].join('')); });
        if (queue.length) requestAnimationFrame(fill);
      })();
      months.innerHTML = keys.map(function (k) { return '<button type="button" data-k="' + k + '">' + mLabel(k, true) + '</button>'; }).join('');
      count.textContent = n + (n === 1 ? ' tour' : ' tours') + (city ? ' coming to ' + city : ' coming to ' + (cc ? 'New Zealand' : 'Australia')) + (city ? ' · we’ll remember your city' : '');
    };
    sel.addEventListener('change', function () { setCity(sel.value); render(); });
    var tqt = 0;
    q.addEventListener('input', function () { clearTimeout(tqt); tqt = setTimeout(render, 150); });
    chipGroup(document.getElementById('tgen'), 'g', function (g) { genre = g; render(); });
    months.addEventListener('click', function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      var s = document.getElementById('m-' + b.dataset.k);
      if (s) s.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    render();
  }

  /* ---------------- Artists A–Z ---------------- */
  // The page arrives with only the first few tiles; the rest come from data/az.json and are drawn in batches as you
  // scroll, so the page can be tapped straight away (drawing 2,400 tiles up front froze phones for seconds).
  var azbar = document.getElementById('azbar');
  if (azbar) {
    var aq = document.getElementById('azq'), acount = document.getElementById('azcount'), none = document.getElementById('aznone');
    var list = document.getElementById('azlist'), more = document.getElementById('azmore'), lnav = azbar.querySelector('.azl');
    var soon = azbar.dataset.soon, today = new Date().toISOString().slice(0, 10), mode = '', ag = '', letter = '';
    var nearBtn = azbar.querySelector('[data-f="near"]');
    var nearCity = function () { return getCity() || (window.LL && window.LL.guess()) || ''; };
    if (nearCity()) nearBtn.innerHTML = '<i class=ic-pin aria-hidden=true></i> ' + esc(nearCity()); else nearBtn.hidden = true;
    var fold = function (s) { return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/&/g, 'and').replace(/[^a-z0-9 ]+/g, ''); };
    var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var dsh = function (iso) { var p = iso.split('-'); return (+p[2]) + ' ' + MON[+p[1] - 1]; };
    var R = null, cur = [], shown = 0, lastL = null, grid = null, CHUNK = 48;
    // row: [slug, name, photo, poster style, hue, genre, next date, next city, cities, touring, kind, shows]
    var tile = function (x) {
      var r = x.r, n = r[1].length;
      var pic = r[2] ? '<span class="azp"><img src="' + esc(r[2]) + '" alt="" loading="lazy"></span>'
        : '<span class="azp poster ps ps-' + r[3] + ' pl-' + (n <= 9 ? 's' : n <= 18 ? 'm' : n <= 30 ? 'l' : 'xl') + '" style="--h:' + r[4] + '" aria-hidden="true"><span class="pn">' + esc(r[1]) + '</span><span class="plive">Live</span></span>';
      return '<a class="azt" href="' + croot + 'artists/' + r[0] + '.html"><span class="azw">' + pic + (r[11] > 2 ? '<em>' + r[11] + ' shows</em>' : '') +
        (r[10] === 't' ? '<i class="aztrib">Tribute</i>' : '') + '</span><b>' + esc(r[1]) + '</b><small>' + (r[6] ? 'Next: ' + dsh(r[6]) + ' · ' + esc(r[7]) : 'No dates yet') + '</small></a>';
    };
    var draw = function () {
      var end = Math.min(cur.length, shown + CHUNK), html = '';
      var flush = function () { if (html && grid) grid.insertAdjacentHTML('beforeend', html); html = ''; };
      for (var i = shown; i < end; i++) {
        var x = cur[i];
        if (x.L !== lastL) {
          flush();
          var sec = document.createElement('section'); sec.className = 'azsec';
          sec.innerHTML = '<h2>' + esc(x.L) + '</h2><div class="azg"></div>';
          list.appendChild(sec); grid = sec.lastChild; lastL = x.L;
        }
        html += tile(x);
      }
      flush(); shown = end;
    };
    var apply = function () {
      if (!R) return;
      var text = fold(aq.value.trim()), city = nearCity();
      cur = R.filter(function (x) {
        if (letter && x.L !== letter) return false;
        if (text && x.n.indexOf(text) < 0) return false;
        if (mode === 'soon' && !(x.r[6] && x.r[6] >= today && x.r[6] <= soon)) return false;
        if (mode === 'tour' && !x.r[9]) return false;
        if (mode === 'trib' && x.r[10] !== 't') return false;
        if (mode === 'near' && !(city && x.c.indexOf('|' + city + '|') >= 0)) return false;
        if (ag && x.r[5] !== ag) return false;
        return true;
      });
      list.innerHTML = ''; shown = 0; lastL = null; grid = null;
      draw(); pump();
      var n = cur.length;
      acount.textContent = n.toLocaleString() + (n === 1 ? ' artist' : ' artists') + (letter ? ' starting with ' + letter : '') + (mode === 'near' && city ? ' playing ' + city : '');
      none.hidden = n > 0;
      showFol();
    };
    // Keep drawing batches while the end of the list is near the screen (one batch per frame, so taps still get through).
    var pumping = false;
    var pump = function () {
      if (pumping) return; pumping = true;
      requestAnimationFrame(function step() {
        if (R && shown < cur.length && more.getBoundingClientRect().top < innerHeight + 1500) { draw(); requestAnimationFrame(step); }
        else pumping = false;
      });
    };
    window.addEventListener('scroll', pump, { passive: true });
    fetch(droot + 'data/az.json').then(function (r) { return r.json(); }).then(function (d) {
      R = []; var k = 0;
      d.order.forEach(function (L, li) { for (var m = 0; m < d.n[li]; m++, k++) { var r = d.rows[k]; R.push({ r: r, L: L, n: fold(r[1]), c: '|' + r[8] + '|' }); } });
      apply();
    });
    // Letters: show just that letter (the links also work without the script, as plain list pages).
    lnav.addEventListener('click', function (ev) {
      var a = ev.target.closest('a[data-l]'); if (!a || !R) return;
      ev.preventDefault();
      letter = a.dataset.l;
      lnav.querySelectorAll('a').forEach(function (x) { x.classList.toggle('on', x === a); });
      apply();
      var y = acount.getBoundingClientRect().top + window.pageYOffset - (azbar.offsetHeight + (parseInt(getComputedStyle(document.documentElement).getPropertyValue('--hh')) || 60) + 10);
      if (window.pageYOffset > y) window.scrollTo(0, y);
    });

    // Artists with no Australian dates yet (no gigs, but a page): searchable here, with a Follow button.
    var folBox = document.getElementById('azfol'), fol = null, folWant = '';
    function showFol() {
      var text = fold(aq.value.trim());
      if (text.length < 2 || mode || ag || letter || !folBox || cc) { if (folBox) folBox.hidden = true; return; }
      if (!fol) {
        folWant = text;
        if (fol === null) { fol = false; fetch(root + 'data/followable.json').then(function (r) { return r.json(); }).catch(function () { return []; })
          .then(function (j) { fol = j.map(function (r) { return { n: r[0], s: r[1], f: fold(r[0]) }; }); if (folWant) showFol(); }); }
        return;
      }
      var hits = fol.filter(function (x) { return x.f.indexOf(text) >= 0; });
      hits.sort(function (a, b) { return (b.f.indexOf(text) === 0) - (a.f.indexOf(text) === 0); });
      hits = hits.slice(0, 24);
      if (!hits.length) { folBox.hidden = true; return; }
      folBox.innerHTML = '<h2>No dates yet</h2><p class="note">Follow them and we\'ll tell you as soon as they announce Australian dates.</p><div class="folg">' +
        hits.map(function (x) {
          return '<div class="folt"><a href="' + root + 'artists/' + esc(x.s) + '.html">' + (window.LLPOSTER ? LLPOSTER.big(x.n, '') : '') + '<b>' + esc(x.n) + '</b></a>' +
            '<button class="saveartist" type="button" data-artist="' + esc(x.s) + '" data-name="' + esc(x.n) + '" aria-pressed="false"><span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Follow</button></div>';
        }).join('') + '</div>';
      folBox.hidden = false; none.hidden = true;
      acount.innerHTML = esc(acount.textContent) + ' · <a href="#azfol">' + hits.length + (hits.length === 24 ? '+' : '') + ' with no dates yet ↓</a>';
      if (window.MY && MY.paint) MY.paint();
    }
    azbar.querySelector('#azf').addEventListener('click', function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      azbar.querySelectorAll('#azf button').forEach(function (x) { x.classList.toggle('on', x === b); });
      mode = b.dataset.f || ''; ag = b.dataset.g || '';
      if (b.dataset.g) mode = '';
      apply();
    });
    var tmr = 0;
    aq.addEventListener('input', function () { clearTimeout(tmr); tmr = setTimeout(apply, 150); });
  }
});
