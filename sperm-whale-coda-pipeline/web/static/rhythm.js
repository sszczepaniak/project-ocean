// Component-wise median ICI (s), rounded to 0.1 ms, from DominicaCodas.csv.
// For listening, stretch each model to the same 1.6 s span.
export const atlas = [
  [
    "3R",
    [0.0597, 0.0765],
    "Trzy kliknięcia i dwie zbliżone przerwy.",
    "dswp-88",
  ],
  [
    "4R",
    [0.0679, 0.075, 0.0867],
    "Cztery uderzenia. Spróbuj przewidzieć ostatnie.",
    "dswp-69",
    "4R1",
  ],
  [
    "5R",
    [0.0936, 0.092, 0.074, 0.068],
    "Pięć dość równych kliknięć. Pod koniec nieco przyspieszają.",
    "dswp-87",
    "5R1",
  ],
  [
    "1+1+3",
    [0.381, 0.3627, 0.1788, 0.1684],
    "Dwa pojedyncze kliknięcia, po nich szybka trójka.",
    "dswp-8",
  ],
  [
    "2+3",
    [0.048, 0.211, 0.1916, 0.197],
    "Zacznij od szybkiej pary. Potem trzy wolniejsze kliknięcia.",
  ],
  [
    "6R",
    [0.2892, 0.29, 0.2844, 0.2858, 0.2925],
    "Sześć kliknięć. Przerwy są niemal identyczne.",
  ],
];
export function model(gaps) {
  const span = gaps.reduce((a, b) => a + b, 0);
  const times = [0.2];
  for (const gap of gaps) times.push(times.at(-1) + (1.6 * gap) / span);
  return times;
}
export function normalized(times) {
  const span = times.at(-1) - times[0];
  return times.slice(1).map((t, i) => (t - times[i]) / span);
}
// Overlap of duration-normalized intervals. Feedback on timing only.
export function score(reference, taps) {
  if (
    reference.length !== taps.length ||
    reference.length < 2 ||
    taps.at(-1) <= taps[0]
  )
    return 0;
  return Math.round(
    100 * intervalOverlap(normalized(reference), normalized(taps)),
  );
}

function intervalOverlap(a, b) {
  return a.reduce((sum, gap, i) => sum + Math.min(gap, b[i]), 0);
}
// Greedy chronological matching of two sorted lists with symmetric tolerance.
export function matches(reference, marks, tolerance) {
  let i = 0,
    j = 0,
    hits = 0;
  const sorted = [...marks].sort((a, b) => a - b);
  while (i < reference.length && j < sorted.length) {
    const delta = sorted[j] - reference[i];
    if (delta < -tolerance) j++;
    else if (delta > tolerance) i++;
    else {
      hits++;
      j++;
      i++;
    }
  }
  return hits;
}

// Rank using the full precision overlap. Only round for display.
export function nearestTrains(library, taps) {
  if (
    taps.length < 3 ||
    !taps.every((t, i) => Number.isFinite(t) && (!i || t > taps[i - 1]))
  )
    return [];
  const wanted = normalized(taps);
  return library
    .flatMap((meta) =>
      (meta.trains || [])
        .filter((ts) => ts.length === taps.length)
        .map((times) => {
          const overlap = intervalOverlap(normalized(times), wanted);
          return { meta, times, overlap };
        }),
    )
    .sort((a, b) => b.overlap - a.overlap);
}
