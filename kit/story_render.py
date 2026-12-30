#!/usr/bin/env python3
"""Baja Divide Instagram story (1080x1920 JPEG) from a photo.

KM, day, time and place come automatically from the photo's EXIF:
  time  = DateTimeOriginal (local time of capture, as the phone stored it)
  day   = date - 29.12.2026 (30.12. = DAY 1)
  km    = GPS position snapped onto the route (route_data.json "track", needs <= 15 km off-track)
Overrides: --km 417 --day 3 --time 15:39 --place "Vicente Guerrero"
Usage: story_render.py PHOTO OUT.jpg [--focus 0.5] [--hfocus 0.5] [--grade 1.0] [overrides]
"""
import argparse, datetime as dt, json, math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageOps
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)
from exiftime import shot_time
try:
    import pillow_heif; pillow_heif.register_heif_opener()
except ImportError:
    pass

W, H = 1080, 1920
TERRA, SAND, GOLD, NIGHT, CACTUS = (217, 98, 43), (242, 211, 160), (244, 184, 96), (26, 18, 11), (143, 176, 122)
START = dt.date(2026, 12, 30)
D = json.load(open(os.path.join(KIT, "route_data.json"), encoding="utf-8"))
ROUTE_KM = D["route_km"]
FONTDIR = os.path.join(KIT, "fonts")
FILES = {"Anton": "anton-latin-400-normal.woff", "Archivo Black": "archivo-black-latin-400-normal.woff",
         "Inter ExtraBold": "inter-latin-800-normal.woff", "Inter Bold": "inter-latin-700-normal.woff"}
def font(name, size):
    p = os.path.join(FONTDIR, FILES[name])
    if not os.path.isfile(p): p = subprocess.check_output(["fc-match", "-f", "%{file}", name]).decode()
    return ImageFont.truetype(p, int(size))

ap = argparse.ArgumentParser()
ap.add_argument("photo"); ap.add_argument("out")
ap.add_argument("--km", type=float); ap.add_argument("--day", type=int); ap.add_argument("--time"); ap.add_argument("--place")
ap.add_argument("--tminus", type=int, help="countdown days before the start (default: from the photo date, else today)")
ap.add_argument("--focus", type=float, default=0.5); ap.add_argument("--hfocus", type=float, default=0.5)
ap.add_argument("--grade", type=float, default=1.0)
ap.add_argument("--live", choices=["A", "B"], help="live-tracking story instead of the KM stamp (every 5th story)")
ap.add_argument("--live-url", default="WWW.UBA-CYCLING.DE/LIVE")
ap.add_argument("--overlay-only", action="store_true", help="output only gradient + stamp + footer as a transparent PNG (for video stories)")
a = ap.parse_args()

src = Image.open(a.photo); ex = src.getexif()
sub, gps = ex.get_ifd(0x8769), ex.get_ifd(0x8825)
# ---- time / day from EXIF ----
shot = None
if sub.get(36867):
    try: shot = shot_time(sub, gps)          # Baja local time (phone may still be on home time)
    except ValueError: pass
time_s = a.time or (shot.strftime("%H:%M") if shot else None)
day = a.day if a.day is not None else ((shot.date() - START).days + 1 if shot and shot.date() >= START else None)
# ---- km / place from GPS ----
km, place = a.km, a.place
if km is None and gps.get(2) and "track" in D:
    to_deg = lambda v, ref: (float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600) * (-1 if ref in ("S", "W") else 1)
    lat, lon = to_deg(gps[2], gps.get(1, "N")), to_deg(gps[4], gps.get(3, "E"))
    best = min(D["track"], key=lambda t: (t[1] - lat) ** 2 + ((t[2] - lon) * math.cos(math.radians(lat))) ** 2)
    off = 111.2 * math.hypot(best[1] - lat, (best[2] - lon) * math.cos(math.radians(lat)))
    if off <= 15: km = best[0]
if km is not None and not place:
    near = min(D["places"], key=lambda p: abs(p["km"] - km))
    if abs(near["km"] - km) <= 12: place = near["name"]

# ---- photo: cover-crop 9:16, grade ----
im = ImageOps.exif_transpose(src).convert("RGB"); r = W / H
if im.width / im.height > r:
    nw = round(im.height * r); x0 = round((im.width - nw) * a.hfocus); im = im.crop((x0, 0, x0 + nw, im.height))
else:
    nh = round(im.width / r); y0 = round((im.height - nh) * a.focus); im = im.crop((0, y0, im.width, y0 + nh))
im = im.resize((W, H), Image.LANCZOS)
if a.grade > 0 and not a.overlay_only:
    from desert_grade import apply_grade; im = apply_grade(im, a.grade)
im = im.convert("RGBA")
if a.overlay_only: im = Image.new("RGBA", (W, H), (0, 0, 0, 0))   # video stories: layer over the moving picture

# ---- compact stamp + footer, low in the frame (Instagram covers ~the bottom 230 px) ----
FOOT_Y = 1772          # route bar centre line (moved 100 px down on 16.12.2026)
STAMP_Y = 1700         # baseline of the KM figure
GH = 560
g = Image.new("L", (1, GH))
for y in range(GH): g.putpixel((0, y), int(235 * (y / (GH - 1)) ** 1.25))
grad = Image.new("RGBA", (W, GH), NIGHT + (0,)); grad.putalpha(g.resize((W, GH))); im.alpha_composite(grad, (0, H - GH))

SS = 4
SYMBOLS = "▲▼→●"           # not in the latin woff subsets -> draw these with DejaVu Sans Bold
_fb = {}
def gf(ch, f):
    if ch not in SYMBOLS: return f
    if f.size not in _fb:
        _fb[f.size] = ImageFont.truetype(subprocess.check_output(["fc-match", "-f", "%{file}", "DejaVu Sans:bold"]).decode(), int(f.size * 0.8))
    return _fb[f.size]
def spaced(d, xy, text, f, fill, track):
    x, y = xy
    for ch in text: d.text((x, y), ch, font=gf(ch, f), fill=fill, anchor="ls"); x += d.textlength(ch, font=gf(ch, f)) + track
    return x - track
def text_w(d, text, f, track): return sum(d.textlength(c, font=f) for c in text) + track * (len(text) - 1)

def draw_cactus(d, ox, oy, k, mirror):
    def qb(p0, p1, p2, n=12): return [((1-t)**2*p0[0]+2*(1-t)*t*p1[0]+t*t*p2[0], (1-t)**2*p0[1]+2*(1-t)*t*p1[1]+t*t*p2[1]) for t in [i/n for i in range(n+1)]]
    f = lambda x, y: (ox + x * k, oy + y * k)
    d.rectangle([f(43.4, 29.4), f(76.6, 184.7)], fill=CACTUS + (255,))
    cx, cy = f(60, 29.4); rr = 16.6 * k; d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=CACTUS + (255,))
    arms = [((50,132),(32,132),(20,132),(20,120),(20,74)), ((70,106),(88,106),(100,106),(100,94),(100,52))]
    if mirror: arms = [((70,124),(88,124),(100,124),(100,112),(100,66)), ((50,98),(32,98),(20,98),(20,86),(20,48))]
    w = 24 * k
    for a0, a1, ac, a2, a3 in arms:
        pts = [f(*p) for p in [a0, a1] + qb(a1, ac, a2)[1:] + [a3]]
        d.line(pts, fill=CACTUS + (255,), width=int(w), joint="curve")
        for p in (pts[0], pts[-1]): d.ellipse([p[0]-w/2, p[1]-w/2, p[0]+w/2, p[1]+w/2], fill=CACTUS + (255,))

def make_logo(cap):
    S = cap / 0.859 * SS; k = S / 200; fa = font("Anton", S)
    seq = ["D", "C1", "V", "C2", "D", "E"]
    wid = sum(fa.getlength(s) if s[0] != "C" else 108 * k for s in seq)
    bcap = cap * 0.30 * SS; fb = font("Archivo Black", bcap / 0.72); gap = cap * 0.22 * SS
    img = Image.new("RGBA", (int(wid + 4 * SS), int(bcap + gap + cap * SS + 4 * SS)), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    nat = sum(d.textlength(c, font=fb) for c in "BAJA"); spaced(d, (0, bcap), "BAJA", fb, TERRA + (255,), (wid - nat) / 3)
    base = bcap + gap + cap * SS; x = 0
    for s in seq:
        if s[0] == "C": draw_cactus(d, x - 6 * k, base - 184.7 * k, k, s == "C2"); x += 108 * k
        else: d.text((x, base), s, font=fa, fill=SAND + (255,), anchor="ls"); x += fa.getlength(s)
    return img.resize((img.width // SS, img.height // SS), Image.LANCZOS), (bcap + gap + cap * SS / 2) / SS

d = ImageDraw.Draw(im)
L = 60
# stamp: KM figure, and right of it two small lines (DAY · TIME / NEAR PLACE)
fkm, fsub, fpl = font("Anton", 88), font("Inter ExtraBold", 27), font("Inter Bold", 21)
def soft(xy, text, f, fill, track):  # small text with a soft dark halo for bright backgrounds
    from PIL import ImageFilter
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0)); hd = ImageDraw.Draw(halo)
    spaced(hd, xy, text, f, NIGHT + (235,), track)
    h_ = halo.filter(ImageFilter.GaussianBlur(4)); im.alpha_composite(h_); im.alpha_composite(h_)
    spaced(ImageDraw.Draw(im), xy, text, f, fill, track)
def dot(x, cy, r):
    dd = ImageDraw.Draw(im)
    dd.ellipse([x, cy - r, x + 2 * r, cy + r], fill=TERRA + (255,), outline=(255, 255, 255, 255), width=3)
    return x + 2 * r
if a.live == "A":   # big LIVE TRACKING, URL + "Link in Bio" to the right
    x = dot(L, STAMP_Y - 32, 13) + 16
    t = "LIVE TRACKING"
    d.text((x + 2, STAMP_Y + 2), t, font=fkm, fill=(0, 0, 0, 90), anchor="ls"); d.text((x, STAMP_Y), t, font=fkm, fill=(255, 255, 255, 255), anchor="ls")
    xs = x + d.textlength(t, font=fkm) + 26
    d.line([(xs - 13, STAMP_Y - 66), (xs - 13, STAMP_Y - 2)], fill=TERRA + (255,), width=4)
    soft((xs, STAMP_Y - 34), a.live_url.upper(), font("Inter ExtraBold", 25), GOLD + (255,), 1)
    soft((xs, STAMP_Y - 6), "LINK IN BIO", font("Inter Bold", 17), SAND + (235,), 2)
elif a.live == "B":  # small LIVE TRACKING label, big URL, tiny "Link in Bio" underneath
    x = dot(L, STAMP_Y - 112, 9) + 12
    soft((x, STAMP_Y - 102), "LIVE TRACKING", font("Inter ExtraBold", 27), GOLD + (255,), 3)
    fu = font("Anton", 70); t = a.live_url.lower().replace("www.", "")
    d = ImageDraw.Draw(im)
    d.text((L + 2, STAMP_Y - 18), t, font=fu, fill=(0, 0, 0, 90), anchor="ls"); d.text((L, STAMP_Y - 20), t, font=fu, fill=(255, 255, 255, 255), anchor="ls")
    soft((L + 2, STAMP_Y + 6), "LINK IN BIO", font("Inter Bold", 16), SAND + (235,), 2.5)
else:
    # before the start: countdown "T–17" (days until 30.12.) instead of the km figure, "ROAD TO BAJA" next to it
    ref = shot.date() if shot else dt.date.today()
    tminus = a.tminus if a.tminus is not None else ((START - ref).days if day is None and ref < START else None)
    if tminus is not None and tminus > 0:   # pre-start countdown wins even at the start line (photo snapped to km 0)
        km_txt = f"T\u2013{tminus}"
        parts_pre = ["ROAD TO BAJA"]
    else:
        km_txt = f"KM {int(round(km)):,}".replace(",", ".") if km is not None else "ROAD TO BAJA"
        parts_pre = []
    d.text((L + 2, STAMP_Y + 2), km_txt, font=fkm, fill=(0, 0, 0, 90), anchor="ls")
    d.text((L, STAMP_Y), km_txt, font=fkm, fill=(255, 255, 255, 255), anchor="ls")
    xs = L + d.textlength(km_txt, font=fkm) + 26
    parts = ([f"DAY {day}"] if day else []) + ([time_s] if time_s else [])
    if parts_pre:   # countdown: gold "ROAD TO BAJA", time in sand below
        lines_pre = [("ROAD TO BAJA", fsub, GOLD + (255,), 2)] + ([(time_s, fpl, SAND + (245,), 1.5)] if time_s else [])
    if parts or place or parts_pre:   # divider only when something stands to its right
        d.line([(xs - 13, STAMP_Y - 66), (xs - 13, STAMP_Y - 2)], fill=TERRA + (255,), width=4)
    line1 = "  ·  ".join(parts)
    lines = []
    if parts_pre: lines = lines_pre
    else:
        if line1: lines.append((line1, fsub, GOLD + (255,), 2))
        if place: lines.append((("NEAR " + place).upper(), fpl, SAND + (245,), 1.5))
    ys = {1: [-18], 2: [-34, -3], 3: [-52, -26, 0]}[len(lines)] if lines else []
    for (t_, f_, c_, tr_), yy in zip(lines, ys):
        soft((xs, STAMP_Y + yy), t_, f_, c_, tr_)

# footer: logo + route bar
d = ImageDraw.Draw(im)
logo, mid = make_logo(36); ly = round(FOOT_Y - mid); im.alpha_composite(logo, (L, ly))
big = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0)); b = ImageDraw.Draw(big)
x0 = (L + logo.width + 28) * SS; x1 = (W - L) * SS; ry = FOOT_Y * SS; th = 9 * SS
prog = 0 if km is None else max(0, min(1, km / ROUTE_KM)); xm = x0 + (x1 - x0) * prog
b.rounded_rectangle([x0, ry - th/2, x1, ry + th/2], radius=th/2, fill=SAND + (95,))
b.rounded_rectangle([x0, ry - th/2, max(xm, x0 + th), ry + th/2], radius=th/2, fill=TERRA + (255,))
re_ = 10 * SS; b.ellipse([x1-re_, ry-re_, x1+re_, ry+re_], fill=NIGHT + (255,), outline=SAND + (255,), width=4 * SS)
rm = 14 * SS; b.ellipse([xm-rm, ry-rm, xm+rm, ry+rm], fill=TERRA + (255,), outline=(255, 255, 255, 255), width=4 * SS)
im.alpha_composite(big.resize((W, H), Image.LANCZOS))
d = ImageDraw.Draw(im); fl = font("Inter Bold", 15)
spaced(d, (x0 / SS, FOOT_Y + 30), "TECATE", fl, SAND + (220,), 1.5)
t = "SAN JOSÉ DEL CABO"; spaced(d, (x1 / SS - text_w(d, t, fl, 1.5), FOOT_Y + 30), t, fl, SAND + (220,), 1.5)

if a.overlay_only: im.save(a.out)            # RGBA PNG
else: im.convert("RGB").save(a.out, quality=92, subsampling=0)
print("saved", a.out, {"km": km, "day": day, "time": time_s, "place": place, "tminus": locals().get("tminus")})
