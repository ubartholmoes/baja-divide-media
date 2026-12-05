#!/usr/bin/env python3
"""Test mode: fake race data as if the Baja Divide FKT were already running.

Used when Ulrich adds "test" to a command. Nothing built in test mode is ever published, pushed or counted.

The fake race replays the 2022 record run (with its real stops) a little faster (pace factor, default 1.03,
i.e. the lead grows to ~3 % of the elapsed time), starting 30.12.2026 10:00 in Tecate.

  testmode.py plan N [--hour H] [--seed S]   -> JSON: N photo slots (km, day, time) ending at race hour H,
                                                 spaced ~40 min, plus "now" (km/day/time at H)
  testmode.py feed OUT.kml [--hour H]        -> fake Garmin MapShare KML (pings every 20 min) up to race hour H,
                                                 for day_recap.py --feed OUT.kml
Without --hour a random afternoon/evening (14-20 h local) on race day 2-10 is picked (seeded by --seed, default: today).
Pass the slot values to the renderers as --km/--day/--time (story_render, fkt_board, text_story),
--km to next_day, and --feed/--day (= now.day) to day_recap.
"""
import argparse, datetime as dt, json, os, random, sys
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)
from fkt_splits import record_km_at

D = json.load(open(os.path.join(KIT, "route_data.json"), encoding="utf-8"))
ROUTE, TR, RECORD_H, BCS_KM = D["route_km"], D["track"], 253.4, 1180
START_UTC = dt.datetime(2026, 12, 30, 18, 0, tzinfo=dt.timezone.utc)      # 10:00 PST in Tecate

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["plan", "feed"]); ap.add_argument("arg")
ap.add_argument("--hour", type=float); ap.add_argument("--seed", default=dt.date.today().isoformat())
ap.add_argument("--pace", type=float, default=1.03)
a = ap.parse_args()
if a.hour is not None: H = a.hour
else:   # a riding afternoon/evening (14:00-20:00 local) on race day 2-10, so photos and the day recap look real
    rnd = random.Random(a.seed); H = (rnd.randint(2, 10) - 1) * 24 + rnd.uniform(14, 20) - 10

def offset(km): return -7 if km >= BCS_KM else -8
def km_at(h):
    """fake position: the 2022 record run (incl. its stops) replayed `pace` times faster"""
    return max(0.0, min(ROUTE, record_km_at(h * a.pace, ROUTE, RECORD_H)))
def local(h, km):
    t = START_UTC + dt.timedelta(hours=h) + dt.timedelta(hours=offset(km))
    return (t.date() - dt.date(2026, 12, 29)).days, t.strftime("%H:%M"), t
def latlon(km):
    i = min(range(len(TR)), key=lambda j: abs(TR[j][0] - km)); return TR[i][1], TR[i][2]

if a.cmd == "plan":
    n = int(a.arg); slots = []
    for i in range(n):
        h = max(0.5, H - (n - 1 - i) * 40 / 60)
        k = km_at(h); day, tm, _ = local(h, k)
        slots.append({"km": round(k), "day": day, "time": tm, "race_h": round(h, 2)})
    k = km_at(H); day, tm, t = local(H, k)
    print(json.dumps({"slots": slots, "now": {"km": round(k), "day": day, "time": tm, "race_h": round(H, 2),
                                              "date": t.strftime("%d.%m.%Y")}}, indent=1))
else:
    pm = []; h = 0.0
    while h <= H + 1e-9:
        k = km_at(h); la, lo = latlon(k); t = START_UTC + dt.timedelta(hours=h)
        pm.append(f'<Placemark><TimeStamp><when>{t.strftime("%Y-%m-%dT%H:%M:%SZ")}</when></TimeStamp>'
                  f'<Point><coordinates>{lo},{la},0</coordinates></Point></Placemark>')
        h += 1 / 3
    open(a.arg, "w").write('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
                           '<Document><Folder>' + "".join(pm) + '</Folder></Document></kml>')
    print("fake feed", a.arg, len(pm), "pings up to race hour", round(H, 2), "km", round(km_at(H)))
