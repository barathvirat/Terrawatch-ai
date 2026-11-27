// Shared Leaflet map: draws the study-region box and optionally a GeoJSON layer.
async function initMap(elementId, layerUrl) {
  const cfg = await (await fetch("/api/config")).json();
  const [minLon, minLat, maxLon, maxLat] = cfg.region.bbox;
  const bounds = [[minLat, minLon], [maxLat, maxLon]];

  const map = L.map(elementId).fitBounds(bounds);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors"
  }).addTo(map);
  L.rectangle(bounds, {color: "#2f5a45", weight: 2, fillOpacity: 0.05})
    .addTo(map).bindPopup(cfg.region.name);

  if (!layerUrl) return;
  const data = await (await fetch(layerUrl)).json();
  const status = document.getElementById("status");
  if (!data.features || data.features.length === 0) {
    if (status) status.textContent = data.note || "No results yet.";
    return;
  }
  L.geoJSON(data, {
    style: {color: "#d9480f", weight: 2, fillOpacity: 0.35},
    onEachFeature: (f, layer) => {
      const p = f.properties || {};
      layer.bindPopup(
        "Potential change: " + (p.category || "unknown") +
        "<br>Confidence: " + (p.confidence ?? "n/a")
      );
    }
  }).addTo(map);
}
