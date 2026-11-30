// Doodle library: simple cartoon shapes drawn with rough.js in a hand-drawn ink style.
// Every doodle is drawn around (0, 0) at roughly 40 mm size; months.js places, rotates and scales it.
// Units are millimetres (the page SVG has viewBox 0 0 420 594).
//
// Add a doodle: DOODLES.name = (d) => { d.ellipse(...); d.line(...); ... }
// where `d` wraps rough.js with the current style (see `pen` in make()).

const INK = "#1b1b1b";
const C = {
  yellow: "#ffd166", orange: "#ff9f43", red: "#e63946", pink: "#ff8fab", blue: "#74b9ff",
  sky: "#a5d8ff", green: "#6ab04c", leaf: "#8bc34a", brown: "#b07d4f", white: "#ffffff",
  purple: "#b197fc", grey: "#ced4da",
};

function fill(color, style = "hachure") {
  return { fill: color, fillStyle: style, hachureGap: 1.6, fillWeight: 0.45, hachureAngle: -41 };
}

const DOODLES = {
  bee(d) {
    d.ellipse(-6, -11, 16, 20, fill(C.sky, "solid"), { rot: -25 });      // wings
    d.ellipse(5, -12, 14, 18, fill(C.sky, "solid"), { rot: 20 });
    d.ellipse(0, 0, 34, 22, fill(C.yellow, "solid"));                      // body
    for (const x of [-6, 1, 8]) d.path(`M ${x} -10 Q ${x + 3} 0 ${x} 10`, { strokeWidth: 1.6 });
    d.polygon([[-17, 0], [-23, -2], [-17, 3]], fill(INK, "solid"));      // sting
    d.circle(12, -3, 2.4, fill(INK, "solid"));                            // eye
    d.path("M 14 -9 Q 17 -17 21 -18", {}); d.path("M 11 -10 Q 12 -18 15 -21", {});
  },
  flower(d) {
    d.path("M 0 4 Q -3 26 2 44", { strokeWidth: 1.2 });
    d.ellipse(-7, 28, 12, 6, fill(C.green), { rot: -30 });
    for (let i = 0; i < 6; i++) {
      const a = (i * Math.PI) / 3;
      d.ellipse(Math.cos(a) * 9, Math.sin(a) * 9, 13, 9, fill(C.pink, "solid"), { rot: (i * 60) });
    }
    d.circle(0, 0, 11, fill(C.yellow, "solid"));
  },
  tulip(d) {
    d.path("M 0 6 Q 2 24 0 40", { strokeWidth: 1.2 });
    d.ellipse(6, 26, 14, 6, fill(C.green), { rot: -35 });
    d.path("M -10 -8 L -10 4 Q 0 14 10 4 L 10 -8 L 5 -2 L 0 -10 L -5 -2 Z", fill(C.red, "solid"));
  },
  sun(d) {
    for (let i = 0; i < 10; i++) {
      const a = (i * Math.PI) / 5;
      d.line(Math.cos(a) * 15, Math.sin(a) * 15, Math.cos(a) * 23, Math.sin(a) * 23, { strokeWidth: 1.2 });
    }
    d.circle(0, 0, 24, fill(C.yellow, "solid"));
    d.circle(-4, -2, 2, fill(INK, "solid")); d.circle(4, -2, 2, fill(INK, "solid"));
    d.path("M -5 4 Q 0 9 5 4", {});
  },
  cloud(d) {
    d.path("M -22 6 Q -26 -4 -14 -6 Q -12 -16 0 -14 Q 8 -22 16 -12 Q 26 -12 24 0 Q 28 8 18 10 L -16 10 Q -24 10 -22 6 Z",
      fill(C.white, "solid"));
  },
  raindrop(d) {
    d.path("M 0 -8 Q 6 2 4 5 Q 0 9 -4 5 Q -6 2 0 -8 Z", fill(C.blue, "solid"));
  },
  snowflake(d) {
    for (let i = 0; i < 3; i++) {
      const a = (i * Math.PI) / 3;
      const x = Math.cos(a) * 12, y = Math.sin(a) * 12;
      d.line(-x, -y, x, y, { strokeWidth: 1.1 });
      for (const s of [1, -1]) {
        const bx = s * x * 0.6, by = s * y * 0.6;
        d.line(bx, by, bx + Math.cos(a + s * 0.9 + Math.PI / 2) * 3, by + Math.sin(a + s * 0.9 + Math.PI / 2) * 3, {});
      }
    }
  },
  snowman(d) {
    d.circle(0, 14, 26, fill(C.white, "solid"));
    d.circle(0, -6, 18, fill(C.white, "solid"));
    d.circle(-3, -8, 1.8, fill(INK, "solid")); d.circle(3, -8, 1.8, fill(INK, "solid"));
    d.polygon([[0, -5], [9, -3], [0, -2]], fill(C.orange, "solid"));
    d.rectangle(-8, -22, 16, 6, fill(INK, "solid")); d.rectangle(-5, -30, 10, 9, fill(INK, "solid"));
    d.path("M -9 2 Q 0 5 9 2 L 10 6 Q 0 9 -10 6 Z", fill(C.red, "solid"));
    d.line(-12, 10, -24, 2, {}); d.line(12, 10, 24, 3, {});
  },
  heart(d) {
    d.path("M 0 10 Q -16 0 -12 -8 Q -8 -14 0 -6 Q 8 -14 12 -8 Q 16 0 0 10 Z", fill(C.red, "solid"));
  },
  egg(d, o) {
    d.ellipse(0, 0, 18, 24, fill(o.color || C.purple, "solid"));
    d.linearPath([[-8, -1], [-5, -4], [-2, -1], [1, -4], [4, -1], [7, -4], [9, -1]], { strokeWidth: 1 });
    d.linearPath([[-8, 5], [-4, 3], [0, 5], [4, 3], [8, 5]], { strokeWidth: 1 });
  },
  butterfly(d) {
    d.ellipse(-8, -6, 16, 14, fill(C.orange, "solid"), { rot: -20 });
    d.ellipse(8, -6, 16, 14, fill(C.orange, "solid"), { rot: 20 });
    d.ellipse(-6, 6, 11, 10, fill(C.yellow, "solid")); d.ellipse(6, 6, 11, 10, fill(C.yellow, "solid"));
    d.ellipse(0, 0, 4, 20, fill(INK, "solid"));
    d.path("M 0 -10 Q -3 -16 -6 -17", {}); d.path("M 0 -10 Q 3 -16 6 -17", {});
  },
  umbrella(d, o) {
    d.path("M -20 0 Q -18 -20 0 -20 Q 18 -20 20 0 Q 15 -4 10 0 Q 5 -4 0 0 Q -5 -4 -10 0 Q -15 -4 -20 0 Z",
      fill(o.color || C.red, "solid"));
    d.path("M 0 0 L 0 18 Q 0 23 -5 21", { strokeWidth: 1.2 });
  },
  icecream(d) {
    d.polygon([[-8, 0], [8, 0], [0, 22]], fill(C.brown, "cross-hatch"));
    d.circle(0, -6, 16, fill(C.pink, "solid"));
    d.circle(-3, -15, 11, fill(C.white, "solid"));
  },
  sailboat(d) {
    d.path("M -20 8 L 20 8 L 14 16 L -14 16 Z", fill(C.brown, "solid"));
    d.line(0, 8, 0, -24, { strokeWidth: 1.2 });
    d.polygon([[1, -22], [1, 5], [16, 5]], fill(C.white, "solid"));
    d.polygon([[-1, -16], [-1, 5], [-13, 5]], fill(C.red, "solid"));
  },
  wave(d) {
    d.path("M -30 0 Q -22 -6 -15 0 T 0 0 T 15 0 T 30 0", { strokeWidth: 1.2 });
    d.path("M -26 6 Q -18 0 -11 6 T 4 6 T 19 6", { strokeWidth: 1 });
  },
  bird(d) { d.path("M -8 0 Q -4 -5 0 0 Q 4 -5 8 0", { strokeWidth: 1.2 }); },
  leaf(d, o) {
    d.path("M 0 -14 Q 12 -4 0 14 Q -12 -4 0 -14 Z", fill(o.color || C.orange, "solid"));
    d.path("M 0 -12 L 0 18", {});
    d.path("M 0 -2 L 5 -6 M 0 4 L -5 0", {});
  },
  mushroom(d) {
    d.path("M -6 0 L -5 14 L 5 14 L 6 0 Z", fill(C.white, "solid"));
    d.path("M -18 2 Q -16 -18 0 -18 Q 16 -18 18 2 Z", fill(C.red, "solid"));
    for (const [x, y] of [[-8, -8], [3, -12], [9, -4]]) d.circle(x, y, 4, fill(C.white, "solid"));
  },
  pumpkin(d) {
    d.ellipse(-8, 2, 18, 22, fill(C.orange, "solid")); d.ellipse(8, 2, 18, 22, fill(C.orange, "solid"));
    d.ellipse(0, 2, 16, 24, fill(C.orange, "solid"));
    d.path("M 0 -9 Q 1 -15 4 -16", { strokeWidth: 1.6 });
  },
  apple(d) {
    d.path("M 0 -8 Q 12 -14 13 0 Q 12 14 0 12 Q -12 14 -13 0 Q -12 -14 0 -8 Z", fill(C.red, "solid"));
    d.path("M 0 -8 L 1 -14", { strokeWidth: 1.2 });
    d.ellipse(6, -14, 8, 4, fill(C.green, "solid"), { rot: -20 });
  },
  pencil(d) {
    d.rectangle(-22, -4, 34, 8, fill(C.yellow, "solid"));
    d.polygon([[12, -4], [22, 0], [12, 4]], fill(C.brown, "solid"));
    d.rectangle(-26, -4, 4, 8, fill(C.pink, "solid"));
  },
  candle(d) {
    d.rectangle(-5, -6, 10, 26, fill(C.white, "solid"));
    d.path("M 0 -18 Q 5 -11 3 -8 Q 0 -6 -3 -8 Q -5 -11 0 -18 Z", fill(C.orange, "solid"));
    d.line(0, -8, 0, -6, {});
  },
  tree(d) {
    d.polygon([[0, -26], [-10, -10], [10, -10]], fill(C.green, "solid"));
    d.polygon([[0, -16], [-14, 2], [14, 2]], fill(C.green, "solid"));
    d.polygon([[0, -6], [-18, 14], [18, 14]], fill(C.green, "solid"));
    d.rectangle(-3, 14, 6, 6, fill(C.brown, "solid"));
    for (const [x, y, c] of [[-6, 6, C.red], [5, -2, C.yellow], [8, 10, C.blue], [-3, -12, C.red]])
      d.circle(x, y, 3, fill(c, "solid"));
  },
  star(d) {
    const pts = [];
    for (let i = 0; i < 10; i++) {
      const r = i % 2 ? 5 : 12, a = -Math.PI / 2 + (i * Math.PI) / 5;
      pts.push([Math.cos(a) * r, Math.sin(a) * r]);
    }
    d.polygon(pts, fill(C.yellow, "solid"));
  },
  gift(d) {
    d.rectangle(-12, -4, 24, 18, fill(C.blue, "solid"));
    d.rectangle(-14, -9, 28, 6, fill(C.blue, "solid"));
    d.rectangle(-2, -9, 4, 23, fill(C.red, "solid"));
    d.ellipse(-5, -12, 9, 6, fill(C.red, "solid"), { rot: 20 }); d.ellipse(5, -12, 9, 6, fill(C.red, "solid"), { rot: -20 });
  },
  mitten(d) {
    d.path("M -8 12 L -9 -6 Q -9 -16 0 -16 Q 9 -16 9 -4 L 9 12 Z", fill(C.red, "solid"));
    d.path("M -9 -2 Q -16 -4 -14 -10 Q -12 -13 -8 -9", fill(C.red, "solid"));
    d.rectangle(-10, 10, 20, 6, fill(C.white, "solid"));
  },
  book(d) {
    d.polygon([[-18, -10], [0, -6], [0, 14], [-18, 10]], fill(C.blue, "solid"));
    d.polygon([[18, -10], [0, -6], [0, 14], [18, 10]], fill(C.sky, "solid"));
    for (const y of [-2, 3, 8]) { d.line(-14, y - 3, -3, y, {}); d.line(3, y, 14, y - 3, {}); }
  },
};

// ---------------------------------------------------------------- renderer
// make(items, seed) -> SVG markup for one full page (viewBox in mm).
function make(items, seed) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("xmlns", NS);
  svg.setAttribute("viewBox", "0 0 420 594");
  svg.setAttribute("width", "420mm");
  svg.setAttribute("height", "594mm");
  const rc = rough.svg(svg);
  let n = seed;
  for (const it of items) {
    if (it.trail) {
      const node = rc.curve(it.trail, { stroke: INK, strokeWidth: 0.6, roughness: 0.6,
        strokeLineDash: [2.2, 2], seed: ++n });
      svg.appendChild(node);
      continue;
    }
    const fn = DOODLES[it.d];
    if (!fn) throw new Error("unknown doodle: " + it.d);
    const s = it.s || 1;
    const g = document.createElementNS(NS, "g");
    g.setAttribute("transform", `translate(${it.x} ${it.y}) rotate(${it.r || 0}) scale(${s})`);
    const pen = (o = {}) => Object.assign({ stroke: INK, roughness: 0.9, bowing: 1, seed: ++n }, o,
      { strokeWidth: (o.strokeWidth || 0.9) * 0.75 / s });
    const add = (node, rot, cx, cy) => {
      if (rot) node.setAttribute("transform", `rotate(${rot} ${cx} ${cy})`);
      g.appendChild(node);
    };
    const d = {
      ellipse: (x, y, w, h, o = {}, t = {}) => add(rc.ellipse(x, y, w, h, pen(o)), t.rot, x, y),
      circle: (x, y, dm, o = {}) => add(rc.circle(x, y, dm, pen(o))),
      line: (x1, y1, x2, y2, o = {}) => add(rc.line(x1, y1, x2, y2, pen(o))),
      path: (p, o = {}) => add(rc.path(p, pen(o))),
      polygon: (pts, o = {}) => add(rc.polygon(pts, pen(o))),
      rectangle: (x, y, w, h, o = {}) => add(rc.rectangle(x, y, w, h, pen(o))),
      linearPath: (pts, o = {}) => add(rc.linearPath(pts, pen(o))),
    };
    fn(d, it);
    svg.appendChild(g);
  }
  return new XMLSerializer().serializeToString(svg);
}
