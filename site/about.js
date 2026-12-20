/* About and sources page: lists the feeds from data/status.json. */
(function () {
  "use strict";
  var CFG = window.ZARZARI_CONFIG || {};
  var SPRITE = (CFG.assetBase || "") + "assets/icons/sprite.svg";
  var el = function (id) { return document.getElementById(id); };

  function safeUrl(value) {
    try {
      var u = new URL(String(value), window.location.href);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch (e) {
      return "";
    }
  }

  function icon(name) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon icon-sm");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", SPRITE + "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  function show(st) {
    if (st.generated) {
      el("last-update").textContent = "Last update: " + new Date(st.generated).toLocaleString("en-GB", {
        weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZoneName: "short"
      }) + ".";
    }
    var sources = (st.sources || []).slice().sort(function (a, b) {
      return ((a.country || "") + a.authority).localeCompare((b.country || "") + b.authority);
    });
    el("feeds-intro").textContent = sources.length + " official feeds were read at the last update; " +
      (st.feeds_failed || 0) + " could not be read.";
    var list = el("feeds");
    sources.forEach(function (s) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = safeUrl(s.url) || "#";
      a.rel = "noopener";
      a.textContent = (s.country ? s.country + ": " : "") + s.authority;
      var status = document.createElement("span");
      status.className = "feed-status " + (s.ok ? "ok" : "failed");
      status.appendChild(icon(s.ok ? "check" : "octagon-alert"));
      status.appendChild(document.createTextNode(s.ok ? " " + s.alerts + " alerts" : " Feed failed"));
      li.appendChild(a);
      li.appendChild(status);
      list.appendChild(li);
    });
  }

  var p = CFG.status ? Promise.resolve(CFG.status) :
    fetch("data/status.json", { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  p.then(show).catch(function (err) {
    console.error("Could not load the feed list:", err);
    el("feeds-intro").textContent = "The feed list could not be loaded right now. Try again in a minute.";
  });
})();
