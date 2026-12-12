/* Market Scanner V2 and Dynamic Watchlist V2 view (Train 1 contract sections 8 and 9; Train 2 contract sections 2 to 3).
 *
 * Observational only: it shows the latest saved market scan, the last scans, the automation status and the dynamic watchlist.
 * Nothing here creates an order, and there is no control that adds, removes or changes anything.
 * Rendering is by text only: createElement and textContent, never markup built from data.
 * The only network use is a GET of the three feed paths, on the first click of the Scanner tab and on Refresh.
 * There is no polling and no timer. Filtering and sorting work on the rows already received and fetch nothing.
 * A V1 feed (no V2 key) renders exactly the Train 1 texts; the V2 keys only add cells, lists and lines.
 */
(function () {
  'use strict';

  var DISCLAIMER = 'Research candidates only: not buy or sell recommendations, not strategy signals and not orders.';
  var OBSERVATIONAL = 'Observational only. Nothing in this view creates an order.';
  var STALE_WARNING = 'This scan is older than 24 hours.';
  var NOT_COMPLETED_WARNING = 'This scan did not complete; no candidates.';
  var EMPTY_MESSAGE = 'No market scan available.';
  var NO_EARLIER = 'No earlier scans.';
  var HISTORY_UNAVAILABLE = 'History unavailable';
  var NOT_SCHEDULED = 'Automation: not scheduled';
  var ALL_SECTORS = 'All sectors';
  var NONE = 'none';
  var NA = 'n/a';

  var INTRADAY_HEAD = ['Rank', 'Symbol', 'Price', 'Gap %', 'Rel. volume', 'Halt', 'Catalyst', 'Earnings'];
  var SWING_HEAD = ['Symbol', 'Price', 'Day change %', '$ volume 20d', 'Halt', 'Catalyst', 'Earnings'];
  var V2_HEAD = ['State', 'Reasons'];

  var built = false;
  var started = false;
  var sequence = 0;
  var last = { feed: {}, watchlist: null, history: undefined };
  var sector = '';
  var sortDir = {};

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

  function makeTable(id, caption) {
    var table = make('table', id, null, 'scanner-table');
    table.appendChild(make('caption', null, caption));
    table.appendChild(document.createElement('thead'));
    table.appendChild(document.createElement('tbody'));
    return table;
  }

  function hide(e, flag) {
    if (e) { e.hidden = !!flag; }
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
    var status = make('p', 'scanner-status', 'Scan status: UNAVAILABLE', 'scanner-status');
    status.setAttribute('aria-live', 'polite');
    r.appendChild(status);
    r.appendChild(make('p', 'scanner-asof', '', 'scanner-asof'));
    r.appendChild(make('p', 'scanner-refreshed', '', 'scanner-refreshed'));
    var warning = make('p', 'scanner-warning', '', 'scanner-warning');
    warning.hidden = true;
    r.appendChild(warning);
    var empty = make('p', 'scanner-empty', '', 'scanner-empty');
    empty.hidden = true;
    r.appendChild(empty);
    var automation = make('p', 'scanner-automation', '', 'scanner-automation');
    automation.hidden = true;
    r.appendChild(automation);
    r.appendChild(make('p', 'scanner-observational', OBSERVATIONAL, 'scanner-observational'));
    r.appendChild(make('p', 'scanner-disclaimer', DISCLAIMER, 'scanner-disclaimer'));

    var filter = make('p', null, null, 'scanner-filter');
    var label = make('label', null, 'Sector ');
    var select = make('select', 'scanner-filter-sector');
    select.addEventListener('change', function () {
      sector = select.value;
      renderTables();
    });
    label.appendChild(select);
    filter.appendChild(label);
    r.appendChild(filter);

    r.appendChild(makeTable('scanner-intraday', 'Intraday candidates'));
    r.appendChild(makeTable('scanner-swing', 'Swing candidates'));
    var inHead = make('h3', 'scanner-ineligible-head', 'Not eligible');
    inHead.hidden = true;
    r.appendChild(inHead);
    var inList = make('ul', 'scanner-ineligible', null, 'scanner-ineligible');
    inList.hidden = true;
    r.appendChild(inList);

    r.appendChild(make('h3', null, 'Dynamic watchlist'));
    var changes = make('p', 'watchlist-changes', '', 'watchlist-changes');
    changes.hidden = true;
    r.appendChild(changes);
    r.appendChild(make('ul', 'dynamic-watchlist', null, 'scanner-watchlist'));

    r.appendChild(make('h3', null, 'Last scans'));
    r.appendChild(make('ul', 'scanner-history', null, 'scanner-history'));
    var note = make('p', 'scanner-history-note', '', 'scanner-history-note');
    note.hidden = true;
    r.appendChild(note);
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

  function reasonsText(list) {
    return Array.isArray(list) && list.length ? list.map(String).join(', ') : NONE;
  }

  function horizonOf(feed, horizon) {
    return feed && feed.horizons ? feed.horizons[horizon] : undefined;
  }

  function candidates(feed, horizon) {
    var h = horizonOf(feed, horizon);
    return h && Array.isArray(h.candidates) ? h.candidates : [];
  }

  function isV2(feed, horizon) {
    var h = horizonOf(feed, horizon);
    return !!(h && Array.isArray(h.ineligible));
  }

  function setHeads(tableId, heads) {
    var thead = document.querySelector('#' + tableId + ' thead');
    if (!thead) { return; }
    while (thead.firstChild) { thead.removeChild(thead.firstChild); }
    var tr = document.createElement('tr');
    heads.forEach(function (h) {
      var th = make('th', null, h);
      th.setAttribute('scope', 'col');
      if (h === 'Symbol') {
        th.className = 'sortable';
        var dir = sortDir[tableId];
        th.setAttribute('aria-sort', dir === 'asc' ? 'ascending' : (dir === 'desc' ? 'descending' : 'none'));
        th.addEventListener('click', function () {
          sortDir[tableId] = sortDir[tableId] === 'asc' ? 'desc' : 'asc';
          renderTables();
        });
      }
      tr.appendChild(th);
    });
    thead.appendChild(tr);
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

  function cellsFor(horizon, c, v2) {
    var cells;
    if (horizon === 'INTRADAY') {
      cells = [text(c.rank), text(c.symbol), fixed(c.price), percent(c.gap_pct), fixed(c.relative_volume_tod),
        flag(c.halt), flag(c.catalyst), flag(c.earnings_proximity)];
    } else {
      cells = [text(c.symbol), fixed(c.price), percent(c.day_change), dollars(c.dollar_volume_20d),
        flag(c.halt), flag(c.catalyst), flag(c.earnings_proximity)];
    }
    if (v2) { cells.push(text(c.state), reasonsText(c.reasons)); }
    return cells;
  }

  function sectorsOf(feed) {
    var seen = {};
    ['INTRADAY', 'SWING'].forEach(function (h) {
      candidates(feed, h).forEach(function (c) {
        if (typeof c.sector === 'string' && c.sector) { seen[c.sector] = true; }
      });
    });
    return Object.keys(seen).sort();
  }

  function renderSectors() {
    var select = document.getElementById('scanner-filter-sector');
    if (!select) { return; }
    var list = sectorsOf(last.feed);
    if (sector && list.indexOf(sector) < 0) { sector = ''; }
    while (select.firstChild) { select.removeChild(select.firstChild); }
    var all = make('option', null, ALL_SECTORS);
    all.value = '';
    select.appendChild(all);
    list.forEach(function (s) {
      var o = make('option', null, s);
      o.value = s;
      select.appendChild(o);
    });
    select.value = sector;
  }

  function renderTables() {
    var feed = last.feed;
    [['INTRADAY', 'scanner-intraday', INTRADAY_HEAD], ['SWING', 'scanner-swing', SWING_HEAD]].forEach(function (t) {
      var horizon = t[0];
      var id = t[1];
      var v2 = isV2(feed, horizon);
      setHeads(id, v2 ? t[2].concat(V2_HEAD) : t[2]);
      var rows = candidates(feed, horizon).map(function (c) {
        return { symbol: text(c.symbol), sector: c.sector, cells: cellsFor(horizon, c, v2) };
      });
      if (sector) { rows = rows.filter(function (r) { return r.sector === sector; }); }
      var dir = sortDir[id];
      if (dir) {
        rows.sort(function (a, b) {
          var order = a.symbol < b.symbol ? -1 : (a.symbol > b.symbol ? 1 : 0);
          return dir === 'desc' ? -order : order;
        });
      }
      fill(id, rows.map(function (r) { return r.cells; }));
    });
  }

  function renderIneligible() {
    var list = document.getElementById('scanner-ineligible');
    if (!list) { return; }
    while (list.firstChild) { list.removeChild(list.firstChild); }
    ['INTRADAY', 'SWING'].forEach(function (h) {
      var hz = horizonOf(last.feed, h);
      var items = hz && Array.isArray(hz.ineligible) ? hz.ineligible : [];
      items.forEach(function (it) {
        list.appendChild(make('li', null, h + ', ' + text(it.symbol) + ', ' + reasonsText(it.reasons)));
      });
    });
    var any = list.firstChild !== null;
    hide(list, !any);
    hide(document.getElementById('scanner-ineligible-head'), !any);
  }

  function renderAutomation() {
    var feed = last.feed;
    var a = feed.automation;
    var line = '';
    if (a === null) {
      line = NOT_SCHEDULED;
    } else if (a !== undefined) {
      line = 'Automation: ' + (a.enabled ? 'enabled' : 'not enabled') + ', last run ' + text(a.last_run_at) + ' (' +
        text(a.last_run_status) + '), next run ' + text(a.next_run_at);
    }
    setNote('scanner-automation', line);
  }

  function dayCount(n) {
    return n + (n === 1 ? ' day' : ' days');
  }

  function entryText(e, v2) {
    var out = text(e.symbol) + ' [' + (Array.isArray(e.sources) ? e.sources.join(', ') : '') + ']';
    if (!v2) { return out; }
    if (Array.isArray(e.horizons) && e.horizons.length) { out += ' | ' + e.horizons.join(', '); }
    if (e.intraday_rank !== null && e.intraday_rank !== undefined) { out += ' | rank ' + e.intraday_rank; }
    if (e.first_seen !== null && e.first_seen !== undefined) {
      out += ' | since ' + e.first_seen;
      if (typeof e.days_listed === 'number') { out += ' (' + dayCount(e.days_listed) + ')'; }
    }
    return out;
  }

  function groupOf(e) {
    var s = Array.isArray(e.sources) ? e.sources : [];
    var manual = s.indexOf('MANUAL') >= 0;
    var scanner = s.indexOf('SCANNER') >= 0;
    if (manual && scanner) { return 0; }
    if (scanner) { return 1; }
    return 2;
  }

  function renderWatchlist() {
    var watchlist = last.watchlist;
    var list = document.getElementById('dynamic-watchlist');
    if (list) {
      while (list.firstChild) { list.removeChild(list.firstChild); }
      var entries = watchlist && Array.isArray(watchlist.entries) ? watchlist.entries : [];
      var v2 = entries.some(function (e) { return e && Object.prototype.hasOwnProperty.call(e, 'first_seen'); });
      var ordered = entries;
      if (v2) {
        ordered = [];
        [0, 1, 2].forEach(function (g) {
          entries.forEach(function (e) { if (groupOf(e) === g) { ordered.push(e); } });
        });
      }
      ordered.forEach(function (e) { list.appendChild(make('li', null, entryText(e, v2))); });
    }
    var c = watchlist ? watchlist.changes : null;
    var line = '';
    if (c && typeof c === 'object') {
      var added = Array.isArray(c.added) && c.added.length ? c.added.map(String).join(', ') : NONE;
      var removed = Array.isArray(c.removed) && c.removed.length ? c.removed.map(String).join(', ') : NONE;
      line = 'Since the previous scan (' + text(c.previous_as_of) + '): added ' + added + '; removed ' + removed;
    }
    setNote('watchlist-changes', line);
  }

  function renderHistory() {
    var h = last.history;
    var list = document.getElementById('scanner-history');
    if (!list) { return; }
    while (list.firstChild) { list.removeChild(list.firstChild); }
    var note = '';
    if (h === null || (h !== undefined && !Array.isArray(h.scans))) {
      note = HISTORY_UNAVAILABLE;
    } else if (h !== undefined) {
      if (!h.scans.length) { note = NO_EARLIER; }
      h.scans.forEach(function (s) {
        list.appendChild(make('li', null, text(s.as_of) + ', ' + text(s.status) + ', ' + text(s.intraday_count) + ' intraday, ' +
          text(s.swing_count) + ' swing'));
      });
    }
    setNote('scanner-history-note', note);
  }

  function render(feed, watchlist, history) {
    if (!built && !build()) { return; }
    feed = feed || {};
    last = { feed: feed, watchlist: watchlist, history: history };
    var status = feed.status || 'UNAVAILABLE';
    var scan = feed.scan;
    setText('scanner-status', 'Scan status: ' + status);
    setText('scanner-asof', scan ? 'As of ' + scan.as_of + ' (' + feed.age_minutes + ' min ago)' : '');
    setNote('scanner-warning', status === 'STALE' ? STALE_WARNING : (status === 'NOT_COMPLETED' ? NOT_COMPLETED_WARNING : ''));
    setNote('scanner-empty', status === 'NO_SCAN' ? EMPTY_MESSAGE : '');
    setText('scanner-observational', OBSERVATIONAL);
    setText('scanner-disclaimer', feed.disclaimer || DISCLAIMER);
    renderSectors();
    renderTables();
    renderIneligible();
    renderAutomation();
    renderWatchlist();
    renderHistory();
  }

  function checked(resp) {
    if (!resp.ok) { throw new Error('bad status'); }
    return resp.json();
  }

  function stamp() {
    setText('scanner-refreshed', 'Last refreshed: ' + new Date().toISOString());
  }

  function load() {
    var mine = ++sequence;
    var latest;
    var list;
    var past;
    try {
      latest = fetch('/api/scanner-feed/latest', { method: 'GET' }).then(checked);
      list = fetch('/api/scanner-feed/watchlist', { method: 'GET' }).then(checked);
      past = fetch('/api/scanner-feed/history', { method: 'GET' }).then(checked).catch(function () { return null; });
    } catch (err) {
      render({ status: 'UNAVAILABLE' }, { entries: [] });
      return;
    }
    Promise.all([latest, list, past]).then(function (all) {
      if (mine === sequence) {
        render(all[0], all[1], all[2]);
        stamp();
      }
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
