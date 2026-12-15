import { geoMercator, geoPath, GeoProjection } from "d3-geo";
import { feature } from "topojson-client";
// India's official borders (all of J&K and Ladakh incl. PoK, Gilgit-Baltistan, Aksai Chin; Arunachal), Natural Earth
// "India point of view", 1:50m. Built by scripts/build-india-atlas.mjs; same names as world-atlas.
// @ts-ignore json import
import topo from "../geo/countries-ind-50m.json";
import { W, H } from "./anim";
// @ts-ignore json import (historical borders, see data/HISTORY_LICENSE.md)
import history from "../data/history.json";

const fc: any = feature(topo as any, (topo as any).objects.countries);
export const COUNTRIES: { name: string; f: any }[] = fc.features.map((f: any) => ({ name: f.properties.name, f }));

export function find(names: string[]) {
  const set = new Set(names.map((n) => n.toLowerCase()));
  const hits = COUNTRIES.filter((c) => set.has(c.name.toLowerCase()));
  const missing = names.filter((n) => !hits.some((h) => h.name.toLowerCase() === n.toLowerCase()));
  if (missing.length) console.warn("Unknown country names:", missing, "— see src/geo/countries-ind-50m.json names");
  return hits;
}

/** Projection framing the focus countries with some margin. */
export function projectionFor(focus: string[], margin = 0.18): GeoProjection {
  const feats = find(focus).map((c) => c.f);
  const p = geoMercator();
  const mx = W * margin, my = H * margin;
  p.fitExtent([[mx, my], [W - mx, H - my]], { type: "FeatureCollection", features: feats.length ? feats : fc.features } as any);
  return p;
}

export function pathFor(p: GeoProjection) {
  return geoPath(p);
}

/* ---- historical borders: optional era layer (src/data/history.json, built by scripts/build_history.py) ---- */
export type HFeat = { n: string; s: string; g: any };
const HIST = history as unknown as Record<string, HFeat[]>;
const HYEARS = Object.keys(HIST).map(Number).sort((a, b) => a - b);
export const nearestEra = (y: number) => HYEARS.reduce((b, c) => (Math.abs(c - y) < Math.abs(b - y) ? c : b));
/** Same rule as factory/quality_gate.py: a state matches when its name (or ruler) contains the realm text. */
export function eraMatch(year: number, realm: string) {
  const all = HIST[String(nearestEra(year))] ?? [];
  const r = realm.trim().toLowerCase();
  const re = new RegExp(`\\b${r.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`);  // whole words: "han" must not match "Kushan"
  const hit = r ? all.filter((f) => re.test(`${f.n} ${f.s}`.toLowerCase())) : [];
  return { all, hit };
}
export const asFeature = (g: any) => ({ type: "Feature", properties: {}, geometry: g }) as any;
/** Pieces to frame: if a realm also has far-away bits across the antimeridian (Russia's Chukotka), frame only the main side. */
export function fitPieces(hit: HFeat[]) {
  const polys = hit.flatMap((f) => f.g.coordinates.map((c: any) => ({ type: "Polygon", coordinates: c })));
  const lon = (pg: any) => pg.coordinates[0].reduce((s: number, q: number[]) => s + q[0], 0) / pg.coordinates[0].length;
  const east = polys.filter((pg) => lon(pg) >= 0), west = polys.filter((pg) => lon(pg) < 0);
  const lons = polys.map(lon);
  if (east.length && west.length && Math.max(...lons) - Math.min(...lons) > 200) return (east.length >= west.length ? east : west).map(asFeature);
  return hit.map((f) => asFeature(f.g));
}
