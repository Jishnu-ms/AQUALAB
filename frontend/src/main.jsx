import { Coverage, DetectorPicker, Vision } from "./Vision";
import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import {
  Waves,
  Map,
  Table,
  Scan,
  FileText,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import "leaflet/dist/leaflet.css";
import "./style.css";
import { request, csv, progress } from "./api";
import MapView from "./Map";
import Picker from "./Picker";
import Report from "./Report";
import Assignment, { useAssignment } from "./Assignment";

import { DeleteSurvey, Trash } from "./Trash";

const tabs = [
  ["Station", Map],
  ["Samples", Table],
  ["Vision", Scan],
  ["Reports", FileText],
  ["New survey", Plus],
  ["Trash", Trash2],
];
const metrics = {
  ph: "pH",
  tds: "TDS · ppm",
  turbidity: "Turbidity · NTU",
  temperature: "Water · °C",
};
function App() {
  const [cloud, setCloud] = useState(false);
  const [trash, setTrash] = useState([]);
  const [frames, setFrames] = useState(0);
  const [list, L] = useState([]),
    [id, I] = useState(""),
    [page, P] = useState("Station"),
    [err, E] = useState(""),
    [mode, M] = useState("Connecting"),
    [points, B] = useState([]),
    [busy, W] = useState(false);
  function choose(s) {
    I(s);
    P("Station");
    E("");
  }
  async function load() {
    W(true);
    E("");
    try {
      const res = await fetch("/health");
      const health = await res.json();
      setCloud(!!health.roboflow);
      setFrames(health.hosted_frames || 0);
      M(
        (health.firebase === "demo" ? "Demo · temporary" : health.project) +
          (health.gemini ? " · Gemini configured" : " · Local report") +
          (health.photos === "private"
            ? " · Supabase photos"
            : health.photos === "unconfigured"
              ? " · Run bash storage.sh"
              : ""),
      );
      const { surveys, trash = [] } = await request("surveys/");
      setTrash(trash);
      L(surveys);
      I((old) =>
        surveys.some((s) => s.survey_id === old)
          ? old
          : surveys[0]?.survey_id || "",
      );
    } catch (e) {
      E(e.message);
      M("Check connection");
    } finally {
      W(false);
    }
  }
  useEffect(() => {
    load();
  }, []);
  async function create(e) {
    e.preventDefault();
    W(true);
    E("");
    try {
      const result = await request("surveys/", {
        ...Object.fromEntries(new FormData(e.target)),
        boundary: points,
      });
      L([{ ...result.survey, survey_id: result.survey_id }, ...list]);
      choose(result.survey_id);
      B([]);
    } catch (e) {
      E(e.message);
    } finally {
      W(false);
    }
  }
  return (
    <>
      <aside>
        <h2>
          <Waves /> AquaLab
        </h2>
        <small>FIELD OPERATIONS</small>
        {tabs.map(([name, Icon]) => (
          <button
            className={page === name ? "selected" : ""}
            key={name}
            onClick={() => P(name)}
          >
            <Icon size={17} />
            {name}
          </button>
        ))}
        <small>{mode}</small>
        <button onClick={() => document.getElementById("station-access").showModal()}>
          Station access
        </button>
      </aside>
        <dialog id="station-access" aria-label="Station access" style={{padding:24, border:0, borderRadius:14}}>
          <form method="dialog" onSubmit={(event) => {
            event.preventDefault();
            const key = event.currentTarget.elements.stationKey.value.trim();
            if (key) sessionStorage.station = key;
            else sessionStorage.removeItem("station");
            location.reload();
          }}>
            <label>Station key for this tab
              <input type="password" name="stationKey" autoComplete="off" autoFocus
                placeholder="Leave empty to sign out" style={{display:"block", margin:"12px 0"}} />
            </label>
            <div className="row">
              <button type="button" onClick={(e) => {
                e.currentTarget.form.reset();
                e.currentTarget.closest("dialog").close();
              }}>Cancel</button>
              <button type="submit">Apply</button>
            </div>
          </form>
        </dialog>
      <main>
        <header>
          <div>
            <small>WATER MONITORING　 /　 {page.toUpperCase()}</small>
            <h1>{page}</h1>
          </div>
          <div className="row">
            <select
              aria-label="Survey"
              value={id}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="">Select survey</option>
              {list.map((s) => (
                <option key={s.survey_id} value={s.survey_id}>
                  {s.name} · {s.survey_id.slice(-5)}
                </option>
              ))}
            </select>
            <button disabled={busy} onClick={load} title="Reload surveys">
              <RefreshCw size={16} />
            </button>
          </div>
        </header>
        {err && <p role="alert">{err}</p>}
        {page === "New survey" && (
          <section>
            <form onSubmit={create}>
              <h2>Draw the survey boundary</h2>
              <div className="row">
                <input
                  name="name"
                  placeholder="Survey name"
                  required
                  pattern=".*\S.*"
                />
                <input name="description" placeholder="Description" />
                <select name="mode">
                  <option>autonomous</option>
                  <option>guided</option>
                </select>
              </div>
              <Picker points={points} onChange={B} />
              <div className="row">
                {points.length} vertices
                <button type="button" onClick={() => B(points.slice(0, -1))}>
                  Undo
                </button>
                <button type="button" onClick={() => B([])}>
                  Clear
                </button>
                <button disabled={busy || points.length < 3}>
                  Create survey
                </button>
              </div>
            </form>
          </section>
        )}
        {page === "Trash" ? (
          <Trash items={trash} reload={load} busy={busy} />
        ) : id ? (
          <div hidden={page === "New survey"}>
            <Station cloud={cloud} key={id} id={id} page={page} go={P} frames={frames}
              onTrash={item => {
                setTrash(old => [item, ...old.filter(t => t.survey_id !== item.survey_id)]);
                L(old => old.filter(s => s.survey_id !== item.survey_id));
                I(old => old === item.survey_id ? "" : old);
                P("Trash");
              }} />
          </div>
        ) : (
          page !== "New survey" && (
            <section>
              <h2>{busy ? "Loading surveys…" : "Select or create a survey"}</h2>
              <button onClick={() => P("New survey")}>New survey</button>
            </section>
          )
        )}
      </main>
    </>
  );
}

function Station({ id, page, go, cloud, frames, onTrash }) {
  const [data, D] = useState(),
    [error, E] = useState(""),
    [busy, W] = useState(false),
    [report, R] = useState(),
    [sample, S] = useState(""),
    [note, N] = useState("");
  const key = encodeURIComponent(id),
    base = "surveys/" + key;
  async function run(fn) {
    W(true);
    E("");
    N("");
    try {
      await fn();
    } catch (e) {
      E(e.message);
    } finally {
      W(false);
    }
  }
  function reload() {
    return run(async () => {
      D(await request("dashboard/" + key));
      R(null);
    });
  }
  useEffect(() => {
    reload();
  }, []);
  const {
    survey,
    route,
    boat_status: b,
    execution: x,
    map_samples: rows = [],
  } = data || {};
  const status = x?.status || survey?.status,
    active = ["running", "paused"].includes(status);
  const controller = useAssignment(active, x, page === "Station");
  useEffect(() => {
    if (!active || busy || error || page === "New survey") return;
    let cancelled = false,
      t;
    async function tick() {
      if (cancelled) return;
      if (!document.hidden) {
        try {
          const execution = await request(base + "/execution");
          const boat = await request("telemetry/status/" + key).catch((e) => {
            if (!e.message.startsWith("HTTP 404")) throw e;
            return null;
          });
          if (["completed", "stopped"].includes(execution.status)) {
            const snapshot = await request("dashboard/" + key);
            if (!cancelled) {
              D(snapshot);
              R(null);
            }
            return;
          }
          const { readings } = await request("telemetry/recent/" + key);
          if (cancelled) return;
          D((old) => {
            const seen = new Set(old.map_samples.map((r) => r.sample_id));
            return {
              ...old,
              execution,
              boat_status: boat,
              map_samples: [
                ...readings.filter((r) => !seen.has(r.sample_id)).reverse(),
                ...old.map_samples,
              ],
            };
          });
        } catch (e) {
          if (!cancelled) E(e.message);
          return;
        }
      }
      if (!cancelled) t = setTimeout(tick, x?.hosted ? 5000 : 10000);
    }
    t = setTimeout(tick, x?.hosted ? 3000 : 10000);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [active, busy, error, page, x?.hosted]);
  function command(command) {
    if (command === "start" && controller.id === "boat-01" &&
        !window.confirm("Start " + survey.name + " on the physical boat? Confirm the route is clear and the operator is ready.")) return;
    run(async () => {
      const payload = command === "start"
        ? controller.hosted ? { command, hosted: true, speed_mps: controller.speed }
          : { command, device_id: controller.id || null }
        : { command, run_id: x?.run_id };
      const result = await request(base + "/commands", payload);
      controller.refresh();
      R(null);
      D({ ...data, execution: result.execution });
      if (command === "start") S("");
      N(result.execution.hosted ? "" : result.message + " · Await device confirmation.");
    });
  }
  function routePlan(e) {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.target));
    run(async () => {
      const result = await request(
        base + "/route",
        Object.fromEntries(Object.entries(payload).map(([k, v]) => [k, +v])),
      );
      D({ ...data, route: result.route });
      R(null);
      N("Route saved");
    });
  }
  const selected = rows.find((r) => r.sample_id === sample) || rows[0];
  const detector =
    (active && x?.detection_mode) || survey?.detection_mode || "local";
  function setDetector(mode) {
    if (mode === detector) return;
    run(async () => {
      const result = await request(base + "/detector", { mode });
      D((old) => ({
        ...old,
        survey: { ...old.survey, detection_mode: result.detection_mode },
      }));
      N("Saved for the next survey run and manual analyses.");
    });
  }
  function saveVision(path, body, message) {
    const sid = selected.sample_id;
    run(async () => {
      const result = await request("detections/" + path, body);
      if (result.sample_id !== sid)
        throw new Error("Unexpected sample ID. Refresh history.");
      D((old) => ({
        ...old,
        map_samples: old.map_samples.map((r) =>
          r.sample_id === sid
            ? { ...r, ...result, detection_results: result.detection_results }
            : r,
        ),
      }));
      S(sid);
      R(null);
      N(message);
    });
  }
  function showPhoto(sid) {
    S(sid);
    go("Vision");
    window.scrollTo(0, 0);
  }
  const pct = progress(x, route?.segments || []);
  return (
    <>
      {error && (
        <p role="alert">
          {error} · Automatic updates suspended.{" "}
          <button onClick={reload}>Retry</button>
        </p>
      )}
      {note && <p>{note}</p>}
      {!data ? (
        busy && "Loading…"
      ) : (
        <>
          <div className="row strip">
            <b>{survey.name}</b>
            <code>{id}</code>
            <span>
              {survey.mode} · {status}
            </span>
            <button disabled={busy} onClick={reload}>
              Refresh history
            </button>
            {page === "Station" && <DeleteSurvey survey={survey} count={rows.length}
              disabled={busy || active} onTrash={onTrash} />}
          </div>
          {["Station", "Samples"].includes(page) && (
            <div className="metrics">
              {Object.entries(metrics).map(([k, label]) => {
                const values = rows
                    .slice(0, 50)
                    .reverse()
                    .map((r) => r[k]),
                  min = Math.min(...values),
                  range = Math.max(...values) - min || 1;
                return (
                  <section key={k}>
                    <small>{label}</small>
                    <h1>{rows[0]?.[k] ?? "—"}</h1>
                    {values.length > 1 && (
                      <svg viewBox="0 0 160 28">
                        <polyline
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          points={values
                            .map((v, i) =>
                              [
                                (i * 160) / (values.length - 1),
                                26 - (24 * (v - min)) / range,
                              ].join(","),
                            )
                            .join(" ")}
                        />
                      </svg>
                    )}
                  </section>
                );
              })}
            </div>
          )}
          {page === "Station" && (
            <>
              <Coverage
                rows={rows}
                run={x?.run_id}
                planned={route?.sampling_points?.length || 0}
              />
              <div className="grid">
                <MapView
                  open={showPhoto}
                  survey={{ ...survey, route }}
                  rows={
                    x?.run_id ? rows.filter((r) => r.run_id === x.run_id) : rows
                  }
                  boat={b}
                />
                <section>
                  <h2>Mission control</h2>
                  <Assignment key={controller.id} controller={controller} active={active} busy={busy}
                    execution={x} frameCount={frames} pointCount={route?.sampling_points?.length || 0} />
                  {x?.interrupted && <p role="alert">The server restarted. Stop this run and start again.</p>}
                  {x?.simulation_error && <p role="alert">{x.simulation_error}</p>}
                  <DetectorPicker
                    mode={detector}
                    change={setDetector}
                    cloud={cloud}
                    disabled={busy || active}
                    compact
                    active={active}
                  />
                  <p>
                    {route?.segments.length || 0} transects ·{" "}
                    {route?.sampling_points?.length || 0} planned ·{" "}
                    {rows.length} readings across runs
                  </p>
                  <progress max="100" value={pct} /> {pct}%
                  <p>
                    Waypoint estimate · {status}. Map and paired counts show the
                    latest run.
                  </p>
                  <div className="row">
                    {(active
                      ? [status === "paused" ? "resume" : "pause", "stop"]
                      : ["start"]
                    ).map((c) => (
                      <button
                        key={c}
                        disabled={busy || (c === "start" && (!route?.segments?.length || !controller.ready || (controller.hosted && route.sampling_points?.length > frames)))
                          || (active && c !== "stop" && !controller.confirmed)}
                        onClick={() => command(c)}
                      >
                        {c}
                      </button>
                    ))}
                  </div>
                  {!controller.hosted && <p>
                    Commands are queued. Confirm boat response independently.
                  </p>}
                  <form onSubmit={routePlan}>
                    <h3>Route planner</h3>
                    {[
                      ["spacing_m", "Transect spacing", 10],
                      ["sampling_interval_m", "Sampling interval", 10],
                      ["safety_margin_m", "Boundary margin", 0.5],
                    ].map(([k, l, v], i) => (
                      <label className="field" key={k}>
                        {l} (m)
                        <input
                          type="number"
                          step="any"
                          required
                          name={k}
                          defaultValue={
                            route?.[k.replace("_m", "_requested_m")] ??
                            route?.[k] ??
                            v
                          }
                          min={i === 2 ? 0 : 0.1}
                          max={i === 2 ? 5 : 100}
                        />
                      </label>
                    ))}
                    <button disabled={busy || active}>Generate route</button>
                  </form>
                </section>
              </div>
              <section>
                <h2>Last boat packet</h2>
                <p>
                  {b
                    ? new Date(b.received_at).toLocaleString() +
                      " · " +
                      b.latitude +
                      ", " +
                      b.longitude +
                      " · " +
                      b.heading +
                      "° · " +
                      b.battery_percentage +
                      "% battery"
                    : "Waiting for telemetry"}
                </p>
                <div className="row">
                  {["gps", "sensor", "camera", "communication"].map((k) => (
                    <b key={k}>
                      {k} · {b?.[k + "_status"] || "—"}
                    </b>
                  ))}
                </div>
              </section>
            </>
          )}
          {page === "Samples" && (
            <section>
              <div className="row">
                <h2>{rows.length} readings</h2>
                <a
                  download={id + ".csv"}
                  href={
                    "data:text/csv;charset=utf-8," +
                    encodeURIComponent(csv(rows))
                  }
                >
                  Export CSV
                </a>
              </div>
              <p>
                Charts show up to 50 recent readings in arrival order. Refresh
                history for the full record.
              </p>
              <div className="scroll">
                <table>
                  <tbody>
                    <tr>
                      {[
                        "Time",
                        "Source",
                        "Point",
                        "pH",
                        "ppm",
                        "NTU",
                        "°C",
                        "Image",
                      ].map((k) => (
                        <td key={k}>{k}</td>
                      ))}
                    </tr>
                    {rows.map((r) => (
                      <tr key={r.sample_id}>
                        <td>{new Date(r.timestamp).toLocaleString()}</td>
                        <td>{r.source}</td>
                        <td>{r.planned_sample_point_id || "—"}</td>
                        {Object.keys(metrics).map((k) => (
                          <td key={k}>{r[k]}</td>
                        ))}
                        <td>
                          <button
                            onClick={() => {
                              S(r.sample_id);
                              go("Vision");
                            }}
                          >
                            {r.detection_results
                              ? r.detection_results.detection_count + " hits"
                              : "Analyze"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {page === "Vision" && (
            <Vision
              rows={rows}
              selected={selected}
              choose={S}
              follow={!sample}
              surveyId={id}
              detector={detector}
              change={setDetector}
              cloud={cloud}
              active={active}
              busy={busy}
              save={saveVision}
            />
          )}
          {page === "Reports" && (
            <Report
              open={showPhoto}
              r={report}
              busy={busy}
              generate={(plan) =>
                run(async () => R(await request("reports/" + key, plan)))
              }
            />
          )}
          <p>
            Simulator values are synthetic. Older records may have unknown
            origin.{" "}
            {active
              ? `Active polling every ${x?.hosted ? 5 : 10} seconds while visible.`
              : "Automatic polling idle."}
          </p>
        </>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
