import { useEffect, useRef, useState } from "react";
import { MapContainer, Polyline, CircleMarker, useMap } from "react-leaflet";
import L from "leaflet";

// SUMO gives [x, y]; Leaflet needs [y, x]
const flip = ([x, y]) => [y, x];

const CSS = `
.car { transition: transform 0.2s linear; }
.car-body { position: relative; width: 10px; height: 20px; margin: 3px 2px;
  border-radius: 4px; box-shadow: 0 0 4px rgba(0,0,0,.6); transition: background 0.2s; }
.car-body::before { content: ""; position: absolute; top: 3px; left: 1px; right: 1px;
  height: 5px; border-radius: 2px; background: rgba(255,255,255,.7); }
`;

function carColor(v) {
  if (v.speed < 0.1) return "#ef4444";   // stopped
  if (v.co2 > 5000) return "#fb923c";    // high emission
  return "#38bdf8";                      // moving
}

// Draws cars imperatively so Leaflet can move them smoothly
function Cars({ frame }) {
  const map = useMap();
  const markers = useRef(new Map());

  useEffect(() => () => {
    markers.current.forEach((m) => m.remove());
    markers.current.clear();
  }, []);

  useEffect(() => {
    if (!frame) return;
    const alive = new Set();
    for (const v of frame.vehicles) {
      alive.add(v.id);
      const pos = flip([v.x, v.y]);
      let m = markers.current.get(v.id);
      if (!m) {
        m = L.marker(pos, {
          interactive: false,
          icon: L.divIcon({ className: "car", html: '<div class="car-body"></div>',
                            iconSize: [14, 26] }),
        }).addTo(map);
        markers.current.set(v.id, m);
      } else {
        m.setLatLng(pos);
      }
      const body = m.getElement()?.firstChild;
      if (body) {
        body.style.transform = `rotate(${v.angle}deg)`;
        body.style.background = carColor(v);
      }
    }
    for (const [id, m] of markers.current) {
      if (!alive.has(id)) {
        m.remove();
        markers.current.delete(id);
      }
    }
  }, [frame, map]);

  return null;
}

export default function App() {
  const [grid, setGrid] = useState(null);
  const [frame, setFrame] = useState(null);
  const [status, setStatus] = useState("connecting");

  useEffect(() => {
    fetch("/grid.json").then((r) => r.json()).then(setGrid);
  }, []);

  useEffect(() => {
    const ws = new WebSocket("ws://localhost:8000/ws");
    ws.onopen = () => setStatus("live");
    ws.onmessage = (e) => setFrame(JSON.parse(e.data)); // keep only the latest frame
    ws.onclose = () => setStatus("disconnected");
    return () => ws.close();
  }, []);

  if (!grid) return <p>Loading...</p>;

  return (
    <div style={{ height: "100vh", display: "flex", flexDirection: "column" }}>
      <style>{CSS}</style>
      <div style={{ padding: 10, fontFamily: "sans-serif" }}>
        <b>EcoTwin</b> | {status}
        {frame && ` | time ${frame.time}s | vehicles ${frame.vehicles.length}` +
          ` | total CO2 ${frame.total_co2_kg.toFixed(1)} kg`}
      </div>
      <MapContainer crs={L.CRS.Simple} minZoom={-3} zoomSnap={0.25} preferCanvas
                    bounds={L.latLngBounds(grid.roads.flat().map(flip))}
                    style={{ flex: 1, background: "#0b1220" }}>
        {grid.roads.map((road, i) => (
          <Polyline key={`b${i}`} positions={road.map(flip)}
                    pathOptions={{ color: "#1f2937", weight: 14 }} />
        ))}
        {grid.roads.map((road, i) => (
          <Polyline key={`r${i}`} positions={road.map(flip)}
                    pathOptions={{ color: "#374151", weight: 10 }} />
        ))}
        {frame?.lights.map((l) => (
          <CircleMarker key={l.id} center={flip(l.pos)} radius={7}
            pathOptions={{ color: l.state.includes("y") ? "#facc15" : "#22c55e",
                           fillOpacity: 1 }} />
        ))}
        <Cars frame={frame} />
      </MapContainer>
    </div>
  );
}