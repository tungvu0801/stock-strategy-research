/* Market Scanner V1 and Dynamic Watchlist view (Train 1, contract sections 8 and 9).
 *
 * Observational only: it shows the latest saved market scan and the dynamic watchlist. Nothing here creates an order.
 * Rendering is by text only: createElement and textContent, never markup built from data.
 * The only network use is a GET of the two feed paths, on the first click of the Scanner tab and on Refresh.
 * There is no polling and no timer.
 */
(function () {
  'use strict';

  var DISCLAIMER = 'Research candidates only: not buy or sell recommendations, not strategy signals and not orders.';
  var OBSERVATIONAL = 'Observational only. Nothing in this view creates an order.';
  var STALE_WARNING = 'This scan is older than 24 hours.';
  var NOT_COMPLETED_WARNING = 'This scan did not complete; no candidates.';
  var EMPTY_MESSAGE = 'No market scan available.';
  var NA = 'n/a';

  var INTRADAY_HEAD = ['Rank', 'Symbol', 'Price', 'Gap %', 'Rel. volume', 'Halt', 'Catalyst', 'Earnings'];
  var SWING_HEAD = ['Symbol', 'Price', 'Day change %', '$ volume 20d', 'Halt', 'Catalyst', 'Earnings'];

  var built = false;
  var started = false;
  var sequence = 0;

  function root() {
    return document.getElementById('tab-scanner');
  }

  function make(tag, id, text, cls) {
    var e = document.createElement(tag);
    if (id) { e.id = id; }
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = text; }
    return e;
  }

  function makeTable(id, heads) {
    var table = make('table', id, null, 'scanner-table');
    var thead = document.createElement('thead');
    var tr = document.createElement('tr');
    heads.forEach(function (h) { tr.appendChild(make('th', null, h)); });
    thead.appendChild(tr);
    table.appendChild(thead);
    table.appendChild(document.createElement('tbody'));
    return table;
  }

  function build() {
    var r = root();
    if (!r) { return false; }
    while (r.firstChild) { r.removeChild(r.firstChild); }
    r.classList.add('scanner-view');
    var bar = make('div', null, null, 'scanner-bar');
    bar.appendChild(make('h2', null, 'Market Scanner'));
    var refresh = make('button', 'scanner-refresh', 'Refresh');
    refresh.type = 'button';
    refresh.addEventListener('click', load);
    bar.appendChild(refresh);
    r.appendChild(bar);
    r.appendChild(make('p', 'scanner-status', 'Scan status: UNAVAILABLE', 'scanner-status'));
    r.appendChild(make('p', 'scanner-asof', '', 'scanner-asof'));
    var warning = make('p', 'scanner-warning', '', 'scanner-warning');
    warning.hidden = true;
    r.appendChild(warning);
    var empty = make('p', 'scanner-empty', '', 'scanner-empty');
    empty.hidden = true;
    r.appendChild(empty);
    r.appendChild(make('p', 'scanner-observational', OBSERVATIONAL, 'scanner-observational'));
    r.appendChild(make('p', 'scanner-disclaimer', DISCLAIMER, 'scanner-disclaimer'));
    r.appendChild(make('h3', null, 'Intraday candidates'));
    r.appendChild(makeTable('scanner-intraday', INTRADAY_HEAD));
    r.appendChild(make('h3', null, 'Swing candidates'));
    r.appendChild(makeTable('scanner-swing', SWING_HEAD));
    r.appendChild(make('h3', null, 'Dynamic watchlist'));
    r.appendChild(make('ul', 'dynamic-watchlist', null, 'scanner-watchlist'));
    built = true;
    return true;
  }

  function setText(id, text) {
    var e = document.getElementById(id);
    if (e) { e.textContent = text; }
    return e;
  }

  function setNote(id, text) {
    var e = setText(id, text);
    if (e) { e.hidden = !text; }
  }

  function fixed(v) {
    return typeof v === 'number' && isFinite(v) ? v.toFixed(2) : NA;
  }

  function percent(v) {
    return typeof v === 'number' && isFinite(v) ? v.toFixed(2) + '%' : NA;
  }

  function dollars(v) {
    return typeof v === 'number' && isFinite(v) ? String(Math.round(v)) : NA;
  }

  function flag(v) {
    if (v === true) { return 'TRUE'; }
    if (v === false) { return 'FALSE'; }
    return v === null || v === undefined ? NA : String(v);
  }

  function text(v) {
    return v === null || v === undefined ? NA : String(v);
  }

  function fill(tableId, rows) {
    var body = document.querySelector('#' + tableId + ' tbody');
    if (!body) { return; }
    while (body.firstChild) { body.removeChild(body.firstChild); }
    rows.forEach(function (cells) {
      var tr = document.createElement('tr');
      cells.forEach(function (c) { tr.appendChild(make('td', null, c)); });
      body.appendChild(tr);
    });
  }

  function candidates(feed, horizon) {
    var h = feed && feed.horizons && feed.horizons[horizon];
    return h && Array.isArray(h.candidates) ? h.candidates : [];
  }

  function render(feed, watchlist) {
    if (!built && !build()) { return; }
    feed = feed || {};
    var status = feed.status || 'UNAVAILABLE';
    var scan = feed.scan;
    setText('scanner-status', 'Scan status: ' + status);
    setText('scanner-asof', scan ? 'As of ' + scan.as_of + ' (' + feed.age_minutes + ' min ago)' : '');
    setNote('scanner-warning', status === 'STALE' ? STALE_WARNING : (status === 'NOT_COMPLETED' ? NOT_COMPLETED_WARNING : ''));
    setNote('scanner-empty', status === 'NO_SCAN' ? EMPTY_MESSAGE : '');
    setText('scanner-observational', OBSERVATIONAL);
    setText('scanner-disclaimer', feed.disclaimer || DISCLAIMER);

    fill('scanner-intraday', candidates(feed, 'INTRADAY').map(function (c) {
      return [text(c.rank), text(c.symbol), fixed(c.price), percent(c.gap_pct), fixed(c.relative_volume_tod),
        flag(c.halt), flag(c.catalyst), flag(c.earnings_proximity)];
    }));
    fill('scanner-swing', candidates(feed, 'SWING').map(function (c) {
      return [text(c.symbol), fixed(c.price), percent(c.day_change), dollars(c.dollar_volume_20d),
        flag(c.halt), flag(c.catalyst), flag(c.earnings_proximity)];
    }));

    var list = document.getElementById('dynamic-watchlist');
    if (list) {
      while (list.firstChild) { list.removeChild(list.firstChild); }
      var entries = watchlist && Array.isArray(watchlist.entries) ? watchlist.entries : [];
      entries.forEach(function (e) {
        var sources = Array.isArray(e.sources) ? e.sources.join(', ') : '';
        list.appendChild(make('li', null, text(e.symbol) + ' [' + sources + ']'));
      });
    }
  }

  function checked(resp) {
    if (!resp.ok) { throw new Error('bad status'); }
    return resp.json();
  }

  function load() {
    var mine = ++sequence;
    var latest;
    var list;
    try {
      latest = fetch('/api/scanner-feed/latest', { method: 'GET' }).then(checked);
      list = fetch('/api/scanner-feed/watchlist', { method: 'GET' }).then(checked);
    } catch (err) {
      render({ status: 'UNAVAILABLE' }, { entries: [] });
      return;
    }
    Promise.all([latest, list]).then(function (pair) {
      if (mine === sequence) { render(pair[0], pair[1]); }
    }).catch(function () {
      if (mine === sequence) { render({ status: 'UNAVAILABLE' }, { entries: [] }); }
    });
  }

  document.addEventListener('click', function (ev) {
    var t = ev.target;
    var tab = t && t.closest ? t.closest('[data-tab="scanner"]') : null;
    if (!tab || started) { return; }
    started = true;
    build();
    load();
  });

  window.ScannerView = { render: render };
}());
