/**
 * KidsLesson: pencil-drawing lessons for ages 1-6 (letters, words, phonics).
 * Everything is drawn live: lines appear as if a pencil is drawing them, Pip the Pencil rides the tip,
 * then the shape is coloured in like crayon. Paper with handwriting guide lines.
 * Data: src/kids_timeline.json  { scenes: [{ type, duration, audio, ...props }] }
 */
import React from "react";
import { AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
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
  return { strokes: [body, line([100, 40], [108, 8], 12), arc(130, 22, 22, 10, Math.PI, Math.PI * 2.1, 24)], fill: "#e63b3b", fillPath: body };
};
const ant = (): Obj => {
  const b1 = arc(45, 110, 26, 22, 0, Math.PI * 2), b2 = arc(95, 108, 22, 18, 0, Math.PI * 2), b3 = arc(140, 100, 20, 18, 0, Math.PI * 2);
  const legs = [line([80, 120], [62, 160], 8), line([95, 124], [95, 165], 8), line([110, 120], [128, 160], 8),
                line([148, 84], [165, 55], 8), line([136, 84], [140, 50], 8)];
  return { strokes: [b1, b2, b3, ...legs], fill: "#4a3423", fillPath: undefined };
};
const OBJECTS: Record<string, () => Obj> = { apple, ant };

// ---------- the pencil look ----------
const PencilDefs: React.FC = () => (
  <defs>
    <filter id="pencil" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" result="n" />
      <feDisplacementMap in="SourceGraphic" in2="n" scale="3.2" />
    </filter>
    <filter id="crayon" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.55" numOctaves="3" seed="7" result="n" />
      <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.6 1.4" result="grain" />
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
      <g key={i}>
        <path d={d(pts)} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" strokeLinejoin="round" filter="url(#pencil)" opacity={0.92} />
        <path d={d(pts.map(([x, y]) => [x + 1.4, y + 1.1] as P))} stroke={color} strokeWidth={width * 0.45} fill="none" strokeLinecap="round" opacity={0.35} filter="url(#pencil)" />
      </g>
    );
  });
  if (!tip && t >= 1) tip = null;
  return { paths, tip: tip as P | null };
}

/** Pip the Pencil: a friendly yellow pencil whose tip sits exactly at (x, y). */
const Pip: React.FC<{ x: number; y: number; scale?: number; bob?: number; wink?: boolean }> = ({ x, y, scale = 1, bob = 0, wink }) => (
  <g transform={`translate(${x} ${y + bob}) rotate(-35) scale(${scale})`}>
    <polygon points="0,0 -18,-46 18,-46" fill="#f2c38f" stroke={INK} strokeWidth={3} />
    <polygon points="0,0 -6,-15 6,-15" fill="#444" />
    <rect x={-18} y={-250} width={36} height={204} rx={4} fill="#ffcf33" stroke={INK} strokeWidth={3} />
    <rect x={-18} y={-262} width={36} height={16} fill="#b9b9b9" stroke={INK} strokeWidth={3} />
    <rect x={-18} y={-296} width={36} height={36} rx={10} fill="#ff8fb1" stroke={INK} strokeWidth={3} />
    <g transform="rotate(35)">
      <circle cx={52} cy={-150} r={9} fill="#fff" stroke={INK} strokeWidth={2.5} />
      <circle cx={53} cy={-149} r={4.5} fill={INK} />
      {wink ? <path d="M70 -150 q8 -6 16 0" stroke={INK} strokeWidth={3} fill="none" /> :
        <><circle cx={78} cy={-150} r={9} fill="#fff" stroke={INK} strokeWidth={2.5} /><circle cx={79} cy={-149} r={4.5} fill={INK} /></>}
      <path d="M55 -128 q12 12 24 0" stroke={INK} strokeWidth={3} fill="none" strokeLinecap="round" />
    </g>
  </g>
);

const Paper: React.FC<{ guides?: { top: number; size: number } }> = ({ guides }) => (
  <svg width={KW} height={KH} style={{ position: "absolute" }}>
    <PencilDefs />
    <rect width={KW} height={KH} fill="#fbf6ea" />
    <rect width={KW} height={KH} filter="url(#paper)" />
    {guides && [0, 0.5, 1].map((k, i) => (
      <line key={i} x1={160} x2={KW - 160} y1={guides.top + guides.size * k} y2={guides.top + guides.size * k}
        stroke={i === 1 ? "#9cc3e6" : "#6fa8dc"} strokeWidth={i === 1 ? 3 : 4} strokeDasharray={i === 1 ? "18 14" : undefined} opacity={0.7} />
    ))}
  </svg>
);

const Title: React.FC<{ text: string; y: number; size: number; color?: string; at?: number }> = ({ text, y, size, color = INK, at = 0 }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig();
  const chars = Math.floor(Math.max(0, f - at * fps) / 2.2);  // hand-written, letter by letter
  return <div style={{ position: "absolute", top: y, width: KW, textAlign: "center", fontFamily: HAND, fontSize: size, color }}>{text.slice(0, chars)}</div>;
};

// ---------- scenes ----------
const Intro: React.FC<{ s: any }> = ({ s }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig();
  const pop = spring({ frame: f, fps, config: { damping: 9 } });
  const big = drawStrokes((LETTERS[s.letter] || []).map((st) => st.map(([x, y]) => [810 + x * 3, 300 + y * 3] as P)), interpolate(f, [fps * 0.6, fps * 2.4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }), 16, s.color || "#e63b3b");
  return (<AbsoluteFill><Paper /><Title text={s.title} y={110} size={92} at={0.2} />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{big.paths}
      <Pip x={big.tip ? big.tip[0] : 1420} y={big.tip ? big.tip[1] : 760} scale={pop} bob={big.tip ? 0 : Math.sin(f / 6) * 8} /></svg></AbsoluteFill>);
};

const Trace: React.FC<{ s: any }> = ({ s }) => {
  const f = useCurrentFrame(), { fps, durationInFrames } = useVideoConfig();
  const size = 420, x0 = KW / 2 - size / 2, top = 330;
  const strokes = (LETTERS[s.letter] || []).map((st) => st.map(([x, y]) => [x0 + x * size / 100, top + y * size / 100 * 0.98] as P));
  const t = interpolate(f, [fps * 0.5, durationInFrames - fps * 1.2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const ghost = strokes.map((st, i) => <path key={i} d={d(st)} stroke="#d9cfbd" strokeWidth={34} fill="none" strokeLinecap="round" strokeDasharray="2 22" />);
  const dr = drawStrokes(strokes, t, 30, s.color || "#e63b3b");
  const nums = strokes.map((st, i) => <g key={i}><circle cx={st[0][0]} cy={st[0][1] - 34} r={24} fill="#fff" stroke={INK} strokeWidth={3} />
    <text x={st[0][0]} y={st[0][1] - 25} textAnchor="middle" fontFamily={BOLD} fontSize={28} fill={INK}>{i + 1}</text></g>);
  return (<AbsoluteFill><Paper guides={{ top, size }} /><Title text={s.title} y={90} size={80} />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{ghost}{dr.paths}{t < 0.05 && nums}
      <Pip x={dr.tip ? dr.tip[0] : x0 + size + 140} y={dr.tip ? dr.tip[1] : top + size} bob={dr.tip ? 0 : Math.sin(f / 6) * 8} wink={!dr.tip && t >= 1} /></svg></AbsoluteFill>);
};

const DrawObject: React.FC<{ s: any }> = ({ s }) => {
  const f = useCurrentFrame(), { fps, durationInFrames } = useVideoConfig();
  const o = (OBJECTS[s.object] || apple)();
  const sc = 3.2, ox = KW / 2 - 100 * sc - 260, oy = 250;
  const tr = (pts: P[]) => pts.map(([x, y]) => [ox + x * sc, oy + y * sc] as P);
  const t = interpolate(f, [fps * 0.3, durationInFrames * 0.55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fillIn = interpolate(f, [durationInFrames * 0.55, durationInFrames * 0.7], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const dr = drawStrokes(o.strokes.map(tr), t, 9);
  const fills = (o.fillPath ? [o.fillPath] : o.strokes.slice(0, 3)).map((pts, i) =>
    <path key={i} d={d(tr(pts)) + " Z"} fill={o.fill} opacity={0.85 * fillIn} filter="url(#crayon)" />);
  const word: string = s.word || "";
  const first = word.slice(0, 1), rest = word.slice(1);
  return (<AbsoluteFill><Paper />
    <svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{fills}{dr.paths}
      <Pip x={dr.tip ? dr.tip[0] : ox + 260 * sc} y={dr.tip ? dr.tip[1] : oy + 180 * sc} bob={dr.tip ? 0 : Math.sin(f / 6) * 8} /></svg>
    <div style={{ position: "absolute", left: KW / 2 + 120, top: 380, fontFamily: HAND, fontSize: 210, color: INK, opacity: fillIn }}>
      <span style={{ color: s.color || "#e63b3b" }}>{first}</span>{rest}</div>
    <Title text={s.title} y={80} size={84} at={0} /></AbsoluteFill>);
};

const Phonics: React.FC<{ s: any }> = ({ s }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig();
  const beats: string[] = s.beats || [];
  return (<AbsoluteFill><Paper />
    <div style={{ position: "absolute", top: 120, width: KW, textAlign: "center", fontFamily: HAND, fontSize: 90, color: INK }}>{s.title}</div>
    <div style={{ position: "absolute", top: 380, width: KW, display: "flex", justifyContent: "center", gap: 90 }}>
      {beats.map((b, i) => {
        const at = (s.beatAt || 0.8) * fps + i * (s.beatGap || 1.1) * fps;
        const sp = spring({ frame: f - at, fps, config: { damping: 7, stiffness: 160 } });
        return <div key={i} style={{ fontFamily: BOLD, fontSize: 170, color: i % 2 ? "#3f7fd6" : s.color || "#e63b3b",
          transform: `scale(${0.2 + 0.8 * sp}) translateY(${-30 * Math.sin(Math.min(1, sp) * Math.PI)}px)`, opacity: sp > 0.02 ? 1 : 0 }}>{b}</div>;
      })}
    </div></AbsoluteFill>);
};

const Outro: React.FC<{ s: any }> = ({ s }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig();
  const stars = Array.from({ length: 9 }, (_, i) => {
    const sp = spring({ frame: f - i * 4, fps, config: { damping: 8 } });
    const a = (i / 9) * Math.PI * 2, r = 380 * sp;
    const cx = KW / 2 + r * Math.cos(a), cy = 560 + r * 0.6 * Math.sin(a);
    const pts = Array.from({ length: 10 }, (_, k) => { const rr = k % 2 ? 22 : 52, aa = -Math.PI / 2 + k * Math.PI / 5; return `${cx + rr * Math.cos(aa)},${cy + rr * Math.sin(aa)}`; }).join(" ");
    return <polygon key={i} points={pts} fill={["#ffcf33", "#ff8fb1", "#7cd67c", "#6fb8ff"][i % 4]} stroke={INK} strokeWidth={3} filter="url(#pencil)" />;
  });
  return (<AbsoluteFill><Paper /><svg width={KW} height={KH} style={{ position: "absolute" }}><PencilDefs />{stars}
    <Pip x={KW / 2 + 40} y={700} scale={1.15} bob={Math.sin(f / 5) * 10} wink /></svg>
    <Title text={s.title} y={170} size={110} /></AbsoluteFill>);
};

const SCENES: Record<string, React.FC<{ s: any }>> = { intro: Intro, trace: Trace, draw: DrawObject, phonics: Phonics, outro: Outro };

export const KidsLesson: React.FC = () => {
  const { fps } = useVideoConfig();
  let at = 0;
  return (
    <AbsoluteFill style={{ background: "#fbf6ea" }}>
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
