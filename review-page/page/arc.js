// Port of Worked/cache.hpp (ARC, three tuning modes) for the page's stepper.
// Lists are MRU first. Faithfulness is checked by ../difftest.mjs against trace_replay.
(function (root) {
  function makeARC(c, mode) {
    const L = { T1: [], T2: [], B1: [], B2: [] };
    let p = 0;
    const where = id => ['T1', 'T2', 'B1', 'B2'].find(k => L[k].includes(id));
    const drop = (k, id) => L[k].splice(L[k].indexOf(id), 1);
    const move = (id, to) => { drop(where(id), id); L[to].unshift(id); };
    function adjust(src) {
      if (mode === 'FixedZero') return null;
      const own = L[src].length, other = L[src === 'B1' ? 'B2' : 'B1'].length;
      const ratio = mode === 'Fractional' ? other / own : Math.floor(other / own);
      const step = Math.max(1, ratio);
      p = Math.min(c, Math.max(0, p + (src === 'B1' ? step : -step)));
      return { own, other, ratio, step };
    }
    function replace(fromB2) {
      const t1 = L.T1.length;
      if (t1 && (t1 > p || (fromB2 && t1 === p))) { const v = L.T1.at(-1); move(v, 'B1'); return { page: v, from: 'T1', to: 'B1' }; }
      const v = L.T2.at(-1); move(v, 'B2'); return { page: v, from: 'T2', to: 'B2' };
    }
    function access(id) {
      const part = where(id), ev = { id, part: part || 'new', hit: false, adjust: null, evict: null, dropped: null };
      if (part === 'T1' || part === 'T2') { move(id, 'T2'); ev.hit = true; }
      else if (part) { ev.adjust = adjust(part); ev.evict = replace(part === 'B2'); move(id, 'T2'); }
      else {
        const l1 = L.T1.length + L.B1.length, total = l1 + L.T2.length + L.B2.length;
        if (l1 === c) {
          if (L.T1.length < c) { ev.dropped = L.B1.pop(); ev.evict = replace(false); }
          else { ev.dropped = L.T1.pop(); }
        } else if (l1 < c && total >= c) {
          if (total === 2 * c) ev.dropped = L.B2.pop();
          ev.evict = replace(false);
        }
        L.T1.unshift(id);
      }
      ev.p = p;
      ev.lists = { T1: [...L.T1], T2: [...L.T2], B1: [...L.B1], B2: [...L.B2] };
      return ev;
    }
    return { access };
  }
  function makeLRU(c) {
    const items = [];
    return { access(id) {
      const i = items.indexOf(id), hit = i >= 0;
      if (hit) items.splice(i, 1); else if (items.length === c) items.pop();
      items.unshift(id);
      return { id, hit, lists: { LRU: [...items] } };
    } };
  }
  function run(trace, c, mode) {
    const cache = mode === 'LRU' ? makeLRU(c) : makeARC(c, mode);
    return trace.map(id => cache.access(id));
  }
  root.ARCLab = { makeARC, makeLRU, run };
})(typeof window !== 'undefined' ? window : globalThis);
