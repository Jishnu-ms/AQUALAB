import test from "node:test";
import assert from "node:assert/strict";
import { csv, progress } from "./src/api.js";
test("status takes precedence over progress estimates", () => {
  assert.equal(progress({ status: "completed" }, []), 100);
  assert.equal(
    progress(
      {
        status: "running",
        current_segment: 1,
        current_waypoint: 0,
        total_waypoints: 4,
      },
      [
        [0, 1],
        [0, 1],
      ],
    ),
    67,
  );
});
test("CSV keeps source, point and zero detections", () => {
  const text = csv([
    {
      source: "simulator",
      planned_sample_point_id: "S1-1",
      detection_results: { detection_count: 0 },
    },
  ]);
  assert.match(text, /simulator/);
  assert.match(text, /S1-1/);
  assert.match(text, /"0"$/);
});

import { heatData } from "./src/heat.js";
const metrics = [
  { band: [6.5, 8.5] },
  { band: [0, 500] },
  { band: [0, 5] },
  { band: [20, 32] },
];
const sample = (id, lat, lon, values, objects) => ({
  sample_id: id,
  lat,
  lon,
  values,
  objects,
});
test("GPS grid preserves north, east, sensor denominators and zero detections", () => {
  const r = {
    metrics,
    details: [
      sample("a", 8.0001, 76, [7, 500, 5, 20], 0),
      sample("b", 8.0001, 76.0001, [9, 501, 5, 31], 2),
      sample("c", 8, 76, [7, null, null, null], null),
      sample("d", 8, 76.0001, [9, 501, 6, 33], 5),
      sample("e", 8.0001, 76.0001, [null, 499, null, null], 0),
      sample("f", null, 76.0001, [9, 501, 6, 33], 5),
    ],
  };
  const m = heatData(r);
  assert.deepEqual([...m.byId.values()], ["A1", "B1", "A2", "B2", "B1"]);
  assert.equal(m.skipped, 1);
  assert.equal(m.ranked[0].label, "100%");
  assert.equal(m.cells.find((c) => c.name === "B1").value, 40);
  assert.equal(heatData(r, 2).cells.find((c) => c.name === "B1").value, 100);
  const h = heatData(r, 1);
  assert.equal(h.cells.find((c) => c.name === "A2").value, null);
  assert.equal(h.cells.find((c) => c.name === "A1").value, 0);
  assert.equal(h.cells.find((c) => c.name === "B1").value, 1);
  assert.equal(h.ranked[0].name, "B2");
});
test("Repeated coordinates, sparse fields, missing GPS and no images", () => {
  assert.equal(heatData({ details: [], metrics }), null);
  const r = {
    details: [
      sample("a", 8, 76, [9, 200, 9, 26], null),
      sample("b", 8, 76, [null, 210, null, null], null),
    ],
    metrics,
  };
  const m = heatData(r);
  assert.equal(m.cells.length, 1);
  assert.equal(m.ranked[0].label, "40%");
  assert.equal(heatData(r, 1).ranked.length, 0);
});
