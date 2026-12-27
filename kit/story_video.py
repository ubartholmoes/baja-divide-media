#!/usr/bin/env python3
"""Video story (9:16) from a clip with Ulrich's voice: the clip full-frame, subtitles with the active word in gold,
a sand equalizer, and the usual story stamp + footer (countdown before the start, KM/DAY/time/place during the race).

Usage: story_video.py VIDEO OUT.mp4 [--words words.json] [--km K --day D --time HH:MM --place P --tminus N]
                      [--focus 0.5 --hfocus 0.5] [--look 1] [--max 59]
- Time, date and GPS come from the clip's QuickTime metadata (com.apple.quicktime.creationdate / location.ISO6709),
  GPS snapped to the route track (<= 15 km) like photos. Before the start: countdown T–N; a clip shot long before
  the run-up (> 60 days before the start) counts from today.
- Without --words the clip is transcribed with transcribe.mjs (auto language); fix misheard words in words.json and
  re-run with --words to correct subtitles.
- Instagram story videos may be at most 60 s: longer clips are split at sentence/phrase gaps into OUT_1.mp4, OUT_2.mp4 …
"""
import argparse, datetime as dt, json, math, os, re, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)

W, H, FPS = 1080, 1920, 30
SAND, GOLD = (242, 211, 160), (244, 184, 96)
START = dt.date(2026, 12, 30)
FONTDIR = os.path.join(KIT, "fonts"); FONT_SUB = "Inter ExtraBold"
SUB_BOTTOM = 1430          # subtitle baseline area (bottom of the text block)
EQ_Y, EQ_H = 1470, 90      # equalizer band, just above the stamp (stamp baseline 1700, route bar 1772)

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("out")
ap.add_argument("--words"); ap.add_argument("--lang", default="")
ap.add_argument("--km", type=float); ap.add_argument("--day", type=int); ap.add_argument("--time"); ap.add_argument("--place")
ap.add_argument("--tminus", type=int)
ap.add_argument("--focus", type=float, default=0.5); ap.add_argument("--hfocus", type=float, default=0.5)
ap.add_argument("--look", type=float, default=1.0, help="mild warm 'Terracotta' look on the clip (0 = off)")
ap.add_argument("--max", type=float, default=59.0, help="max length per story part in seconds")
a = ap.parse_args()
tmp = tempfile.mkdtemp()

# ---------- metadata ----------
pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags", "-of", "json", a.video]))
tags = pr["format"].get("tags", {}); dur = float(pr["format"]["duration"])
shot = None
cd = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time")
if cd:
    try: shot = dt.datetime.fromisoformat(cd.replace("Z", "+00:00"))
    except ValueError:
        try: shot = dt.datetime.strptime(cd[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError: shot = None
loc = tags.get("com.apple.quicktime.location.ISO6709")
_m = re.match(r"([+-]\d+\.\d+)([+-]\d+\.\d+)", loc) if loc else None
_lat, _lon = (float(_m.group(1)), float(_m.group(2))) if _m else (None, None)
if shot is not None:
    from exiftime import aware_to_baja
    shot = aware_to_baja(shot, _lat, _lon)                        # Baja local time if shot there
time_s = a.time or (shot.strftime("%H:%M") if shot else None)
sdate = shot.date() if shot else None
day = a.day if a.day is not None else ((sdate - START).days + 1 if sdate and sdate >= START else None)
km = a.km
loc = tags.get("com.apple.quicktime.location.ISO6709")
if km is None and loc and day is not None:
    m = re.match(r"([+-]\d+\.\d+)([+-]\d+\.\d+)", loc)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        D = json.load(open(os.path.join(KIT, "route_data.json"), encoding="utf-8"))
        best = min(D["track"], key=lambda t: (t[1] - lat) ** 2 + ((t[2] - lon) * math.cos(math.radians(lat))) ** 2)
        if 111.2 * math.hypot(best[1] - lat, (best[2] - lon) * math.cos(math.radians(lat))) <= 15: km = best[0]
tminus = a.tminus
if tminus is None and km is None and day is None:
    recent = sdate and 0 < (START - sdate).days <= 60
    ref = sdate if recent else dt.date.today()
    if ref < START: tminus = (START - ref).days
    if not recent and not a.time: time_s = None     # old clip: its clock time would look like today's

# ---------- stamp + footer as a transparent layer (same code as photo stories) ----------
frame = f"{tmp}/frame.jpg"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(1.0, dur / 2)), "-i", a.video, "-frames:v", "1", frame], check=True)
cmd = [sys.executable, "-I", os.path.join(KIT, "story_render.py"), frame, f"{tmp}/overlay.png", "--overlay-only"]
for k, v in (("--km", km), ("--day", day), ("--time", time_s), ("--place", a.place), ("--tminus", tminus)):
    if v is not None: cmd += [k, str(v)]
print(subprocess.check_output(cmd).decode().strip())

# ---------- audio ----------
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "48000", "-ac", "1", f"{tmp}/audio.wav"], check=True)
nframes = int(math.ceil(dur * FPS))

# ---------- transcript ----------
wj = a.words
if not wj:
    wj = os.path.splitext(a.out)[0] + "_words.json"
    subprocess.run(["node", os.path.join(KIT, "transcribe.mjs"), f"{tmp}/audio.wav", wj] + ([a.lang] if a.lang else []), check=True)
words = []
for c in json.load(open(wj))["chunks"]:
    s, e = c["timestamp"]; e = e if e is not None else s + 0.2
    w = c["text"].strip()
    if w: words.append({"s": s, "e": max(e, s + 0.15), "w": w})
chunks, cur = [], []
for i, w in enumerate(words):
    cur.append(w); gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
    if len(cur) >= 4 or w["w"][-1:] in ".,!?" or gap > 0.6: chunks.append(cur); cur = []
if cur: chunks.append(cur)

# ---------- equalizer (as in baja_render.py) ----------
raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", f"{tmp}/audio.wav", "-f", "f32le", "-"])
sig = np.frombuffer(raw, np.float32); SR, NB, win = 48000, 26, 2048
edges = np.geomspace(90, 6000, NB + 1); freqs = np.fft.rfftfreq(win, 1 / SR); hann = np.hanning(win)
bins = [(freqs >= edges[b]) & (freqs < edges[b + 1]) for b in range(NB)]
mags = np.zeros((nframes, NB))
for f in range(nframes):
    c = int(f / FPS * SR); seg = sig[max(0, c - win // 2): c + win // 2]
    if len(seg) < win: seg = np.pad(seg, (0, win - len(seg)))
    sp = np.abs(np.fft.rfft(seg * hann))
    mags[f] = [sp[m].mean() if m.any() else 0 for m in bins]
db = 20 * np.log10(mags + 1e-6); lo, hi = np.percentile(db, 30), np.percentile(db, 99.5)
lvl = np.clip((db - lo) / (hi - lo + 1e-9), 0, 1) ** 1.3
lvl = np.concatenate([lvl[:, ::-1], lvl], axis=1)
sm = np.zeros_like(lvl)
for f in range(nframes):
    p = sm[f - 1] if f else 0
    sm[f] = np.where(lvl[f] > p, p + (lvl[f] - p) * 0.75, p + (lvl[f] - p) * 0.25)
nb = sm.shape[1]; margin = 170; step = (W - 2 * margin) / nb; bw = step * 0.5
def bars(v):
    img = Image.new("RGBA", (W, EQ_H), (0, 0, 0, 0)); dd = ImageDraw.Draw(img); cy = EQ_H / 2
    for i, x in enumerate(v):
        h = 6 + x * (EQ_H - 8 - 6); xx = margin + i * step + (step - bw) / 2
        dd.rounded_rectangle([xx, cy - h / 2, xx + bw, cy + h / 2], radius=bw / 2, fill=SAND + (235,))
    return img.tobytes()

# ---------- subtitles ----------
ts = lambda t: f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
bgr = lambda c: f"&H00{c[2]:02X}{c[1]:02X}{c[0]:02X}&"
ev = []
for ci, ch in enumerate(chunks):
    endc = min(chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else ch[-1]["e"] + 0.6, ch[-1]["e"] + 0.8)
    for wi, w in enumerate(ch):
        en = ch[wi + 1]["s"] if wi + 1 < len(ch) else endc
        txt = " ".join(("{\\c" + bgr(GOLD) + "}" + x["w"] + "{\\c&H00FFFFFF&}") if k == wi else x["w"] for k, x in enumerate(ch))
        ev.append(f"Dialogue: 0,{ts(w['s'])},{ts(en)},Sub,,0,0,0,,{txt}")
open(f"{tmp}/subs.ass", "w").write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT_SUB},60,&H00FFFFFF,&H00FFFFFF,&H000B121A,&H80000000,0,0,0,0,100,100,0,0,1,3.5,2,2,80,80,{H - SUB_BOTTOM},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ev) + "\n")

# ---------- render (whole clip) ----------
look = (f",colorbalance=rs={0.045*a.look:.3f}:gs={0.01*a.look:.3f}:bs={-0.045*a.look:.3f},eq=contrast={1+0.04*a.look:.3f}:saturation={1+0.06*a.look:.3f}"
        if a.look > 0 else "")
fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
      f"crop={W}:{H}:(iw-{W})*{a.hfocus}:(ih-{H})*{a.focus},fps={FPS}{look},format=rgba[v0];"
      f"[v0][1:v]overlay=0:0[v1];[2:v]format=rgba[eq];[v1][eq]overlay=0:{EQ_Y},"
      f"ass={tmp}/subs.ass:fontsdir={FONTDIR},format=yuv420p[v]")
full = f"{tmp}/full.mp4"
cmd = ["ffmpeg", "-v", "error", "-y", "-i", a.video, "-loop", "1", "-framerate", str(FPS), "-i", f"{tmp}/overlay.png",
       "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{EQ_H}", "-r", str(FPS), "-i", "-",
       "-i", f"{tmp}/audio.wav", "-filter_complex", fc, "-map", "[v]", "-map", "3:a",
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-frames:v", str(nframes), "-shortest", full]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for f in range(nframes): p.stdin.write(bars(sm[f]))
p.stdin.close(); p.wait()
if p.returncode: sys.exit("ffmpeg failed")

# ---------- split into story parts of <= --max seconds, cutting in speech gaps ----------
cuts, t0 = [0.0], 0.0
ends = [ch[-1]["e"] for ch in chunks]
while dur - t0 > a.max:
    cand = [e for e in ends if t0 + 10 < e <= t0 + a.max]
    t1 = (max(cand) + 0.25) if cand else t0 + a.max
    cuts.append(t1); t0 = t1
cuts.append(dur)
outs = []
if len(cuts) == 2:
    os.replace(full, a.out); outs = [a.out]
else:
    stem, ext = os.path.splitext(a.out)
    for i in range(len(cuts) - 1):
        o = f"{stem}_{i+1}{ext}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", full, "-ss", f"{cuts[i]:.2f}", "-to", f"{cuts[i+1]:.2f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", o], check=True)
        outs.append(o)
for o in outs:
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", o]))
    print("saved", o, f"{d:.1f}s", f"{os.path.getsize(o)/1e6:.1f} MB")
print(json.dumps({"km": km, "day": day, "time": time_s, "tminus": tminus, "shot": str(shot), "words": wj, "parts": len(outs)}))
