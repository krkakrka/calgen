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

  window.__sketch = function () {
    document.querySelectorAll("[data-sketch]").forEach((el) => {
      const f = draw[el.dataset.sketch];
      if (f) f(el);
    });
    window.__sketched = true;
  };
})();
