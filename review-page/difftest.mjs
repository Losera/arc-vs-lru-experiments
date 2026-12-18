// Differential test: page/arc.js vs the real Worked/cache.hpp, request by request.
// usage: node difftest.mjs <state_dump binary> <fixture.lis>
// Compares hit/miss, p and all four ARC lists (T1, T2, B1, B2; the LRU list for LRU)
// after every request, for LRU, Integer, Fractional and FixedZero, on the fixture plus
// seeded random traces. Exit 1 on the first disagreement.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('./page/arc.js');
const { run } = globalThis.ARCLab;

const [bin, fixture] = process.argv.slice(2);
const modes = ['LRU', 'Integer', 'Fractional', 'FixedZero'];

function cpp(trace, c, mode) {
  const out = execFileSync(bin, [String(c), mode], { input: trace.join('\n') + '\n', encoding: 'utf8' });
  return out.trim().split('\n').map(line => {
    const [head, ...rest] = line.split('|');
    const [hit, p, ...t1] = head.trim().split(/\s+/);
    const lists = [t1, ...rest.map(s => (s.trim() ? s.trim().split(/\s+/) : []))].map(l => l.map(Number));
    return { hit: hit === '1', p, lists };
  });
}
const jsLists = (e, mode) => (mode === 'LRU' ? [e.lists.LRU] : ['T1', 'T2', 'B1', 'B2'].map(k => e.lists[k]));

// mulberry32: exact 32-bit arithmetic, reproducible across runs
let s = 7;
const rand = n => { s |= 0; s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return (((t ^ (t >>> 14)) >>> 0) % n); };

const cases = [{ name: 'fixture', c: 6, trace: readFileSync(fixture, 'utf8').trim().split('\n').map(l => +l.split(' ')[0]) }];
// Uniform traces, plus hot-set traces with scans: these reach B2 matches while |T1| == p,
// which is where the replacement tie rule decides the victim.
for (let k = 0; k < 600; k++) {
  const c = 1 + rand(8), u = c + 1 + rand(3 * c), n = 20 + rand(400);
  const hot = 1 + rand(c + 2), scan = c + rand(4 * c);
  const trace = Array.from({ length: n }, () => (k % 2 ? rand(u) : rand(4) ? rand(hot) : hot + rand(scan)));
  cases.push({ name: `random${k}`, c, trace });
}

let checked = 0;
for (const cs of cases) for (const mode of modes) {
  const ref = cpp(cs.trace, cs.c, mode), js = run(cs.trace, cs.c, mode);
  js.forEach((e, i) => {
    const r = ref[i], a = JSON.stringify(r.lists), b = JSON.stringify(jsLists(e, mode));
    const pOk = mode === 'LRU' || Math.abs(+r.p - e.p) < 1e-9;
    if (r.hit !== e.hit || !pOk || a !== b) {
      console.error(`MISMATCH ${cs.name} c=${cs.c} ${mode} request ${i} id=${cs.trace[i]}\n cpp hit=${r.hit} p=${r.p} ${a}\n js  hit=${e.hit} p=${e.p} ${b}`);
      process.exit(1);
    }
    checked++;
  });
}
console.log(`PASS: ${cases.length} traces x ${modes.length} policies, ${checked} steps; hit, p and every list identical to cache.hpp`);
