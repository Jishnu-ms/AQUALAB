import { useEffect, useState } from "react";
import { request } from "./api";
import "./assignment.css";

export function useAssignment(active, execution, visible) {
  const [choice, setChoice] = useState(() => sessionStorage.controller ?? "hosted");
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [revision, refresh] = useState(0);
  const id = active ? (execution?.hosted ? "hosted" : execution?.device_id || "") : choice;
  const hosted = id === "hosted";
  const [speed, setSpeed] = useState(2);
  const path = "station/devices/" + id;
  function select(value) {
    sessionStorage.controller = value;
    setChoice(value);
  }
  useEffect(() => {
    if (!visible || !id || id === "hosted") return;
    let cancelled = false, timer;
    async function update() {
      if (cancelled) return;
      if (!document.hidden) {
        try {
          const result = await request(path);
          if (cancelled) return;
          setInfo(result);
          setError("");
        } catch (err) {
          if (!cancelled) {
            setError(err.message);
            setInfo(null);
          }
          return;
        }
      }
      timer = setTimeout(update, 7000);
    }
    setInfo(null);
    setError("");
    update();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [visible, id, revision, path, execution?.run_id, execution?.status]);

  const device = info?.device_id === id ? info : null;
  const acknowledged = device?.run_id === execution?.run_id && device?.acknowledged;
  return {
    device, select, id, path, error, hosted, speed, setSpeed, refresh: () => refresh(n => n + 1),
    ready: hosted || !id || (device?.online && device.status === "idle"),
    confirmed: (hosted && !execution?.interrupted) || !id || (acknowledged && device.status === execution?.status && device.online),
  };
}

export default function Assignment({ controller, active, busy, execution, frameCount, pointCount }) {
  const { device, select, id, path, error, refresh } = controller;
  const [key, setKey] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  async function pair() {
    if (device.paired && !window.confirm(
      "Replace the key for " + id + "? The old key will stop working. First confirm the controller is physically stopped."
    )) return;
    setSaving(true);
    setMessage("");
    try {
      const result = await request(path + "/pair", { rotate: device.paired });
      setKey(result.device_key);
      refresh();
    } catch (err) {
      setMessage(err.message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="assignment">
      <label>Mission controller
        <select value={id} disabled={active || busy || saving || !!key}
          onChange={e => select(e.target.value)}>
          <option value="hosted">Hosted simulator</option>
          <option value="">Simulator · manual ID</option>
          <option value="sim-01">Simulator · automatic</option>
          <option value="boat-01">Real boat · automatic</option>
        </select>
      </label>
      {controller.hosted ? <>
        <div className="device-line">
          <b>Speed</b>
          <select aria-label="Simulation speed" style={{width:"auto", margin:0}} disabled={active || busy}
            value={active ? execution?.speed_mps : controller.speed}
            onChange={e => controller.setSpeed(Number(e.target.value))}>
            {[0.5, 1, 2, 5, 10].map(n => <option key={n} value={n}>{n} m/s</option>)}
          </select>
        </div>
        <small>Simulated GPS and sensors · One example photo per point. Uses the selected detector and saves results.</small>
        {pointCount > frameCount ?
          <small role="alert">{pointCount} points exceed the {frameCount} available photos. Increase route spacing.</small> :
          <small>{pointCount} of {frameCount} photos · No terminal or device key needed.</small>}
        {active && <small>Keep the station visible during this run.</small>}
      </> : !id ? <small>Use the existing --survey-id command.</small> : <>
        <div aria-live="polite" className="device-line">
          <b>{id}</b>
          <span className={device?.online ? "connected" : ""}>
            {!device ? error ? "Unavailable" : "Checking…" :
              !device.paired ? "Not paired" : device.online ? "Online" : "Offline"}
          </span>
        </div>
        {error && <small>{error} <button onClick={refresh}>Retry</button></small>}
        {device?.paired && <>
          <small>
            {device.status === "stopping" ? "Waiting for stop confirmation" :
             device.status === "expired" ? "Start expired. Stop and restart." :
             device.status === "assigned" ? "Waiting for start confirmation" :
             device.command && !device.acknowledged ? "Waiting for " + device.command + " confirmation" :
             device.status === "idle" ? "Idle" : "Confirmed · " + device.status}
            {device.survey_id && <code> · {device.survey_id}</code>}
          </small>
          <small>
            {device.last_seen ? "Last contact " + new Date(device.last_seen).toLocaleTimeString() :
              "Waiting for the first heartbeat"}
            {device.battery_percentage != null && " · " + device.battery_percentage + "%"}
            {device.gps_status && " · GPS " + device.gps_status}
          </small>
        </>}
        {device && !active && !key && ["idle", "stopping"].includes(device.status) &&
          <button className="pair-control" disabled={saving || busy} onClick={pair}>
            {device.paired ? "Replace device key" : "Create device key"}
          </button>}
        {key && <div className="pair-secret">
          <small>Save this {id} key privately. It is shown once. Closing or leaving this view hides it.</small>
          <input aria-label="One-time device key" readOnly type="password" value={key}
            onFocus={e => e.target.select()}/>
          <div className="row">
            <button onClick={async () => {
              try { await navigator.clipboard.writeText(key); setMessage("Copied"); }
              catch { setMessage("Select the field and copy the key manually."); }
            }}>Copy</button>
            <button onClick={() => { setKey(""); setMessage(""); }}>Done</button>
          </div>
        </div>}
        {message && <small>{message}</small>}
        {id === "sim-01" && !active && <small>Run the simulator with --auto once. Leave it running between surveys.</small>}
      </>}
    </div>
  );
}
