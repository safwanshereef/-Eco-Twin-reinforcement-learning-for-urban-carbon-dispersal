import { useEffect, useRef, useState } from 'react';
import { MapContainer, Polyline, CircleMarker, useMap } from 'react-leaflet';
import L from 'leaflet';

// SUMO gives [x, y]; Leaflet needs [y, x]
const flip = ([x, y]) => [y, x];

const CELL = 30;      // metres per heat cell
const DECAY = 0.985;  // smog slowly clears
const SPREAD = 0.12;  // share of a cell that drifts to its 4 neighbours each frame
const VMAX = 60;      // concentration drawn as full red (tune this)

const CSS = `
.car-body { position: relative; width: 10px; height: 20px; margin: 3px 2px;
  border-radius: 4px; box-shadow: 0 0 4px rgba(0,0,0,.6); }
.car-body::before { content: ''; position: absolute; top: 3px; left: 1px; right: 1px;
  height: 5px; border-radius: 2px; background: rgba(255,255,255,.7); }
`;

function carColor(v) {
  if (v.speed < 0.1) return '#ef4444';   // stopped
  if (v.co2 > 5000) return '#fb923c';    // high emission
  return '#38bdf8';                      // moving
}

// CO2 heatmap: emissions pile up where traffic stops, spread out and fade away
function Heat({ frame, visible }) {
  const map = useMap();
  const field = useRef(new Map());
  const show = useRef(visible);
  show.current = visible;

  useEffect(() => {
    const pane = map.createPane('heat');
    pane.style.zIndex = 450;
    pane.style.pointerEvents = 'none';
    const cv = document.createElement('canvas');
    cv.style.position = 'absolute';
    pane.appendChild(cv);
    let raf;
    const draw = () => {
      const size = map.getSize();
      if (cv.width !== size.x || cv.height !== size.y) {
        cv.width = size.x;
        cv.height = size.y;
      }
      L.DomUtil.setPosition(cv, map.containerPointToLayerPoint([0, 0]));
      const ctx = cv.getContext('2d');
      ctx.clearRect(0, 0, cv.width, cv.height);
      if (show.current) {
        const p0 = map.latLngToContainerPoint(flip([0, 0]));
        const p1 = map.latLngToContainerPoint(flip([CELL, 0]));
        const r = Math.abs(p1.x - p0.x) * 1.6;
        field.current.forEach((v, key) => {
          const t = Math.min(1, v / VMAX);
          if (t < 0.1) return;
          const [i, j] = key.split(',').map(Number);
          const pt = map.latLngToContainerPoint(flip([(i + 0.5) * CELL, (j + 0.5) * CELL]));
          const hue = 100 * (1 - t);
          const alpha = 0.6 * Math.sqrt(t);
          const g = ctx.createRadialGradient(pt.x, pt.y, 0, pt.x, pt.y, r);
          g.addColorStop(0, `hsla(${hue},95%,50%,${alpha})`);
          g.addColorStop(1, `hsla(${hue},95%,50%,0)`);
          ctx.fillStyle = g;
          ctx.fillRect(pt.x - r, pt.y - r, 2 * r, 2 * r);
        });
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(raf);
      cv.remove();
    };
  }, [map]);

  useEffect(() => {
    if (!frame) return;
    const next = new Map();
    const add = (k, v) => next.set(k, (next.get(k) || 0) + v);
    field.current.forEach((v, key) => {
      const [i, j] = key.split(',').map(Number);
      const share = ((v * SPREAD) / 4) * DECAY;
      add(key, v * (1 - SPREAD) * DECAY);
      add(`${i + 1},${j}`, share);
      add(`${i - 1},${j}`, share);
      add(`${i},${j + 1}`, share);
      add(`${i},${j - 1}`, share);
    });
    for (const v of frame.vehicles) {
      add(`${Math.floor(v.x / CELL)},${Math.floor(v.y / CELL)}`, (v.co2 / 1000) * 0.2);
    }
    for (const [k, v] of next) {
      if (v < 0.5) next.delete(k);
    }
    field.current = next;
  }, [frame]);

  return null;
}

// Each car glides between its last two server positions on every animation frame
function Cars({ frame }) {
  const map = useMap();
  const cars = useRef(new Map());
  const interval = useRef(250);   // measured time between server frames (ms)
  const lastTime = useRef(0);

  useEffect(() => {
    let raf;
    const loop = (now) => {
      cars.current.forEach((c) => {
        const k = Math.min(1, (now - c.t0) / interval.current);
        const x = c.from.x + (c.to.x - c.from.x) * k;
        const y = c.from.y + (c.to.y - c.from.y) * k;
        const da = ((c.to.a - c.from.a + 540) % 360) - 180;   // shortest turn
        const a = c.from.a + da * k;
        c.cur = { x, y, a };
        c.marker.setLatLng(flip([x, y]));
        if (c.body) c.body.style.transform = `rotate(${a}deg)`;
      });
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      cars.current.forEach((c) => c.marker.remove());
      cars.current.clear();
    };
  }, []);

  useEffect(() => {
    if (!frame) return;
    const now = performance.now();
    if (lastTime.current) {
      interval.current = 0.8 * interval.current + 0.2 * (now - lastTime.current);
    }
    lastTime.current = now;

    const alive = new Set();
    for (const v of frame.vehicles) {
      alive.add(v.id);
      const to = { x: v.x, y: v.y, a: v.angle };
      let c = cars.current.get(v.id);
      if (!c) {
        const marker = L.marker(flip([v.x, v.y]), {
          interactive: false,
          icon: L.divIcon({ className: 'car', html: '<div class="car-body"></div>',
                            iconSize: [14, 26] }),
        }).addTo(map);
        c = { marker, body: marker.getElement()?.firstChild, from: to, to, cur: to, t0: now };
        cars.current.set(v.id, c);
      } else {
        c.from = { ...c.cur, a: ((c.cur.a % 360) + 360) % 360 };
        c.to = to;
        c.t0 = now;
      }
      if (c.body) c.body.style.background = carColor(v);
    }
    for (const [id, c] of cars.current) {
      if (!alive.has(id)) {
        c.marker.remove();
        cars.current.delete(id);
      }
    }
  }, [frame, map]);

  return null;
}

export default function App() {
  const [grid, setGrid] = useState(null);
  const [frame, setFrame] = useState(null);
  const [status, setStatus] = useState('connecting');
  const [heat, setHeat] = useState(true);

  useEffect(() => {
    fetch('/grid.json').then((r) => r.json()).then(setGrid);
  }, []);

  useEffect(() => {
    const ws = new WebSocket('ws://localhost:8000/ws');
    ws.onopen = () => setStatus('live');
    ws.onmessage = (e) => setFrame(JSON.parse(e.data)); // keep only the latest frame
    ws.onclose = () => setStatus('disconnected');
    return () => ws.close();
  }, []);

  if (!grid) return <p>Loading...</p>;

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
      <style>{CSS}</style>
      <div style={{ padding: 10, fontFamily: 'sans-serif' }}>
        <b>EcoTwin</b> | {status}
        {frame && ` | time ${frame.time}s | vehicles ${frame.vehicles.length}` +
          ` | total CO2 ${frame.total_co2_kg.toFixed(1)} kg`}
        {' | '}
        <label>
          <input type="checkbox" checked={heat} onChange={(e) => setHeat(e.target.checked)} />
          {' '}CO2 heatmap
        </label>
        {' '}
        <span style={{ display: 'inline-block', width: 120, height: 10, verticalAlign: 'middle',
          background: 'linear-gradient(90deg, #22c55e, #facc15, #ef4444)' }} />
        {' '}low to high
      </div>
      <MapContainer crs={L.CRS.Simple} minZoom={-3} zoomSnap={0.25} preferCanvas
                    zoomAnimation={false}
                    bounds={L.latLngBounds(grid.roads.flat().map(flip))}
                    style={{ flex: 1, background: '#0b1220' }}>
        {grid.roads.map((road, i) => (
          <Polyline key={`b${i}`} positions={road.map(flip)}
                    pathOptions={{ color: '#1f2937', weight: 14 }} />
        ))}
        {grid.roads.map((road, i) => (
          <Polyline key={`r${i}`} positions={road.map(flip)}
                    pathOptions={{ color: '#374151', weight: 10 }} />
        ))}
        <Heat frame={frame} visible={heat} />
        {frame?.lights.map((l) => (
          <CircleMarker key={l.id} center={flip(l.pos)} radius={7}
            pathOptions={{ color: l.state.includes('y') ? '#facc15' : '#22c55e',
                           fillOpacity: 1 }} />
        ))}
        <Cars frame={frame} />
      </MapContainer>
    </div>
  );
}