#!/usr/bin/env python3
"""One-off probe of public data endpoints (run in GitHub Actions; output only goes to the log)."""
import json, re, sys, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"

def get(u, data=None, h=None, n=300):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers={"User-Agent": UA, "Accept": "*/*", **(h or {})}), timeout=25)
        b = r.read(3_000_000).decode("utf-8", "replace")
        return r.status, r.headers.get("content-type", ""), b
    except Exception as e:
        return getattr(e, "code", 0), "", str(e)[:200]

CRC_Q = "query MapFeatures($input: MapFeaturesArgs!){mapFeaturesQuery(input:$input){mapFeatures{tooltip uri} error{message}}}"
def crc(h):
    out = []
    for slug in ("incidents", "roadReports", "roadConditions", "winterDriving", "cameras"):
        v = {"input": {"north": 72, "south": 24, "east": -66, "west": -170, "zoom": 12, "layerSlugs": [slug], "nonClusterableUris": ["dashboard"]}}
        s, ct, b = get(h + "/api/graphql", json.dumps({"query": CRC_Q, "variables": v}).encode(), {"Content-Type": "application/json"})
        try: m = json.loads(b)["data"]["mapFeaturesQuery"]["mapFeatures"]; out.append(f"{slug}={len(m)} eg={[x['tooltip'][:80] for x in m[:2]]}")
        except Exception: out.append(f"{slug}:{s}:{b[:80]}")
    return "CRC " + h + " | " + " ; ".join(out)

def ibi(h):
    out = []
    for name in ("Incidents", "Closures", "WinterRoads", "RoadConditions", "Cameras"):
        q = json.dumps({"columns": [{"data": None, "name": ""}], "start": 0, "length": 2})
        s, ct, b = get(f"{h}/List/GetData/{name}?query={urllib.parse.quote(q)}&lang=en")
        try: j = json.loads(b); out.append(f"{name}={j.get('recordsTotal')} eg={json.dumps(j.get('data',[])[:1])[:160]}")
        except Exception: out.append(f"{name}:{s}")
    return "IBI " + h + " | " + " ; ".join(out)

def disc(u):
    s, ct, b = get(u)
    urls = sorted(set(re.findall(r"""["'](https?://[^"'\s]+?(?:api|json|geojson|arcgis|feed|xml|graphql)[^"'\s]*)["']""", b, re.I)))[:25]
    rel = sorted(set(re.findall(r"""["'](/[^"'\s]*?(?:api|\.json|geojson|graphql|feed)[^"'\s]*)["']""", b, re.I)))[:25]
    js = sorted(set(re.findall(r"""src=["']([^"']+\.js[^"']*)["']""", b)))[:8]
    return f"DISC {u} {s} {len(b)}b\n   abs={urls}\n   rel={rel}\n   js={js}"

def raw(u):
    s, ct, b = get(u)
    return f"RAW {u} {s} {ct} {len(b)}b :: {b[:400]!r}"


def grep(u, pat=r"""["'`]((?:https?:)?//[^"'`\s]{4,160}|/[a-zA-Z0-9_\-/.]{3,120}(?:\.json|\.geojson|/api/[^"'`\s]*|graphql)[^"'`\s]{0,60})["'`]"""):
    s, ct, b = get(u)
    hits = sorted(set(x for x in re.findall(pat, b) if re.search(r"api|json|graphql|feed|event|incident|condition|camera|arcgis", x, re.I)))[:40]
    return f"GREP {u} {s} {len(b)}b\n   " + "\n   ".join(hits)
IT = [f"https://{c}.cdn.iteris-atis.com/geojson/icons/metadata/icons.{k}.geojson" for c in "mt sc nd va ky nm ok tx wy mn sd oh mi ne co ar ms al tn wv md de nj ri hi il mo wa or".split() for k in ("incident",)]
IT += ["https://mt.cdn.iteris-atis.com/geojson/icons/metadata/icons.cameras.geojson", "https://mt.cdn.iteris-atis.com/geojson/icons/metadata/icons.road_conditions.geojson",
       "https://sc.cdn.iteris-atis.com/geojson/icons/metadata/icons.construction.geojson"]
G = ["https://511.cotrip.org/configs/main.json?v=1.10.1", "https://demo.511ny.org/configs/main.json?v=1.10.1", "https://maps.cotrip.org/assets/index-UEDIr1Zt.js",
     "https://www.511ny.org/assets/index-DLAl1zyn.js", "https://511mn.org", "https://sd511.org", "https://map.wyoroad.info/assets/index-ByuPx7ti.js",
     "https://travel.dot.nd.gov/assets/index-D2HreJon.js", "https://www.algotraffic.com/assets/index-CRs25q2z.js", "https://www.511mt.net",
     "https://wv511.org/js/webmap.min.js?fingerprint=20261111145301", "https://mdotjboss.state.mi.us/MiDrive/js/incidents.js", "https://www.mdottraffic.com",
     "https://smartway.tn.gov/main-JBN2LRGZ.js", "https://www.511nj.org/main-MY35ZM6I.js", "https://www.511virginia.org/main-XSKF5FD7.js", "https://www.nmroads.com",
     "https://www.wyoroad.info", "https://layers.idrivearkansas.com/staticapi.js?v=", "https://goky.ky.gov/index.js", "https://quickmap.dot.ca.gov/assets/index-Bq9gWGmf.js",
     "https://www.mass511.com/main-57614721e8f14fc27415.js", "https://www.tripcheck.com/Scripts/map/roadconditions.min.js?639287107480000000",
     "https://wsdot.com/Travel/Real-time/Map/assets/index-TypjXLqU.js", "https://www.okroads.org", "https://traveler.modot.org/map/", "https://511.ohgo.com", "https://www.ohgo.com/api",
     "https://smn.conagua.gob.mx/es/", "https://smn.conagua.gob.mx/tools/GUI/webservices/?method=3"]
R = ["https://chartexp1.sha.maryland.gov/CHARTExportClientService/getWebMessagesDataJSON.do", "https://tmc.deldot.gov/json/advisory.json?id=4yte",
     "https://smn.conagua.gob.mx/tools/GUI/webservices/?method=3", "https://smn.conagua.gob.mx/tools/RESOURCES/estacion/EMAS.json",
     "https://smn.conagua.gob.mx/tools/PHP/avisos/avisos.php", "https://api.rainviewer.com/public/weather-maps.json"]
jobs = [(raw, u) for u in IT + R] + [(grep, u) for u in G]
with ThreadPoolExecutor(12) as ex:
    for r in ex.map(lambda j: j[0](j[1]), jobs):
        print(r, flush=True)
