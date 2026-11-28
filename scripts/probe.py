#!/usr/bin/env python3
"""One-off probe: print samples of public data feeds (GitHub Actions log only)."""
import gzip, json, urllib.request, collections
UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60)
    b = r.read()
    if b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
    return json.loads(b.decode("utf-8", "replace"))
def show(name, f):
    try: print("==", name, f(), flush=True)
    except Exception as e: print("==", name, "ERR", e, flush=True)
def smn():
    j = get("https://smn.conagua.gob.mx/tools/GUI/webservices/?method=1")
    return f"n={len(j)} keys={list(j[0].keys())} eg={json.dumps(j[:3], ensure_ascii=False)[:1200]} dates={collections.Counter(x.get('dloc') for x in j).most_common(6)}"
def smnh():
    j = get("https://smn.conagua.gob.mx/tools/GUI/webservices/?method=3")
    return f"n={len(j)} keys={list(j[0].keys())} eg={json.dumps(j[:2], ensure_ascii=False)[:900]}"
def feats(u, n=2, cut=1500):
    j = get(u); f = j.get("features", [])
    return f"n={len(f)} eg={json.dumps([x.get('properties') or x.get('attributes') for x in f[:n]], ensure_ascii=False)[:cut]} geom={json.dumps(f[0].get('geometry'))[:200] if f else ''}"
def arw():
    j = get("https://layers.idrivearkansas.com/winter_routes.geojson")
    c = collections.Counter((x["properties"].get("condition"), x["properties"].get("precip")) for x in j["features"])
    return f"n={len(j['features'])} conds={c.most_common(20)}"
def de():
    j = get("https://tmc.deldot.gov/json/advisory.json?id=4yte"); a = j.get("advisories", [])
    return f"n={len(a)} eg={json.dumps(a[:2])[:1500]}"
show("SMN daily", smn); show("SMN hourly", smnh); show("AR winter", arw)
show("AR closures", lambda: feats("https://layers.idrivearkansas.com/closures.geojson"))
show("WA passes", lambda: feats("https://data.wsdot.wa.gov/travelcenter/MountainPasses.json", 2))
show("WA alertpt", lambda: feats("https://data.wsdot.wa.gov/travelcenter/CurrentRoadAlertPoint.json", 3))
show("WA closure", lambda: feats("https://data.wsdot.wa.gov/travelcenter/CurrentRoadClosureLine.json", 2))
show("WA roadalerts", lambda: feats("https://data.wsdot.wa.gov/travelcenter/RoadAlerts.json", 2))
show("SC incident", lambda: feats("https://sc.cdn.iteris-atis.com/geojson/icons/metadata/icons.incident.geojson", 2))
show("SC cams", lambda: feats("https://sc.cdn.iteris-atis.com/geojson/icons/metadata/icons.cameras.geojson", 1, 700))
show("SD cams", lambda: feats("https://sd.cdn.iteris-atis.com/geojson/icons/metadata/icons.cameras.geojson", 1, 700))
show("MT cams", lambda: feats("https://mt.cdn.iteris-atis.com/geojson/icons/metadata/icons.cameras.geojson", 1, 700))
show("DE adv", de)
