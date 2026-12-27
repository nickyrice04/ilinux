// SPDX-License-Identifier: MIT
// Shared harness for the webapps test pages. Each page calls run(async () => {...}).
// Results go to window.__result (read by runner/trial.py over the DevTools pipe)
// and to <pre id="result">. Pages load only local files: no network, no storage,
// no camera or microphone, no user data.
'use strict';

const T = {
  schema: 'webapps-page/1',
  page: location.pathname.split('/').pop().replace(/\.html$/, ''),
  mode: new URLSearchParams(location.search).get('mode') || 'manual',
  ua: navigator.userAgent,
  available: {},
  checks: [],
  metrics: {},
  notes: [],
};
const t0 = performance.now();

function check(name, pass, detail) {
  T.checks.push({name, pass: !!pass, detail: detail === undefined ? '' : String(detail).slice(0, 240)});
  return !!pass;
}
function note(s) { T.notes.push(String(s).slice(0, 240)); }
function metric(k, v) { T.metrics[k] = v; }
const r1 = (x) => Math.round(x * 10) / 10;

function stats(xs) {
  if (!xs.length) return {n: 0};
  const s = [...xs].sort((a, b) => a - b);
  const q = (p) => s[Math.min(s.length - 1, Math.floor(p * (s.length - 1) + 0.5))];
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  return {n: xs.length, min: r1(s[0]), median: r1(q(0.5)), p95: r1(q(0.95)), max: r1(s[s.length - 1]), mean: r1(mean)};
}

// Frame pacing: a frame interval longer than 1.5x the median is a jank.
function pacing(intervals) {
  const st = stats(intervals);
  if (!st.n) return st;
  const janks = intervals.filter((x) => x > 1.5 * st.median).length;
  return {...st, janks, jank_pct: r1((100 * janks) / intervals.length)};
}

// Runs `work(i)` once per animation frame for n frames; returns pacing of the
// rAF intervals and of the time spent inside work().
async function rafLoop(n, work) {
  const intervals = [], busy = [];
  let last = null;
  await new Promise((resolve, reject) => {
    let i = 0;
    function tick(ts) {
      try {
        if (last !== null) intervals.push(ts - last);
        last = ts;
        const b = performance.now();
        work(i);
        busy.push(performance.now() - b);
        if (++i >= n) resolve(); else requestAnimationFrame(tick);
      } catch (e) { reject(e); }
    }
    requestAnimationFrame(tick);
  });
  return {intervals: pacing(intervals), work_ms: stats(busy)};
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function withTimeout(p, ms, what) {
  return Promise.race([p, sleep(ms).then(() => { throw new Error(`timeout: ${what}`); })]);
}

// The synthetic clip: rows 0-63 hold bit k of the frame index in 32-px block k
// (white = 1), rows 80-143 red, green, blue, white patches of 64 px. Works on
// ImageData of any size by scaling the sample points.
function readFrame(img) {
  const sx = img.width / 256, sy = img.height / 144;
  const px = (x, y) => {
    const o = (Math.floor(y * sy) * img.width + Math.floor(x * sx)) * 4;
    return [img.data[o], img.data[o + 1], img.data[o + 2]];
  };
  let index = 0;
  for (let k = 0; k < 8; k++) if (px(32 * k + 16, 32)[1] > 128) index |= 1 << k;
  const want = [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]];
  let colorErr = 0;
  [32, 96, 160, 224].forEach((x, i) => {
    const got = px(x, 112);
    for (let c = 0; c < 3; c++) colorErr = Math.max(colorErr, Math.abs(got[c] - want[i][c]));
  });
  return {index, colorErr};
}

function finish() {
  T.elapsed_ms = Math.round(performance.now() - t0);
  T.passed = T.checks.filter((c) => c.pass).length;
  T.failed = T.checks.filter((c) => !c.pass).length;
  window.__result = T;
  const out = document.getElementById('result');
  if (out) out.textContent = JSON.stringify(T, null, 1);
  document.title = T.failed ? 'FAIL' : 'PASS';
}

let finished = false;
function done() { if (!finished) { finished = true; finish(); } }
window.addEventListener('error', (e) => { check('no uncaught error', false, e.message); done(); });
window.addEventListener('unhandledrejection', (e) => {
  check('no unhandled rejection', false, (e.reason && (e.reason.message || e.reason)) || 'rejection');
  done();
});

function run(fn) {
  window.addEventListener('load', () => {
    fn().catch((e) => check('page ran to the end', false, (e && (e.message || e)) || 'error')).finally(done);
  });
}
