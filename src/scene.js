// Scene pages: city filter, a label's releases (live from Discogs, cached 6 hours), and Heathen Records stock for a roster.
(function () {
  var root = document.body.getAttribute('data-root') || '/';
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var norm = function (s) { return String(s || '').toLowerCase().replace(/^the\s+/, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, ''); };

  // City filter: hides tour and "on the rise" cards that don't play the chosen city.
  document.querySelectorAll('[data-scfilter]').forEach(function (bar) {
    bar.addEventListener('click', function (ev) {
      var b = ev.target.closest('button[data-city]');
      if (!b) return;
      bar.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); });
      var c = b.getAttribute('data-city');
      document.querySelectorAll('[data-cities]').forEach(function (card) {
        card.hidden = !!c && card.getAttribute('data-cities').split('|').indexOf(c) < 0;
      });
      document.querySelectorAll('.sctours,.scrises').forEach(function (g) {
        var any = [].some.call(g.children, function (x) { return !x.hidden; });
        var empty = g.nextElementSibling && g.nextElementSibling.classList.contains('scempty') ? g.nextElementSibling : null;
        if (!any && !empty) { g.insertAdjacentHTML('afterend', '<p class="scnote scempty">Nothing in ' + esc(c) + ' right now.</p>'); }
        if (any && empty) empty.remove();
      });
    });
  });

  // A label's releases from Discogs.
  document.querySelectorAll('.scdisc[data-label]').forEach(function (box) {
    fetch(root + '.netlify/functions/discogs-user?label=' + encodeURIComponent(box.getAttribute('data-label')))
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var rs = (j.releases || []).slice(0, 12);
        if (!rs.length) { box.innerHTML = '<p class="scnote">No releases listed on Discogs yet.</p>'; return; }
        box.innerHTML = rs.map(function (x) {
          return '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + (x.img ? '<img src="' + esc(x.img) + '" alt="" loading="lazy">' : '<i></i>') +
            '<b>' + esc(x.t) + '</b><span>' + esc(x.a) + (x.y ? ' · ' + x.y : '') + '</span></a>';
        }).join('');
      })
      .catch(function () { box.innerHTML = '<p class="scnote">Releases couldn\'t load right now.</p>'; });
  });

  // Records by the roster in stock at Heathen Records.
  var stock = document.querySelectorAll('.scstock[data-roster]');
  if (stock.length) {
    fetch(root + 'data/heathen.json').then(function (r) { return r.json(); }).then(function (rows) {
      stock.forEach(function (box) {
        var names = JSON.parse(box.getAttribute('data-roster') || '[]').map(norm);
        var max = +box.getAttribute('data-max') || 8;
        var seen = {};
        var hits = rows.filter(function (x) {
          var k = norm(x[0]) + '|' + norm(x[1]);
          if (names.indexOf(norm(x[0])) < 0 || seen[k]) return false;
          seen[k] = 1; return true;
        }).slice(0, max);
        if (!hits.length) { box.remove(); return; }
        box.innerHTML = (box.getAttribute('data-title') ? '<h2>' + esc(box.getAttribute('data-title')) + '</h2>' : '') + '<div class="screcs">' + hits.map(function (x) {
          return '<a href="https://heathenrecords.com.au/products/' + esc(x[2]) + '?utm_source=livelouder&utm_medium=referral&utm_campaign=scene" target="_blank" rel="noopener">' +
            (x[3] ? '<img src="' + esc(x[3]) + '" alt="" loading="lazy">' : '<i></i>') + '<b>' + esc(x[1]) + '</b><span>' + esc(x[0]) + '</span><em>In stock at Heathen</em></a>';
        }).join('') + '</div>' + (box.getAttribute('data-title') ? '' : '<p class="scnote">New records from Australian labels, in stock now</p>');
      });
    }).catch(function () { stock.forEach(function (b) { b.remove(); }); });
  }
})();
