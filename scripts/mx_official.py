#!/usr/bin/env python3
"""Official Mexico weather for official.json (called from us_official.py).

Mexico does not publish road conditions as open data (CAPUFE and Guardia Nacional post them on X only),
so this uses the government's own forecast: the Servicio Meteorológico Nacional (SMN / CONAGUA)
municipal forecast, published for all ~2,460 municipalities. For each town in the app it takes the nearest
municipality and flags today / tomorrow when SMN forecasts freezing temperatures:
  * low <= 0 °C with rain or snow forecast  -> "Wx Snw" (snow / sleet / ice possible)
  * low <= -2 °C (dry)                      -> "Caution" (hard frost: frost and black ice on bridges at night)
Rows use the app format: [road, description, code, points, kind, updated]. Standard library only.
"""
import gzip, json, math, urllib.request

UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
URL = "https://smn.conagua.gob.mx/tools/GUI/webservices/?method=1"
SRC = "SMN / CONAGUA (Servicio Meteorológico Nacional)"
MX = set()
DAY = {0: ("today", "hoy"), 1: ("tomorrow", "mañana")}


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        b = r.read()
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    return json.loads(b.decode("utf-8", "replace"))


def km(a, b, c, d):
    r = math.pi / 180
    return math.hypot((d - b) * r * math.cos((a + c) / 2 * r), (c - a) * r) * 6371


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def rows_for(us, data):
    MX.update(c for c in us["order"] if us["p"][c].get("cc") == "MX")
    muni = {}
    for d in data:
        nd = int(num(d.get("ndia")) or 0)
        if nd not in DAY:
            continue
        la, lo = num(d.get("lat")), num(d.get("lon"))
        if la is None or lo is None:
            continue
        muni.setdefault((d.get("ides"), d.get("idmun")), {"la": la, "lo": lo, "n": d.get("nmun"), "d": {}})["d"][nd] = d
    pts = list(muni.values())
    out = {}
    for st in MX:
        p = us["p"][st]
        for t in p["towns"]:
            best = min(pts, key=lambda m: km(t[1], t[2], m["la"], m["lo"]), default=None)
            if not best or km(t[1], t[2], best["la"], best["lo"]) > 35:
                continue
            for nd in sorted(best["d"]):
                d = best["d"][nd]
                lo_t, pr = num(d.get("tmin")), num(d.get("prec")) or 0
                if lo_t is None:
                    continue
                if lo_t <= 0 and pr >= 0.5:
                    code, what = "Wx Snw", f"low {lo_t:.0f}°C with {pr:.1f} mm — snow, sleet or ice possible / nieve, aguanieve o hielo"
                elif lo_t <= -2:
                    code, what = "Caution", f"low {lo_t:.0f}°C — hard frost, black ice possible at night / helada, posible hielo negro"
                else:
                    continue
                en, es = DAY[nd]
                when = str(d.get("dloc") or "")
                when = f"{when[:4]}-{when[4:6]}-{when[6:8]}" if len(when) >= 8 else ""
                desc = f"SMN forecast {en} ({es}) near {t[0]} ({best['n']}): {what}"
                for h in p["hw"]:
                    if t[0] in h[2]:
                        out.setdefault(st, []).append([h[0], desc, code, [[t[1], t[2]]], "c", when])
                break  # nearest day only
    return out


def smn(us):
    data = fetch()
    out = rows_for(us, data)
    lows = sorted((float(d["tmin"]), d.get("nmun"), d.get("nes")) for d in data if d.get("ndia") in ("0", "1") and num(d.get("tmin")) is not None)[:3]
    print(f"SMN Mexico: {len(data)} municipal forecasts, coldest {lows}, rows {sum(len(v) for v in out.values())}")
    return out


if __name__ == "__main__":
    u = json.load(open("us.json"))
    r = smn(u)
    print({k: len(v) for k, v in r.items()})
