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

CRCH = ["https://511mn.org", "https://sd511.org", "https://www.511mt.net", "https://511mt.net", "https://maps.cotrip.org", "https://www.cotrip.org",
        "https://travel.nd.gov", "https://511nd.gov", "https://www.wyoroad.info", "https://511.wyoroad.info", "https://nmroads.com", "https://511.ky.gov",
        "https://www.511wi.gov", "https://511ok.org", "https://okroads.org", "https://511.idaho.gov", "https://www.511.mt.gov"]
IBIH = ["https://511ny.org", "https://www.511virginia.org", "https://511.vdot.virginia.gov", "https://www.511nj.org", "https://wv511.org", "https://511sc.org",
        "https://www.511.ri.gov", "https://www.dot.ri.gov", "https://511.hawaii.gov", "https://www.mdottraffic.com", "https://511mn.org", "https://www.okroads.org",
        "https://www.nmroads.com", "https://www.idrivearkansas.com", "https://www.algotraffic.com", "https://smartway.tn.gov", "https://chart.maryland.gov",
        "https://511.alabama.gov", "https://www.511ms.org", "https://www.travelmidwest.com", "https://511.ohio.gov"]
DISCU = ["https://traveler.modot.org/map/", "https://www.gettingaroundillinois.com/WinterRoadConditions/index.html", "https://mdotjboss.state.mi.us/MiDrive/map",
         "https://www.ohgo.com", "https://goky.ky.gov", "https://smartway.tn.gov", "https://www.drivetexas.org", "https://wsdot.com/travel/real-time/map/",
         "https://www.tripcheck.com", "https://www.wyoroad.info", "https://map.wyoroad.info", "https://www.dot.nd.gov/travel-info-v2/", "https://travel.dot.nd.gov",
         "https://www.511mt.net", "https://www.mdt.mt.gov/travinfo/", "https://www.511nj.org", "https://chart.maryland.gov", "https://deldot.gov/map/",
         "https://www.okroads.org", "https://www.nmroads.com", "https://www.idrivearkansas.com", "https://www.mdottraffic.com", "https://www.algotraffic.com",
         "https://511sc.org", "https://www.511virginia.org", "https://511.vdot.virginia.gov", "https://wv511.org", "https://www.511.ri.gov", "https://www.hidot.hawaii.gov",
         "https://hb.511.nh.gov", "https://www.511ny.org", "https://maps.cotrip.org", "https://www.cotrip.org", "https://quickmap.dot.ca.gov", "https://www.mass511.com"]
RAWU = ["https://correo1.conagua.gob.mx/feedsmn/feedalert.aspx", "https://smn.conagua.gob.mx/tools/GUI/webservices/?method=1",
        "https://smn.conagua.gob.mx/es/pronosticos/avisos/aviso-de-tormenta-invernal", "https://api.rainviewer.com/public/weather-maps.json",
        "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-900913/5/7/12.png", "https://mapservices.weather.noaa.gov/eventdriven/rest/services/radar/radar_base_reflectivity/MapServer?f=json",
        "https://opengeo.ncep.noaa.gov/geoserver/conus/conus_bref_qcd/ows?service=WMS&request=GetCapabilities",
        "https://api.weather.gov/alerts/active?area=AK&limit=1", "https://www.gob.mx/capufe", "https://www.gob.mx/guardianacional",
        "https://app.sct.gob.mx/sibuac_internet/ControllerUI?action=cmdSolRutas", "https://datos.gob.mx/busca/api/3/action/package_search?q=carreteras%20cierres&rows=5",
        "https://smn.conagua.gob.mx/es/radares-meteorologicos", "https://geo.weather.gc.ca/geomet?service=WMS&version=1.3.0&request=GetCapabilities&layer=RADAR_1KM_RSNO"]

jobs = [(crc, h) for h in CRCH] + [(ibi, h) for h in IBIH] + [(disc, u) for u in DISCU] + [(raw, u) for u in RAWU]
with ThreadPoolExecutor(12) as ex:
    for r in ex.map(lambda j: j[0](j[1]), jobs):
        print(r, flush=True)
