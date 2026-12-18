import {
  MapContainer,
  TileLayer,
  Polygon,
  CircleMarker,
  Popup,
  useMapEvents,
} from "react-leaflet";

function BoundaryClickHandler({ onAdd }) {
  useMapEvents({
    click(event) {
      onAdd({ latitude: event.latlng.lat, longitude: event.latlng.lng });
    },
  });
  return null;
}

export default function SurveyBoundaryPicker({ points, onChange }) {
  const positions = points.map((point) => [point.latitude, point.longitude]);
  const addPoint = (point) => onChange((current) => [...current, point]);

  return (
    <div className="boundary-map-wrap">
      <MapContainer
        zoomAnimation={false}
        center={[8.5241, 76.9366]}
        zoom={16}
        scrollWheelZoom
        className="boundary-map"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <BoundaryClickHandler onAdd={addPoint} />
        {positions.length >= 3 && (
          <Polygon
            positions={positions}
            pathOptions={{
              color: "#18c6b2",
              weight: 2,
              fillColor: "#18b8a7",
              fillOpacity: 0.2,
            }}
          />
        )}
        {positions.map((position, index) => (
          <CircleMarker
            key={index}
            center={position}
            radius={7}
            pathOptions={{
              color: "#eafffc",
              weight: 2,
              fillColor: "#0d9f91",
              fillOpacity: 1,
            }}
          >
            <Popup>Boundary point {index + 1}</Popup>
          </CircleMarker>
        ))}
      </MapContainer>
      <div className="boundary-map-tip">
        <span className="map-tip-dot" /> Click to add points · Drag the map to
        move around · Scroll to zoom
      </div>
    </div>
  );
}
