/* Data Quality Dashboard (Train 2, contract section 4). Read only.
 *
 * Observational only: it shows the coverage and the check counts of research data builds, and the age of the scanner feed.
 * Nothing here creates an order, and there is no control that adds, removes or changes anything.
 * Rendering is by text only: createElement and textContent, never markup built from data.
 * The only network use is one GET of the data quality path, on the first click of the Data Quality tab and on Refresh.
 * There is no polling and no timer.
 */
(function () {
  'use strict';

  var OBSERVATIONAL = 'Observational only. Nothing in this view creates an order.';
  var DISCLAIMER = 'Data facts only: coverage and check counts of research data builds; no prices, no performance and no advice.';
  var NO_REPORT = 'No data quality report available.';
  var NONE = 'none';
  var NA = 'n/a';
  var HEAD = ['Dataset', 'Source', 'Result', 'Coverage', 'First date', 'Last date', 'Expected days', 'Missing days', 'Stale days', 'Checks'];

  var built = false;
  var started = false;
  var sequence = 0;

  function root() {
    return document.getElementById('tab-dataquality');
  }

  function make(tag, id, text, cls) {
    var e = document.createElement(tag);
    if (id) { e.id = id; }
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = text; }
    return e;
  }

  function build() {
    var r = root();
    if (!r) { return false; }
    while (r.firstChild) { r.removeChild(r.firstChild); }
    r.classList.add('dq-view');
    var bar = make('div', null, null, 'dq-bar');
    bar.appendChild(make('h2', null, 'Data Quality'));
    var refresh = make('button', 'dq-refresh', 'Refresh');
    refresh.type = 'button';
    refresh.addEventListener('click', load);
    bar.appendChild(refresh);
    r.appendChild(bar);
    var status = make('p', 'dq-status', 'Data quality status: UNAVAILABLE', 'dq-status');
    status.setAttribute('aria-live', 'polite');
    r.appendChild(status);
    r.appendChild(make('p', 'dq-asof', '', 'dq-asof'));
    r.appendChild(make('p', 'dq-refreshed', '', 'dq-refreshed'));
    r.appendChild(make('p', 'dq-summary', '', 'dq-summary'));
    var scanner = make('p', 'dq-scanner', '', 'dq-scanner');
    scanner.hidden = true;
    r.appendChild(scanner);
    var empty = make('p', 'dq-empty', '', 'dq-empty');
    empty.hidden = true;
    r.appendChild(empty);
    r.appendChild(make('p', 'dq-observational', OBSERVATIONAL, 'dq-observational'));
    r.appendChild(make('p', 'dq-disclaimer', DISCLAIMER, 'dq-disclaimer'));
    var table = make('table', 'dq-datasets', null, 'dq-table');
    table.appendChild(make('caption', null, 'Datasets'));
    var thead = document.createElement('thead');
    var tr = document.createElement('tr');
    HEAD.forEach(function (h) {
      var th = make('th', null, h);
      th.setAttribute('scope', 'col');
      tr.appendChild(th);
    });
    thead.appendChild(tr);
    table.appendChild(thead);
    table.appendChild(document.createElement('tbody'));
    r.appendChild(table);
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

  function text(v) {
    return v === null || v === undefined ? NA : String(v);
  }

  function count(v) {
    return typeof v === 'number' && isFinite(v) ? String(v) : NA;
  }

  function coverage(v) {
    return typeof v === 'number' && isFinite(v) ? v.toFixed(1) + '%' : NA;
  }

  function checksText(list) {
    if (!Array.isArray(list) || !list.length) { return NONE; }
    return list.map(function (c) { return text(c.id) + ': ' + text(c.status) + ' ' + text(c.count); }).join('; ');
  }

  function render(dq) {
    if (!built && !build()) { return; }
    dq = dq || {};
    var status = dq.status || 'UNAVAILABLE';
    var s = dq.summary || {};
    setText('dq-status', 'Data quality status: ' + status);
    setText('dq-asof', dq.as_of ? 'As of ' + dq.as_of : '');
    setText('dq-summary', 'Summary: ' + (s.pass || 0) + ' pass, ' + (s.warn || 0) + ' warn, ' + (s.fail || 0) + ' fail');
    var f = dq.scanner_feed;
    var line = '';
    if (f && typeof f === 'object') {
      line = 'Scanner feed: ' + text(f.status) + (typeof f.age_minutes === 'number' ? ', ' + f.age_minutes + ' min ago' : '');
    }
    setNote('dq-scanner', line);
    setNote('dq-empty', status === 'NO_REPORT' ? NO_REPORT : '');
    setText('dq-observational', OBSERVATIONAL);
    setText('dq-disclaimer', dq.disclaimer || DISCLAIMER);
    var body = document.querySelector('#dq-datasets tbody');
    if (!body) { return; }
    while (body.firstChild) { body.removeChild(body.firstChild); }
    (Array.isArray(dq.datasets) ? dq.datasets : []).forEach(function (d) {
      var cells = [text(d.name), text(d.source), text(d.result), coverage(d.coverage_pct), text(d.first_date), text(d.last_date),
        count(d.expected_days), count(d.missing_days), count(d.stale_days), checksText(d.checks)];
      var tr = document.createElement('tr');
      cells.forEach(function (c) { tr.appendChild(make('td', null, c)); });
      body.appendChild(tr);
    });
  }

  function checked(resp) {
    if (!resp.ok) { throw new Error('bad status'); }
    return resp.json();
  }

  function load() {
    var mine = ++sequence;
    var request;
    try {
      request = fetch('/api/data-quality/latest', { method: 'GET' }).then(checked);
    } catch (err) {
      render({ status: 'UNAVAILABLE' });
      return;
    }
    request.then(function (dq) {
      if (mine === sequence) {
        render(dq);
        setText('dq-refreshed', 'Last refreshed: ' + new Date().toISOString());
      }
    }).catch(function () {
      if (mine === sequence) { render({ status: 'UNAVAILABLE' }); }
    });
  }

  document.addEventListener('click', function (ev) {
    var t = ev.target;
    var tab = t && t.closest ? t.closest('[data-tab="dataquality"]') : null;
    if (!tab || started) { return; }
    started = true;
    build();
    load();
  });

  window.DataQualityView = { render: render };
}());
