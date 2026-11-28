#!/usr/bin/env python3
"""One-off: list public camera images for SD, MT, SC (Iteris public feeds) and check they load."""
import json, urllib.request
UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60)
    return r.status, r.headers.get("content-type", ""), r.read()
out = {}
for st in ("sd", "mt", "sc"):
    _, _, b = get(f"https://{st}.cdn.iteris-atis.com/geojson/icons/metadata/icons.cameras.geojson")
    cams = []
    for f in json.loads(b)["features"]:
        p, g = f["properties"], f["geometry"]["coordinates"]
        if st == "sc":
            route = str(p.get("route") or "")
            if not (route.startswith("I-") or route.startswith("US")) or not p.get("image_url"):
                continue
            cams.append([p["image_url"], f"{p.get('description') or ''}".strip(), round(g[1], 4), round(g[0], 4)])
        else:
            c0 = (p.get("cameras") or [{}])[0]
            if not c0.get("image"):
                continue
            cams.append([c0["image"], (c0.get("description") or p.get("description") or "").strip(), round(g[1], 4), round(g[0], 4)])
    ok = 0
    for c in cams[:3]:
        try:
            s, ct, _ = get(c[0]); ok += s == 200 and ct.startswith("image")
        except Exception as e:
            print("img fail", st, c[0], e)
    print(f"CAMS {st} n={len(cams)} imgok={ok}/3")
    out[st.upper()] = cams
for st, cams in out.items():
    for c in cams:
        print("CAM " + json.dumps([st] + c, separators=(",", ":")))
