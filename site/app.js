// Search, filters and date range for the editorials list.
// State lives in the address bar, so every view can be bookmarked or shared.

(function () {
  "use strict";

  var DAYS = 7; // days shown at first, and added by "Show more"
  var state = { q: "", pubs: new Set(), from: "", to: "", days: DAYS };
  var manifest = null;
  var pubs = {};
  var order = {};
  var records = [];
  var loading = false;

  var el = {
    toggle: document.getElementById("toggle"),
    form: document.getElementById("filters"),
    q: document.getElementById("q"),
    from: document.getElementById("from"),
    to: document.getElementById("to"),
    clear: document.getElementById("clear"),
    pubs: document.getElementById("pubs"),
    summary: document.getElementById("summary"),
    results: document.getElementById("results"),
    more: document.getElementById("more"),
  };

  var heading = new Intl.DateTimeFormat("en-GB", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  });

  function fold(text) {
    return (text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  function daysBefore(text, n) {
    var d = new Date(text + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() - n);
    return d.toISOString().slice(0, 10);
  }

  function validDate(text) {
    return /^\d{4}-\d{2}-\d{2}$/.test(text || "") ? text : "";
  }

  function pubsOf(country) {
    return manifest.pubs.filter(function (p) { return p.country === country; })
      .map(function (p) { return p.key; });
  }

  function filtering() {
    return Boolean(state.q || state.from || state.to || state.pubs.size);
  }

  // Address bar -------------------------------------------------------------

  function readURL() {
    var params = new URLSearchParams(location.search);
    state.q = params.get("q") || "";
    state.from = validDate(params.get("from"));
    state.to = validDate(params.get("to"));
    state.pubs = new Set();
    (params.get("country") || "").split(",").forEach(function (c) {
      pubsOf(c).forEach(function (k) { state.pubs.add(k); });
    });
    (params.get("pub") || "").split(",").forEach(function (k) {
      if (pubs[k]) state.pubs.add(k);
    });
  }

  function writeURL() {
    var params = new URLSearchParams();
    if (state.q) params.set("q", state.q);
    var countries = [];
    var single = [];
    var left = new Set(state.pubs);
    manifest.countries.forEach(function (c) {
      var keys = pubsOf(c.key);
      if (keys.length && keys.every(function (k) { return left.has(k); })) {
        countries.push(c.key);
        keys.forEach(function (k) { left.delete(k); });
      }
    });
    left.forEach(function (k) { single.push(k); });
    if (countries.length) params.set("country", countries.join(","));
    if (single.length) params.set("pub", single.join(","));
    if (state.from) params.set("from", state.from);
    if (state.to) params.set("to", state.to);
    var query = params.toString().replace(/%2C/g, ",");
    history.replaceState(null, "", query ? "?" + query : location.pathname);
  }

  // Filter controls -----------------------------------------------------------

  function chip(label, cls, onClick) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "chip " + cls;
    b.textContent = label;
    b.addEventListener("click", onClick);
    return b;
  }

  function setOpen(open) {
    el.form.hidden = !open;
    el.toggle.setAttribute("aria-expanded", open ? "true" : "false");
    el.toggle.textContent = open ? "Hide search and filters" : "Search and filter";
    if (open && !state.q) el.q.focus();
  }

  function buildControls() {
    manifest.countries.forEach(function (c) {
      var group = document.createElement("div");
      group.className = "group";
      var keys = pubsOf(c.key);
      var countryChip = chip(c.name, "country", function () {
        var all = keys.every(function (k) { return state.pubs.has(k); });
        keys.forEach(function (k) { all ? state.pubs.delete(k) : state.pubs.add(k); });
        changed();
      });
      countryChip.dataset.country = c.key;
      group.appendChild(countryChip);
      keys.forEach(function (k) {
        var p = chip(pubs[k].name, "pubchip", function () {
          state.pubs.has(k) ? state.pubs.delete(k) : state.pubs.add(k);
          changed();
        });
        p.dataset.pub = k;
        group.appendChild(p);
      });
      el.pubs.appendChild(group);
    });

    var timer = null;
    el.q.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { state.q = el.q.value.trim(); changed(); }, 150);
    });
    // Picking one end of the range fills the other when it is empty or would
    // be out of order, so a single day takes one pick.
    el.from.addEventListener("change", function () {
      state.from = validDate(el.from.value);
      if (state.from && (!state.to || state.to < state.from)) state.to = state.from;
      changed();
    });
    el.to.addEventListener("change", function () {
      state.to = validDate(el.to.value);
      if (state.to && (!state.from || state.from > state.to)) state.from = state.to;
      changed();
    });
    el.clear.addEventListener("click", clearAll);
    el.more.addEventListener("click", showMore);
    el.form.addEventListener("submit", function (e) { e.preventDefault(); });
    el.toggle.addEventListener("click", function () { setOpen(el.form.hidden); render(); });
    el.toggle.hidden = false;
    setOpen(filtering());
  }

  function clearAll() {
    state.q = ""; state.from = ""; state.to = ""; state.pubs = new Set();
    changed();
  }

  function syncControls() {
    if (el.q.value.trim() !== state.q) el.q.value = state.q;
    el.from.value = state.from;
    el.to.value = state.to;
    el.pubs.querySelectorAll("[data-pub]").forEach(function (b) {
      b.setAttribute("aria-pressed", state.pubs.has(b.dataset.pub) ? "true" : "false");
    });
    el.pubs.querySelectorAll("[data-country]").forEach(function (b) {
      var keys = pubsOf(b.dataset.country);
      var on = keys.filter(function (k) { return state.pubs.has(k); }).length;
      b.setAttribute("aria-pressed", on === 0 ? "false" : on === keys.length ? "true" : "mixed");
    });
  }

  function changed() {
    state.days = DAYS;
    writeURL();
    syncControls();
    render();
  }

  // Data ----------------------------------------------------------------------

  function loadYear(year) {
    return fetch("data/" + year + ".json?v=" + encodeURIComponent(manifest.generated))
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (list) {
        list.forEach(function (r) { r.hay = fold(r.title + " " + r.dek); });
        records = records.concat(list);
        // Newest day first; within a day, outlets in a fixed order, each
        // outlet's editorials together, earliest first.
        records.sort(function (a, b) {
          if (a.date !== b.date) return a.date < b.date ? 1 : -1;
          if (a.pub !== b.pub) return order[a.pub] - order[b.pub];
          return a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0;
        });
      });
  }

  // Rendering -----------------------------------------------------------------

  function matches(r, terms) {
    if (state.pubs.size && !state.pubs.has(r.pub)) return false;
    if (state.from && r.date < state.from) return false;
    if (state.to && r.date > state.to) return false;
    for (var i = 0; i < terms.length; i++) {
      if (r.hay.indexOf(terms[i]) === -1) return false;
    }
    return true;
  }

  function found() {
    var terms = fold(state.q).split(/\s+/).filter(Boolean);
    return records.filter(function (r) { return matches(r, terms); });
  }

  // Everything from the newest matching day back `days` days.
  function visible(list, days) {
    if (!list.length) return list;
    var oldest = daysBefore(list[0].date, days - 1);
    return list.filter(function (r) { return r.date >= oldest; });
  }

  function showMore() {
    var list = found();
    var before = visible(list, state.days).length;
    // Skip empty weeks, so each click adds something.
    do { state.days += DAYS; } while (visible(list, state.days).length === before && before < list.length);
    render();
  }

  function feedForView() {
    if (state.q || state.from || state.to) return null;
    if (state.pubs.size === 0) return { href: "feed.xml", label: "RSS" };
    if (state.pubs.size === 1) {
      var key = state.pubs.values().next().value;
      return { href: "feeds/" + key + ".xml", label: "RSS for " + pubs[key].name };
    }
    for (var i = 0; i < manifest.countries.length; i++) {
      var c = manifest.countries[i];
      var keys = pubsOf(c.key);
      if (keys.length === state.pubs.size && keys.every(function (k) { return state.pubs.has(k); })) {
        return { href: "feeds/" + c.key + ".xml", label: "RSS for " + c.name };
      }
    }
    return null;
  }

  // One block per outlet per day: the name once, then its editorials.
  function outlet(key) {
    var p = pubs[key];
    var box = document.createElement("div");
    box.className = "outlet";
    var name = document.createElement("a");
    name.className = "pub";
    name.href = "?pub=" + key;
    name.title = "Only " + p.name;
    name.textContent = p.name;
    name.addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return; // new tab
      e.preventDefault();
      state.pubs = new Set([key]);
      changed();
      el.summary.scrollIntoView({ block: "nearest" });
    });
    box.appendChild(name);
    box.appendChild(document.createElement("ol"));
    return box;
  }

  function item(r) {
    var p = pubs[r.pub];
    var li = document.createElement("li");
    li.className = "item";
    var a = document.createElement("a");
    a.className = "headline";
    a.href = /^https?:\/\//.test(r.url) ? r.url : "#";
    a.lang = p.lang;
    a.textContent = r.title;
    li.appendChild(a);
    if (r.dek) {
      var dek = document.createElement("p");
      dek.className = "dek";
      dek.lang = p.lang;
      dek.textContent = r.dek;
      li.appendChild(dek);
    }
    return li;
  }

  function summaryText(all, shown) {
    var count = all.length.toLocaleString("en-GB") + (all.length === 1 ? " editorial" : " editorials");
    var span = shown.length ? "the last " + state.days + " days" : "";
    if (filtering()) {
      if (!all.length) return loading ? "Searching the archive…" : "No matches";
      return count + (all.length === 1 ? " matches" : " match") + (all.length > shown.length ? ", showing " + span : "");
    }
    return "The last " + state.days + " days";
  }

  function render() {
    var all = found();
    var shown = visible(all, state.days);

    var frag = document.createDocumentFragment();
    var section = null;
    var box = null;
    var currentDay = "";
    var currentPub = "";
    shown.forEach(function (r) {
      if (r.date !== currentDay) {
        currentDay = r.date;
        currentPub = "";
        section = document.createElement("section");
        section.className = "day";
        var h = document.createElement("h2");
        h.textContent = heading.format(new Date(r.date + "T00:00:00Z"));
        section.appendChild(h);
        frag.appendChild(section);
      }
      if (r.pub !== currentPub) {
        currentPub = r.pub;
        box = outlet(r.pub);
        section.appendChild(box);
      }
      box.lastChild.appendChild(item(r));
    });
    el.results.replaceChildren(frag);
    if (!all.length) {
      var empty = document.createElement("p");
      empty.className = "empty";
      empty.textContent = loading ? "Searching the archive…" : "No editorials match these filters.";
      el.results.appendChild(empty);
    }

    el.summary.replaceChildren(document.createTextNode(summaryText(all, shown)));
    var feed = feedForView();
    if (feed) {
      el.summary.appendChild(document.createTextNode(" · "));
      var link = document.createElement("a");
      link.href = feed.href;
      link.textContent = feed.label;
      el.summary.appendChild(link);
    }
    if (filtering() && el.form.hidden) {
      el.summary.appendChild(document.createTextNode(" · "));
      var clear = document.createElement("button");
      clear.type = "button";
      clear.className = "link";
      clear.textContent = "Clear filters";
      clear.addEventListener("click", clearAll);
      el.summary.appendChild(clear);
    }
    el.more.hidden = shown.length >= all.length;
  }

  // Start -----------------------------------------------------------------------

  fetch("data/manifest.json", { cache: "no-store" })
    .then(function (r) { return r.json(); })
    .then(function (m) {
      manifest = m;
      m.pubs.forEach(function (p, n) { pubs[p.key] = p; order[p.key] = n; });
      readURL();
      buildControls();
      syncControls();
      var years = m.years.map(function (y) { return y.year; });
      if (!years.length) { render(); return; }
      loading = years.length > 1;
      return loadYear(years[0]).then(function () {
        render();
        return years.slice(1).reduce(function (chain, year) {
          return chain.then(function () { return loadYear(year); }).then(render);
        }, Promise.resolve());
      }).then(function () { loading = false; render(); });
    })
    .catch(function (err) {
      el.summary.textContent = "Could not load the archive (" + err.message + "). The latest editorials are listed below.";
    });
})();
