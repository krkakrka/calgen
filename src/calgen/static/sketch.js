// Hand-drawn ("sketch") outlines with rough.js, drawn after layout.
// Any element with data-sketch="<kind>" gets an inline SVG child sized to its box:
//   box     – wobbly rectangle outline (on top)
//   circle  – wobbly circle outline (on top)
//   badge   – filled wobbly circle behind the content (data-fill = colour)
//   tag     – filled wobbly rectangle behind the content (data-fill = colour)
//   grid    – calendar grid lines, computed from the element's child cells
//   dash-h / dash-v – dashed hand-drawn separator through the middle of the element
// Units: CSS px (1 mm = 3.7795 px). Deterministic: every shape gets a fixed seed.
(function () {
  const MM = 96 / 25.4;
  const INK = "#1b1b1b";
  let seed = 1;
  const next = () => (seed = (seed * 9301 + 49297) % 233280) || 1;

  function svgFor(el, behind) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const w = el.offsetWidth, h = el.offsetHeight;
    svg.setAttribute("width", w + 40);
    svg.setAttribute("height", h + 40);
    svg.setAttribute("viewBox", `-20 -20 ${w + 40} ${h + 40}`);
    svg.style.cssText = `position:absolute;left:-20px;top:-20px;overflow:visible;pointer-events:none;z-index:${behind ? -1 : 2}`;
    if (getComputedStyle(el).position === "static") el.style.position = "relative";
    if (behind) el.style.isolation = "isolate";
    el.appendChild(svg);
    return { svg, rc: rough.svg(svg), w, h };
  }

  const opt = (o) => Object.assign({ stroke: INK, strokeWidth: 0.7 * MM, roughness: 1.3, bowing: 1.2, seed: next() }, o);

  const draw = {
    box(el) {
      const { svg, rc, w, h } = svgFor(el, false);
      svg.appendChild(rc.rectangle(0, 0, w, h, opt({ strokeWidth: (+el.dataset.width || 0.7) * MM })));
    },
    circle(el) {
      const { svg, rc, w, h } = svgFor(el, false);
      svg.appendChild(rc.ellipse(w / 2, h / 2, w, h, opt({ strokeWidth: (+el.dataset.width || 0.8) * MM })));
    },
    badge(el) {
      const { svg, rc, w, h } = svgFor(el, true);
      svg.appendChild(rc.ellipse(w / 2, h / 2, w * 1.05, h * 1.05,
        opt({ fill: el.dataset.fill || "#e63946", fillStyle: "solid", strokeWidth: 0.5 * MM })));
    },
    tag(el) {
      const { svg, rc, w, h } = svgFor(el, true);
      svg.appendChild(rc.rectangle(0, 0, w, h,
        opt({ fill: el.dataset.fill || "#ffd166", fillStyle: el.dataset.style || "solid",
              hachureGap: 1.2 * MM, fillWeight: 0.35 * MM, strokeWidth: 0.5 * MM, roughness: 1.1 })));
    },
    grid(el) {
      const { svg, rc, w, h } = svgFor(el, false);
      const base = el.getBoundingClientRect();
      const cells = [...el.children].filter((c) => c.tagName !== "svg");
      const xs = new Set(), ys = new Set();
      for (const c of cells) {
        const r = c.getBoundingClientRect();
        xs.add(Math.round(r.left - base.left)); ys.add(Math.round(r.top - base.top));
      }
      xs.add(Math.round(w)); ys.add(Math.round(h));
      const sw = (+el.dataset.width || 0.8) * MM;
      for (const x of xs) svg.appendChild(rc.line(x, 0, x, h, opt({ strokeWidth: sw, roughness: 1.1 })));
      for (const y of ys) svg.appendChild(rc.line(0, y, w, y, opt({ strokeWidth: sw, roughness: 1.1 })));
    },
    "dash-h"(el) {
      const { svg, rc, w, h } = svgFor(el, false);
      svg.appendChild(rc.line(0, h / 2, w, h / 2, opt({ strokeWidth: 0.6 * MM, strokeLineDash: [4 * MM, 3 * MM] })));
    },
    "dash-v"(el) {
      const { svg, rc, w, h } = svgFor(el, false);
      svg.appendChild(rc.line(w / 2, 0, w / 2, h, opt({ strokeWidth: 0.6 * MM, strokeLineDash: [4 * MM, 3 * MM] })));
    },
  };

  // Hand-drawn curved arrows: from every element with data-arrow-to="<id>" (a sidebar portrait)
  // to the element with that id (the name tag in the calendar cell). Drawn on one overlay per page.
  function arrows(page) {
    const froms = page.querySelectorAll("[data-arrow-to]");
    if (!froms.length) return;
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const pr = page.getBoundingClientRect();
    svg.setAttribute("width", pr.width); svg.setAttribute("height", pr.height);
    svg.style.cssText = "position:absolute;left:0;top:0;overflow:visible;pointer-events:none;z-index:4;opacity:0.2";
    page.appendChild(svg);
    const rc = rough.svg(svg);
    froms.forEach((el, i) => {
      const to = page.querySelector("#" + CSS.escape(el.dataset.arrowTo));
      if (!to) return;
      const a = el.getBoundingClientRect(), b = to.getBoundingClientRect();
      // start: left edge of the portrait; end: just right of the tag in the cell
      const sx = a.left - pr.left - 1 * MM, sy = a.top - pr.top + a.height / 2;
      const ex = b.right - pr.left + 2 * MM, ey = b.top - pr.top + b.height / 2;
      // bow the curve up or down (alternating) so neighbouring arrows don't sit on top of each other
      const bow = (i % 2 ? 1 : -1) * Math.min(40 * MM, Math.abs(sx - ex) * 0.18 + 6 * MM);
      const mx = (sx + ex) / 2, my = (sy + ey) / 2 + bow;
      const o = opt({ strokeWidth: 0.7 * MM, roughness: 0.9, bowing: 0.5 });
      svg.appendChild(rc.curve([[sx, sy], [sx - (sx - mx) * 0.55, sy + (my - sy) * 0.8], [mx, my],
                                [ex + (mx - ex) * 0.45, ey + (my - ey) * 0.6], [ex, ey]], o));
      // arrowhead along the final direction of the curve
      const ang = Math.atan2(ey - (ey + (my - ey) * 0.6), ex - (ex + (mx - ex) * 0.45));
      const L = 4.5 * MM;
      for (const d of [2.6, -2.6]) {
        svg.appendChild(rc.line(ex, ey, ex + Math.cos(ang + d) * L, ey + Math.sin(ang + d) * L,
          opt({ strokeWidth: 0.7 * MM, roughness: 0.6 })));
      }
    });
  }

  window.__sketch = function () {
    document.querySelectorAll("[data-sketch]").forEach((el) => {
      const f = draw[el.dataset.sketch];
      if (f) f(el);
    });
    document.querySelectorAll(".page").forEach(arrows);
    window.__sketched = true;
  };
})();
