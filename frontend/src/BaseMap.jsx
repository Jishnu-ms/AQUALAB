import { TileLayer } from "react-leaflet";

export default function BaseMap() {
  return (
    <TileLayer
      url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
      referrerPolicy="strict-origin-when-cross-origin"
      maxZoom={19}
    />
  );
}
