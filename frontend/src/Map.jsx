import {
  MapContainer,
  TileLayer,
  Polygon,
  Polyline,
  CircleMarker,
  Popup,
} from "react-leaflet";
import { useState } from "react";
const xy = (p) => [p.latitude, p.longitude];
export default function MapView({ survey, rows, boat, open }) {
  const [show, set] = useState(true);
  const [layer, layerSet] = useState("readings");
  const route = survey.route || {},
    points = survey.boundary.map(xy);
  return (
    <section>
      <div className="row">
        <h2>Survey map</h2>
        <select
          aria-label="Map layer"
          value={layer}
          onChange={(e) => layerSet(e.target.value)}
        >
          <option value="readings">Measurements</option>
          <option value="waste">Debris intensity</option>
        </select>
        <label>
          <input type="checkbox" checked={show} onChange={() => set(!show)} />{" "}
          Planned points
        </label>
      </div>
      <MapContainer
        bounds={points}
        zoomAnimation={false}
        preferCanvas
        boundsOptions={{ padding: [25, 25], maxZoom: 19 }}
      >
        <TileLayer
          attribution='© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Polygon
          positions={points}
          pathOptions={{ color: "#008b80", fillOpacity: 0.09 }}
        />
        {route.segments?.map((l, i) => (
          <Polyline
            key={i}
            positions={l.map(xy)}
            pathOptions={{ color: "#2265d0", weight: 2 }}
          />
        ))}
        {route.connectors?.map((l, i) => (
          <Polyline
            key={"c" + i}
            positions={l.map(xy)}
            pathOptions={{ color: "#163557", dashArray: "5 4" }}
          />
        ))}
        {show &&
          route.sampling_points?.map((p) => (
            <CircleMarker
              key={p.sample_point_id}
              center={xy(p)}
              radius={4}
              pathOptions={{ color: "#8542d7", fillOpacity: 1, weight: 1 }}
            >
              <Popup>Planned · {p.sample_point_id}</Popup>
            </CircleMarker>
          ))}
        {rows.map((p) => (
          <CircleMarker
            key={p.sample_id}
            center={xy(p)}
            radius={
              layer === "waste"
                ? 5 +
                  Math.min(20, (p.detection_results?.detection_count || 0) * 3)
                : 6
            }
            pathOptions={{
              color: "#fff",
              weight: 1,
              fillColor:
                layer === "waste"
                  ? p.detection_results?.detection_count
                    ? "#ef4444"
                    : p.detection_results
                      ? "#0b957a"
                      : "#83929b"
                  : "#ed7908",
              fillOpacity: 1,
            }}
          >
            <Popup>
              {p.source} · {p.sample_id}
              <br />
              pH {p.ph} · {p.tds} ppm · {p.turbidity} NTU · {p.temperature} °C
              <br />
              Debris detections ·{" "}
              {p.detection_results?.detection_count ?? "Unknown"}
              {p.image_uploaded && (
                <button type="button" onClick={() => open(p.sample_id)}>
                  View photo
                </button>
              )}
            </Popup>
          </CircleMarker>
        ))}
        {boat && (
          <CircleMarker
            center={xy(boat)}
            radius={10}
            pathOptions={{
              color: "white",
              fillColor: "#10253d",
              fillOpacity: 1,
            }}
          >
            <Popup>Boat · {boat.heading}°</Popup>
          </CircleMarker>
        )}
      </MapContainer>
      <p>
        🟢 Boundary　🔵 Transects　┄ Connectors　🟣 Planned　
        {layer === "waste"
          ? "Red = hits · teal = zero · grey = missing"
          : "🟠 Recorded"}
        　⚫ Boat
      </p>
    </section>
  );
}
