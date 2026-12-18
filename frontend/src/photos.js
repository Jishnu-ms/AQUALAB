// Images travel through the station's authenticated API. Never persist image
// content, credentials, or storage links in browser storage.
export async function fetchPhoto(
  sid,
  sampleId,
  revision,
  original = false,
  signal,
) {
  const path = [sid, sampleId, revision].map(encodeURIComponent).join("/");
  const res = await fetch(
    "/api/detections/preview/" + path + (original ? "?original=true" : ""),
    {
      cache: "no-store",
      signal: signal ?? AbortSignal.timeout(30000),
      headers: { "X-Station-Key": sessionStorage.station || "" },
    },
  );
  if (res.status === 204)
    throw Error("No matching photo. Refresh history if this sample changed.");
  if (res.status !== 200)
    throw Error(
      (await res.json().catch(() => null))?.detail ||
        "Photo service unavailable.",
    );
  return res.blob();
}

// Render a full-frame thumbnail without stretching, cropping or retaining EXIF.
export async function plate(sid, d, annotated = true) {
  const photo = await fetchPhoto(sid, d.sample_id, d.analysis_id);
  const bitmap = await createImageBitmap(photo, {
    imageOrientation: "from-image",
  });
  try {
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 406;
    const g = canvas.getContext("2d");
    g.fillStyle = "#092a38";
    g.fillRect(0, 0, 640, 406);
    const f = Math.min(
      canvas.width / bitmap.width,
      canvas.height / bitmap.height,
    );
    const w = bitmap.width * f,
      h = bitmap.height * f,
      l = (canvas.width - w) / 2,
      t = (canvas.height - h) / 2;
    g.drawImage(bitmap, l, t, w, h);
    if (annotated && d.width && d.height)
      for (const obj of d.detections) {
        if (obj.xyxy?.length !== 4) continue;
        const [x1, y1, x2, y2] = obj.xyxy;
        const rect = [
          l + (x1 * w) / d.width,
          t + (y1 * h) / d.height,
          ((x2 - x1) * w) / d.width,
          ((y2 - y1) * h) / d.height,
        ];
        g.strokeStyle = "#062835";
        g.lineWidth = 5;
        g.strokeRect(...rect);
        g.strokeStyle = "#ffcf51";
        g.lineWidth = 2.7;
        g.strokeRect(...rect);
      }
    return canvas.toDataURL("image/jpeg", 0.82);
  } finally {
    bitmap.close();
  }
}
