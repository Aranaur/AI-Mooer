/* AI-Mooer GE200 Studio — Stylized Vector Gear Art & Dark Studio Hardware Theme Engine
 * Pure zero-build ES Module covering all 171 GE200 V2.0.x models + smart auto-themed User AMPs & User IRs.
 */

// ---------------------------------------------------------------------------
// Visual Recipes & Smart User-Gear Inference
// ---------------------------------------------------------------------------
const AMP_THEMES = {
  fenderBf: {
    archetype: "amp-fender-bf",
    body: "#191c24",
    panel: "#111319",
    trim: "#cbd5e1",
    grille: "#282e3c",
    grillePattern: "sparkle",
    accent: "#94a3b8",
    knobStyle: "fender",
    ledColor: "#ef4444",
    faceTint: "rgba(148, 163, 184, 0.11)",
    family: "Blackface",
  },
  fenderTweed: {
    archetype: "amp-tweed",
    body: "#6f5332",
    panel: "#c7b28a",
    trim: "#e5d3ad",
    grille: "#4f3224",
    grillePattern: "tweed",
    accent: "#d9a441",
    knobStyle: "chicken",
    ledColor: "#f59e0b",
    faceTint: "rgba(217, 164, 65, 0.13)",
    family: "Tweed",
  },
  marshall: {
    archetype: "amp-marshall",
    body: "#18191e",
    panel: "#b59142",
    trim: "#e4c475",
    grille: "#22201d",
    grillePattern: "weave",
    accent: "#d4af57",
    knobStyle: "marshall",
    ledColor: "#ef4444",
    faceTint: "rgba(212, 175, 87, 0.14)",
    family: "British Plexi/JCM",
  },
  engl: {
    archetype: "amp-engl",
    body: "#16181f",
    panel: "#252936",
    trim: "#94a3b8",
    grille: "#101218",
    grillePattern: "bars",
    accent: "#f97316",
    knobStyle: "mesa",
    ledColor: "#f97316",
    faceTint: "rgba(249, 115, 22, 0.11)",
    family: "German High-Gain",
  },
  mesaMark: {
    archetype: "amp-mesa-mark",
    body: "#17181d",
    panel: "#20222a",
    trim: "#a1a1aa",
    grille: "#2b251f",
    grillePattern: "cane",
    accent: "#e2b068",
    knobStyle: "mesa",
    ledColor: "#38bdf8",
    faceTint: "rgba(226, 176, 104, 0.11)",
    family: "California Mark",
  },
  mesaRecto: {
    archetype: "amp-recto",
    body: "#16181e",
    panel: "#343946",
    trim: "#94a3b8",
    grille: "#262a34",
    grillePattern: "diamond",
    accent: "#ef4444",
    knobStyle: "mesa",
    ledColor: "#ef4444",
    faceTint: "rgba(239, 68, 68, 0.11)",
    family: "Rectifier Diamond",
  },
  orange: {
    archetype: "amp-orange",
    body: "#b85418",
    panel: "#dfd4bc",
    trim: "#f59e0b",
    grille: "#7e5534",
    grillePattern: "weave",
    accent: "#f97316",
    knobStyle: "orange",
    ledColor: "#f59e0b",
    faceTint: "rgba(234, 88, 12, 0.15)",
    family: "British Orange",
  },
  soldano: {
    archetype: "amp-soldano",
    body: "#1a1d26",
    panel: "#2c313f",
    trim: "#cbd5e1",
    grille: "#12151d",
    grillePattern: "mesh",
    accent: "#a855f7",
    knobStyle: "chicken",
    ledColor: "#a855f7",
    faceTint: "rgba(168, 85, 247, 0.11)",
    family: "Hot-Rod Lead",
  },
  jetCity: {
    archetype: "amp-soldano",
    body: "#162038",
    panel: "#243456",
    trim: "#93c5fd",
    grille: "#11192b",
    grillePattern: "mesh",
    accent: "#3b82f6",
    knobStyle: "chicken",
    ledColor: "#38bdf8",
    faceTint: "rgba(59, 130, 246, 0.12)",
    family: "Blue Mesh",
  },
  boutiqueCream: {
    archetype: "amp-boutique",
    body: "#231e1b",
    panel: "#c9bda5",
    trim: "#e4d8bf",
    grille: "#362f29",
    grillePattern: "weave",
    accent: "#d6b87c",
    knobStyle: "chicken",
    ledColor: "#f59e0b",
    faceTint: "rgba(214, 184, 124, 0.12)",
    family: "Boutique",
  },
  jc120: {
    archetype: "amp-jc120",
    body: "#191c22",
    panel: "#647082",
    trim: "#cbd5e1",
    grille: "#20242d",
    grillePattern: "jc",
    accent: "#38bdf8",
    knobStyle: "fender",
    ledColor: "#ef4444",
    faceTint: "rgba(56, 189, 248, 0.11)",
    family: "Jazz Solid-State",
  },
  vox: {
    archetype: "amp-vox",
    body: "#1c1816",
    panel: "#572128",
    trim: "#cfa361",
    grille: "#3a2920",
    grillePattern: "vox",
    accent: "#d99b43",
    knobStyle: "chicken",
    ledColor: "#f59e0b",
    faceTint: "rgba(180, 83, 9, 0.14)",
    family: "British Diamond",
  },
  hiwatt: {
    archetype: "amp-hiwatt",
    body: "#171a21",
    panel: "#252c3b",
    trim: "#e2e8f0",
    grille: "#20232b",
    grillePattern: "weave",
    accent: "#94a3b8",
    knobStyle: "marshall",
    ledColor: "#f59e0b",
    faceTint: "rgba(148, 163, 184, 0.11)",
    family: "British Headroom",
  },
  peavey5150: {
    archetype: "amp-5150",
    body: "#15171d",
    panel: "#22252f",
    trim: "#cbd5e1",
    grille: "#121318",
    grillePattern: "stripes",
    accent: "#ef4444",
    knobStyle: "chicken",
    ledColor: "#ef4444",
    faceTint: "rgba(239, 68, 68, 0.11)",
    family: "5150 High-Gain",
  },
  evh: {
    archetype: "amp-evh",
    body: "#d8d3c8",
    panel: "#1c1e24",
    trim: "#ef4444",
    grille: "#252832",
    grillePattern: "stripes",
    accent: "#f87171",
    knobStyle: "chicken",
    ledColor: "#38bdf8",
    faceTint: "rgba(248, 113, 113, 0.12)",
    family: "Ivory High-Gain",
  },
  retroTeal: {
    archetype: "amp-retro",
    body: "#1f5b63",
    panel: "#dfd4bc",
    trim: "#5eead4",
    grille: "#32494d",
    grillePattern: "sparkle",
    accent: "#2dd4bf",
    knobStyle: "chicken",
    ledColor: "#fbbf24",
    faceTint: "rgba(45, 212, 191, 0.13)",
    family: "Retro Boutique",
  },
  diezel: {
    archetype: "amp-diezel",
    body: "#16181e",
    panel: "#8d96a5",
    trim: "#e2e8f0",
    grille: "#1c1f28",
    grillePattern: "mesh",
    accent: "#60a5fa",
    knobStyle: "mesa",
    ledColor: "#3b82f6",
    faceTint: "rgba(96, 165, 250, 0.12)",
    family: "Modern Aluminum",
  },
  blackstar: {
    archetype: "amp-marshall",
    body: "#17181d",
    panel: "#3a3f4b",
    trim: "#e2e8f0",
    grille: "#1e2027",
    grillePattern: "weave",
    accent: "#cbd5e1",
    knobStyle: "marshall",
    ledColor: "#ef4444",
    faceTint: "rgba(148, 163, 184, 0.11)",
    family: "Modern British",
  },
  acoustic: {
    archetype: "amp-acoustic",
    body: "#5c3b24",
    panel: "#8c5c38",
    trim: "#e6c38d",
    grille: "#261810",
    grillePattern: "soundhole",
    accent: "#d99b52",
    knobStyle: "studio",
    ledColor: "#34d399",
    faceTint: "rgba(217, 155, 82, 0.14)",
    family: "Acoustic",
  },
  customUser: {
    archetype: "amp-boutique",
    body: "#1f1d24",
    panel: "#6a4c2d",
    trim: "#fb923c",
    grille: "#262129",
    grillePattern: "mesh",
    accent: "#fb923c",
    knobStyle: "mesa",
    ledColor: "#fb923c",
    faceTint: "rgba(249, 115, 22, 0.14)",
    family: "User AMP",
  },
};

function inferUserAmpTheme(userAmp) {
  const hay = [userAmp?.name, userAmp?.prototype, userAmp?.gain_style, userAmp?.description]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  if (/dual|rect|rec\b|cali dual|mesa.*rec/.test(hay)) return AMP_THEMES.mesaRecto;
  if (/lone|cali ls|mark|boogie|mesa/.test(hay)) return AMP_THEMES.mesaMark;
  if (/match|dc30|badger|taxidea|suhr|dumble|two.?rock|dr\.?\s*z|boutique/.test(hay)) return AMP_THEMES.boutiqueCream;
  if (/gold|friedman|be-?50|be-?100|marsh|jcm|plexi|jvm|1959|silver jubilee/.test(hay)) return AMP_THEMES.marshall;
  if (/vox|ac30|ac15/.test(hay)) return AMP_THEMES.vox;
  if (/orange|rocker|citrus/.test(hay)) return AMP_THEMES.orange;
  if (/diezel|vh4|herbert|hagen/.test(hay)) return AMP_THEMES.diezel;
  if (/engl|powerball|savage|fireball/.test(hay)) return AMP_THEMES.engl;
  if (/evh/.test(hay)) return AMP_THEMES.evh;
  if (/5150|6505|peavey/.test(hay)) return AMP_THEMES.peavey5150;
  if (/tweed|bassman/.test(hay)) return AMP_THEMES.fenderTweed;
  if (/fender|twin|deluxe|princeton|vibro/.test(hay)) return AMP_THEMES.fenderBf;
  if (/soldano|slo/.test(hay)) return AMP_THEMES.soldano;
  if (/hiwatt/.test(hay)) return AMP_THEMES.hiwatt;
  if (/roland|jc-?120|jazz/.test(hay)) return AMP_THEMES.jc120;
  return AMP_THEMES.customUser;
}

const AMP_ID_TO_THEME = {
  1: AMP_THEMES.fenderBf,
  2: AMP_THEMES.fenderBf,
  3: AMP_THEMES.fenderTweed,
  4: AMP_THEMES.fenderBf,
  5: AMP_THEMES.fenderTweed,
  6: AMP_THEMES.fenderTweed,
  7: AMP_THEMES.marshall,
  8: AMP_THEMES.marshall,
  9: AMP_THEMES.marshall,
  10: AMP_THEMES.engl,
  11: AMP_THEMES.engl,
  12: AMP_THEMES.engl,
  13: AMP_THEMES.engl,
  14: AMP_THEMES.engl,
  15: AMP_THEMES.engl,
  16: AMP_THEMES.mesaMark,
  17: AMP_THEMES.mesaMark,
  18: AMP_THEMES.mesaMark,
  19: AMP_THEMES.mesaMark,
  20: AMP_THEMES.mesaRecto,
  21: AMP_THEMES.mesaRecto,
  22: AMP_THEMES.orange,
  23: AMP_THEMES.orange,
  24: AMP_THEMES.orange,
  25: AMP_THEMES.orange,
  26: AMP_THEMES.soldano,
  27: AMP_THEMES.soldano,
  28: AMP_THEMES.boutiqueCream,
  29: AMP_THEMES.boutiqueCream,
  30: AMP_THEMES.jetCity,
  31: AMP_THEMES.jetCity,
  32: AMP_THEMES.jc120,
  33: AMP_THEMES.vox,
  34: AMP_THEMES.vox,
  35: AMP_THEMES.hiwatt,
  36: AMP_THEMES.peavey5150,
  37: AMP_THEMES.peavey5150,
  38: AMP_THEMES.retroTeal,
  39: AMP_THEMES.retroTeal,
  40: AMP_THEMES.retroTeal,
  41: AMP_THEMES.boutiqueCream,
  42: AMP_THEMES.boutiqueCream,
  43: AMP_THEMES.boutiqueCream,
  44: AMP_THEMES.evh,
  45: AMP_THEMES.evh,
  46: AMP_THEMES.blackstar,
  47: AMP_THEMES.blackstar,
  48: AMP_THEMES.diezel,
  49: AMP_THEMES.diezel,
  50: AMP_THEMES.diezel,
  51: AMP_THEMES.hiwatt,
  52: AMP_THEMES.hiwatt,
  53: AMP_THEMES.acoustic,
  54: AMP_THEMES.acoustic,
  55: AMP_THEMES.acoustic,
};

const CAB_SPECS = {
  1: { layout: "1x12", body: "#191c24", grille: "#2e3545", trim: "#cbd5e1", accent: "#94a3b8", cloth: "sparkle" },
  2: { layout: "2x12", body: "#191c24", grille: "#2e3545", trim: "#cbd5e1", accent: "#94a3b8", cloth: "sparkle" },
  3: { layout: "4x10", body: "#6e5232", grille: "#4a3322", trim: "#dfc99d", accent: "#d9a441", cloth: "tweed" },
  4: { layout: "1x12", body: "#191c24", grille: "#2c313f", trim: "#cbd5e1", accent: "#94a3b8", cloth: "sparkle" },
  5: { layout: "1x12", body: "#6e5232", grille: "#4a3322", trim: "#dfc99d", accent: "#d9a441", cloth: "tweed" },
  6: { layout: "4x12", body: "#17181d", grille: "#252320", trim: "#d4af57", accent: "#d4af57", cloth: "weave" },
  7: { layout: "4x12", body: "#16181f", grille: "#1d212b", trim: "#94a3b8", accent: "#f97316", cloth: "mesh" },
  8: { layout: "4x12", body: "#16181f", grille: "#222633", trim: "#cbd5e1", accent: "#fb923c", cloth: "mesh" },
  9: { layout: "1x12", body: "#17181d", grille: "#2b251f", trim: "#a1a1aa", accent: "#e2b068", cloth: "weave" },
  10: { layout: "4x12", body: "#16181d", grille: "#212126", trim: "#a1a1aa", accent: "#ef4444", cloth: "weave" },
  11: { layout: "4x12", body: "#b35218", grille: "#7d5533", trim: "#f59e0b", accent: "#f97316", cloth: "weave" },
  12: { layout: "2x12", body: "#b35218", grille: "#7d5533", trim: "#f59e0b", accent: "#f97316", cloth: "weave" },
  13: { layout: "4x12", body: "#1a1d26", grille: "#232631", trim: "#cbd5e1", accent: "#a855f7", cloth: "weave" },
  14: { layout: "1x12", body: "#231e1b", grille: "#362f29", trim: "#d6b87c", accent: "#d6b87c", cloth: "weave" },
  15: { layout: "2x12", body: "#231e1b", grille: "#362f29", trim: "#d6b87c", accent: "#d6b87c", cloth: "weave" },
  16: { layout: "2x12", body: "#191c22", grille: "#232833", trim: "#94a3b8", accent: "#38bdf8", cloth: "jc" },
  17: { layout: "2x12", body: "#1c1816", grille: "#3a2920", trim: "#cfa361", accent: "#d99b43", cloth: "vox" },
  18: { layout: "4x12", body: "#171a21", grille: "#22252e", trim: "#e2e8f0", accent: "#94a3b8", cloth: "weave" },
  19: { layout: "4x12", body: "#15171d", grille: "#1d1f26", trim: "#cbd5e1", accent: "#ef4444", cloth: "mesh" },
  20: { layout: "1x10", body: "#1f5b63", grille: "#354d52", trim: "#5eead4", accent: "#2dd4bf", cloth: "sparkle" },
  21: { layout: "2x12", body: "#24201c", grille: "#3b342d", trim: "#e4d8bf", accent: "#d6b87c", cloth: "weave" },
  22: { layout: "1x12", body: "#24201c", grille: "#3b342d", trim: "#e4d8bf", accent: "#d6b87c", cloth: "weave" },
  23: { layout: "4x12", body: "#d4cfc4", grille: "#23262f", trim: "#ef4444", accent: "#f87171", cloth: "mesh" },
  24: { layout: "4x12", body: "#17181d", grille: "#23252d", trim: "#cbd5e1", accent: "#cbd5e1", cloth: "weave" },
  25: { layout: "4x12", body: "#16181e", grille: "#1e222b", trim: "#94a3b8", accent: "#60a5fa", cloth: "mesh" },
  26: { layout: "1x12", body: "#5c3b24", grille: "#2e1d13", trim: "#e6c38d", accent: "#d99b52", cloth: "soundhole" },
};

function inferUserIrSpec(userIr) {
  const hay = [userIr?.name, userIr?.speaker, userIr?.mic, userIr?.description].filter(Boolean).join(" ").toLowerCase();
  let layout = "4x12";
  if (/1x10|110/.test(hay)) layout = "1x10";
  else if (/1x12|112/.test(hay)) layout = "1x12";
  else if (/2x12|212/.test(hay)) layout = "2x12";
  else if (/4x10|410/.test(hay)) layout = "4x10";
  else if (/4x12|412/.test(hay)) layout = "4x12";

  if (/orange|ppc/.test(hay)) return { layout, body: "#a34a16", grille: "#6b472c", trim: "#c084fc", accent: "#c084fc", cloth: "weave" };
  if (/marsh|1960|greenback|gb/.test(hay)) return { layout, body: "#1a1b22", grille: "#262320", trim: "#d4af57", accent: "#c084fc", cloth: "weave" };
  if (/vox|ac30|blue/.test(hay)) return { layout, body: "#1e1918", grille: "#3a2920", trim: "#cfa361", accent: "#c084fc", cloth: "vox" };
  if (/fender|dlx|twin|tweed/.test(hay)) return { layout, body: "#1a1f29", grille: "#2e3545", trim: "#cbd5e1", accent: "#c084fc", cloth: "sparkle" };
  return { layout, body: "#1e192a", grille: "#272038", trim: "#c084fc", accent: "#c084fc", cloth: "weave" };
}

const DS_SPECS = {
  1: { archetype: "stomp-tube", body: "#22242c", accent: "#d4af57", trim: "#e4c475", knobStyle: "marshall", ledColor: "#f59e0b" }, // Tube Driver
  2: { archetype: "stomp-ts", body: "#1f6f4a", accent: "#34d399", trim: "#86efac", knobStyle: "boss", ledColor: "#ef4444" }, // TS808
  3: { archetype: "stomp-boutique", body: "#cfd6e0", accent: "#60a5fa", trim: "#1e293b", knobStyle: "boss", ledColor: "#38bdf8", darkText: true }, // RC Boost
  4: { archetype: "stomp-boutique", body: "#9a6c22", accent: "#fbbf24", trim: "#fde68a", knobStyle: "boss", ledColor: "#f59e0b" }, // AC Boost
  5: { archetype: "stomp-boutique", body: "#1e3a5f", accent: "#60a5fa", trim: "#bfdbfe", knobStyle: "marshall", ledColor: "#ef4444" }, // Direct Drive
  6: { archetype: "stomp-rat", body: "#191b22", accent: "#f8fafc", trim: "#e2e8f0", knobStyle: "boss", ledColor: "#ef4444" }, // ProCo RAT
  7: { archetype: "stomp-round", body: "#4b515e", accent: "#94a3b8", trim: "#cbd5e1", knobStyle: "fender", ledColor: "#ef4444" }, // Fuzz Face
  8: { archetype: "stomp-muff", body: "#8c939e", accent: "#dc2626", trim: "#18181b", knobStyle: "fender", ledColor: "#ef4444", darkText: true }, // Big Muff Pi
  9: { archetype: "stomp-boss", body: "#191a20", accent: "#ea580c", trim: "#fb923c", knobStyle: "boss", ledColor: "#ef4444" }, // Metal Zone
  10: { archetype: "stomp-boss", body: "#2c1a24", accent: "#ef4444", trim: "#fca5a5", knobStyle: "mesa", ledColor: "#ef4444" }, // Metal Master
  11: { archetype: "stomp-boutique", body: "#d5d1c6", accent: "#334155", trim: "#1e293b", knobStyle: "fender", ledColor: "#ef4444", darkText: true }, // Fulltone OCD
  12: { archetype: "stomp-boutique", body: "#1f4775", accent: "#38bdf8", trim: "#93c5fd", knobStyle: "boss", ledColor: "#38bdf8" }, // Timmy OD
  13: { archetype: "stomp-muff", body: "#1d4e89", accent: "#60a5fa", trim: "#dbeafe", knobStyle: "fender", ledColor: "#ef4444" }, // Fulldrive 2
  14: { archetype: "stomp-marshall", body: "#1b1c22", accent: "#d4af57", trim: "#e4c475", knobStyle: "marshall", ledColor: "#ef4444" }, // Shredmaster
  15: { archetype: "stomp-boutique", body: "#a64c1a", accent: "#fb923c", trim: "#fed7aa", knobStyle: "boss", ledColor: "#ef4444" }, // BB Preamp
  16: { archetype: "stomp-muff", body: "#8f3224", accent: "#f87171", trim: "#fecaca", knobStyle: "boss", ledColor: "#ef4444" }, // BB Plus
  17: { archetype: "stomp-boutique", body: "#5b2778", accent: "#c084fc", trim: "#e9d5ff", knobStyle: "mesa", ledColor: "#c084fc" }, // Suhr Riot
  18: { archetype: "stomp-metal", body: "#262b36", accent: "#f97316", trim: "#fdba74", knobStyle: "mesa", ledColor: "#f97316" }, // TightRock
  19: { archetype: "stomp-muff", body: "#7f1d28", accent: "#f87171", trim: "#fecaca", knobStyle: "fender", ledColor: "#ef4444" }, // GT-500
  20: { archetype: "stomp-klon", body: "#9c7e3e", accent: "#e4c475", trim: "#581c1c", knobStyle: "klon", ledColor: "#ef4444" }, // Klon Centaur
};

const FX_SPECS = {
  1: { archetype: "wah", body: "#1a1c24", accent: "#cbd5e1", trim: "#94a3b8", knobStyle: "studio", ledColor: "#eab308" },
  2: { archetype: "wah", body: "#222530", accent: "#ef4444", trim: "#cbd5e1", knobStyle: "studio", ledColor: "#ef4444" },
  3: { archetype: "stomp-boutique", body: "#1b5963", accent: "#2dd4bf", trim: "#99f6e4", knobStyle: "boss", ledColor: "#2dd4bf" },
  4: { archetype: "wah", body: "#6e1f27", accent: "#f87171", trim: "#fecaca", knobStyle: "studio", ledColor: "#f87171" },
  5: { archetype: "wah", body: "#6e1f27", accent: "#fb923c", trim: "#fed7aa", knobStyle: "studio", ledColor: "#fb923c" },
  6: { archetype: "stomp-boss", body: "#4c2c69", accent: "#c084fc", trim: "#e9d5ff", knobStyle: "boss", ledColor: "#c084fc" },
  7: { archetype: "stomp-boutique", body: "#a6821c", accent: "#facc15", trim: "#fef08a", knobStyle: "boss", ledColor: "#eab308" }, // Yellow Comp
  8: { archetype: "stomp-boss", body: "#1d4e89", accent: "#60a5fa", trim: "#bfdbfe", knobStyle: "boss", ledColor: "#38bdf8" }, // Blue Comp CS-2
};

const NS_SPECS = {
  1: { archetype: "stomp-chrome", body: "#6b7280", accent: "#e2e8f0", trim: "#18181b", knobStyle: "mesa", ledColor: "#ef4444", darkText: true }, // ISP Decimator
  2: { archetype: "stomp-metal", body: "#27303f", accent: "#38bdf8", trim: "#94a3b8", knobStyle: "studio", ledColor: "#38bdf8" },
  3: { archetype: "stomp-boss", body: "#282c36", accent: "#94a3b8", trim: "#cbd5e1", knobStyle: "boss", ledColor: "#ef4444" },
};

const EQ_SPECS = {
  1: { archetype: "stomp-eq", body: "#222938", accent: "#3b82f6", trim: "#93c5fd", knobStyle: "studio", ledColor: "#3b82f6", bands: 5 },
  2: { archetype: "stomp-eq", body: "#1e2230", accent: "#6366f1", trim: "#a5b4fc", knobStyle: "studio", ledColor: "#6366f1", bands: 5 },
  3: { archetype: "stomp-eq", body: "#1b2434", accent: "#38bdf8", trim: "#bae6fd", knobStyle: "studio", ledColor: "#38bdf8", bands: 6 },
  4: { archetype: "stomp-param-eq", body: "#1d2635", accent: "#60a5fa", trim: "#cbd5e1", knobStyle: "mesa", ledColor: "#60a5fa" },
};

function getModSpec(modelId) {
  if (modelId <= 3) return { archetype: "stomp-mxr", body: "#a84a18", accent: "#fb923c", trim: "#fed7aa", knobStyle: "orange", ledColor: "#f97316" }; // Phasers
  if (modelId <= 5) return { archetype: "stomp-muff", body: "#263b36", accent: "#34d399", trim: "#a7f3d0", knobStyle: "fender", ledColor: "#34d399" }; // Flangers
  if (modelId <= 7) return { archetype: "stomp-boss", body: "#1d5c4e", accent: "#2dd4bf", trim: "#99f6e4", knobStyle: "boss", ledColor: "#2dd4bf" }; // Tremolo / Stutter
  if (modelId === 8) return { archetype: "stomp-boss", body: "#2c3f78", accent: "#60a5fa", trim: "#bfdbfe", knobStyle: "boss", ledColor: "#60a5fa" }; // Vibrato
  if (modelId === 9 || modelId === 20) return { archetype: "stomp-boss", body: "#1e4b85", accent: "#38bdf8", trim: "#bae6fd", knobStyle: "boss", ledColor: "#38bdf8" }; // Pitch Shift
  if (modelId === 10) return { archetype: "stomp-rack", body: "#242738", accent: "#a78bfa", trim: "#ddd6fe", knobStyle: "mesa", ledColor: "#a78bfa" }; // Detune
  if (modelId === 11) return { archetype: "mod-rotary", body: "#5c3b24", accent: "#d99b52", trim: "#e6c38d", knobStyle: "chicken", ledColor: "#f59e0b" }; // Leslie Rotary
  if (modelId === 12) return { archetype: "stomp-boss", body: "#22658a", accent: "#38bdf8", trim: "#bae6fd", knobStyle: "boss", ledColor: "#38bdf8" }; // CE-2 Chorus
  if (modelId === 13) return { archetype: "stomp-rack", body: "#1d3557", accent: "#38bdf8", trim: "#93c5fd", knobStyle: "mesa", ledColor: "#38bdf8" }; // Tri-Chorus
  if (modelId === 14) return { archetype: "stomp-metal", body: "#3b234a", accent: "#e879f9", trim: "#f5d0fe", knobStyle: "mesa", ledColor: "#e879f9" }; // Ring Mod
  if (modelId <= 17) return { archetype: "stomp-boutique", body: "#2b3240", accent: "#fb923c", trim: "#fed7aa", knobStyle: "studio", ledColor: "#fb923c" }; // Q / HP / LP Filters
  if (modelId === 18) return { archetype: "stomp-boss", body: "#2a2b36", accent: "#c084fc", trim: "#e9d5ff", knobStyle: "boss", ledColor: "#c084fc" }; // Slow Gear
  return { archetype: "stomp-metal", body: "#3b2d22", accent: "#f59e0b", trim: "#fde68a", knobStyle: "studio", ledColor: "#f59e0b" }; // LoFi
}

const DELAY_SPECS = {
  1: { archetype: "stomp-boss", body: "#cbd5e1", accent: "#10b981", trim: "#1e293b", knobStyle: "boss", ledColor: "#10b981", darkText: true }, // Digital DD-2
  2: { archetype: "stomp-boss", body: "#7f2838", accent: "#fb7185", trim: "#fecdd3", knobStyle: "boss", ledColor: "#fb7185" }, // Analog DM-2
  3: { archetype: "stomp-boutique", body: "#234a43", accent: "#34d399", trim: "#a7f3d0", knobStyle: "chicken", ledColor: "#34d399" }, // Real Echo
  4: { archetype: "delay-tape", body: "#1c2420", accent: "#34d399", trim: "#a7f3d0", knobStyle: "fender", ledColor: "#10b981" }, // RE-201 Tape Echo
  5: { archetype: "stomp-boutique", body: "#352957", accent: "#a78bfa", trim: "#ddd6fe", knobStyle: "studio", ledColor: "#a78bfa" }, // Reverse
  6: { archetype: "stomp-rack", body: "#193a3c", accent: "#2dd4bf", trim: "#99f6e4", knobStyle: "studio", ledColor: "#2dd4bf" }, // PingPong
  7: { archetype: "stomp-rack", body: "#1b2230", accent: "#10b981", trim: "#6ee7b7", knobStyle: "mesa", ledColor: "#10b981" }, // TC 2290 Dynamic
  8: { archetype: "stomp-rack", body: "#19382e", accent: "#34d399", trim: "#a7f3d0", knobStyle: "studio", ledColor: "#34d399" }, // Dual Delay
};

const REVERB_SPECS = {
  1: { archetype: "stomp-reverb", body: "#1b3b4b", accent: "#38bdf8", trim: "#bae6fd", knobStyle: "studio", ledColor: "#38bdf8" }, // Room
  2: { archetype: "stomp-reverb", body: "#1a334e", accent: "#06b6d4", trim: "#a5f3fc", knobStyle: "studio", ledColor: "#06b6d4" }, // Hall
  3: { archetype: "stomp-reverb", body: "#252652", accent: "#818cf8", trim: "#c7d2fe", knobStyle: "studio", ledColor: "#818cf8" }, // Church
  4: { archetype: "stomp-reverb", body: "#2c3542", accent: "#67e8f9", trim: "#cffafe", knobStyle: "mesa", ledColor: "#67e8f9" }, // Plate
  5: { archetype: "reverb-spring", body: "#1d4240", accent: "#2dd4bf", trim: "#99f6e4", knobStyle: "chicken", ledColor: "#2dd4bf" }, // Spring Tank
  6: { archetype: "stomp-reverb", body: "#232e54", accent: "#38bdf8", trim: "#bae6fd", knobStyle: "studio", ledColor: "#38bdf8" }, // Mod
  7: { archetype: "stomp-reverb", body: "#17202e", accent: "#22d3ee", trim: "#a5f3fc", knobStyle: "studio", ledColor: "#22d3ee" }, // Cave
};

export function getGearVisual(blockKey, modelId, extraCtx = {}) {
  const id = Number(modelId) || 1;
  if (blockKey === "amp") {
    const isUser = id >= 56;
    const base = isUser ? inferUserAmpTheme(extraCtx.userAmp) : AMP_ID_TO_THEME[id] || AMP_THEMES.marshall;
    return {
      ...base,
      blockKey,
      modelId: id,
      isUser,
      userTag: isUser ? `USER ${id - 55}` : "",
    };
  }
  if (blockKey === "cab") {
    const isUser = id >= 27;
    const spec = isUser ? inferUserIrSpec(extraCtx.userIr) : CAB_SPECS[id] || CAB_SPECS[6];
    return {
      archetype: "cab",
      ...spec,
      panel: spec.body,
      knobStyle: "studio",
      ledColor: isUser ? "#c084fc" : spec.accent,
      faceTint: isUser ? "rgba(168, 85, 247, 0.14)" : "rgba(148, 163, 184, 0.1)",
      blockKey,
      modelId: id,
      isUser,
      userTag: isUser ? `IR-${id - 26}` : "",
    };
  }
  if (blockKey === "ds") {
    const s = DS_SPECS[id] || DS_SPECS[2];
    return { ...s, panel: s.body, faceTint: `${s.accent}1f`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "fx") {
    const s = FX_SPECS[id] || FX_SPECS[1];
    return { ...s, panel: s.body, faceTint: `${s.accent}1e`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "ns") {
    const s = NS_SPECS[id] || NS_SPECS[1];
    return { ...s, panel: s.body, faceTint: `${s.accent}18`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "eq") {
    const s = EQ_SPECS[id] || EQ_SPECS[1];
    return { ...s, panel: s.body, faceTint: `${s.accent}1a`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "mod") {
    const s = getModSpec(id);
    return { ...s, panel: s.body, faceTint: `${s.accent}1c`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "delay") {
    const s = DELAY_SPECS[id] || DELAY_SPECS[1];
    return { ...s, panel: s.body, faceTint: `${s.accent}1c`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  if (blockKey === "reverb") {
    const s = REVERB_SPECS[id] || REVERB_SPECS[1];
    return { ...s, panel: s.body, faceTint: `${s.accent}1c`, blockKey, modelId: id, isUser: false, userTag: "" };
  }
  return {
    archetype: "stomp-boutique",
    body: "#222736",
    panel: "#222736",
    accent: "#94a3b8",
    trim: "#cbd5e1",
    knobStyle: "studio",
    ledColor: "#10b981",
    faceTint: "rgba(148,163,184,0.1)",
    blockKey,
    modelId: id,
    isUser: false,
    userTag: "",
  };
}

// ---------------------------------------------------------------------------
// Vector Gear Illustration Renderer (Signal Chain, Picker, Sidebar, Hero)
// ---------------------------------------------------------------------------
function _grilleSvg(pattern, x, y, w, h, color, trim) {
  if (pattern === "diamond") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <path d="M${x + 4} ${y + 3} l4 4 l-4 4 l-4 -4 Z M${x + 14} ${y + 3} l4 4 l-4 4 l-4 -4 Z M${x + 24} ${y + 3} l4 4 l-4 4 l-4 -4 Z M${x + 34} ${y + 3} l4 4 l-4 4 l-4 -4 Z M${x + 44} ${y + 3} l4 4 l-4 4 l-4 -4 Z M${x + 9} ${y + 10} l4 4 l-4 4 l-4 -4 Z M${x + 19} ${y + 10} l4 4 l-4 4 l-4 -4 Z M${x + 29} ${y + 10} l4 4 l-4 4 l-4 -4 Z M${x + 39} ${y + 10} l4 4 l-4 4 l-4 -4 Z"
        fill="rgba(255,255,255,0.12)" stroke="rgba(255,255,255,0.18)" stroke-width="0.6"/>
    `;
  }
  if (pattern === "bars") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <rect x="${x + 2}" y="${y + 4}" width="${w - 4}" height="2" rx="1" fill="${trim}" opacity="0.72"/>
      <rect x="${x + 2}" y="${y + 9}" width="${w - 4}" height="2" rx="1" fill="${trim}" opacity="0.72"/>
      <rect x="${x + 2}" y="${y + 14}" width="${w - 4}" height="2" rx="1" fill="${trim}" opacity="0.72"/>
      <circle cx="${x + w * 0.35}" cy="${y + h * 0.52}" r="3.5" fill="#f97316" opacity="0.32"/>
      <circle cx="${x + w * 0.65}" cy="${y + h * 0.52}" r="3.5" fill="#f97316" opacity="0.32"/>
    `;
  }
  if (pattern === "vox") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <path d="M${x} ${y + 4} L${x + w} ${y + 4} M${x} ${y + 10} L${x + w} ${y + 10} M${x} ${y + 16} L${x + w} ${y + 16}" stroke="${trim}" stroke-width="0.7" opacity="0.4"/>
      <path d="M${x + 6} ${y} l8 ${h} M${x + 18} ${y} l8 ${h} M${x + 30} ${y} l8 ${h} M${x + 42} ${y} l8 ${h} M${x + 14} ${y} l-8 ${h} M${x + 26} ${y} l-8 ${h} M${x + 38} ${y} l-8 ${h} M${x + 50} ${y} l-8 ${h}" stroke="${trim}" stroke-width="0.8" opacity="0.55"/>
    `;
  }
  if (pattern === "stripes") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <path d="M${x + 3} ${y + 5} H${x + w - 3} M${x + 3} ${y + 10} H${x + w - 3} M${x + 3} ${y + 15} H${x + w - 3}" stroke="${trim}" stroke-width="1.3" opacity="0.5"/>
    `;
  }
  if (pattern === "jc") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <circle cx="${x + w * 0.3}" cy="${y + h * 0.5}" r="6.5" fill="#171a22" stroke="rgba(255,255,255,0.14)" stroke-width="0.9"/>
      <circle cx="${x + w * 0.3}" cy="${y + h * 0.5}" r="2.2" fill="#cbd5e1" opacity="0.82"/>
      <circle cx="${x + w * 0.7}" cy="${y + h * 0.5}" r="6.5" fill="#171a22" stroke="rgba(255,255,255,0.14)" stroke-width="0.9"/>
      <circle cx="${x + w * 0.7}" cy="${y + h * 0.5}" r="2.2" fill="#cbd5e1" opacity="0.82"/>
    `;
  }
  if (pattern === "soundhole") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <circle cx="${x + w / 2}" cy="${y + h / 2}" r="7" fill="#120b07" stroke="${trim}" stroke-width="1.2"/>
      <circle cx="${x + w / 2}" cy="${y + h / 2}" r="9" fill="none" stroke="${trim}" stroke-width="0.6" opacity="0.6"/>
    `;
  }
  if (pattern === "sparkle" || pattern === "tweed") {
    return `
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
      <path d="M${x + 2} ${y + 4} H${x + w - 2} M${x + 2} ${y + 9} H${x + w - 2} M${x + 2} ${y + 14} H${x + w - 2}" stroke="${trim}" stroke-width="0.6" stroke-dasharray="2 2" opacity="0.45"/>
    `;
  }
  return `
    <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${color}"/>
    <path d="M${x + 2} ${y + 5} H${x + w - 2} M${x + 2} ${y + 10} H${x + w - 2} M${x + 2} ${y + 15} H${x + w - 2}" stroke="rgba(255,255,255,0.1)" stroke-width="0.7"/>
  `;
}

function _speakerCirclesSvg(layout, cx, cy, size, accent, isJc) {
  const dust = isJc ? "#cbd5e1" : "rgba(255,255,255,0.18)";
  const drawCone = (x, y, r) => `
    <circle cx="${x}" cy="${y}" r="${r}" fill="#11131a" stroke="rgba(255,255,255,0.16)" stroke-width="1"/>
    <circle cx="${x}" cy="${y}" r="${(r * 0.72).toFixed(1)}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="0.8"/>
    <circle cx="${x}" cy="${y}" r="${(r * 0.34).toFixed(1)}" fill="${dust}" opacity="${isJc ? "0.8" : "0.45"}"/>
  `;
  if (layout === "4x12" || layout === "4x10") {
    const r = layout === "4x10" ? size * 0.175 : size * 0.2;
    const dx = size * 0.23;
    const dy = size * 0.23;
    return drawCone(cx - dx, cy - dy, r) + drawCone(cx + dx, cy - dy, r) + drawCone(cx - dx, cy + dy, r) + drawCone(cx + dx, cy + dy, r);
  }
  if (layout === "2x12") {
    const r = size * 0.22;
    const dx = size * 0.24;
    return drawCone(cx - dx, cy, r) + drawCone(cx + dx, cy, r);
  }
  const r = layout === "1x10" ? size * 0.29 : size * 0.34;
  return drawCone(cx, cy, r);
}

export function renderGearSvg(blockKey, modelId, extraCtx = {}, opts = {}) {
  const v = getGearVisual(blockKey, modelId, extraCtx);
  const enabled = opts.enabled !== false;
  const size = opts.size || "chain"; // "mini" | "chain" | "hero"
  const ledGlow = enabled ? v.ledColor : "#272d3a";
  const ledOp = enabled ? "1" : "0.45";
  const w = size === "mini" ? 30 : size === "hero" ? 84 : 68;
  const h = size === "mini" ? 26 : size === "hero" ? 68 : 54;

  // AMP HEAD
  if (blockKey === "amp") {
    const isMesaMark = v.archetype === "amp-mesa-mark";
    const knobDots = [16, 23, 30, 37, 44, 51]
      .map(
        (kx) =>
          `<circle cx="${kx}" cy="39" r="2.1" fill="${v.knobStyle === "marshall" ? "#e4c475" : v.knobStyle === "chicken" ? "#f1ece0" : "#cbd5e1"}" stroke="#0f1219" stroke-width="0.6"/>`
      )
      .join("");
    const eqMini = isMesaMark
      ? `<g opacity="0.85">${[56, 58.5, 61, 63.5, 66]
          .map((ex, i) => `<line x1="${ex}" y1="35" x2="${ex}" y2="43" stroke="#94a3b8" stroke-width="0.8"/><rect x="${ex - 0.9}" y="${[36, 38, 41, 38, 36][i]}" width="1.8" height="1.6" fill="#e2b068"/>`)
          .join("")}</g>`
      : "";
    const userBadge =
      v.isUser && size !== "mini"
        ? `<rect x="47" y="4" width="23" height="9" rx="2.5" fill="#f97316"/><text x="58.5" y="10.5" text-anchor="middle" font-size="6.2" font-weight="800" fill="#111" font-family="monospace">USER</text>`
        : "";
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="4" y="6" width="68" height="44" rx="5.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.35" stroke-opacity="0.6"/>
        <rect x="7" y="9" width="62" height="22" rx="3" fill="${v.grille}"/>
        ${_grilleSvg(v.grillePattern, 7, 9, 62, 22, v.grille, v.trim)}
        <rect x="27" y="16" width="22" height="6" rx="1.5" fill="rgba(10,12,18,0.78)" stroke="${v.trim}" stroke-width="0.75"/>
        <line x1="31" y1="19" x2="45" y2="19" stroke="${v.trim}" stroke-width="1.3" stroke-linecap="round"/>
        <rect x="7" y="33" width="62" height="13" rx="2" fill="${v.panel}" stroke="rgba(0,0,0,0.45)" stroke-width="0.8"/>
        <circle cx="11.5" cy="39.5" r="2.2" fill="${ledGlow}" opacity="${ledOp}"/>
        ${knobDots}
        ${eqMini}
        <rect x="10" y="50" width="8" height="3" rx="1" fill="#0f1219"/>
        <rect x="58" y="50" width="8" height="3" rx="1" fill="#0f1219"/>
        ${userBadge}
      </svg>`;
  }

  // SPEAKER CABINET / USER IR
  if (blockKey === "cab") {
    const irWave = v.isUser
      ? `<path d="M16 28 Q22 14 28 28 T40 28 T52 28 T60 28" fill="none" stroke="#e9d5ff" stroke-width="1.5" opacity="0.85"/>`
      : "";
    const irBadge =
      v.isUser && size !== "mini"
        ? `<rect x="49" y="3" width="20" height="9" rx="2.5" fill="#a855f7"/><text x="59" y="9.5" text-anchor="middle" font-size="6.2" font-weight="800" fill="#fff" font-family="monospace">IR</text>`
        : "";
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="11" y="4" width="54" height="48" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.35" stroke-opacity="0.65"/>
        <rect x="15" y="8" width="46" height="40" rx="2.5" fill="${v.grille}"/>
        ${_speakerCirclesSvg(v.layout, 38, 28, 38, v.accent, v.cloth === "jc")}
        ${v.cloth === "vox" ? `<path d="M15 16 L61 16 M15 28 L61 28 M15 40 L61 40" stroke="${v.trim}" stroke-width="0.5" opacity="0.35"/>` : ""}
        ${irWave}
        <rect x="30" y="9.5" width="16" height="4" rx="1" fill="rgba(10,12,18,0.8)" stroke="${v.trim}" stroke-width="0.6"/>
        <circle cx="58" cy="45" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        ${irBadge}
      </svg>`;
  }

  // WAH ROCKER PEDAL
  if (v.archetype === "wah") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="22" y="3" width="32" height="50" rx="6" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <rect x="26" y="7" width="24" height="42" rx="3.5" fill="#10131a" stroke="rgba(255,255,255,0.12)" stroke-width="0.8"/>
        <path d="M29 12 H47 M29 16 H47 M29 20 H47 M29 24 H47 M29 28 H47 M29 36 H47 M29 40 H47 M29 44 H47" stroke="${v.accent}" stroke-width="1.3" opacity="0.45"/>
        <rect x="29" y="30.5" width="18" height="3.5" rx="1.5" fill="${v.accent}" opacity="0.85"/>
        <circle cx="48" cy="9" r="2.2" fill="${ledGlow}" opacity="${ledOp}"/>
      </svg>`;
  }

  // ROUND FUZZ FACE
  if (v.archetype === "stomp-round") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <circle cx="38" cy="28" r="23" fill="${v.body}" stroke="${v.trim}" stroke-width="1.4" stroke-opacity="0.65"/>
        <circle cx="38" cy="28" r="19" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="0.8"/>
        <circle cx="29" cy="21" r="4.2" fill="#14171f" stroke="#cbd5e1" stroke-width="0.9"/>
        <circle cx="47" cy="21" r="4.2" fill="#14171f" stroke="#cbd5e1" stroke-width="0.9"/>
        <circle cx="38" cy="13" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <circle cx="38" cy="39" r="3.6" fill="#cbd5e1" stroke="#0f1219" stroke-width="1"/>
      </svg>`;
  }

  // KLON CENTAUR
  if (v.archetype === "stomp-klon") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <path d="M16 6 H60 L63 48 Q63 51 59 51 H17 Q13 51 13 48 Z" fill="${v.body}" stroke="${v.accent}" stroke-width="1.35"/>
        <circle cx="25" cy="16" r="3.8" fill="#451a1a" stroke="#e4c475" stroke-width="0.9"/>
        <circle cx="38" cy="14" r="3.8" fill="#451a1a" stroke="#e4c475" stroke-width="0.9"/>
        <circle cx="51" cy="16" r="3.8" fill="#451a1a" stroke="#e4c475" stroke-width="0.9"/>
        <circle cx="38" cy="25" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <path d="M31 30 L38 26 L45 30 L42 36 H34 Z" fill="none" stroke="#451a1a" stroke-width="1.2" opacity="0.8"/>
        <circle cx="38" cy="43" r="3.5" fill="#e2e8f0" stroke="#18181b" stroke-width="1"/>
      </svg>`;
  }

  // BIG MUFF / WIDE ENCLOSURE
  if (v.archetype === "stomp-muff") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="11" y="5" width="54" height="46" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.7"/>
        <rect x="15" y="21" width="46" height="14" rx="2" fill="${v.accent}" opacity="0.88"/>
        <circle cx="23" cy="13" r="3.6" fill="#14171f" stroke="#e2e8f0" stroke-width="0.8"/>
        <circle cx="38" cy="13" r="3.6" fill="#14171f" stroke="#e2e8f0" stroke-width="0.8"/>
        <circle cx="53" cy="13" r="3.6" fill="#14171f" stroke="#e2e8f0" stroke-width="0.8"/>
        <circle cx="38" cy="28" r="2.2" fill="${ledGlow}" opacity="${ledOp}"/>
        <circle cx="38" cy="43" r="3.5" fill="#e2e8f0" stroke="#0f1219" stroke-width="1"/>
      </svg>`;
  }

  // GRAPHIC EQ PEDAL
  if (v.archetype === "stomp-eq") {
    const count = v.bands || 5;
    const startX = count === 6 ? 21 : 23;
    const step = count === 6 ? 6.8 : 7.5;
    const heights = [15, 21, 18, 12, 16, 20];
    const faders = Array.from({ length: count }, (_, i) => {
      const fx = startX + i * step;
      return `<line x1="${fx}" y1="11" x2="${fx}" y2="30" stroke="rgba(255,255,255,0.22)" stroke-width="1.2"/><rect x="${fx - 2}" y="${heights[i]}" width="4" height="2.6" rx="0.8" fill="${v.accent}"/>`;
    }).join("");
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="16" y="4" width="44" height="48" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <rect x="19" y="8" width="38" height="25" rx="2.5" fill="#10141f"/>
        ${faders}
        <circle cx="52" cy="39" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <rect x="22" y="36" width="24" height="12" rx="2.5" fill="#141926" stroke="rgba(255,255,255,0.16)" stroke-width="0.9"/>
      </svg>`;
  }

  // TAPE ECHO (RE-201)
  if (v.archetype === "delay-tape") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="6" y="6" width="64" height="44" rx="5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <rect x="10" y="10" width="56" height="22" rx="3" fill="#0d1210" stroke="rgba(255,255,255,0.12)" stroke-width="0.8"/>
        <circle cx="24" cy="21" r="7.5" fill="#1e2924" stroke="${v.accent}" stroke-width="1.1"/>
        <circle cx="24" cy="21" r="2.2" fill="${v.trim}"/>
        <circle cx="52" cy="21" r="7.5" fill="#1e2924" stroke="${v.accent}" stroke-width="1.1"/>
        <circle cx="52" cy="21" r="2.2" fill="${v.trim}"/>
        <path d="M24 28.5 L38 25 L52 28.5" fill="none" stroke="${v.accent}" stroke-width="1" opacity="0.7"/>
        <circle cx="14" cy="40" r="2.2" fill="${ledGlow}" opacity="${ledOp}"/>
        <circle cx="25" cy="40" r="2.6" fill="#cbd5e1"/><circle cx="35" cy="40" r="2.6" fill="#cbd5e1"/>
        <circle cx="45" cy="40" r="2.6" fill="#cbd5e1"/><circle cx="55" cy="40" r="2.6" fill="#cbd5e1"/>
      </svg>`;
  }

  // SPRING REVERB TANK
  if (v.archetype === "reverb-spring") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="8" y="6" width="60" height="44" rx="5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <rect x="12" y="11" width="52" height="19" rx="2.5" fill="#0e1a1b"/>
        <path d="M16 17 q2 -3 4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0" fill="none" stroke="${v.accent}" stroke-width="1.1" opacity="0.85"/>
        <path d="M16 24 q2 -3 4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0 t4 0" fill="none" stroke="${v.trim}" stroke-width="1" opacity="0.65"/>
        <circle cx="16" cy="40" r="2.2" fill="${ledGlow}" opacity="${ledOp}"/>
        <circle cx="30" cy="40" r="2.8" fill="#e2e8f0"/><circle cx="42" cy="40" r="2.8" fill="#e2e8f0"/><circle cx="54" cy="40" r="2.8" fill="#e2e8f0"/>
      </svg>`;
  }

  // LESLIE ROTARY CABINET
  if (v.archetype === "mod-rotary") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="15" y="4" width="46" height="48" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3"/>
        <path d="M21 12 H55 M21 17 H55 M21 22 H55 M21 34 H55 M21 39 H55 M21 44 H55" stroke="#22140c" stroke-width="2.2" stroke-linecap="round"/>
        <circle cx="38" cy="28" r="4" fill="${v.accent}" opacity="0.85"/>
        <circle cx="53" cy="9" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
      </svg>`;
  }

  // STUDIO RACK UNIT (Tri-Chorus, Detune, TC 2290, Dual Delay)
  if (v.archetype === "stomp-rack") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="4" y="13" width="68" height="30" rx="3.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.25" stroke-opacity="0.65"/>
        <circle cx="8" cy="19" r="1.2" fill="#94a3b8"/><circle cx="8" cy="37" r="1.2" fill="#94a3b8"/>
        <circle cx="68" cy="19" r="1.2" fill="#94a3b8"/><circle cx="68" cy="37" r="1.2" fill="#94a3b8"/>
        <rect x="13" y="19" width="22" height="12" rx="2" fill="#0b1018" stroke="${v.accent}" stroke-width="0.9"/>
        <path d="M17 25 H31" stroke="${v.accent}" stroke-width="1.8" stroke-dasharray="3 2" opacity="0.9"/>
        <circle cx="15" cy="36" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <circle cx="43" cy="28" r="3" fill="#cbd5e1"/><circle cx="52" cy="28" r="3" fill="#cbd5e1"/><circle cx="61" cy="28" r="3" fill="#cbd5e1"/>
      </svg>`;
  }

  // BOSS COMPACT PEDAL (Rubber thumbscrew pad)
  if (v.archetype === "stomp-boss") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="18" y="4" width="40" height="48" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <rect x="21" y="7" width="34" height="17" rx="2" fill="rgba(0,0,0,0.22)"/>
        <circle cx="27" cy="14" r="3" fill="#14171f" stroke="${v.accent}" stroke-width="0.8"/>
        <circle cx="38" cy="17" r="2.6" fill="#14171f" stroke="${v.accent}" stroke-width="0.8"/>
        <circle cx="49" cy="14" r="3" fill="#14171f" stroke="${v.accent}" stroke-width="0.8"/>
        <circle cx="38" cy="9.5" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <rect x="22" y="29" width="32" height="19" rx="2.5" fill="#161922" stroke="rgba(255,255,255,0.16)" stroke-width="0.9"/>
        <rect x="26" y="32" width="24" height="4" rx="1" fill="${v.accent}" opacity="0.65"/>
      </svg>`;
  }

  // TS808 (Square Vintage Switch)
  if (v.archetype === "stomp-ts") {
    return `
      <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
        <rect x="18" y="4" width="40" height="48" rx="5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
        <circle cx="27" cy="14" r="3.4" fill="#131917" stroke="#86efac" stroke-width="0.8"/>
        <circle cx="49" cy="14" r="3.4" fill="#131917" stroke="#86efac" stroke-width="0.8"/>
        <circle cx="38" cy="20" r="2.8" fill="#131917" stroke="#86efac" stroke-width="0.8"/>
        <circle cx="38" cy="9.5" r="2" fill="${ledGlow}" opacity="${ledOp}"/>
        <rect x="27" y="31" width="22" height="15" rx="2" fill="#141918" stroke="rgba(255,255,255,0.22)" stroke-width="0.9"/>
        <rect x="31" y="34" width="14" height="9" rx="1" fill="#1f2926"/>
      </svg>`;
  }

  // DEFAULT BOUTIQUE / MXR / RAT / TUBE / REVERB STOMPBOX
  const isTube = v.archetype === "stomp-tube";
  return `
    <svg class="gear-svg gear-svg-${size}" viewBox="0 0 76 56" width="${w}" height="${h}" aria-hidden="true">
      <rect x="17" y="4" width="42" height="48" rx="4.5" fill="${v.body}" stroke="${v.trim}" stroke-width="1.3" stroke-opacity="0.65"/>
      <circle cx="27" cy="15" r="3.5" fill="#14171f" stroke="${v.accent}" stroke-width="0.85"/>
      <circle cx="49" cy="15" r="3.5" fill="#14171f" stroke="${v.accent}" stroke-width="0.85"/>
      <circle cx="38" cy="23" r="3" fill="#14171f" stroke="${v.accent}" stroke-width="0.85"/>
      ${isTube ? `<rect x="33" y="8" width="10" height="6" rx="3" fill="#f59e0b" opacity="${enabled ? "0.75" : "0.2"}"/>` : `<circle cx="38" cy="10" r="2.1" fill="${ledGlow}" opacity="${ledOp}"/>`}
      <circle cx="38" cy="40" r="3.8" fill="#e2e8f0" stroke="#0f1219" stroke-width="1.1"/>
      <circle cx="38" cy="40" r="1.5" fill="#94a3b8"/>
    </svg>`;
}

// ---------------------------------------------------------------------------
// Brand-Matched Interactive Rotary Knob Renderer
// ---------------------------------------------------------------------------
function _polar(cx, cy, r, angleDeg) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function _arc(cx, cy, r, startAngle, endAngle) {
  if (Math.abs(endAngle - startAngle) < 0.5) return "";
  const start = _polar(cx, cy, r, endAngle);
  const end = _polar(cx, cy, r, startAngle);
  const large = endAngle - startAngle <= 180 ? "0" : "1";
  return `M ${start.x.toFixed(1)} ${start.y.toFixed(1)} A ${r} ${r} 0 ${large} 0 ${end.x.toFixed(1)} ${end.y.toFixed(1)}`;
}

export function renderKnobSvg(knobStyle, accentColor, pct) {
  const startAngle = -135;
  const endAngle = 135;
  const angle = startAngle + Math.max(0, Math.min(1, pct)) * (endAngle - startAngle);
  const cx = 34;
  const cy = 34;
  const r = 26;
  const bgArc = _arc(cx, cy, r, startAngle, endAngle);
  const valArc = _arc(cx, cy, r, startAngle, angle);
  const tip = _polar(cx, cy, 15, angle);
  const inner = _polar(cx, cy, 5, angle);

  let capMarkup = "";
  if (knobStyle === "marshall") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18.5" fill="#16181f" stroke="rgba(255,255,255,0.16)" stroke-width="1.3"/>
      <circle cx="${cx}" cy="${cy}" r="13.5" fill="#b89344" stroke="#e4c475" stroke-width="1"/>
      <line x1="${inner.x.toFixed(1)}" y1="${inner.y.toFixed(1)}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#16181f" stroke-width="2.4" stroke-linecap="round"/>
    `;
  } else if (knobStyle === "chicken") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="16" fill="#23201b" stroke="rgba(255,255,255,0.14)" stroke-width="1"/>
      <g transform="rotate(${angle.toFixed(1)} ${cx} ${cy})">
        <path d="M34 14 L38.5 34 L36 45 H32 L29.5 34 Z" fill="#ebe3d1" stroke="#3b352c" stroke-width="1"/>
        <line x1="34" y1="16" x2="34" y2="25" stroke="#1c1917" stroke-width="1.8" stroke-linecap="round"/>
      </g>
    `;
  } else if (knobStyle === "fender") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="19" fill="#14171f" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="3 2.2"/>
      <circle cx="${cx}" cy="${cy}" r="14" fill="#1d222e" stroke="rgba(255,255,255,0.22)" stroke-width="1"/>
      <circle cx="${cx}" cy="${cy}" r="7.5" fill="#cbd5e1" opacity="0.22"/>
      <line x1="${inner.x.toFixed(1)}" y1="${inner.y.toFixed(1)}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#f8fafc" stroke-width="2.6" stroke-linecap="round"/>
    `;
  } else if (knobStyle === "mesa") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18.5" fill="#282d39" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="1.8 1.8"/>
      <circle cx="${cx}" cy="${cy}" r="14" fill="#3a4152" stroke="rgba(255,255,255,0.26)" stroke-width="1"/>
      <line x1="${inner.x.toFixed(1)}" y1="${inner.y.toFixed(1)}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#f8fafc" stroke-width="2.5" stroke-linecap="round"/>
    `;
  } else if (knobStyle === "klon") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18.5" fill="#4a1c1c" stroke="#e4c475" stroke-width="1.3"/>
      <circle cx="${cx}" cy="${cy}" r="12.5" fill="#5e2424" stroke="rgba(228,196,117,0.4)" stroke-width="0.9"/>
      <line x1="${inner.x.toFixed(1)}" y1="${inner.y.toFixed(1)}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#f5e6c4" stroke-width="2.5" stroke-linecap="round"/>
    `;
  } else if (knobStyle === "orange") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18.5" fill="#18181b" stroke="#f97316" stroke-width="1.3"/>
      <circle cx="${cx}" cy="${cy}" r="13.5" fill="#222026"/>
      <line x1="${inner.x.toFixed(1)}" y1="${inner.y.toFixed(1)}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#fde68a" stroke-width="2.8" stroke-linecap="round"/>
    `;
  } else if (knobStyle === "boss") {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18.5" fill="#171a22" stroke="rgba(255,255,255,0.18)" stroke-width="1.3"/>
      <circle cx="${cx}" cy="${cy}" r="13.5" fill="#232836" stroke="${accentColor}" stroke-width="0.9" stroke-opacity="0.55"/>
      <line x1="${cx}" y1="${cy}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#f8fafc" stroke-width="2.5" stroke-linecap="round"/>
    `;
  } else {
    capMarkup = `
      <circle cx="${cx}" cy="${cy}" r="18" fill="#171b26" stroke="rgba(255,255,255,0.16)" stroke-width="1.5"/>
      <line x1="${cx}" y1="${cy}" x2="${tip.x.toFixed(1)}" y2="${tip.y.toFixed(1)}" stroke="#f8fafc" stroke-width="2.4" stroke-linecap="round"/>
    `;
  }

  return `
    <svg viewBox="0 0 68 68" width="68" height="68">
      <path d="${bgArc}" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="4.2" stroke-linecap="round"/>
      <path d="${valArc}" fill="none" stroke="${accentColor}" stroke-width="4.2" stroke-linecap="round"/>
      ${capMarkup}
    </svg>
  `;
}

// ---------------------------------------------------------------------------
// Interactive CAB + Microphone Silhouettes + Power Tube Glow Renderer
// ---------------------------------------------------------------------------
export function renderMicSvg(micIndex, size = 34) {
  const idx = Number(micIndex) || 0;
  // 0: SM57 (classic tapered dynamic)
  if (idx === 0) {
    return `<svg viewBox="0 0 36 44" width="${size}" height="${Math.round(size * 1.15)}" aria-hidden="true">
      <rect x="13" y="4" width="10" height="11" rx="2" fill="#334155" stroke="#cbd5e1" stroke-width="1.1"/>
      <path d="M13 8 H23 M13 11 H23" stroke="#94a3b8" stroke-width="0.9"/>
      <path d="M14 15 H22 L20.5 39 H15.5 Z" fill="#1e293b" stroke="#94a3b8" stroke-width="1"/>
      <rect x="13.5" y="14.5" width="9" height="2.4" fill="#eab308"/>
    </svg>`;
  }
  // 1: U47, 2: U87, 3: NT1, 6: MXL2001, 7: MXL2003, 8: C3000, 9: C4000B (large-diaphragm condensers)
  if ([1, 2, 3, 6, 7, 8, 9].includes(idx)) {
    const bodyCol = idx === 1 ? "#64748b" : idx === 2 ? "#475569" : idx === 3 ? "#94a3b8" : "#27303f";
    const grilleCol = idx === 1 || idx === 2 ? "#cbd5e1" : "#94a3b8";
    return `<svg viewBox="0 0 36 44" width="${size}" height="${Math.round(size * 1.15)}" aria-hidden="true">
      <rect x="10" y="3" width="16" height="17" rx="7.5" fill="#1e293b" stroke="${grilleCol}" stroke-width="1.2"/>
      <path d="M11 9 H25 M11 13 H25 M18 3 V20" stroke="${grilleCol}" stroke-width="0.8" opacity="0.6"/>
      <circle cx="18" cy="11.5" r="3.5" fill="#f59e0b" opacity="0.45"/>
      <rect x="11.5" y="19" width="13" height="20" rx="2.5" fill="${bodyCol}" stroke="#cbd5e1" stroke-width="1"/>
      <rect x="15" y="39" width="6" height="3" rx="1" fill="#0f172a"/>
    </svg>`;
  }
  // 4: MD421, 5: MD441 (classic wedge / long broadcast dynamics)
  return `<svg viewBox="0 0 36 44" width="${size}" height="${Math.round(size * 1.15)}" aria-hidden="true">
    <path d="M11 5 Q18 2 25 5 L23.5 22 H12.5 Z" fill="#1e293b" stroke="#cbd5e1" stroke-width="1.15"/>
    <path d="M13 9 H23 M13 13 H23 M13 17 H23" stroke="#94a3b8" stroke-width="0.9"/>
    <rect x="13" y="22" width="10" height="17" rx="2" fill="#0f172a" stroke="#94a3b8" stroke-width="1"/>
    <rect x="14" y="26" width="8" height="3" rx="1" fill="#38bdf8" opacity="0.7"/>
  </svg>`;
}

export function renderTubeSvg(active = false) {
  const glow = active ? "#f97316" : "#475569";
  const core = active ? "#fde047" : "#334155";
  return `<svg viewBox="0 0 24 38" width="20" height="32" aria-hidden="true">
    <path d="M6 12 Q6 4 12 4 Q18 4 18 12 V27 H6 Z" fill="${active ? "rgba(249,115,22,0.16)" : "rgba(148,163,184,0.06)"}" stroke="${active ? "#fdba74" : "#64748b"}" stroke-width="1.2"/>
    <rect x="9" y="12" width="6" height="12" rx="1.2" fill="#1e293b" stroke="${glow}" stroke-width="0.9"/>
    <line x1="12" y1="14" x2="12" y2="22" stroke="${core}" stroke-width="1.8" stroke-linecap="round"/>
    <rect x="5" y="27" width="14" height="5" rx="1.2" fill="#1e293b" stroke="#64748b" stroke-width="0.9"/>
    <path d="M8 32 V36 M12 32 V36 M16 32 V36" stroke="#94a3b8" stroke-width="1.2" stroke-linecap="round"/>
  </svg>`;
}

export function renderCabStageConeSvg(visual, centerPct, distPct) {
  const cx = 104;
  const cy = 88;
  // Mic X: center 0 (dead center of cone) -> 100 (outer edge right)
  const micX = 104 + (Math.max(0, Math.min(100, centerPct)) / 100) * 66;
  // Mic Y: distance 0 (hugging grille at top of stage area) -> 100 (pulled back near bottom)
  const micY = 66 + (Math.max(0, Math.min(100, distPct)) / 100) * 78;
  const coneCol = visual.cloth === "jc" ? "#cbd5e1" : "#334155";

  return `
    <svg class="cab-stage-svg" viewBox="0 0 236 168" preserveAspectRatio="xMidYMid meet">
      <defs>
        <radialGradient id="coneGrad" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#1e2330"/>
          <stop offset="55%" stop-color="#141822"/>
          <stop offset="100%" stop-color="#0d1018"/>
        </radialGradient>
        <radialGradient id="micBeam" cx="50%" cy="0%" r="100%">
          <stop offset="0%" stop-color="${visual.accent}" stop-opacity="0.34"/>
          <stop offset="100%" stop-color="${visual.accent}" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <!-- Cabinet frame -->
      <rect x="8" y="8" width="220" height="152" rx="10" fill="${visual.body}" stroke="${visual.trim}" stroke-width="1.4" stroke-opacity="0.5"/>
      <rect x="16" y="16" width="204" height="136" rx="6" fill="${visual.grille}"/>
      <!-- Speaker cone detail -->
      <circle cx="${cx}" cy="${cy}" r="66" fill="url(#coneGrad)" stroke="rgba(255,255,255,0.16)" stroke-width="1.5"/>
      <circle cx="${cx}" cy="${cy}" r="54" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>
      <circle cx="${cx}" cy="${cy}" r="40" fill="none" stroke="rgba(255,255,255,0.07)" stroke-width="1"/>
      <circle cx="${cx}" cy="${cy}" r="21" fill="#171b26" stroke="${coneCol}" stroke-width="1.4"/>
      <!-- Crosshair guides -->
      <line x1="${cx}" y1="22" x2="${cx}" y2="150" stroke="rgba(255,255,255,0.07)" stroke-dasharray="3 3"/>
      <line x1="38" y1="${cy}" x2="178" y2="${cy}" stroke="rgba(255,255,255,0.07)" stroke-dasharray="3 3"/>
      <text x="24" y="30" fill="rgba(255,255,255,0.4)" font-size="8.5" font-family="monospace">${visual.layout || "4x12"}</text>
      <text x="172" y="30" fill="rgba(255,255,255,0.4)" font-size="8.5" font-family="monospace">EDGE →</text>
      <!-- Sound pickup axis -->
      <line x1="${micX.toFixed(1)}" y1="${micY.toFixed(1)}" x2="${micX.toFixed(1)}" y2="${cy}" stroke="${visual.accent}" stroke-width="1.3" stroke-dasharray="3 2" opacity="0.7"/>
      <circle cx="${micX.toFixed(1)}" cy="${cy}" r="4.5" fill="${visual.accent}" opacity="0.75"/>
      <!-- Draggable Mic Head Handle -->
      <g class="cab-mic-handle" transform="translate(${micX.toFixed(1)}, ${micY.toFixed(1)})">
        <circle cx="0" cy="0" r="14" fill="${visual.accent}" opacity="0.18"/>
        <circle cx="0" cy="0" r="8.5" fill="#0f172a" stroke="${visual.accent}" stroke-width="2"/>
        <circle cx="0" cy="0" r="3.2" fill="#f8fafc"/>
      </g>
    </svg>
  `;
}
