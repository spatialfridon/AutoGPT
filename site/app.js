/*
 * capF map page. Built from docs/design/capf-map.md and docs/design/handoff.md.
 * Reads data/alerts.geojson and data/status.json. No API keys, no cookies,
 * no tracking. Colours and sizes come from tokens.css, never from this file.
 */
(function () {
  "use strict";

  var CFG = window.CAPF_CONFIG || {};
  var BASE = CFG.assetBase || "";
  var SPRITE = BASE + "assets/icons/sprite.svg";
  var STYLE_URL = "https://tiles.openfreemap.org/styles/dark";
  var SEARCH_URL = "https://nominatim.openstreetmap.org/search";
  var WMO_REGISTER = "https://alertingauthority.wmo.int/";
  var SEVERITIES = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"];
  var ICONS = {
    Extreme: "octagon-alert", Severe: "triangle-alert", Moderate: "circle-alert",
    Minor: "info", Unknown: "circle-help"
  };
  var STALE_MINUTES = 120;
  var WORLD = { center: [12, 22], zoom: 1.6 };

  var el = function (id) { return document.getElementById(id); };
  var state = {
    features: [], status: null, byId: {}, sev: {}, event: "", country: "",
    markers: [], lastCountry: "", list: null, opener: null, ready: false
  };

  // Helpers -----------------------------------------------------------------
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(value) {
    try {
      var u = new URL(String(value), window.location.href);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch (e) {
      return "";
    }
  }

  function token(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  // A size token in pixels (tokens.css holds "320px" or a bare number).
  function px(name) { return parseFloat(token(name)) || 0; }

  function sevKey(s) { return SEVERITIES.indexOf(s) >= 0 ? s : "Unknown"; }
  function sevRank(s) { return SEVERITIES.indexOf(sevKey(s)); }

  function icon(name, size, cls) {
    return '<svg class="icon icon-' + (size || "sm") + (cls ? " " + cls : "") +
      '" aria-hidden="true"><use href="' + SPRITE + "#i-" + name + '"></use></svg>';
  }

  function fmtTime(iso) {
    if (!iso) return "Not given";
    var d = new Date(iso);
    if (isNaN(d)) return esc(iso);
    return d.toLocaleString("en-GB", {
      weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit", timeZoneName: "short"
    });
  }

  function relTime(iso) {
    var mins = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
    if (!isFinite(mins)) return "";
    var abs = Math.abs(mins);
    var text = abs < 1 ? "now" : abs < 60 ? abs + " min" : abs < 2880 ? Math.round(abs / 60) + " h" :
      Math.round(abs / 1440) + " days";
    if (text === "now") return "just now";
    return mins > 0 ? "in " + text : text + " ago";
  }

  function plural(n, one, many) { return n.toLocaleString("en-GB") + " " + (n === 1 ? one : many); }

  function languageName(code) {
    try {
      return new Intl.DisplayNames(["en"], { type: "language" }).of(code);
    } catch (e) {
      return code;
    }
  }

  function isEnglish(p) { return !p.language || /^en\b/i.test(p.language); }

  // Map ---------------------------------------------------------------------
  var map;
  var fellBack = false;

  function rasterStyle() {
    return {
      version: 8,
      sources: {
        osm: {
          type: "raster",
          tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
          tileSize: 256,
          maxzoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        }
      },
      layers: [
        { id: "background", type: "background", paint: { "background-color": token("--color-bg") } },
        {
          id: "osm", type: "raster", source: "osm",
          // Inverted and desaturated: the dark fallback when the vector basemap is down.
          paint: {
            "raster-brightness-min": 1, "raster-brightness-max": 0.08,
            "raster-saturation": -0.8, "raster-hue-rotate": 180, "raster-contrast": -0.1
          }
        }
      ]
    };
  }

  function englishLabels() {
    // Place labels in English where OpenStreetMap has an English name, else Latin script.
    var field = ["coalesce", ["get", "name:en"], ["get", "name_en"], ["get", "name:latin"], ["get", "name"]];
    map.getStyle().layers.forEach(function (layer) {
      if (layer.type !== "symbol" || !layer.layout || !layer.layout["text-field"]) return;
      if (JSON.stringify(layer.layout["text-field"]).indexOf("name") === -1) return;
      map.setLayoutProperty(layer.id, "text-field", field);
    });
  }

  function colourExpr() {
    var e = ["match", ["get", "severity"]];
    SEVERITIES.forEach(function (s) { e.push(s, token("--sev-" + s.toLowerCase())); });
    e.push(token("--sev-unknown"));
    return e;
  }

  function widthExpr(extra) {
    var e = ["match", ["get", "severity"]];
    SEVERITIES.forEach(function (s) {
      e.push(s, (parseFloat(token("--map-line-" + s.toLowerCase())) || 1) + (extra || 0));
    });
    e.push(1 + (extra || 0));
    return e;
  }

  function firstSymbolLayer() {
    var layers = map.getStyle().layers;
    for (var i = 0; i < layers.length; i++) if (layers[i].type === "symbol") return layers[i].id;
    return undefined;
  }

  function addAlertLayers() {
    if (map.getSource("alerts")) return;
    var before = firstSymbolLayer();
    map.addSource("alerts", { type: "geojson", data: { type: "FeatureCollection", features: [] }, promoteId: "id" });
    map.addLayer({
      id: "alert-fill", type: "fill", source: "alerts",
      paint: {
        "fill-color": colourExpr(),
        "fill-opacity": ["case", ["boolean", ["feature-state", "selected"], false],
          parseFloat(token("--map-fill-opacity-selected")), parseFloat(token("--map-fill-opacity"))]
      }
    }, before);
    map.addLayer({
      id: "alert-line", type: "line", source: "alerts",
      layout: { "line-join": "round" },
      paint: {
        "line-color": colourExpr(),
        "line-width": ["case", ["boolean", ["feature-state", "selected"], false],
          widthExpr(parseFloat(token("--map-line-selected-extra")) || 2),
          ["case", ["boolean", ["feature-state", "hover"], false], widthExpr(1), widthExpr(0)]]
      }
    }, before);
    render();
  }

  function initMap() {
    try {
      map = new maplibregl.Map({
        container: "map",
        style: CFG.style || STYLE_URL,
        center: WORLD.center,
        zoom: WORLD.zoom,
        minZoom: 1,
        maxZoom: 14,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        attributionControl: { compact: true }
      });
    } catch (e) {
      console.error(e);
      setState("error", "The map cannot be shown in this browser",
        "Your browser does not support the map drawing (WebGL). Try another browser or device.", null);
      return false;
    }
    map.touchZoomRotate.disableRotation();
    map.keyboard.enable();

    map.on("error", function (e) {
      // Only a failed style or source request, not one missing tile.
      if (e && e.tile) return;
      if (!map.isStyleLoaded() && !fellBack) {
        console.error("Basemap failed, using the fallback tiles.", e && e.error);
        fellBack = true;
        map.setStyle(rasterStyle());
      }
    });
    map.on("style.load", function () {
      if (!fellBack) englishLabels();
      addAlertLayers();
    });

    var hovered = null;
    map.on("mousemove", "alert-fill", function (e) {
      map.getCanvas().style.cursor = "pointer";
      var id = e.features[0] && e.features[0].id;
      if (hovered !== id) {
        if (hovered != null) map.setFeatureState({ source: "alerts", id: hovered }, { hover: false });
        hovered = id;
        if (id != null) map.setFeatureState({ source: "alerts", id: id }, { hover: true });
      }
    });
    map.on("mouseleave", "alert-fill", function () {
      map.getCanvas().style.cursor = "";
      if (hovered != null) map.setFeatureState({ source: "alerts", id: hovered }, { hover: false });
      hovered = null;
    });
    map.on("click", "alert-fill", function (e) {
      var seen = {};
      var items = [];
      e.features.forEach(function (f) {
        if (!seen[f.id] && state.byId[f.id]) { seen[f.id] = true; items.push(state.byId[f.id]); }
      });
      if (!items.length) return;
      items.sort(bySeverity);
      if (items.length === 1) openAlert(items[0]);
      else openList(plural(items.length, "alert", "alerts") + " here", items);
    });
    map.on("moveend", checkEmptyView);

    el("zoom-in").addEventListener("click", function () { map.zoomIn(); });
    el("zoom-out").addEventListener("click", function () { map.zoomOut(); });
    return true;
  }

  // Data, filters and drawing --------------------------------------------------
  function bySeverity(a, b) { return sevRank(a.properties.severity) - sevRank(b.properties.severity); }

  function counts(key) {
    var c = {};
    state.features.forEach(function (f) {
      var v = f.properties[key] || "";
      if (v) c[v] = (c[v] || 0) + 1;
    });
    return c;
  }

  function anySeverity() {
    return Object.keys(state.sev).some(function (k) { return state.sev[k]; });
  }

  function matches(f) {
    var p = f.properties;
    return (!anySeverity() || state.sev[sevKey(p.severity)]) &&
      (!state.event || p.event === state.event) &&
      (!state.country || p.country_code === state.country);
  }

  function countriesOf(list) {
    var set = {};
    list.forEach(function (f) { set[f.properties.country_code] = true; });
    return Object.keys(set).length;
  }

  function buildFilters() {
    var sev = counts("severity");
    var chips = el("f-severity-chips");
    chips.textContent = "";
    SEVERITIES.forEach(function (s) {
      if (!sev[s]) return;
      var b = document.createElement("button");
      b.type = "button";
      b.className = "chip sev-" + s;
      b.setAttribute("aria-pressed", "false");
      b.dataset.sev = s;
      b.innerHTML = icon(ICONS[s]) + '<span class="chip-label">' + s + '</span> <span class="count">' +
        sev[s].toLocaleString("en-GB") + "</span>" + icon("check", "sm", "check");
      b.addEventListener("click", function () {
        state.sev[s] = !state.sev[s];
        b.setAttribute("aria-pressed", state.sev[s] ? "true" : "false");
        render();
      });
      chips.appendChild(b);
    });
    fill(el("f-event"), Object.keys(counts("event"))
      .sort(function (a, b) { return counts("event")[b] - counts("event")[a] || a.localeCompare(b); }));
    var names = {};
    state.features.forEach(function (f) { names[f.properties.country_code] = f.properties.country; });
    state.names = names;
    var cc = counts("country_code");
    var sel = el("f-country");
    sel.length = 1;
    Object.keys(cc).sort(function (a, b) { return String(names[a]).localeCompare(String(names[b])); })
      .forEach(function (k) { sel.add(new Option((names[k] || k) + " (" + cc[k] + ")", k)); });
  }

  function fill(select, keys) {
    var c = counts("event");
    select.length = 1;
    keys.forEach(function (k) { select.add(new Option(k + " (" + c[k] + ")", k)); });
  }

  function filterSummary() {
    var sev = SEVERITIES.filter(function (s) { return state.sev[s]; });
    el("fb-severity").textContent = sev.length ? sev.join(", ") : "All";
    el("fb-event").textContent = state.event || "All";
    el("fb-country").textContent = state.country ? (state.names[state.country] || state.country) : "All";
    var n = (sev.length ? 1 : 0) + (state.event ? 1 : 0) + (state.country ? 1 : 0);
    var badge = el("filter-count");
    badge.textContent = n;
    badge.hidden = n === 0;
    document.querySelectorAll(".filter-btn").forEach(function (b) {
      var key = b.dataset.filter;
      b.classList.toggle("is-active", key === "severity" ? sev.length > 0 : !!state[key]);
    });
  }

  function render() {
    if (!state.ready) return;
    var shown = state.features.filter(matches);
    var shaped = shown.filter(function (f) { return f.properties.area_shape; });
    shaped.sort(function (a, b) { return bySeverity(b, a); }); // least severe first, Extreme on top
    if (map && map.getSource("alerts")) {
      map.getSource("alerts").setData({ type: "FeatureCollection", features: shaped });
    }
    drawCountryMarkers(shown.filter(function (f) { return !f.properties.area_shape; }));

    var total = state.features.length;
    el("result-line").textContent = "Showing " + shown.length.toLocaleString("en-GB") + " of " +
      plural(total, "alert", "alerts") + " in " + plural(countriesOf(shown), "country", "countries") + ".";
    el("f-done").textContent = "Show " + plural(shown.length, "alert", "alerts");
    filterSummary();

    if (!total) {
      setState("empty", "No active alerts right now",
        "No official alert from the last 24 hours is in force. Checked " + relTime(state.status.generated) + ".", null);
    } else if (!shown.length) {
      setState("empty", "No alerts match these filters", "Try another severity, hazard type or country.",
        { label: "Clear filters", run: clearFilters });
    } else {
      setState(null);
    }
  }

  function drawCountryMarkers(list) {
    state.markers.forEach(function (m) { m.remove(); });
    state.markers = [];
    if (!map) return;
    var groups = {};
    list.forEach(function (f) { (groups[f.properties.country_code] = groups[f.properties.country_code] || []).push(f); });
    Object.keys(groups).forEach(function (k) {
      var items = groups[k].slice().sort(bySeverity);
      var top = sevKey(items[0].properties.severity);
      var b = document.createElement("button");
      b.type = "button";
      b.className = "country-pin sev-" + top;
      b.textContent = items.length;
      b.setAttribute("aria-label", items[0].properties.country + ": " +
        plural(items.length, "alert", "alerts") + " without an area shape, most severe " + top);
      b.addEventListener("click", function (ev) {
        ev.stopPropagation();
        openList(items[0].properties.country + ": " + plural(items.length, "alert", "alerts"), items,
          "These alerts name their areas by code or text only, so they are shown at the centre of the country.");
      });
      var c = items[0].geometry.coordinates;
      state.markers.push(new maplibregl.Marker({ element: b }).setLngLat(c).addTo(map));
    });
  }

  function clearFilters() {
    state.sev = {};
    state.event = "";
    state.country = "";
    el("f-event").value = "";
    el("f-country").value = "";
    document.querySelectorAll("#f-severity-chips .chip").forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
    render();
  }

  // Header figures ----------------------------------------------------------------
  function updateFigures() {
    var total = state.features.length;
    el("s-alerts").textContent = total.toLocaleString("en-GB");
    el("s-countries").textContent = countriesOf(state.features).toLocaleString("en-GB");
    var gen = state.status && state.status.generated;
    var fresh = el("s-fresh");
    fresh.className = "fig fresh";
    if (!gen) {
      el("s-fresh-text").textContent = "Update time unknown";
      return;
    }
    var mins = (Date.now() - new Date(gen).getTime()) / 60000;
    fresh.title = "Data updated " + fmtTime(gen);
    if (mins > STALE_MINUTES) {
      fresh.classList.add("is-stale");
      el("s-fresh-icon").setAttribute("href", SPRITE + "#i-triangle-alert");
      el("s-fresh-text").textContent = "Data is " + Math.round(mins / 60) + " h old";
    } else {
      fresh.classList.add("is-fresh");
      el("s-fresh-icon").setAttribute("href", SPRITE + "#i-clock");
      el("s-fresh-text").textContent = "Updated " + relTime(gen);
    }
  }

  // States and toast ----------------------------------------------------------------
  function setState(kind, title, text, action) {
    var card = el("state");
    document.body.dataset.state = kind || "ready";
    if (!kind) { card.hidden = true; return; }
    card.hidden = false;
    card.classList.toggle("is-error", kind === "error");
    var iconName = kind === "loading" ? "loader-circle" : kind === "error" ? "octagon-alert" : "search-x";
    el("state-icon").setAttribute("href", SPRITE + "#i-" + iconName);
    card.querySelector(".state-icon").classList.toggle("spin", kind === "loading");
    el("state-title").textContent = title;
    el("state-text").textContent = text;
    var btn = el("state-action");
    btn.hidden = !action;
    if (action) {
      btn.textContent = action.label;
      btn.onclick = action.run;
    }
  }

  var toastTimer;
  function showToast(text, iconName) {
    el("toast-text").textContent = text;
    el("toast-icon").setAttribute("href", SPRITE + "#i-" + (iconName || "info"));
    el("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el("toast").hidden = true; }, 6000);
  }

  function checkEmptyView() {
    if (!state.ready || !map || map.getZoom() < 4 || !state.features.length) return;
    var b = map.getBounds();
    var any = state.features.some(function (f) {
      if (!matches(f)) return false;
      var bb = f.bbox || (f.bbox = bbox(f.geometry));
      return !(bb[2] < b.getWest() || bb[0] > b.getEast() || bb[3] < b.getSouth() || bb[1] > b.getNorth());
    });
    if (!any) showToast("No active alerts in this area.", "search-x");
  }

  function bbox(g) {
    var b = [Infinity, Infinity, -Infinity, -Infinity];
    (function walk(c) {
      if (typeof c[0] === "number") {
        b[0] = Math.min(b[0], c[0]); b[1] = Math.min(b[1], c[1]);
        b[2] = Math.max(b[2], c[0]); b[3] = Math.max(b[3], c[1]);
      } else c.forEach(walk);
    })(g.coordinates);
    return b;
  }

  // Panels ---------------------------------------------------------------------
  var PANELS = ["filters-panel", "detail-panel", "soon-panel"];

  function openPanel(id, focusEl) {
    PANELS.forEach(function (p) { if (p !== id) closePanel(p, true); });
    if (el(id).hidden) state.opener = document.activeElement;
    el(id).hidden = false;
    document.body.dataset.panel = id;
    document.querySelectorAll('[aria-controls="' + id + '"]').forEach(function (b) {
      if (b.hasAttribute("aria-expanded")) b.setAttribute("aria-expanded", "true");
    });
    (focusEl || el(id).querySelector(".panel-body")).focus();
  }

  function closePanel(id, quiet) {
    var p = el(id);
    if (p.hidden) return;
    p.hidden = true;
    if (document.body.dataset.panel === id) delete document.body.dataset.panel;
    document.querySelectorAll('[aria-controls="' + id + '"]').forEach(function (b) {
      if (b.hasAttribute("aria-expanded")) b.setAttribute("aria-expanded", "false");
    });
    if (id === "detail-panel") selectFeature(null);
    if (!quiet && state.opener && document.body.contains(state.opener)) state.opener.focus();
  }

  var selected = null;
  function selectFeature(id) {
    if (!map || !map.getSource("alerts")) return;
    if (selected != null) map.setFeatureState({ source: "alerts", id: selected }, { selected: false });
    selected = id;
    if (id != null) map.setFeatureState({ source: "alerts", id: id }, { selected: true });
  }

  function badge(p) {
    var s = sevKey(p.severity);
    return '<span class="badge sev-' + s + '">' + icon(ICONS[s]) + s + "</span>";
  }

  function alertHtml(p) {
    var link = safeUrl(p.link);
    var web = safeUrl(p.web);
    var reg = safeUrl(p.register_url);
    var html = '<div class="badge-row">' + badge(p) + '<span class="hazard">' + esc(p.event) + "</span>";
    if (!isEnglish(p)) {
      html += '<span class="lang-tag" title="The authority gives this alert in ' + esc(languageName(p.language)) +
        ' only">' + icon("languages") + esc(languageName(p.language)) + "</span>";
    }
    html += "</div>" +
      '<h3 class="alert-title" id="alert-headline">' + esc(p.headline) + "</h3>" +
      '<p class="where">' + icon("map-pin") + "<span>" + esc(p.area || "Area not given") + ", " + esc(p.country) + "</span></p>" +
      '<dl class="facts">' +
      "<dt>Issued</dt><dd>" + fmtTime(p.sent) + ' <span class="rel">(' + esc(relTime(p.sent)) + ")</span></dd>" +
      "<dt>Expires</dt><dd>" + fmtTime(p.expires) + (p.expires ? ' <span class="rel">(' + esc(relTime(p.expires)) + ")</span>" : "") + "</dd>" +
      "<dt>Urgency</dt><dd>" + esc(p.urgency) + "</dd>" +
      "<dt>Certainty</dt><dd>" + esc(p.certainty) + "</dd>" +
      "</dl>" +
      '<p class="issuer">' + icon("building-2") + "<span><strong>Issued by " + esc(p.authority) + "</strong>" +
      esc(p.country) + "</span></p>";
    if (!p.area_shape) {
      html += '<p class="note">This alert gives no area shape, so it is shown at the centre of the country.</p>';
    }
    if (!isEnglish(p)) {
      html += '<p class="note">Shown in the original language. capF does not translate alerts.</p>';
    }
    if (p.description) html += '<div class="text-block"><h3>What is happening</h3>' + esc(p.description) + "</div>";
    if (p.instruction) html += '<div class="text-block"><h3>What to do</h3>' + esc(p.instruction) + "</div>";
    html += '<div class="links">';
    if (link) html += '<a class="btn btn-primary btn-block" href="' + esc(link) + '" target="_blank" rel="noopener">' + icon("external-link") + "Official alert (original message)</a>";
    if (web) html += '<a href="' + esc(web) + '" target="_blank" rel="noopener">' + icon("external-link") + "Issuing authority website</a>";
    if (reg) html += '<a href="' + esc(reg) + '" target="_blank" rel="noopener">' + icon("external-link") + "Authority in the WMO register</a>";
    return html + "</div>";
  }

  function openAlert(f, fromList) {
    var p = f.properties;
    state.lastCountry = p.country_code;
    el("detail-body").innerHTML = alertHtml(p);
    el("detail-title").textContent = "Alert details";
    el("detail-back").hidden = !fromList;
    selectFeature(p.area_shape ? p.id : null);
    openPanel("detail-panel");
    showFeature(f);
  }

  // Keep the selected area in view beside the panel (desktop) or above the sheet (phone).
  function showFeature(f) {
    if (!map || !f.properties.area_shape) return;
    var bb = f.bbox || (f.bbox = bbox(f.geometry));
    var panel = el("detail-panel").getBoundingClientRect();
    var phone = window.matchMedia("(max-width: 767px)").matches;
    var gap = px("--map-fit-gap"), top = px("--map-fit-top");
    // Left: the info and filter cards are one panel width wide.
    var pad = phone ?
      { top: top, bottom: Math.round(panel.height) + gap, left: gap, right: gap } :
      { top: top, bottom: px("--map-fit-bottom"), left: px("--panel-width") + 3 * gap,
        right: Math.round(panel.width) + 3 * gap };
    map.fitBounds([[bb[0], bb[1]], [bb[2], bb[3]]], { padding: pad, maxZoom: 7, duration: CFG.data ? 0 : 600 });
  }

  function openList(title, items, note) {
    state.list = { title: title, items: items, note: note };
    var body = el("detail-body");
    body.innerHTML = '<h3 class="alert-title">' + esc(title) + "</h3>" +
      (note ? '<p class="note">' + esc(note) + "</p>" : "") + '<ul class="alert-list"></ul>';
    var ul = body.querySelector("ul");
    items.forEach(function (f) {
      var p = f.properties;
      var li = document.createElement("li");
      var b = document.createElement("button");
      b.type = "button";
      b.className = "alert-row";
      b.innerHTML = '<span class="badge-row">' + badge(p) + '<span class="hazard">' + esc(p.event) + "</span></span>" +
        "<span>" + esc(p.headline) + "</span>" + (p.area ? '<span class="area">' + esc(String(p.area).slice(0, 120)) + "</span>" : "");
      b.addEventListener("click", function () { openAlert(f, true); });
      li.appendChild(b);
      ul.appendChild(li);
    });
    el("detail-back").hidden = true;
    selectFeature(null);
    openPanel("detail-panel");
  }

  function openSoon() {
    var code = state.country || state.lastCountry;
    var box = el("soon-official");
    var f = code && state.features.filter(function (x) {
      return x.properties.country_code === code && safeUrl(x.properties.register_url);
    })[0];
    if (f) {
      box.innerHTML = icon("building-2", "md") + "<p>Official alerts for " + esc(f.properties.country) + ": " +
        '<a href="' + esc(safeUrl(f.properties.register_url)) + '" target="_blank" rel="noopener">' +
        esc(f.properties.authority) + "</a> (entry in the WMO register of alerting authorities).</p>";
    } else {
      box.innerHTML = icon("building-2", "md") + "<p>Find your national alerting authority in the " +
        '<a href="' + WMO_REGISTER + '" target="_blank" rel="noopener">WMO register of alerting authorities</a>.</p>';
    }
    openPanel("soon-panel");
  }

  // Search and location ------------------------------------------------------------
  var lastSearch = 0;
  function search(q) {
    q = q.trim();
    if (!q || !map) return;
    var lower = q.toLowerCase();
    var cc = Object.keys(state.names || {}).filter(function (k) { return String(state.names[k]).toLowerCase() === lower; })[0];
    if (cc) {
      fitTo(state.features.filter(function (f) { return f.properties.country_code === cc; }));
      return;
    }
    if (Date.now() - lastSearch < 1100) return; // Nominatim usage policy: at most one request per second
    lastSearch = Date.now();
    var url = SEARCH_URL + "?format=jsonv2&limit=1&accept-language=en&q=" + encodeURIComponent(q);
    fetch(url).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (res) {
      if (!res.length) { showToast("No place found for \u201c" + q + "\u201d.", "search-x"); return; }
      var b = res[0].boundingbox.map(Number); // [south, north, west, east]
      map.fitBounds([[b[2], b[0]], [b[3], b[1]]], { padding: px("--map-fit-search"), maxZoom: 10 });
    }).catch(function (err) {
      console.error(err);
      showToast("Place search is not available right now. Try again later.", "octagon-alert");
    });
  }

  function fitTo(list) {
    var b = [Infinity, Infinity, -Infinity, -Infinity];
    list.forEach(function (f) {
      var bb = f.bbox || (f.bbox = bbox(f.geometry));
      b = [Math.min(b[0], bb[0]), Math.min(b[1], bb[1]), Math.max(b[2], bb[2]), Math.max(b[3], bb[3])];
    });
    if (isFinite(b[0])) map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: px("--map-fit-list"), maxZoom: 7 });
  }

  var youMarker = null;
  function locate() {
    if (!navigator.geolocation) {
      showToast("This browser cannot share your location. Search for a place instead.", "octagon-alert");
      return;
    }
    // The browser asks the visitor for permission. The position never leaves this page.
    navigator.geolocation.getCurrentPosition(function (pos) {
      var c = [pos.coords.longitude, pos.coords.latitude];
      if (!youMarker) {
        var dot = document.createElement("div");
        dot.className = "you-are-here";
        dot.setAttribute("role", "img");
        dot.setAttribute("aria-label", "Your location");
        youMarker = new maplibregl.Marker({ element: dot });
      }
      youMarker.setLngLat(c).addTo(map);
      map.flyTo({ center: c, zoom: 8 });
    }, function (err) {
      showToast(err.code === 1 ? "Location was not shared. Search for a place instead." :
        "Your location could not be found. Search for a place instead.", "octagon-alert");
    }, { timeout: 10000, maximumAge: 600000 });
  }

  // Legend -------------------------------------------------------------------------
  function setLegend(open) {
    el("legend").hidden = !open;
    el("legend-toggle").setAttribute("aria-pressed", open ? "true" : "false");
  }

  // Wiring -------------------------------------------------------------------------
  function wire() {
    document.querySelectorAll("[data-filter]").forEach(function (b) {
      b.addEventListener("click", function () {
        openPanel("filters-panel", b.dataset.filter === "severity" ?
          (el("f-severity-chips").querySelector(".chip") || el("filters")) : el("f-" + b.dataset.filter));
      });
    });
    document.querySelectorAll('[data-open="soon-panel"]').forEach(function (b) {
      b.addEventListener("click", openSoon);
    });
    document.querySelectorAll("[data-close]").forEach(function (b) {
      b.addEventListener("click", function () { closePanel(b.closest(".panel").id); });
    });
    el("detail-back").addEventListener("click", function () {
      if (state.list) openList(state.list.title, state.list.items, state.list.note);
    });
    el("f-event").addEventListener("change", function () { state.event = this.value; render(); });
    el("f-country").addEventListener("change", function () {
      state.country = this.value;
      render();
      if (state.country) fitTo(state.features.filter(matches));
    });
    el("f-reset").addEventListener("click", clearFilters);
    el("f-done").addEventListener("click", function () { closePanel("filters-panel"); });
    el("search").addEventListener("submit", function (e) {
      e.preventDefault();
      search(el("search-input").value);
    });
    el("locate").addEventListener("click", locate);
    el("legend-toggle").addEventListener("click", function () { setLegend(el("legend").hidden); });
    el("legend-close").addEventListener("click", function () { setLegend(false); el("legend-toggle").focus(); });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      PANELS.forEach(function (p) { if (!el(p).hidden) closePanel(p); });
    });
    if (window.matchMedia("(max-width: 767px)").matches) setLegend(false);
  }

  // Load ---------------------------------------------------------------------------
  function getJson(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + ": HTTP " + r.status);
      return r.json();
    });
  }

  function loadData() {
    if (CFG.data) return Promise.resolve([CFG.data, CFG.status || { generated: CFG.data.generated }]);
    return Promise.all([
      getJson("data/alerts.geojson"),
      getJson("data/status.json").catch(function () { return null; })
    ]);
  }

  function load() {
    setState("loading", "Loading official alerts…", "Reading the latest alert file.", null);
    el("s-fresh-text").textContent = "Loading alerts…";
    if (CFG.view === "loading") return;
    var p = CFG.view === "error" ? Promise.reject(new Error("mock-up error state")) : loadData();
    p.then(function (res) {
      state.features = ((res[0] && res[0].features) || []).filter(function (f) { return f && f.geometry; });
      state.features.forEach(function (f, i) {
        f.properties.id = f.properties.id || "a" + i;
        state.byId[f.properties.id] = f;
      });
      state.status = res[1] || { generated: res[0] && res[0].generated };
      state.ready = true;
      buildFilters();
      updateFigures();
      render();
      if (CFG.onReady) CFG.onReady(api);
    }).catch(function (err) {
      console.error("Could not load alerts:", err);
      el("s-alerts").textContent = "–";
      el("s-countries").textContent = "–";
      el("s-fresh").className = "fig fresh is-error";
      el("s-fresh-icon").setAttribute("href", SPRITE + "#i-octagon-alert");
      el("s-fresh-text").textContent = "Not available";
      setState("error", "Alerts could not be loaded",
        "The alert file may be updating. Try again in a minute.", { label: "Try again", run: load });
    });
  }

  var api = {
    state: state, render: render, openAlert: openAlert, openList: openList, openSoon: openSoon,
    openPanel: openPanel, closePanel: closePanel, showToast: showToast, setLegend: setLegend,
    get map() { return map; }
  };
  window.capMap = api; // for tests, mock-ups and debugging only

  wire();
  if (initMap()) load();
})();
