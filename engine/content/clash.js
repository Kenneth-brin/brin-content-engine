/* Which things on the page run into each other, measured on their real shapes all through the film. Added to a copy of
   the page by clash.py and run in the browser the HyperFrames check opens; it answers through the console.
   Two looks: every line of words against everything painted (covered, or a line drawn through it), and every pair of
   things that move on their own. It only measures; clash.py says what is a problem. */
(async () => {
  const send = (o) => {
    const s = btoa(unescape(encodeURIComponent(JSON.stringify(o)))), size = 3000, n = Math.ceil(s.length / size);
    for (let i = 0; i < n; i++) console.error(`CLASH ${i + 1}/${n} ${s.slice(i * size, (i + 1) * size)}`);
  };
  try {
    if (!document.querySelector("[data-composition-id]")) throw new Error("there is no film on this page");
    await document.fonts.ready;
    for (let i = 0; i < 200 && !(window.__player && window.__player.renderSeek); i++) await new Promise((r) => setTimeout(r, 50));
    const root = document.querySelector("[data-composition-id]"), tl = window.__timelines[root.dataset.compositionId];
    const D = +root.dataset.duration, W = +root.dataset.width, H = +root.dataset.height;
    const STEP = 0.1, BUDGET = 25000, SEEN = 0.35, CELL = 10, began = performance.now();
    // Clips are switched on and off by the player; without them the timeline itself is far quicker.
    const clips = root.querySelector(".clip:not(audio)");
    const seek = (t) => (clips ? window.__player.renderSeek(t) : tl.seek(t));
    const WORDS = "[data-text],[data-ui],[data-said],[data-label],[data-detail]";
    const css = document.createElement("style");
    const HIT = "*{pointer-events:auto !important}svg *{pointer-events:visiblePainted !important}";
    document.head.append(css);

    const alpha = (c) => { const m = /rgba?\(([^)]+)\)/.exec(c || ""); if (!m) return 0; const p = m[1].split(/[ ,/]+/); return p.length > 3 ? +p[3] : 1; };
    const fills = (s) => { // a soft gradient is light, not a thing
      const g = /url\(["']?#([^"')]+)/.exec(s.fill), from = g && document.getElementById(g[1]);
      if (from) return [...from.querySelectorAll("stop")].every((x) => +getComputedStyle(x).stopOpacity * alpha(getComputedStyle(x).stopColor) > 0.3);
      return s.fill !== "none" && alpha(s.fill) * +s.fillOpacity > 0.3;
    };
    const strokes = (s) => s.stroke !== "none" && alpha(s.stroke) * +s.strokeOpacity > 0.3 && parseFloat(s.strokeWidth) > 0;
    const paints = (e) => {
      const s = getComputedStyle(e), blur = /blur\((\d+)/.exec(s.filter);
      if (blur && +blur[1] >= 8) return false;
      if (e instanceof SVGElement) return e.tagName === "image" || e.tagName === "text" || (e instanceof SVGGeometryElement && (fills(s) || strokes(s)));
      if (["IMG", "CANVAS", "VIDEO"].includes(e.tagName)) return true;
      return /url\(/.test(s.backgroundImage) || (/linear-gradient/.test(s.backgroundImage) && !/rgba\([^)]*, 0\)|transparent/.test(s.backgroundImage)) || alpha(s.backgroundColor) > 0.3;
    };
    const lineOnly = (e) => e instanceof SVGGeometryElement && !fills(getComputedStyle(e)) && strokes(getComputedStyle(e));
    const shown = (e, memo) => {
      if (!e || e === root.parentElement) return 1;
      if (memo.has(e)) return memo.get(e);
      const s = getComputedStyle(e), v = s.display === "none" || s.visibility === "hidden" ? 0 : +s.opacity * shown(e.parentElement, memo);
      memo.set(e, v);
      return v;
    };
    const names = new Map(), wordy = (e) => e.matches(WORDS) || Boolean(e.querySelector(WORDS) && !e.querySelector("img,svg") && !paints(e));
    const name = (e) => {
      if (names.has(e)) return names.get(e);
      let s = e.id ? "#" + e.id : "";
      if (!s) {
        const up = e.parentElement.closest("[id]"), c = (e.getAttribute("class") || "").split(" ")[0];
        s = `${up && up !== root ? "#" + up.id + " " : ""}${e.tagName.toLowerCase()}${c ? "." + c : ""}:nth-child(${[...e.parentElement.children].indexOf(e) + 1})`;
      }
      const said = (e.textContent || "").trim().replace(/\s+/g, " ");
      if (said && wordy(e)) s += ` "${said.slice(0, 40)}"`;
      names.set(e, s);
      return s;
    };
    // The letters themselves, each with the element that holds them: a word slid out behind its line is not hit there.
    const letters = (e) => {
      const all = [], walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode()); ) {
        if (!n.data.trim()) continue;
        const r = document.createRange();
        r.selectNodeContents(n);
        for (const b of r.getClientRects()) if (b.width > 2 && b.height > 2) all.push({ e: n.parentElement, left: b.left, right: b.right, top: b.top + b.height * 0.22, bottom: b.bottom - b.height * 0.22 });
      }
      return all;
    };
    const size = (g) => g.reduce((n, q) => n + (q.right - q.left) * (q.bottom - q.top), 0);

    // ---- 1. every line of words, against everything that is painted
    css.textContent = HIT;
    const lines = [...root.querySelectorAll(WORDS)].filter((e) => !e.parentElement.closest(WORDS)), covered = new Map(), painted = new Map(), drawn = new Map();
    const isLine = (e) => { if (!drawn.has(e)) drawn.set(e, lineOnly(e)); return drawn.get(e); };
    const isPainted = (e) => { if (!painted.has(e)) painted.set(e, paints(e)); return painted.get(e); };
    for (let t = Math.min(0.5, D / 2); t < D && performance.now() - began < BUDGET * 0.4; t += 0.5) {
      seek(t);
      const memo = new Map();
      for (const w of lines) {
        if (shown(w, memo) < SEEN) continue;
        const g = letters(w).filter((q) => shown(q.e, memo) >= SEEN && q.right > 0 && q.left < W && q.bottom > 0 && q.top < H);
        let n = 0;
        const by = new Map();
        for (const q of g) {
          const step = Math.max(5, Math.min(14, (q.right - q.left) / 12));
          for (let x = q.left + step / 2; x < q.right; x += step) for (const y of [0.1, 0.3, 0.5, 0.7, 0.9].map((f) => q.top + (q.bottom - q.top) * f)) {
            const stack = document.elementsFromPoint(x, y), at = stack.indexOf(q.e);
            if (at < 0) continue; // clipped away, or off the picture
            n++;
            for (let z = 0; z < stack.length; z++) { // from the front to the back
              const e = stack[z];
              if (!isPainted(e) || shown(e, memo) < SEEN) continue;
              const behind = z > at, own = e === q.e || w.contains(e) || e.contains(w);
              if (behind && !isLine(e)) break; // what the words lie on hides whatever is further back
              if (!own) by.set(e, (by.get(e) || 0) + 1);
            }
          }
        }
        for (const [e, hits] of by) {
          const key = name(w) + "|" + name(e);
          if (!covered.has(key)) {
            const b = e.getBoundingClientRect(), k = w.getBoundingClientRect();
            const where = [Math.max(b.left, k.left, 0), Math.max(b.top, k.top, 0), Math.min(b.right, k.right, W), Math.min(b.bottom, k.bottom, H)].map(Math.round);
            covered.set(key, { words: name(w), by: name(e), thin: isLine(e) || Math.min(e.offsetWidth ?? b.width, e.offsetHeight ?? b.height) < 14, where, at: [] });
          }
          covered.get(key).at.push([+t.toFixed(2), +(hits / n).toFixed(2)]);
        }
      }
    }

    // ---- 2. the things that move on their own
    const units = new Set(lines), still = /^(opacity|autoAlpha|fill|stroke\w*|filter|duration|ease|delay|stagger|repeat|yoyo|startAt|overwrite|immediateRender|parent|data|id|on\w+)$/;
    for (const tw of tl.getChildren(true, true, false)) for (const e of tw.targets()) {
      if (!(e instanceof Element) || e === root || !root.contains(e)) continue;
      if (e instanceof SVGElement && (lineOnly(e) || Object.keys(tw.vars).every((k) => still.test(k)))) continue; // a drawn line, a lamp switched on
      units.add(e);
    }
    const times = [];
    for (let t = STEP / 2; t < D; t += STEP) times.push(+t.toFixed(2));
    const sizes = new Map();
    for (let i = 0; i < times.length; i += 5) {
      seek(times[i]);
      const memo = new Map();
      for (const e of units) {
        const b = e.getBoundingClientRect();
        if (b.width < 2 || b.height < 2 || b.right < 0 || b.left > W || b.bottom < 0 || b.top > H || shown(e, memo) < SEEN) continue;
        if (!sizes.has(e)) sizes.set(e, []);
        sizes.get(e).push((b.width * b.height) / (W * H));
      }
    }
    const middle = (a) => a.slice().sort((x, y) => x - y)[a.length >> 1];
    const place = (e) => !sizes.has(e) || middle(sizes.get(e)) > 0.4; // a scene, a camera, a sheet: not a thing
    const things = [...units].filter((e) => {
      if (place(e) || (!wordy(e) && Math.max(...sizes.get(e)) < 0.0012)) return false;
      for (let n = e.parentElement; n && n !== root; n = n.parentElement) if (units.has(n) && !place(n)) return false; // a part of one
      return true;
    });
    const set = new Set(things), text = new Set(things.filter(wordy)), owners = new Map(), index = new Map(things.map((e, i) => [e, i]));
    const ownerOf = (e) => {
      if (owners.has(e)) return owners.get(e);
      let r = null;
      for (let n = e; n && n !== root; n = n.parentElement) if (set.has(n)) { r = n; break; }
      owners.set(e, r);
      return r;
    };
    things.forEach(name);
    // Only what belongs to a thing answers from here on; scenery inside a drawing is taken away.
    for (const e of things) for (const n of [e, ...e.querySelectorAll("*")]) n.classList.add(n instanceof SVGElement && !(n instanceof SVGSVGElement) ? "clash-drawn" : "clash-box");
    for (const v of root.querySelectorAll("svg")) if (!ownerOf(v)) for (const n of v.querySelectorAll("*")) if (n instanceof SVGGraphicsElement && !ownerOf(n) && !n.querySelector(".clash-drawn") && !n.closest("defs,clipPath,mask,symbol,marker,pattern")) n.classList.add("clash-scenery");
    css.textContent = "*,svg *{pointer-events:none !important}.clash-box{pointer-events:auto !important}svg .clash-drawn{pointer-events:visiblePainted !important}.clash-scenery{display:none !important}";
    const painters = new Map(things.map((e) => [e, new Set(text.has(e) ? [] : [e, ...e.querySelectorAll("*")].filter(paints))]));

    // Coarse to fine, so when time runs out the whole film was still looked at.
    const order = [0, 2, 1, 3].flatMap((o) => times.map((t, i) => [t, i]).filter(([, i]) => i % 4 === o)), story = new Map();
    let done = 0;
    for (const [t, at] of order) {
      if (performance.now() - began > BUDGET) break;
      done++;
      seek(t);
      const memo = new Map(), on = [], spots = new Map(), solids = new Map();
      for (const e of things) {
        const b = e.getBoundingClientRect();
        if (b.width < 6 || b.height < 6 || b.right < 0 || b.left > W || b.bottom < 0 || b.top > H || shown(e, memo) < SEEN) continue;
        on.push([e, b, text.has(e) ? letters(e).filter((q) => shown(q.e, memo) >= SEEN) : null]);
      }
      const under = (x, y) => { const k = x * 4000 + y; if (!spots.has(k)) spots.set(k, document.elementsFromPoint(x, y).map((e) => [e, ownerOf(e)]).filter((p) => p[1])); return spots.get(k); };
      const solid = (e, o) => { if (!solids.has(e)) solids.set(e, painters.get(o).has(e) && shown(e, memo) >= SEEN); return solids.get(e); };
      const inside = (g, x, y) => g.filter((q) => x >= q.left && x <= q.right && y >= q.top && y <= q.bottom).map((q) => q.e);
      for (let i = 0; i < on.length; i++) for (let j = i + 1; j < on.length; j++) {
        const [a, ba, ga] = on[i], [b, bb, gb] = on[j];
        const l = Math.max(ba.left, bb.left, 0), r = Math.min(ba.right, bb.right, W), u = Math.max(ba.top, bb.top, 0), d = Math.min(ba.bottom, bb.bottom, H);
        let share = 0, front = 0;
        if (r - l > 3 && d - u > 3) {
          let hit = 0, over = 0;
          const step = CELL * Math.max(1, Math.round(Math.sqrt(((r - l) * (d - u)) / 64) / CELL));
          for (let x = Math.ceil(l / step) * step; x < r; x += step) for (let y = Math.ceil(u / step) * step; y < d; y += step) {
            const wa = ga && inside(ga, x, y), wb = gb && inside(gb, x, y);
            if ((wa && !wa.length) || (wb && !wb.length)) continue;
            let pa = -1, pb = -1;
            under(x, y).forEach(([e, o], z) => {
              if (o === a) { if (pa < 0 && (wa ? wa.includes(e) : solid(e, a))) pa = z; }
              else if (o === b && pb < 0 && (wb ? wb.includes(e) : solid(e, b))) pb = z;
            });
            if (pa >= 0 && pb >= 0) { hit++; if (pa < pb) over++; }
          }
          const area = (q, g) => (g ? size(g) : q.width * q.height);
          const least = ga && !gb ? area(ba, ga) : gb && !ga ? area(bb, gb) : Math.min(area(ba, ga), area(bb, gb));
          if (hit * step * step > 250) { share = Math.min(1, (hit * step * step) / Math.max(1, least)); front = over / hit; }
        }
        const k = index.get(a) + "|" + index.get(b);
        if (!story.has(k)) story.set(k, { a, b, at: [], met: false });
        const s = story.get(k);
        if (share >= 0.03) s.met = true;
        s.at.push([at, share, front, (ba.left + ba.right - bb.left - bb.right) / 2, (ba.top + ba.bottom - bb.top - bb.bottom) / 2, [l, u, r, d].map(Math.round)]);
      }
    }

    // ---- told as runs: from when to when, how much, who is in front, how far they slid, apart before and after
    const every = done >= times.length ? 1 : done >= times.length / 2 ? 2 : 4, pairs = [];
    for (const s of story.values()) {
      if (!s.met) continue;
      s.at.sort((x, y) => x[0] - y[0]);
      const runs = [];
      let run = null, last = null;
      for (const m of s.at) {
        const joined = last && m[0] - last[0] <= every * 1.5;
        if (m[1] >= 0.03) {
          if (!run || !joined) runs.push((run = { m: [], before: Boolean(joined && last[1] < 0.03), after: false }));
          run.m.push(m);
        } else { if (run && joined) run.after = true; run = null; }
        last = m;
      }
      pairs.push({ a: name(s.a), b: name(s.b), words: [text.has(s.a), text.has(s.b)], runs: runs.map((r) => {
        const sh = r.m.map((m) => m[1]), dx = r.m.map((m) => m[3]), dy = r.m.map((m) => m[4]), most = Math.max(...sh), top = r.m[sh.indexOf(most)], cut = (n) => +n.toFixed(2);
        return { from: times[r.m[0][0]], to: times[r.m[r.m.length - 1][0]], before: r.before, after: r.after, most: cut(most), first: cut(sh[0]), last: cut(sh[sh.length - 1]),
          peak: times[top[0]], where: top[5], seen: r.m.length, front: cut(r.m.reduce((n, m) => n + m[2], 0) / r.m.length), slid: Math.round(Math.hypot(Math.max(...dx) - Math.min(...dx), Math.max(...dy) - Math.min(...dy))) };
      }) });
    }
    send({ ms: Math.round(performance.now() - began), moments: done, of: times.length, every: every * STEP, things: things.map(name), covered: [...covered.values()], pairs });
    css.remove();
    seek(0);
  } catch (e) {
    send({ error: String((e && e.stack) || e) });
  }
})();
