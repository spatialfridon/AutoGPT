/*
 * AGPT-97 mock-up driver. SAMPLE DATA ONLY: every figure, hazard and source
 * time below is invented to show the design. Boundaries: Natural Earth
 * (public domain), simplified, from ../boundaries-sample.js.
 *
 * The map is a plain SVG drawn here so the mock-ups render offline. It is
 * not the real basemap; the build uses MapLibre and the dark OpenFreeMap
 * style, with the layer styles in docs/design/AGPT-97.md.
 *
 * Views (?view=): desktop (default), hazard, countries, place, share,
 * loading, phone-collapsed, phone-sources. Open them at 1440 px for desktop
 * and at 390 px for phone; the layout follows the width.
 */
(function () {
  "use strict";
  var view = new URLSearchParams(location.search).get("view") || "desktop";
  var SPRITE = "assets/icons/sprite.svg#i-";
  var NS = "http://www.w3.org/2000/svg";

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  function num(name) { return parseFloat(css(name)); }

  /* Sample people in need per Ukrainian oblast, as a class 1-4 (see the
     people scale). Romanian counties: no people data (no fill). */
  var PEOPLE_CLASS = {
    "UA-14": 4, "UA-63": 4, "UA-23": 4, "UA-65": 4, "UA-09": 4,
    "UA-12": 3, "UA-48": 3, "UA-59": 3, "UA-51": 3, "UA-30": 3,
    "UA-74": 2, "UA-32": 2, "UA-53": 2, "UA-35": 2, "UA-46": 2, "UA-05": 2, "UA-77": 2
  };

  /* Sample hazards. type: official | automatic | model. sev: Severe | Extreme. */
  var HAZARDS = [
    { id: "h1", kind: "flood", type: "official", sev: "Severe", regions: ["UA-77", "UA-26"] },
    { id: "h2", kind: "storm", type: "official", sev: "Extreme", regions: ["UA-51"] },
    { id: "h7", kind: "flood", type: "official", sev: "Severe", regions: ["UA-65"] },
    { id: "h3", kind: "flood", type: "model", sev: "Severe", regions: ["UA-65"], point: [33.25, 46.78] },
    { id: "h4", kind: "storm", type: "automatic", sev: "Severe", regions: ["UA-65"], point: [33.95, 46.35] },
    { id: "h5", kind: "earthquake", type: "automatic", sev: "Severe", regions: ["RO-VN"], point: [26.6, 45.7] },
    { id: "h6", kind: "fire", type: "automatic", sev: "Severe", regions: ["UA-63"], point: [36.9, 49.8] },
    { id: "h8", kind: "cold", type: "official", sev: "Severe", regions: ["UA-59", "UA-74"] }
  ];
  var ICON = { flood: "waves", storm: "cloud-lightning", fire: "flame", earthquake: "activity",
    heat: "thermometer-sun", cold: "snowflake", other: "circle-dot" };
  var TYPE_RANK = { official: 3, automatic: 2, model: 1 };

  /* Projection: equirectangular, scaled by cos(48°), fitted to a box. */
  function makeProjection(box) {
    var k = Math.cos(48 * Math.PI / 180);
    var gw = (41.5 - 21.5) * k, gh = 52.6 - 43.4;
    var scale = Math.min(box.width / gw, box.height / gh);
    var ox = box.left + (box.width - gw * scale) / 2;
    var oy = box.top + (box.height - gh * scale) / 2;
    return function (lon, lat) {
      return [ox + (lon - 21.5) * k * scale, oy + (52.6 - lat) * scale];
    };
  }

  function pathFor(geom, project) {
    var polys = geom.type === "Polygon" ? [geom.coordinates] : geom.coordinates;
    var d = "";
    polys.forEach(function (poly) {
      poly.forEach(function (ring) {
        ring.forEach(function (pt, i) {
          var p = project(pt[0], pt[1]);
          d += (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1);
        });
        d += "Z";
      });
    });
    return d;
  }

  function el(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(n);
    return n;
  }

  function dash(type, width) {
    var parts = css("--map-dash-" + type).split(/\s+/).map(Number);
    return parts.map(function (p) { return (p * width).toFixed(2); }).join(" ");
  }

  function sevColour(sev) { return css(sev === "Extreme" ? "--sev-extreme" : "--sev-severe"); }
  function sevWidth(sev) { return num(sev === "Extreme" ? "--map-line-extreme" : "--map-line-severe"); }

  /* One hazard symbol: circle = official, diamond = automatic, square = model. */
  function symbol(svg, x, y, h, dimmed) {
    var size = num("--map-symbol-size"), r = size / 2, stroke = num("--map-symbol-stroke");
    var g = el("g", { transform: "translate(" + x.toFixed(1) + " " + y.toFixed(1) + ")", opacity: dimmed ? css("--map-dim-opacity") : 1 }, svg);
    var common = { fill: css("--color-surface-1"), stroke: sevColour(h.sev), "stroke-width": stroke,
      "stroke-linecap": "round", "stroke-dasharray": dash(h.type, stroke) };
    var shape;
    if (h.type === "official") shape = el("circle", { r: r }, g);
    else if (h.type === "automatic") shape = el("rect", { x: -r * 0.78, y: -r * 0.78, width: r * 1.56, height: r * 1.56, transform: "rotate(45)" }, g);
    else shape = el("rect", { x: -r * 0.86, y: -r * 0.86, width: r * 1.72, height: r * 1.72, rx: 2 }, g);
    Object.keys(common).forEach(function (k) { shape.setAttribute(k, common[k]); });
    var icon = num("--icon-sm") * 0.875;
    var use = el("use", { href: SPRITE + ICON[h.kind], x: -icon / 2, y: -icon / 2, width: icon, height: icon, color: css("--color-text") }, g);
    use.style.color = css("--color-text");
    return g;
  }

  function drawMap(opts) {
    var B = window.BOUNDARIES;
    var host = document.getElementById("map");
    host.innerHTML = "";
    var W = host.clientWidth, H = host.clientHeight;
    var svg = el("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img",
      "aria-label": "Mock-up map with sample data" }, host);
    var phone = W < 768;
    var top = opts.mapTop || 260;
    var left = phone ? 8 : (opts.panelLeft ? num("--panel-width") + 40 : 40);
    var right = phone ? 8 : (opts.panelRight ? num("--detail-width") + 40 : 80);
    var bottom = phone ? (opts.sheet ? H * 0.6 : 90) : 70;
    var project = makeProjection({ left: left, top: top, width: W - left - right, height: Math.max(120, H - top - bottom) });

    var land = el("g", {}, svg);
    B.countries.features.forEach(function (f) {
      el("path", { d: pathFor(f.geometry, project), fill: css("--color-surface-1"),
        stroke: css("--color-border-strong"), "stroke-width": num("--map-line-country") }, land);
    });

    if (opts.bare) return; /* loading: basemap only */
    var selected = opts.place || null;
    var filterKind = opts.hazard || null;
    var regionsById = {};
    var people = el("g", { opacity: selected ? css("--map-dim-opacity") : 1 }, svg);
    var selPeople = el("g", {}, svg);
    B.regions.features.forEach(function (f) {
      regionsById[f.properties.rid] = f;
      var c = PEOPLE_CLASS[f.properties.rid];
      var group = f.properties.rid === selected ? selPeople : people;
      el("path", { d: pathFor(f.geometry, project),
        fill: c ? css("--people-fill-" + c) : "none",
        "fill-opacity": c ? css("--map-people-fill-opacity") : 0,
        stroke: css("--color-border"), "stroke-width": num("--map-people-line") }, group);
    });

    /* Hazard outlines: one outline per region, in the style of its strongest
       source type and highest severity. */
    var shown = HAZARDS.filter(function (h) {
      if (opts.unticked && opts.unticked.indexOf(h.type + ":" + h.kind) >= 0) return false;
      return !filterKind || h.kind === filterKind;
    });
    var byRegion = {};
    shown.forEach(function (h) {
      h.regions.forEach(function (rid) { (byRegion[rid] = byRegion[rid] || []).push(h); });
    });
    var outlines = el("g", { fill: "none", "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    Object.keys(byRegion).forEach(function (rid) {
      var list = byRegion[rid].slice().sort(function (a, b) {
        return (TYPE_RANK[b.type] - TYPE_RANK[a.type]) || (b.sev === "Extreme") - (a.sev === "Extreme");
      });
      var top1 = list[0];
      var extreme = list.some(function (h) { return h.sev === "Extreme"; });
      var sev = extreme ? "Extreme" : "Severe";
      var w = sevWidth(sev);
      var f = regionsById[rid];
      if (!f) return;
      el("path", { d: pathFor(f.geometry, project), stroke: sevColour(sev), "stroke-width": w,
        "stroke-dasharray": dash(top1.type, w),
        opacity: selected && rid !== selected ? css("--map-dim-opacity") : 1 }, outlines);
    });

    if (selected && regionsById[selected]) {
      el("path", { d: pathFor(regionsById[selected].geometry, project), fill: "none",
        stroke: css("--color-text"), "stroke-width": num("--map-line-place-selected") }, svg);
    }

    /* Symbols: at the point for point hazards, at the region centre for areas;
       several hazards in one region sit side by side. */
    var symbols = el("g", {}, svg);
    var size = num("--map-symbol-size");
    Object.keys(byRegion).forEach(function (rid) {
      var f = regionsById[rid];
      if (!f) return;
      var areaOnly = byRegion[rid].filter(function (h) { return !h.point && h.regions[0] === rid; });
      var c = project(f.properties.lon, f.properties.lat);
      areaOnly.forEach(function (h, i) {
        symbol(symbols, c[0] + (i - (areaOnly.length - 1) / 2) * (size + 4), c[1], h, selected && rid !== selected);
      });
    });
    shown.filter(function (h) { return h.point; }).forEach(function (h) {
      var p = project(h.point[0], h.point[1]);
      symbol(symbols, p[0], p[1], h, selected && h.regions.indexOf(selected) < 0);
    });

    /* Country labels and the selected place's label */
    var labels = el("g", { fill: css("--color-text-muted"), "font-family": css("--font-sans"),
      "font-size": num("--map-chip-text-size") + 1, "font-weight": 600, "letter-spacing": "0.08em" }, svg);
    [["UKRAINE", 31.2, 51.7], ["ROMANIA", 24.2, 46.9]].forEach(function (l) {
      var p = project(l[1], l[2]);
      var t = el("text", { x: p[0], y: p[1], "text-anchor": "middle" }, labels);
      t.textContent = l[0];
    });
    if (selected && regionsById[selected]) {
      var sp = regionsById[selected].properties;
      var lp = project(sp.lon, sp.lat - 0.55);
      var t2 = el("text", { x: lp[0], y: lp[1] + 18, "text-anchor": "middle", fill: css("--color-text"),
        "font-family": css("--font-sans"), "font-size": 13, "font-weight": 600 }, svg);
      t2.textContent = sp.name;
    }
  }

  /* Views ------------------------------------------------------------------ */
  function measure() {
    var top = document.querySelector(".screen-top");
    if (!top) return 0;
    var r = top.getBoundingClientRect();
    var y = Math.round(r.bottom + 12);
    document.documentElement.style.setProperty("--sources-top", y + "px");
    document.documentElement.style.setProperty("--panel-top", y + "px");
    return y;
  }

  function show(id, on) {
    var n = document.getElementById(id);
    if (n) n.hidden = !on;
  }

  function run() {
    var phone = window.innerWidth < 768;
    var body = document.body;
    var opts = {};
    var screenTop = document.querySelector(".screen-top");

    if (view === "hazard") {
      var cards = document.querySelector(".hazard-cards");
      cards.classList.add("has-pressed");
      document.querySelectorAll(".hazard-card").forEach(function (b) {
        if (b.dataset.kind) b.setAttribute("aria-pressed", b.dataset.kind === "flood" ? "true" : "false");
      });
      show("filter-note", true);
      opts.hazard = "flood";
    }
    if (view === "place") opts.place = "UA-65";
    if (view === "loading") body.dataset.state = "loading";
    if (view === "phone-collapsed") { screenTop.classList.add("is-collapsed"); opts.collapsed = true; }

    var panelOpen = phone ? view === "phone-sources" : true;
    show("sources-panel", panelOpen);
    show("place-panel", view === "place");
    show("countries-panel", view === "countries");
    show("share-toast", view === "share");
    if (view === "place") body.dataset.panel = "place-panel";
    if (phone && (view === "place" || view === "phone-sources" || view === "countries")) {
      screenTop.classList.add("is-collapsed");
      opts.collapsed = true;
      opts.sheet = true;
    }
    if (view === "loading") {
      document.querySelectorAll("[data-loaded]").forEach(function (n) { n.hidden = true; });
      document.querySelectorAll("[data-loading]").forEach(function (n) { n.hidden = false; });
    }
    var y = measure();
    opts.mapTop = y;
    opts.panelLeft = panelOpen && !phone;
    opts.panelRight = !phone && (view === "place" || view === "countries");
    opts.bare = view === "loading";
    drawMap(opts);
    document.documentElement.dataset.mockReady = "1";
  }

  document.addEventListener("DOMContentLoaded", function () {
    var ribbon = document.createElement("p");
    ribbon.className = "mock-ribbon mock-ribbon-top";
    ribbon.textContent = "Mock-up · sample data, not real figures";
    document.body.appendChild(ribbon);
    run();
  });
})();
