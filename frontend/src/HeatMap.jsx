import { useState, useMemo, useEffect, useRef } from "react";
import { layers, drawHeat, heatData } from "./heat";

export default function HeatMap({ r, open }) {
  const [layer, setLayer] = useState(0),
    [pick, setPick] = useState("");
  const m = useMemo(() => heatData(r, layer), [r, layer]);
  const cell = m?.cells.find((c) => c.name === pick) || m?.cells[0];
  const ref = useRef(null),
    dims = useRef(null);
  useEffect(() => {
    if (m) dims.current = drawHeat(ref.current, m, cell.name);
  }, [m, cell]);
  if (!m) return <p>Heat map unavailable. No valid sample GPS coordinates.</p>;
  function click(e) {
    const rect = ref.current.getBoundingClientRect(),
      { size, x0, y0 } = dims.current;
    const col = Math.floor(
      (((e.clientX - rect.left) * 800) / rect.width - x0) / size,
    );
    const row = Math.floor(
      (((e.clientY - rect.top) * 490) / rect.height - y0) / size,
    );
    const c = m.cells.find((c) => c.col === col && c.row === row);
    if (c) setPick(c.name);
  }
  return (
    <article className="heat-report">
      <div className="row">
        <h3>Survey heat map</h3>
        <select
          aria-label="Map measurement"
          value={layer}
          onChange={(e) => {
            setLayer(+e.target.value);
            setPick("");
          }}
        >
          {layers.map((v, i) => (
            <option key={i} value={i}>
              {v.title}
            </option>
          ))}
        </select>
      </div>
      <p>
        {m.description} The map groups {m.total} GPS readings across all runs.
        Unsampled areas are left blank.{" "}
        {m.skipped > 0 && m.skipped + " samples lack valid GPS."}
      </p>
      <canvas
        ref={ref}
        onClick={click}
        aria-label={
          layers[layer].title +
          " heat map. Choose a cell using the list below to inspect it."
        }
      />
      <div className="row">
        <b>Inspect a cell</b>
        <select
          value={cell.name}
          aria-label="Inspect a cell"
          onChange={(e) => setPick(e.target.value)}
        >
          {m.cells.map((c) => (
            <option key={c.name} value={c.name}>
              {c.name} · {c.label} · {c.points.length}{" "}
              {c.points.length === 1 ? "sample" : "samples"}
            </option>
          ))}
        </select>
        <span>
          {cell.sum}{" "}
          {layer === 1
            ? cell.sum === 1
              ? "object in"
              : "objects in"
            : "outside of"}{" "}
          {cell.den}{" "}
          {layer === 1
            ? cell.den === 1
              ? "image"
              : "images"
            : cell.den === 1
              ? "check"
              : "checks"}
        </span>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Point",
                "Lat, lon",
                "pH",
                "TDS · ppm",
                "NTU",
                "°C",
                "Objects",
                "Image",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {cell.points.map((d) => (
              <tr key={d.number}>
                <td>
                  {d.point} · #{d.number}
                </td>
                <td>
                  {d.lat.toFixed(6)}, {d.lon.toFixed(6)}
                </td>
                {d.values.map((v, i) => (
                  <td key={i}>{v ?? "—"}</td>
                ))}
                <td>{d.objects ?? "—"}</td>
                <td>
                  {d.image_uploaded ? (
                    <button onClick={() => open(d.sample_id)}>
                      View photo
                    </button>
                  ) : (
                    "No archive"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Select a coloured cell or use the list. The screening rate does not
        measure toxicity. Detections can include repeat sightings.
      </p>
    </article>
  );
}
