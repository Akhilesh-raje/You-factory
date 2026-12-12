/**
 * KidsLesson: CLAY stop-motion lessons for ages 1-6 (letters, words, phonics).
 * Every element is plasticine: letters are rolled clay snakes laid down by a rolling clay ball, objects pop in
 * with squash-and-stretch, the set is a clay diorama (sun, clouds, hills). Animated "on twos" (15 poses/s)
 * with a tiny hand-made jitter, like real stop-motion. Polo (the clay snow leopard) hosts.
 * Data: src/kids_timeline.json  { scenes: [{ type, duration, audio, ...props }] }
 */
import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import data from "./kids_timeline.json";

export const KW = 1920, KH = 1080, KFPS = 30;
type P = [number, number];
const HAND = '"Patrick Hand", "Comic Relief", sans-serif';
const BOLD = '"Comic Relief", "Patrick Hand", sans-serif';
const INK = "#3a3a3a";

export const kidsFrames = (fps = KFPS) => Math.max(1, Math.round(((data as any).scenes || []).reduce((a: number, s: any) => a + (s.duration || 3), 0) * fps));

// ---------- geometry helpers ----------
const lerp = (a: P, b: P, t: number): P => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const line = (a: P, b: P, n = 24): P[] => Array.from({ length: n + 1 }, (_, i) => lerp(a, b, i / n));
const arc = (cx: number, cy: number, rx: number, ry: number, a0: number, a1: number, n = 48): P[] =>
  Array.from({ length: n + 1 }, (_, i) => { const a = a0 + (a1 - a0) * (i / n); return [cx + rx * Math.cos(a), cy + ry * Math.sin(a)]; });
const len = (pts: P[]) => pts.reduce((s, p, i) => (i ? s + Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) : 0), 0);
function partial(pts: P[], t: number): P[] {
  if (t >= 1) return pts;
  const total = len(pts) * Math.max(0, t);
  const out: P[] = [pts[0]];
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    if (acc + d >= total) { out.push(lerp(pts[i - 1], pts[i], d ? (total - acc) / d : 0)); return out; }
    acc += d; out.push(pts[i]);
  }
  return out;
}
/** stop-motion clock: hold every pose for 2 frames, like clay animated "on twos" */
const useClay = () => { const f = useCurrentFrame(); return Math.floor(f / 2) * 2; };
const jit = (f: number, k = 1, amp = 1.3) => { const h = Math.sin(Math.floor(f / 2) * 12.9898 + k * 78.233) * 43758.5453; return ((h - Math.floor(h)) - 0.5) * 2 * amp; };
const d = (pts: P[]) => pts.length ? "M" + pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" L") : "";

// ---------- letters (centerline strokes in the order a child writes them; box 0..100 x 0..100, baseline 100) ----------
const LETTERS: Record<string, P[][]> = {
  A: [line([50, 0], [8, 100]), line([50, 0], [92, 100]), line([26, 60], [74, 60])],
  a: [arc(48, 72, 26, 28, -0.2, -0.2 + Math.PI * 2 * 0.98), line([74, 44], [74, 100])],
  B: [line([15, 0], [15, 100]), [...arc(15, 25, 50, 25, -Math.PI / 2, Math.PI / 2)].map(([x, y]) => [15 + (x - 15) * 0.9, y] as P),
      arc(15, 75, 60, 25, -Math.PI / 2, Math.PI / 2).map(([x, y]) => [15 + (x - 15) * 0.95, y] as P)],
};

// ---------- objects (outline strokes + fill colour) ----------
type Obj = { strokes: P[][]; fill: string; fillPath?: P[] };
const apple = (): Obj => {
  const body: P[] = [];
  for (let i = 0; i <= 120; i++) {
    const t = (i / 120) * Math.PI * 2;
    const r = 1 - 0.18 * Math.pow(Math.max(0, Math.cos(t + Math.PI / 2)), 6); // dimple at the top
    body.push([100 + 88 * r * Math.sin(t) * (1 + 0.06 * Math.cos(t)), 110 - 78 * r * Math.cos(t) + 10 * Math.cos(2 * t) * 0.3]);
  }
  const leaf: P[] = [...arc(128, 20, 24, 11, Math.PI * 0.95, Math.PI * 2.05, 20), ...arc(128, 20, 24, 11, 0.05, Math.PI * 0.95, 20)];
  return { strokes: [body, line([100, 42], [106, 6], 12), leaf], fill: "#e8332e", fillPath: body, extra: [{ pts: leaf, fill: "#3fb54a" }] } as any;
};
const ant = (): Obj => {
  const b1 = arc(45, 110, 26, 22, 0, Math.PI * 2), b2 = arc(95, 108, 22, 18, 0, Math.PI * 2), b3 = arc(140, 100, 20, 18, 0, Math.PI * 2);
  const legs = [line([80, 120], [62, 160], 8), line([95, 124], [95, 165], 8), line([110, 120], [128, 160], 8),
                line([148, 84], [165, 55], 8), line([136, 84], [140, 50], 8)];
  return { strokes: [b1, b2, b3, ...legs], fill: "#6b3f1d", fillPath: undefined };
};
const OBJECTS: Record<string, () => Obj> = { apple, ant };

// ---------- the pencil look ----------
const PencilDefs: React.FC = () => (
  <defs>
    {/* plasticine: lumpy edge, rounded bevel from the blurred alpha, soft sheen, fingerprint grain, contact shadow */}
    <filter id="clay" x="-15%" y="-15%" width="130%" height="135%" colorInterpolationFilters="sRGB">
      <feTurbulence type="fractalNoise" baseFrequency="0.03" numOctaves="2" seed="4" result="lump" />
      <feDisplacementMap in="SourceGraphic" in2="lump" scale="7" xChannelSelector="R" yChannelSelector="G" result="shape" />
      <feGaussianBlur in="shape" stdDeviation="7" result="soft" />
      <feColorMatrix in="soft" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="sa" />
      <feTurbulence type="fractalNoise" baseFrequency="0.45" numOctaves="2" seed="9" result="grain" />
      <feComposite in="sa" in2="grain" operator="arithmetic" k2="1" k3="0.07" result="bump" />
      <feDiffuseLighting in="bump" surfaceScale="7" diffuseConstant="1.05" lightingColor="#ffffff" result="diff">
        <feDistantLight azimuth="235" elevation="52" /></feDiffuseLighting>
      <feSpecularLighting in="bump" surfaceScale="7" specularConstant="0.5" specularExponent="16" lightingColor="#fff6e8" result="spec">
        <feDistantLight azimuth="235" elevation="58" /></feSpecularLighting>
      <feComposite in="shape" in2="diff" operator="arithmetic" k1="1.12" result="lit" />
      <feComposite in="spec" in2="shape" operator="in" result="specIn" />
      <feComposite in="lit" in2="specIn" operator="arithmetic" k2="1" k3="0.45" result="lit2" />
      <feComposite in="lit2" in2="shape" operator="in" result="body" />
      <feGaussianBlur in="shape" stdDeviation="8" result="sb" />
      <feOffset in="sb" dx="9" dy="14" result="so" />
      <feColorMatrix in="so" type="matrix" values="0 0 0 0 0.18  0 0 0 0 0.11  0 0 0 0 0.05  0 0 0 0.38 0" result="shadow" />
      <feMerge><feMergeNode in="shadow" /><feMergeNode in="body" /></feMerge>
    </filter>
    {/* the clay board the set is built on: soft modelling-clay surface with thumb marks */}
    <filter id="board"><feTurbulence type="fractalNoise" baseFrequency="0.012 0.02" numOctaves="3" seed="21" result="t" />
      <feDiffuseLighting in="t" surfaceScale="3" lightingColor="#ffffff"><feDistantLight azimuth="235" elevation="60" /></feDiffuseLighting>
      <feColorMatrix type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -0.33 -0.33 -0.33 0 0.95" /></filter>
    <filter id="pencil" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" result="n" />
      <feDisplacementMap in="SourceGraphic" in2="n" scale="3.2" />
    </filter>
    <filter id="crayon" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.55" numOctaves="3" seed="7" result="n" />
      <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -0.9 1.55" result="grain" />
      <feComposite in="SourceGraphic" in2="grain" operator="in" />
    </filter>
    <filter id="paper"><feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" seed="11" />
      <feColorMatrix type="matrix" values="0 0 0 0 0.45  0 0 0 0 0.4  0 0 0 0 0.3  0 0 0 0.06 0" /></filter>
  </defs>
);

/** Strokes drawn one after another over [0,1]; returns the svg paths and the pencil tip position. */
function drawStrokes(strokes: P[][], t: number, width: number, color = INK) {
  const lens = strokes.map(len), total = lens.reduce((a, b) => a + b, 0) || 1;
  let left = t * total, tip: P | null = null;
  const paths = strokes.map((s, i) => {
    const u = Math.max(0, Math.min(1, left / (lens[i] || 1)));
    left -= lens[i];
    const pts = partial(s, u);
    if (u > 0 && u < 1) tip = pts[pts.length - 1];
    return (
      <path key={i} d={d(pts)} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" strokeLinejoin="round" />
    );
  });
  if (!tip && t >= 1) tip = null;
  return { paths: <g filter="url(#clay)">{paths}</g>, tip: tip as P | null };
}

/** Pip: a little clay ball with a face that rolls along, laying down the clay snake behind it. */
const Pip: React.FC<{ x: number; y: number; scale?: number; bob?: number; wink?: boolean; color?: string; r?: number }> = ({ x, y, scale = 1, bob = 0, wink, color = "#ffcf33", r = 46 }) => {
  const R = r * scale;
  return (<g transform={`translate(${x} ${y + bob - R * 0.35})`}>
    <g filter="url(#clay)"><circle r={R} fill={color} /></g>
    <ellipse cx={-R * 0.3} cy={-R * 0.15} rx={R * 0.16} ry={R * 0.2} fill="#fff" /><circle cx={-R * 0.27} cy={-R * 0.1} r={R * 0.09} fill={INK} />
    {wink ? <path d={`M${R * 0.12} ${-R * 0.12} q${R * 0.18} ${-R * 0.16} ${R * 0.36} 0`} stroke={INK} strokeWidth={R * 0.07} fill="none" strokeLinecap="round" /> :
      <><ellipse cx={R * 0.3} cy={-R * 0.15} rx={R * 0.16} ry={R * 0.2} fill="#fff" /><circle cx={R * 0.33} cy={-R * 0.1} r={R * 0.09} fill={INK} /></>}
    <path d={`M${-R * 0.22} ${R * 0.22} q${R * 0.22} ${R * 0.24} ${R * 0.44} 0`} stroke={INK} strokeWidth={R * 0.08} fill="none" strokeLinecap="round" />
  </g>);
};
const _OldPencil: React.FC<{ x: number; y: number; scale?: number; bob?: number; wink?: boolean }> = ({ x, y, scale = 1, bob = 0, wink }) => (
  <g transform={`translate(${x} ${y + bob}) rotate(-28) scale(${1.35 * scale})`}>
    <polygon points="0,0 -30,-70 30,-70" fill="#f6cf9a" stroke={INK} strokeWidth={4} />
    <polygon points="0,0 -10,-24 10,-24" fill="#444" />
    <rect x={-30} y={-300} width={60} height={232} rx={8} fill="#ffcf33" stroke={INK} strokeWidth={4} />
    <rect x={-30} y={-300} width={14} height={232} fill="#ffe27a" opacity={0.8} />
    <rect x={-31} y={-318} width={62} height={20} fill="#c4c4c4" stroke={INK} strokeWidth={4} />
    <rect x={-31} y={-362} width={62} height={46} rx={16} fill="#ff8fb1" stroke={INK} strokeWidth={4} />
    {/* the face sits on the pencil and turns with it */}
    <ellipse cx={-12} cy={-215} rx={10} ry={13} fill="#fff" stroke={INK} strokeWidth={3} />
    <circle cx={-10} cy={-212} r={5.5} fill={INK} />
    {wink ? <path d="M4 -214 q10 -9 20 0" stroke={INK} strokeWidth={4} fill="none" strokeLinecap="round" /> :
      <><ellipse cx={14} cy={-215} rx={10} ry={13} fill="#fff" stroke={INK} strokeWidth={3} /><circle cx={16} cy={-212} r={5.5} fill={INK} /></>}
    <ellipse cx={-22} cy={-192} rx={6} ry={4} fill="#ff8fb1" opacity={0.7} />
    <ellipse cx={24} cy={-192} rx={6} ry={4} fill="#ff8fb1" opacity={0.7} />
    <path d="M-10 -186 q11 14 22 0" stroke={INK} strokeWidth={4} fill="#c0392b" strokeLinecap="round" />
  </g>
);

/** Polo, the Mini Polo mascot (clay snow-leopard explorer), animated like clay stop-motion:
 *  squash-and-stretch hops, a soft contact shadow, a slight 3D tilt toward the viewer. */
const Polo: React.FC<{ x: number; y: number; h: number; at?: number; hop?: number; tilt?: number }> = ({ x, y, h, at = 0, hop = 0, tilt = 0 }) => {
  const f = useClay(), { fps } = useVideoConfig();
  const enter = spring({ frame: f - at * fps, fps, config: { damping: 8, stiffness: 120 } });
  const beat = hop ? Math.abs(Math.sin(((f - at * fps) / fps) * Math.PI * hop)) : 0;   // hops per second
  const squash = 1 - 0.07 * (1 - beat) * (hop ? 1 : 0);                                // lands = squashes
  const stretch = 1 + 0.05 * beat;
  const wobble = Math.sin(f / 9) * 2.5;
  const lift = beat * h * 0.08;
  return (
    <div style={{ position: "absolute", left: x - h * 0.45, top: y - h, width: h * 0.9, height: h, perspective: 900,
      opacity: enter > 0.02 ? 1 : 0 }}>
      <div style={{ position: "absolute", left: "15%", width: "70%", bottom: -h * 0.03, height: h * 0.06, borderRadius: "50%",
        background: "rgba(60,40,20,0.22)", transform: `scale(${(1 - beat * 0.25) * enter})`, filter: "blur(6px)" }} />
      <Img src={staticFile("kids/mini-polo.png")} style={{ position: "absolute", width: "100%", height: "100%", objectFit: "contain",
        transformOrigin: "50% 100%",
        transform: `translateY(${-lift}px) scale(${enter * squash * (1 / stretch) + (enter - 1) * 0}, ${enter * stretch / squash}) rotateY(${tilt + wobble * 2}deg) rotateZ(${wobble}deg)` }} />
    </div>
  );
};

const Logo: React.FC = () => (
  <div style={{ position: "absolute", right: 40, top: 26, padding: "10px 30px", borderRadius: 44, background: "#fff7e6",
    filter: "url(#clay)", fontFamily: BOLD, fontWeight: 700, fontSize: 50, transform: "rotate(-3deg)" }}>
    <span style={{ color: "#f39c12", WebkitTextStroke: "3px #f39c12" }}>mini</span> <span style={{ color: "#2e86de", WebkitTextStroke: "3px #2e86de" }}>Polo</span>
  </div>
);

const Paper: React.FC<{ guides?: { top: number; size: number } }> = ({ guides }) => (
  <svg width={KW} height={KH} style={{ position: "absolute" }}>
    <PencilDefs />
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#9fd8f5" /><stop offset="1" stopColor="#d9f1fb" /></linearGradient>
    <rect width={KW} height={KH} fill="url(#sky)" />
    <rect width={KW} height={KH} filter="url(#board)" opacity={0.55} />
    <g filter="url(#clay)">
      <circle cx={140} cy={130} r={66} fill="#ffd23f" />
      {Array.from({ length: 9 }, (_, k) => { const a = (k / 9) * Math.PI * 2; return <line key={k} x1={140 + 92 * Math.cos(a)} y1={130 + 92 * Math.sin(a)} x2={140 + 122 * Math.cos(a)} y2={130 + 122 * Math.sin(a)} stroke="#ffb02e" strokeWidth={20} strokeLinecap="round" />; })}
    </g>
    <g filter="url(#clay)">
      <path d="M1180 140 q20 -55 75 -32 q32 -44 88 -6 q56 0 44 50 q12 44 -50 44 h-130 q-55 0 -27 -56z" fill="#ffffff" />
      <path d="M560 90 q14 -38 52 -22 q22 -30 60 -4 q38 0 30 34 q8 30 -34 30 h-90 q-38 0 -18 -38z" fill="#ffffff" />
    </g>
    <g filter="url(#clay)">
      <path d="M0 1080 V960 q300 -110 620 -40 q300 -90 640 0 q330 -80 660 20 V1080 z" fill="#8fd16a" />
      <path d="M0 1080 V1010 q420 -60 900 -10 q500 -50 1020 10 V1080 z" fill="#6bbd4e" />
    </g>
    {guides && [0, 0.5, 1].map((k, i) => (
      <line key={i} x1={300} x2={KW - 300} y1={guides.top + guides.size * k} y2={guides.top + guides.size * k}
        stroke="#ffffff" strokeWidth={i === 1 ? 4 : 6} strokeDasharray={i === 1 ? "18 16" : undefined} opacity={0.65} strokeLinecap="round" />
    ))}
  </svg>
);

const RAINBOW = ["#e63b3b", "#f39c12", "#27ae60", "#2e86de", "#8e44ad"];
const Title: React.FC<{ text: string; y: number; size: number; color?: string; at?: number; left?: number }> = ({ text, y, size, at = 0, left }) => {
  const f = useClay(), { fps } = useVideoConfig();
  return <div style={{ position: "absolute", top: y, ...(left !== undefined ? { left, textAlign: "left" as const } : { width: KW, textAlign: "center" as const }),
    fontFamily: BOLD, fontWeight: 700, fontSize: size * 1.35, letterSpacing: 6, filter: "url(#clay)" }}>
    {text.split("").map((ch, i) => {
      const sp = spring({ frame: f - at * fps - i * 1.6, fps, config: { damping: 9, stiffness: 140 } });
      return <span key={i} style={{ display: "inline-block", color: ch === " " ? undefined : RAINBOW[i % RAINBOW.length],
        WebkitTextStroke: `${Math.round(size * 0.1)}px ${RAINBOW[i % RAINBOW.length]}`, paintOrder: "stroke fill",
        transform: `scale(${sp}) translateY(${(1 - sp) * 40 + jit(f, i, 1.2)}px) rotate(${jit(f, i + 7, 2)}deg)`, whiteSpace: "pre" }}>{ch}</span>;
    })}</div>;
};

// ---------- scenes ----------
const Intro: React.FC<{ s: any }> = ({ s }) => {
  const f = useClay(), { fps } = useVideoConfig();
  const pop = spring({ frame: f, fps, config: { damping: 9 } });
  const big = drawStrokes((LETTERS[s.letter] || []).map((st) => st.map(([x, y]) => [1120 + x * 3.6, 420 + y * 3.6] as P)), interpolate(f, [fps * 1.4, fps * 3.4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }), 58, s.color || "#e63b3b");
  return (<AbsoluteFill><Paper /><Title text={s.brand || "Mini Polo"} y={70} size={96} at={0.1} />
    <Title text={s.title} y={230} size={62} at={1.2} />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{big.paths}
      <Pip x={big.tip ? big.tip[0] : 1620} y={big.tip ? big.tip[1] : 820} scale={pop * 0.8} bob={big.tip ? 0 : Math.sin(f / 6) * 8} /></svg>
    <Polo x={430} y={1010} h={640} at={0.15} hop={1} tilt={-12} /><Logo /></AbsoluteFill>);
};

const Trace: React.FC<{ s: any }> = ({ s }) => {
  const f = useClay(), { fps, durationInFrames } = useVideoConfig();
  const size = 640, x0 = KW / 2 - size / 2, top = 300;
  const strokes = (LETTERS[s.letter] || []).map((st) => st.map(([x, y]) => [x0 + x * size / 100, top + y * size / 100 * 0.98] as P));
  const t = interpolate(f, [fps * 0.5, durationInFrames - fps * 1.2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const ghost = strokes.map((st, i) => <path key={i} d={d(st)} stroke="#ffffff" strokeWidth={34} fill="none" strokeLinecap="round" strokeDasharray="2 44" opacity={0.85} />);
  const dr = drawStrokes(strokes, t, 64, s.color || "#e63b3b");
  const nums = strokes.map((st, i) => <g key={i}><circle cx={st[0][0]} cy={st[0][1] - 34} r={24} fill="#fff" stroke={INK} strokeWidth={3} />
    <text x={st[0][0]} y={st[0][1] - 25} textAnchor="middle" fontFamily={BOLD} fontSize={28} fill={INK}>{i + 1}</text></g>);
  return (<AbsoluteFill><Paper guides={{ top, size }} /><Title text={s.title} y={110} size={80} left={120} />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{ghost}{dr.paths}{t < 0.05 && nums}
      <Pip x={dr.tip ? dr.tip[0] : x0 + size + 160} y={dr.tip ? dr.tip[1] : top + size} bob={dr.tip ? 0 : Math.sin(f / 6) * 8} wink={!dr.tip && t >= 1} /></svg><Logo /></AbsoluteFill>);
};

const DrawObject: React.FC<{ s: any }> = ({ s }) => {
  const f = useClay(), { fps, durationInFrames } = useVideoConfig();
  const o = (OBJECTS[s.object] || apple)();
  const sc = 3.9, ox = KW / 2 - 100 * sc - 300, oy = 230;
  const tr = (pts: P[]) => pts.map(([x, y]) => [ox + x * sc, oy + y * sc] as P);
  const t = interpolate(f, [fps * 0.3, durationInFrames * 0.55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fillIn = interpolate(f, [durationInFrames * 0.55, durationInFrames * 0.7], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  // clay sculpt: each body part pops in with squash-and-stretch, then thin parts (stem, legs) roll out as snakes
  const bodies = o.fillPath ? [o.fillPath] : o.strokes.slice(0, 3);
  const thin = o.fillPath ? o.strokes.slice(1, 2) : o.strokes.slice(3);
  const cx = ox + 100 * sc, cy = oy + 110 * sc;
  const fills = bodies.map((pts, i) => {
    const sp = spring({ frame: f - fps * (0.3 + i * 0.45), fps, config: { damping: 7, stiffness: 120 } });
    const sq = 1 + 0.18 * Math.sin(Math.min(1, sp) * Math.PI);
    return <g key={i} transform={`translate(${cx} ${cy + jit(f, i)}) scale(${sp * sq} ${sp / sq}) translate(${-cx} ${-cy})`}>
      <path d={d(tr(pts)) + " Z"} fill={o.fill} /></g>;
  });
  const dr = drawStrokes(thin.map(tr), t, 30, o.fillPath ? "#7a4a22" : o.fill);
  const leafPop = spring({ frame: f - durationInFrames * 0.5, fps, config: { damping: 7 } });
  const extra = ((o as any).extra || []).map((e: any, i: number) => {
    const [lx, ly] = tr([e.pts[0]])[0];
    return <g key={"x" + i} transform={`translate(${lx} ${ly}) scale(${leafPop}) translate(${-lx} ${-ly})`}><path d={d(tr(e.pts)) + " Z"} fill={e.fill} /></g>;
  });
  const word: string = s.word || "";
  const first = word.slice(0, 1), rest = word.slice(1);
  return (<AbsoluteFill><Paper />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{dr.paths}<g filter="url(#clay)">{fills}{extra}</g>
      <Pip x={dr.tip ? dr.tip[0] : ox + 260 * sc} y={dr.tip ? dr.tip[1] : oy + 180 * sc} bob={dr.tip ? 0 : Math.sin(f / 6) * 8} /></svg>
    <div style={{ position: "absolute", left: KW / 2 + 140, top: 360, fontFamily: BOLD, fontWeight: 700, fontSize: 280, color: "#5a4a8a", opacity: fillIn > 0.02 ? 1 : 0,
      WebkitTextStroke: "22px #5a4a8a", paintOrder: "stroke fill", filter: "url(#clay)",
      transform: `scale(${spring({ frame: f - durationInFrames * 0.55, fps, config: { damping: 7 } })})`, transformOrigin: "left center" }}>
      <span style={{ color: s.color || "#e63b3b", WebkitTextStroke: `22px ${s.color || "#e63b3b"}` }}>{first}</span>{rest}</div>
    <Title text={s.title} y={80} size={84} at={0} /><Logo /></AbsoluteFill>);
};

const Phonics: React.FC<{ s: any }> = ({ s }) => {
  const f = useClay(), { fps } = useVideoConfig();
  const beats: string[] = s.beats || [];
  return (<AbsoluteFill><Paper />
    <Title text={s.title} y={110} size={72} />
    <div style={{ position: "absolute", top: 380, width: KW, display: "flex", justifyContent: "center", gap: 90 }}>
      {beats.map((b, i) => {
        const at = (s.beatAt || 0.8) * fps + i * (s.beatGap || 1.1) * fps;
        const sp = spring({ frame: f - at, fps, config: { damping: 7, stiffness: 160 } });
        const c = i % 2 ? "#3f7fd6" : s.color || "#e63b3b";
        return <div key={i} style={{ fontFamily: BOLD, fontWeight: 700, fontSize: 170, color: c, WebkitTextStroke: `16px ${c}`, paintOrder: "stroke fill", filter: "url(#clay)",
          transform: `scale(${0.2 + 0.8 * sp}) translateY(${-30 * Math.sin(Math.min(1, sp) * Math.PI)}px)`, opacity: sp > 0.02 ? 1 : 0 }}>{b}</div>;
      })}
    </div><Polo x={1640} y={1040} h={430} at={0.2} hop={2} tilt={10} /><Logo /></AbsoluteFill>);
};

const Outro: React.FC<{ s: any }> = ({ s }) => {
  const f = useClay(), { fps } = useVideoConfig();
  const stars = Array.from({ length: 9 }, (_, i) => {
    const sp = spring({ frame: f - i * 4, fps, config: { damping: 8 } });
    const a = (i / 9) * Math.PI * 2, r = 380 * sp;
    const cx = KW / 2 + r * Math.cos(a), cy = 560 + r * 0.6 * Math.sin(a);
    const pts = Array.from({ length: 10 }, (_, k) => { const rr = k % 2 ? 22 : 52, aa = -Math.PI / 2 + k * Math.PI / 5; return `${cx + rr * Math.cos(aa)},${cy + rr * Math.sin(aa)}`; }).join(" ");
    return <polygon key={i} points={pts} fill={["#ffcf33", "#ff8fb1", "#7cd67c", "#6fb8ff"][i % 4]} strokeLinejoin="round" stroke={["#ffcf33", "#ff8fb1", "#7cd67c", "#6fb8ff"][i % 4]} strokeWidth={18} />;
  });
  return (<AbsoluteFill><Paper /><svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs /><g filter="url(#clay)">{stars}</g>
    </svg><Polo x={KW / 2} y={1040} h={680} at={0} hop={1.6} tilt={0} />
    <Title text={s.title} y={110} size={110} /><Logo /></AbsoluteFill>);
};

const SCENES: Record<string, React.FC<{ s: any }>> = { intro: Intro, trace: Trace, draw: DrawObject, phonics: Phonics, outro: Outro };

export const KidsLesson: React.FC = () => {
  const { fps } = useVideoConfig();
  let at = 0;
  return (
    <AbsoluteFill style={{ background: "#bfe6f7" }}>
      <svg width={0} height={0} style={{ position: "absolute" }}><PencilDefs /></svg>
      {((data as any).scenes || []).map((s: any, i: number) => {
        const from = Math.round(at * fps), dur = Math.max(1, Math.round((s.duration || 3) * fps));
        at += s.duration || 3;
        const C = SCENES[s.type] || Intro;
        return (<Sequence key={i} from={from} durationInFrames={dur}>
          <C s={s} />
          {s.audio && <Audio src={staticFile(s.audio)} />}
        </Sequence>);
      })}
    </AbsoluteFill>
  );
};
