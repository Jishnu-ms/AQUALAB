import AquaAI from "./AquaAI";
import { useState } from "react";
import HeatMap from "./HeatMap";
import { pdf } from "./pdf";
const caution =
  "Illustrative screening only. The combined score is the percentage of valid sensor checks outside the listed project bands. Each valid check counts once. Individual scores use valid checks for that metric. These are not regulatory pollution levels or a water safety assessment. Image counts are separate and can include repeat sightings. Survey history may include multiple runs or simulated data.";
function parts(r) {
  return [
    [
      "Water quality • Field laboratory report",
      r.name +
        "   /   " +
        r.survey_id +
        "\nGenerated " +
        r.generated +
        "\n" +
        r.first +
        " to " +
        r.last +
        "\n" +
        r.scope,
    ],
    [
      "Combined screening score  ·  " + r.combined + "%",
      r.flagged_samples +
        " of " +
        r.samples +
        " samples flagged   /   " +
        r.valid +
        " checks   /   " +
        r.missing +
        " missing\nSources: " +
        JSON.stringify(r.sources) +
        "\n" +
        caution,
    ],
    [
      "Individual diagnostics",
      [
        ["Metric", "Band", "Mean", "Median", "Min", "Max", "Outside", "Score"],
        ...r.metrics.map((m) =>
          [
            m.metric + " (" + m.unit + ")",
            m.band.join("–"),
            m.average,
            m.median,
            m.minimum,
            m.maximum,
            m.outside + "/" + m.valid,
            m.score == null ? "—" : m.score + "%",
          ].map((v) => String(v ?? "—")),
        ),
      ],
    ],
    [
      "Coverage & debris",
      r.matched_ids +
        " of " +
        r.planned +
        " current planned IDs found across survey history. IDs may repeat after replanning. " +
        r.images +
        " samples with analysis, " +
        r.detections +
        " reported detections.",
    ],
    [
      "Selected vision results",
      [
        ["Detector", "Analyzed frames", "Detections"],
        ...Object.entries(r.models || {}).map(([name, m]) => [
          name,
          m.frames,
          m.objects,
        ]),
      ],
    ],
    [
      "Debris classification",
      r.materials?.length
        ? [
            [
              "Object class",
              "Material group",
              "Detections",
              "Frames",
              "Mean confidence",
            ],
            ...r.materials.map((m) => [
              m.label,
              m.group,
              m.count,
              m.frames,
              m.confidence == null
                ? "—"
                : (100 * m.confidence).toFixed(1) + "%",
            ]),
          ]
        : "No recorded objects. Only the selected result counts for each sample.",
    ],
    [
      "Image sources",
      Object.entries(r.frame_sources)
        .map(([k, v]) => k + " · " + v)
        .join("   /   ") || "No image analyses.",
    ],
    ["Field assessment", r.assessment],
    [
      "Priority checks",
      r.priorities.length
        ? [
            ["Sample ID", "Latitude", "Longitude", "Flags"],
            ...r.priorities.map((x) =>
              [x.sample_id, x.latitude, x.longitude, x.flags].map(String),
            ),
          ]
        : "No out-of-band checks.",
    ],
    [
      "Cleanup & follow-up",
      r.workload +
        "\n\n" +
        r.actions.map((a, i) => i + 1 + ". " + a).join("\n\n"),
    ],
    [
      "AI interpretation  /  " + r.engine,
      r.narrative ||
        "No generated interpretation. Calculations and action plan are available above.",
    ],
    [
      "Point register · all measurements",
      [
        ["Point", "GPS", "pH", "ppm", "NTU", "°C", "Hits"],
        ...r.details.map((p) =>
          [
            p.point,
            Number(p.lat).toFixed(6) + ", " + Number(p.lon).toFixed(6),
            ...p.values,
            p.objects,
          ].map((v) => String(v ?? "—")),
        ),
      ],
    ],
  ];
}
export default function Report({ r, generate, busy, open }) {
  const [progress, setProgress] = useState("");
  const [notice, setNotice] = useState("");
  const [kind, setKind] = useState("boxes");
  const [range, setRange] = useState("all");
  async function download() {
    setNotice("");
    setProgress("Preparing PDF…");
    try {
      const { failed, total } = await pdf(r, {
        kind,
        range,
        update: setProgress,
      });
      setNotice(
        failed
          ? failed +
              " photo(s) could not be loaded. Their point IDs are listed in the PDF. Refresh history and retry."
          : "PDF ready · " + total + " photos included.",
      );
    } catch (e) {
      setNotice("Export failed. " + e.message);
    } finally {
      setProgress("");
    }
  }
  const available = r?.details.filter((d) => d.image_uploaded).length || 0;

  return (
    <section className="report">
      <AquaAI key={r?.assistant_id || "empty"} report={r} />
      <form
        id="plan"
        onSubmit={(e) => {
          e.preventDefault();
          generate(
            Object.fromEntries(
              [...new FormData(e.target)]
                .filter(([, v]) => v)
                .map(([k, v]) => [k, Number(v)]),
            ),
          );
        }}
      >
        <small>FIELD LAB　 /　 SURVEY HISTORY</small>
        <h2>Cleanup workload</h2>
        <p>
          Optional. Enter all three field estimates for collection hours.
          Sensors and camera counts alone cannot predict cleanup time.
        </p>
        <div className="row">
          {[
            ["debris_kg", "Estimated debris (kg)"],
            ["crew", "Crew size"],
            ["kg_per_person_hour", "kg per person-hour"],
          ].map(([k, v]) => (
            <label key={k}>
              {v}
              <input
                type="number"
                step={k === "crew" ? 1 : "any"}
                min={k === "crew" ? 1 : 0.001}
                name={k}
              />
            </label>
          ))}
        </div>
      </form>
      <div className="row">
        <h2>Survey report</h2>
        <button disabled={busy || !!progress} form="plan">
          {busy ? "Working…" : "Generate report"}
        </button>
        {r && (
          <button disabled={busy || !!progress} onClick={download}>
            {progress || "Download PDF"}
          </button>
        )}
      </div>
      <p>
        All survey runs are included. When enabled, AI receives sensor values
        (up to 1,500 samples) and summary statistics without GPS, IDs or images.
        Larger surveys use statistics only. Refresh after new readings.
      </p>
      {r && (
        <>
          <div className="archive-options row">
            <div>
              <b>
                {available} of {r.samples} samples have photos
              </b>
              <div>PDF includes both heat maps.</div>
            </div>
            <label>
              PDF photographs{" "}
              <select
                value={kind}
                disabled={!!progress}
                onChange={(e) => setKind(e.target.value)}
              >
                <option value="boxes">With detection boxes</option>
                <option value="raw">Original view</option>
                <option value="none">No photos</option>
              </select>
            </label>
            {kind !== "none" && (
              <label>
                Include{" "}
                <select
                  value={range}
                  disabled={!!progress}
                  onChange={(e) => setRange(e.target.value)}
                >
                  <option value="all">All saved photos</option>
                  <option value="positive">Only photos with detections</option>
                  <option value="first">First 12 saved photos</option>
                </select>
              </label>
            )}
          </div>
          {available > 100 && kind !== "none" && range !== "first" && (
            <p>
              Large photo exports use more memory and storage downloads. Choose
              the first 12 for a smaller PDF.
            </p>
          )}
          {notice && <p role="status">{notice}</p>}
          <HeatMap key={r.generated} r={r} open={open} />
        </>
      )}
      {r &&
        parts(r).map(([h, d]) => (
          <article key={h}>
            <h3>{h}</h3>
            {Array.isArray(d) ? (
              <div className="scroll">
                <table>
                  <tbody>
                    {d.map((row, i) => (
                      <tr key={i}>
                        {row.map((c, j) => (
                          <td key={j}>{c}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div style={{ whiteSpace: "pre-wrap" }}>{d}</div>
            )}
          </article>
        ))}
    </section>
  );
}
