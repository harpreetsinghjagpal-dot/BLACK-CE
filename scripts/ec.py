#!/usr/bin/env python3
"""Collect active Environment Canada weather alerts into ec.json.

Runs in GitHub Actions with official.py (every 15 minutes). Standard library only.
Output: {"t": ms, "p": {"AB": [{"n": name_en, "f": name_fr, "k": type, "a": [areas_en], "af": [areas_fr],
                               "x": text_en, "xf": text_fr, "e": expires_ms}, ...], ...}}
"""
import json, sys, time, datetime, urllib.request

UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
BASE = "https://api.weather.gc.ca/collections/weather-alerts/items"
PROV = {"BRITISH COLUMBIA": "BC", "ALBERTA": "AB", "SASKATCHEWAN": "SK", "MANITOBA": "MB", "ONTARIO": "ON",
        "QUEBEC": "QC", "QUÉBEC": "QC", "NEW BRUNSWICK": "NB", "NOUVEAU-BRUNSWICK": "NB", "NOVA SCOTIA": "NS",
        "NOUVELLE-ÉCOSSE": "NS", "PRINCE EDWARD ISLAND": "PE", "PEI": "PE", "NEWFOUNDLAND AND LABRADOR": "NL",
        "NF": "NL", "YUKON": "YT", "NORTHWEST TERRITORIES": "NT", "NUNAVUT": "NU"}
CODES = {"BC", "AB", "SK", "MB", "ON", "QC", "NB", "NS", "PE", "NL", "YT", "NT", "NU"}


def prov(v):
    s = str(v or "").strip().upper()
    return s if s in CODES else PROV.get(s)


def ts(v):
    try:
        return int(datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json,application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    feats, off = [], 0
    while True:
        j = get(f"{BASE}?f=json&skipGeometry=true&limit=1000&offset={off}")
        fs = j.get("features") or []
        feats += fs
        if len(fs) < 1000 or off > 20000:
            break
        off += len(fs)
    now = int(time.time() * 1000)
    by = {}
    for f in feats:
        q = f.get("properties") or {}
        exp = ts(q.get("expiration_datetime") or q.get("event_end_datetime"))
        if exp and exp < now:
            continue
        st = f"{q.get('status_en', '')} {q.get('display_status', '')}".lower()
        if "ended" in st or "cancel" in st:
            continue
        pv = prov(q.get("province"))
        name = str(q.get("alert_name_en") or "").strip()
        if not pv or not name:
            continue
        g = by.setdefault(pv, {})
        o = g.setdefault(name, {"n": name, "f": str(q.get("alert_name_fr") or name).strip(), "k": str(q.get("alert_type") or ""),
                                "a": [], "af": [], "x": str(q.get("alert_text_en") or "")[:1500],
                                "xf": str(q.get("alert_text_fr") or "")[:1500], "e": exp})
        a, af = str(q.get("feature_name_en") or ""), str(q.get("feature_name_fr") or "")
        if a and a not in o["a"]:
            o["a"].append(a)
            o["af"].append(af or a)
        o["e"] = max(o["e"], exp)
    rank = lambda o: 3 if "warning" in (o["k"] + o["n"]).lower() else 2 if "watch" in (o["k"] + o["n"]).lower() else 1 if "advisory" in (o["k"] + o["n"]).lower() else 0
    out = {"t": now, "p": {pv: sorted(g.values(), key=rank, reverse=True) for pv, g in by.items()}}
    new = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    try:
        old = json.load(open("ec.json", encoding="utf-8"))
        if old.get("p") == out["p"] and now - old.get("t", 0) < 3 * 3600 * 1000:
            print("ec.json unchanged")
            return
    except Exception:
        pass
    open("ec.json", "w", encoding="utf-8").write(new)
    print("ec.json:", {k: len(v) for k, v in out["p"].items()}, "from", len(feats), "features")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never fail the whole workflow because of alerts
        print("ec.py failed:", e, file=sys.stderr)
