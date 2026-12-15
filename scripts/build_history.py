"""Build src/data/history.json (compact historical borders) from aourednik/historical-basemaps (GPL-3.0).
  python scripts/build_history.py /path/to/historical-basemaps
Keeps ~20 key years, rounds + simplifies the outlines (Douglas-Peucker) and drops specks, so the file stays small."""
import json, sys, os
import numpy as np
SRC = sys.argv[1]
YEARS = [-500, 100, 400, 800, 1000, 1200, 1400, 1530, 1600, 1700, 1800, 1880, 1914, 1945]
TOL = float(os.environ.get("TOL", "0.06")); MIN_AREA = float(os.environ.get("MIN_AREA", "0.02"))

def rdp(p, tol):
    keep = np.zeros(len(p), bool); keep[0] = keep[-1] = True; st = [(0, len(p) - 1)]
    while st:
        a, b = st.pop()
        if b <= a + 1: continue
        s, e = p[a], p[b]; d = e - s; n = np.hypot(*d)
        q = p[a + 1:b] - s
        dist = np.hypot(q[:, 0], q[:, 1]) if n == 0 else np.abs(d[0] * q[:, 1] - d[1] * q[:, 0]) / n
        i = int(np.argmax(dist))
        if dist[i] > tol: k = a + 1 + i; keep[k] = True; st += [(a, k), (k, b)]
    return p[keep]

def area(r):
    x, y = r[:, 0], r[:, 1]; return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2

def signed(r):
    x, y = r[:, 0], r[:, 1]; return (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2

def ring(r, hole=False):
    p = np.array(r, float)
    if len(p) < 4: return None
    q = rdp(p, TOL)
    if len(q) < 4 or area(q) < (MIN_AREA if not hole else MIN_AREA * 3): return None
    # d3-geo winding: exterior rings clockwise (negative planar area), holes counter-clockwise
    if (signed(q) > 0) != hole: q = q[::-1]
    return [[round(float(x), 2), round(float(y), 2)] for x, y in q]

out = {}
for y in YEARS:
    fn = f"{SRC}/geojson/world_{'bc' + str(-y) if y < 0 else y}.geojson"
    if not os.path.exists(fn): print("missing", fn); continue
    feats = []
    for f in json.load(open(fn))["features"]:
        g = f.get("geometry")
        if not g: continue
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]] if g["type"] == "Polygon" else []
        keep = []
        for poly in polys:
            r0 = ring(poly[0])
            if r0: keep.append([r0] + [h for h in (ring(x, True) for x in poly[1:]) if h])
        if not keep: continue
        pr = f["properties"]
        feats.append({"n": pr.get("NAME") or pr.get("SUBJECTO") or "", "s": pr.get("SUBJECTO") or "",
                      "g": {"type": "MultiPolygon", "coordinates": keep}})
    out[str(y)] = feats
    print(y, len(feats), "features", round(len(json.dumps(out[str(y)], separators=(",", ":"))) / 1024), "KB", flush=True)
json.dump(out, open("src/data/history.json", "w"), separators=(",", ":"))
print("total", round(os.path.getsize("src/data/history.json") / 1e6, 2), "MB")
