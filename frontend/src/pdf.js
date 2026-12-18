import { heatData, heatImage } from "./heat.js";
import { plate } from "./photos.js";
const navy = "#103447",
  ink = "#1C4050",
  teal = "#00766D",
  green = "#93E9D5",
  muted = "#506E7C",
  ice = "#F0F5F7",
  mint = "#E6F6F0",
  gold = "#984917",
  sand = "#FFF1DD",
  white = "#FFFFFF";
const val = (x) => (x == null ? "—" : String(x));
const pc = (x) => (x == null ? "—" : (100 * x).toFixed(1) + "%");
const pretty = (x) => (x ? x[0].toUpperCase() + x.slice(1) : "—");
const tally = (obj) =>
  Object.entries(obj || {})
    .map(([k, v]) => pretty(k) + " " + v)
    .join("     /     ") || "None";
const stamp = (x) => {
  if (!x) return "—";
  const d = new Date(x);
  return Number.isNaN(+d)
    ? "—"
    : d.toISOString().slice(0, 16).replace("T", " ");
};
const text = (s, size = 9, color = ink, opts = {}) => ({
  text: val(s),
  fontSize: size,
  color,
  ...opts,
});
const caption = (s, color = teal, opts = {}) =>
  text(s, 8, color, { bold: true, characterSpacing: 0.9, ...opts });
const heading = (s, top = 15) =>
  text(s, 13, navy, { bold: true, margin: [0, top, 0, 7], headlineLevel: 1 });
const layout = (x, y) => ({
  hLineWidth: () => 0,
  vLineWidth: () => 0,
  paddingTop: () => y,
  paddingBottom: () => y,
  paddingLeft: () => x,
  paddingRight: () => x,
});
const block = (stack, fill = ice, x = 13, y = 11) => ({
  table: { widths: ["*"], body: [[{ stack, fillColor: fill }]] },
  layout: layout(x, y),
});
const note = (label, body, fill = mint) =>
  block(
    [
      caption(label, fill === sand ? gold : teal),
      text(body, 9, ink, { margin: [0, 4, 0, 0] }),
    ],
    fill,
  );
const table = (headers, rows, widths, right = [], size = 8.7, pad = 6) => ({
  table: {
    headerRows: 1,
    keepWithHeaderRows: 1,
    dontBreakRows: true,
    widths,
    body: [headers, ...rows].map((row, i) =>
      row.map((v, j) => {
        const opts = {
          fillColor: i % 2 === 1 ? ice : white,
          alignment: right.includes(j) ? "right" : "left",
        };
        if (i === 0)
          return text(v, 8, white, { ...opts, bold: true, fillColor: navy });
        return typeof v === "object" && v !== null
          ? { ...opts, ...v }
          : text(v, size, ink, opts);
      }),
    ),
  },
  layout: layout(5, pad),
});
const stats = (items) => ({
  table: {
    widths: items.map(() => "*"),
    body: [
      items.map(([title, value, hint, flag]) => ({
        fillColor: flag ? sand : ice,
        stack: [
          caption(title, flag ? gold : muted),
          text(value, 20, flag ? gold : navy, {
            bold: true,
            margin: [0, 3, 0, 1],
          }),
          text(hint, 8, muted),
        ],
      })),
    ],
  },
  layout: layout(10, 10),
});
function page(number, title, sub) {
  return {
    pageBreak: "before",
    stack: [
      caption(number + "     /     " + sub),
      text(title, 22, navy, { bold: true, margin: [0, 4, 0, 11] }),
    ],
  };
}
const geo = (a, b) =>
  [a, b].map((v) => (Number.isFinite(v) ? v.toFixed(6) : "—")).join(", ");
const count = (n, s) =>
  n + " " + s + (n === 1 ? "" : s === "class" ? "es" : "s");
const sourceName = (d) =>
  d.provider === "local"
    ? "Local"
    : d.provider === "cloud"
      ? "Cloud"
      : "Earlier";
function summaries(d) {
  if (d.objects == null) return "No analysis";
  if (!d.objects) return "No objects above threshold";
  const map = new Map();
  for (const o of d.detections || []) {
    if (!map.has(o.label)) map.set(o.label, { n: 0, conf: [] });
    const it = map.get(o.label);
    it.n++;
    if (Number.isFinite(o.confidence)) it.conf.push(o.confidence);
  }
  return (
    [...map.entries()]
      .map(
        ([name, v]) =>
          pretty(name) +
          " × " +
          v.n +
          (v.conf.length ? " (" + pc(Math.max(...v.conf)) + ")" : ""),
      )
      .join("   /   ") || count(d.objects, "object")
  );
}
function topSheet(r) {
  const outside = r.metrics.reduce((s, o) => s + o.outside, 0);
  const most = r.materials?.[0];
  return [
    block(
      [
        caption("01     /     WATER QUALITY SURVEY", green),
        text(r.name, 23, white, { bold: true, margin: [0, 7, 0, 7] }),
        text("Survey ID   " + r.survey_id, 9, "#CDE5EB"),
        text(stamp(r.first) + "  to  " + stamp(r.last) + " UTC", 9, "#CDE5EB", {
          margin: [0, 4, 0, 0],
        }),
      ],
      navy,
      18,
      16,
    ),
    {
      margin: [0, 10, 0, 0],
      ...stats([
        [
          "OUTSIDE BANDS",
          r.combined + "%",
          outside + " of " + r.valid + " checks",
          outside > 0,
        ],
        ["SAMPLES", r.samples, r.flagged_samples + " flagged"],
        ["IMAGES", r.images, r.positive_frames + " with objects"],
        ["DETECTIONS", r.detections, count(r.materials.length, "class")],
      ]),
    },
    heading("Sensor diagnostics"),
    table(
      [
        "Metric",
        "Unit",
        "Test band",
        "Mean",
        "Median",
        "Min",
        "Max",
        "Outside",
        "Rate",
      ],
      r.metrics.map((m) => [
        text(
          {
            ph: "pH",
            temperature: "Water temp.",
            turbidity: "Turbidity",
            tds: "TDS",
          }[m.metric],
          8.8,
          navy,
          { bold: true },
        ),
        m.unit === "C" ? "°C" : m.unit,
        m.band.join("–"),
        m.average,
        m.median,
        m.minimum,
        m.maximum,
        m.outside + "/" + m.valid,
        text(
          m.score == null ? "—" : m.score + "%",
          8.6,
          m.outside ? gold : teal,
          { bold: true },
        ),
      ]),
      ["*", 26, 50, 46, 43, 42, 41, 45, 38],
      [3, 4, 5, 6, 7, 8],
    ),
    text(
      "TDS = total dissolved solids. Each valid measurement counts once. Missing values excluded: " +
        r.missing +
        ".",
      8.5,
      muted,
      { margin: [0, 6, 0, 0] },
    ),
    heading("Field assessment"),
    text(r.assessment, 10),
    text(
      most
        ? "Most frequent visual class: " +
            most.label +
            " (" +
            count(most.count, "detection") +
            " across " +
            count(most.frames, "frame") +
            "). See the next page for model results."
        : "No visual class was recorded. Review the image sources on the next page.",
      9.4,
      ink,
      { margin: [0, 6, 0, 0] },
    ),
    heading("Survey coverage"),
    block([
      text("Sample sources     " + tally(r.sources), 9, navy, { bold: true }),
      text("Frame sources      " + tally(r.frame_sources), 9, ink, {
        margin: [0, 5, 0, 5],
      }),
      text(
        r.matched_ids +
          " of " +
          r.planned +
          " planned point IDs appear in this survey’s history. All runs are included. IDs can repeat after replanning.",
        9,
        muted,
      ),
    ]),
    {
      margin: [0, 14, 0, 0],
      ...note(
        "INTERPRETATION LIMITS",
        "The percentage measures how often sensor readings fell outside the example bands. It cannot establish pollution concentration or certify water safety. Objects can appear in several frames. Simulated readings and test images provide no evidence of conditions at the site.",
        sand,
      ),
    },
  ];
}
function visionSheet(r) {
  const compared = r.details.filter((d) => d.alternate_count != null);
  return [
    page("02", "Floating waste detections", "VISION ANALYSIS"),
    stats([
      ["FRAMES REVIEWED", r.images, r.positive_frames + " with detections"],
      ["OBJECTS REPORTED", r.detections, "One result per sample"],
      ["COMPARISONS", compared.length, "Alternates excluded"],
    ]),
    heading("Selected detectors"),
    Object.keys(r.models).length
      ? table(
          ["Model or workflow", "Frames", "Objects"],
          Object.entries(r.models).map(([k, m]) => [k, m.frames, m.objects]),
          ["*", 60, 60],
          [1, 2],
        )
      : text("No paired image analysis was recorded."),
    heading("Class breakdown"),
    r.materials.length
      ? table(
          [
            "Detected class",
            "Material group",
            "Frames",
            "Objects",
            "Mean confidence",
          ],
          r.materials.map((m) => [
            text(pretty(m.label), 9, navy, { bold: true }),
            m.group === "review" ? "Verify material" : pretty(m.group),
            m.frames,
            m.count,
            text(pc(m.confidence), 9, teal, { bold: true }),
          ]),
          ["*", 115, 46, 47, 83],
          [2, 3, 4],
        )
      : text(
          "No detections recorded. A zero count does not establish that a site is clean.",
        ),
    text(
      "Confidence is a model score. Grouping is provisional. Check paper for coatings and verify cartons and bottles before sorting. Counts use the result chosen in Vision.",
      8.7,
      muted,
      { margin: [0, 7, 0, 0] },
    ),
    heading("Results by sample"),
    text(
      "Counts and peak confidence by class. The Other column lists the alternate detector’s count.",
      9,
      muted,
      { margin: [0, 0, 0, 7] },
    ),
    table(
      ["No.", "Point", "Selected", "Detected objects", "Other"],
      r.details.map((d) => [
        d.number,
        d.point,
        d.objects == null ? "—" : sourceName(d),
        summaries(d),
        d.alternate_count == null
          ? "—"
          : (d.provider === "cloud" ? "Local " : "Cloud ") + d.alternate_count,
      ]),
      [20, 49, 47, "*", 47],
      [0, 4],
      8.6,
      r.details.length > 13 ? 2.5 : 5,
    ),
  ];
}
function flagged(value, metric) {
  return (
    Number.isFinite(value) && (value < metric.band[0] || value > metric.band[1])
  );
}
function responseSheet(r) {
  const samples = new Map(r.details.map((d) => [d.sample_id, d]));
  return [
    page("03", "Field priorities and cleanup plan", "FOLLOW-UP"),
    note("ESTIMATED COLLECTION TIME", r.workload),
    heading("Recommended actions"),
    ...r.actions.map((s, i) => ({
      columns: [
        {
          ...text(String(i + 1).padStart(2, "0"), 10, teal, { bold: true }),
          width: 24,
        },
        text(
          s
            .replace(/^Field lead \| Before cleanup: /, "Before cleanup, ")
            .replace(/^Survey team \| /, "")
            .replace("Before cleanup, First verify", "Before cleanup, verify")
            .replace(" | ", " · "),
          9.5,
        ),
      ],
      margin: [0, 0, 0, 6],
    })),
    heading("Priority samples", 9),
    r.priorities.length
      ? table(
          ["Point", "GPS coordinates", "Check again", "Sample ID"],
          r.priorities.map((p) => {
            const d = samples.get(p.sample_id);
            const fields = d.values.flatMap((x, j) =>
              flagged(x, r.metrics[j])
                ? [["pH", "TDS", "Turbidity", "Temp."][j]]
                : [],
            );
            return [
              d.point,
              geo(p.latitude, p.longitude),
              text(fields.join(", "), 8.3, gold, { bold: true }),
              text(p.sample_id, 8, muted),
            ];
          }),
          [46, 110, 104, "*"],
          [],
          8.25,
          r.priorities.length > 6 ? 3 : 5,
        )
      : text("All valid measurements were within the project bands."),
    heading("Visual follow-up"),
    block([
      text(
        r.detections
          ? "Check " +
              count(r.positive_frames, "frame") +
              " with visible objects against the survey locations. Confirm the material before arranging disposal. A single object may appear at multiple points."
          : "Review lighting, camera angle and missed locations before drawing conclusions from zero detections.",
        9.3,
      ),
      text(
        "After collection, repeat the photo survey and record the measured mass removed. Compare the same locations under similar conditions.",
        9,
        muted,
        { margin: [0, 5, 0, 0] },
      ),
    ]),
    ...(r.narrative
      ? [
          heading("Interpretation"),
          caption(r.engine?.toUpperCase() || "CALCULATED REPORT", teal, {
            margin: [0, 0, 0, 6],
          }),
          text(r.narrative, 9.6),
        ]
      : [
          text(
            (r.engine || "Calculated report") +
              "  ·  This export uses calculated results and field recommendations only.",
            8.7,
            muted,
            { margin: [0, 10, 0, 0] },
          ),
        ]),
    text(r.scope, 8, muted, { margin: [0, 9, 0, 0] }),
  ];
}
function register(r, compact = false) {
  const grid = heatData(r);
  return [
    compact
      ? heading("Point register")
      : page("04", "Point register", "MEASUREMENTS"),
    text(
      "Samples in receive order. Temperature is in °C, TDS in ppm and turbidity in NTU. Amber values fall outside the test bands. A dash indicates missing data. Zero hits means no objects were detected.",
      9.4,
      muted,
      { margin: [0, 0, 0, 12] },
    ),
    table(
      [
        "No.",
        "Point",
        "Cell",
        "Date / UTC",
        "Latitude, longitude",
        "pH",
        "TDS",
        "NTU",
        "°C",
        "Hits",
      ],
      r.details.map((d) => [
        d.number,
        d.point,
        grid?.byId.get(d.sample_id) || "—",
        stamp(d.time),
        geo(d.lat, d.lon),
        ...d.values.map((x, i) =>
          flagged(x, r.metrics[i])
            ? text(x, 8.2, gold, { bold: true, fillColor: sand })
            : x,
        ),
        d.objects,
      ]),
      [18, 33, 22, 75, "*", 28, 31, 33, 27, 20],
      [0, 5, 6, 7, 8, 9],
      8.1,
      compact ? 4 : 5,
    ),
  ];
}
function mapSheet(m, layer) {
  const debris = layer === 1;
  const title = debris ? "Floating debris heat map" : "Water quality heat map";
  const pre = page("MAP " + (layer + 1), title, "SPATIAL RESULTS");
  if (!m)
    return [
      pre,
      note(
        "NO LOCATION DATA",
        "No readings have a valid GPS position. Map unavailable.",
        sand,
      ),
    ];
  const top = m.ranked.slice(0, 5);
  return [
    pre,
    text(
      m.description + " All runs are included. Cell size is approximate.",
      10,
      muted,
      { margin: [0, 0, 0, 11] },
    ),
    { image: heatImage(m), width: 522, alignment: "center" },
    heading("Highest values by grid cell", 13),
    top.length
      ? table(
          [
            "Cell",
            "Points in cell",
            debris ? "Images" : "Checks",
            debris ? "Objects" : "Outside",
            debris ? "Mean per image" : "Outside rate",
          ],
          top.map((c) => {
            const points = c.points
              .slice(0, 4)
              .map((p) => p.point.slice(0, 11) + " (#" + p.number + ")")
              .join(", ");
            return [
              text(c.name, 9, teal, { bold: true }),
              points +
                (c.points.length > 4 ? " +" + (c.points.length - 4) : ""),
              c.den,
              c.sum,
              text(c.label, 9, ink, { bold: true }),
            ];
          }),
          [35, "*", 47, 50, 70],
          [2, 3, 4],
          8.7,
          5,
        )
      : text("No valid values for this layer."),
    text(
      m.total +
        " geotagged samples   /   " +
        m.ranked.length +
        " cells with data   /   " +
        m.skipped +
        " samples without GPS",
      8.7,
      muted,
      { margin: [0, 8, 0, 11] },
    ),
    note(
      "READING THE MAP",
      debris
        ? "Results use the detector selected for each sample. Repeat sightings can raise counts. The grid locates the camera, not the individual objects. Unshaded areas have no measurements."
        : "Find a cell using its column letter and row number. Numbers in parentheses match the point register. Unshaded areas have no measurements. Colours show screening frequency, not the amount of pollution.",
    ),
  ];
}

function photoSheets(r, assets) {
  if (!assets || assets.kind === "none") return [];
  const list = assets.list,
    pages = [];
  if (!list.length)
    return [
      page("PHOTOS", "Survey photographs", "IMAGE RECORD"),
      note(
        "NO PHOTOGRAPHS",
        assets.range === "positive"
          ? "No saved photo matches the selected detection filter."
          : "No archived photographs are linked to this report. Images discarded by previous versions cannot be reconstructed.",
        ice,
      ),
    ];
  const card = (entry) => {
    const { d, data } = entry;
    const top = d.detections?.reduce(
      (best, o) => ((o.confidence ?? -1) > (best?.confidence ?? -1) ? o : best),
      null,
    );
    const title = ("#" + d.number + "   /   " + d.point).slice(0, 26);
    return {
      width: 254,
      stack: [
        {
          columnGap: 0,
          columns: [
            text(title, 11, navy, { bold: true, width: "*" }),
            text(d.objects == null ? "—" : count(d.objects, "hit"), 10, teal, {
              alignment: "right",
              bold: true,
              width: 68,
            }),
          ],
        },
        {
          margin: [0, 6, 0, 6],
          ...(data
            ? { image: data, width: 254 }
            : {
                stack: [
                  block(
                    [
                      text("Photo unavailable", 11, gold, {
                        bold: true,
                        alignment: "center",
                        margin: [0, 58, 0, 61],
                      }),
                    ],
                    sand,
                    10,
                    12,
                  ),
                ],
              }),
        },
        text(
          geo(d.lat, d.lon) + "   /   " + stamp(d.time) + " UTC",
          8.8,
          muted,
        ),
        text(
          (d.frame || "unknown").slice(0, 18) +
            "   /   " +
            sourceName(d) +
            "   /   Cell " +
            (assets.grid?.byId.get(d.sample_id) || "—"),
          8.7,
          muted,
          { margin: [0, 3, 0, 4] },
        ),
        text(
          top
            ? "Highest score   " +
                pretty(top.label).slice(0, 22) +
                "  " +
                pc(top.confidence)
            : d.objects
              ? "See class breakdown"
              : "No objects reported",
          9,
          navy,
          { bold: true },
        ),
      ],
    };
  };
  const failed = list.filter((x) => !x.data).length;
  for (let i = 0; i < list.length; i += 4) {
    const group = list.slice(i, i + 4);
    pages.push(
      page(
        "PHOTOS",
        "Survey photographs",
        "IMAGE RECORD     /     " +
          (i + 1) +
          "–" +
          (i + group.length) +
          " OF " +
          list.length,
      ),
      text(
        (assets.kind === "boxes"
          ? "Yellow boxes show the selected detector’s predictions. "
          : "Original view without detection boxes. ") +
          "Point numbers match the register. Fixture and synthetic frames are test data. Manual images can differ from the first capture.",
        9.4,
        muted,
        { margin: [0, 0, 0, 15] },
      ),
    );
    for (let j = 0; j < group.length; j += 2) {
      pages.push({
        columns: group.slice(j, j + 2).map(card),
        columnGap: 14,
        margin: [0, 0, 0, 18],
      });
    }
    pages.push(
      note(
        "PHOTO COVERAGE",
        list.length -
          failed +
          " of " +
          list.length +
          " requested photos included. " +
          (r.samples - assets.available) +
          " samples have no archive. " +
          (assets.available - list.length) +
          " photos omitted by filter. " +
          (failed
            ? failed + " could not be retrieved. See the marked entries."
            : "The PDF contains compressed copies. Originals remain in the archive."),
        failed ? sand : ice,
      ),
    );
  }
  return pages;
}

export function definition(r, assets) {
  const compact =
    r.samples <= 4 &&
    r.materials.length <= 1 &&
    Object.keys(r.models).length <= 1 &&
    r.details.every((d) => summaries(d).length < 51 && d.point.length < 10);
  return {
    info: { title: "AquaLab | " + r.name, author: "AquaLab survey station" },
    pageSize: "A4",
    pageMargins: [36, 65, 36, 54],
    defaultStyle: { font: "Roboto", fontSize: 9, color: ink, lineHeight: 1.2 },
    header: () => ({
      margin: [36, 22, 36, 0],
      stack: [
        {
          columns: [
            {
              width: 26,
              svg: '<svg width="22" height="18" viewBox="0 0 22 18"><path d="M0 4 Q5 0 11 4 T22 4 M0 9 Q5 5 11 9 T22 9 M0 14 Q5 10 11 14 T22 14" fill="none" stroke="#00766D" stroke-width="2"/></svg>',
            },
            text("AquaLab", 14, navy, { bold: true }),
            caption(
              "FIELD REPORT     /     " + stamp(r.generated) + " UTC",
              muted,
              { alignment: "right", width: 285, margin: [0, 5, 0, 0] },
            ),
          ],
        },
        {
          canvas: [
            {
              type: "line",
              x1: 0,
              y1: 7,
              x2: 523,
              y2: 7,
              lineWidth: 0.7,
              lineColor: "#C8DDE1",
            },
          ],
        },
      ],
    }),
    footer: (n, total) => ({
      margin: [36, 9, 36, 0],
      stack: [
        {
          canvas: [
            {
              type: "line",
              x1: 0,
              y1: 0,
              x2: 523,
              y2: 0,
              lineWidth: 0.7,
              lineColor: "#C8DDE1",
            },
          ],
        },
        {
          columns: [
            text(
              "AquaLab    /    Survey screening and visual observations",
              8.2,
              muted,
            ),
            caption("PAGE   " + n + "   /   " + total, teal, {
              alignment: "right",
              width: 115,
            }),
          ],
          margin: [0, 10, 0, 0],
        },
      ],
    }),
    content: [
      ...topSheet(r),
      ...visionSheet(r),
      ...(compact ? register(r, true) : []),
      ...mapSheet(assets?.grid ?? heatData(r), 0),
      ...mapSheet(heatData(r, 1), 1),
      ...responseSheet(r),
      ...(compact ? [] : register(r)),
      ...photoSheets(r, assets),
    ],
    pageBreakBefore: (node, following) =>
      node.headlineLevel === 1 && !following.length,
  };
}
export async function pdf(
  r,
  { kind = "boxes", range = "all", update = () => {} } = {},
) {
  const [{ default: maker }, { default: fonts }] = await Promise.all([
    import("pdfmake/build/pdfmake"),
    import("pdfmake/build/vfs_fonts"),
  ]);
  maker.vfs = fonts.pdfMake?.vfs || fonts;
  const available = r.details.filter((d) => d.image_uploaded);
  const list = (
    kind === "none"
      ? []
      : range === "positive"
        ? available.filter((d) => d.objects > 0)
        : range === "first"
          ? available.slice(0, 12)
          : available
  ).map((d) => ({ d }));
  let pos = 0,
    done = 0,
    failed = 0;
  async function worker() {
    while (pos < list.length) {
      const entry = list[pos++];
      try {
        entry.data = await plate(r.survey_id, entry.d, kind === "boxes");
      } catch {
        failed++;
      }
      update("Photos " + ++done + " / " + list.length);
    }
  }
  await Promise.all([worker(), worker()]);
  update("Building PDF…");
  const assets = {
    kind,
    range,
    list,
    available: available.length,
    grid: heatData(r),
  };
  const doc = definition(r, assets);
  await new Promise((resolve, reject) => {
    try {
      maker.createPdf(doc).download("AquaLab-" + r.survey_id + ".pdf", resolve);
    } catch (e) {
      reject(e);
    }
  });
  return { failed, total: list.length - failed };
}
