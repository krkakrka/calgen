// Background scenes, one per page ("00" = cover, "01".."12" = months). Edit, then run `calgen themes`.
// Page is 420 × 594 mm. Useful free areas:
//   top band   y 8–30   (avoid screw holes at x = 40, 210, 380, y = 18 → keep ~14 mm away,
//                         trails included)
//   header row y 34–62, x ≈ 190–315 (right of the month name, left of the sidebar)
// Everything else may be partly hidden behind the calendar and photos — that's fine.
//
// Item types:
//   { d: "bee", x: 100, y: 20, s: 0.6, r: -10, color: "#..." }   a doodle from doodles.js
//   { trail: [[x, y], ...] }                                        dashed flight path (curve)

const MONTHS = {
  "00": [
    { d: "star", x: 70, y: 20, s: 0.9, r: 10 }, { d: "heart", x: 130, y: 18, s: 0.8, r: -12 },
    { d: "sun", x: 300, y: 19, s: 0.55 }, { d: "star", x: 350, y: 22, s: 0.6, r: -15 },
    { d: "bird", x: 250, y: 14, s: 1.0 }, { d: "bird", x: 262, y: 22, s: 0.8 },
    { d: "heart", x: 24, y: 570, s: 0.7, r: 15 }, { d: "star", x: 396, y: 572, s: 0.8 },
  ],
  "01": [ // SAUSIS — snow
    { d: "snowflake", x: 70, y: 18, s: 0.7 }, { d: "snowflake", x: 130, y: 14, s: 0.5, r: 20 },
    { d: "snowflake", x: 175, y: 22, s: 0.6 }, { d: "snowflake", x: 250, y: 18, s: 0.7, r: 10 },
    { d: "snowflake", x: 340, y: 15, s: 0.55 }, { d: "snowman", x: 290, y: 46, s: 0.55 },
    { d: "snowflake", x: 240, y: 52, s: 0.45 },
  ],
  "02": [ // VASARIS — hearts & mittens
    { d: "heart", x: 75, y: 18, s: 0.7, r: -10 }, { d: "heart", x: 150, y: 20, s: 0.55, r: 12 },
    { d: "mitten", x: 270, y: 18, s: 0.6, r: -15 }, { d: "mitten", x: 300, y: 20, s: 0.6, r: 12 },
    { d: "snowflake", x: 345, y: 16, s: 0.5 }, { d: "heart", x: 270, y: 50, s: 0.6, r: 8 },
    { trail: [[100, 22], [160, 40], [230, 30], [262, 48]] },
  ],
  "03": [ // KOVAS — first sprouts
    { d: "cloud", x: 90, y: 16, s: 0.7 }, { d: "raindrop", x: 80, y: 28, s: 0.6 },
    { d: "raindrop", x: 95, y: 30, s: 0.5 }, { d: "sun", x: 330, y: 18, s: 0.5 },
    { d: "tulip", x: 255, y: 38, s: 0.55, r: -5 }, { d: "tulip", x: 285, y: 40, s: 0.5, r: 8 },
    { d: "bird", x: 160, y: 14, s: 1 }, { d: "bird", x: 175, y: 22, s: 0.8 },
  ],
  "04": [ // BALANDIS — Easter eggs, April showers
    { d: "egg", x: 75, y: 18, s: 0.6, r: -15 }, { d: "egg", x: 160, y: 18, s: 0.55, r: 10, color: "#ffd166" },
    { d: "umbrella", x: 290, y: 46, s: 0.7, r: 8 }, { d: "raindrop", x: 255, y: 40, s: 0.6 },
    { d: "raindrop", x: 315, y: 36, s: 0.5 }, { d: "cloud", x: 300, y: 16, s: 0.65 },
    { d: "tulip", x: 250, y: 20, s: 0.4 },
  ],
  "05": [ // GEGUŽĖ — bee flying to a flower
    { trail: [[70, 24], [110, 10], [150, 28], [190, 30], [215, 38], [250, 30], [282, 34]] },
    { d: "bee", x: 60, y: 20, s: 0.6, r: -8 }, { d: "flower", x: 295, y: 40, s: 0.6 },
    { d: "flower", x: 330, y: 18, s: 0.4, r: 10 }, { d: "butterfly", x: 150, y: 14, s: 0.5, r: 10 },
  ],
  "06": [ // BIRŽELIS — summer begins
    { d: "sun", x: 80, y: 18, s: 0.6 }, { d: "butterfly", x: 260, y: 40, s: 0.55, r: -12 },
    { trail: [[160, 26], [185, 14], [205, 34], [230, 38], [248, 38]] },
    { d: "flower", x: 300, y: 42, s: 0.55, r: -5 }, { d: "flower", x: 340, y: 14, s: 0.35 },
    { d: "bird", x: 150, y: 16, s: 1 },
  ],
  "07": [ // LIEPA — ice cream & sea
    { d: "sun", x: 330, y: 18, s: 0.6 }, { d: "icecream", x: 285, y: 44, s: 0.6, r: 10 },
    { d: "wave", x: 100, y: 22, s: 0.8 }, { d: "wave", x: 160, y: 20, s: 0.7 },
    { d: "bird", x: 250, y: 14, s: 1 },
  ],
  "08": [ // RUGPJŪTIS — sailing
    { d: "sailboat", x: 290, y: 40, s: 0.65 }, { d: "wave", x: 260, y: 56, s: 0.6 },
    { d: "wave", x: 320, y: 56, s: 0.5 }, { d: "sun", x: 80, y: 18, s: 0.55 },
    { d: "bird", x: 150, y: 14, s: 1 }, { d: "bird", x: 165, y: 22, s: 0.8 }, { d: "cloud", x: 330, y: 16, s: 0.55 },
  ],
  "09": [ // RUGSĖJIS — back to school
    { d: "apple", x: 80, y: 18, s: 0.6 }, { d: "pencil", x: 150, y: 18, s: 0.6, r: -12 },
    { d: "book", x: 290, y: 44, s: 0.7, r: -6 }, { d: "leaf", x: 250, y: 40, s: 0.5, r: 30, color: "#ffd166" },
    { d: "leaf", x: 330, y: 16, s: 0.45, r: -20 },
  ],
  "10": [ // SPALIS — falling leaves, mushrooms
    { trail: [[70, 10], [90, 22], [75, 30]] }, { d: "leaf", x: 75, y: 30, s: 0.55, r: 40 },
    { d: "leaf", x: 140, y: 18, s: 0.5, r: -30, color: "#e63946" }, { d: "leaf", x: 255, y: 20, s: 0.5, r: 15, color: "#ffd166" },
    { d: "mushroom", x: 270, y: 46, s: 0.6 }, { d: "pumpkin", x: 305, y: 48, s: 0.6 },
    { d: "leaf", x: 345, y: 16, s: 0.45, r: 70 },
  ],
  "11": [ // LAPKRITIS — rain & candles (Vėlinės)
    { d: "cloud", x: 90, y: 16, s: 0.7 }, { d: "raindrop", x: 80, y: 28, s: 0.55 },
    { d: "raindrop", x: 100, y: 30, s: 0.5 }, { d: "candle", x: 280, y: 44, s: 0.6 },
    { d: "candle", x: 300, y: 46, s: 0.5 }, { d: "umbrella", x: 340, y: 18, s: 0.5, r: -10, color: "#74b9ff" },
    { d: "leaf", x: 160, y: 20, s: 0.4, r: 120, color: "#b07d4f" },
  ],
  "12": [ // GRUODIS — Christmas
    { d: "tree", x: 290, y: 40, s: 0.65 }, { d: "gift", x: 320, y: 52, s: 0.5, r: 6 },
    { d: "star", x: 80, y: 18, s: 0.6, r: 10 }, { d: "snowflake", x: 140, y: 16, s: 0.55 },
    { d: "snowflake", x: 250, y: 18, s: 0.5 }, { d: "star", x: 345, y: 16, s: 0.45, r: -10 },
    { d: "gift", x: 255, y: 52, s: 0.45, r: -8 },
  ],
};
