#!/usr/bin/env python3
"""
Fetches Natural Earth 50m land GeoJSON (Public Domain), clips polygons to the
3 Project Ocean study regions, ensures small SWIO atolls are covered, rounds
coordinates to 3 decimals (~100 m precision), and saves:
  app/static/data/coastlines.geojson
"""

import json
import math
import os
import urllib.request

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT_DIR, "app", "static", "data", "coastlines.geojson")
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_land.geojson"

# Study region bounding boxes: (min_lon, min_lat, max_lon, max_lat)
REGIONS = {
    "med": (5.0, 30.0, 28.0, 48.0),
    "swio": (32.0, -28.0, 60.0, -4.0),
    "calcofi": (-128.0, 24.0, -112.0, 42.0),
}

# Small SWIO study islands fallback outlines (used only if absent at 50m res)
SWIO_FALLBACK_ISLANDS = [
    ("Aldabra", 46.35, -9.42, 0.16, 0.06),
    ("Europa", 40.36, -22.36, 0.04, 0.035),
    ("Mayotte", 45.16, -12.82, 0.09, 0.13),
    ("Reunion", 55.53, -21.12, 0.30, 0.25),
]


def clip_polygon_edge(pts, inside_fn, intersect_fn):
    if not pts:
        return []
    out = []
    prev = pts[-1]
    prev_in = inside_fn(prev)
    for cur in pts:
        cur_in = inside_fn(cur)
        if cur_in:
            if not prev_in:
                out.append(intersect_fn(prev, cur))
            out.append(cur)
        elif prev_in:
            out.append(intersect_fn(prev, cur))
        prev = cur
        prev_in = cur_in
    return out


def clip_ring_to_bbox(ring, bbox):
    min_x, min_y, max_x, max_y = bbox
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]

    # Quick reject
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if max(xs) < min_x or min(xs) > max_x or max(ys) < min_y or min(ys) > max_y:
        return None

    # Sutherland-Hodgman clip against 4 box edges
    def interp_x(a, b, x):
        dx = b[0] - a[0]
        t = 0.0 if abs(dx) < 1e-12 else (x - a[0]) / dx
        return (x, a[1] + t * (b[1] - a[1]))

    def interp_y(a, b, y):
        dy = b[1] - a[1]
        t = 0.0 if abs(dy) < 1e-12 else (y - a[1]) / dy
        return (a[0] + t * (b[0] - a[0]), y)

    pts = clip_polygon_edge(pts, lambda p: p[0] >= min_x, lambda a, b: interp_x(a, b, min_x))
    pts = clip_polygon_edge(pts, lambda p: p[0] <= max_x, lambda a, b: interp_x(a, b, max_x))
    pts = clip_polygon_edge(pts, lambda p: p[1] >= min_y, lambda a, b: interp_y(a, b, min_y))
    pts = clip_polygon_edge(pts, lambda p: p[1] <= max_y, lambda a, b: interp_y(a, b, max_y))

    if len(pts) < 3:
        return None

    # Round to 3 decimals and drop consecutive duplicates
    rounded = []
    for x, y in pts:
        rp = [round(x, 3), round(y, 3)]
        if not rounded or rp != rounded[-1]:
            rounded.append(rp)
    if len(rounded) >= 2 and rounded[0] == rounded[-1]:
        rounded.pop()
    if len(rounded) < 3:
        return None
    rounded.append(rounded[0])
    return rounded


def ring_has_point_near(ring, lon, lat, tol_deg=0.25):
    for x, y in ring:
        if abs(x - lon) <= tol_deg and abs(y - lat) <= tol_deg:
            return True
    return False


def make_ellipse_ring(lon, lat, rx, ry, n=16):
    pts = []
    for i in range(n):
        ang = 2.0 * math.pi * i / n
        pts.append([round(lon + rx * math.cos(ang), 3), round(lat + ry * math.sin(ang), 3)])
    pts.append(pts[0])
    return pts


def extract_rings(geom):
    gtype = geom.get("type")
    coords = geom.get("coordinates", [])
    if gtype == "Polygon":
        return [coords[0]] if coords else []
    if gtype == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def main():
    print(f"Downloading {NE_URL} ...")
    req = urllib.request.Request(NE_URL, headers={"User-Agent": "project-ocean-fetcher/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    out_features = []
    swio_rings = []

    for region_name, bbox in REGIONS.items():
        r_count = 0
        for feat in raw.get("features", []):
            geom = feat.get("geometry") or {}
            for ring in extract_rings(geom):
                clipped = clip_ring_to_bbox(ring, bbox)
                if clipped is None:
                    continue
                out_features.append({
                    "type": "Feature",
                    "properties": {"region": region_name, "source": "natural_earth_50m"},
                    "geometry": {"type": "Polygon", "coordinates": [clipped]},
                })
                r_count += 1
                if region_name == "swio":
                    swio_rings.append(clipped)
        print(f"  Region {region_name}: {r_count} land polygons")

    # Ensure small SWIO study islands have visible polygon outlines
    for name, lon, lat, rx, ry in SWIO_FALLBACK_ISLANDS:
        covered = any(ring_has_point_near(r, lon, lat, tol_deg=max(rx, ry) + 0.08) for r in swio_rings)
        if not covered:
            out_features.append({
                "type": "Feature",
                "properties": {"region": "swio", "source": "reef_outline", "name": name},
                "geometry": {"type": "Polygon", "coordinates": [make_ellipse_ring(lon, lat, rx, ry)]},
            })
            print(f"  Added reef_outline fallback for {name}")
        else:
            print(f"  Island {name} already covered in Natural Earth 50m")

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    payload = {"type": "FeatureCollection", "features": out_features}
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, separators=(",", ":"))
    sz_kb = os.path.getsize(OUT_PATH) / 1024.0
    print(f"Wrote {OUT_PATH} ({len(out_features)} features, {sz_kb:.1f} KB)")


if __name__ == "__main__":
    main()
