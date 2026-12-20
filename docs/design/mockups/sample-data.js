/*
 * SAMPLE DATA for the design mock-ups only. Invented alerts with rough,
 * hand-drawn areas, so the mock-ups show every state. Not real warnings.
 * Issuers are named "Sample ..." on purpose. The live page reads
 * data/alerts.geojson built from the official feeds.
 */
window.SAMPLE = (function () {
  var now = Date.now();
  var issued = new Date(now - 3 * 3600000).toISOString();
  var later = function (h) { return new Date(now + h * 3600000).toISOString(); };
  function area(id, sev, event, headline, country, cc, coords, extra) {
    var p = {
      id: id, severity: sev, event: event, headline: headline, country: country,
      country_code: cc, urgency: "Expected", certainty: "Likely", sent: issued,
      expires: later(20), area: extra && extra.area || "Sample area",
      authority: "Sample national weather service (sample data)", language: "en",
      area_shape: true, link: "https://alertingauthority.wmo.int/",
      description: "Sample text for the mock-up. The live page shows the description written by the issuing authority.",
      instruction: "Sample instruction. The live page shows the authority's own advice."
    };
    for (var k in extra || {}) p[k] = extra[k];
    return { type: "Feature", properties: p, geometry: { type: "Polygon", coordinates: [coords.concat([coords[0]])] } };
  }
  function point(id, sev, event, headline, country, cc, lon, lat, extra) {
    var f = area(id, sev, event, headline, country, cc, [[0, 0], [0, 0], [0, 0]], extra);
    f.properties.area_shape = false;
    f.geometry = { type: "Point", coordinates: [lon, lat] };
    return f;
  }
  var features = [
    area("s1", "Extreme", "Typhoon", "Typhoon warning: very destructive winds expected", "Philippines", "PH",
      [[120.4, 12.2], [123.2, 11.6], [125.9, 12.4], [126.2, 15.1], [124.1, 17.2], [121.2, 17.4], [120.1, 15.2]],
      { area: "Eastern Visayas, Bicol Region and southern Luzon (sample)", urgency: "Immediate", certainty: "Observed",
        expires: later(14) }),
    area("s2", "Severe", "Tornado watch", "Tornado watch for parts of the southern plains", "United States", "US",
      [[-98.2, 35.1], [-94.6, 34.8], [-91.8, 37.2], [-92.4, 40.3], [-95.9, 40.9], [-98.6, 38.2]],
      { area: "Northeast Oklahoma, southeast Kansas, southwest Missouri (sample)" }),
    area("s3", "Moderate", "Flood warning", "Flood warning for river valleys near the coast", "United States", "US",
      [[-95.4, 29.2], [-92.8, 29.6], [-89.4, 29.4], [-89.2, 31.3], [-92.6, 31.5], [-95.1, 30.9]]),
    area("s4", "Severe", "Bushfire", "Watch and act: bushfire moving east", "Australia", "AU",
      [[146.8, -34.6], [149.2, -34.9], [151.3, -33.4], [151.6, -30.6], [148.9, -30.1], [147.1, -31.8]]),
    area("s5", "Moderate", "Wind", "Strong wind gusts along the North Sea coast", "Germany", "DE",
      [[6.1, 53.2], [8.7, 53.4], [11.2, 53.9], [11.0, 54.9], [8.4, 55.0], [6.8, 54.2]]),
    area("s6", "Minor", "Heavy rain", "Heavy rain possible this afternoon", "Brazil", "BR",
      [[-54.2, -28.4], [-51.1, -28.9], [-48.8, -27.6], [-49.1, -25.1], [-52.6, -24.6], [-54.4, -26.2]]),
    area("s7", "Severe", "Cyclone", "Cyclone alert for the east coast", "India", "IN",
      [[79.9, 12.8], [81.6, 13.6], [84.3, 16.1], [86.6, 19.6], [84.9, 20.1], [82.1, 17.9], [80.2, 15.3]]),
    area("s8", "Moderate", "Snow", "Heavy snow on the Sea of Japan side", "Japan", "JP",
      [[137.9, 36.1], [140.1, 37.2], [141.2, 38.6], [141.5, 40.4], [139.9, 40.6], [139.0, 38.7]]),
    area("s9", "Minor", "High temperature", "Hot afternoon expected", "Kenya", "KE",
      [[35.8, -2.6], [38.9, -2.9], [39.4, -0.2], [38.1, 1.4], [35.9, 0.9]]),
    area("s10", "Unknown", "Avalanche", "Avalanche danger in the high mountains", "Canada", "CA",
      [[-122.8, 49.6], [-119.6, 49.4], [-117.9, 51.6], [-120.1, 52.9], [-123.0, 52.1]]),
    area("s11", "Extreme", "Flash flood", "Flash flood emergency: move to higher ground now", "United States", "US",
      [[-112.6, 33.1], [-110.9, 33.0], [-110.6, 34.2], [-112.2, 34.6]], { urgency: "Immediate", certainty: "Observed" }),
    area("s12", "Moderate", "Thunderstorms", "Thunderstorms with hail", "Argentina", "AR",
      [[-62.8, -33.6], [-59.4, -33.9], [-58.6, -31.8], [-61.3, -30.9], [-63.1, -31.9]])
  ];
  var esText = "Aviso amarillo por nevadas en cotas altas. Acumulaciones de hasta 10 cm. (Texto de muestra.)";
  [["s20", "Moderate", "Snow"], ["s21", "Moderate", "Wind"], ["s22", "Minor", "Coastal events"],
   ["s23", "Minor", "Rain"], ["s24", "Severe", "Snow"]].forEach(function (a, i) {
    features.push(point(a[0], a[1], a[2], ["Aviso amarillo por nevadas", "Aviso por viento", "Aviso por fenómenos costeros",
      "Aviso por lluvias", "Aviso naranja por nevadas"][i], "Spain", "ES", -3.7, 40.4,
      { language: "es", area: "Pirineo oscense (muestra)", description: esText, instruction: "",
        authority: "Sample national weather service of Spain (sample data)" }));
  });
  [["s30", "Minor"], ["s31", "Minor"], ["s32", "Moderate"]].forEach(function (a) {
    features.push(point(a[0], a[1], "Wind", "Strong wind on the coast", "Norway", "NO", 9.0, 61.5));
  });
  return {
    type: "FeatureCollection",
    generated: new Date(Date.now() - 12 * 60000).toISOString(),
    features: features
  };
})();
