const pending = new Map();
export function request(path, body) {
  if (!body && pending.has(path)) return pending.get(path);
  const form = body instanceof FormData;
  const task = fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    signal: AbortSignal.timeout(
      form || path.endsWith("/purge") || path.startsWith("reports") ? 110000 : 30000,
    ),
    headers: {
      ...(body && !form ? { "Content-Type": "application/json" } : {}),
      "X-Station-Key": sessionStorage.station || "",
    },
    body: form ? body : JSON.stringify(body),
  })
    .then(async (r) => {
      const data = await r.json().catch(() => null);
      if (!r.ok) {
        const msg = data?.detail;
        throw new Error(
          r.status === 401
            ? "Open Station access and enter your station key to continue."
            : r.status === 429
            ? "Quota or rate limit reached. Wait before refreshing."
            : "HTTP " +
                r.status +
                " · " +
                (Array.isArray(msg)
                  ? msg.map((x) => x.msg).join(", ")
                  : msg || "Check FastAPI logs and Firestore usage."),
        );
      }
      if (!data) throw Error("Expected JSON from FastAPI. Check the proxy.");
      return data;
    })
    .finally(() => {
      if (!body) pending.delete(path);
    });
  if (!body) pending.set(path, task);
  return task;
}
export function progress(e, segments) {
  if (e?.status === "completed") return 100;
  if (!e?.total_waypoints) return 0;
  const offset = segments
    .slice(0, e.current_segment)
    .reduce((n, line) => n + line.length, 0);
  return Math.min(
    99,
    Math.round(
      (100 * (offset + e.current_waypoint)) /
        Math.max(1, e.total_waypoints - 1),
    ),
  );
}
export function csv(rows) {
  const keys = [
    "sample_id",
    "source",
    "frame_source",
    "run_id",
    "planned_sample_point_id",
    "timestamp",
    "latitude",
    "longitude",
    "ph",
    "tds",
    "turbidity",
    "temperature",
    "detection_count",
  ];
  return [
    keys.join(","),
    ...rows.map((r) =>
      keys
        .map((k) => {
          const v =
            k === "detection_count"
              ? r.detection_results?.detection_count
              : r[k];
          return (
            '"' +
            (typeof v === "string" && /^[=+@-]/.test(v) ? "'" : "") +
            String(v ?? "").replaceAll('"', '""') +
            '"'
          );
        })
        .join(","),
    ),
  ].join("\r\n");
}
