#!/usr/bin/env python3
"""Background road alerts through ntfy.sh (works while the Canadian Road app is closed).

Every run (GitHub Actions, every 15 min):
  1. computes black-ice risk for each Canadian highway the same way the app does
     (US states and Mexico: from the shared weather snapshot's hourly risk timeline, see us_mx()),
  2. adds official 511 ice/closure reports (official.json) and Environment Canada
     freezing-rain warnings (ec.json),
  3. posts a phone notification to that highway's ntfy topic when it newly becomes
     "very high" (now or within 6 hours) or newly closed.
People subscribe to a highway's topic in the free ntfy app (button inside Canadian Road).
State is kept in alert_state.json so the same alert is not sent again within 3 hours.
Standard library only.
"""
import json, math, re, sys, time, urllib.request

UA = "CanadianRoad/1.0 (+https://harpreetsinghjagpal-dot.github.io/BLACK-CE/)"
SITE = "https://harpreetsinghjagpal-dot.github.io/BLACK-CE/"
FRZ, RAIN, SNOW, FOG = {56, 57, 66, 67}, {51, 53, 55, 61, 63, 65, 80, 81, 82}, {71, 73, 75, 77, 85, 86}, {45, 48}
FRZ_AL = re.compile(r"freezing (rain|drizzle)|flash freeze", re.I)
NOW = int(time.time() * 1000)
REPEAT_MS = 3 * 3600 * 1000
MAX_SEND = 60


def topic(c, no, name):
    s = re.sub(r"[^a-z0-9]+", "-", f"{c}-{no}-{name}".lower()).strip("-")
    return "cr-" + s[:50].rstrip("-")


def km(a, b, c, d):
    r = math.pi / 180
    x = (d - b) * r * math.cos((a + c) / 2 * r)
    y = (c - a) * r
    return math.hypot(x, y) * 6371


def score(w):
    """Same rules as score() in index.html (reasons in English)."""
    s, why, T = 0, [], w["air"]
    if -6 <= T <= 1: s += 25; why.append(f"temperature {T:.1f}°C, right at freezing")
    elif 1 < T <= 3: s += 12; why.append(f"temperature {T:.1f}°C, may freeze tonight")
    elif -14 <= T < -6: s += 15; why.append(f"temperature {T:.1f}°C, road frozen")
    elif T < -14: s += 6
    if w["code"] in FRZ: s += 45; why.append("freezing rain / drizzle")
    elif w["code"] in RAIN and T <= 2: s += 30; why.append("rain in the cold")
    if w["pp"] >= 0.2 and T <= 2: s += 22; why.append(f"{w['pp']:.1f} mm rain/snow recently")
    if w["pm"] >= 1 and T <= 0: s += 20; why.append("meltwater refreezing")
    if w["code"] in FOG and T <= 1: s += 15; why.append("freezing fog")
    if w["dew"] is not None and T - w["dew"] <= 2 and T <= 1: s += 12; why.append("frost")
    if T > 0 and w["fm"] is not None and w["fm"] <= 0 and (w["pp"] >= 0.2 or w["code"] in RAIN): s += 15; why.append("wet road will freeze")
    if not w["day"] and w["cloud"] < 30 and w["wind"] < 10 and T <= 2: s += 8
    if w["code"] in SNOW: s += 8; why.append("snowing")
    if w.get("surf") is not None and w["surf"] <= 0.5 and T > 0 and (w["pp"] >= 0.1 or w["code"] in RAIN or (w["dew"] is not None and T - w["dew"] <= 2)):
        s += 20; why.append(f"road surface {w['surf']:.1f}°C")
    if T > 4 and w["code"] not in FRZ and not (w.get("surf") is not None and w["surf"] <= 0): s = min(s, 10)
    return max(0, min(100, s)), why


def hour_w(h, i):
    n = len(h["temperature_2m"])
    pm = max([h["temperature_2m"][j] for j in range(max(0, i - 9), i)] or [-99])
    pp = sum((h["precipitation"][j] or 0) for j in range(max(0, i - 6), i + 1))
    fut = [h["temperature_2m"][j] for j in range(i + 1, min(n, i + 7))]
    sf = h.get("soil_temperature_0cm")
    return {"air": h["temperature_2m"][i], "dew": h["dew_point_2m"][i], "code": h["weather_code"][i], "cloud": h["cloud_cover"][i],
            "wind": h["wind_speed_10m"][i], "day": bool(h["is_day"][i]), "pm": pm, "pp": round(pp, 1), "fm": min(fut) if fut else None,
            "surf": sf[i] if sf else None}


def get(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def load_sa():
    s = open("index.html", encoding="utf-8").read()
    i = s.index("const __SA=") + len("const __SA=")
    return json.JSONDecoder().raw_decode(s[i:])[0]


ICE_RE = re.compile(r"Ice|Slippery|Frost")


def post(tp, title, body, tag, pri, c):
    get("https://ntfy.sh/", json.dumps({"topic": tp, "title": title, "message": body, "tags": [tag], "priority": pri,
                                        "click": SITE + "#" + c.lower()}).encode(), {"Content-Type": "application/json"})


def us_mx(state, new_state, first, off, sent):
    """US states and Mexico: hourly risk from the shared weather snapshot (wx_us.json, refreshed every 6 hours
    with a 30-hour risk timeline) plus official reports every 15 minutes (state 511 sites, National Weather
    Service winter alerts, Mexico SMN forecast) from official.json."""
    try:
        us = json.load(open("us.json", encoding="utf-8"))
        wx = json.load(open("wx_us.json", encoding="utf-8"))
    except Exception as e:
        print("alerts: US/MX data missing", e); return sent
    hr_now = NOW // 3600000
    fresh = NOW - wx.get("t", 0) < 30 * 3600e3
    tl = {}
    for c, rows in (wx.get("p") or {}).items():
        for r in rows:
            if fresh and len(r) >= 12 and r[11]:
                t0, sc = r[11]
                k = hr_now - t0
                if 0 <= k < len(sc):
                    nxt = sc[k + 1:k + 7]
                    pk = max(nxt) if nxt else 0
                    tl[(c, r[0])] = (sc[k], pk, (t0 + k + 1 + nxt.index(pk)) if nxt else None)
    for c in us["order"]:
        p = us["p"][c]
        rc = off.get(c, [])
        mx = p.get("cc") == "MX"
        hw = "Carretera" if mx else "Hwy"
        for no, name, ts in p["hw"]:
            tp = topic(c, no, name)
            rs = [(n,) + tl[(c, n)] for n in ts if (c, n) in tl]
            mine = [r for r in rc if r[0] == no]
            ice = [r for r in mine if ICE_RE.search(str(r[2]))]
            closed = [r for r in mine if str(r[2]) == "Closed"]
            s = max([r[1] for r in rs] or [0])
            f = max([r[2] for r in rs] or [0])
            if ice: s = max(s, 85)
            prev = state.get(tp)
            new_topic = prev is None
            prev = prev or {}
            st = {"s": s, "f": f, "c": 1 if closed else 0, "n": prev.get("n", 0), "nc": prev.get("nc", 0)}
            msgs = []
            was_hot = prev.get("s", 0) >= 60 or prev.get("f", 0) >= 60
            if (s >= 60 or f >= 60) and not was_hot and NOW - prev.get("n", 0) > REPEAT_MS:
                if s >= 60:
                    worst = max(rs, key=lambda r: r[1]) if rs else None
                    why = (str(ice[0][1])[:180]) if ice else (f"near {worst[0]}" if worst else "")
                    msgs.append((f"{hw} {no} {name}: very high black ice risk ({s})",
                                 f"{why}\nਹਾਈਵੇ {no}: ਬਲੈਕ ਆਈਸ ਦਾ ਖ਼ਤਰਾ ਬਹੁਤ ਜ਼ਿਆਦਾ" + ("\nCarretera {}: riesgo muy alto de hielo negro".format(no) if mx else ""),
                                 "rotating_light", 5))
                else:
                    pk = max(rs, key=lambda r: r[2])
                    at = time.strftime("%H:00", time.gmtime(pk[3] * 3600)) if pk[3] else ""
                    msgs.append((f"{hw} {no} {name}: black ice risk rising ({f}) by {at} UTC",
                                 f"Forecast near {pk[0]}\nਹਾਈਵੇ {no}: ਅਗਲੇ ਕੁਝ ਘੰਟਿਆਂ ਵਿੱਚ ਖ਼ਤਰਾ ਬਹੁਤ ਵਧੇਗਾ" + ("\nCarretera {}: el riesgo subirá en las próximas horas".format(no) if mx else ""),
                                 "warning", 4))
                st["n"] = NOW
            if closed and not prev.get("c") and NOW - prev.get("nc", 0) > REPEAT_MS:
                msgs.append((f"{hw} {no} {name}: road closed", f"{str(closed[0][1])[:200]}\nਹਾਈਵੇ {no}: ਸੜਕ ਬੰਦ" + ("\nCarretera {}: cerrada".format(no) if mx else ""),
                             "no_entry", 5))
                st["nc"] = NOW
            new_state[tp] = st
            if first or new_topic:
                continue  # first time this road is seen: record only, no alert storm
            for title, body, tag, pri in msgs:
                if sent >= MAX_SEND: break
                try:
                    post(tp, title, body, tag, pri, c); sent += 1
                except Exception as e:
                    print("ntfy failed", tp, e, file=sys.stderr)
    return sent


def main():
    D = load_sa()
    towns = [(c, t) for c in D["order"] for t in D["p"][c]["towns"]]
    u = ("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(str(t[1]) for _, t in towns) +
         "&longitude=" + ",".join(str(t[2]) for _, t in towns) +
         "&hourly=temperature_2m,precipitation,dew_point_2m,weather_code,cloud_cover,wind_speed_10m,is_day,soil_temperature_0cm"
         "&past_hours=10&forecast_hours=8&timezone=GMT")
    arr = json.loads(get(u))
    arr = arr if isinstance(arr, list) else [arr]
    if len(arr) != len(towns):
        print("alerts: weather size mismatch"); return
    try: off = json.load(open("official.json", encoding="utf-8")).get("p", {})
    except Exception: off = {}
    try: ec = json.load(open("ec.json", encoding="utf-8")).get("p", {})
    except Exception: ec = {}
    risk = {}
    cur_hour = time.strftime("%Y-%m-%dT%H:00", time.gmtime())
    for (c, t), d in zip(towns, arr):
        h = d["hourly"]
        ci = max([k for k, tm in enumerate(h["time"]) if tm <= cur_hour] or [0])
        s, why = score(hour_w(h, ci))
        peak, pk_at, pk_why = 0, None, []
        for k in range(ci + 1, min(len(h["time"]), ci + 7)):
            ps, pw = score(hour_w(h, k))
            if ps > peak: peak, pk_at, pk_why = ps, h["time"][k], pw
        for a in ec.get(c, []):
            if FRZ_AL.search(a.get("n", "")) and any(t[0].lower() in ar.lower() for ar in a.get("a", [])):
                if s < 75: s = 75
                why.insert(0, "Environment Canada: " + a["n"])
        risk[(c, t[0])] = (s, why, peak, pk_at, pk_why, t[1], t[2])
    try: state = json.load(open("alert_state.json", encoding="utf-8"))
    except Exception: state = None
    first = state is None
    state = state or {}
    sent, new_state = 0, {}
    for c in D["order"]:
        p = D["p"][c]
        rc = off.get(c, p.get("rc", []))
        for no, name, ts in p["hw"]:
            tp = topic(c, no, name)
            rs = [risk[(c, n)] for n in ts if (c, n) in risk]
            if not rs: continue
            s = max(r[0] for r in rs)
            worst = max(rs, key=lambda r: r[0])
            mine = [r for r in rc if (re.findall(r"\d+", str(r[0])) or [""])[0] == no]
            near = lambda r: not (len(r) > 3 and r[3]) or any(km(q[0], q[1], x[5], x[6]) < 30 for q in r[3] for x in rs)
            ice = [r for r in mine if re.search(r"Ice|Slippery|Frost", str(r[2])) and near(r)]
            closed = [r for r in mine if str(r[2]) == "Closed" and near(r)]
            if ice: s = max(s, 85)
            fpk = max(rs, key=lambda r: r[2])
            prev = state.get(tp, {})
            st = {"s": s, "f": fpk[2], "c": 1 if closed else 0, "n": prev.get("n", 0), "nc": prev.get("nc", 0)}
            msgs = []
            hot_now, hot_soon = s >= 60, fpk[2] >= 60
            was_hot = prev.get("s", 0) >= 60 or prev.get("f", 0) >= 60
            if (hot_now or hot_soon) and not was_hot and NOW - prev.get("n", 0) > REPEAT_MS:
                if hot_now:
                    why = ("511: " + str(ice[0][2]) + " — " + str(ice[0][1])) if ice else (", ".join(worst[1][:2]) or "")
                    msgs.append((f"Hwy {no} {name}: very high black ice risk ({s})",
                                 f"Near {[n for n in ts if risk.get((c, n)) is worst][0]}: {why}\nਹਾਈਵੇ {no}: ਬਲੈਕ ਆਈਸ ਦਾ ਖ਼ਤਰਾ ਬਹੁਤ ਜ਼ਿਆਦਾ\nRoute {no} : risque de verglas très élevé",
                                 "rotating_light", 5))
                else:
                    at = (fpk[3] or "")[11:16]
                    msgs.append((f"Hwy {no} {name}: black ice risk rising ({fpk[2]}) by {at} UTC",
                                 f"{', '.join(fpk[4][:2])}\nਹਾਈਵੇ {no}: ਅਗਲੇ ਕੁਝ ਘੰਟਿਆਂ ਵਿੱਚ ਖ਼ਤਰਾ ਬਹੁਤ ਵਧੇਗਾ\nRoute {no} : risque très élevé dans les prochaines heures",
                                 "warning", 4))
                st["n"] = NOW
            if closed and not prev.get("c") and NOW - prev.get("nc", 0) > REPEAT_MS:
                r = closed[0]
                msgs.append((f"Hwy {no} {name}: road closed", f"{r[1]}\nਹਾਈਵੇ {no}: ਸੜਕ ਬੰਦ\nRoute {no} : route fermée", "no_entry", 5))
                st["nc"] = NOW
            new_state[tp] = st
            if first:
                continue
            for title, body, tag, pri in msgs:
                if sent >= MAX_SEND: break
                try:
                    get("https://ntfy.sh/", json.dumps({"topic": tp, "title": title, "message": body, "tags": [tag], "priority": pri,
                                                        "click": SITE + "#" + c.lower()}).encode(), {"Content-Type": "application/json"})
                    sent += 1
                except Exception as e:
                    print("ntfy failed", tp, e, file=sys.stderr)
    sent = us_mx(state, new_state, first, off, sent)
    # write only when levels change (keeps commits small)
    sig = lambda S: {k: (v["s"] >= 60, v["f"] >= 60, v["c"], v["n"], v["nc"]) for k, v in S.items()}
    if first or sig(new_state) != sig(state):
        json.dump(new_state, open("alert_state.json", "w", encoding="utf-8"), separators=(",", ":"))
    print(f"alerts: {len(new_state)} highways, sent {sent}{' (first run: state only)' if first else ''}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("alerts.py failed:", e, file=sys.stderr)
