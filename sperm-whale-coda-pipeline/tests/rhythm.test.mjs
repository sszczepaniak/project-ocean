import { test } from "node:test";
import assert from "node:assert/strict";
import {
  model,
  atlas,
  score,
  matches,
  nearestTrains,
} from "../web/static/rhythm.js";

test("Normalized intervals allow a slower tempo or a late start", () => {
  const times = [0.502, 0.859, 1.202, 1.351, 1.527];
  assert.equal(
    score(
      times,
      times.map((t) => 1000 + 7000 * t),
    ),
    100,
  );
  assert.ok(score(times, [0, 1, 2, 3, 4]) < 90);
  assert.equal(score(times, [0, 1, 2]), 0);
  assert.equal(score(times, [1, 1, 1, 1, 1]), 0);
});
test("Every marked click counts at most once and respects tolerance", () => {
  assert.equal(matches([1, 1.4], [1.41, 1.02, 1.01], 0.06), 2);
  assert.equal(matches([1, 1.1], [1.05], 0.06), 1);
  assert.equal(matches([1, 1.2], [1.11], 0.06), 0);
  assert.equal(matches([], [], 0.06), 0);
});
test("The six models have comparable duration and ordered peaks", () => {
  assert.equal(atlas.length, 6);
  for (const [name, gaps] of atlas) {
    const times = model(gaps);
    assert.equal(times.length, name.includes("+") ? 5 : parseInt(name));
    assert.ok(Math.abs(times.at(-1) - 1.8) < 1e-6);
    assert.ok(times.slice(1).every((t, i) => t > times[i]));
  }
});

import { topicFor } from "../web/static/talk.js";
test("Rank only equal click counts and preserve timing before rounding", () => {
  const library = [
    {
      id: "a",
      trains: [
        [1, 2, 3],
        [2, 3, 4, 5.01],
      ],
    },
    { id: "b", trains: [[8, 10, 12, 14]] },
  ];
  const ranked = nearestTrains(library, [10, 20, 30, 40]);
  assert.deepEqual(
    ranked.map((r) => r.meta.id),
    ["b", "a"],
  );
  assert.equal(ranked[0].overlap, 1);
  assert.equal(Math.round(ranked[1].overlap * 100), 100);
  assert.deepEqual(nearestTrains(library, [1, 1, 1]), []);
  assert.deepEqual(nearestTrains(library, [1, 2, 3, 4, 5]), []);
  assert.deepEqual(nearestTrains([], [1, 2, 3]), []);
});
test("Mira recognizes Polish topics, handles missing accents and has a fallback", () => {
  for (const [text, key] of [
    ["W jaki sposób widzisz w ciemności?", "dark"],
    ["Jak masz na imię?", "name"],
    ["Ile masz lat?", "age"],
    ["Co jesz?", "food"],
    ["O czym snisz?", "dream"],
    ["Co myślisz o ludziach?", "human"],
    ["Czy próbujesz nas rozszyfrować?", "contact"],
    ["Czy umiecie żartować?", "joke"],
    ["Jak się czujesz?", "hello"],
    ["xyz", undefined],
  ])
    assert.equal(topicFor(text), key, text);
});
