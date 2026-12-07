/* ===========================================================================
   Forest Nomad SOP — group filter bar

   Builds itself from whatever groups are on the page, so it needs no list of
   its own and relabels itself when the Hindi/English toggle re-renders.
   The choice is kept in the URL hash, so a refresh or a back from a dish
   page lands on the same filter.
   =========================================================================== */
(function () {
  var app = document.getElementById('app');
  if (!app) return;

  function groupsOf() {
    return Array.prototype.slice
      .call(app.querySelectorAll('.cols .col > div'))
      .filter(function (d) { return d.querySelector('.grp'); });
  }

  function readHash() {
    var m = /^#g(\d+)$/.exec(location.hash || '');
    return m ? parseInt(m[1], 10) : 0;
  }

  var active = readHash();

  function apply() {
    var gs = groupsOf();
    if (active > gs.length) active = 0;

    gs.forEach(function (g, i) {
      g.style.display = (active === 0 || active === i + 1) ? '' : 'none';
    });

    // a column whose groups are all hidden must not keep taking up width
    Array.prototype.forEach.call(app.querySelectorAll('.cols .col'), function (col) {
      var anyVisible = Array.prototype.some.call(col.children, function (c) {
        return c.style.display !== 'none';
      });
      col.style.display = anyVisible ? '' : 'none';
    });

    var cols = app.querySelector('.cols');
    if (cols) cols.classList.toggle('filtered', active !== 0);

    // once a group is chosen the chips step back to a single swipeable row,
    // which on a phone is the difference between the dishes fitting and not
    // a definite height on the page is what lets the dishes share the screen:
    // with height:auto the flex children have nothing to grow into
    document.body.classList.toggle('focused', active !== 0);

    var bar = app.querySelector('.filters');
    if (bar) {
      bar.classList.toggle('compact', active !== 0);
      if (active !== 0) {
        var on = bar.querySelector('.fchip.on');
        if (on && on.scrollIntoView) {
          try { on.scrollIntoView({ inline: 'center', block: 'nearest' }); } catch (e) {}
        }
      } else {
        bar.scrollLeft = 0;
      }
    }

    Array.prototype.forEach.call(app.querySelectorAll('.fchip'), function (c, i) {
      var on = i === active;
      c.classList.toggle('on', on);
      c.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function build() {
    var host = app.querySelector('.filters');
    if (!host) return;
    var gs = groupsOf();
    host.innerHTML = '';

    var labels = ['ALL'].concat(gs.map(function (g) {
      return g.querySelector('.grp').textContent.trim();
    }));

    labels.forEach(function (label, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'fchip';
      var icon = i === 0 ? '\u25A6' : (gs[i - 1].getAttribute('data-icon') || '');
      if (icon) {
        var sp = document.createElement('span');
        sp.className = 'ficon';
        sp.setAttribute('aria-hidden', 'true');
        sp.textContent = icon;
        b.appendChild(sp);
      }
      b.appendChild(document.createTextNode(label));
      // carry the group's own colour so the selected chip matches its buttons
      if (i > 0) {
        var src = gs[i - 1];
        ['--deep', '--edge', '--on'].forEach(function (v) {
          var val = src.style.getPropertyValue(v);
          if (val) b.style.setProperty(v, val);
        });
      }
      b.addEventListener('click', function () {
        active = i;
        try {
          history.replaceState(null, '', i === 0 ? location.pathname : '#g' + i);
        } catch (e) { location.hash = i === 0 ? '' : 'g' + i; }
        apply();
      });
      host.appendChild(b);
    });

    apply();
  }

  // the page runtime replaces #app's children on every render (including a
  // language switch); watching only direct children means build()'s own
  // deeper edits cannot retrigger this
  new MutationObserver(build).observe(app, { childList: true });

  window.addEventListener('hashchange', function () { active = readHash(); apply(); });

  build();
})();
