/*
 * Zarzari map page. Built from docs/design/capf-map.md and docs/design/handoff.md.
 * Reads data/alerts.geojson, data/areas.geojson, data/status.json and the static
 * boundaries in boundaries/ (Natural Earth). No API keys, no cookies,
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
    areas: [], admin1: {}, admin0: {}, regionAlerts: {}, countryAlerts: {}, place: null, inView: null,
    lastCountry: "", opener: null, ready: false, alertError: false,
    // Sources panel (AGPT-51). sources: the one tick state every part reads
    // ({source id: true/false}); sourceInfo: type, availability and date per source;
    // group: the people group the map fills (the main card will set it).
    sources: {}, sourceInfo: {}, sourcesReady: false, group: "population", mode: "hazards",
    situation: null, signals: {},
    // "Show less severe items (not counted)": on by default (owner decision, 21 Dec 2026).
    lessSevere: true,
    // Cards: the hazard type the map shows alone (a pressed hazard card), or "".
    hazardType: ""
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
  // Only Severe and Extreme count; everything else is a less severe item (shown muted, not counted).
  function isCounted(s) { return s === "Severe" || s === "Extreme"; }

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

  // A little lighter water than the basemap's own, so coasts and small islands stand out.
  function waterColour() {
    var water = token("--map-water");
    if (!water) return;
    map.getStyle().layers.forEach(function (layer) {
      if (layer.type === "fill" && /^water/.test(layer.id)) map.setPaintProperty(layer.id, "fill-color", water);
    });
  }

  // The basemap hides claimed borders only at low zoom; hide them at every zoom,
  // so it never draws a border our own boundary files do not have.
  function hideClaimedBorders() {
    map.getStyle().layers.forEach(function (layer) {
      if (layer["source-layer"] !== "boundary" || !/^boundary_country/.test(layer.id)) return;
      var f = map.getFilter(layer.id);
      map.setFilter(layer.id, ["all", f || true, ["!", ["has", "claimed_by"]]]);
    });
  }

  // Ukraine's border, Crimea included: a thick line split lengthwise, blue on
  // the outside and yellow on the inside (outer rings run counter-clockwise).
  function ukraineBorderData() {
    var ua = state.admin0 && state.admin0.UA;
    return ua ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: ua.geometry, properties: {} }] } : EMPTY;
  }

  function addUkraineBorder(before) {
    var half = num("--map-line-ua-half", 2.5);
    map.addSource("ua-border", { type: "geojson", data: ukraineBorderData() });
    [["ua-border-blue", "--map-ua-blue", half / 2], ["ua-border-yellow", "--map-ua-yellow", -half / 2]].forEach(function (l) {
      map.addLayer({
        id: l[0], type: "line", source: "ua-border", layout: { "line-join": "round" },
        paint: { "line-color": token(l[1]), "line-width": half, "line-offset": l[2] }
      }, before);
    });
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

  // Alert areas: places and region shading (docs/design/capf-map.md, "Alert areas") ----
  function num(name, fallback) {
    var v = parseFloat(token(name));
    return isFinite(v) ? v : fallback;
  }

  function sevColour(prop) {
    var e = ["match", ["get", prop]];
    SEVERITIES.forEach(function (s) { e.push(s, token("--sev-" + s.toLowerCase())); });
    e.push(token("--sev-unknown"));
    return e;
  }

  function stripeImage(colour) {
    var gap = num("--map-stripe-gap", 6) * 2;
    var size = gap * 2;
    var c = document.createElement("canvas");
    c.width = c.height = size;
    var g = c.getContext("2d");
    g.globalAlpha = num("--map-stripe-opacity", 0.5);
    g.strokeStyle = colour;
    g.lineWidth = num("--map-stripe-width", 3);
    for (var i = -size; i <= size * 2; i += gap) {
      g.beginPath(); g.moveTo(i, size); g.lineTo(i + size, 0); g.stroke();
    }
    return g.getImageData(0, 0, size, size);
  }

  function chipImage(pin, dashed) {
    // Neutral count chip: never coloured, colour means severity only. The pin variant
    // (Lucide map-pin before the number) marks "somewhere in this country"; the dashed
    // variant counts automatic signals, with the dash of the "Automatic" line.
    var r = num("--map-chip-radius", 12), b = num("--map-chip-border", 1), w = b * 2;
    var extra = pin ? r : 0;
    var c = document.createElement("canvas");
    c.width = (r + w) * 4 + extra * 2;
    c.height = (r + w) * 4;
    var g = c.getContext("2d");
    g.scale(2, 2);
    g.beginPath();
    g.arc(r + w, r + w, r, Math.PI / 2, Math.PI * 1.5);
    g.arc(r + w + extra, r + w, r, Math.PI * 1.5, Math.PI / 2);
    g.closePath();
    g.fillStyle = token("--color-surface-1");
    g.fill();
    g.lineWidth = b;
    g.strokeStyle = token("--color-border-strong");
    if (dashed) g.setLineDash(dashOf("automatic").map(function (d) { return d * b; }));
    g.stroke();
    if (pin) pinGlyph(g, w + r * 0.8, r + w, r);
    return g.getImageData(0, 0, c.width, c.height);
  }

  function pinGlyph(g, x, y, s) {
    // Lucide "map-pin" (24 px grid), scaled to s px and centred on x, y.
    g.save();
    g.translate(x - s / 2, y - s / 2);
    g.scale(s / 24, s / 24);
    g.strokeStyle = token("--color-text");
    g.lineWidth = 2;
    g.lineCap = "round";
    g.lineJoin = "round";
    g.stroke(new Path2D("M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"));
    g.beginPath();
    g.arc(12, 10, 3, 0, Math.PI * 2);
    g.stroke();
    g.restore();
  }

  var EMPTY = { type: "FeatureCollection", features: [] };

  function addAlertLayers() {
    if (map.getSource("regions")) return;
    var before = firstSymbolLayer();
    var Z = num("--map-zoom-regions", 3.5);
    SEVERITIES.forEach(function (s) {
      if (!map.hasImage("stripe-" + s)) {
        map.addImage("stripe-" + s, stripeImage(token("--sev-" + s.toLowerCase())), { pixelRatio: 2 });
      }
    });
    if (!map.hasImage("count-chip")) map.addImage("count-chip", chipImage(false), { pixelRatio: 2 });
    if (!map.hasImage("count-chip-pin")) map.addImage("count-chip-pin", chipImage(true), { pixelRatio: 2 });
    if (!map.hasImage("count-chip-signal")) map.addImage("count-chip-signal", chipImage(false, true), { pixelRatio: 2 });
    map.addSource("countries", { type: "geojson", data: EMPTY, promoteId: "cc" });
    map.addSource("regions", { type: "geojson", data: EMPTY, promoteId: "rid" });
    map.addSource("outlines", { type: "geojson", data: EMPTY, promoteId: "oid" });
    map.addSource("counts", { type: "geojson", data: EMPTY });
    var dash = token("--map-line-matched-dash").split(/\s+/).map(Number).filter(isFinite);
    var hoverFill = ["case", ["boolean", ["feature-state", "hover"], false],
      num("--map-region-fill-opacity-hover", 0.46), num("--map-region-fill-opacity", 0.34)];
    var nothing = ["literal", []];
    [
      { id: "country-fill", type: "fill", source: "countries", maxzoom: Z, filter: ["has", "sev"],
        paint: { "fill-color": sevColour("sev"), "fill-opacity": num("--map-country-fill-opacity", 0.42) } },
      { id: "country-line", type: "line", source: "countries", maxzoom: Z, filter: ["has", "sev"],
        paint: { "line-color": sevColour("sev"), "line-width": num("--map-line-country", 1) } },
      { id: "stripe-fill", type: "fill", source: "countries", minzoom: Z, filter: ["has", "stripe"],
        paint: { "fill-pattern": ["concat", "stripe-", ["get", "stripe"]] } },
      { id: "stripe-line", type: "line", source: "countries", minzoom: Z, filter: ["has", "stripe"],
        paint: { "line-color": sevColour("stripe"), "line-width": num("--map-line-region", 1.25) } },
      { id: "region-fill", type: "fill", source: "regions", minzoom: Z,
        paint: { "fill-color": sevColour("sev"), "fill-opacity": hoverFill } },
      { id: "region-line", type: "line", source: "regions", minzoom: Z,
        paint: { "line-color": sevColour("sev"), "line-width": num("--map-line-region", 1.25), "line-dasharray": dash } },
      { id: "outline-fill", type: "fill", source: "outlines", minzoom: Z,
        paint: { "fill-color": sevColour("severity"), "fill-opacity": hoverFill } },
      { id: "outline-line", type: "line", source: "outlines", minzoom: Z, layout: { "line-join": "round" },
        paint: { "line-color": sevColour("severity"), "line-width": widthExpr(0) } },
      { id: "related-fill", type: "fill", source: "regions", filter: ["in", ["get", "rid"], nothing],
        paint: { "fill-color": token("--color-text"), "fill-opacity": num("--map-related-fill-opacity", 0.16) } },
      { id: "related-line", type: "line", source: "regions", filter: ["in", ["get", "rid"], nothing],
        paint: { "line-color": token("--color-text-muted"), "line-width": num("--map-line-related", 1.5) } },
      { id: "selected-region", type: "line", source: "regions", filter: ["==", ["get", "rid"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected", 3) } },
      { id: "selected-outline", type: "line", source: "outlines", filter: ["==", ["get", "oid"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected", 3) } },
      { id: "selected-country", type: "line", source: "countries", filter: ["==", ["get", "cc"], ""],
        paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected", 3) } }
    ].forEach(function (l) { map.addLayer(l, before); });
    addPlaceFocusLayers();
    addUkraineBorder(before);
    // Counts sit above the basemap labels; they hide each other instead of overlapping.
    map.addLayer({
      id: "count-chips", type: "symbol", source: "counts",
      filter: ["case", ["==", ["get", "world"], true], ["<", ["zoom"], Z], [">=", ["zoom"], Z]],
      layout: {
        "icon-image": ["case", ["get", "loose"], "count-chip-pin", "count-chip"],
        "text-field": ["to-string", ["get", "count"]],
        // On the pin chip the number sits right of the pin (offset in ems: half the pin).
        "text-offset": ["case", ["get", "loose"], ["literal", [0.5, 0]], ["literal", [0, 0]]],
        "text-font": ["Noto Sans Bold"], "text-size": num("--map-chip-text-size", 12), "symbol-sort-key": ["get", "rank"],
        "icon-allow-overlap": false, "text-allow-overlap": false
      },
      paint: { "text-color": token("--color-text") }
    });
    render();
  }

  // Data model: alerts (state.features) and their areas (state.areas).
  function areasFromAlerts(features) {
    // Older data files have no areas.geojson: use the alert's own fields.
    var out = [];
    features.forEach(function (f) {
      var p = f.properties;
      var list = p.areas && p.areas.length ? p.areas : [{ name: p.area, region_ids: [], match: p.area_shape ? "outline" : "none" }];
      list.forEach(function (a, n) {
        out.push({ type: "Feature", id: p.id + "#" + n,
          geometry: a.match === "outline" && list.length === 1 && p.area_shape ? f.geometry : null,
          properties: { alert_id: p.id, area_name: a.name, match: a.match, region_ids: a.region_ids || [],
            severity: p.severity, country_code: p.country_code } });
      });
    });
    return out;
  }

  function indexBoundaries(admin1, admin0) {
    state.admin1 = {};
    state.boxes = null;
    ((admin1 && admin1.features) || []).forEach(function (f) { state.admin1[f.properties.id] = f; });
    state.admin0 = {};
    ((admin0 && admin0.features) || []).forEach(function (f) {
      var best = null, area = -1;
      var polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
      polys.forEach(function (poly) {
        var b = bbox({ coordinates: poly[0] });
        var a = (b[2] - b[0]) * (b[3] - b[1]);
        if (a > area) { area = a; best = b; }
      });
      f.properties.centre = best ? [(best[0] + best[2]) / 2, (best[1] + best[3]) / 2] : null;
      state.admin0[f.properties.cc] = f;
    });
    if (map && map.getSource && map.getSource("ua-border")) map.getSource("ua-border").setData(ukraineBorderData());
  }

  function worse(a, b) { return a && sevRank(a) <= sevRank(b) ? a : b; }

  function drawPlaces(shown) {
    var ids = {};
    shown.forEach(function (f) { ids[f.properties.id] = true; });
    var regions = {}, countries = {}, outlines = [];
    shown.forEach(function (f) {
      var p = f.properties;
      var c = countries[p.country_code] = countries[p.country_code] || { sev: null, count: 0, loose: 0, stripe: null };
      c.sev = worse(c.sev, sevKey(p.severity));
      c.count += 1;
      if (p.placement === "none" || (!p.placement && !p.area_shape && !(p.areas || []).length)) {
        c.loose += 1;
        c.stripe = worse(c.stripe, sevKey(p.severity));
      }
    });
    state.areas.forEach(function (a) {
      var p = a.properties;
      if (!ids[p.alert_id]) return;
      if (p.match === "outline" && a.geometry) {
        outlines.push({ type: "Feature", geometry: a.geometry,
          properties: { oid: a.id, alert_id: p.alert_id, severity: sevKey(p.severity), name: p.area_name } });
      }
      (p.region_ids || []).forEach(function (rid) {
        if (!state.admin1[rid]) return;
        var r = regions[rid] = regions[rid] || { sev: null, alerts: {}, how: {} };
        r.sev = worse(r.sev, sevKey(p.severity));
        r.alerts[p.alert_id] = true;
        r.how[p.match] = true;
      });
    });
    // An alert placed only on regions we do not have counts as "somewhere in the country".
    shown.forEach(function (f) {
      var p = f.properties;
      if (p.placement !== "region") return;
      var drawn = state.areas.some(function (a) {
        return a.properties.alert_id === p.id && (a.properties.region_ids || []).some(function (r) { return state.admin1[r]; });
      });
      if (!drawn) {
        var c = countries[p.country_code];
        c.loose += 1;
        c.stripe = worse(c.stripe, sevKey(p.severity));
      }
    });
    outlines.sort(function (a, b) { return sevRank(b.properties.severity) - sevRank(a.properties.severity); });
    state.regionAlerts = regions;
    state.countryAlerts = countries;
    drawCapSymbols(outlines);

    var regionFC = Object.keys(regions).map(function (rid) {
      var r = regions[rid], g = state.admin1[rid];
      return { type: "Feature", geometry: g.geometry, properties: { rid: rid, sev: r.sev,
        count: Object.keys(r.alerts).length, rank: sevRank(r.sev) } };
    }).sort(function (a, b) { return b.properties.rank - a.properties.rank; });
    var countryFC = Object.keys(countries).filter(function (cc) { return state.admin0[cc]; }).map(function (cc) {
      var c = countries[cc], props = { cc: cc, sev: c.sev, count: c.count };
      if (c.loose) { props.stripe = c.stripe; props.loose = c.loose; }
      return { type: "Feature", geometry: state.admin0[cc].geometry, properties: props };
    });
    var counts = [];
    regionFC.forEach(function (f) {
      var info = state.admin1[f.properties.rid].properties;
      if (f.properties.count > 1 && info.lon != null) {
        counts.push(point([info.lon, info.lat], f.properties.count, f.properties.rank, false));
      }
    });
    countryFC.forEach(function (f) {
      var centre = state.admin0[f.properties.cc].properties.centre;
      if (!centre) return;
      if (f.properties.count > 1) counts.push(point(centre, f.properties.count, sevRank(f.properties.sev), true));
      // A striped country always gets its pin chip: the pin says "somewhere in this country".
      if (f.properties.loose > 0) counts.push(point(centre, f.properties.loose, sevRank(f.properties.stripe), false, true));
    });
    if (map && map.getSource("regions")) {
      map.getSource("countries").setData({ type: "FeatureCollection", features: countryFC });
      map.getSource("regions").setData({ type: "FeatureCollection", features: regionFC });
      map.getSource("outlines").setData({ type: "FeatureCollection", features: outlines });
      map.getSource("counts").setData({ type: "FeatureCollection", features: counts });
      highlight();
    }
  }

  function point(c, count, rank, world, loose) {
    return { type: "Feature", geometry: { type: "Point", coordinates: c },
      properties: { count: count, rank: rank, world: world, loose: !!loose } };
  }

  // Places ---------------------------------------------------------------------------
  function alertsOf(ids) {
    return Object.keys(ids).map(function (id) { return state.byId[id]; })
      .filter(function (f) { return f && matches(f); }).sort(bySeverity);
  }

  function regionPlace(rid) {
    var info = state.admin1[rid].properties;
    var r = (state.regionAlerts || {})[rid] || { alerts: {}, how: {} };
    return { kind: "region", key: rid, name: info.name, country: (state.names || {})[info.cc] || info.cc,
      cc: info.cc, alerts: alertsOf(r.alerts), how: r.how.name ? "name" : "code" };
  }

  function outlinePlace(oid) {
    var a = state.areas.filter(function (x) { return x.id === oid; })[0];
    var f = state.byId[a.properties.alert_id];
    return { kind: "outline", key: oid, name: a.properties.area_name || f.properties.area || "Area not given",
      country: f.properties.country, cc: f.properties.country_code, alerts: [f], how: "outline" };
  }

  // A country as a place. By default only the alerts Zarzari could not place on a region
  // (the striped fill); with all = true every alert in the country (a click at world zoom).
  function countryPlace(cc, all) {
    var list = state.features.filter(function (f) {
      var p = f.properties;
      return p.country_code === cc && matches(f) && (all || p.placement === "none" || !p.placement && !p.area_shape);
    }).sort(bySeverity);
    var name = (state.names || {})[cc] || cc;
    return { kind: "country", key: cc, name: name, country: "", cc: cc, alerts: list, how: "none", all: !!all };
  }

  function placeTitle(place) { return place.country ? place.name + ", " + place.country : place.name; }

  // A long title (often a raw CAP areaDesc) is clamped to two lines; the full text is
  // shown once in the body as a .where line, so nothing is lost.
  var LONG_TITLE = 60;
  function isLongTitle(place) { return placeTitle(place).length > LONG_TITLE; }

  // Splits an area name at commas that are not inside brackets:
  // "Antioquia (San Francisco, Cocorná), Caldas" -> ["Antioquia (San Francisco, Cocorná)", "Caldas"].
  function topLevelParts(text) {
    var parts = [], depth = 0, cur = "";
    String(text).split("").forEach(function (ch) {
      if (ch === "(" || ch === "[") depth++;
      if ((ch === ")" || ch === "]") && depth > 0) depth--;
      if (ch === "," && depth === 0) { parts.push(cur.trim()); cur = ""; return; }
      cur += ch;
    });
    parts.push(cur.trim());
    return parts.filter(function (s) { return s; });
  }

  // Title that names the place in at most two lines: a long list of areas becomes
  // "First area and N more, Country". The full name stays in placeTitle().
  function shortTitle(place) {
    var full = placeTitle(place);
    if (full.length <= LONG_TITLE) return full;
    var parts = topLevelParts(place.name);
    if (parts.length < 2) return full;
    return parts[0] + " and " + (parts.length - 1) + " more" + (place.country ? ", " + place.country : "");
  }

  function titleHtml(place) {
    return '<h2 class="place-title' + (isLongTitle(place) ? " place-title-long" : "") + '" title="' +
      esc(placeTitle(place)) + '">' + esc(shortTitle(place)) + "</h2>";
  }

  function whereHtml(text) {
    return '<p class="where">' + icon("map-pin") + "<span>" + esc(text) + "</span></p>";
  }

  function otherAreas(f, place) {
    var out = [];
    state.areas.forEach(function (a) {
      var p = a.properties;
      if (p.alert_id !== f.properties.id) return;
      (p.region_ids || []).forEach(function (rid) {
        if (rid !== place.key && state.admin1[rid] && out.indexOf(rid) < 0) out.push(rid);
      });
    });
    return out;
  }

  function matchNote(place, f) {
    if (place.kind === "country" && place.all) return "";
    if (place.kind === "country") {
      return '<p class="match-note">' + icon("map-pin") + "<span>These alerts do not give an area Zarzari can place. They apply somewhere in " +
        esc(place.name) + ": the area each authority names is shown with the alert.</span></p>";
    }
    if (place.kind === "outline") return "";
    var how = place.how;
    if (f) {
      var hows = {};
      state.areas.forEach(function (a) {
        if (a.properties.alert_id === f.properties.id && (a.properties.region_ids || []).indexOf(place.key) >= 0) hows[a.properties.match] = true;
      });
      how = hows.code ? "code" : hows.name ? "name" : how;
    }
    return '<p class="match-note">' + icon("info") + "<span>" + (how === "name" ?
      "Matched by Zarzari from the place name in the alert. The border is approximate." :
      "Matched by Zarzari from the region code in the alert. The border is approximate.") + "</span></p>";
  }

  function untilText(p) {
    if (!p.expires) return "No expiry given";
    var d = new Date(p.expires);
    return "Until " + d.toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" }) +
      " (" + relTime(p.expires) + ")";
  }

  function listHtml(place) {
    var html = titleHtml(place) +
      '<p class="place-count">' + plural(place.alerts.length, "active alert", "active alerts") +
      (place.alerts.length > 1 ? ", most severe first" : "") + "</p>" + '<ul class="alert-list">';
    place.alerts.forEach(function (f, i) {
      var p = f.properties;
      html += '<li><button class="alert-row" type="button" data-index="' + i + '">' +
        '<span class="alert-row-top">' + badge(p) + '<span class="hazard">' + esc(p.event) + "</span>" +
        icon("chevron-left", "sm", "go") + "</span>" +
        '<span class="until">' + icon("clock") + esc(untilText(p)) + "</span>" +
        (place.kind === "country" && p.area ? '<span class="area">' + icon("map-pin") + " " + esc(String(p.area).slice(0, 160)) + "</span>" : "") +
        "</button></li>";
    });
    html += '</ul><div class="links">';
    var seen = {};
    place.alerts.forEach(function (f) {
      var p = f.properties, url = safeUrl(p.register_url) || safeUrl(p.link);
      if (!p.authority || seen[p.authority] || !url) return;
      seen[p.authority] = true;
      html += '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + icon("external-link") +
        "Official alerts: " + esc(p.authority) + "</a>";
    });
    html += "</div>";
    if (isLongTitle(place)) html += whereHtml(placeTitle(place));
    return html + '<div class="also">' + matchNote(place) + "</div>";
  }

  function detailHtml(place, f) {
    var p = f.properties;
    var link = safeUrl(p.link), web = safeUrl(p.web), reg = safeUrl(p.register_url);
    var others = otherAreas(f, place);
    var n = place.alerts.indexOf(f);
    var html = titleHtml(place) +
      '<p class="place-count">' + (place.alerts.length > 1 ? "Alert " + (n + 1) + " of " + place.alerts.length : "1 active alert") + "</p>" +
      '<div class="place-alert"><div class="badge-row">' + badge(p) + '<span class="hazard">' + esc(p.event) + "</span>";
    if (!isEnglish(p)) {
      html += '<span class="lang-tag" title="The authority gives this alert in ' + esc(languageName(p.language)) +
        ' only">' + icon("languages") + esc(languageName(p.language)) + "</span>";
    }
    html += '</div><h3 class="alert-title" id="alert-headline">' + esc(p.headline) + "</h3></div>" +
      matchNote(place, f) +
      '<dl class="facts">' +
      "<dt>Issued</dt><dd>" + fmtTime(p.sent) + ' <span class="rel">(' + esc(relTime(p.sent)) + ")</span></dd>" +
      "<dt>Expires</dt><dd>" + fmtTime(p.expires) + (p.expires ? ' <span class="rel">(' + esc(relTime(p.expires)) + ")</span>" : "") + "</dd>" +
      "<dt>Urgency</dt><dd>" + esc(p.urgency) + "</dd>" +
      "<dt>Certainty</dt><dd>" + esc(p.certainty) + "</dd></dl>";
    // The area text comes after the facts, so the badge and Expires stay above the fold.
    if (place.kind === "country" && p.area) html += whereHtml(p.area);
    else if (isLongTitle(place)) html += whereHtml(placeTitle(place));
    if (!isEnglish(p)) html += '<p class="note">Shown in the original language. Zarzari does not translate alerts.</p>';
    if (p.description) html += '<div class="text-block"><h3>What is happening</h3>' + esc(p.description) + "</div>";
    if (p.instruction) html += '<div class="text-block"><h3>What to do</h3>' + esc(p.instruction) + "</div>";
    html += '<p class="issuer">' + icon("building-2") + "<span><strong>Issued by " + esc(p.authority) + "</strong>" +
      esc(p.country) + "</span></p>" + '<div class="links">';
    if (link) html += '<a class="btn btn-primary btn-block" href="' + esc(link) + '" target="_blank" rel="noopener">' + icon("external-link") + "Official alert (original message)</a>";
    if (web) html += '<a href="' + esc(web) + '" target="_blank" rel="noopener">' + icon("external-link") + "Issuing authority website</a>";
    if (reg) html += '<a href="' + esc(reg) + '" target="_blank" rel="noopener">' + icon("external-link") + "Authority in the WMO register</a>";
    html += "</div>";
    if (others.length) {
      html += '<div class="also"><button class="also-btn" type="button" aria-expanded="' + !!state.place.expanded +
        '" aria-controls="also-list">' + icon("layers") + "Also affects " + plural(others.length, "other area", "other areas") +
        icon("chevron-down", "sm", "chev") + "</button>" +
        '<ul class="area-list" id="also-list"' + (state.place.expanded ? "" : " hidden") + ">" +
        others.map(function (rid) {
          return '<li><button type="button" data-region="' + esc(rid) + '">' + icon("map-pin") +
            esc(state.admin1[rid].properties.name) + "</button></li>";
        }).join("") + "</ul></div>";
    }
    return html;
  }

  function renderPlace(focus) {
    var sp = state.place;
    if (!sp) return;
    var place = sp.place;
    var body = el("detail-body");
    delete el("detail-panel").dataset.signal;
    delete el("detail-panel").dataset.counted;
    if (sp.view && !sp.alert) {
      body.innerHTML = placeViewHtml(place.key);
      el("detail-back").hidden = true;
    } else if (sp.alert) {
      body.innerHTML = detailHtml(place, sp.alert);
      el("detail-back").hidden = !sp.view && place.alerts.length < 2;
      el("detail-back-text").textContent = sp.view ? "Back to " + place.name : "All alerts in " + place.name;
    } else {
      body.innerHTML = listHtml(place);
      el("detail-back").hidden = true;
    }
    el("detail-title").textContent = placeTitle(place);
    if (el("detail-panel").hidden || focus) openPanel("detail-panel");
    highlight();
    if (sp.expanded && el("also-list")) el("also-list").scrollIntoView({ block: "nearest" });
  }

  function selectPlace(place, alert) {
    if (!place.alerts.length) { closePanel("detail-panel"); return; }
    state.lastCountry = place.cc;
    state.place = { place: place, alert: alert || (place.alerts.length === 1 && place.kind !== "country" ? place.alerts[0] : null), expanded: false };
    renderPlace(true);
    fitPlace(place);
  }

  function placeBounds(place, extra) {
    var boxes = [];
    function add(g) { if (g) boxes.push(bbox(g)); }
    if (place.kind === "region") add(state.admin1[place.key].geometry);
    if (place.kind === "outline") state.areas.forEach(function (a) { if (a.id === place.key) add(a.geometry); });
    if (place.kind === "country" && state.admin0[place.key]) add(state.admin0[place.key].geometry);
    (extra || []).forEach(function (rid) { add(state.admin1[rid].geometry); });
    return unionBox(boxes);
  }

  // Keep the place in view beside the panel (desktop) or above the sheet (phone).
  function fitPlace(place, extra) {
    if (!map) return;
    var b = placeBounds(place, extra);
    if (!isFinite(b[0])) return;
    var bounds = [[b[0], b[1]], [b[2], b[3]]];
    var panelEl = el("detail-panel"), duration = CFG.data ? 0 : 600;
    if (window.matchMedia("(max-width: 767px)").matches) { fitPlacePhone(bounds, panelEl, duration); return; }
    var panel = panelEl.getBoundingClientRect(), gap = px("--map-fit-gap");
    // Left: the info and filter cards are one panel width wide.
    var pad = { top: px("--map-fit-top"), bottom: px("--map-fit-bottom"),
      left: px("--panel-width") + 3 * gap, right: Math.round(panel.width) + 3 * gap };
    try {
      map.fitBounds(bounds, { padding: pad, maxZoom: 6, duration: duration });
    } catch (e) {
      map.fitBounds(bounds, { padding: gap, maxZoom: 6, duration: 0 });
    }
  }

  // Phone: fit the place into the strip between the summary bar and the sheet.
  // The sheet's top comes from its layout height (it is pinned to the screen's bottom edge), not from
  // its rect, so the slide-up animation does not change the measurement.
  function fitPlacePhone(bounds, panelEl, duration) {
    var gap = px("--map-fit-gap-phone"), h = window.innerHeight, w = window.innerWidth;
    var under = el("cards");
    var stripTop = under ? Math.max(0, Math.round(under.getBoundingClientRect().bottom)) : 0;
    var stripBottom = panelEl.hidden ? h : h - panelEl.offsetHeight;
    var pad = { top: stripTop + gap, bottom: h - stripBottom + gap, left: gap, right: gap };
    var cam = null;
    if (pad.top + pad.bottom < h && 2 * gap < w) {
      try { cam = map.cameraForBounds(bounds, { padding: pad, maxZoom: 6 }); } catch (e) { cam = null; }
    }
    if (cam && isFinite(cam.zoom)) {
      map.fitBounds(bounds, { padding: pad, maxZoom: 6, duration: duration });
      return;
    }
    // Strip too small to fit the place: put its centre in the middle of the strip.
    map.easeTo({
      center: [(bounds[0][0] + bounds[1][0]) / 2, (bounds[0][1] + bounds[1][1]) / 2],
      zoom: 6, offset: [0, Math.round((stripTop + stripBottom) / 2 - h / 2)], duration: duration,
    });
  }

  function highlight() {
    drawPlaceFocus();
    syncUrl();
    if (!map || !map.getLayer("selected-region")) return;
    var sp = state.place, place = sp && sp.place;
    map.setFilter("selected-region", ["==", ["get", "rid"], place && place.kind === "region" ? place.key : ""]);
    map.setFilter("selected-outline", ["==", ["get", "oid"], place && place.kind === "outline" ? place.key : ""]);
    map.setFilter("selected-country", ["==", ["get", "cc"], place && place.kind === "country" ? place.key : ""]);
    var rel = sp && sp.alert ? otherAreas(sp.alert, place) : [];
    ["related-fill", "related-line"].forEach(function (id) { map.setFilter(id, ["in", ["get", "rid"], ["literal", rel]]); });
  }

  // Opens one alert: at its first drawn place (used by search results and tools).
  function openAlert(f) {
    var p = f.properties;
    var areas = state.areas.filter(function (a) { return a.properties.alert_id === p.id; });
    var outline = areas.filter(function (a) { return a.properties.match === "outline" && a.geometry; })[0];
    var rid = null;
    areas.some(function (a) { return (a.properties.region_ids || []).some(function (r) { if (state.admin1[r]) { rid = r; return true; } return false; }); });
    var place = outline ? outlinePlace(outline.id) : rid ? regionPlace(rid) : countryPlace(p.country_code);
    if (place.alerts.indexOf(f) < 0) place.alerts = [f].concat(place.alerts);
    selectPlace(place, f);
  }

  function placesInView() {
    if (!map) return;
    var b = map.getBounds();
    var inView = function (bb) { return boxInView(bb, b); };
    var places = [];
    Object.keys(state.regionAlerts || {}).forEach(function (rid) {
      if (inView(bbox(state.admin1[rid].geometry))) places.push(regionPlace(rid));
    });
    state.areas.forEach(function (a) {
      if (a.properties.match === "outline" && a.geometry && state.byId[a.properties.alert_id] &&
          matches(state.byId[a.properties.alert_id]) && inView(bbox(a.geometry))) places.push(outlinePlace(a.id));
    });
    Object.keys(state.countryAlerts || {}).forEach(function (cc) {
      var c = state.countryAlerts[cc];
      if (c.loose && state.admin0[cc] && inView(bbox(state.admin0[cc].geometry))) places.push(countryPlace(cc));
    });
    places = places.filter(function (p) { return p.alerts.length; }).sort(function (a, b) {
      return sevRank(a.alerts[0].properties.severity) - sevRank(b.alerts[0].properties.severity) || a.name.localeCompare(b.name);
    }).slice(0, 60);
    state.place = null;
    highlight();
    var body = el("detail-body");
    body.innerHTML = '<h2 class="place-title">Places with alerts in view</h2>' +
      '<p class="place-count">' + (places.length ? plural(places.length, "place", "places") + ", most severe first" : "No active alerts in this area.") + "</p>" +
      '<ul class="alert-list">' + places.map(function (p, i) {
        var top = p.alerts[0].properties;
        return '<li><button class="alert-row" type="button" data-place="' + i + '"><span class="alert-row-top">' + badge(top) +
          '<span class="hazard" title="' + esc(placeTitle(p)) + '">' + esc(shortTitle(p)) + "</span></span>" +
          '<span class="until">' + esc(plural(p.alerts.length, "alert", "alerts")) + "</span></button></li>";
      }).join("") + "</ul>";
    state.inView = places;
    delete el("detail-panel").dataset.signal;
    delete el("detail-panel").dataset.counted;
    el("detail-back").hidden = true;
    el("detail-title").textContent = "Places with alerts in view";
    openPanel("detail-panel");
  }

  var hovered = null;
  function hover(h, pt) {
    if (hovered) map.setFeatureState({ source: hovered.src, id: hovered.id }, { hover: false });
    hovered = h;
    var label = el("hover-label");
    if (!h) { label.hidden = true; return; }
    map.setFeatureState({ source: h.src, id: h.id }, { hover: true });
    label.innerHTML = "<strong>" + esc(h.name) + '</strong><span class="sev">' +
      icon(ICONS[h.sev], "sm", "sev-text-" + h.sev) + esc(h.sev + (isCounted(h.sev) ? "" : " · not counted")) + "</span>";
    label.style.left = pt.x + "px";
    label.style.top = pt.y + "px";
    label.hidden = false;
  }

  function wireMapPlaces() {
    var fine = window.matchMedia("(hover: hover)").matches;
    ["region-fill", "outline-fill", "stripe-fill", "country-fill"].forEach(function (id) {
      map.on("mouseenter", id, function () { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", id, function () { map.getCanvas().style.cursor = ""; hover(null); });
    });
    map.on("mousemove", "region-fill", function (e) {
      if (!fine) return;
      var p = e.features[0].properties;
      hover({ src: "regions", id: p.rid, name: state.admin1[p.rid].properties.name, sev: p.sev }, e.point);
    });
    map.on("mousemove", "outline-fill", function (e) {
      if (!fine) return;
      var p = e.features[0].properties;
      hover({ src: "outlines", id: p.oid, name: p.name || "Alert area", sev: p.severity }, e.point);
    });
    wireSignalLayers(fine);
    map.on("click", function (e) {
      // A hazard symbol wins over the areas under it.
      var symbols = SIGNAL_SOURCES.reduce(function (all, id) { return all.concat(symbolLayers(id)); }, [])
        .filter(function (l) { return map.getLayer(l); });
      var sym = symbols.length ? map.queryRenderedFeatures(e.point, { layers: symbols }) : [];
      if (sym.length) {
        // A symbol inside a region opens that place; one outside every region opens alone.
        var sp0 = sym[0].properties;
        if (sp0.rid && state.admin1[sp0.rid]) openPlaceView(sp0.rid); else openSignal(sp0);
        return;
      }
      // The most specific place wins: authority outline, then region, then country.
      var layers = ["outline-fill", "region-fill", "stripe-fill", "country-fill"].filter(function (l) { return map.getLayer(l); });
      var hit = map.queryRenderedFeatures(e.point, { layers: layers });
      if (!hit.length) { openPlaceView(regionAt(e.lngLat)); return; }
      var order = function (f) { return layers.indexOf(f.layer.id) * 10 + sevRank(f.properties.severity || f.properties.sev); };
      hit.sort(function (a, b) { return order(a) - order(b); });
      var f = hit[0], id = f.layer.id;
      if (id === "outline-fill") selectPlace(outlinePlace(f.properties.oid));
      else if (id === "region-fill") openPlaceView(f.properties.rid);
      else if (id === "stripe-fill") selectPlace(countryPlace(f.properties.cc));
      // World zoom: one click opens the whole country, every alert in it, and zooms to it.
      else selectPlace(countryPlace(f.properties.cc, true));
    });
  }

  function initMap() {
    try {
      map = new maplibregl.Map({
        container: "map",
        style: CFG.style || STYLE_URL,
        center: state.share && state.share.map ? state.share.map.center : WORLD.center,
        zoom: state.share && state.share.map ? state.share.map.zoom : WORLD.zoom,
        minZoom: 1,
        maxZoom: 14,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        attributionControl: {
          compact: true,
          customAttribution: '<a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener">Boundaries: Natural Earth</a>'
        }
      });
    } catch (e) {
      console.error(e);
      setState("error", "The map cannot be shown in this browser",
        "Your browser does not support the map drawing (WebGL). Try another browser or device.", null);
      return false;
    }
    map.touchZoomRotate.disableRotation();
    map.keyboard.enable();
    watchAttribution();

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
      if (!fellBack) { englishLabels(); waterColour(); hideClaimedBorders(); }
      addAlertLayers();
      addSourceLayers();
    });

    wireMapPlaces();
    map.on("moveend", checkEmptyView);
    map.on("moveend", syncUrl);
    map.on("dragstart", foldCardsOnPhone);
    map.on("zoomstart", function (e) { if (e.originalEvent) foldCardsOnPhone(); });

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
      (state.lessSevere || isCounted(p.severity)) &&
      (!state.event || p.event === state.event) &&
      (!state.country || p.country_code === state.country) &&
      (!state.hazardType || capHazard(p) === state.hazardType);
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
    if (!chips.children.length) {
      var none = document.createElement("p");
      none.className = "filter-empty";
      none.textContent = "No severities in the current alerts.";
      chips.appendChild(none);
    }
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
    drawPlaces(shown);
    if (state.place && !el("detail-panel").hidden) {
      var keep = state.place.place;
      var fresh = keep.kind === "region" ? regionPlace(keep.key) : keep.kind === "country" ? countryPlace(keep.key, keep.all) : keep;
      if (!fresh.alerts.length && !state.place.view) closePanel("detail-panel", true);
      else {
        state.place.place = fresh;
        if (state.place.alert && fresh.alerts.indexOf(state.place.alert) < 0) state.place.alert = null;
        renderPlace(false);
      }
    }

    var total = state.features.length;
    el("result-line").textContent = "Showing " + shown.length.toLocaleString("en-GB") + " of " +
      plural(total, "alert", "alerts") + " in " + plural(countriesOf(shown), "country", "countries") + ".";
    el("f-done").textContent = "Show " + plural(shown.length, "alert", "alerts");
    filterSummary();

    if (!total && otherHazardsShown()) {
      // No CAP alert, but another ticked hazard source has items on the map: no empty card.
      setState(null);
    } else if (!total) {
      setState("empty", "No active alerts right now",
        "No alert from the last 24 hours is in force. Checked " + relTime(state.status.generated) + ".", null);
    } else if (!shown.length) {
      setState("empty", "No alerts match these filters", "Try another severity, hazard type or country.",
        { label: "Clear filters", run: clearFilters });
    } else {
      setState(null);
    }
  }

  // True when a ticked hazard source other than CAP has items to draw.
  function otherHazardsShown() {
    return SIGNAL_SOURCES.some(function (id) {
      return !!(state.sources && state.sources[id]) && (state.signals[id] || []).length > 0;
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
    if (!state.ready || !map || map.getZoom() < 4 || !state.features.length || !isTicked("cap")) return;
    var b = map.getBounds();
    var any = state.features.some(function (f) {
      if (!matches(f)) return false;
      var bb = f.bbox || (f.bbox = bbox(f.geometry));
      return boxInView(bb, b);
    });
    if (!any) showToast("No active alerts in this area.", "search-x");
  }

  // Bounding box [west, south, east, north]. For shapes across the 180° line (the USA with
  // the Aleutians, Russia, Fiji) the narrower box is the one that wraps: then east > 180.
  function bbox(g) {
    var b = [Infinity, Infinity, -Infinity, -Infinity], w = Infinity, e = -Infinity;
    (function walk(c) {
      if (typeof c[0] === "number") {
        var x = c[0] < 0 ? c[0] + 360 : c[0];
        b[0] = Math.min(b[0], c[0]); b[1] = Math.min(b[1], c[1]);
        b[2] = Math.max(b[2], c[0]); b[3] = Math.max(b[3], c[1]);
        w = Math.min(w, x); e = Math.max(e, x);
      } else c.forEach(walk);
    })(g.coordinates);
    return e - w < b[2] - b[0] ? [w, b[1], e, b[3]] : b;
  }

  // One box around several boxes, wrapping across 180° when that is narrower.
  function unionBox(boxes) {
    var b = [Infinity, Infinity, -Infinity, -Infinity], s = b.slice();
    boxes.forEach(function (x) {
      // Shift every box that starts west of 0° (also one across 0°, like the UK).
      var y = x[0] < 0 ? [x[0] + 360, x[1], x[2] + 360, x[3]] : x;
      b = [Math.min(b[0], x[0]), Math.min(b[1], x[1]), Math.max(b[2], x[2]), Math.max(b[3], x[3])];
      s = [Math.min(s[0], y[0]), Math.min(s[1], y[1]), Math.max(s[2], y[2]), Math.max(s[3], y[3])];
    });
    return s[2] - s[0] < b[2] - b[0] ? s : b;
  }

  // Does box bb touch the visible map? Also checks the copies of bb one world to the
  // west and one world to the east (the map may be panned past 180°).
  function boxInView(bb, v) {
    return [0, -360, 360].some(function (d) {
      return !(bb[2] + d < v.getWest() || bb[0] + d > v.getEast() || bb[3] < v.getSouth() || bb[1] > v.getNorth());
    });
  }

  // Panels ---------------------------------------------------------------------
  var PANELS = ["filters-panel", "detail-panel", "soon-panel", "sources-panel", "countries-panel", "share-panel"];

  function isPhone() { return window.matchMedia("(max-width: 767px)").matches; }

  // On desktop the sources panel stays open beside the other panels; on the phone
  // it is a sheet like the others, so only one sheet is open at a time.
  function keepsOpen(id) { return id === "sources-panel" && !isPhone(); }

  function openPanel(id, focusEl) {
    PANELS.forEach(function (p) { if (p !== id && !keepsOpen(p)) closePanel(p, true); });
    if (el(id).hidden) state.opener = document.activeElement;
    foldCardsOnPhone();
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
    if (id === "filters-panel") delete p.dataset.only;
    document.querySelectorAll('[aria-controls="' + id + '"]').forEach(function (b) {
      if (b.hasAttribute("aria-expanded")) b.setAttribute("aria-expanded", "false");
    });
    if (id === "detail-panel") { state.place = null; delete p.dataset.signal; delete p.dataset.counted; highlight(); }
    // Desktop: the closed sources panel leaves its "Sources" button at the same place.
    if (id === "sources-panel") {
      el("sources-open").hidden = isPhone();
      if (!quiet && !isPhone()) { el("sources-open").focus(); return; }
    }
    if (!quiet && state.opener && document.body.contains(state.opener)) state.opener.focus();
  }

  function badge(p) {
    var s = sevKey(p.severity);
    return '<span class="badge sev-' + s + '">' + icon(ICONS[s]) + s + "</span>";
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
    var b = unionBox(list.map(function (f) { return f.bbox || (f.bbox = bbox(f.geometry)); }));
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

  // On phone the legend and the map controls sit above the attribution, which wraps
  // and collapses. Its height goes into --attrib-height (tokens.css) so nothing covers it.
  function watchAttribution() {
    var attrib = el("map").querySelector(".maplibregl-ctrl-attrib");
    if (!attrib || !window.ResizeObserver) return;
    new ResizeObserver(function () {
      document.documentElement.style.setProperty("--attrib-height", attrib.offsetHeight + "px");
    }).observe(attrib);
  }

  // Legend -------------------------------------------------------------------------
  // The legend minimizes to its head bar and opens again; it never disappears.
  function setLegend(open, remember) {
    el("legend-body").hidden = !open;
    el("legend").classList.toggle("is-min", !open);
    el("legend-toggle").setAttribute("aria-expanded", open ? "true" : "false");
    if (remember) {
      try { sessionStorage.setItem("capf-legend", open ? "open" : "min"); } catch (e) { /* private mode */ }
    }
  }

  function initialLegend() {
    var saved = null;
    try { saved = sessionStorage.getItem("capf-legend"); } catch (e) { /* private mode */ }
    setLegend(saved ? saved === "open" : !window.matchMedia("(max-width: 767px)").matches);
  }

  // Filters: on desktop each button opens its own dropdown with only that filter;
  // the phone "Filters" button (data-filter="all") opens every section in one sheet.
  var FILTER_TITLES = { country: "Country", event: "Hazard type", severity: "Severity" };

  function openFilter(btn) {
    var key = btn.dataset.filter, panel = el("filters-panel");
    var single = key !== "all" && !window.matchMedia("(max-width: 767px)").matches;
    if (!panel.hidden && (panel.dataset.only || "all") === (single ? key : "all")) {
      closePanel("filters-panel");
      return;
    }
    if (single) {
      panel.dataset.only = key;
      var bar = el("map").getBoundingClientRect();
      panel.style.setProperty("--pop-left", Math.round(btn.getBoundingClientRect().left - bar.left) + "px");
    } else {
      delete panel.dataset.only;
      panel.style.removeProperty("--pop-left");
    }
    el("filters-title").textContent = single ? FILTER_TITLES[key] : "Filters";
    el("f-reset-text").textContent = single ? "Clear" : "Clear filters";
    openPanel("filters-panel", key === "severity" ?
      (el("f-severity-chips").querySelector(".chip") || el("filters")) : key === "all" ? null : el("f-" + key));
    // Only the button whose dropdown is open shows as expanded. The phone sheet keeps
    // the state openPanel gave its Filters button.
    if (key === "all") return;
    document.querySelectorAll(".filter-btn").forEach(function (b) {
      b.setAttribute("aria-expanded", single && b === btn ? "true" : "false");
    });
  }

  function clearFilter(key) {
    if (key === "severity") {
      state.sev = {};
      document.querySelectorAll("#f-severity-chips .chip").forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
    } else {
      state[key] = "";
      el("f-" + key).value = "";
    }
    render();
  }

  // Wiring -------------------------------------------------------------------------
  function wire() {
    document.querySelectorAll("[data-filter]").forEach(function (b) {
      b.addEventListener("click", function () { openFilter(b); });
    });
    // A click on the map closes an open filter dropdown.
    el("map").addEventListener("pointerdown", function () {
      if (el("filters-panel").dataset.only) closePanel("filters-panel", true);
    });
    document.querySelectorAll('[data-open="soon-panel"]').forEach(function (b) {
      b.addEventListener("click", openSoon);
    });
    document.querySelectorAll("[data-close]").forEach(function (b) {
      b.addEventListener("click", function () { closePanel(b.closest(".panel").id); });
    });
    el("detail-back").addEventListener("click", function () {
      if (state.place) { state.place.alert = null; state.place.expanded = false; renderPlace(true); }
    });
    el("detail-body").addEventListener("click", function (e) {
      var row = e.target.closest("[data-index]");
      var also = e.target.closest(".also-btn");
      var reg = e.target.closest("[data-region]");
      var plc = e.target.closest("[data-place]");
      if (plc && state.inView) { selectPlace(state.inView[+plc.dataset.place]); return; }
      if (e.target.closest("[data-show-hidden]")) { showHiddenSources(); return; }
      if (!state.place) return;
      if (row) {
        state.place.alert = state.place.place.alerts[+row.dataset.index];
        state.place.expanded = false;
        renderPlace(true);
      } else if (also) {
        state.place.expanded = !state.place.expanded;
        renderPlace(false);
        if (state.place.expanded) fitPlace(state.place.place, otherAreas(state.place.alert, state.place.place));
        else fitPlace(state.place.place);
        el("detail-body").querySelector(".also-btn").focus();
      } else if (reg) {
        selectPlace(regionPlace(reg.dataset.region));
      }
    });
    el("places-toggle").addEventListener("click", placesInView);
    el("f-event").addEventListener("change", function () { state.event = this.value; render(); });
    el("f-country").addEventListener("change", function () {
      state.country = this.value;
      render();
      if (state.country) fitTo(state.features.filter(matches));
    });
    el("f-reset").addEventListener("click", function () {
      var only = el("filters-panel").dataset.only;
      if (only) clearFilter(only); else clearFilters();
    });
    el("f-done").addEventListener("click", function () { closePanel("filters-panel"); });
    el("search").addEventListener("submit", function (e) {
      e.preventDefault();
      search(el("search-input").value);
    });
    el("locate").addEventListener("click", locate);
    el("legend-toggle").addEventListener("click", function () {
      var open = el("legend-body").hidden;
      // Desktop: the legend and the sources panel share the left column, so opening
      // the legend folds the sources panel to its "Sources" button (owner, 21 Dec).
      if (open && !isPhone()) closePanel("sources-panel", true);
      setLegend(open, true);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      PANELS.forEach(function (p) { if (!el(p).hidden && !keepsOpen(p)) closePanel(p); });
    });
    initialLegend();
    wireSources();
    wireCards();
    wireMode();
    el("share-btn").addEventListener("click", shareView);
  }

  // Sources panel and source layers (docs/design/AGPT-97.md, AGPT-51) ----------------
  // Every source is a row with a tick box and its own map layer(s). Type labels,
  // availability and dates come from data/situation.json; nothing per source is
  // hard-coded there except the name on screen and where its points are.
  var TYPE_LABEL = { official: "Official", automatic: "Automatic", model: "Model", preliminary: "Preliminary estimate" };
  var SHAPE = { official: "circle", automatic: "diamond", model: "square" };
  var SOURCE_ROWS = [
    { id: "cap", group: "hazard", sid: "cap", type: "official", name: "CAP alerts" },
    { id: "gdacs", group: "hazard", sid: "gdacs", type: "automatic", name: "GDACS", site: "GDACS",
      file: "gdacs.geojson", credit: "GDACS (European Commission JRC, UN OCHA, UNOSAT)" },
    { id: "usgs", group: "hazard", sid: "usgs", type: "automatic", name: "Earthquakes (USGS)", site: "USGS",
      file: "earthquakes.json", credit: "USGS Earthquake Hazards Program" },
    { id: "eonet", group: "hazard", sid: "eonet", type: "automatic", name: "Storms and volcanoes (NASA EONET)",
      site: "NASA EONET", file: "eonet.json", credit: "NASA EONET" },
    { id: "flood", group: "hazard", sid: "flood", type: "model", name: "River floods (Open-Meteo)", site: "Open-Meteo",
      file: "flood_signals.json", credit: "Open-Meteo, GloFAS (Copernicus Emergency Management Service), CC BY 4.0" },
    { id: "fires", group: "hazard", sid: "fires", type: "automatic", name: "Fires" },
    { id: "forecast", group: "hazard", sid: "forecast", type: "model", name: "Forecast signals" },
    { id: "in_need", group: "people", sid: "hapi", type: "official", name: "People in need (HDX HAPI)",
      credit: "HDX HAPI" },
    { id: "ipc3", group: "people", sid: "hapi", type: "official", name: "Food insecurity (IPC Phase 3+)",
      credit: "IPC via HDX HAPI" },
    { id: "displaced", group: "people", sid: "idmc", type: "preliminary", name: "Displaced (IDMC, 180 days)",
      credit: "IDMC (CC BY 3.0 IGO), via HDX" }
  ];
  // All people (owner, 21 Dec 2026): the base of Hazards mode. It is not a tick box in
  // the sources panel; it follows the HDX HAPI source.
  var POPULATION_ROW = { id: "population", group: "people", sid: "hapi", type: "official",
    name: "All people (HDX HAPI population)", credit: "HDX HAPI" };
  var ALL_ROWS = SOURCE_ROWS.concat([POPULATION_ROW]);
  var SIGNAL_SOURCES = ["gdacs", "usgs", "eonet", "flood"];
  var PEOPLE = ["population", "in_need", "ipc3", "displaced"];
  var GROUP_TEXT = {
    population: "people",
    in_need: "people in need", ipc3: "people in food crisis (IPC Phase 3 or worse)",
    displaced: "people displaced in the last 180 days"
  };
  var HZ_ICON = {
    flood: "waves", storm: "cloud-lightning", fire: "flame", earthquake: "activity",
    heat: "thermometer-sun", cold: "snowflake", volcano: "volcano", other: "circle-dot"
  };
  var HZ_NAME = {
    flood: "Flood", storm: "Storm", fire: "Fire", earthquake: "Earthquake", heat: "Heat", cold: "Cold",
    volcano: "Volcano", other: "Other"
  };
  var GDACS_HZ = { FL: "flood", TC: "storm", WF: "fire", EQ: "earthquake" };
  var EONET_HZ = { severeStorms: "storm", volcanoes: "volcano" };
  // Hazard type of a CAP alert for its symbol icon: the same rules as CAP_TYPE in cap_alerts/situation.py.
  var CAP_HZ = [
    ["flood", /flood|\brain|inundation/], ["storm", /storm|wind|cyclone|hurricane|typhoon|thunder|tornado/],
    ["fire", /fire/], ["earthquake", /earthquake/], ["heat", /heat|high temperature/],
    ["cold", /cold|frost|snow|\bice\b|\bicy\b|winter/]
  ];
  // Symbol looks: the severity colour for counted items, Muted for less severe items
  // (thin, small, faded), Neutral for EONET (no severity, never counted).
  var LOOKS = ["Severe", "Extreme", "Muted", "Neutral"];
  var TICKS_KEY = "zarzari-sources";
  var LESS_KEY = "less_severe";

  function capHazard(p) {
    var text = ((p.event || "") + " " + (p.category || "")).toLowerCase();
    var hit = CAP_HZ.filter(function (c) { return c[1].test(text); })[0];
    return hit ? hit[0] : "other";
  }

  function rowOf(id) { return ALL_ROWS.filter(function (r) { return r.id === id; })[0]; }
  function typeOf(id) { return (state.sourceInfo[id] || {}).type || rowOf(id).type; }
  function fc(features) { return { type: "FeatureCollection", features: features }; }
  function typeTag(type) {
    return '<span class="type-tag type-' + esc(type) + '">' + esc(TYPE_LABEL[type] || type) + "</span>";
  }

  // Before situation.json has loaded every layer counts as ticked, so CAP shows as today.
  function isTicked(id) { return !state.sourcesReady || !!state.sources[id]; }

  // CAP while the alert file is still loading: not counted yet, but not "not available" either.
  function capPending() { return !state.ready && !state.alertError; }

  // Sources the visitor can tick now or once the alert file is in (CAP while it loads).
  function offered(id) {
    var info = state.sourceInfo[id];
    return !!info && (info.available || !!info.pending);
  }

  function sourceInfo(situation) {
    var byId = {};
    ((situation && situation.sources) || []).forEach(function (s) { if (s && s.id) byId[s.id] = s; });
    var out = {};
    ALL_ROWS.forEach(function (r) {
      var s = byId[r.sid] || {};
      // CAP is drawn from alerts.geojson, which this page has read once state.ready is set.
      var available = s.available === true || (r.id === "cap" && state.ready);
      var date = s.data_date || (r.id === "cap" && state.status && state.status.generated) || "";
      out[r.id] = {
        type: TYPE_LABEL[s.type] ? s.type : r.type, available: available, date: date,
        pending: r.id === "cap" && !available && capPending()
      };
    });
    return out;
  }

  // First visit: every available source ticked. Later visits: the saved ticks,
  // a source that was not available then starts ticked once it is.
  function initialTicks() {
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem(TICKS_KEY) || "null"); } catch (e) { saved = null; }
    var out = {};
    SOURCE_ROWS.forEach(function (r) {
      var on = saved && typeof saved[r.id] === "boolean" ? saved[r.id] : true;
      // CAP counts as available here while the alert file loads, so its tick is held.
      var available = offered(r.id);
      out[r.id] = available && on;
    });
    out.population = offered("population");
    state.lessSevere = saved && typeof saved[LESS_KEY] === "boolean" ? saved[LESS_KEY] : true;
    return out;
  }

  function saveTicks() {
    var keep = {};
    SOURCE_ROWS.forEach(function (r) { if (offered(r.id)) keep[r.id] = !!state.sources[r.id]; });
    keep[LESS_KEY] = state.lessSevere;
    try { localStorage.setItem(TICKS_KEY, JSON.stringify(keep)); } catch (e) { /* private mode */ }
  }

  // "Show less severe items (not counted)": unticked, only counted hazards are drawn.
  function setLessSevere(on) {
    state.lessSevere = !!on;
    saveTicks();
    render();
    drawSources();
    syncSources();
    var detail = el("detail-panel");
    if (!on && !detail.hidden && detail.dataset.counted === "false") closePanel("detail-panel", true);
  }

  function setSource(id, on) {
    var info = state.sourceInfo[id];
    if (!info || !info.available) return;
    state.sources[id] = !!on;
    saveTicks();
    applySourceLayers();
    syncSources();
    renderCards();
    // An open place or event from a source that is now unticked closes with it.
    var detail = el("detail-panel");
    if (state.place && state.place.view && !detail.hidden) {
      if (state.place.alert && id === "cap" && !on) state.place.alert = null;
      renderPlace(false);
    } else if (!on && !detail.hidden && (detail.dataset.signal === id || (id === "cap" && state.place))) {
      closePanel("detail-panel", true);
    }
  }

  function tickAll() {
    SOURCE_ROWS.forEach(function (r) { if (state.sourceInfo[r.id].available) state.sources[r.id] = true; });
    saveTicks();
    applySourceLayers();
    syncSources();
    renderCards();
    if (state.place && state.place.view && !el("detail-panel").hidden) renderPlace(false);
  }

  // Panel ----------------------------------------------------------------------
  function shortDate(iso) {
    var d = new Date(iso);
    if (isNaN(d)) return String(iso);
    if (String(iso).length <= 10) return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
    return d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
  }

  function whenText(r, info) {
    if (!state.sourcesReady || info.pending) return "Checking…";
    if (!info.available) return "Not available yet";
    if (!info.date) return "Update time unknown";
    return (r.group === "hazard" && info.type === "model" ? "Model run " : "Updated ") + shortDate(info.date);
  }

  // The sample beside each row is drawn from the same tokens and shapes as the map.
  function sampleHtml(r, type) {
    var s = num("--map-symbol-size"), w = num("--map-symbol-stroke");
    var o = '<svg class="style-sample" viewBox="0 0 ' + s + " " + s + '" aria-hidden="true">';
    if (r.group === "people") {
      return o + '<rect x="' + w + '" y="' + w + '" width="' + (s - 2 * w) + '" height="' + (s - 2 * w) +
        '" rx="' + w + '" class="people-sample" style="fill: var(--people-' + r.id + '-fill-3)"/></svg>';
    }
    // Owner, 21 Dec 2026: a real legend, the sample looks like the source on the map.
    if (r.id === "flood") {
      var blue = token("--map-river-flood");
      return o + shapeSvg("model", s, w, blue, blue).replace(/ stroke-dasharray="[^"]*"/, "") + "</svg>";
    }
    if (r.id === "cap") {
      return o + shapeSvg(type, s, w, "none", "currentColor") +
        '<text x="' + s / 2 + '" y="' + s / 2 + '" class="sample-count" text-anchor="middle" dominant-baseline="central">XX</text></svg>';
    }
    var icon = SAMPLE_ICON[r.id], box = s * num("--map-symbol-icon-share");
    return o + shapeSvg(type, s, w, "none", "currentColor") + (icon ?
      '<svg x="' + (s - box) / 2 + '" y="' + (s - box) / 2 + '" width="' + box + '" height="' + box +
      '" viewBox="0 0 ' + ICON_BOX + " " + ICON_BOX + '" class="sample-icon"><use href="' + SPRITE + "#i-" + icon + '"></use></svg>' : "") + "</svg>";
  }
  // The icon each source's symbols mostly carry on the map (HZ_ICON by hazard type).
  var SAMPLE_ICON = { gdacs: "circle-dot", usgs: "activity", eonet: "cloud-lightning", fires: "flame", forecast: "thermometer-sun" };

  // Less severe items: the official circle, small, thin and faded, as on the map.
  function lessSevereSampleHtml() {
    var s = num("--map-symbol-size"), m = num("--map-symbol-size-muted"), w = num("--map-line-muted");
    return '<svg class="style-sample muted-sample" viewBox="0 0 ' + s + " " + s + '" aria-hidden="true">' +
      '<g transform="translate(' + (s - m) / 2 + " " + (s - m) / 2 + ')">' +
      shapeSvg("official", m, w, "none", "currentColor") + "</g></svg>";
  }

  function lessSevereRowHtml() {
    var off = !state.sourcesReady;
    return '<label class="source-row less-severe-row">' +
      '<input type="checkbox" data-less-severe' + (off ? " disabled" : "") + (!off && state.lessSevere ? " checked" : "") + ">" +
      '<span><span class="source-name">Show less severe items (not counted)</span></span>' +
      lessSevereSampleHtml() + "</label>";
  }

  function rowHtml(r) {
    var info = state.sourceInfo[r.id] || { type: r.type, available: false, date: "" };
    var off = !state.sourcesReady || !info.available;
    // CAP while the alert file loads: the visitor's tick stays, the box is locked until it is in.
    var held = state.sourcesReady && !!info.pending;
    return '<label class="source-row' + (state.sourcesReady && !info.available && !held ? " is-unavailable" : "") + '" data-row="' + r.id + '">' +
      '<input type="checkbox" data-source="' + r.id + '"' + (off ? ' disabled aria-disabled="true"' : "") +
      ((!off || held) && state.sources[r.id] ? " checked" : "") + ">" +
      '<span><span class="source-name">' + esc(r.name) + "</span>" +
      // EONET has no severity levels, so it is never counted (owner decision): a tag says so.
      '<span class="source-meta">' + typeTag(info.type) +
      (r.id === "eonet" ? '<span class="type-tag not-counted-tag">Not counted</span>' : "") + '<span class="when">' + esc(whenText(r, info)) + "</span></span></span>" +
      sampleHtml(r, info.type) + "</label>";
  }

  // People fill classes (fixed bins, the same for every group): the map and the scale read this one list.
  var PEOPLE_STEPS = [10000, 100000, 1000000];
  // Groups drawn on the map in People mode; "population" (all people) is only counted.
  var MAP_PEOPLE = PEOPLE.filter(function (g) { return g !== "population"; });

  // Each group has its own colour ramp (tokens --people-<group>-fill-1..4).
  function peopleFill(g, i) { return token("--people-" + g + "-fill-" + i) || token("--people-fill-" + i); }

  function peopleNumber(n) { return n >= 1000000 ? n / 1000000 + " million" : n.toLocaleString("en-GB"); }

  function scaleHtml() {
    var t = PEOPLE_STEPS.map(peopleNumber);
    var steps = ["under " + t[0], t[0] + " to " + t[1], t[1] + " to " + t[2], "over " + t[2]];
    return '<div class="people-scale" aria-label="' + esc(GROUP_TEXT[state.group]) + ' per region, on the map">' +
      steps.map(function (s, i) {
        return '<span class="people-step s' + (i + 1) + '" style="--step: var(--people-' + state.group + "-fill-" + (i + 1) + ')">' +
          esc(s) + "</span>";
      }).join("") +
      "</div>";
  }

  function renderSources() {
    var html = "";
    [["hazard", "Hazards"], ["people", "People"]].forEach(function (g) {
      html += '<fieldset class="source-group" data-group="' + g[0] + '"><legend>' + g[1] +
        ' <span class="sources-count" data-count="' + g[0] + '"></span></legend>';
      SOURCE_ROWS.forEach(function (r) {
        if (r.group !== g[0] || r.id === "population") return;
        html += rowHtml(r);
        if (r.id === state.group) html += scaleHtml();
      });
      if (g[0] === "hazard") html += lessSevereRowHtml();
      html += "</fieldset>";
    });
    el("sources-groups").innerHTML = html;
    // People: one group at a time (owner decision). Ticks decide which groups can be picked.
    el("sources-note").textContent = state.mode === "hazards"
      ? "The map fills regions with an active hazard in its severity colour: solid official, " +
        "dashed automatic, dotted model. Switch to People to see vulnerable groups."
      : "The map fills regions with the group picked in the card (now: " +
        GROUP_TEXT[state.group] + "). Hazards are drawn on top: circle and solid line official, " +
        "diamond and dashed line automatic, square and dotted line model.";
    syncSources();
  }

  // Updates ticks and counts in place, so the focused tick box keeps its focus.
  function syncSources() {
    var all = true;
    SOURCE_ROWS.forEach(function (r) {
      var box = el("sources-groups").querySelector('[data-source="' + r.id + '"]');
      var ok = state.sourcesReady && state.sourceInfo[r.id].available;
      if (box) {
        box.checked = state.sourcesReady && offered(r.id) && !!state.sources[r.id];
        box.disabled = !ok;
        if (ok) box.removeAttribute("aria-disabled"); else box.setAttribute("aria-disabled", "true");
      }
      if (ok && !state.sources[r.id]) all = false;
    });
    var less = el("sources-groups").querySelector("[data-less-severe]");
    if (less) { less.disabled = !state.sourcesReady; less.checked = state.sourcesReady && state.lessSevere; }
    var hz = 0;
    ["hazard", "people"].forEach(function (g) {
      // Count against the sources available now (and CAP while it loads), so a first visit
      // reads k of k and the count does not drop and rise again when the alert file is in.
      var rows = SOURCE_ROWS.filter(function (r) {
        return r.group === g && r.id !== "population" && state.sourcesReady && offered(r.id);
      });
      var k = rows.filter(function (r) { return state.sourcesReady && state.sources[r.id]; }).length;
      if (g === "hazard") hz = k;
      var c = el("sources-groups").querySelector('[data-count="' + g + '"]');
      if (c) c.textContent = !state.sourcesReady ? "" : rows.length ? k + " of " + rows.length + " ticked" : "None available yet";
    });
    var nHz = SOURCE_ROWS.filter(function (r) {
      return r.group === "hazard" && state.sourcesReady && offered(r.id);
    }).length;
    el("sources-all").disabled = !state.sourcesReady || all;
    el("sources-phone-count").textContent = state.sourcesReady ? hz + "/" + nHz : "–";
    el("sources-phone-label").textContent = state.sourcesReady ? " · " + hz + " of " + nHz + " available hazard sources ticked" : "";
  }

  function openSources() {
    if (isPhone()) { openPanel("sources-panel"); return; }
    el("sources-panel").hidden = false;
    setLegend(false);
    el("sources-open").hidden = true;
    document.querySelectorAll('[aria-controls="sources-panel"]').forEach(function (b) {
      if (b.hasAttribute("aria-expanded")) b.setAttribute("aria-expanded", "true");
    });
    el("sources-body").focus();
  }

  function wireSources() {
    state.sourceInfo = sourceInfo(null);
    renderSources();
    el("sources-body").addEventListener("submit", function (e) { e.preventDefault(); });
    el("sources-groups").addEventListener("change", function (e) {
      var box = e.target.closest("input[data-source]");
      if (box) setSource(box.dataset.source, box.checked);
      if (e.target.matches("[data-less-severe]")) setLessSevere(e.target.checked);
    });
    el("sources-all").addEventListener("click", tickAll);
    el("sources-close").addEventListener("click", function () { closePanel("sources-panel"); });
    el("sources-open").addEventListener("click", openSources);
    el("sources-phone").addEventListener("click", function () {
      if (el("sources-panel").hidden) openSources(); else closePanel("sources-panel");
    });
    // Desktop: open on first load. Phone: closed, opened from the bottom bar.
    // The sources panel is the legend (spec): while it is open the old legend card
    // starts minimized; the user can still open it.
    if (!isPhone()) { el("sources-panel").hidden = false; setLegend(false); }
    watchLegend();
  }

  // The desktop sources panel ends above the legend card: its height goes into --legend-height.
  function watchLegend() {
    var legend = el("legend");
    if (!legend || !window.ResizeObserver) return;
    new ResizeObserver(function () {
      document.documentElement.style.setProperty("--legend-height", legend.offsetHeight + "px");
    }).observe(legend);
  }

  // Cards ------------------------------------------------------------------------
  // The same rules as count() in cap_alerts/situation.py: people of the picked group
  // in regions with at least one active severe hazard from a ticked hazard source.
  // Each region once, the whole region's figure; a region without a figure adds
  // nothing and is never 0. Spec: docs/design/AGPT-97.md, "Cards".
  var HAZARD_SOURCE_IDS = SOURCE_ROWS.filter(function (r) { return r.group === "hazard"; })
    .map(function (r) { return r.id; });
  var GROUP_KICKER = {
    population: "All people",
    in_need: "People in need", ipc3: "Food crisis (IPC Phase 3 or worse)", displaced: "Displaced in the last 180 days"
  };
  var GROUP_SOURCE = {
    population: "HDX HAPI, baseline population",
    in_need: "HDX HAPI, humanitarian needs", ipc3: "IPC via HDX HAPI", displaced: "IDMC, preliminary estimates"
  };
  // Short source names for the "From:" line on the hazard cards.
  var SOURCE_SHORT = { cap: "CAP warnings", gdacs: "GDACS", usgs: "USGS", eonet: "NASA EONET", flood: "Open-Meteo",
    fires: "Fires", forecast: "Forecast" };
  var HZ_ORDER = ["flood", "storm", "fire", "earthquake", "heat", "cold", "volcano", "other"];

  // Hazard sources available in this update, so the cards count the same way as the sources panel.
  function availableHazardSources() {
    return HAZARD_SOURCE_IDS.filter(function (id) {
      return state.sourcesReady && state.sourceInfo[id].available;
    });
  }

  function tickedHazardSources() {
    return HAZARD_SOURCE_IDS.filter(function (id) {
      return state.sourcesReady && state.sourceInfo[id].available && state.sources[id];
    });
  }

  function cardCounts(group, sources) {
    var wanted = {};
    (sources || tickedHazardSources()).forEach(function (id) { wanted[id] = true; });
    var out = { total: 0, byType: {}, typeSources: {}, byCountry: {}, groupTotal: 0, countriesWithData: 0, names: {},
      regions: 0 };
    var withData = {};
    var regions = (state.situation && state.situation.regions) || {};
    Object.keys(regions).forEach(function (rid) {
      var r = regions[rid] || {};
      var fig = (r.people || {})[group];
      var v = fig && typeof fig.value === "number" ? fig.value : null;
      var cc = r.country_code || "";
      if (cc && r.country) out.names[cc] = r.country;
      if (v !== null) { out.groupTotal += v; withData[cc] = true; }
      var types = {};
      (r.hazards || []).forEach(function (h) {
        if (!(wanted[h.source] && h.active === true && h.severe === true)) return;
        types[h.type] = types[h.type] || {};
        types[h.type][h.source] = true;
      });
      if (!Object.keys(types).length) return;
      out.regions += 1;
      if (v === null) return;
      out.total += v;
      out.byCountry[cc] = (out.byCountry[cc] || 0) + v;
      Object.keys(types).forEach(function (t) {
        out.byType[t] = (out.byType[t] || 0) + v;
        var srcs = out.typeSources[t] = out.typeSources[t] || {};
        Object.keys(types[t]).forEach(function (id) { srcs[id] = true; });
      });
    });
    out.countriesWithData = Object.keys(withData).length;
    return out;
  }

  // Rounded figures (spec "Numbers"): {about: true|false, text}.
  function roundFigure(n) {
    if (!n) return { about: false, text: "0" };
    if (n < 10) return { about: false, text: "fewer than 10" };
    if (n < 1000) return { about: true, text: String(Math.round(n / 10) * 10) };
    if (n < 1e6) {
      var p = Math.pow(10, Math.floor(Math.log10(n)) - 1);
      var r = Math.round(n / p) * p;
      if (r >= 1e6) return { about: true, text: "1.0 million" };
      return { about: true, text: r.toLocaleString("en-GB") };
    }
    if (n < 1e7) return { about: true, text: (Math.round(n / 1e5) / 10).toFixed(1) + " million" };
    return { about: true, text: Math.round(n / 1e6).toLocaleString("en-GB") + " million" };
  }
  function figureHtml(n) {
    var f = roundFigure(n);
    return (f.about ? '<span class="about">about</span> ' : "") + esc(f.text);
  }
  function figureText(n) { var f = roundFigure(n); return (f.about ? "about " : "") + f.text; }
  function shortFigure(n) {
    if (n < 10) return n ? "<10" : "0";
    if (n < 1000) return String(Math.round(n / 10) * 10);
    if (n < 1e6) return Math.round(n / 1000) + " k";
    return (Math.round(n / 1e5) / 10).toFixed(1) + " M";
  }

  function groupAvailable(g) {
    return state.sourcesReady && state.sourceInfo[g].available && !!state.sources[g];
  }

  function setGroup(g) {
    if (PEOPLE.indexOf(g) < 0 || g === "population" || (state.sourcesReady && !groupAvailable(g))) return;
    // Hazards mode keeps counting all people; the pick waits for People mode.
    state.peopleGroup = g;
    if (state.mode === "hazards") { renderCards(); return; }
    state.group = g;
    applySourceLayers();
    if (state.sourcesReady) renderSources();
    renderCards();
  }

  // The map shows hazards (default) or vulnerable people; one switch under the logo.
  function setMode(m) {
    if (m !== "hazards" && m !== "people") return;
    state.mode = m;
    document.body.dataset.mode = m;
    if (m === "hazards") state.group = "population";
    else state.group = state.peopleGroup || "in_need";
    el("mode-switch").querySelectorAll(".mode-opt").forEach(function (b) {
      var on = b.dataset.mode === m;
      b.setAttribute("aria-checked", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    });
    applySourceLayers();
    if (state.sourcesReady) { renderSources(); drawSources(); }
    renderCards();
  }

  function wireMode() {
    var sw = el("mode-switch");
    sw.addEventListener("click", function (e) {
      var b = e.target.closest(".mode-opt");
      if (b) setMode(b.dataset.mode);
    });
    sw.addEventListener("keydown", function (e) {
      if (["ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown"].indexOf(e.key) < 0) return;
      e.preventDefault();
      setMode(state.mode === "hazards" ? "people" : "hazards");
      sw.querySelector('[data-mode="' + state.mode + '"]').focus();
    });
    setMode(state.share && state.share.v === "people" ? "people" : "hazards");
  }

  function setHazardType(t) {
    state.hazardType = state.hazardType === t ? "" : (t || "");
    render();
    drawSources();
    renderCards();
  }

  function cardsBusy(on) { el("main-card").setAttribute("aria-busy", on ? "true" : "false"); }

  function cardsError() {
    if (!el("main-card")) return;
    cardsBusy(false);
    el("main-num").innerHTML = "";
    el("main-line").innerHTML = '<span class="card-state is-error">' + icon("octagon-alert") +
      "<span><strong>The figures could not be loaded.</strong> The map still works. Try again in a moment.</span></span>";
    el("main-sub").textContent = "";
    el("main-source").textContent = "";
    el("hazard-cards").innerHTML = '<p class="hazard-empty">' + icon("info") + "<span>Not available while the figures cannot be loaded.</span></p>";
    el("countries-line").innerHTML = '<span class="label">Countries: no data</span>';
  }

  // The first number can come before the alert file: say so, rather than let it jump unexplained.
  function capNote() {
    var info = state.sourceInfo.cap;
    if (!info || info.available) return "";
    if (info.pending) return state.sources.cap ? " · Official alerts still loading…" : "";
    return state.alertError ? " · Official alerts could not be loaded" : "";
  }

  function renderCards() {
    syncUrl();
    if (!el("main-card")) return;
    // If the picked group's source is unticked, move to the first group still offered.
    if (state.mode === "people" && state.sourcesReady && !groupAvailable(state.group)) {
      var next = PEOPLE.filter(groupAvailable)[0];
      if (next && next !== state.group) { state.group = next; applySourceLayers(); renderSources(); }
    }
    el("group-switch").querySelectorAll(".group-opt").forEach(function (b) {
      var on = b.dataset.people === state.group;
      b.setAttribute("aria-checked", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
      b.disabled = state.sourcesReady && !groupAvailable(b.dataset.people);
    });
    el("main-kicker").textContent = GROUP_KICKER[state.group];
    if (!state.sourcesReady) return;
    if (!state.situation) { cardsError(); return; }
    cardsBusy(false);
    var ticked = tickedHazardSources();
    var c = cardCounts(state.group, ticked);
    var card = el("main-card");
    var noData = c.countriesWithData === 0;
    var noTicks = !noData && !ticked.length;
    var nHz = availableHazardSources().length;
    // No figure when nothing is ticked or there is no data: a bare 0 would read as "nobody".
    card.classList.toggle("is-nodata", noData || noTicks);
    card.classList.toggle("is-zero", !noData && !noTicks && c.total === 0);
    el("main-num").hidden = noTicks;
    el("main-tick-all").hidden = ticked.length > 0;
    var noun = GROUP_TEXT[state.group];
    if (noData) {
      el("main-num").textContent = "No figures";
      el("main-line").innerHTML = '<span class="card-state">' + icon("info") + "<span>There are no " + esc(noun) +
        " figures in this update, so we cannot count. This is not zero.</span></span>";
    } else if (noTicks) {
      el("main-num").textContent = "";
      el("main-line").textContent = "No hazard source is ticked";
    } else if (!c.total) {
      el("main-num").textContent = "0";
      el("main-line").textContent = "No overlap with the selected sources right now";
    } else {
      el("main-num").innerHTML = figureHtml(c.total);
      el("main-line").textContent = "live in a region with an active severe hazard";
    }
    // No people data: nothing was counted, so no "based on" line under it.
    el("main-sub").textContent = noData ? "" : "of " + figureText(c.groupTotal) + " " + noun + " in " +
      plural(c.countriesWithData, "country", "countries") + " with data · " +
      "based on " + ticked.length + " of " + nHz + " hazard sources" + capNote();
    var info = state.sourceInfo[state.group];
    var tried = state.status && state.status.generated;
    el("main-source").innerHTML = "<span>Source: " + esc(GROUP_SOURCE[state.group]) + "</span>" +
      (noData
        ? (tried ? "<span>Last tried " + esc(shortDate(tried)) + "</span>" : "")
        : (info && info.date ? "<span>Updated " + esc(shortDate(info.date)) + "</span>" : ""));
    renderHazardCards(c, noData);
    if (!el("countries-line").hidden) renderCountries(c, noData);
    // "{k} of {n} sources" never breaks inside; the line may only wrap before it.
    var srcCount = ' · <span class="nowrap">' + ticked.length + " of " + nHz + " sources</span>";
    el("cards-summary-text").innerHTML = noTicks
      ? "<strong>No hazard source ticked</strong>" + srcCount
      : noData
        ? "<strong>No figures</strong> for " + esc(noun) + srcCount
        : "<strong>" + esc(figureText(c.total)) + "</strong> " + esc(noun) + srcCount;
    if (capNote()) el("cards-summary-text").insertAdjacentText("beforeend", capNote());
    measureCards();
  }

  function renderHazardCards(c, noData) {
    var types = HZ_ORDER.filter(function (t) { return c.byType[t] > 0; })
      .sort(function (a, b) { return c.byType[b] - c.byType[a]; });
    var box = el("hazard-cards");
    box.classList.toggle("has-pressed", !!state.hazardType);
    // The strip heading carries the explanation once, so each card stays short.
    el("hz-title").textContent = "How many " + GROUP_TEXT[state.group] +
      " live in regions with a severe hazard now, by type";
    if (noData) box.innerHTML = '<p class="hazard-empty">' + icon("info") + "<span>No figures in this update, so people cannot be counted per hazard.</span></p>";
    else if (!types.length) box.innerHTML = '<p class="hazard-empty">' + icon("info") + "<span>No hazard type overlaps this group right now.</span></p>";
    else {
      var max = isPhone() ? 4 : 8, open = box.dataset.more === "open";
      box.innerHTML = types.map(function (t, i) {
        var hidden = !open && types.length > max && i >= max - 1;
        var from = Object.keys(c.typeSources[t] || {}).sort(function (a, b) {
          return HAZARD_SOURCE_IDS.indexOf(a) - HAZARD_SOURCE_IDS.indexOf(b);
        }).map(function (id) { return SOURCE_SHORT[id] || id; }).join(", ");
        return '<button class="hazard-card" type="button" data-kind="' + esc(t) + '" aria-pressed="' +
          (state.hazardType === t ? "true" : "false") + '"' + (hidden ? " hidden" : "") + ">" +
          '<span class="hz-name">' + icon(HZ_ICON[t] || "circle-dot") + esc(HZ_NAME[t] || "Other") + "</span>" +
          '<span class="hz-num">' + figureHtml(c.byType[t]) + "</span>" +
          '<span class="hz-line">' + esc(GROUP_TEXT[state.group]) + " live in regions with a severe " +
          (t === "other" ? "" : esc(t) + " ") + "hazard now</span>" +
          (from ? '<span class="hz-from">From: ' + esc(from) + "</span>" : "") +
          icon("check", "sm", "check") + "</button>";
      }).join("") + (!open && types.length > max ?
        '<button class="hazard-card is-more" type="button" data-more>+' + (types.length - max + 1) + " more</button>" : "");
    }
    el("hazard-note").hidden = noData || !types.length;
    el("filter-note").hidden = !state.hazardType;
    if (state.hazardType) el("filter-note-text").textContent = "Map shows " + (HZ_NAME[state.hazardType] || "Other").toLowerCase() + " only.";
  }

  function countryName(c, cc) {
    return c.names[cc] || (state.admin0[cc] && state.admin0[cc].properties.name) || cc;
  }

  function renderCountries(c, noData) {
    var line = el("countries-line");
    var ccs = Object.keys(c.byCountry).filter(function (cc) { return c.byCountry[cc] > 0; })
      .sort(function (a, b) { return c.byCountry[b] - c.byCountry[a]; });
    if (noData) { line.innerHTML = '<span class="label">Countries: no data</span>'; return; }
    if (!ccs.length) { line.innerHTML = '<span class="label">Mostly in: no country right now</span>'; return; }
    var top = isPhone() ? 3 : 5;
    var link = function (cc) {
      return '<button class="country-link" type="button" data-cc="' + esc(cc) + '">' + esc(countryName(c, cc)) +
        ' <span class="num">' + esc(shortFigure(c.byCountry[cc])) + "</span></button>";
    };
    line.innerHTML = '<span class="label">Mostly in:</span>' + ccs.slice(0, top).map(link).join("") +
      (ccs.length > top ? '<span class="label">and</span><button class="country-link" type="button" data-all ' +
        'aria-haspopup="dialog" aria-controls="countries-panel">' + (ccs.length - top) + " more</button>" : "");
    el("countries-title").textContent = "All " + ccs.length + " countries";
    el("countries-body").innerHTML = '<table class="countries-table"><thead><tr><th scope="col">Country</th>' +
      '<th scope="col">' + esc(GROUP_KICKER[state.group]) + "</th></tr></thead><tbody>" +
      ccs.map(function (cc) {
        return '<tr><td><button class="country-link" type="button" data-cc="' + esc(cc) + '">' +
          esc(countryName(c, cc)) + "</button></td><td>" + esc(figureText(c.byCountry[cc])) + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  function zoomCountry(cc) {
    var f = state.admin0[cc];
    if (!f || !map) return;
    var b = bbox(f.geometry);
    map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: px("--map-fit-gap"), maxZoom: 6 });
  }

  // Owner layout (21 Dec 2026): the cards sit in the top line next to the logo;
  // under them the countries line, then search; the filter bar and the panels start
  // under that block (measured, the same pattern as --attrib-height).
  // A spacing token in pixels; tokens.css gives spacing in rem.
  function remPx(name) {
    var v = token(name), n = parseFloat(v) || 0;
    return /rem$/.test(v) ? n * (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) : n;
  }

  function measureCards() {
    var top = document.querySelector(".topbar"), under = el("cards");
    if (!top || !under) return;
    var root = document.documentElement.style, gap = remPx("--left-col-gap");
    root.setProperty("--cards-top", Math.round(top.getBoundingClientRect().bottom + gap) + "px");
    if (isPhone()) { root.removeProperty("--filterbar-top"); root.removeProperty("--panel-top"); return; }
    var bottom = Math.round(under.getBoundingClientRect().bottom + gap) + "px";
    root.setProperty("--filterbar-top", bottom);
    root.setProperty("--panel-top", bottom);
    var bar = document.querySelector(".filterbar");
    if (bar && bar.offsetHeight) {
      root.setProperty("--filters-panel-top",
        Math.round(under.getBoundingClientRect().bottom + gap + bar.offsetHeight + gap) + "px");
    }
  }

  function setCollapsed(on) {
    document.body.classList.toggle("cards-collapsed", on);
    el("cards-collapse").setAttribute("aria-expanded", on ? "false" : "true");
    el("cards-expand").setAttribute("aria-expanded", on ? "false" : "true");
    measureCards();
  }

  function wireCards() {
    var sw = el("group-switch");
    sw.addEventListener("click", function (e) {
      var b = e.target.closest(".group-opt");
      if (b && !b.disabled) { state.groupPicked = true; setGroup(b.dataset.people); }
    });
    sw.addEventListener("keydown", function (e) {
      var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      var opts = Array.prototype.slice.call(sw.querySelectorAll(".group-opt:not(:disabled)"));
      var i = opts.findIndex(function (b) { return b.dataset.people === state.group; });
      var next = opts[(i + step + opts.length) % opts.length];
      if (next) { state.groupPicked = true; setGroup(next.dataset.people); next.focus(); }
    });
    el("hazard-cards").addEventListener("click", function (e) {
      var more = e.target.closest("[data-more]");
      if (more) { el("hazard-cards").dataset.more = "open"; renderCards(); return; }
      var b = e.target.closest(".hazard-card[data-kind]");
      if (b) setHazardType(b.dataset.kind);
    });
    el("filter-clear").addEventListener("click", function () { setHazardType(""); });
    el("main-tick-all").addEventListener("click", tickAll);
    var onCountry = function (e) {
      var b = e.target.closest(".country-link");
      if (!b) return;
      if (b.hasAttribute("data-all")) { openPanel("countries-panel"); return; }
      zoomCountry(b.dataset.cc);
      if (!el("countries-panel").hidden) closePanel("countries-panel", true);
    };
    el("countries-line").addEventListener("click", onCountry);
    el("countries-body").addEventListener("click", onCountry);
    el("cards-collapse").addEventListener("click", function () { setCollapsed(true); el("cards-expand").focus(); });
    el("cards-expand").addEventListener("click", function () { setCollapsed(false); el("cards-collapse").focus(); });
    // Phone: start folded to the one-line summary, so the map stays visible.
    if (isPhone()) setCollapsed(true);
    renderCards();
    measureCards();
    window.addEventListener("resize", measureCards);
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(measureCards);
      ro.observe(document.querySelector(".topbar"));
      ro.observe(el("cards"));
    }
  }

  // Phone: the figures fold away when the user moves the map or opens a sheet.
  function foldCardsOnPhone() {
    if (isPhone() && el("main-card") && !document.body.classList.contains("cards-collapsed")) setCollapsed(true);
  }

  // Place view (spec "Place view"): one region only, its people figures from the
  // ticked people sources and its hazards from the ticked hazard sources.
  var TYPE_ORDER = { official: 0, automatic: 1, model: 2 };
  var PEOPLE_LABEL = {
    population: "All people",
    in_need: "People in need", ipc3: "Food crisis (IPC Phase 3 or worse)", displaced: "Displaced in the last 180 days"
  };
  var NO_FIG = {
    population: "No population figure for this region",
    in_need: "No people in need figure for this region", ipc3: "No IPC figure for this region",
    displaced: "No displacement figure for this region"
  };

  // The admin-1 region that holds a point (bounding box first, then the rings).
  function inRing(x, y, ring) {
    var inside = false;
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      var xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function inGeometry(x, y, g) {
    if (!g) return false;
    var polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
    return polys.some(function (poly) {
      if (!inRing(x, y, poly[0])) return false;
      for (var k = 1; k < poly.length; k++) if (inRing(x, y, poly[k])) return false;
      return true;
    });
  }
  state.boxes = null;
  function regionAt(lngLat) {
    var x = lngLat.lng, y = lngLat.lat;
    if (!state.boxes) {
      state.boxes = Object.keys(state.admin1 || {}).map(function (rid) { return [rid, bbox(state.admin1[rid].geometry)]; });
    }
    var hit = null;
    state.boxes.some(function (b) {
      var bb = b[1];
      if (x < bb[0] || x > bb[2] || y < bb[1] || y > bb[3]) return false;
      if (inGeometry(x, y, state.admin1[b[0]].geometry)) { hit = b[0]; return true; }
      return false;
    });
    return hit;
  }

  function regionSituation(rid) { return ((state.situation && state.situation.regions) || {})[rid] || null; }

  function peopleHtml(rid) {
    var r = regionSituation(rid) || {};
    var groups = PEOPLE.filter(function (g) { return state.sourceInfo[g] && state.sourceInfo[g].available && isTicked(g); });
    if (!groups.length) return '<p class="hidden-note">No people source is ticked.</p>';
    return '<dl class="people-figs">' + groups.map(function (g) {
      var fig = (r.people || {})[g];
      var has = fig && typeof fig.value === "number";
      var src = has ? [fig.source || rowOf(g).credit, fig.period].filter(Boolean).join(", ") : NO_FIG[g];
      return "<dt>" + esc(PEOPLE_LABEL[g]) + "</dt>" +
        "<dd" + (has ? "" : ' class="is-nodata"') + ">" + (has ? esc(figureText(fig.value)) : "no data") + "</dd>" +
        '<dd class="fig-src">' + esc(src) + "</dd>";
    }).join("") + "</dl>";
  }

  // Every hazard item in the region, ticked or not: {source, type, sev, html}.
  function placeHazards(rid) {
    var items = [];
    (regionPlace(rid).alerts || []).forEach(function (f, i) {
      var p = f.properties, url = safeUrl(p.link);
      var sev = sevKey(p.severity);
      items.push({ source: "cap", type: "official", sev: sev, html:
        '<li class="hazard-item sev-' + esc(sev) + '">' +
        '<span class="hazard-item-top">' + icon(HZ_ICON[capHazard(p)] || "circle-dot") +
        '<button class="hazard-item-title link-btn" type="button" data-index="' + i + '">' + esc(p.event || "Alert") + "</button>" +
        typeTag("official") + "</span>" +
        '<span class="meta">' + esc(sevText(isCounted(sev) || sev === "Unknown" ? sev : "Muted") + " · issued by " +
          (p.authority || "the authority") + " (CAP alerts)") + "</span>" +
        '<span class="meta">From ' + fmtTime(p.onset || p.effective || p.sent) + (p.expires ? " until " + fmtTime(p.expires) : "") + "</span>" +
        (url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + icon("external-link") + "Open the original alert</a>" :
          '<span class="meta">No link given</span>') +
        "</li>" });
    });
    SIGNAL_SOURCES.forEach(function (id) {
      var row = rowOf(id);
      (state.signals[id] || []).forEach(function (f) {
        var p = f.properties;
        if (p.rid !== rid) return;
        if (!state.lessSevere && p.sev === "Muted") return;
        var type = typeOf(id), url = safeUrl(p.url);
        var linkText = type === "model" ? "Open the forecast at " + row.site : "Open the event at " + row.site;
        items.push({ source: id, type: type, sev: p.sev, html:
          '<li class="hazard-item sev-' + esc(p.sev) + '">' +
          '<span class="hazard-item-top">' + icon(HZ_ICON[p.htype] || "circle-dot") +
          '<span class="hazard-item-title">' + esc(p.title || HZ_NAME[p.htype] || "Event") + "</span>" + typeTag(type) + "</span>" +
          '<span class="meta">' + esc(sevText(p.sev) + " · " + row.name) + "</span>" +
          '<span class="meta">' + (p.when ? esc(p.when) : "Time not given") + "</span>" +
          (url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + icon("external-link") + esc(linkText) + "</a>" :
            '<span class="meta">No link given</span>') +
          "</li>" });
      });
    });
    return items;
  }

  function placeViewHtml(rid) {
    var info = state.admin1[rid].properties;
    var country = (state.names || {})[info.cc] || (regionSituation(rid) || {}).country || info.cc;
    var all = placeHazards(rid);
    var shown = all.filter(function (h) { return isTicked(h.source); });
    var hidden = all.filter(function (h) { return !isTicked(h.source) && state.sourceInfo[h.source] && state.sourceInfo[h.source].available; });
    shown.sort(function (a, b) {
      return (TYPE_ORDER[a.type] || 0) - (TYPE_ORDER[b.type] || 0) || sevRank(a.sev) - sevRank(b.sev);
    });
    var html = '<p class="place-kicker">' + esc(country) + "</p>" +
      '<h2 class="place-title">' + esc(info.name) + "</h2>" +
      '<section class="place-section" aria-labelledby="people-here"><h3 id="people-here">People here</h3>' + peopleHtml(rid) + "</section>" +
      '<section class="place-section" aria-labelledby="hazards-here"><h3 id="hazards-here">Hazards here (' + shown.length + ")</h3>";
    if (shown.length) html += '<ul class="hazard-list">' + shown.map(function (h) { return h.html; }).join("") + "</ul>";
    else html += '<p class="hidden-note">No active severe hazard here from the ticked sources.</p>';
    if (hidden.length) {
      html += '<p class="hidden-note">' + esc(hidden.length === 1 ? "1 more from sources you have unticked." :
        hidden.length + " more from sources you have unticked.") +
        ' <button class="btn btn-text" type="button" data-show-hidden>Show them</button></p>';
    }
    return html + "</section>";
  }

  function openPlaceView(rid, focus) {
    if (!rid || !state.admin1[rid]) return;
    var place = regionPlace(rid);
    state.lastCountry = place.cc;
    state.place = { place: place, alert: null, expanded: false, view: true };
    renderPlace(focus !== false);
    fitPlace(place);
  }

  // Tick every available source that has a hazard in the open place.
  function showHiddenSources() {
    var sp = state.place;
    if (!sp || !sp.view) return;
    placeHazards(sp.place.key).forEach(function (h) {
      var info = state.sourceInfo[h.source];
      if (info && info.available) state.sources[h.source] = true;
    });
    saveTicks();
    applySourceLayers();
    syncSources();
    renderCards();
    renderPlace(false);
  }

  // Dim everything outside the open place and outline it.
  function drawPlaceFocus() {
    if (!map || !map.getSource || !map.getSource("place-focus")) return;
    var sp = state.place, rid = sp && sp.view ? sp.place.key : null;
    var g = rid && state.admin1[rid] ? state.admin1[rid].geometry : null;
    if (!g) { map.getSource("place-focus").setData(EMPTY); return; }
    var polys = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
    var world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
    var holes = polys.map(function (p) { return p[0].slice().reverse(); });
    // On top of the hazard and people layers, so everything outside the place dims.
    ["place-dim", "place-line"].forEach(function (l) { if (map.getLayer(l)) map.moveLayer(l); });
    map.getSource("place-focus").setData(fc([
      { type: "Feature", geometry: { type: "Polygon", coordinates: [world].concat(holes) }, properties: { part: "dim" } },
      { type: "Feature", geometry: g, properties: { part: "place" } }
    ]));
  }

  function addPlaceFocusLayers() {
    if (map.getSource("place-focus")) return;
    map.addSource("place-focus", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "place-dim", type: "fill", source: "place-focus", filter: ["==", ["get", "part"], "dim"],
      paint: { "fill-color": token("--color-bg"), "fill-opacity": 1 - num("--map-dim-opacity", 0.3) } });
    map.addLayer({ id: "place-line", type: "line", source: "place-focus", filter: ["==", ["get", "part"], "place"],
      paint: { "line-color": token("--color-text"), "line-width": num("--map-line-place-selected", 3) } });
    drawPlaceFocus();
  }

  // Share link (spec "Share button"): the view lives in the URL hash, nothing is stored.
  // #g=<group>&s=<ticked source ids>&l=<less severe 1|0>&h=<hazard type>&p=<region>&m=<zoom>/<lat>/<lon>
  var SHARE_TEXT = "Zarzari combines official warnings with automatic and model-based signals. Every item shows its source.";

  function readShare() {
    var out = {}, hash = (window.location.hash || "").replace(/^#/, "");
    if (!hash || hash.indexOf("=") < 0) return null;
    hash.split("&").forEach(function (kv) {
      var i = kv.indexOf("=");
      if (i > 0) {
        try { out[kv.slice(0, i)] = decodeURIComponent(kv.slice(i + 1)); } catch (e) { /* bad escape: ignored */ }
      }
    });
    if (out.m) {
      var parts = out.m.split("/");
      var numRe = /^-?\d+(\.\d+)?$/;
      var m = parts.map(Number);
      out.map = parts.length === 3 && parts.every(function (v) { return numRe.test(v); }) &&
        Math.abs(m[1]) <= 85 && Math.abs(m[2]) <= 180 ?
        { zoom: Math.min(14, Math.max(1, m[0])), center: [m[2], m[1]] } : null;
    }
    return out;
  }
  state.share = readShare();

  function shareHash() {
    var parts = ["g=" + (state.peopleGroup || state.group)];
    if (state.sourcesReady) {
      parts.push("s=" + SOURCE_ROWS.filter(function (r) {
        return state.sourceInfo[r.id].available && state.sources[r.id];
      }).map(function (r) { return r.id; }).join(","));
      parts.push("l=" + (state.lessSevere ? 1 : 0));
    }
    if (state.hazardType) parts.push("h=" + encodeURIComponent(state.hazardType));
    if (state.place && state.place.view) parts.push("p=" + encodeURIComponent(state.place.place.key));
    if (map) {
      var c = map.getCenter();
      parts.push("m=" + map.getZoom().toFixed(2) + "/" + c.lat.toFixed(4) + "/" + c.lng.toFixed(4));
    }
    if (state.mode === "people") parts.push("v=people");
    return parts.join("&");
  }

  // The address bar follows the view (ticks, group, hazard card, place, map), without reloading.
  var urlTimer = null;
  function syncUrl() {
    if (state.share || !state.sourcesReady || !state.ready || !window.history || !history.replaceState) return;
    clearTimeout(urlTimer);
    urlTimer = setTimeout(function () {
      try { history.replaceState(null, "", "#" + shareHash()); } catch (e) { /* file:// or sandboxed */ }
    }, 300);
  }

  function shareUrl() {
    var loc = window.location;
    return loc.origin + loc.pathname + loc.search + "#" + shareHash();
  }

  // Ticks, group and hazard card from a shared link; unknown or unavailable sources are ignored.
  function applyShareSources() {
    var sh = state.share;
    if (!sh) return;
    if (typeof sh.s === "string") {
      var want = {};
      sh.s.split(",").forEach(function (id) { want[id] = true; });
      SOURCE_ROWS.forEach(function (r) {
        // Same rule as offered(), inlined so this function stands on its own.
        var info = state.sourceInfo[r.id];
        state.sources[r.id] = !!info && (info.available || !!info.pending) &&
          Object.prototype.hasOwnProperty.call(want, r.id);
      });
    }
    if (sh.l === "0" || sh.l === "1") state.lessSevere = sh.l === "1";
  }

  function applyShareView() {
    var sh = state.share;
    if (!sh) return;
    state.share = null;
    if (sh.g) setGroup(sh.g);
    // Own keys only: link values like "constructor" or "__proto__" must not match.
    var own = function (obj, key) { return !!obj && Object.prototype.hasOwnProperty.call(obj, key); };
    if (sh.h && own(HZ_NAME, sh.h) && HZ_NAME[sh.h]) setHazardType(sh.h);
    if (sh.p && own(state.admin1, sh.p) && state.admin1[sh.p]) openPlaceView(sh.p, false);
    if (sh.map && map) map.jumpTo(sh.map);
    syncUrl();
  }

  function shareView() {
    var url = shareUrl();
    var phone = window.matchMedia("(max-width: 767px)").matches;
    var line = (el("cards-summary-text") && el("cards-summary-text").textContent || "").trim();
    if (phone && navigator.share) {
      navigator.share({ title: "Zarzari", text: (line ? line + ". " : "") + SHARE_TEXT, url: url }).catch(function () {});
      return;
    }
    var fallback = function () {
      el("share-link").value = url;
      openPanel("share-panel");
      el("share-link").focus();
      el("share-link").select();
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () {
        showToast("Link copied. It opens the map as you see it now.", "link");
      }, fallback);
    } else fallback();
  }

  // First view (owner decision): the people group with the largest number under the
  // ticked sources, so a visitor sees a figure; with population figures this is
  // usually All people. People in need when all are 0.
  function busiestGroup() {
    var best = "in_need", most = 0;
    PEOPLE.forEach(function (g) {
      if (g === "population") return;
      if (!groupAvailable(g)) return;
      var n = cardCounts(g).total;
      if (n > most) { most = n; best = g; }
    });
    // best is only set from available groups, except the "in_need" start value; if
    // People in need is unavailable and every total is 0, use the first available group.
    return groupAvailable(best) ? best : PEOPLE.filter(function (g) {
      return g !== "population" && groupAvailable(g);
    })[0] || "in_need";
  }

  // Data -----------------------------------------------------------------------
  // Active severe items are counted and drawn strong, the same rules as
  // cap_alerts/situation.py. Less severe active items get sev "Muted" (drawn thin and
  // faded, never counted). EONET has no severity: every event is "Neutral", never counted.
  function signalsOf(id, doc, now) {
    var out = [];
    if (!doc) return out;
    var rules = (state.situation && state.situation.rules) || {};
    var active = (rules.active_hours || 48) * 3600000;
    var recent = function (iso) { var t = Date.parse(iso); return isFinite(t) && t >= now - active; };
    var add = function (lon, lat, p) {
      if (!isFinite(lon) || !isFinite(lat)) return;
      p.sid = id;
      p.rid = p.rid || "";
      out.push({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: p });
    };
    if (id === "gdacs") {
      (doc.features || []).forEach(function (f) {
        var p = f.properties || {}, c = (f.geometry || {}).coordinates || [];
        var sev = p.alertlevel === "Red" ? "Extreme" : p.alertlevel === "Orange" ? "Severe" :
          p.alertlevel === "Green" ? "Muted" : "";
        if (!sev || !(p.current === true || recent(p.todate || p.fromdate))) return;
        add(Number(c[0]), Number(c[1]), { sev: sev, htype: GDACS_HZ[p.eventtype] || "other", title: p.title || "GDACS event",
          when: p.fromdate ? "Open since " + fmtTime(p.fromdate) : "", url: p.url || "", rid: p.region_id });
      });
    } else if (id === "usgs") {
      var m6 = rules.magnitude_severe || 6;
      (doc.records || []).forEach(function (r) {
        var mag = typeof r.magnitude === "number" ? r.magnitude : NaN;
        var sev = r.alert === "red" || mag >= 7 ? "Extreme" : r.alert === "orange" || mag >= m6 ? "Severe" : "Muted";
        if (!recent(r.time)) return;
        add(Number(r.lon), Number(r.lat), { sev: sev, htype: "earthquake",
          title: "Magnitude " + mag + " earthquake" + (r.place ? ", " + r.place : ""),
          when: fmtTime(r.time) + ", magnitude " + mag, url: r.url || "", rid: r.region_id });
      });
    } else if (id === "eonet") {
      (doc.records || []).forEach(function (r) {
        add(Number(r.lon), Number(r.lat), { sev: "Neutral", htype: EONET_HZ[r.category] || "other",
          title: r.title || "Open event", when: r.date ? "Last update " + fmtTime(r.date) : "", url: r.link || "", rid: r.region_id });
      });
    } else if (id === "flood") {
      // Peak window in UTC calendar days, as situation.py does (near midnight it can differ from local time).
      var first = new Date(now).toISOString().slice(0, 10);
      var last = new Date(now + (rules.flood_hours || 72) * 3600000).toISOString().slice(0, 10);
      (doc.signals || []).forEach(function (s) {
        var peak = String(s.peak_date || "");
        // "high" passes p99 (counted); "elevated" passes p90 but not the flood threshold (muted).
        var sev = s.level === "high" ? "Severe" : s.level === "elevated" ? "Muted" : "";
        if (!sev || peak < first || peak > last) return;
        add(Number(s.lon), Number(s.lat), { sev: sev, htype: "flood",
          title: (s.river ? s.river + " at " : "River at ") + (s.point || "forecast point"),
          when: "Peak expected " + shortDate(peak) + (doc.data_date ? " · model run " + shortDate(doc.data_date) : ""),
          url: "https://open-meteo.com/en/docs/flood-api?latitude=" + Number(s.lat) + "&longitude=" + Number(s.lon),
          rid: s.region_id });
      });
    }
    return out;
  }

  // Starts once, at the very start of load(): the cards need only situation.json, so they
  // do not wait for the alert file, the areas or the boundaries (first view under 3 s on a phone).
  function loadSources() {
    if (state.sourcesLoading) return state.sourcesLoading;
    var nul = function () { return null; };
    var p = CFG.data ?
      Promise.resolve([CFG.situation || null].concat(SIGNAL_SOURCES.map(function (id) { return (CFG.signals || {})[id] || null; }))) :
      Promise.all([getJson("data/situation.json", "default").catch(nul)].concat(SIGNAL_SOURCES.map(function (id) {
        return getJson("data/" + rowOf(id).file).catch(nul);
      })));
    state.sourcesLoading = p.then(function (r) {
      state.situation = r[0];
      var now = Date.now();
      SIGNAL_SOURCES.forEach(function (id, i) { state.signals[id] = signalsOf(id, r[i + 1], now); });
      state.sourceInfo = sourceInfo(state.situation);
      state.sources = initialTicks();
      applyShareSources();
      state.sourcesReady = true;
      // A group the visitor already picked, or a valid group from a shared link, wins;
      // an unknown or unavailable shared group counts as absent.
      var sharedGroup = state.share && PEOPLE.indexOf(state.share.g) >= 0 && groupAvailable(state.share.g) &&
        state.share.g !== "population";
      // In Hazards mode state.group is "population"; a pick made there sits in
      // state.peopleGroup (setGroup stores every pick), so start from that.
      if (state.peopleGroup) state.group = state.peopleGroup;
      if (!state.groupPicked && !sharedGroup) state.group = busiestGroup();
      else if (sharedGroup) state.group = state.share.g;
      // Hazards mode counts all people; the vulnerable group waits for People mode.
      state.peopleGroup = state.group;
      if (state.mode === "hazards") state.group = "population";
      renderSources();
      drawSources();
      renderCards();
      if (state.ready) sourcesAfterAlerts();
    }).catch(function (err) {
      console.error("Could not load the figures:", err);
      // Forget the failed load so "Try again" asks for the figures again.
      state.sourcesLoading = null;
      cardsError();
      // A shared link still opens its place and map view without the figures.
      if (state.ready) applyShareView();
    });
    return state.sourcesLoading;
  }

  // Once both the figures and the alert file (with the boundaries) are in: CAP's
  // availability, the region outlines of the other hazards and a shared view.
  function sourcesAfterAlerts() {
    if (!state.ready) return;
    if (!state.sourcesReady) {
      // The figures failed before the alerts came in: a shared link still opens its
      // place and map view (the figures' own parts wait for "Try again").
      if (!state.sourcesLoading) applyShareView();
      return;
    }
    var capWas = offered("cap");
    state.sourceInfo = sourceInfo(state.situation);
    if (!capWas && state.sourceInfo.cap.available) capTick();
    renderSources();
    drawSources();
    renderCards();
    applyShareView();
  }

  // CAP's tick once it is offered again: the saved tick (ticked on a first visit) or the shared link's.
  function capTick() {
    var less = state.lessSevere;
    state.sources.cap = initialTicks().cap;
    state.lessSevere = less;
    if (state.share && typeof state.share.s === "string") state.sources.cap = state.share.s.split(",").indexOf("cap") >= 0;
  }

  // The alert file failed or is being tried again: CAP's row and the cards' note follow.
  function capStateChanged() {
    if (!state.sourcesReady) return;
    var capWas = offered("cap");
    state.sourceInfo = sourceInfo(state.situation);
    if (!capWas && offered("cap")) capTick();
    renderSources();
    renderCards();
  }

  // Map layers -------------------------------------------------------------------
  function dashOf(type) {
    var d = token("--map-dash-" + type).split(/\s+/).map(Number).filter(isFinite);
    return d.length >= 2 ? d : [1, 0];
  }

  var CAP_LAYERS = ["country-fill", "country-line", "stripe-fill", "stripe-line", "region-fill", "region-line",
    "outline-fill", "outline-line", "related-fill", "related-line", "selected-region", "selected-outline",
    "selected-country", "count-chips", "cap-symbol"];

  // Line looks shared by CAP areas and the regions of the other hazards: the severity
  // colour and weight when counted, thin and muted for less severe items.
  // Fill colour of a signal area in Hazards mode: the severity colour, muted when less severe.
  function sevFill(prop) {
    return ["match", ["get", prop], "Extreme", token("--sev-extreme"), "Severe", token("--sev-severe"),
      "Moderate", token("--sev-moderate"), "Minor", token("--sev-minor"), token("--color-text-muted")];
  }
  function lookColour(prop) {
    return ["match", ["get", prop], "Extreme", token("--sev-extreme"), "Severe", token("--sev-severe"),
      token("--color-text-muted")];
  }
  function lookWidth(prop) {
    return ["match", ["get", prop], "Extreme", num("--map-line-extreme"), "Severe", num("--map-line-severe"),
      num("--map-line-muted")];
  }
  function lookOf(sev) { return isCounted(sev) ? sev : "Muted"; }

  function visible(id, on) {
    if (map && map.getLayer(id)) map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  }

  // Unticking hides the source's layers at once; ticking shows them again.
  function applySourceLayers() {
    if (!map) return;
    CAP_LAYERS.forEach(function (l) { visible(l, isTicked("cap")); });
    styleHazardFill();
    SIGNAL_SOURCES.forEach(function (id) {
      visible("src-" + id + "-fill", isTicked(id) && state.mode === "hazards");
      visible("src-" + id + "-line", isTicked(id));
      visible("src-" + id + "-symbol", isTicked(id));
      visible("src-" + id + "-symbol-free", isTicked(id));
    });
    drawSignalChips();
    // People: the group picked in the main card is filled, if its source is ticked.
    MAP_PEOPLE.forEach(function (g) {
      var on = state.mode === "people" && state.sourcesReady && isTicked(g) && state.group === g;
      visible("people-" + g, on);
      visible("people-" + g + "-line", on);
    });
  }

  // Symbol images: shape = source type, outline colour = severity (or muted/neutral),
  // icon = hazard type.
  var imagesReady = null;
  function hazardImages() {
    if (imagesReady) return imagesReady;
    imagesReady = fetch(SPRITE).then(function (r) { return r.ok ? r.text() : ""; }).catch(function () { return ""; })
      .then(function (text) {
        // The sprite did not load: draw the shapes without icons now, try again next time.
        if (!text) imagesReady = null;
        var doc = text ? new DOMParser().parseFromString(text, "image/svg+xml") : null;
        var jobs = [];
        Object.keys(SHAPE).forEach(function (type) {
          LOOKS.forEach(function (sev) {
            Object.keys(HZ_ICON).forEach(function (h) {
              jobs.push(svgImage(symbolSvg(type, sev, h, doc)).then(function (img) {
                return [imageName(type, sev, h), img];
              }));
            });
          });
        });
        return Promise.all(jobs);
      }).then(function (pairs) {
        var out = {};
        pairs.forEach(function (p) { if (p[1]) out[p[0]] = p[1]; });
        return out;
      });
    return imagesReady;
  }

  function imageName(type, sev, htype) { return "hz-" + SHAPE[type] + "-" + sev + "-" + htype; }

  var ICON_BOX = 24;        // viewBox of every icon in the sprite

  // One shape per source type, from the tokens: circle official, diamond automatic,
  // rounded square model; solid, dashed or dotted line as --map-dash-<type> says.
  // Used by the map symbols and by the samples in the sources panel, so both match.
  function shapeSvg(type, s, w, fill, stroke) {
    var c = s / 2, r = c - w;
    var dash = type === "official" ? "" : dashOf(type).map(function (d) { return d * w; }).join(" ");
    var paint = ' fill="' + fill + '" stroke="' + stroke + '" stroke-width="' + w + '" stroke-linecap="round"' +
      (dash ? ' stroke-dasharray="' + dash + '"' : "");
    if (type === "automatic") {
      var h = r * Math.SQRT1_2;
      return '<rect x="' + (c - h) + '" y="' + (c - h) + '" width="' + 2 * h + '" height="' + 2 * h +
        '" transform="rotate(45 ' + c + " " + c + ')"' + paint + "/>";
    }
    if (type === "model") {
      var o = w + num("--map-symbol-inset");
      return '<rect x="' + o + '" y="' + o + '" width="' + (s - 2 * o) + '" height="' + (s - 2 * o) + '" rx="' + 2 * w + '"' + paint + "/>";
    }
    return '<circle cx="' + c + '" cy="' + c + '" r="' + r + '"' + paint + "/>";
  }

  // sev: "Severe" or "Extreme" (counted, severity colour), "Muted" (less severe: small,
  // thin, faded, in --color-text-muted) or "Neutral" (EONET: full size, --color-text-muted).
  function symbolSvg(type, sev, htype, doc) {
    var muted = sev === "Muted";
    var s = num(muted ? "--map-symbol-size-muted" : "--map-symbol-size"), w = num("--map-symbol-stroke"), c = s / 2;
    var line = muted ? num("--map-line-muted") : w;
    var colour = isCounted(sev) ? token("--sev-" + sev.toLowerCase()) : token("--color-text-muted");
    var shape = type === "model"
      ? shapeSvg(type, s, line, token("--map-river-flood"), token("--map-river-flood")).replace(/ stroke-dasharray="[^"]*"/, "")
      : shapeSvg(type, s, line, token("--color-surface-1"), colour);
    var inner = "";
    var sym = doc && doc.querySelector('[id="i-' + HZ_ICON[htype] + '"]');
    if (sym) {
      var ser = new XMLSerializer();
      Array.prototype.forEach.call(sym.childNodes, function (n) { if (n.nodeType === 1) inner += ser.serializeToString(n); });
    }
    var box = s * num("--map-symbol-icon-share"), k = num("--map-symbol-raster");
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + k * s + '" height="' + k * s + '" viewBox="0 0 ' + s + " " + s + '">' +
      "<g" + (muted ? ' opacity="' + num("--map-muted-opacity") + '"' : "") + ">" +
      shape + '<g transform="translate(' + (c - box / 2) + " " + (c - box / 2) + ") scale(" + box / ICON_BOX + ')" fill="none" stroke="' +
      token("--color-text") + '" stroke-width="' + w + '" stroke-linecap="round" stroke-linejoin="round">' + inner + "</g></g></svg>";
  }

  function svgImage(svg) {
    return new Promise(function (resolve) {
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () { resolve(null); };
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    });
  }

  // Order from bottom to top: basemap, people fill, CAP areas, hazard outlines,
  // basemap labels, hazard symbols.
  function addSourceLayers() {
    if (!map || map.getSource("people-in_need")) return;
    var labels = firstSymbolLayer();
    var underAlerts = map.getLayer("country-fill") ? "country-fill" : labels;
    MAP_PEOPLE.forEach(function (g) {
      map.addSource("people-" + g, { type: "geojson", data: EMPTY, attribution: rowOf(g).credit });
      map.addLayer({ id: "people-" + g, type: "fill", source: "people-" + g, layout: { visibility: "none" },
        paint: {
          "fill-color": ["step", ["get", "v"], peopleFill(g, 1), PEOPLE_STEPS[0], peopleFill(g, 2),
            PEOPLE_STEPS[1], peopleFill(g, 3), PEOPLE_STEPS[2], peopleFill(g, 4)],
          "fill-opacity": num("--map-people-fill-opacity")
        } }, underAlerts);
      map.addLayer({ id: "people-" + g + "-line", type: "line", source: "people-" + g, layout: { visibility: "none" },
        paint: { "line-color": token("--color-border"), "line-width": num("--map-people-line") } }, underAlerts);
    });
    styleCapLayers();
    map.addSource("src-chips", { type: "geojson", data: EMPTY });
    SIGNAL_SOURCES.forEach(function (id) {
      map.addSource("src-" + id, { type: "geojson", data: EMPTY, attribution: rowOf(id).credit });
      map.addSource("src-" + id + "-areas", { type: "geojson", data: EMPTY });
      map.addLayer({ id: "src-" + id + "-fill", type: "fill", source: "src-" + id + "-areas",
        layout: { visibility: state.mode === "hazards" ? "visible" : "none" },
        paint: { "fill-color": sevFill("sev"), "fill-opacity": num("--map-region-fill-opacity") } }, labels);
      map.addLayer({ id: "src-" + id + "-line", type: "line", source: "src-" + id + "-areas",
        layout: { "line-join": "round" },
        paint: { "line-color": lookColour("sev"), "line-width": lookWidth("sev") } }, labels);
    });
    hazardImages().then(function (imgs) {
      if (!map.getSource("src-gdacs")) return;
      Object.keys(imgs).forEach(function (k) { if (!map.hasImage(k)) map.addImage(k, imgs[k], { pixelRatio: num("--map-symbol-raster") }); });
      addCapSymbolLayer();
      var Z = num("--map-zoom-regions", 3.5);
      SIGNAL_SOURCES.forEach(function (id) {
        if (map.getLayer("src-" + id + "-symbol")) return;
        // Zoomed out, symbols in a country show as that country's chip (src-chips);
        // a symbol outside every region (at sea) is always drawn.
        // Two layers, because a zoom test in a filter only changes at whole zoom levels:
        // symbols in a country from the regions zoom on, symbols at sea at every zoom.
        var layout = {
          "icon-image": ["get", "img"], "icon-allow-overlap": true, "icon-ignore-placement": true,
          "symbol-sort-key": ["match", ["get", "sev"], "Extreme", 2, "Severe", 1, 0]
        };
        map.addLayer({ id: "src-" + id + "-symbol", type: "symbol", source: "src-" + id, minzoom: Z,
          filter: ["has", "cc"], layout: layout });
        map.addLayer({ id: "src-" + id + "-symbol-free", type: "symbol", source: "src-" + id,
          filter: ["!", ["has", "cc"]], layout: layout });
      });
      if (!map.getLayer("src-chips")) {
        map.addLayer({ id: "src-chips", type: "symbol", source: "src-chips", maxzoom: Z,
          layout: {
            // Dashed chip beside the CAP chip at the same country centre, so both show.
            "icon-image": "count-chip-signal", "text-field": ["to-string", ["get", "count"]],
            "icon-offset": signalChipOffset(true), "text-offset": signalChipOffset(false),
            "text-font": ["Noto Sans Bold"], "text-size": num("--map-chip-text-size", 12),
            "icon-allow-overlap": false, "text-allow-overlap": false
          },
          paint: { "text-color": token("--color-text") } });
        map.on("click", "src-chips", function (e) {
          var f = state.admin0[e.features[0].properties.cc];
          if (!f) return;
          var b = bbox(f.geometry);
          map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: px("--map-fit-list"), maxZoom: Z + 1 });
        });
        map.on("mouseenter", "src-chips", function () { map.getCanvas().style.cursor = "pointer"; });
        map.on("mouseleave", "src-chips", function () { map.getCanvas().style.cursor = ""; });
      }
      applySourceLayers();
    });
    drawSources();
    drawCapSymbols(capOutlines);
  }

  // CAP alerts (owner decision): no filled shading, because the people fill sits
  // underneath; a solid line in the severity colour (thin and muted when less severe)
  // and a circle symbol. The fill layers stay, fully transparent, so a click or hover
  // anywhere in an area still finds it.
  // Hazards mode (owner, 21 Dec 2026): CAP areas are filled in their severity colour, as
  // in the first map. People mode: no fill, because the people fill sits underneath.
  var ALERT_FILLS = ["country-fill", "stripe-fill", "region-fill", "outline-fill"];
  var alertFillOpacity = {};
  function styleHazardFill() {
    if (!map) return;
    ALERT_FILLS.forEach(function (l) {
      if (!map.getLayer(l)) return;
      if (!(l in alertFillOpacity)) alertFillOpacity[l] = map.getPaintProperty(l, "fill-opacity");
      map.setPaintProperty(l, "fill-opacity", state.mode === "hazards" ? alertFillOpacity[l] : 0);
    });
  }

  function styleCapLayers() {
    styleHazardFill();
    if (map.getLayer("country-line")) map.setPaintProperty("country-line", "line-color", lookColour("sev"));
    [["stripe-line", "stripe"], ["region-line", "sev"], ["outline-line", "severity"]].forEach(function (l) {
      if (!map.getLayer(l[0])) return;
      map.setPaintProperty(l[0], "line-color", lookColour(l[1]));
      map.setPaintProperty(l[0], "line-width", lookWidth(l[1]));
    });
    if (map.getLayer("region-line")) map.setPaintProperty("region-line", "line-dasharray", dashOf("official"));
    if (!map.getSource("cap-symbols")) map.addSource("cap-symbols", { type: "geojson", data: EMPTY });
  }

  // Circles sit under the count chips, so the number stays readable.
  function addCapSymbolLayer() {
    if (map.getLayer("cap-symbol") || !map.getSource("cap-symbols")) return;
    map.addLayer({ id: "cap-symbol", type: "symbol", source: "cap-symbols", minzoom: num("--map-zoom-regions"),
      layout: {
        "icon-image": ["get", "img"], "icon-allow-overlap": true, "icon-ignore-placement": true,
        "symbol-sort-key": ["get", "rank"]
      } }, map.getLayer("count-chips") ? "count-chips" : undefined);
  }

  // One circle per CAP region or outline, at its centre, in the look of its most
  // severe alert and with that alert's hazard icon.
  var capOutlines = [];
  function drawCapSymbols(outlines) {
    capOutlines = outlines || [];
    if (!map || !map.getSource("cap-symbols")) return;
    var feats = [];
    var add = function (lon, lat, sev, alert) {
      if (lon > 180) lon -= 360;
      // The most severe circle is drawn on top.
      feats.push({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] },
        properties: { img: imageName("official", lookOf(sev), alert ? capHazard(alert.properties) : "other"),
          rank: SEVERITIES.length - sevRank(sev) } });
    };
    Object.keys(state.regionAlerts).forEach(function (rid) {
      var info = state.admin1[rid].properties;
      if (info.lon == null) return;
      add(info.lon, info.lat, state.regionAlerts[rid].sev, alertsOf(state.regionAlerts[rid].alerts)[0]);
    });
    capOutlines.forEach(function (o) {
      var b = bbox(o.geometry);
      add((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, o.properties.severity, state.byId[o.properties.alert_id]);
    });
    map.getSource("cap-symbols").setData(fc(feats));
  }

  function drawSources() {
    if (!map || !map.getSource("people-in_need")) return;
    // The empty card depends on the other sources too (no CAP alert, but other hazards).
    if (state.ready && !state.features.length) render();
    SIGNAL_SOURCES.forEach(function (id) {
      var type = typeOf(id), regions = {};
      var shown = (state.signals[id] || []).filter(function (f) {
        return (state.lessSevere || f.properties.sev !== "Muted") &&
          (!state.hazardType || f.properties.htype === state.hazardType);
      });
      var feats = shown.map(function (f) {
        var p = f.properties;
        p.type = type;
        p.img = imageName(type, p.sev, HZ_ICON[p.htype] ? p.htype : "other");
        // The region that holds the point gets the outline: it is the region the count uses.
        // EONET events get no region outline (owner decision).
        if (id !== "eonet" && p.rid && state.admin1[p.rid]) regions[p.rid] = worse(regions[p.rid], p.sev);
        // cc only when that country has a centre for its chip; otherwise the symbol
        // stays drawn at every zoom instead of vanishing behind a chip that never shows.
        var cc = p.rid && state.admin1[p.rid] ? state.admin1[p.rid].properties.cc : "";
        if (cc && state.admin0[cc] && state.admin0[cc].properties.centre) p.cc = cc;
        else delete p.cc;
        return f;
      });
      var areas = Object.keys(regions).map(function (rid) {
        return { type: "Feature", geometry: state.admin1[rid].geometry, properties: { rid: rid, sev: regions[rid] } };
      });
      map.getSource("src-" + id).setData(fc(feats));
      map.getSource("src-" + id + "-areas").setData(fc(areas));
      // Line style follows the source type: solid official, dashed automatic, dotted model.
      map.setPaintProperty("src-" + id + "-line", "line-dasharray", dashOf(type));
      map.setLayoutProperty("src-" + id + "-line", "line-cap", type === "model" ? "round" : "butt");
    });
    var regions = (state.situation && state.situation.regions) || {};
    MAP_PEOPLE.forEach(function (g) {
      var feats = [];
      Object.keys(regions).forEach(function (rid) {
        var v = (((regions[rid] || {}).people || {})[g] || {}).value;
        // No figure, or 0: no fill (the basemap shows).
        if (typeof v === "number" && v > 0 && state.admin1[rid]) {
          feats.push({ type: "Feature", geometry: state.admin1[rid].geometry, properties: { rid: rid, v: v } });
        }
      });
      map.getSource("people-" + g).setData(fc(feats));
    });
    applySourceLayers();
  }

  // --map-signal-chip-offset is in ems of the chip text (lower right of the country
  // centre). text-offset takes ems; icon-offset takes px, so it is scaled by the text size.
  function signalChipOffset(icon) {
    var em = num("--map-signal-chip-offset", 1.6) * (icon ? num("--map-chip-text-size", 12) : 1);
    return [em, em];
  }

  // One chip per country with the number of ticked, shown signal symbols in it.
  function drawSignalChips() {
    if (!map || !map.getSource || !map.getSource("src-chips")) return;
    var per = {};
    SIGNAL_SOURCES.forEach(function (id) {
      if (!isTicked(id)) return;
      (state.signals[id] || []).forEach(function (f) {
        var p = f.properties;
        if (!p.cc || (!state.lessSevere && p.sev === "Muted")) return;
        if (state.hazardType && p.htype !== state.hazardType) return;
        per[p.cc] = (per[p.cc] || 0) + 1;
      });
    });
    var feats = Object.keys(per).filter(function (cc) {
      return state.admin0[cc] && state.admin0[cc].properties.centre;
    }).map(function (cc) {
      return { type: "Feature", geometry: { type: "Point", coordinates: state.admin0[cc].properties.centre },
        properties: { cc: cc, count: per[cc] } };
    });
    map.getSource("src-chips").setData(fc(feats));
  }

  // A signal source's symbols: in a country (from the regions zoom on) and at sea (always).
  function symbolLayers(id) { return ["src-" + id + "-symbol", "src-" + id + "-symbol-free"]; }

  function wireSignalLayers(fine) {
    SIGNAL_SOURCES.reduce(function (all, id) { return all.concat(symbolLayers(id)); }, []).forEach(function (layer) {
      map.on("mouseenter", layer, function () { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", layer, function () { map.getCanvas().style.cursor = ""; el("hover-label").hidden = true; });
      map.on("mousemove", layer, function (e) {
        if (!fine) return;
        var p = e.features[0].properties, label = el("hover-label");
        label.innerHTML = "<strong>" + esc(p.title) + '</strong><span class="sev">' +
          esc((HZ_NAME[p.htype] || "Other") + " · " + (TYPE_LABEL[p.type] || "") + " · " + rowOf(p.sid).name +
            (isCounted(p.sev) ? "" : " · not counted")) + "</span>";
        label.style.left = e.point.x + "px";
        label.style.top = e.point.y + "px";
        label.hidden = false;
      });
    });
  }

  // One automatic or model event in the detail panel, with its source and a link to it.
  function openSignal(p) {
    var row = rowOf(p.sid), url = safeUrl(p.url);
    var linkText = p.type === "model" ? "Open the forecast at " + row.site : "Open the event at " + row.site;
    state.place = null;
    highlight();
    el("detail-body").innerHTML = '<h2 class="place-title">' + esc(p.title) + "</h2>" +
      '<ul class="hazard-list"><li class="hazard-item sev-' + esc(p.sev) + '">' +
      '<span class="hazard-item-top">' + icon(HZ_ICON[p.htype] || "circle-dot") +
      '<span class="hazard-item-title">' + esc(HZ_NAME[p.htype] || "Other") + "</span>" + typeTag(p.type) + "</span>" +
      '<span class="meta">' + esc(sevText(p.sev) + " · " + row.name) + "</span>" +
      (p.when ? '<span class="meta">' + esc(p.when) + "</span>" : "") +
      (url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + icon("external-link") + esc(linkText) + "</a>" : "") +
      "</li></ul>";
    el("detail-back").hidden = true;
    el("detail-title").textContent = p.title;
    openPanel("detail-panel");
    el("detail-panel").dataset.signal = p.sid;
    el("detail-panel").dataset.counted = String(isCounted(p.sev));
  }

  function sevText(sev) {
    if (sev === "Muted") return "Less severe · not counted";
    if (sev === "Neutral") return "No severity level · not counted";
    return sev;
  }

  // Load ---------------------------------------------------------------------------
  // "no-cache" revalidates every file. situation.json uses the "default" mode instead, so
  // the browser reuses the <link rel="preload"> response and requests the file only once.
  function getJson(url, cacheMode) {
    return fetch(url, { cache: cacheMode || "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + ": HTTP " + r.status);
      return r.json();
    });
  }

  function loadData() {
    if (CFG.data) return Promise.resolve([CFG.data, CFG.status || { generated: CFG.data.generated }, CFG.areas || null]);
    return Promise.all([
      getJson("data/alerts.geojson"),
      getJson("data/status.json").catch(function () { return null; }),
      getJson("data/areas.geojson").catch(function () { return null; })
    ]);
  }

  // Static boundaries (Natural Earth, public domain). Without them the map still
  // shows authority outlines; matched regions then count as "somewhere in the country".
  function loadBoundaries() {
    return Promise.all([
      getJson(BASE + "boundaries/admin1.geojson").catch(function () { return null; }),
      getJson(BASE + "boundaries/admin0.geojson").catch(function () { return null; })
    ]).then(function (r) {
      indexBoundaries(r[0], r[1]);
      if (!r[0] || !r[1]) showToast("Region outlines could not be loaded. Alerts are still listed.", "octagon-alert");
    });
  }

  function load() {
    setState("loading", "Loading alerts…", "Reading the latest alert file.", null);
    el("s-fresh-text").textContent = "Loading alerts…";
    if (CFG.view === "loading") return;
    if (state.alertError) { state.alertError = false; capStateChanged(); }
    loadSources();
    var p = CFG.view === "error" ? Promise.reject(new Error("mock-up error state")) :
      Promise.all([loadData(), loadBoundaries()]).then(function (r) { return r[0]; });
    p.then(function (res) {
      state.features = ((res[0] && res[0].features) || []).filter(function (f) { return f && f.geometry; });
      state.features.forEach(function (f, i) {
        f.properties.id = f.properties.id || "a" + i;
        state.byId[f.properties.id] = f;
      });
      state.status = res[1] || { generated: res[0] && res[0].generated };
      state.areas = res[2] && res[2].features ? res[2].features : areasFromAlerts(state.features);
      state.ready = true;
      buildFilters();
      updateFigures();
      render();
      sourcesAfterAlerts();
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
      state.alertError = true;
      capStateChanged();
      // The other sources do not depend on the alert file: the panel still shows them.
      loadSources();
    });
  }

  var api = {
    state: state, render: render, openAlert: openAlert, openSoon: openSoon, selectPlace: selectPlace,
    regionPlace: regionPlace, countryPlace: countryPlace, placesInView: placesInView, hover: hover,
    openPanel: openPanel, closePanel: closePanel, showToast: showToast, setLegend: setLegend,
    setSource: setSource, isTicked: isTicked, tickAll: tickAll, openSources: openSources,
    shareUrl: shareUrl, counts: cardCounts, setGroup: setGroup, setHazardType: setHazardType, openPlace: openPlaceView,
    get map() { return map; }
  };
  window.capMap = api; // for tests, mock-ups and debugging only

  wire();
  if (initMap()) load();
})();
