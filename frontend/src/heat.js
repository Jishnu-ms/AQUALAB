// Both the report canvas and the PDF use these exact bins, thresholds and labels.
// The grid describes a local water body. A cell is supported only by its own samples.
export const layers = [
  { title: "Sensor flags", unit: "Checks outside bands" },
  { title: "Floating debris", unit: "Objects per image" },
  ...["pH", "TDS", "Turbidity", "Water temperature"].map((title) => ({
    title,
    unit: "Checks outside band",
  })),
];
const palette = ["#087F81", "#67CBB0", "#F6CE71", "#EC884C", "#B23847"];
const ink = "#103447",
  muted = "#426273";
const finite = Number.isFinite;
const gps = ([lat, lon]) =>
  finite(lat) && finite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
const coordinate = (x, lat) =>
  Math.abs(x).toFixed(5) +
  "° " +
  (lat ? (x < 0 ? "S" : "N") : x < 0 ? "W" : "E");
const letter = (i) => String.fromCharCode(65 + i);
const fmt = (x) => parseFloat(x.toFixed(2)).toString();
export function heatData(r, layer = 0) {
  const debris = layer === 1;
  const valid = r.details.filter((d) => gps([d.lat, d.lon]));
  if (!valid.length) return null;
  const shape = (r.boundary || [])
    .map((p) => [p.latitude, p.longitude])
    .filter(gps);
  const all = shape.concat(valid.map((d) => [d.lat, d.lon]));
  const lat = all.map((a) => a[0]),
    lon = all.map((a) => a[1]);
  const midlat = (Math.max(...lat) + Math.min(...lat)) / 2,
    midlon = (Math.max(...lon) + Math.min(...lon)) / 2;
  const fy = 111195,
    fx = fy * Math.max(1e-6, Math.cos((midlat * Math.PI) / 180));
  const width = Math.max(1, (Math.max(...lon) - Math.min(...lon)) * fx);
  const height = Math.max(1, (Math.max(...lat) - Math.min(...lat)) * fy);
  // Repeated surveys at the same locations must not inflate the grid resolution.
  const locations = new Set(
    valid.map((d) => d.lat.toFixed(6) + "," + d.lon.toFixed(6)),
  ).size;
  const n = Math.max(
    1,
    Math.min(
      15,
      Math.round(
        Math.sqrt(
          (locations * Math.max(width, height)) / Math.min(width, height),
        ),
      ),
    ),
  );
  const step = Math.max(width, height) / n;
  const cols = Math.min(n, Math.ceil(width / step - 1e-8)),
    rows = Math.min(n, Math.ceil(height / step - 1e-8));
  const world = (y, x) => [
    ((x - midlon) * fx) / step + cols / 2,
    ((midlat - y) * fy) / step + rows / 2,
  ];
  const bins = new Map(),
    byId = new Map();
  for (const d of valid) {
    const [x, y] = world(d.lat, d.lon);
    const col = Math.max(0, Math.min(cols - 1, Math.floor(x))),
      row = Math.max(0, Math.min(rows - 1, Math.floor(y)));
    const name = letter(col) + (row + 1);
    if (!bins.has(name))
      bins.set(name, { col, row, name, points: [], sum: 0, den: 0 });
    const c = bins.get(name);
    c.points.push(d);
    byId.set(d.sample_id, name);
    if (debris) {
      if (finite(d.objects)) {
        c.den++;
        c.sum += d.objects;
      }
    } else {
      d.values.forEach((v, i) => {
        if (!finite(v) || (layer >= 2 && layer - 2 !== i)) return;
        const [low, high] = r.metrics[i].band;
        c.den++;
        if (v < low || v > high) c.sum++;
      });
    }
  }
  const limits = debris ? [0, 1, 2, 4, Infinity] : [0, 25, 50, 75, 100];
  const labels = debris
    ? ["0", "Over 0 to 1", "Over 1 to 2", "Over 2 to 4", "Over 4"]
    : [
        "0%",
        "Over 0 to 25%",
        "Over 25 to 50%",
        "Over 50 to 75%",
        "Over 75 to 100%",
      ];
  const cells = [...bins.values()];
  for (const c of cells) {
    c.value = c.den ? ((debris ? 1 : 100) * c.sum) / c.den : null;
    c.band = c.value == null ? -1 : limits.findIndex((t) => c.value <= t);
    c.label =
      c.value == null
        ? "—"
        : (c.value > 0 && c.value < 0.01 ? "<0.01" : fmt(c.value)) +
          (debris ? "" : "%");
  }
  cells.sort(
    (a, b) =>
      (b.value ?? -1) - (a.value ?? -1) || a.row - b.row || a.col - b.col,
  );
  const ranked = cells.filter((c) => c.den);
  return {
    layer,
    cols,
    rows,
    midlat,
    midlon,
    step,
    frame: shape.map(([y, x]) => world(y, x)),
    cells,
    ranked,
    byId,
    labels,
    skipped: r.details.length - valid.length,
    total: valid.length,
    unit: layers[layer].unit,
    description: debris
      ? "Each cell shows the mean number of detections per analyzed image. Zero detections count. Images without an analysis are excluded."
      : "Each cell shows the percentage of valid " +
        (layer === 0 ? "sensor" : layers[layer].title) +
        " checks outside the project bands. Each check counts once.",
  };
}

export function drawHeat(canvas, m, selected = null) {
  const scale = 2;
  canvas.width = 800 * scale;
  canvas.height = 490 * scale;
  const g = canvas.getContext("2d");
  g.scale(scale, scale);
  function box(x, y, w, h, fill, r = 0) {
    g.fillStyle = fill;
    g.beginPath();
    g.roundRect(x, y, w, h, r);
    g.fill();
  }
  function line(x, y, x2, y2, color, width = 1) {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x2, y2);
    g.stroke();
  }
  function txt(
    t,
    x,
    y,
    size = 14,
    color = ink,
    bold = false,
    align = "left",
    max = 500,
  ) {
    g.fillStyle = color;
    g.font = (bold ? "bold " : "") + size + "px Arial,sans-serif";
    g.textAlign = align;
    g.fillText(t, x, y, max);
  }
  box(0, 0, 800, 490, "#F2F7F8", 13);
  box(546, 11, 243, 468, "#FFFFFF", 10);
  const size = Math.min(452 / m.cols, 350 / m.rows),
    w = size * m.cols,
    h = size * m.rows,
    x0 = 271 - w / 2,
    y0 = 239 - h / 2;
  const boundary = m.frame.length >= 3;
  const poly = new Path2D();
  m.frame.forEach(([x, y], i) =>
    poly[i ? "lineTo" : "moveTo"](x0 + size * x, y0 + size * y),
  );
  poly.closePath();
  txt("SURVEY GRID", 22, 27, 13, muted, true);
  txt("N", 507, 23, 14, ink, true, "center");
  g.beginPath();
  g.moveTo(507, 28);
  g.lineTo(499, 48);
  g.lineTo(507, 44);
  g.lineTo(515, 48);
  g.closePath();
  g.fill();
  for (let j = 0; j <= m.cols; j++) {
    const x = x0 + size * j;
    line(x, y0, x, y0 + h, "#D0E0E5");
    if (j < m.cols)
      txt(letter(j), x + size / 2, y0 - 10, 14, muted, true, "center");
  }
  for (let j = 0; j <= m.rows; j++) {
    const y = y0 + size * j;
    line(x0, y, x0 + w, y, "#D0E0E5");
    if (j < m.rows)
      txt(j + 1, x0 - 12, y + size / 2 + 5, 14, muted, true, "right");
  }
  if (boundary) {
    g.fillStyle = "#DBE7EA";
    g.fill(poly);
  } else box(x0, y0, w, h, "#DBE7EA");
  for (const c of m.cells) {
    if (c.band === -1) continue;
    const x = x0 + c.col * size,
      y = y0 + c.row * size;
    g.save();
    if (boundary) g.clip(poly);
    box(x + 1, y + 1, size - 2, size - 2, palette[c.band], 2);
    g.restore();
  }
  if (boundary) {
    g.strokeStyle = ink;
    g.lineJoin = "round";
    g.lineWidth = 2.4;
    g.stroke(poly);
  }
  for (const c of m.cells) {
    const cx = x0 + (c.col + 0.5) * size,
      cy = y0 + (c.row + 0.5) * size;
    const outside = boundary && !g.isPointInPath(poly, cx * scale, cy * scale);
    const dark = c.band === 0 || c.band === 4;
    const fs = Math.min(31, Math.max(10, size / (c.label.length * 0.65 + 1.2)));
    if (outside) {
      // Bins at a shoreline may have their centre outside the clipped polygon.
      box(
        cx - size * 0.46,
        cy - fs * 0.77,
        size * 0.92,
        fs * 1.54,
        palette[c.band] || "#DBE7EA",
        3,
      );
    }
    if (size >= 78 && !outside)
      txt(c.name, cx, cy - 12, 15, dark ? "#E4F5F8" : ink, true, "center");
    if (size >= 33 || c.label.length <= 3)
      txt(
        c.label,
        cx,
        cy + (size >= 78 && !outside ? fs * 0.73 : fs * 0.35),
        fs,
        dark ? "white" : ink,
        true,
        "center",
        size - 4,
      );
    if (selected === c.name) {
      g.strokeStyle = "white";
      g.lineWidth = 5;
      g.strokeRect(cx - size / 2 + 3, cy - size / 2 + 3, size - 6, size - 6);
      g.strokeStyle = ink;
      g.lineWidth = 2.5;
      g.strokeRect(cx - size / 2 + 3, cy - size / 2 + 3, size - 6, size - 6);
    }
  }
  const range = (90 * m.step) / size,
    exponent = 10 ** Math.floor(Math.log10(range)),
    metres = ([5, 2, 1].find((x) => x * exponent <= range) || 1) * exponent;
  const bar = (metres * size) / m.step;
  line(23, 449, 23 + bar, 449, ink, 3);
  line(23, 443, 23, 454, ink, 2);
  line(23 + bar, 443, 23 + bar, 454, ink, 2);
  txt(Number(metres.toPrecision(3)) + " m", 30 + bar, 454, 14, ink, true);
  txt(
    "Cell width  " + Number(m.step.toPrecision(3)) + " m",
    518,
    454,
    14,
    muted,
    true,
    "right",
  );
  txt(
    "Centre   " +
      coordinate(m.midlat, true) +
      "   /   " +
      coordinate(m.midlon, false),
    23,
    476,
    14,
    muted,
  );
  txt("COLOUR SCALE", 565, 39, 13, "#00766D", true);
  txt(m.unit, 565, 67, 17, ink, true, "left", 212);
  m.labels.concat(["No valid data"]).forEach((s, i) => {
    box(565, 87 + i * 39, 30, 23, palette[i] || "#DBE7EA", 5);
    txt(s, 608, 104 + i * 39, 16, ink, true);
  });
  if (boundary) {
    line(565, 332, 595, 332, ink, 2.4);
    txt("Survey boundary", 608, 337, 15, muted);
  }
  line(565, 360, 770, 360, "#D9E4E9");
  txt("HIGHEST CELL", 565, 389, 13, "#00766D", true);
  const high = m.ranked[0];
  const tied = m.ranked.filter((c) => c.value === high?.value).length;
  txt(
    high ? high.name + "   /   " + high.label : "No data",
    565,
    426,
    25,
    ink,
    true,
    "left",
    206,
  );
  txt(
    tied > 1
      ? tied + " cells tied"
      : high
        ? high.points.length +
          (high.points.length === 1 ? " sample" : " samples") +
          " in this cell"
        : "No measurements",
    565,
    454,
    14,
    muted,
  );
  return { size, x0, y0 };
}
export function heatImage(model) {
  const canvas = document.createElement("canvas");
  drawHeat(canvas, model);
  return canvas.toDataURL("image/png");
}
