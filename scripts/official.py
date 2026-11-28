#!/usr/bin/env python3
"""Collect official road reports from provincial 511 sites into official.json.

Runs in GitHub Actions every 15 minutes. Standard library only.
Row format (same as the app's p.rc): [road, description, code, points, kind, updated]
  code: Alberta-style condition code ("Cvd Ice", "Ptly Cvd Snw", "Bare Wet", ...)
        or "Closed", "Incident", "Slippery", "Frost", "Drifting", "Poor Vis"
  points: [[lat, lon], ...] (may be empty: the app then matches by highway number)
  kind: "c" condition, "i" incident/closure
"""
import json, re, sys, time, datetime, urllib.request, urllib.parse, html

UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
IBI = {  # province: (host, conditions list name, source label)
    "AB": ("https://511.alberta.ca", "WinterRoads", "Alberta 511"),
    "SK": ("https://hotline.gov.sk.ca", "WinterRoads", "SK Highway Hotline"),
    "MB": ("https://www.manitoba511.ca", "WinterRoads", "Manitoba 511"),
    "ON": ("https://511on.ca", "RoadConditions", "Ontario 511"),
    "NB": ("https://511.gnb.ca", "WinterRoads", "New Brunswick 511"),
    "NS": ("https://511.novascotia.ca", "WinterRoads", "511 Nova Scotia"),
    "NL": ("https://511nl.ca", "WinterRoads", "511 NL"),
    "YT": ("https://511yukon.ca", "WinterRoads", "511 Yukon"),
    "PE": ("https://511.gov.pe.ca", "WinterRoads", "PEI 511"),
}

NOW = datetime.datetime.now(datetime.timezone.utc)


def get(url, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def ibi_list(host, name, cap=6000):
    """These 511 sites return at most 100 rows per request, so page through the list."""
    out, start = [], 0
    while True:
        q = json.dumps({"columns": [{"data": None, "name": ""}, {"name": "sortOrder", "s": True}],
                        "start": start, "length": 100})
        j = get(f"{host}/List/GetData/{name}?query={urllib.parse.quote(q)}&lang=en")
        d = j.get("data", []) or []
        out += d
        total = j.get("recordsTotal") or 0
        if not d or len(out) >= total or len(out) >= cap:
            return out
        start += len(d)


def clean(s, n=240):
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


TZ = {"BC": -8, "YT": -7, "NT": -7, "AB": -7, "SK": -6, "MB": -6, "ON": -5, "QC": -5, "NB": -4, "NS": -4, "PE": -4, "NL": -3.5,
      "WA": -8, "OR": -8, "CA": -8, "NV": -8, "AK": -9, "HI": -10, "ID": -7, "MT": -7, "WY": -7, "UT": -7, "CO": -7, "AZ": -7, "NM": -7}
EAST = set("MI OH IN KY WV VA NC SC GA FL PA NY NJ DE MD CT RI MA VT NH ME".split())


def age_hours(s, prov):
    """Hours since a report time ('11/27/26, 8:37 AM', '26-11-28 5:35 AM', '2026-11-27T21:06'), or None."""
    s = str(s or "").strip()
    try:
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4}),?\s+(\d{1,2}):(\d{2})\s*([AP]M)", s, re.I)
        if m:
            mo, d, y, hh, mi, ap = m.groups(); y = int(y); y += 2000 if y < 100 else 0
            hh = int(hh) % 12 + (12 if ap.upper() == "PM" else 0); t = datetime.datetime(y, int(mo), int(d), hh, int(mi))
        else:
            m = re.match(r"(\d{2})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})\s*([AP]M)", s, re.I)
            if m:
                y, mo, d, hh, mi, ap = m.groups(); hh = int(hh) % 12 + (12 if ap.upper() == "PM" else 0)
                t = datetime.datetime(2000 + int(y), int(mo), int(d), hh, int(mi))
            else:
                m = re.match(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", s)
                if not m:
                    return None
                t = datetime.datetime(*map(int, m.groups()))
    except ValueError:
        return None
    off = TZ.get(prov, -5 if prov in EAST else -6)  # local time -> UTC (standard time; winter)
    utc = t - datetime.timedelta(hours=off)
    return (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - utc).total_seconds() / 3600


def fresh(r, prov):
    """Show only current reports: conditions and incidents from the last 24 h. A full road closure stays
    up to 7 days while the official site still lists it; weather-service alerts and chain controls are
    live lists. Ramp work is not a road closure."""
    code, desc = r[2], str(r[1])
    if code == "Closed" and re.search(r"\bramp\b|on-ramp|off-ramp", desc, re.I) and not re.search(r"all lanes closed in both|road closed", desc, re.I):
        r[2] = code = "Incident"
    if code.startswith("Wx") or code == "Chains":
        return True
    h = age_hours(r[5] if len(r) > 5 else "", prov)
    if h is None:
        return True
    return h <= (168 if code == "Closed" else 24)


def age_days(s):
    """511 dates look like '11/20/26, 1:55 PM' or (Ontario) '26-11-26 5:12 AM'."""
    s = str(s or "")
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m:
        mo, d, y = map(int, m.groups())
    else:
        m = re.match(r"(\d{2})-(\d{1,2})-(\d{1,2})", s)
        if not m:
            return 0
        y, mo, d = map(int, m.groups())
    if y < 100:
        y += 2000
    try:
        return (NOW.date() - datetime.date(y, mo, d)).days
    except ValueError:
        return 0


def code_for(text):
    t = text.lower()
    part = bool(re.search(r"ptly|partly|partial|patch|spots|track", t))
    if "closed" in t or "impassable" in t or "travel not recommended" in t:
        return "Closed"
    if re.search(r"\bice\b|icy|glace|black ice", t):
        return "Ptly Cvd Ice" if part else "Cvd Ice"
    if re.search(r"snow|snw|slush|neige|packed", t):
        return "Ptly Cvd Snw" if part else "Cvd Snw"
    if "slippery" in t or "slick" in t:
        return "Slippery"
    if "frost" in t:
        return "Frost"
    if "drift" in t:
        return "Drifting"
    if "wet" in t:
        return "Bare Wet"
    return None


def hw_road(name):
    return bool(re.search(r"\d", str(name or "")))


def ibi(prov):
    host, cond, _ = IBI[prov]
    rows = []
    for r in ibi_list(host, cond):
        if r.get("stale") or age_days(r.get("lastUpdated")) > 3 or not hw_road(r.get("roadway")):
            continue
        txt = " ".join([str(r.get("primaryCondition") or "")] + [str(x) for x in (r.get("secondaryConditions") or [])])
        c = code_for(txt)
        vis = str(r.get("visibility") or "").lower()
        if not c and vis.startswith("poor"):
            c = "Poor Vis"
        if not c and str(r.get("drifting") or "").lower() == "yes":
            c = "Drifting"
        if not c:
            continue
        rows.append([clean(r.get("roadway"), 60), clean(r.get("description"), 120), c, [], "c",
                     str(r.get("lastUpdated") or "")])
    for layer in ("Incidents", "Closures"):
        try:
            items = ibi_list(host, layer)
        except Exception as e:  # some sites lack a layer
            print(prov, layer, "skip:", e, file=sys.stderr)
            continue
        for r in items:
            road = r.get("roadwayName")
            if not hw_road(road):
                continue
            desc = clean(r.get("description"))
            full = r.get("isFullClosure") or layer == "Closures" or "all lanes closed" in desc.lower()
            c = "Closed" if full else (code_for(desc) or "Incident")
            rows.append([clean(road, 60), desc, c, [], "i", str(r.get("lastUpdated") or "")])
    return rows


def get_text(url, timeout=40, enc=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return raw.decode(enc or r.headers.get_content_charset() or "utf-8", "replace")


def qc():
    """Quebec winter road conditions, official open data (Données Québec, CC-BY 4.0,
    same data as Québec 511). WFS GeoJSON first (has geometry), CKAN datastore as fallback."""
    wfs = ("https://ws.mapserver.transports.gouv.qc.ca/swtq?service=wfs&version=2.0.0&request=getfeature"
           "&typename=ms:conditions_routieres&srsname=EPSG:4326&outputformat=geojson")
    feats = []
    try:
        feats = [(f.get("properties") or {}, f.get("geometry") or {}) for f in get(wfs, timeout=60).get("features", [])]
    except Exception as e:
        print("QC wfs:", e, file=sys.stderr)
        ds = ("https://www.donneesquebec.ca/recherche/api/3/action/datastore_search"
              "?resource_id=878ec199-1698-4059-b14f-1697fe441070&limit=10000")
        feats = [(r, {}) for r in get(ds, timeout=60)["result"]["records"]]
    rows = []
    for p, g in feats:
        road_c = str(p.get("DescriptionEtatChausseeEN") or "")
        vis = str(p.get("DescriptionVisibiliteEN") or "").lower()
        c = code_for(road_c)
        if not c and (vis.startswith("poor") or vis.startswith("nil") or "zero" in vis):
            c = "Poor Vis"
        if not c and str(p.get("IndicateurPresenceLamesNeige") or "").upper() == "O":
            c = "Drifting"
        if not c:
            continue
        num = str(p.get("NumeroRoute") or "").strip()
        road = f"Route {num}" if num else clean(p.get("NomRoute"), 60)
        desc = f"{clean(p.get('LocalisationDebutEN') or p.get('LocalisationDebutFR'), 60)} to {clean(p.get('LocalisationFinEN') or p.get('LocalisationFinFR'), 60)}"
        pts = []
        cs = g.get("coordinates") or []
        if g.get("type") == "MultiLineString":
            cs = [q for line in cs for q in line]
        if g.get("type") in ("LineString", "MultiLineString") and cs:
            pts = [[round(q[1], 3), round(q[0], 3)] for q in cs[:: max(1, len(cs) // 8)]]
        rows.append([road, desc, c, pts, "c", str(p.get("EnVigueurDepuis") or "")[:16]])
    return rows


def nt():
    """DriveNWT: road conditions and advisories from the map's data file."""
    host = "https://drivenwt.ca"
    path = json.loads(get_text(f"{host}/Home/GetJsonDataPath?installationIndex=0"))["filePath"].replace("/../", "/")
    j = json.loads(get_text(host + path))
    sub = {k: (v.get("en-us") if isinstance(v, dict) else str(v)) for k, v in j.get("EntitySubTypeNames", {}).items()}
    rows = []
    for i in j.get("Issues", []):
        tv, d = i.get("TableViewInfo") or {}, i.get("Description") or {}
        typ = sub.get(tv.get("IssueTypeId"), "") or ""
        loc = ((tv.get("LocationLocalizations") or {}).get("en-us") or tv.get("Location") or "").strip()
        text = clean(re.sub(r"^\[\d+\]\s*", "", d.get("BaseDescription") or ""))
        upd_ms = d.get("UpdateTimeUtcEpochMillis") or 0
        age = (NOW.timestamp() * 1000 - upd_ms) / 864e5 if upd_ms else 99
        upd = datetime.datetime.fromtimestamp(upd_ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M") if upd_ms else ""
        div = str(i.get("DivisionId"))
        if div == "8128":  # road conditions
            if "Winter Road" in typ or typ.startswith("Open ("):
                continue
            c = "Closed" if typ.startswith("Closed") else (code_for(text) or "Caution")
            rows.append([loc.split(":")[0][:60], text or loc, c, [], "c", upd])
        elif div == "8136":  # advisories
            if age > 14 or typ in ("Construction", "Width Reduction", "Equipment Working"):
                continue
            c = {"Closure": "Closed", "Fire and Smoke": "Poor Vis"}.get(typ) or code_for(text) or "Caution"
            m = re.match(r"(Highway \d+[A-Z]?)", loc)
            road = m.group(1) if m else loc.split(" at ")[0][:60]
            rows.append([road, f"{loc} — {text}" if text and text not in loc else (text or loc), c, [], "i", upd])
        elif div == "8131" and "Closed" in typ:  # ferries / ice crossings
            rows.append([loc[:60], typ, "Closed", [], "i", upd])
    return rows


def bc():
    j = get("https://api.open511.gov.bc.ca/events?format=json&status=ACTIVE&limit=500")
    rows = []
    for e in j.get("events", []):
        et = e.get("event_type", "")
        desc = clean(e.get("description"))
        roads = e.get("roads") or [{}]
        road = roads[0].get("name", "")
        if et not in ("INCIDENT", "WEATHER_CONDITION", "ROAD_CONDITION") or "rest area" in desc.lower():
            continue
        if not hw_road(road):
            continue
        c = code_for(desc) or ("Closed" if "closed" in desc.lower() else "Incident")
        g = e.get("geography") or {}
        pts = []
        if g.get("type") == "Point":
            pts = [[round(g["coordinates"][1], 3), round(g["coordinates"][0], 3)]]
        elif g.get("type") == "LineString":
            cs = g["coordinates"]
            pts = [[round(p[1], 3), round(p[0], 3)] for p in cs[:: max(1, len(cs) // 12)]]
        kind = "c" if et in ("WEATHER_CONDITION", "ROAD_CONDITION") else "i"
        rows.append([clean(road, 60), desc, c, pts, kind, e.get("updated", "")[:16]])
    return rows


def main():
    out = {"t": int(time.time() * 1000), "p": {}, "src": {}, "err": {}}
    try:
        old = json.load(open("official.json"))
    except Exception:
        old = {"p": {}}
    for prov in IBI:
        try:
            out["p"][prov] = ibi(prov)
            out["src"][prov] = IBI[prov][2]
        except Exception as e:
            out["err"][prov] = str(e)[:200]
            if prov in old.get("p", {}):  # keep last good data for up to 6 h
                if out["t"] - old.get("t", 0) < 6 * 3600e3:
                    out["p"][prov] = old["p"][prov]
                    out["src"][prov] = IBI[prov][2]
    for prov, fn, label in (("BC", bc, "DriveBC"), ("QC", qc, "Québec 511 (Données Québec)"), ("NT", nt, "DriveNWT")):
        try:
            out["p"][prov] = fn()
            out["src"][prov] = label
        except Exception as e:
            out["err"][prov] = str(e)[:200]
            if prov in old.get("p", {}) and out["t"] - old.get("t", 0) < 6 * 3600e3:
                out["p"][prov] = old["p"][prov]
                out["src"][prov] = label
    try:  # USA (states): separate module so a US problem never stops the Canadian reports
        import us_official
        us_official.collect(out, old)
    except Exception as e:
        out["err"]["US"] = str(e)[:200]
    for k in list(out["p"]):  # only current reports: see fresh()
        out["p"][k] = [r for r in out["p"][k] if fresh(r, k)]
    for k, v in out["p"].items():  # drop exact duplicates
        seen, keep = set(), []
        for r in v:
            key = (r[0], r[1], r[2])
            if key not in seen:
                seen.add(key)
                keep.append(r)
        out["p"][k] = keep
    for k, v in out["p"].items():
        print(k, len(v), "reports")
    for k, v in out["err"].items():
        print(k, "ERROR", v, file=sys.stderr)
    with open("official.json", "w") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
