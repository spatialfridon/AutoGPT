/*
 * Mock-up driver: runs the real page (site/index.html markup, site/app.js,
 * site/style.css, site/tokens.css) on the SAMPLE data and opens one state,
 * chosen with ?view=. Views: main, alert, alert-lang, list, filters, soon,
 * empty-area, loading, error.
 */
(function () {
  var view = new URLSearchParams(location.search).get("view") || "main";
  var ribbon = document.createElement("p");
  ribbon.className = "mock-ribbon";
  ribbon.textContent = "Mock-up · sample data, not real alerts";
  document.addEventListener("DOMContentLoaded", function () { document.body.appendChild(ribbon); });

  function whenIdle(map, fn) {
    if (map.loaded()) setTimeout(fn, 300); else map.once("idle", fn);
  }

  window.ZARZARI_CONFIG = {
    data: window.SAMPLE,
    view: view,
    onReady: function (api) {
      var map = api.map;
      var byId = api.state.byId;
      var go = {
        alert: function () { map.jumpTo({ center: [124.6, 13.4], zoom: 4.6 }); api.openAlert(byId.s1); },
        "alert-lang": function () { map.jumpTo({ center: [-3.7, 40.4], zoom: 4.5 }); api.openAlert(byId.s20); },
        list: function () {
          var items = api.state.features.filter(function (f) { return f.properties.country_code === "ES"; });
          api.openList("Spain: " + items.length + " alerts", items,
            "These alerts name their areas by code or text only, so they are shown at the centre of the country.");
        },
        filters: function () {
          ["Extreme", "Severe"].forEach(function (s) {
            var chip = document.querySelector('#f-severity-chips [data-sev="' + s + '"]');
            if (chip) chip.click();
          });
          api.openPanel("filters-panel");
        },
        soon: function () { api.openSoon(); },
        "empty-area": function () {
          map.jumpTo({ center: [24.0, 62.0], zoom: 4.6 });
          api.showToast("No active alerts in this area.", "search-x");
        }
      }[view];
      if (go) whenIdle(map, go);
      document.documentElement.dataset.mockReady = "1";
    }
  };
})();
