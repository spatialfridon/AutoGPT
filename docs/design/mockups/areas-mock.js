/*
 * Mock-up of the alert-area design (docs/design/capf-map.md, "Alert areas").
 * SAMPLE DATA: invented alerts, issuers named "Sample ...". Boundaries are
 * Natural Earth (public domain), see boundaries-sample.js.
 *
 * It shows the target behaviour on the data the developer will publish
 * (docs/design/handoff.md, "Data requirements"): one feature per CAP area with
 * its own name, a shared alert id and how it was placed (outline, code, name,
 * none), plus region and country summaries.
 *
 * Views (?view=): world, country, one, three, detail, others, striped, loading.
 */
(function () {
  "use strict";

  var view = new URLSearchParams(location.search).get("view") || "country";
  var SPRITE = "assets/icons/sprite.svg";
  var SEVERITIES = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"];
  var ICONS = { Extreme: "octagon-alert", Severe: "triangle-alert", Moderate: "circle-alert", Minor: "info", Unknown: "circle-help" };
  var STYLE_URL = "https://tiles.openfreemap.org/styles/dark";
  var B = window.BOUNDARIES;

  function el(id) { return document.getElementById(id); }
  function token(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
  function num(n) { return parseFloat(token(n)); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function icon(name, size, cls) {
    return '<svg class="icon icon-' + (size || "sm") + (cls ? " " + cls : "") + '" aria-hidden="true"><use href="' +
      SPRITE + "#i-" + name + '"></use></svg>';
  }
  function rank(s) { return SEVERITIES.indexOf(s); }
  function phone() { return window.innerWidth < 768; }
  function fmtTime(iso) {
    return new Date(iso).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
  }
  function fmtShort(iso) {
    return new Date(iso).toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });
  }
  function relTime(iso) {
    var mins = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
    var abs = Math.abs(mins);
    var t = abs < 60 ? abs + " min" : Math.round(abs / 60) + " h";
    return mins > 0 ? "in " + t : t + " ago";
  }
  function badge(s) { return '<span class="badge sev-' + s + '">' + icon(ICONS[s]) + s + "</span>"; }

  // Sample alerts -------------------------------------------------------------------
  var now = Date.now();
  function at(h) { return new Date(now + h * 3600000).toISOString(); }
  var HYDRO = "Sample national hydrometeorological centre (sample data)";
  var ALERTS = [
    { id: "ua-wind", severity: "Severe", event: "Wind", headline: "Storm-force wind gusts up to 30 m/s (sample)",
      issued: at(-2), expires: at(17), urgency: "Expected", certainty: "Likely", authority: HYDRO, cc: "UA", country: "Ukraine",
      description: "Sample text for the mock-up. The live page shows the description written by the issuing authority.",
      instruction: "Sample instruction. The live page shows the authority's own advice.",
      match: "code", regions: ["UA-32", "UA-30", "UA-74", "UA-18", "UA-05", "UA-71", "UA-59", "UA-53", "UA-63", "UA-12", "UA-35", "UA-48", "UA-51", "UA-46", "UA-61", "UA-68"] },
    { id: "ua-snow", severity: "Moderate", event: "Snow", headline: "Heavy snow, 15 to 25 cm in 12 hours (sample)",
      issued: at(-1), expires: at(9), urgency: "Expected", certainty: "Likely", authority: HYDRO, cc: "UA", country: "Ukraine",
      description: "Sample text for the mock-up.", instruction: "", match: "name", regions: ["UA-32", "UA-18", "UA-74"] },
    { id: "ua-ice", severity: "Minor", event: "Ice", headline: "Black ice on roads overnight (sample)",
      issued: at(-3), expires: at(6), urgency: "Expected", certainty: "Possible", authority: HYDRO, cc: "UA", country: "Ukraine",
      description: "Sample text for the mock-up.", instruction: "", match: "code", regions: ["UA-32", "UA-30"] },
    { id: "ua-flood", severity: "Extreme", event: "Flood", headline: "River flooding along the Uzh, evacuation advised (sample)",
      issued: at(-4), expires: at(20), urgency: "Immediate", certainty: "Observed", authority: HYDRO, cc: "UA", country: "Ukraine",
      description: "Sample text for the mock-up.", instruction: "Sample instruction.", match: "outline",
      outline: { name: "Uzh river valley (sample)", coords: [[22.32, 48.62], [22.55, 48.84], [22.95, 48.92], [23.12, 48.74], [22.82, 48.52], [22.45, 48.5], [22.32, 48.62]] } },
    { id: "ro-fog", severity: "Moderate", event: "Fog", headline: "Dense fog, visibility under 100 m (sample)",
      issued: at(-2), expires: at(5), urgency: "Immediate", certainty: "Observed", authority: "Sample national meteorological administration (sample data)", cc: "RO", country: "Romania",
      description: "Sample text for the mock-up.", instruction: "", match: "name", regions: ["RO-B", "RO-IF", "RO-GR", "RO-CL", "RO-IL"] },
    { id: "ro-wind", severity: "Minor", event: "Wind", headline: "Strong wind on the coast (sample)",
      issued: at(-5), expires: at(8), urgency: "Expected", certainty: "Likely", authority: "Sample national meteorological administration (sample data)", cc: "RO", country: "Romania",
      description: "Sample text for the mock-up.", instruction: "", match: "code", regions: ["RO-CT", "RO-TL"] },
    { id: "pl-snow", severity: "Moderate", event: "Snow", headline: "Heavy snow in the mountains (sample)",
      issued: at(-1), expires: at(15), urgency: "Expected", certainty: "Likely", authority: "Sample institute of meteorology (sample data)", cc: "PL", country: "Poland",
      description: "Sample text for the mock-up.", instruction: "", match: "none", areaText: "Tatra mountains above 1,500 m" },
    { id: "pl-storm", severity: "Minor", event: "Thunderstorms", headline: "Isolated thunderstorms (sample)",
      issued: at(-2), expires: at(7), urgency: "Expected", certainty: "Possible", authority: "Sample institute of meteorology (sample data)", cc: "PL", country: "Poland",
      description: "Sample text for the mock-up.", instruction: "", match: "none", areaText: "Southern regions" },
    { id: "no-wind", severity: "Moderate", event: "Wind", headline: "Strong wind (sample)", issued: at(-1), expires: at(10), cc: "NO", country: "Norway", match: "none", areaText: "Coast of Nordland" },
    { id: "es-rain", severity: "Severe", event: "Rain", headline: "Heavy rain (sample)", issued: at(-1), expires: at(10), cc: "ES", country: "Spain", match: "none", areaText: "Valencia coast" },
    { id: "ke-flood", severity: "Minor", event: "Flood", headline: "Flash floods possible (sample)", issued: at(-1), expires: at(10), cc: "KE", country: "Kenya", match: "none", areaText: "Lake Victoria basin" },
    { id: "ph-typhoon", severity: "Extreme", event: "Typhoon", headline: "Typhoon warning (sample)", issued: at(-1), expires: at(10), cc: "PH", country: "Philippines", match: "none", areaText: "Eastern Visayas" }
  ];
  var byId = {};
  ALERTS.forEach(function (a) { byId[a.id] = a; });
  var CENTRES = { UA: [31.3, 49.2], RO: [25.0, 45.9], PL: [19.4, 52.1], NO: [9.0, 61.0], ES: [-3.6, 40.2], KE: [37.9, 0.4], PH: [122.8, 12.0] };

  // Region and country summaries (the developer publishes these, see handoff) -------
  var regionInfo = {};
  B.regions.features.forEach(function (f) { regionInfo[f.properties.rid] = f.properties; });
  var regionAlerts = {};
  ALERTS.forEach(function (a) {
    (a.regions || []).forEach(function (rid) { (regionAlerts[rid] = regionAlerts[rid] || []).push(a); });
  });
  function sortAlerts(list) { return list.slice().sort(function (a, b) { return rank(a.severity) - rank(b.severity); }); }
  function worst(list) { return sortAlerts(list)[0].severity; }

  var regionFC = { type: "FeatureCollection", features: B.regions.features.filter(function (f) {
    return regionAlerts[f.properties.rid];
  }).map(function (f) {
    var list = regionAlerts[f.properties.rid];
    return { type: "Feature", id: f.properties.rid, geometry: f.geometry,
      properties: { rid: f.properties.rid, sev: worst(list), count: list.length } };
  }) };

  var countryFC = { type: "FeatureCollection", features: B.countries.features.map(function (f) {
    var list = ALERTS.filter(function (a) { return a.cc === f.properties.cc; });
    var loose = list.filter(function (a) { return a.match === "none"; });
    var p = { cc: f.properties.cc, name: f.properties.name, count: list.length };
    if (list.length) p.sev = worst(list);
    if (loose.length) { p.stripe = worst(loose); p.loose = loose.length; }
    return { type: "Feature", geometry: f.geometry, properties: p };
  }).filter(function (f) { return f.properties.count; }) };

  var outlineFC = { type: "FeatureCollection", features: ALERTS.filter(function (a) { return a.outline; }).map(function (a) {
    return { type: "Feature", id: a.id, geometry: { type: "Polygon", coordinates: [a.outline.coords] },
      properties: { oid: a.id, sev: a.severity } };
  }) };

  // Places --------------------------------------------------------------------------
  function regionPlace(rid) {
    var r = regionInfo[rid];
    var list = sortAlerts(regionAlerts[rid] || []);
    return { kind: "region", key: rid, name: r.name, country: r.country, alerts: list,
      approx: list.some(function (a) { return a.match === "name"; }) ? "name" : "code" };
  }
  function outlinePlace(id) {
    var a = byId[id];
    return { kind: "outline", key: id, name: a.outline.name, country: a.country, alerts: [a] };
  }
  function countryPlace(cc) {
    var list = sortAlerts(ALERTS.filter(function (a) { return a.cc === cc && a.match === "none"; }));
    return { kind: "country", key: cc, name: list[0].country, country: "", alerts: list };
  }
  function placeTitle(p) { return p.country ? p.name + ", " + p.country : p.name; }
  function otherAreas(a, place) {
    if (a.regions) return a.regions.filter(function (r) { return r !== place.key; });
    return [];
  }

  // Map -----------------------------------------------------------------------------
  var map;
  var chips = [];
  var current = { place: null, alert: null, expanded: false };

  function sevExpr(prop) {
    return ["match", ["get", prop],
      "Extreme", token("--sev-extreme"), "Severe", token("--sev-severe"), "Moderate", token("--sev-moderate"),
      "Minor", token("--sev-minor"), token("--sev-unknown")];
  }

  function stripeImage(colour) {
    var gap = num("--map-stripe-gap") * 2;
    var size = gap * 2;
    var c = document.createElement("canvas");
    c.width = c.height = size;
    var g = c.getContext("2d");
    g.globalAlpha = num("--map-stripe-opacity");
    g.strokeStyle = colour;
    g.lineWidth = 3;
    for (var i = -size; i <= size * 2; i += gap) {
      g.beginPath(); g.moveTo(i, size); g.lineTo(i + size, 0); g.stroke();
    }
    return g.getImageData(0, 0, size, size);
  }

  function addLayers() {
    var Z = num("--map-zoom-regions");
    var before = (map.getStyle().layers.find(function (l) { return l.type === "symbol"; }) || {}).id;
    SEVERITIES.forEach(function (s) {
      map.addImage("stripe-" + s, stripeImage(token("--sev-" + s.toLowerCase())), { pixelRatio: 2 });
    });
    map.addSource("countries", { type: "geojson", data: countryFC });
    map.addSource("regions", { type: "geojson", data: regionFC, promoteId: "rid" });
    map.addSource("outlines", { type: "geojson", data: outlineFC, promoteId: "oid" });
    var dash = token("--map-line-matched-dash").split(/\s+/).map(Number);
    var widths = ["match", ["get", "sev"], "Extreme", num("--map-line-extreme"), "Severe", num("--map-line-severe"),
      "Moderate", num("--map-line-moderate"), "Minor", num("--map-line-minor"), num("--map-line-unknown")];
    var L = [
      // World view: one flat colour per country, by its most severe alert.
      { id: "country-fill", type: "fill", source: "countries", maxzoom: Z,
        paint: { "fill-color": sevExpr("sev"), "fill-opacity": num("--map-country-fill-opacity") } },
      { id: "country-line", type: "line", source: "countries", maxzoom: Z,
        paint: { "line-color": sevExpr("sev"), "line-width": 1 } },
      // Zoomed in: striped country = somewhere in this country, exact area not given.
      { id: "stripe-fill", type: "fill", source: "countries", minzoom: Z, filter: ["has", "stripe"],
        paint: { "fill-pattern": ["concat", "stripe-", ["get", "stripe"]] } },
      { id: "stripe-line", type: "line", source: "countries", minzoom: Z, filter: ["has", "stripe"],
        paint: { "line-color": sevExpr("stripe"), "line-width": num("--map-line-region"), "line-opacity": 0.7 } },
      // Regions matched by Zarzari: flat fill, dashed border (approximate).
      { id: "region-fill", type: "fill", source: "regions", minzoom: Z,
        paint: { "fill-color": sevExpr("sev"), "fill-opacity": ["case",
          ["boolean", ["feature-state", "hover"], false], num("--map-region-fill-opacity-hover"),
          num("--map-region-fill-opacity")] } },
      { id: "region-line", type: "line", source: "regions", minzoom: Z,
        paint: { "line-color": sevExpr("sev"), "line-width": num("--map-line-region"), "line-dasharray": dash } },
      // Areas drawn by the authority: solid border, weight by severity.
      { id: "outline-fill", type: "fill", source: "outlines",
        paint: { "fill-color": sevExpr("sev"), "fill-opacity": ["case",
          ["boolean", ["feature-state", "hover"], false], num("--map-region-fill-opacity-hover"),
          num("--map-region-fill-opacity")] } },
      { id: "outline-line", type: "line", source: "outlines", paint: { "line-color": sevExpr("sev"), "line-width": widths } },
      // Other areas of the selected alert: lighter highlight.
      { id: "related-fill", type: "fill", source: "regions", filter: ["in", ["get", "rid"], ["literal", []]],
        paint: { "fill-color": token("--color-text"), "fill-opacity": num("--map-related-fill-opacity") } },
      { id: "related-line", type: "line", source: "regions", filter: ["in", ["get", "rid"], ["literal", []]],
        paint: { "line-color": token("--color-text-muted"), "line-width": num("--map-line-related") } },
      // The selected place: clear outline.
      { id: "selected-region", type: "line", source: "regions", filter: ["==", ["get", "rid"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected") } },
      { id: "selected-outline", type: "line", source: "outlines", filter: ["==", ["get", "oid"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected") } },
      { id: "selected-country", type: "line", source: "countries", filter: ["==", ["get", "cc"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected") } }
    ];
    L.forEach(function (l) { map.addLayer(l, before); });

    // Neutral counts: never coloured, colour is severity only.
    regionFC.features.forEach(function (f) {
      if (f.properties.count < 2) return;
      var r = regionInfo[f.properties.rid];
      addChip([r.lon, r.lat], f.properties.count, "region", r.name);
    });
    countryFC.features.forEach(function (f) {
      var c = CENTRES[f.properties.cc];
      if (f.properties.count > 1) addChip(c, f.properties.count, "world", f.properties.name);
      if (f.properties.loose) addChip(c, f.properties.loose, "loose", f.properties.name);
    });
    map.on("zoom", updateChips);
    updateChips();

    ["region-fill", "outline-fill", "stripe-fill", "country-fill"].forEach(function (id) {
      map.on("click", id, function (e) {
        var f = e.features[0];
        if (id === "region-fill") selectPlace(regionPlace(f.properties.rid));
        else if (id === "outline-fill") selectPlace(outlinePlace(f.properties.oid));
        else if (id === "stripe-fill") selectPlace(countryPlace(f.properties.cc));
        else map.fitBounds(bounds(f.geometry), { padding: 60 });
      });
      map.on("mouseenter", id, function () { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", id, function () { map.getCanvas().style.cursor = ""; hover(null); });
    });
    map.on("mousemove", "region-fill", function (e) {
      var p = e.features[0].properties;
      hover({ src: "regions", id: p.rid, name: regionInfo[p.rid].name, sev: p.sev }, e.point);
    });
    map.on("mousemove", "outline-fill", function (e) {
      var a = byId[e.features[0].properties.oid];
      hover({ src: "outlines", id: a.id, name: a.outline.name, sev: a.severity }, e.point);
    });
  }

  function addChip(lngLat, n, kind, name) {
    var e = document.createElement("span");
    e.className = "count-chip";
    e.innerHTML = (kind === "loose" ? icon("map-pin") : "") + n;
    e.setAttribute("aria-label", n + " alerts in " + name);
    chips.push({ kind: kind, marker: new maplibregl.Marker({ element: e }).setLngLat(lngLat) });
  }
  function updateChips() {
    var world = map.getZoom() < num("--map-zoom-regions");
    chips.forEach(function (c) {
      var show = c.kind === "world" ? world : !world;
      if (show) c.marker.addTo(map); else c.marker.remove();
    });
  }

  var hovered = null;
  function hover(h, point) {
    if (hovered) map.setFeatureState({ source: hovered.src, id: hovered.id }, { hover: false });
    hovered = h;
    var label = el("hover-label");
    if (!h) { label.hidden = true; return; }
    map.setFeatureState({ source: h.src, id: h.id }, { hover: true });
    label.innerHTML = "<strong>" + esc(h.name) + '</strong><span class="sev">' + icon(ICONS[h.sev], "sm", "sev-text-" + h.sev) + esc(h.sev) + "</span>";
    label.style.left = point.x + "px";
    label.style.top = point.y + "px";
    label.hidden = false;
  }

  function bounds(geom) {
    var b = new maplibregl.LngLatBounds();
    (function walk(c) { if (typeof c[0] === "number") b.extend(c); else c.forEach(walk); })(geom.coordinates);
    return b;
  }
  function padding() {
    if (phone()) {
      var sheet = el("detail-panel").hidden ? 0 : el("detail-panel").offsetHeight;
      return { top: 210, bottom: sheet + 24, left: 24, right: 24 };
    }
    return { top: 140, bottom: 80, left: 80, right: el("detail-panel").offsetWidth + 80 };
  }
  function fitPlace(place, extra) {
    var b = new maplibregl.LngLatBounds();
    var add = function (g) { var x = bounds(g); b.extend(x.getSouthWest()); b.extend(x.getNorthEast()); };
    if (place.kind === "region") add(regionFC.features.find(function (f) { return f.id === place.key; }).geometry);
    if (place.kind === "outline") add(outlineFC.features.find(function (f) { return f.id === place.key; }).geometry);
    if (place.kind === "country") add(countryFC.features.find(function (f) { return f.properties.cc === place.key; }).geometry);
    (extra || []).forEach(function (rid) { add(regionFC.features.find(function (f) { return f.id === rid; }).geometry); });
    map.fitBounds(b, { padding: padding(), maxZoom: 6, duration: 0 });
  }

  function highlight() {
    var p = current.place;
    map.setFilter("selected-region", ["==", ["get", "rid"], p && p.kind === "region" ? p.key : ""]);
    map.setFilter("selected-outline", ["==", ["get", "oid"], p && p.kind === "outline" ? p.key : ""]);
    map.setFilter("selected-country", ["==", ["get", "cc"], p && p.kind === "country" ? p.key : ""]);
    var rel = p && current.alert ? otherAreas(current.alert, p) : [];
    ["related-fill", "related-line"].forEach(function (id) { map.setFilter(id, ["in", ["get", "rid"], ["literal", rel]]); });
  }

  // Panel ---------------------------------------------------------------------------
  function openPanel() {
    el("detail-panel").hidden = false;
    document.body.dataset.panel = "detail-panel";
  }
  function closePanel() {
    el("detail-panel").hidden = true;
    delete document.body.dataset.panel;
    current = { place: null, alert: null, expanded: false };
    if (map) highlight();
  }

  function selectPlace(place) {
    current = { place: place, alert: null, expanded: false };
    if (place.alerts.length === 1 && place.kind !== "country") current.alert = place.alerts[0];
    renderPanel();
    fitPlace(place);
  }

  function matchNote(place, a) {
    if (place.kind === "country") {
      return '<p class="match-note">' + icon("map-pin") + "<span>These alerts do not give an exact area. They apply somewhere in " +
        esc(place.name) + ": the area each authority names is shown with the alert.</span></p>";
    }
    var how = a ? a.match : place.approx;
    if (how === "outline") return "";
    return '<p class="match-note">' + icon("info") + "<span>" + (how === "name"
      ? "Matched by Zarzari from the place name in the alert. The border is approximate."
      : "Matched by Zarzari from the region code in the alert. The border is approximate.") + "</span></p>";
  }

  function rowHtml(a, place) {
    return '<li><button class="alert-row" type="button" data-alert="' + esc(a.id) + '">' +
      '<span class="alert-row-top">' + badge(a.severity) + '<span class="hazard">' + esc(a.event) + "</span>" +
      icon("chevron-left", "sm", "go") + "</span>" +
      '<span class="until">' + icon("clock") + "Until " + esc(fmtShort(a.expires)) + " (" + esc(relTime(a.expires)) + ")</span>" +
      (place.kind === "country" ? '<span class="area">' + icon("map-pin") + " " + esc(a.areaText) + "</span>" : "") +
      "</button></li>";
  }

  function listHtml(place) {
    var html = '<h2 class="place-title">' + esc(placeTitle(place)) + "</h2>" +
      '<p class="place-count">' + place.alerts.length + " active alerts, most severe first</p>" +
      '<ul class="alert-list">' + place.alerts.map(function (a) { return rowHtml(a, place); }).join("") + "</ul>";
    var seen = {};
    var links = place.alerts.filter(function (a) { return a.authority && !seen[a.authority] && (seen[a.authority] = true); });
    html += '<div class="links">' + links.map(function (a) {
      return '<a href="#" rel="noopener">' + icon("external-link") + "Official alerts: " + esc(a.authority) + "</a>";
    }).join("") + "</div>";
    html += '<div class="also">' + matchNote(place) + "</div>";
    return html;
  }

  function detailHtml(place, a) {
    var others = otherAreas(a, place);
    var html = '<h2 class="place-title">' + esc(placeTitle(place)) + "</h2>" +
      '<p class="place-count">' + (place.alerts.length === 1 ? "1 active alert" : "Alert " +
        (place.alerts.indexOf(a) + 1) + " of " + place.alerts.length) + "</p>" +
      '<div class="place-alert"><div class="badge-row">' + badge(a.severity) + '<span class="hazard">' + esc(a.event) + "</span></div>" +
      '<h3 class="alert-title">' + esc(a.headline) + "</h3></div>" +
      matchNote(place, a) +
      '<dl class="facts">' +
      "<dt>Issued</dt><dd>" + esc(fmtTime(a.issued)) + ' <span class="rel">(' + esc(relTime(a.issued)) + ")</span></dd>" +
      "<dt>Expires</dt><dd>" + esc(fmtTime(a.expires)) + ' <span class="rel">(' + esc(relTime(a.expires)) + ")</span></dd>" +
      "<dt>Urgency</dt><dd>" + esc(a.urgency) + "</dd>" +
      "<dt>Certainty</dt><dd>" + esc(a.certainty) + "</dd></dl>";
    if (a.description) html += '<div class="text-block"><h3>What is happening</h3>' + esc(a.description) + "</div>";
    if (a.instruction) html += '<div class="text-block"><h3>What to do</h3>' + esc(a.instruction) + "</div>";
    html += '<p class="issuer">' + icon("building-2") + "<span><strong>Issued by " + esc(a.authority) + "</strong>" + esc(a.country) + "</span></p>" +
      '<div class="links"><a class="btn btn-primary btn-block" href="#" rel="noopener">' + icon("external-link") + "Official alert (original message)</a></div>";
    if (others.length) {
      html += '<div class="also"><button class="also-btn" type="button" aria-expanded="' + current.expanded +
        '" aria-controls="also-list">' + icon("layers") + "Also affects " + others.length + " other areas" + icon("chevron-down", "sm", "chev") + "</button>" +
        '<ul class="area-list" id="also-list"' + (current.expanded ? "" : " hidden") + ">" +
        others.map(function (rid) {
          return '<li><button type="button" data-region="' + esc(rid) + '">' + icon("map-pin") + esc(regionInfo[rid].name) + "</button></li>";
        }).join("") + "</ul></div>";
    }
    return html;
  }

  function renderPanel() {
    var place = current.place;
    var body = el("detail-body");
    var back = el("detail-back");
    if (current.alert) {
      body.innerHTML = detailHtml(place, current.alert);
      back.hidden = place.alerts.length < 2;
      el("detail-back-text").textContent = "All alerts in " + place.name;
    } else {
      body.innerHTML = listHtml(place);
      back.hidden = true;
    }
    el("detail-title").textContent = placeTitle(place);
    openPanel();
    highlight();
    if (current.expanded) el("also-list").scrollIntoView({ block: "nearest" });
  }

  function wire() {
    el("detail-body").addEventListener("click", function (e) {
      var row = e.target.closest("[data-alert]");
      var also = e.target.closest(".also-btn");
      var reg = e.target.closest("[data-region]");
      if (row) { current.alert = byId[row.dataset.alert]; current.expanded = false; renderPanel(); }
      if (also) {
        current.expanded = !current.expanded;
        renderPanel();
        if (current.expanded) fitPlace(current.place, otherAreas(current.alert, current.place));
        else fitPlace(current.place);
      }
      if (reg) selectPlace(regionPlace(reg.dataset.region));
    });
    el("detail-back").addEventListener("click", function () { current.alert = null; renderPanel(); });
    document.querySelectorAll("#detail-panel [data-close]").forEach(function (b) { b.addEventListener("click", closePanel); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closePanel(); });
    el("legend-toggle").addEventListener("click", function () { el("legend").hidden = !el("legend").hidden; });
    el("legend-close").addEventListener("click", function () { el("legend").hidden = true; });
  }

  function englishLabels() {
    // Same rule as the live page: English names, else Latin script.
    var field = ["coalesce", ["get", "name:en"], ["get", "name_en"], ["get", "name:latin"], ["get", "name"]];
    map.getStyle().layers.forEach(function (layer) {
      if (layer.type !== "symbol" || !layer.layout || !layer.layout["text-field"]) return;
      if (JSON.stringify(layer.layout["text-field"]).indexOf("name") === -1) return;
      map.setLayoutProperty(layer.id, "text-field", field);
    });
  }

  // Start ---------------------------------------------------------------------------
  function start() {
    var label = document.createElement("div");
    label.id = "hover-label";
    label.className = "hover-label";
    label.hidden = true;
    document.body.appendChild(label);
    var ribbon = document.createElement("p");
    ribbon.className = "mock-ribbon";
    ribbon.textContent = "Mock-up · sample data, not real alerts";
    document.body.appendChild(ribbon);
    el("s-alerts").textContent = ALERTS.length;
    el("s-countries").textContent = countryFC.features.length;
    el("s-fresh").className = "fig fresh is-fresh";
    el("s-fresh-text").textContent = "Updated 12 min ago";
    if (phone()) el("legend").hidden = true;
    wire();

    if (view === "loading") {
      document.body.dataset.state = "loading";
      el("s-alerts").textContent = "–";
      el("s-countries").textContent = "–";
      el("s-fresh").className = "fig fresh";
      el("s-fresh-text").textContent = "Loading alerts…";
    } else {
      el("state").hidden = true;
      document.body.dataset.state = "ready";
    }

    var world = view === "world" || view === "loading";
    map = new maplibregl.Map({
      container: "map", style: STYLE_URL, attributionControl: { compact: true },
      center: world ? (phone() ? [22, 40] : [18, 38]) : (phone() ? [28.5, 48.4] : [27.5, 48.6]),
      zoom: world ? (phone() ? 1.3 : 2.4) : (phone() ? 4.2 : 5.1),
      fadeDuration: 0
    });
    window.areasMock = { get map() { return map; }, selectPlace: selectPlace, regionPlace: regionPlace };
    map.on("load", function () {
      englishLabels();
      if (view !== "loading") addLayers();
      var go = {
        one: function () { selectPlace(regionPlace("UA-46")); },
        three: function () { selectPlace(regionPlace("UA-32")); },
        detail: function () { selectPlace(regionPlace("UA-32")); current.alert = byId["ua-wind"]; renderPanel(); },
        others: function () {
          selectPlace(regionPlace("UA-32")); current.alert = byId["ua-wind"]; current.expanded = true; renderPanel();
          fitPlace(current.place, otherAreas(current.alert, current.place));
        },
        striped: function () { selectPlace(countryPlace("PL")); },
        country: function () {
          if (phone()) return;
          var r = regionInfo["UA-46"];
          hover({ src: "regions", id: "UA-46", name: r.name, sev: "Severe" }, map.project([r.lon, r.lat]));
        }
      }[view];
      if (go) go();
      map.once("idle", function () { setTimeout(function () { document.documentElement.dataset.mockReady = "1"; }, 400); });
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();

  // The screenshot script waits for capMap.state.ready like on the live page.
  window.capMap = { state: { get ready() { return document.documentElement.dataset.mockReady === "1"; } }, get map() { return map; } };
})();
