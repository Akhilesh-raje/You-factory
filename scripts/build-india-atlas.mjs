/**
 * Builds src/geo/countries-ind-{50m,110m}.json: world country borders as India officially shows them
 * (Natural Earth "India point of view" data: all of Jammu & Kashmir and Ladakh incl. PoK, Gilgit-Baltistan and
 * Aksai Chin, and Arunachal Pradesh, are India). Same TopoJSON shape and country names as world-atlas, so
 * src/lib/geo.ts can swap it in. Run by .github/workflows/india-map-data.yml (needs network), output is committed.
 *   node scripts/build-india-atlas.mjs <ne_50m_ind.geojson> <ne_110m_ind.geojson>
 */
import fs from "node:fs";
import { topology } from "topojson-server";
import { feature } from "topojson-client";
import { geoArea, geoContains, geoBounds } from "d3-geo";
import { createRequire } from "node:module";
const wa50 = JSON.parse(fs.readFileSync(createRequire(import.meta.url).resolve("world-atlas/countries-50m.json"), "utf8"));

// keep world-atlas spellings (episodes and the quality gate use them), matched by ISO numeric id, then by name
const waNames = new Map(), waByName = new Set();
for (const g of wa50.objects.countries.geometries) { if (g.id) waNames.set(String(g.id).padStart(3, "0"), g.properties.name); waByName.add(g.properties.name); }

function rewind(geom) { // d3 wants clockwise outer rings; a polygon covering > half the globe is wound the wrong way
  const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.coordinates;
  for (const rings of polys) {
    if (geoArea({ type: "Polygon", coordinates: rings }) > 2 * Math.PI) for (const r of rings) r.reverse();
  }
  return geom;
}

function build(src, out) {
  const fc = JSON.parse(fs.readFileSync(src, "utf8"));
  const feats = [];
  for (const f of fc.features) {
    if (!f.geometry) continue;
    const p = f.properties;
    const iso = String(p.ISO_N3 ?? p.ISO_N3_EH ?? "").padStart(3, "0");
    let name = p.NAME;
    if (!waByName.has(name) && waNames.has(iso) && iso !== "-99") name = waNames.get(iso);
    feats.push({ type: "Feature", id: iso === "-99" ? undefined : iso, properties: { name }, geometry: rewind(f.geometry) });
  }
  const topo = topology({ countries: { type: "FeatureCollection", features: feats } }, 1e5);
  fs.writeFileSync(out, JSON.stringify(topo));
  // self-check: the borders must actually be India's official ones
  const back = feature(topo, topo.objects.countries).features;
  const get = (n) => back.find((x) => x.properties.name === n);
  const india = get("India"), pak = get("Pakistan"), china = get("China");
  const checks = [
    ["Gilgit (Gilgit-Baltistan) is India", india, [74.31, 35.92], true],
    ["Muzaffarabad (PoK) is India", india, [73.47, 34.37], true],
    ["Aksai Chin is India", india, [79.5, 35.2], true],
    ["Tawang (Arunachal) is India", india, [91.86, 27.59], true],
    ["Siliguri is India", india, [88.43, 26.73], true],
    ["Gilgit is not Pakistan", pak, [74.31, 35.92], false],
    ["Muzaffarabad is not Pakistan", pak, [73.47, 34.37], false],
    ["Aksai Chin is not China", china, [79.5, 35.2], false],
    ["Lahore is Pakistan", pak, [74.35, 31.55], true],
    ["Beijing is China", china, [116.4, 39.9], true],
  ];
  let bad = 0;
  for (const [what, f, pt, want] of checks) {
    const ok = !!f && geoContains(f, pt) === want;
    if (!ok) bad++;
    console.log(`${ok ? "ok  " : "FAIL"} ${what}`);
  }
  const missing = [...waByName].filter((n) => !get(n));
  console.log(out, feats.length, "countries,", (fs.statSync(out).size / 1024).toFixed(0), "KB, India bounds", JSON.stringify(geoBounds(india)));
  if (missing.length) console.log("world-atlas names not in new data:", missing.join(", "));
  if (bad) { console.error(`${bad} border checks failed for ${src}`); process.exit(1); }
}

fs.mkdirSync("src/geo", { recursive: true });
build(process.argv[2], "src/geo/countries-ind-50m.json");
build(process.argv[3], "src/geo/countries-ind-110m.json");
