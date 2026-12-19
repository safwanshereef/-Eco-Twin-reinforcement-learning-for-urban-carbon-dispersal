import { useEffect, useState } from "react";
import { MapContainer, Polyline, CircleMarker } from "react-leaflet";
import L from "leaflet";

// SUMO gives [x, y]; Leaflet needs [y, x]
const flip = ([x, y]) => [y, x];

export default function App() {
  const [grid, setGrid] = useState(null);

  useEffect(() => {
    fetch("/grid.json").then((r) => r.json()).then(setGrid);
  }, []);

  if (!grid) return <p>Loading... (run the notebook first)</p>;

  return (
    <MapContainer crs={L.CRS.Simple} minZoom={-2}
                  bounds={L.latLngBounds(grid.roads.flat().map(flip))}
                  style={{ height: "100vh", background: "#111827" }}>
      {grid.roads.map((road, i) => (
        <Polyline key={i} positions={road.map(flip)}
                  pathOptions={{ color: "#9ca3af", weight: 6 }} />
      ))}
      {grid.lights.map((light) => (
        <CircleMarker key={light.id} center={flip(light.pos)} radius={8}
                      pathOptions={{ color: "#22c55e", fillOpacity: 1 }} />
      ))}
    </MapContainer>
  );
}