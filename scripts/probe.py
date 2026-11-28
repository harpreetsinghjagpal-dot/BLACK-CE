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


def ctx(a):
    u, pat = a
    s, ct, b = get(u)
    out = []
    for m in re.finditer(pat, b):
        out.append(b[max(0, m.start()-90):m.end()+90].replace("\n", " "))
        if len(out) >= 14: break
    return f"CTX {u} {s} {len(b)}b\n   " + "\n   ".join(out)
def head(u):
    s, ct, b = get(u)
    return f"HEAD {u} {s} {len(b)}b :: {b[:1500]!r}"
C = [("https://www.511ny.org/assets/index-DLAl1zyn.js", r"eventMapFeatures|mapFeatures|/api/v1/|_v1/api/eventsByRoute|roadReports"),
     ("https://travel.dot.nd.gov/assets/index-D2HreJon.js", r"/api/|\.json[\"'`]|geojson|FeatureServer"),
     ("https://atis-static.iteriscdn.com/WebApps/MT/SafeTravel4/v1.0/js/map-bootstrap.js", r"geojson"),
     ("https://atis-static.iteriscdn.com/WebApps/SD/SafeTravel4/v1.0/js/map-bootstrap.js", r"geojson"),
     ("https://www.idrivearkansas.com/main.js?v=1791816101668", r"current_conditions\.geojson|closures\.geojson|winter_routes"),
     ("https://www.algotraffic.com/assets/index-CRs25q2z.js", r"api\.algotraffic\.com[^\"'`]{0,40}|/v4\.0/[A-Za-z]+"),
     ("https://mdotjboss.state.mi.us/MiDrive/js/incidents.js", r"url|ajax|\.get\("), ("https://wv511.org/js/webmap.min.js?fingerprint=20261111145301", r"url|ajax|\.get\(|\.ashx|\.aspx"),
     ("https://www.mdottraffic.com", r"\.js|ajax|url:")]
H = ["https://data.wsdot.wa.gov/travelcenter/MountainPasses.json", "https://data.wsdot.wa.gov/travelcenter/CurrentRoadAlertPoint.json",
     "https://data.wsdot.wa.gov/travelcenter/CurrentRoadClosureLine.json", "https://wyoroad.info/pls/Browse/WRR.ConditionsQuery",
     "https://api-511x-mn.carsprogram.org/events/api/v1/events", "https://api-511x-mn.carsprogram.org/events_v1/api/eventMapFeatures",
     "https://api-511x-co.carsprogram.org/events/eventMapFeatures", "https://layers.idrivearkansas.com/current_conditions.geojson", "https://www.idrivearkansas.com/layers/current_conditions.geojson"]
jobs = [(ctx, a) for a in C] + [(head, u) for u in H]
with ThreadPoolExecutor(12) as ex:
    for r in ex.map(lambda j: j[0](j[1]), jobs):
        print(r, flush=True)
raise SystemExit
def g2(a):
    u, pat = a
    s, ct, b = get(u)
    hits = sorted(set(re.findall(pat, b)))[:60]
    return f"G2 {u} {s} {len(b)}b\n   " + "\n   ".join(h if isinstance(h, str) else "|".join(h) for h in hits)
P = r"""[A-Za-z0-9_\-]+_v1/api/[A-Za-z0-9_\-/]+"""
Q = r"""[A-Za-z0-9_\-/.:]*(?:geojson|\.json|\.ashx|\.aspx|/api/|services/|MapServer|FeatureServer|\.do)[A-Za-z0-9_\-/.?=&]*"""
G = [("https://www.511ny.org/assets/index-DLAl1zyn.js", P), ("https://new.511mn.org/configs/main.json?v=1.10.1", r"https://[a-z0-9\-.]+carsprogram\.org"),
     ("https://sd511.org", r"""[a-zA-Z0-9_\-/.]*map[a-zA-Z0-9_\-/.]*\.js"""),
     ("https://mdotjboss.state.mi.us/MiDrive/js/incidents.js", Q), ("https://mdotjboss.state.mi.us/MiDrive/js/common.js?version=83", Q),
     ("https://wv511.org/js/webmap.min.js?fingerprint=20261111145301", Q), ("https://www.tripcheck.com/Scripts/map/roadconditions.min.js?639287107480000000", Q),
     ("https://wsdot.com/Travel/Real-time/Map/appconfig.json", Q), ("https://quickmap.dot.ca.gov/config/app.config.json", Q),
     ("https://travel.dot.nd.gov/assets/index-D2HreJon.js", r"""https?://[a-z0-9\-.]*(?:nd\.gov|dot\.nd)[A-Za-z0-9_\-/.]*"""),
     ("https://map.wyoroad.info/assets/index-ByuPx7ti.js", r"""(?:https?:)?//[a-z0-9\-.]*wyo[A-Za-z0-9_\-/.]*|/[A-Za-z0-9_\-/]*\.(?:json|geojson)"""),
     ("https://www.algotraffic.com/assets/index-CRs25q2z.js", r"""/v[34](?:\.0)?/[A-Za-z]+(?:/[A-Za-z]+)?"""),
     ("https://www.511mt.net", r"""[a-zA-Z0-9_\-/.]*map[a-zA-Z0-9_\-/.]*\.js"""), ("https://www.idrivearkansas.com/main.js?v=1791816101668", Q),
     ("https://www.mdottraffic.com/js/sharescript.js", Q), ("https://www.nmroads.com", r"""src=["'][^"']+["']"""), ("https://www.511nj.org/main-MY35ZM6I.js", r"""https://[a-z0-9\-.]+/[A-Za-z0-9_\-/]*(?:api|Api|API)[A-Za-z0-9_\-/]*""")]
jobs = [(g2, a) for a in G]
with ThreadPoolExecutor(12) as ex:
    for r in ex.map(lambda j: j[0](j[1]), jobs):
        print(r, flush=True)
