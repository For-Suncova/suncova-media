# Interactive "play along" reels, generated in code (no stock footage):
#  odd       find the odd emoji in a grid, 2-3 levels, countdown bar, red circle reveal
#  colour    find the square with a slightly different colour, levels get harder
#  pause     emoji cards flip fast: "Pause to find your spirit animal / next trip", then a summary grid
#  quiz      guess the country (or anything) from 3 emojis, rounds with reveal
#  afterimage  stare at the dot on a colour-inverted photo, it turns black-and-white and your brain adds the colour
# Same top text / footer / stained-glass end card as the other reels.
# Usage (from the folder holding tools/ and 1_ready/): python3 tools/gen_games.py spec.json [names...] [--still t]
import json, math, os, subprocess, sys, colorsys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "tools"); import make_reels2 as M, gen_glass as G

W, H, FPS = 1080, 1920, 30
FBY, FH = M.FBY, M.FH
PAPER = (247, 243, 236); INK = (28, 26, 30); RED = (214, 40, 57)
EF = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
_ec = {}

def emoji(ch, size):
    if (ch, size) not in _ec:
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((20, 20), ch, font=ImageFont.truetype(EF, 109), embedded_color=True)
        im = im.crop(im.getbbox()); s = size / max(im.size)
        _ec[(ch, size)] = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    return _ec[(ch, size)]

def centred(d, y, text, f, fill, track=0):
    if track: tw = M.tracked_w(d, text, f, track); M.tracked(d, ((W - tw) / 2, y), text, f, fill, track)
    else: d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)

def pill(d, y, text):
    f = M.font("sans", 30); tw = M.tracked_w(d, text, f, 6)
    d.rounded_rectangle([(W - tw) / 2 - 34, y - 14, (W + tw) / 2 + 34, y + 50], radius=32, fill=INK)
    M.tracked(d, ((W - tw) / 2, y), text, f, M.GOLD, 6)

def paper(): return Image.new("RGB", (W, FH), PAPER)

def fmt_odd(r, rng):
    segs, t = [], 0.0
    for li, lv in enumerate(r["levels"]):
        cols, rows = lv["grid"]; secs = lv.get("secs", 4.5); cell = min(980 / cols, 860 / rows); es = int(cell * 0.8)
        gx, gy = (W - cols * cell) / 2, 110 + (FH - 160 - rows * cell) / 2; oi = int(rng.integers(rows * cols))
        im = paper(); d = ImageDraw.Draw(im); pill(d, 34, f"LEVEL {li + 1}" + (f"  ·  {lv['tag']}" if lv.get("tag") else ""))
        for k in range(rows * cols):
            rr, cc = divmod(k, cols); e = emoji(lv["odd"] if k == oi else lv["base"], es)
            im.paste(e, (int(gx + cc * cell + (cell - e.width) / 2), int(gy + rr * cell + (cell - e.height) / 2)), e)
        rv = im.copy(); dr = ImageDraw.Draw(rv); rr, cc = divmod(oi, cols); cx, cy = gx + cc * cell + cell / 2, gy + rr * cell + cell / 2
        dr.ellipse([cx - cell * 0.66, cy - cell * 0.66, cx + cell * 0.66, cy + cell * 0.66], outline=RED, width=10)
        play = secs - 1.0
        segs += [(t, t + play, im, "hook", ("bar", t, t + play)), (t + play, t + secs, rv, "hook", None)]; t += secs
    return segs, t

def fmt_colour(r, rng):
    segs, t = [], 0.0
    for li, lv in enumerate(r["levels"]):
        n, secs = lv["n"], lv.get("secs", 2.8); c = G.rgb(lv["color"]) / 255
        h, l, s = colorsys.rgb_to_hls(*c); dl = lv["delta"] / 255; odd = colorsys.hls_to_rgb(h, l + dl if l < 0.5 else l - dl, s)
        base = tuple(int(v * 255) for v in c); oc = tuple(int(v * 255) for v in odd)
        size = 880 / n; g = size * 0.09; x0, y0 = (W - n * size) / 2, 110 + (FH - 160 - n * size) / 2; oi = int(rng.integers(n * n))
        im = paper(); d = ImageDraw.Draw(im); pill(d, 34, f"LEVEL {li + 1} OF {len(r['levels'])}")
        for k in range(n * n):
            rr, cc = divmod(k, n); x, y = x0 + cc * size + g / 2, y0 + rr * size + g / 2
            d.rounded_rectangle([x, y, x + size - g, y + size - g], radius=size * 0.16, fill=oc if k == oi else base)
        rv = im.copy(); dr = ImageDraw.Draw(rv); rr, cc = divmod(oi, n); x, y = x0 + cc * size + g / 2, y0 + rr * size + g / 2
        dr.rounded_rectangle([x - 8, y - 8, x + size - g + 8, y + size - g + 8], radius=size * 0.18, outline=INK, width=9)
        play = secs - 0.8
        segs += [(t, t + play, im, "hook", ("bar", t, t + play)), (t + play, t + secs, rv, "hook", None)]; t += secs
    return segs, t

def card(e, title, sub):
    im = paper(); d = ImageDraw.Draw(im); em = emoji(e, 380); im.paste(em, ((W - em.width) // 2, 120 + (400 - em.height) // 2), em)
    centred(d, 590, title, M.font("serif", 104), INK); centred(d, 740, sub.upper(), M.font("sans", 32), (150, 118, 60), 6); return im

def fmt_pause(r, rng):
    items = r["items"]; cards = [card(*it) for it in items]; segs, t, step, spin = [], 0.0, r.get("step", 0.2), r.get("spin", 8.0)
    order, last = [], -1
    while len(order) * step < spin:
        p = list(rng.permutation(len(items)))
        if p[0] == last: p.append(p.pop(0))
        order += p; last = order[-1]
    for k in order[:int(spin / step)]: segs.append((t, t + step, cards[k], "hook", None)); t += step
    im = paper(); d = ImageDraw.Draw(im); cols = 4; rows = math.ceil(len(items) / cols); cw, ch = 980 / cols, 860 / rows
    for k, (e, title, _) in enumerate(items):
        rr, cc = divmod(k, cols); cx, cy = 50 + cc * cw + cw / 2, 120 + rr * ch; em = emoji(e, int(min(cw, ch) * 0.52))
        im.paste(em, (int(cx - em.width / 2), int(cy)), em); f = M.font("sans", 28); tw = d.textlength(title, font=f)
        d.text((cx - tw / 2, cy + min(cw, ch) * 0.58), title, font=f, fill=INK)
    segs.append((t, t + 2.6, im, "rev", None)); return segs, t + 2.6

def fmt_quiz(r, rng):
    segs, t, n = [], 0.0, len(r["rounds"])
    for i, rd in enumerate(r["rounds"]):
        secs = rd.get("secs", 3.2); im = paper(); d = ImageDraw.Draw(im); pill(d, 34, f"ROUND {i + 1} / {n}")
        for k, e in enumerate(rd["emojis"]):
            em = emoji(e, 240); cx = W / 2 + (k - 1) * 310; im.paste(em, (int(cx - em.width / 2), 240 + (240 - em.height) // 2), em)
        rv = im.copy(); centred(d, 620, "?", M.font("serif", 150), (170, 160, 150))
        centred(ImageDraw.Draw(rv), 640, rd["answer"], M.font("serif", 118), INK)
        play = secs - 1.0
        segs += [(t, t + play, im, "hook", ("bar", t, t + play)), (t + play, t + secs, rv, "hook", None)]; t += secs
    return segs, t

def fmt_afterimage(r, rng, tmp):
    src, at = r["image"]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(at), "-i", src, "-frames:v", "1", f"{tmp}/src.png"], check=True)
    im = Image.open(f"{tmp}/src.png").convert("RGB"); s = max(W / im.width, FH / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    im = im.crop(((im.width - W) // 2, (im.height - FH) // 2, (im.width - W) // 2 + W, (im.height - FH) // 2 + FH))
    a = np.asarray(im).astype(np.uint8); hsv = cv2.cvtColor(255 - a, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.45, 0, 255); neg = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    gray = np.repeat(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)[..., None], 3, axis=2)
    def dot(arr):
        p = Image.fromarray(arr); d = ImageDraw.Draw(p); cx, cy = W / 2, FH / 2
        d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=(255, 255, 255)); d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(10, 10, 10)); return p
    stare = r.get("stare", 12); segs = []
    for k in range(stare):
        p = dot(neg); d = ImageDraw.Draw(p); txt = str(stare - k); f = M.font("serif", 64)
        d.rounded_rectangle([W / 2 - 60, FH - 120, W / 2 + 60, FH - 30], radius=26, fill=(12, 12, 12))
        d.text(((W - d.textlength(txt, font=f)) / 2, FH - 118), txt, font=f, fill=(255, 255, 255))
        segs.append((k, k + 1, p, "hook", None))
    segs.append((stare, stare + 3.2, dot(gray), "rev", None))
    segs.append((stare + 3.2, stare + 5.8, Image.fromarray(a), "rev2", None))
    return segs, stare + 5.8

# ---- colour plates ("Only 1% can see the number"): dots in two colour families, digits hidden by similar lightness
PLATES = {"easy": (["#e07a3f", "#d9534f", "#f08a4b", "#e8654a"], ["#7fb069", "#9bc37a", "#6a9955", "#8cbf6a"]),
          "medium": (["#c98b4a", "#d19a55", "#bf7f45", "#cc8f52"], ["#9aa65a", "#a8b067", "#8f9a50", "#a2aa60"]),
          "hard": (["#b98d6a", "#c39672", "#b08566"], ["#a99a74", "#b3a37e", "#a0926c"]),
          "expert": (["#ab9fbf", "#b3a6c6", "#a497b8"], ["#a6a3b2", "#aeaab9", "#a09dac"])}

def plate_img(number, level, rng, size=820):
    import cairocffi as cairo
    ins, outs = [[G.rgb(c) for c in cs] for cs in PLATES[level]]
    m = Image.new("L", (size, size), 0); d = ImageDraw.Draw(m); f = M.font("sans", int(size * 0.44)); sw = int(size * 0.02)
    gap = size * 0.07; ws = [d.textbbox((0, 0), ch, font=f, stroke_width=sw) for ch in number]
    x = (size - sum(b[2] - b[0] for b in ws) - gap * (len(number) - 1)) / 2
    for ch, b in zip(number, ws):                                      # digits drawn apart so they don't merge
        d.text((x - b[0], (size - b[3] - b[1]) / 2), ch, font=f, fill=255, stroke_width=sw, stroke_fill=255); x += b[2] - b[0] + gap
    mask = np.asarray(m); R, c, cs, grid, dots = size * 0.48, size / 2, 40, {}, []
    for r in (13, 11, 9, 7, 5, 4):
        for _ in range(2500 if r > 9 else 6000):
            x0, y0 = rng.uniform(c - R + r, c + R - r), rng.uniform(c - R + r, c + R - r)
            if (x0 - c) ** 2 + (y0 - c) ** 2 > (R - r) ** 2: continue
            gx, gy = int(x0 // cs), int(y0 // cs)
            if any((x0 - x1) ** 2 + (y0 - y1) ** 2 < (r + r1 + 2.5) ** 2
                   for i in (gx - 1, gx, gx + 1) for j in (gy - 1, gy, gy + 1) for x1, y1, r1 in grid.get((i, j), ())): continue
            grid.setdefault((gx, gy), []).append((x0, y0, r)); dots.append((x0, y0, r))
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size); ctx = cairo.Context(s)
    for x0, y0, r in dots:
        fam = ins if mask[int(y0), int(x0)] > 127 else outs
        col = np.clip(fam[int(rng.integers(len(fam)))] * rng.uniform(0.94, 1.05), 0, 255) / 255
        ctx.arc(x0, y0, r, 0, 2 * math.pi); ctx.set_source_rgb(*col); ctx.fill()
    pre, a = G.argb(s, size, size)
    return Image.fromarray(np.clip(np.array(PAPER, np.float32) * (1 - a) + pre * 255, 0, 255).astype(np.uint8))

def fmt_plates(r, rng):
    segs, t, n = [], 0.0, len(r["plates"])
    for i, p in enumerate(r["plates"]):
        secs = p.get("secs", 4.0); im = paper(); im.paste(plate_img(p["number"], p["level"], rng), (130, 110))
        d = ImageDraw.Draw(im); pill(d, 34, f"PLATE {i + 1} / {n}")
        rv = im.copy(); dr = ImageDraw.Draw(rv); dr.rectangle([0, 0, W, 100], fill=PAPER); pill(dr, 34, f"IT'S {p['number']}")
        play = secs - 1.1
        segs += [(t, t + play, im, "hook", ("bar", t, t + play)), (t + play, t + secs, rv, "hook", None)]; t += secs
    return segs, t

# ---- spot the difference on a real photo: 3-5 automatic edits (recolour, flip, remove, clone) in textured spots
def make_diffs(a, n, rng):
    a = a.copy(); h, w = a.shape[:2]; g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float32)
    mag = cv2.GaussianBlur(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)), (0, 0), 15)
    b = 70; mag[:b] = 0; mag[-b:] = 0; mag[:, :b] = 0; mag[:, -b:] = 0; pts = []
    for idx in np.argsort(mag.ravel())[::-1][::29]:
        y, x = divmod(int(idx), w)
        if all((x - px) ** 2 + (y - py) ** 2 > 170 ** 2 for px, py, _ in pts): pts.append((x, y, int(rng.uniform(34, 48))))
        if len(pts) == n: break
    ops = ["recolor", "flip", "remove", "clone"]; rng.shuffle(ops)
    for k, (x, y, r) in enumerate(pts):
        op = ops[k % 4]; m = np.zeros((h, w), np.float32); cv2.circle(m, (x, y), r, 1, -1, cv2.LINE_AA); m = cv2.GaussianBlur(m, (0, 0), 3)[..., None]
        if op == "recolor":
            hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV).astype(np.int32); hsv[..., 0] = (hsv[..., 0] + 60) % 180
            hsv[..., 1] = np.clip(hsv[..., 1] + 80, 0, 255); alt = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
        elif op == "flip":
            alt = a.copy(); alt[y - r:y + r, x - r:x + r] = a[y - r:y + r, x - r:x + r][::-1, ::-1]
        elif op == "remove":
            mm = np.zeros((h, w), np.uint8); cv2.circle(mm, (x, y), r + 2, 255, -1); alt = cv2.inpaint(a, mm, 9, cv2.INPAINT_TELEA)
        else:
            sx, sy = int(rng.uniform(b + r, w - b - r)), int(rng.uniform(b + r, h - b - r)); alt = a.copy()
            alt[y - r:y + r, x - r:x + r] = a[sy - r:sy + r, sx - r:sx + r]
        a = (a * (1 - m) + alt * m).astype(np.uint8)
    return a, pts

def fmt_spotdiff(r, rng, tmp):
    src, at = r["image"]; n = r.get("count", 4); secs = r.get("secs", 12.0); iw, ih = 1040, 470
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(at), "-i", src, "-frames:v", "1", f"{tmp}/sd.png"], check=True)
    im = Image.open(f"{tmp}/sd.png").convert("RGB"); s = max(iw / im.width, ih / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    im = im.crop(((im.width - iw) // 2, (im.height - ih) // 2, (im.width - iw) // 2 + iw, (im.height - ih) // 2 + ih))
    a = np.asarray(im); b, pts = make_diffs(a, n, rng)
    def page(k):
        p = paper(); top, bot = Image.fromarray(a), Image.fromarray(b)
        if k:
            for im2 in (top, bot):
                d = ImageDraw.Draw(im2)
                for x, y, rr in pts[:k]: d.ellipse([x - rr - 14, y - rr - 14, x + rr + 14, y + rr + 14], outline=RED, width=8)
        p.paste(top, (20, 28)); p.paste(bot, (20, 516)); return p
    segs = [(0, secs, page(0), "hook", ("bar", 0, secs))]; t = secs
    for k in range(1, len(pts) + 1): segs.append((t, t + 0.5, page(k), "hook", None)); t += 0.5
    return segs, t

# ---- guess the sound: animal sound plays with a live waveform, 3 emoji options, then the answer lights up
def envelope(path, start, dur):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(start), "-t", str(dur), "-i", path, "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32); hop = 16000 // FPS; k = max(1, len(x) // hop)
    e = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2)) if len(x[i * hop:(i + 1) * hop]) else 0 for i in range(k)])
    return e / (e.max() + 1e-6)

def fmt_sound(r, rng):
    segs, t, n, sfx = [], 0.0, len(r["rounds"]), []
    for i, rd in enumerate(r["rounds"]):
        secs = rd.get("secs", 4.6); play = secs - 1.2
        full = envelope(rd["sound"], 0, 12); s0 = rd.get("start", max(0.0, float(np.argmax(full > 0.25)) / FPS - 0.08))
        dur = min(rd.get("dur", play), play); env = envelope(rd["sound"], s0, dur); sfx.append((rd["sound"], s0, dur, t))
        def page(reveal):
            p = paper().convert("RGBA"); d = ImageDraw.Draw(p); pill(d, 34, f"ROUND {i + 1} / {n}  ·  SOUND ON")
            sp = emoji("🔊", 120); p.paste(sp, ((W - sp.width) // 2, 120), sp)
            for k, (e, name) in enumerate(rd["options"]):
                cx = W / 2 + (k - 1) * 330; x0, y0 = cx - 150, 640
                ok = reveal and k == rd["answer"]
                d.rounded_rectangle([x0, y0, x0 + 300, y0 + 300], radius=36, fill=(255, 255, 255), outline=(46, 160, 67) if ok else (220, 212, 200), width=10 if ok else 3)
                em = emoji(e, 150); p.paste(em, (int(cx - em.width / 2), y0 + 30), em)
                f = M.font("sans", 34); d.text((cx - d.textlength(name, font=f) / 2, y0 + 220), name, font=f, fill=INK)
                if reveal and not ok:
                    ov = Image.new("RGBA", p.size, (0, 0, 0, 0)); ImageDraw.Draw(ov).rounded_rectangle([x0, y0, x0 + 300, y0 + 300], radius=36, fill=PAPER + (175,))
                    p = Image.alpha_composite(p, ov); d = ImageDraw.Draw(p)
            return p.convert("RGB")
        segs += [(t, t + play, page(False), "hook", ("wave", t, t + play, env)), (t + play, t + secs, page(True), "hook", None)]; t += secs
    r["_sfx"] = sfx; return segs, t

# ---- zoom: guess the animal / place from an extreme close-up that slowly zooms out (real photo frame from a clip)
def cover(im, w, h):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2; return np.asarray(im.crop((x, y, x + w, y + h)))

def blend_rows(band, ov):                       # alpha-blend a prerendered RGBA overlay (only rows that have alpha)
    a = ov[..., 3]; rows = np.where(a.max(axis=1) > 0)[0]
    if len(rows) == 0: return band
    y0, y1 = rows[0], rows[-1] + 1; al = a[y0:y1, :, None].astype(np.float32) / 255
    band[y0:y1] = (band[y0:y1] * (1 - al) + ov[y0:y1, :, :3] * al).astype(np.uint8); return band

def fmt_zoom(r, rng, tmp):
    segs, t, n = [], 0.0, len(r["rounds"])
    for i, rd in enumerate(r["rounds"]):
        src, at = rd["image"]; p = f"{tmp}/z{i}.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(at), "-i", src, "-frames:v", "1", p], check=True)
        im = Image.open(p).convert("RGB"); k = max(1.0, min(im.width / W, im.height / FH, 2.5))
        tw_, th_ = int(W * k), int(FH * k); sc = max(tw_ / im.width, th_ / im.height)
        base = cover(im, tw_, th_); bh, bw = base.shape[:2]; ofx, ofy = rd.get("focus", [0.5, 0.45])   # focus in original-frame coords
        fx = min(max((ofx * im.width * sc - (im.width * sc - tw_) / 2) / tw_, 0), 1); fy = min(max((ofy * im.height * sc - (im.height * sc - th_) / 2) / th_, 0), 1)
        z0 = rd.get("zoom", min(6.0, 2.2 * k + 1.5)); play = rd.get("secs", 5.5)
        ov = Image.new("RGBA", (W, FH), (0, 0, 0, 0)); pill(ImageDraw.Draw(ov), 34, f"ROUND {i + 1} / {n}  ·  GUESS IT"); ov = np.asarray(ov)
        def view(pp, base=base, bw=bw, bh=bh, z0=z0, fx=fx, fy=fy, ov=ov):
            s = z0 ** max(0.0, 1 - pp / 0.85); u = (s - 1) / (z0 - 1)
            cw, ch = bw / s, bh / s; cx = bw / 2 + (fx * bw - bw / 2) * u; cy = bh / 2 + (fy * bh - bh / 2) * u
            x0 = min(max(cx - cw / 2, 0), bw - cw); y0 = min(max(cy - ch / 2, 0), bh - ch)
            M_ = np.float32([[W / cw, 0, -x0 * W / cw], [0, FH / ch, -y0 * FH / ch]])
            return blend_rows(cv2.warpAffine(base, M_, (W, FH), flags=cv2.INTER_LINEAR), ov)
        rv = Image.fromarray(view(1.0)).convert("RGB"); d = ImageDraw.Draw(rv); f = M.font("serif", 86)
        tw = d.textlength(rd["answer"], font=f); d.rounded_rectangle([(W - tw) / 2 - 50, FH - 230, (W + tw) / 2 + 50, FH - 80], radius=40, fill=INK)
        d.text(((W - tw) / 2, FH - 218), rd["answer"], font=f, fill=(255, 255, 255))
        segs += [(t, t + play, Image.fromarray(view(0.0)), "hook", ("anim", t, t + play, view, True)), (t + play, t + play + 1.6, rv, "hook", None)]
        t += play + 1.6
    return segs, t

# ---- race: emoji lanes running at real (approx.) top speeds, or bars growing to real heights; guess the winner first
def fmt_race(r, rng):
    items = r["items"]; n = len(items); unit = r.get("unit", "km/h"); vmax = max(it[2] for it in items); vmin = min(it[2] for it in items)
    fsmall, fval = M.font("sans", 26), M.font("sans", 30)
    if r.get("mode", "race") == "race":
        top, lh = 120, (FH - 170) / n; x0, xf = 250, 950; es = int(min(lh * 0.7, 96))
        bgim = paper(); d = ImageDraw.Draw(bgim); pill(d, 34, r.get("pill", "WHO WINS? PICK ONE"))
        for k, it in enumerate(items):
            y = top + k * lh; d.line([(40, y + lh), (W - 40, y + lh)], fill=(222, 214, 200), width=2)
            d.text((40, y + lh / 2 - 16), it[1], font=fsmall, fill=INK)
        for yy in range(int(top), int(top + n * lh), 20):
            for c in range(2): d.rectangle([xf + 12 + c * 10, yy + (10 if c else 0), xf + 22 + c * 10, yy + (20 if c else 10)], fill=INK)
        ems = [emoji(it[0], es).transpose(Image.FLIP_LEFT_RIGHT) for it in items]
        tf = 3.0; T = min(8.5, tf * vmax / vmin + 0.4); order = sorted(range(n), key=lambda k: -items[k][2])
        def draw(tt):
            im = bgim.copy(); d = ImageDraw.Draw(im)
            for k, it in enumerate(items):
                pr = min(1.0, tt / (tf * vmax / it[2])); y = top + k * lh + (lh - ems[k].height) / 2
                bob = 0 if pr >= 1 else 4 * math.sin(tt * 22 + k)
                im.paste(ems[k], (int(x0 + (xf - x0 - ems[k].width) * pr), int(y + bob)), ems[k])
                if pr >= 1:
                    rank = order.index(k) + 1; lab = f"#{rank}  {it[2]:g} {unit}"
                    d.text((x0, top + k * lh + 6), lab, font=fval, fill=RED if rank == 1 else (120, 100, 60))
            return im
        segs = [(0, 2.2, draw(0), "hook", None),
                (2.2, 2.2 + T, draw(0), "hook", ("anim", 2.2, 2.2 + T, lambda pp: np.asarray(draw(pp * T)), False))]
        return segs, 2.2 + T
    # bars: columns grow at the same speed; the tallest keeps going longest
    its = sorted(items, key=lambda it: it[2]); cw = (W - 80) / n; base_y = FH - 200; hmax = base_y - 190; es = int(min(cw * 0.62, 84))
    bgim = paper(); d = ImageDraw.Draw(bgim); pill(d, 34, r.get("pill", "GUESS THE TALLEST"))
    d.line([(30, base_y), (W - 30, base_y)], fill=INK, width=4); fn = M.font("sans", 22)
    for k, it in enumerate(its):
        cx = 40 + cw * (k + 0.5); e = emoji(it[0], es); bgim.paste(e, (int(cx - e.width / 2), base_y + 14), e)
        words = it[1].split(); lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words), ""]
        if len(words) == 2 and d.textlength(it[1], font=fn) > cw - 6: lines = words
        for j, ln in enumerate(lines[:2]): d.text((cx - d.textlength(ln, font=fn) / 2, base_y + 20 + es + j * 26), ln, font=fn, fill=INK)
    cols = [tuple(int(v) for v in G.rgb(c)) for c in r["palette"]]; T = 6.0
    def draw(tt):
        im = bgim.copy(); d = ImageDraw.Draw(im)
        for k, it in enumerate(its):
            cx = 40 + cw * (k + 0.5); hv = min(it[2], vmax * tt / T); h = hmax * hv / vmax
            d.rounded_rectangle([cx - cw * 0.31, base_y - h, cx + cw * 0.31, base_y], radius=10, fill=cols[k % len(cols)])
            if h > 2:
                lab = f"{hv:,.0f}" if hv >= 10 else f"{hv:.2f}".rstrip("0").rstrip("."); d.text((cx - d.textlength(lab, font=fsmall) / 2, base_y - h - 34), lab, font=fsmall, fill=INK)
        if tt >= T: centred(d, 112, f"in {unit}", fsmall, (120, 100, 60), 4)
        return im
    segs = [(0, 2.0, draw(0), "hook", None),
            (2.0, 2.0 + T + 0.4, draw(0), "hook", ("anim", 2.0, 2.0 + T + 0.4, lambda pp: np.asarray(draw(pp * (T + 0.4))), False)),
            (2.4 + T, 3.4 + T, draw(T + 1), "hook", None)]
    return segs, 3.4 + T

def build(reel, tmp, still=None):
    rng = np.random.default_rng(__import__("zlib").crc32(reel["name"].encode())); acc = reel["account"]; st = reel["style"]
    if st == "afterimage": segs, t_play = fmt_afterimage(reel, rng, tmp)
    elif st == "spotdiff": segs, t_play = fmt_spotdiff(reel, rng, tmp)
    elif st == "zoom": segs, t_play = fmt_zoom(reel, rng, tmp)
    else: segs, t_play = {"odd": fmt_odd, "colour": fmt_colour, "pause": fmt_pause, "quiz": fmt_quiz,
                          "plates": fmt_plates, "sound": fmt_sound, "race": fmt_race}[st](reel, rng)
    if st in ("odd", "colour", "quiz", "plates", "spotdiff", "sound", "zoom", "race"):  # hold the last reveal with the comment question
        segs.append((t_play, t_play + 1.9, segs[-1][2], "rev", None)); t_play += 1.9
    T_END = t_play; TOTAL = T_END + 3.0
    pal = [tuple(int(v) for v in G.rgb(c)) for c in reel["palette"]]
    bg = np.zeros((H, W, 3), np.float32); yy = np.linspace(0, 1, H)[:, None, None]
    bg[:] = np.array([14, 13, 16], np.float32) * (1 - yy) + (np.array(pal[0], np.float32) * 0.12 + 8) * yy
    tops = {}
    for key, txt in (("hook", reel["hook"]), ("rev", reel.get("reveal")), ("rev2", reel.get("reveal2"))):
        if txt: M.text_png(f"{tmp}/{key}.png", reel.get("label"), txt); tops[key] = G.overlay(f"{tmp}/{key}.png")
    M.brand_png(f"{tmp}/brand.png", acc); brand = G.overlay(f"{tmp}/brand.png")
    M.glass_frame(f"{tmp}/glass.png", pal, reel["name"]); glass = G.overlay(f"{tmp}/glass.png")
    M.end_text_png(f"{tmp}/endtxt.png", acc); endtxt = G.overlay(f"{tmp}/endtxt.png")
    cache = {}
    def comp(i):
        if i not in cache:
            t0, t1, band, top, dyn = segs[i]; fr = bg.copy(); fr[FBY:FBY + FH] = np.asarray(band, np.float32)
            if top in tops: G.put(fr, tops[top])
            G.put(fr, brand); cache[i] = np.clip(fr, 0, 255).astype(np.uint8)
            if len(cache) > 6: cache.pop(next(iter(cache)))
        return cache[i]
    starts = [s[0] for s in segs]
    def frame(t):
        if t >= T_END:
            fr = comp(len(segs) - 1).astype(np.float32); G.put(fr, glass, min(1, (t - T_END) / 0.6))
            G.put(fr, endtxt, min(1, max(0, (t - T_END - 0.45) / 0.5))); return np.clip(fr, 0, 255).astype(np.uint8)
        i = max(0, int(np.searchsorted(starts, t, side="right")) - 1); fr = comp(i); dyn = segs[i][4]
        if dyn and dyn[0] == "anim":                                  # animated band (zoom / race)
            fr = fr.copy(); fr[FBY:FBY + FH] = dyn[3](min(1.0, max(0.0, (t - dyn[1]) / (dyn[2] - dyn[1]))))
            if not dyn[4]: return fr
        if dyn and dyn[0] == "wave":                                  # live waveform driven by the sound's loudness
            fr = fr.copy(); env = dyn[3]; k = int((t - dyn[1]) * FPS); e = env[k] if k < len(env) else 0.0; cy = FBY + 430
            for b in range(28):
                hh = int(6 + 120 * e * (0.55 + 0.45 * math.sin(b * 0.9 + t * 14)))
                x = 540 - 28 * 27 // 2 + b * 27; cv2.rectangle(fr, (x, cy - hh), (x + 16, cy + hh), INK, -1)
        if dyn:
            fr = fr.copy(); p = (t - dyn[1]) / (dyn[2] - dyn[1]); y = FBY + FH - 30
            cv2.rectangle(fr, (90, y), (990, y + 12), (225, 218, 205), -1)
            cv2.rectangle(fr, (90, y), (90 + int(900 * (1 - p)), y + 12), RED if p > 0.7 else M.GOLD, -1)
        return fr
    if still is not None: cv2.imwrite(f"{tmp}/still.jpg", frame(still)[..., ::-1]); return f"{tmp}/still.jpg"
    out = f"1_ready/{reel['name']}.mp4"
    sfx = reel.get("_sfx", []); ins = ["-i", f"tools/music/{reel.get('music', 'playful')}.wav"]
    fc = f"[1:a]atrim=0:{TOTAL},aformat=channel_layouts=stereo,volume={0.8 if sfx else 1.0}[m0]"; mix = ["[m0]"]
    for j, (p, s0, du, at) in enumerate(sfx):                        # sound effects on top of quiet music
        ins += ["-i", p]; ms = int(at * 1000)
        fc += (f";[{j + 2}:a]atrim={s0:.3f}:{s0 + du:.3f},asetpts=PTS-STARTPTS,aformat=sample_rates=44100:channel_layouts=stereo,"
               f"afade=t=out:st={max(0, du - 0.25):.3f}:d=0.25,adelay={ms}|{ms},volume=1.2[s{j}]"); mix.append(f"[s{j}]")
    fc += (f";{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,loudnorm=I=-17:TP=-2:LRA=11,afade=t=in:d=0.3,"
           f"afade=t=out:st={TOTAL - 1.6}:d=1.6,aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo[a]")
    ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", *ins, "-filter_complex", fc,
                           "-map", "0:v", "-map", "[a]", "-t", f"{TOTAL:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for k in range(int(TOTAL * FPS)): ff.stdin.write(frame(k / FPS).tobytes())
    ff.stdin.close(); ff.wait(); return out

if __name__ == "__main__":
    args = sys.argv[1:]; still = None
    if "--still" in args: i = args.index("--still"); still = float(args[i + 1]); args = args[:i] + args[i + 2:]
    spec = json.load(open(args[0])); only = args[1:]; os.makedirs("1_ready", exist_ok=True)
    for reel in spec:
        if only and reel["name"] not in only: continue
        if not only and os.path.exists(f"1_ready/{reel['name']}.mp4"): continue
        tmp = f"/tmp/game_{reel['name']}"; os.makedirs(tmp, exist_ok=True)
        try: print("built", build(reel, tmp, still), flush=True)
        except Exception as e:
            import traceback; traceback.print_exc(); print("FAILED", reel["name"], e, flush=True)
