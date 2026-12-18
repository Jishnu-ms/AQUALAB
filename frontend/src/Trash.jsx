import { useRef, useState } from "react";
import { Trash2, Undo2 } from "lucide-react";
import { request } from "./api";
import "./trash.css";

function Confirmation({ item, count, permanent, disabled, finished }) {
  const dialog = useRef(null);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const id = item.survey_id;
  const title = permanent ? item.deleting ? "Finish deletion" : "Delete permanently" : "Delete survey";
  async function submit(e) {
    e.preventDefault();
    if (busy || disabled || (permanent && confirmation !== id)) return;
    setBusy(true);
    setError("");
    try {
      const result = await request("surveys/" + encodeURIComponent(id) + (permanent ? "/purge" : "/trash"),
        permanent ? {trash_id: item.trash_id, confirm: confirmation} : {});
      dialog.current.close();
      await finished(result);
    } catch (err) {
      setError(err.message + (permanent ? " Reload Trash before retrying." : ""));
    } finally {
      setBusy(false);
    }
  }
  return <>
    <button type="button" className="delete-trigger" disabled={disabled || busy}
      onClick={() => { setConfirmation(""); setError(""); dialog.current.showModal(); }}>
      <Trash2 size={16} /> {title}
    </button>
    <dialog ref={dialog} className="trash-dialog" aria-label={title}
      onCancel={e => { if (busy) e.preventDefault(); }}>
      <form onSubmit={submit}>
        <h2>{permanent ? "Permanently delete this survey?" : "Move this survey to Trash?"}</h2>
        <strong>{item.name}</strong>
        <code>{id}</code>
        {permanent ? <>
          <p>This removes all runs, readings, saved photos, detections, commands and route data for this survey. Once deletion starts, it cannot be undone.</p>
          <label>Type or paste the survey ID to confirm
            <input required autoComplete="off" value={confirmation} disabled={busy}
              onChange={e => setConfirmation(e.target.value)} />
          </label>
        </> : <p>All runs, {count} readings and linked photos will stay in Trash until you restore or permanently delete this survey.</p>}
        {error && <p role="alert">{error}</p>}
        <div className="row">
          <button type="button" disabled={busy} onClick={() => dialog.current.close()}>Cancel</button>
          <button type="submit" className="erase" disabled={busy || disabled || (permanent && confirmation !== id)}>
            {busy ? "Working…" : permanent ? title : "Move to Trash"}
          </button>
        </div>
      </form>
    </dialog>
  </>;
}

export function DeleteSurvey({survey, count, disabled, onTrash}) {
  return <Confirmation item={survey} count={count} disabled={disabled} finished={onTrash}/>;
}

export function Trash({ items, busy, reload }) {
  const [restoring, setRestoring] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  async function restore(item) {
    setRestoring(true);
    setError("");
    setNotice("");
    try {
      await request("surveys/" + encodeURIComponent(item.survey_id) + "/restore", {trash_id:item.trash_id});
      setNotice("Restored " + item.name + ". Select it from the survey list.");
      await reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setRestoring(false);
    }
  }
  return <section className="trash-list">
    <h2>Deleted surveys</h2>
    <p>Surveys stay here until you restore them or choose permanent deletion. Photos and readings still use storage.</p>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {!busy && !items.length && <p>Trash is empty.</p>}
    {items.map(item => <div className="row trash-row" key={item.trash_id}>
      <div>
        <strong>{item.name}</strong>
        <code>{item.survey_id}</code>
        <small>{item.deleting ? "Deletion started · Finish cleanup" : new Date(item.trashed_at).toLocaleString()}</small>
      </div>
      {!item.deleting && <button disabled={busy || restoring} onClick={() => restore(item)}><Undo2 size={16}/> Restore</button>}
      <Confirmation item={item} permanent disabled={busy || restoring}
        finished={async () => { setNotice("Deleted " + item.name + " permanently."); setError(""); await reload(); }} />
    </div>)}
  </section>;
}
