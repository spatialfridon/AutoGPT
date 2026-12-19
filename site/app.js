/* CAP alert map. Reads data/alerts.geojson and data/status.json, no API keys. */
(function () {
  "use strict";

  var SEVERITIES = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"];
  var COLOURS = {
    Extreme: "#7f1d1d",
    Severe: "#dc2626",
    Moderate: "#f97316",
    Minor: "#eab308",
    Unknown: "#6b7280"
  };

  var el = function (id) { return document.getElementById(id); };
  var state = { features: [], status: null, layer: null };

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

  function fmtTime(iso) {
    if (!iso) return "not given";
    var d = new Date(iso);
    if (isNaN(d)) return esc(iso);
    return d.toLocaleString(undefined, {
      year: "numeric", month: "short", day: "numeric",
      hour: "2-digit", minute: "2-digit", timeZoneName: "short"
    });
  }

  function ago(iso) {
    var mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (!isFinite(mins)) return "";
    if (mins < 1) return "just now";
    if (mins < 60) return mins + " min ago";
    return Math.round(mins / 60) + " h ago";
  }

  // Map ------------------------------------------------------------------
  var map = L.map("map", { worldCopyJump: true, minZoom: 2 }).setView([20, 10], 2);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);

  function style(feature) {
    var c = COLOURS[feature.properties.severity] || COLOURS.Unknown;
    return { color: c, weight: 1.5, fillColor: c, fillOpacity: 0.35 };
  }

  // Alerts without an area shape: one marker per country with the count.
  function countryMarkers(list) {
    var groups = {};
    list.forEach(function (f) {
      var k = f.properties.country_code;
      (groups[k] = groups[k] || []).push(f);
    });
    return Object.keys(groups).map(function (k) {
      var items = groups[k].slice().sort(function (a, b) {
        return SEVERITIES.indexOf(a.properties.severity) - SEVERITIES.indexOf(b.properties.severity);
      });
      var top = items[0].properties.severity;
      var c = items[0].geometry.coordinates;
      var icon = L.divIcon({
        className: "country-pin",
        html: '<span class="sev-' + esc(top) + '">' + items.length + "</span>",
        iconSize: [34, 34],
        iconAnchor: [17, 17]
      });
      var html = '<div class="alert-pop"><h3>' + esc(items[0].properties.country) + ": " +
        items.length + " alert" + (items.length === 1 ? "" : "s") + " without an area shape</h3>" +
        "<p><em>These alerts name their areas only by code or text, so they are shown at the country's centre.</em></p>" +
        '<div class="group">' + items.map(function (f) {
          var p = f.properties;
          return "<details><summary><span class=\"badge sev-" + esc(p.severity) + "\">" + esc(p.severity) +
            "</span> " + esc(p.headline) + (p.area ? " (" + esc(p.area).slice(0, 80) + ")" : "") +
            "</summary>" + popupHtml(p) + "</details>";
        }).join("") + "</div></div>";
      return L.marker([c[1], c[0]], { icon: icon, title: items.length + " alerts" })
        .bindPopup(html, { maxWidth: 380, autoPanPadding: [20, 20] });
    });
  }

  function popupHtml(p) {
    var link = safeUrl(p.link);
    var web = safeUrl(p.web);
    var reg = safeUrl(p.register_url);
    var rows = [
      ["Hazard", esc(p.event)],
      ["Severity", esc(p.severity)],
      ["Urgency", esc(p.urgency)],
      ["Certainty", esc(p.certainty)],
      ["Issued", fmtTime(p.sent)],
      ["Expires", fmtTime(p.expires)],
      ["Area", esc(p.area || "not given")],
      ["Country", esc(p.country)]
    ];
    var html = '<div class="alert-pop">' +
      '<span class="badge sev-' + esc(p.severity) + '">' + esc(p.severity) + "</span>" +
      "<h3>" + esc(p.headline) + "</h3>" +
      '<p class="src">Issued by ' + esc(p.authority) + "</p>" +
      "<dl>" + rows.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + r[1] + "</dd>"; }).join("") + "</dl>";
    if (!p.area_shape) {
      html += "<p><em>The alert gives no area shape; it is shown at the country's centre.</em></p>";
    }
    if (p.description) html += '<p class="text">' + esc(p.description) + "</p>";
    if (p.instruction) html += '<p class="text"><strong>Instruction:</strong> ' + esc(p.instruction) + "</p>";
    if (link) html += '<a class="more" href="' + esc(link) + '" target="_blank" rel="noopener">Official alert (original CAP message)</a>';
    if (web) html += '<a class="more" href="' + esc(web) + '" target="_blank" rel="noopener">Issuing authority website</a>';
    if (reg) html += '<a class="more" href="' + esc(reg) + '" target="_blank" rel="noopener">Authority in the WMO register</a>';
    return html + "</div>";
  }

  // Filters --------------------------------------------------------------
  function counts(key) {
    var c = {};
    state.features.forEach(function (f) {
      var v = f.properties[key] || "";
      if (v) c[v] = (c[v] || 0) + 1;
    });
    return c;
  }

  function fill(select, entries) {
    entries.forEach(function (e) {
      var o = document.createElement("option");
      o.value = e[0];
      o.textContent = e[1];
      select.appendChild(o);
    });
  }

  function buildFilters() {
    var sev = counts("severity");
    fill(el("f-severity"), SEVERITIES.filter(function (s) { return sev[s]; })
      .map(function (s) { return [s, s + " (" + sev[s] + ")"]; }));
    var ev = counts("event");
    fill(el("f-event"), Object.keys(ev)
      .sort(function (a, b) { return ev[b] - ev[a] || a.localeCompare(b); })
      .map(function (k) { return [k, k + " (" + ev[k] + ")"]; }));
    var names = {};
    state.features.forEach(function (f) { names[f.properties.country_code] = f.properties.country; });
    var cc = counts("country_code");
    fill(el("f-country"), Object.keys(cc)
      .sort(function (a, b) { return String(names[a]).localeCompare(String(names[b])); })
      .map(function (k) { return [k, (names[k] || k) + " (" + cc[k] + ")"]; }));
  }

  function selected() {
    return {
      severity: el("f-severity").value,
      event: el("f-event").value,
      country: el("f-country").value
    };
  }

  function matches(f, s) {
    var p = f.properties;
    return (!s.severity || p.severity === s.severity) &&
      (!s.event || p.event === s.event) &&
      (!s.country || p.country_code === s.country);
  }

  function countriesOf(list) {
    var set = {};
    list.forEach(function (f) { set[f.properties.country_code] = true; });
    return Object.keys(set).length;
  }

  function render() {
    var s = selected();
    var shown = state.features.filter(function (f) { return matches(f, s); });
    // Least severe first so the most severe areas are drawn on top.
    shown.sort(function (a, b) {
      return SEVERITIES.indexOf(b.properties.severity) - SEVERITIES.indexOf(a.properties.severity);
    });
    if (state.layer) map.removeLayer(state.layer);
    var shaped = shown.filter(function (f) { return f.properties.area_shape; });
    var shapeless = shown.filter(function (f) { return !f.properties.area_shape; });
    state.layer = L.featureGroup();
    L.geoJSON({ type: "FeatureCollection", features: shaped }, {
      style: style,
      onEachFeature: function (feature, layer) {
        layer.bindPopup(popupHtml(feature.properties), { maxWidth: 360, autoPanPadding: [20, 20] });
      }
    }).addTo(state.layer);
    countryMarkers(shapeless).forEach(function (m) { m.addTo(state.layer); });
    state.layer.addTo(map);

    var total = state.features.length;
    var gen = state.status && state.status.generated;
    var text = total + " alert" + (total === 1 ? "" : "s") + " in " + countriesOf(state.features) +
      " countr" + (countriesOf(state.features) === 1 ? "y" : "ies");
    if (shown.length !== total) {
      text += " (showing " + shown.length + " in " + countriesOf(shown) + ")";
    }
    text += " · last update " + (gen ? fmtTime(gen) + " (" + ago(gen) + ")" : "unknown");
    el("summary").textContent = text;

    if (s.country && shown.length) {
      var b = state.layer.getBounds();
      if (b.isValid()) map.fitBounds(b, { maxZoom: 7, padding: [20, 20] });
    }
  }

  ["f-severity", "f-event", "f-country"].forEach(function (id) {
    el(id).addEventListener("change", render);
  });
  el("f-reset").addEventListener("click", function () {
    el("filters").reset();
    map.setView([20, 10], 2);
    render();
  });
  el("toggle-filters").addEventListener("click", function () {
    var open = el("filters").classList.toggle("open");
    el("toggle-filters").setAttribute("aria-expanded", open ? "true" : "false");
    setTimeout(function () { map.invalidateSize(); }, 50);
  });

  // Sources dialog -------------------------------------------------------
  function showSources() {
    var st = state.status;
    var list = el("sources-list");
    list.textContent = "";
    if (!st) {
      el("sources-intro").textContent = "Feed status is not available.";
    } else {
      el("sources-intro").textContent = st.feeds_total + " official feeds read, " +
        st.feeds_failed + " failed at the last update. Countries without a CAP feed show no alerts.";
      st.sources.slice().sort(function (a, b) {
        return (a.country + a.authority).localeCompare(b.country + b.authority);
      }).forEach(function (s) {
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = safeUrl(s.url) || "#";
        a.rel = "noopener";
        a.target = "_blank";
        a.textContent = (s.country ? s.country + ": " : "") + s.authority;
        li.appendChild(a);
        var note = document.createElement("span");
        note.textContent = s.ok ? " (" + s.alerts + " alerts)" : " (feed failed)";
        if (!s.ok) li.className = "failed";
        li.appendChild(note);
        list.appendChild(li);
      });
    }
    var dlg = el("sources-dialog");
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }
  el("show-sources").addEventListener("click", showSources);

  // Load -----------------------------------------------------------------
  function getJson(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + ": HTTP " + r.status);
      return r.json();
    });
  }

  Promise.all([
    getJson("data/alerts.geojson"),
    getJson("data/status.json").catch(function () { return null; })
  ]).then(function (res) {
    state.features = (res[0] && res[0].features) || [];
    state.status = res[1] || { generated: res[0] && res[0].generated };
    buildFilters();
    render();
  }).catch(function (err) {
    el("summary").textContent = "Could not load alerts: " + err.message;
  });

  // Exposed for tests and debugging only.
  window.capMap = { state: state, map: map, render: render };
})();
