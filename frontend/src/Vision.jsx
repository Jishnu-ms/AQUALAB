import { fetchPhoto } from "./photos";
import { useState, useEffect } from "react";
import {
  ScanLine,
  Camera,
  Leaf,
  Recycle,
  Cpu,
  Cloud,
  Columns2,
  CircleCheck,
  ImagePlus,
  ScanEye,
} from "lucide-react";

const modes = {
  local: { title: "My YOLO11", Icon: Cpu, text: "9 classes · On this station" },
  cloud: { title: "Roboflow Cloud", Icon: Cloud, text: "Hosted workflow" },
  compare: {
    title: "Compare both",
    Icon: Columns2,
    text: "Same photo · Two results",
  },
};
const group = (o) =>
  o.waste_category ||
  (o.class_id === 1
    ? "biodegradable"
    : o.class_id === 0
      ? "non-biodegradable"
      : "review");
const color = (o) =>
  ({
    biodegradable: "#69edbb",
    "non-biodegradable": "#ffb251",
    review: "#b6bdfc",
  })[group(o)];
const pct = (o) =>
  Number.isFinite(o.confidence) ? (o.confidence * 100).toFixed(1) + "%" : "—";
const label = (o) => o.label || o.class_name || "Unclassified";

export function Coverage({ rows, run, planned }) {
  const paired = rows.filter(
    (r) => run && r.run_id === run && r.capture_verified,
  );
  const objects = paired.flatMap((r) => r.detection_results?.detections || []);
  const count = (k) => objects.filter((o) => group(o) === k).length;
  return (
    <div className="coverage">
      {[
        [Camera, "Paired points", run ? paired.length + " / " + planned : "—"],
        [ScanLine, "Detections", objects.length],
        [Leaf, "Biodegradable", count("biodegradable")],
        [Recycle, "Non-biodegradable", count("non-biodegradable")],
        [ScanEye, "Material to verify", count("review")],
      ].map(([Icon, name, n]) => (
        <div key={name}>
          <Icon size={20} />
          <span>
            {name}
            <strong>{n}</strong>
          </span>
        </div>
      ))}
    </div>
  );
}

export function DetectorPicker({
  mode,
  change,
  cloud,
  disabled,
  active,
  compact = false,
}) {
  return (
    <div className="detector-picker">
      <small>Survey detector</small>
      {compact ? (
        <select
          aria-label="Survey detector"
          disabled={disabled}
          value={mode}
          onChange={(e) => change(e.target.value)}
        >
          {Object.entries(modes).map(([k, v]) => (
            <option disabled={!cloud && k !== "local"} key={k} value={k}>
              {v.title}
            </option>
          ))}
        </select>
      ) : (
        <div className="models">
          {Object.entries(modes).map(([k, { title, text, Icon }]) => (
            <button
              type="button"
              key={k}
              aria-pressed={mode === k}
              onClick={() => change(k)}
              disabled={disabled || (k !== "local" && !cloud)}
            >
              <Icon size={21} />
              <span>
                <b>{title}</b>
                <span>{text}</span>
              </span>
              {mode === k && <CircleCheck size={16} />}
            </button>
          ))}
        </div>
      )}
      <div className="model-info">
        {active
          ? "Locked for this run. "
          : "Applies to new captures and manual uploads. "}
        {!cloud ? "Run bash cloud.sh and restart to enable Roboflow. " : null}
        {mode !== "local" &&
          "Photos go to Roboflow and may use cloud credits. "}
        {mode === "compare" &&
          "Local results count until you choose a different result."}
        {!compact &&
          mode === "local" &&
          cloud &&
          "Only the two cloud options send photos to Roboflow."}
      </div>
    </div>
  );
}

function useFrame(surveyId, sample, upload, first) {
  const revision = sample.detection_results?.analysis_id;
  const sampleId = sample.sample_id;
  const [frame, setFrame] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    let url;
    setFrame(null);
    setError("");
    function display(photo) {
      if (abort.signal.aborted) return;
      url = URL.createObjectURL(photo);
      setFrame({ url, revision, sampleId, upload, first });
    }
    if (upload) display(upload);
    else if (revision && sample.image_uploaded) {
      fetchPhoto(surveyId, sampleId, revision, first, abort.signal)
        .then(display)
        .catch((e) => {
          if (!abort.signal.aborted) setError(e.message);
        });
    }
    return () => {
      abort.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [surveyId, sampleId, revision, upload, first, sample.image_uploaded]);
  const ready =
    frame?.sampleId === sampleId &&
    frame?.revision === revision &&
    frame?.first === first &&
    frame?.upload === upload;
  return [ready ? frame.url : null, error];
}

function Overlay({ result }) {
  const { image_width: w, image_height: h } = result;
  if (!(w > 0 && h > 0)) return null;
  const size = Math.min(w / 30, Math.max(w / 48, h / 50), h / 8);
  const occupied = [];
  const boxes = result.detections
    .map((o) => o.xyxy)
    .filter((b) => b?.length === 4);
  // Try nearby rows before using a numbered marker in a dense cluster.
  const layout = (x, y, width, height) => {
    const left = Math.max(0, Math.min(x, w - width));
    for (const offset of [-1, -2, 1, -3, 2, 3, -4, 4]) {
      const top = y + offset * (height + size * 0.16);
      if (top < 0 || top + height > h) continue;
      const intersects = ([a, b, c, d]) =>
        left < c && left + width > a && top < d && top + height > b;
      if (occupied.some(intersects) || boxes.some(intersects)) continue;
      occupied.push([left, top, left + width, top + height]);
      return { left, top };
    }
    return null;
  };
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="overlays"
      aria-label="Detection boxes"
      preserveAspectRatio="none"
    >
      {result.detections.map((obj, i) => {
        const b = obj.xyxy;
        if (!Array.isArray(b) || b.length !== 4) return null;
        const [x1, y1, x2, y2] = b,
          text = label(obj) + "  " + pct(obj);
        const tw = Math.min(w, size * (1 + text.length * 0.59));
        const pos = layout(x1, y1, tw, size * 1.6);
        const width = pos ? tw : size * 1.6;
        const { left, top } = pos ||
          layout(x1, y1, width, width) || {
            left: Math.min(x1, w - width),
            top: Math.max(0, y1 - width),
          };
        return (
          <g key={i}>
            <rect
              x={x1}
              y={y1}
              width={Math.max(0, x2 - x1)}
              height={Math.max(0, y2 - y1)}
              stroke={color(obj)}
              fill="none"
              strokeWidth={2.5}
              vectorEffect="non-scaling-stroke"
            />
            <line
              x1={x1}
              y1={y1}
              x2={Math.max(left, Math.min(left + width, x1))}
              y2={top < y1 ? top + size * 1.6 : top}
              stroke={color(obj)}
              strokeWidth={1.2}
              vectorEffect="non-scaling-stroke"
            />
            <rect
              x={left}
              y={top}
              width={width}
              height={size * 1.6}
              rx={size * 0.15}
              fill={color(obj)}
            />
            <text
              x={left + size * 0.34}
              y={top + size * 1.12}
              fill="#092736"
              fontWeight="700"
              fontSize={size}
              textLength={width - size * 0.72}
              lengthAdjust="spacingAndGlyphs"
            >
              {pos ? text : i + 1}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function Result({ d, frame, boxes, primary, select, busy, status }) {
  const title = modes[d.provider]?.title || "Earlier analysis";
  return (
    <article className="vision-card">
      <div className="row card-title">
        <strong>{title}</strong>
        {primary ? (
          <span className="used">
            <CircleCheck size={14} /> In report
          </span>
        ) : (
          <button type="button" disabled={busy} onClick={select}>
            Use in report
          </button>
        )}
      </div>
      <div className="model-info">
        {d.model} · {d.image_width || "—"} × {d.image_height || "—"} px ·{" "}
        {d.inference_time_ms ?? "—"} ms
        {d.provider === "cloud" ? " round trip" : ""}
      </div>
      {frame ? (
        <div className="vision-canvas">
          <div>
            <img alt="Current water sample" src={frame} />
            {boxes && <Overlay result={d} />}
          </div>
        </div>
      ) : (
        <div className="frame-missing">
          <Camera size={18} /> {status}
        </div>
      )}
      <div className="object-title">
        {d.detection_count}{" "}
        {d.detection_count === 1 ? "detection" : "detections"}
      </div>
      {d.detections.map((o, i) => (
        <div key={i} className="object">
          <span>
            <i style={{ background: color(o) }} />
            {i + 1}. {label(o)}
          </span>
          <b>{pct(o)}</b>
          <code>{o.xyxy?.join(" · ")}</code>
        </div>
      ))}
      {!d.detection_count && <p>No objects above the detector threshold.</p>}
    </article>
  );
}

function SampleReview({
  surveyId,
  sample,
  save,
  busy,
  detector,
  choose,
  cloud,
}) {
  const [upload, setUpload] = useState(null);
  const [boxes, toggle] = useState(true);
  const [first, setFirst] = useState(false);
  const [frame, photoError] = useFrame(surveyId, sample, upload, first);
  const status =
    photoError ||
    (sample.image_uploaded
      ? "Loading saved photograph…"
      : "No archived photo. Earlier detections remain available.");
  const d = sample.detection_results;
  const results = d?.alternate
    ? [d, d.alternate].sort((a, b) => (a.provider === "local" ? -1 : 1))
    : d
      ? [d]
      : [];
  const blocked = busy || (!cloud && detector !== "local");
  return (
    <>
      <form
        className="vision-upload"
        onSubmit={(e) => {
          e.preventDefault();
          if (!upload || blocked) return;
          const body = new FormData();
          body.append("image", upload);
          body.append("mode", detector);
          save(
            "analyze/" + encodeURIComponent(sample.sample_id),
            body,
            "Photo and analysis saved.",
          );
        }}
      >
        <div className="row">
          <ImagePlus size={21} />
          <input
            type="file"
            name="image"
            aria-label="Choose a photograph"
            disabled={busy}
            required
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => {
              choose(sample.sample_id);
              setUpload(e.target.files[0] || null);
            }}
          />
          <button disabled={!upload || blocked}>
            {busy ? "Working…" : "Analyze image"}
          </button>
          {upload && (
            <button
              type="button"
              className="plain-button"
              disabled={busy}
              onClick={(e) => {
                e.currentTarget.form.reset();
                setUpload(null);
              }}
            >
              Cancel
            </button>
          )}
        </div>
        <div className="model-info">
          JPEG, PNG or WebP · 8 MiB / 12 MP. Reanalysis replaces this sample’s
          saved result. Firebase stores metadata only.
        </div>
      </form>
      {!upload && d && sample.image_uploaded && (
        <div className="row archive-actions">
          {sample.has_original && (
            <button
              className="plain-button"
              type="button"
              disabled={busy}
              onClick={() => setFirst(!first)}
            >
              {first ? "Back to current analysis" : "View first capture"}
            </button>
          )}
          <button
            type="button"
            disabled={blocked || !frame}
            onClick={() =>
              save(
                "reanalyze/" + encodeURIComponent(sample.sample_id),
                { analysis_id: d.analysis_id, mode: detector, original: first },
                "Saved photo analyzed. Generate a fresh report to see the updated totals.",
              )
            }
          >
            {first ? "Reanalyze first capture" : "Reanalyze saved photo"}
          </button>
          <span>
            Uses {modes[detector].title} and updates this sample’s results.
          </span>
        </div>
      )}
      {upload ? (
        <div className="vision-canvas">
          {frame && <img alt="Selected photo before analysis" src={frame} />}
        </div>
      ) : first ? (
        <div className="vision-canvas">
          {frame ? (
            <img src={frame} alt="First archived capture" />
          ) : (
            <p>{status}</p>
          )}
        </div>
      ) : d ? (
        <>
          <div className="row result-title">
            <span>
              <b>
                {d.manual_reanalysis
                  ? "Manual reanalysis"
                  : sample.frame_source || "Earlier capture"}
              </b>{" "}
              · {sample.planned_sample_point_id || "Legacy sample"}
            </span>
            {frame && (
              <button
                type="button"
                className="plain-button"
                onClick={() => toggle(!boxes)}
              >
                {boxes ? "View original" : "View analyzed"}
              </button>
            )}
          </div>
          <div
            className={results.length > 1 ? "result-views two" : "result-views"}
          >
            {results.map((r) => (
              <Result
                key={r.provider || "legacy"}
                d={r}
                primary={r === d}
                frame={frame}
                status={status}
                boxes={boxes}
                busy={busy}
                select={() =>
                  save(
                    encodeURIComponent(sample.sample_id) + "/selection",
                    { analysis_id: d.analysis_id, provider: r.provider },
                    "Report result updated without rerunning inference.",
                  )
                }
              />
            ))}
          </div>
          <div className="model-info">
            Green · likely biodegradable &nbsp; / &nbsp; Amber · likely
            non-biodegradable &nbsp; / &nbsp; Lavender · verify material. Class
            names are visual predictions.
          </div>
        </>
      ) : (
        <p>This sample has no image analysis.</p>
      )}
    </>
  );
}

export function Vision({
  rows,
  selected,
  choose,
  follow,
  surveyId,
  detector,
  change,
  active,
  cloud,
  busy,
  save,
}) {
  return (
    <section className="vision">
      <h2>Floating waste detection</h2>
      <DetectorPicker
        mode={detector}
        change={change}
        cloud={cloud}
        active={active}
        disabled={active || busy}
      />
      {selected ? (
        <>
          <div className="row vision-sample">
            <label htmlFor="vision-point">Sample</label>
            <select
              id="vision-point"
              disabled={busy}
              value={follow ? "" : selected.sample_id}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="">Follow latest capture</option>
              {rows.map((r) => (
                <option key={r.sample_id} value={r.sample_id}>
                  {r.planned_sample_point_id || "—"} · {r.timestamp} ·{" "}
                  {r.sample_id.slice(-8)}
                </option>
              ))}
            </select>
            <span>
              {selected.latitude?.toFixed(6)}, {selected.longitude?.toFixed(6)}
            </span>
          </div>
          <div className="model-info">
            {selected.sample_id} ·{" "}
            {selected.image_uploaded
              ? "Photo available in this survey"
              : "No saved photo for this sample"}
          </div>
          <SampleReview
            key={
              selected.sample_id +
              "-" +
              (selected.detection_results?.analysis_id || "new")
            }
            sample={selected}
            surveyId={surveyId}
            choose={choose}
            save={save}
            detector={detector}
            busy={busy}
            cloud={cloud}
          />
        </>
      ) : (
        <p>
          The first image will appear here when the boat or simulator records a
          sample.
        </p>
      )}
    </section>
  );
}
