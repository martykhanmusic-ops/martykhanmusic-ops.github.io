"""Color-matched spectrum visualizer: composes GIF clips + palette-matched bars into JPEG frames.

usage: render.py WORKDIR CLIPDIR FORMAT(native|wide|vertical) [--only N,N] [--limit N]
"""
import json, os, sys, math
import numpy as np
from multiprocessing import Pool
from PIL import Image, ImageFilter, ImageDraw

W, CLIPS, FMT = sys.argv[1], sys.argv[2], sys.argv[3]
ONLY = None
if "--only" in sys.argv:
    ONLY = [int(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")]
FPS = 30
BPM = 139.0
BEAT = 60 / BPM
BAR = 4 * BEAT
START = 13.88            # first downbeat after the drop (kick + snare roll at 13.85-13.88)
NBARS = 35
DUR = NBARS * BAR        # ends on a downbeat
NFR = int(round(DUR * FPS))

SIZES = {"native": (1440, 1080), "wide": (1920, 1080), "vertical": (1080, 1920)}
OW, OH = SIZES[FMT]

# ---------- clips: source crop (fractions l,t,r,b) and usable frames ----------
CLIP = {
    0: dict(), 1: dict(), 4: dict(), 5: dict(), 6: dict(), 9: dict(), 10: dict(), 12: dict(), 13: dict(),
    2: dict(crop=(0, 0, 1, 0.80)),            # Japanese credit, bottom right
    7: dict(crop=(0, 0, 1, 0.86)),            # caption, bottom right
    11: dict(crop=(0, 0, 1, 0.87)),           # small watermark, bottom left
    8: dict(frames=list(range(0, 26))),       # last frame is a green glitch
    14: dict(frames=list(range(11, 24))),     # frames 0,6-10 carry the word PLAY
    15: dict(frames=[6, 7, 9, 0, 2, 4]),      # word-card frames removed
}
# bar colours per clip (low -> high), tuned from the k-means palettes in palettes.json
PAL = {
    0: ["#7e61c1", "#a89cda", "#d9c8ff", "#fff0ff"],
    1: ["#3a62c8", "#b07aa8", "#ff9a7a", "#ffd2a8"],
    2: ["#6a7fa5", "#92a5d2", "#d8d3e2", "#ff9cc8"],
    4: ["#0251a1", "#1086fd", "#aad8fe", "#ffffff"],
    5: ["#2d7531", "#5bbf4a", "#7f95d8", "#f2f4ff"],
    6: ["#8c87a9", "#7fb2e9", "#e3caed", "#fcecf9"],
    7: ["#644f81", "#9d9ccd", "#c04a9a", "#f0b0d8"],
    8: ["#4d2573", "#87499f", "#af83cd", "#f0c8ff"],
    9: ["#605973", "#85779f", "#b8c8ff", "#ffe0f4"],
    10: ["#4b5270", "#6a637a", "#9a7fd0", "#e8a070"],
    11: ["#615457", "#8e9c82", "#bbca99", "#eef5d0"],
    12: ["#552425", "#a3303a", "#d94a52", "#f0a0a0"],
    13: ["#38537b", "#5274a0", "#8fb0e0", "#c8dcff"],
    14: ["#2b19cf", "#732eeb", "#e749cf", "#ff8ce0"],
    15: ["#6f2f5d", "#aa3685", "#d25cb5", "#c8e070"],
}
def hx(h): return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)
PALA = {k: np.array([hx(c) for c in v]) for k, v in PAL.items()}

# ---------- edit: cuts on detected drum hits ----------
ons = json.load(open(W + "/onsets.json"))
hits = np.array(sorted([p[0] for p in ons["kick"] if p[1] > 0.4] + [p[0] for p in ons["snare"] if p[1] > 1.0]))
def snap(t, tol=0.08):
    j = np.argmin(np.abs(hits - t))
    return float(hits[j]) if abs(hits[j] - t) <= tol else t

cuts = []
for b in range(NBARS):
    t0 = START + b * BAR
    if b and b % 8 == 7:            # every 8th bar: fast double-cut (1 beat each), next bar holds
        cuts += [t0, t0 + BEAT, t0 + 2 * BEAT]
    else:
        cuts.append(t0)
cuts = [START] + [snap(c) for c in cuts[1:]]
cuts = [c - START for c in cuts] + [DUR]

ORDER = [4, 0, 12, 5, 14, 1, 13, 6, 8, 2, 15, 11, 7, 10, 9]
rng = np.random.default_rng(139)
seq = []
while len(seq) < len(cuts) - 1:
    blk = list(ORDER) if not seq else list(rng.permutation(ORDER))
    while seq and blk[0] == seq[-1]:
        blk = list(rng.permutation(ORDER))
    seq += blk
seq = seq[: len(cuts) - 1]
seq[-1] = 14 if seq[-2] != 14 else seq[-1]
shots = [dict(clip=int(c), t0=cuts[i], t1=cuts[i + 1]) for i, c in enumerate(seq)]

# ---------- spectrum ----------
spec = np.load(W + "/spec.npy")           # (frames, bins), hop 10 ms, n 2048 @ 44.1k
freqs = np.fft.rfftfreq(2048, 1 / 44100)
NB = 64 if FMT != "vertical" else 48
edges = np.geomspace(35, 14000, NB + 1)
idx = [np.where((freqs >= edges[i]) & (freqs < max(edges[i + 1], edges[i] + 25)))[0] for i in range(NB)]
bands = np.stack([spec[:, ix].mean(1) for ix in idx], 1)
bands = np.log1p(bands * 4)
tilt = np.linspace(0.85, 1.6, NB)        # lift the highs so the right side moves too
bands = bands * tilt
ref = np.percentile(bands[int(START * 100): int((START + DUR) * 100)], 98, axis=0)
bands = np.clip(bands / ref * 0.72, 0, 1) ** 1.3
# per-frame value with fast attack / slow release
vals = np.zeros((NFR, NB))
cur = np.zeros(NB)
for f in range(NFR):
    k = int((START + f / FPS) * 100)
    v = bands[k: k + 3].max(0)
    cur = np.where(v > cur, v, cur * 0.86 + v * 0.14)
    vals[f] = cur
kick_t = np.array([p[0] - START for p in ons["kick"] if p[1] > 0.9])

# ---------- GIF frame cache ----------
_cache = {}
def gif_frames(c):
    if c in _cache: return _cache[c]
    im = Image.open(f"{CLIPS}/{c:02d}.gif")
    fr, du = [], []
    for i in range(im.n_frames):
        im.seek(i)
        fr.append(im.convert("RGB")); du.append(max(20, im.info.get("duration", 100)) / 1000)
    keep = CLIP[c].get("frames", list(range(len(fr))))
    fr = [fr[i] for i in keep]; du = [du[i] for i in keep]
    cr = CLIP[c].get("crop")
    if cr:
        w, h = fr[0].size
        fr = [f.crop((int(cr[0] * w), int(cr[1] * h), int(cr[2] * w), int(cr[3] * h))) for f in fr]
    # trim black borders baked into the GIF (mean over frames, rows/cols darker than 18)
    acc = np.mean([np.asarray(f, np.float32).mean(2) for f in fr[:: max(1, len(fr) // 6)]], 0)
    cols = np.where(acc.mean(0) > 18)[0]; rows = np.where(acc.mean(1) > 18)[0]
    if c not in (8, 9, 15) and len(cols) and len(rows):
        box = (int(cols[0]) + 2, int(rows[0]) + 2, int(cols[-1]) - 1, int(rows[-1]) - 1)
        if box != (2, 2, fr[0].width - 2, fr[0].height - 2):
            fr = [f.crop(box) for f in fr]
    _cache[c] = (fr, np.cumsum(du), sum(du))
    return _cache[c]

# each appearance of a clip continues from where it last stopped
offs = {}
for s in shots:
    s["off"] = offs.get(s["clip"], 0.0)
    offs[s["clip"]] = s["off"] + (s["t1"] - s["t0"]) + 0.37

def clip_frame(c, t):
    fr, cum, tot = gif_frames(c)
    return fr[int(np.searchsorted(cum, t % tot, side="right")) % len(fr)]

def cover(img, w, h, max_crop=None):
    sw, sh = img.size
    s = max(w / sw, h / sh)
    r = img.resize((max(w, round(sw * s)), max(h, round(sh * s))), Image.LANCZOS)
    x, y = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((x, y, x + w, y + h))

def widescreen(img):
    """16:9: zoom (crop <= 12% of height), then mirror copies fill remaining width."""
    sw, sh = img.size
    tw, th = 1920, 1080
    if sw / sh >= tw / th:
        return cover(img, tw, th)
    keep_h = max(sh * 0.88, sw * th / tw)  # crop at most 12 % of the height
    y = (sh - keep_h) / 2
    img = img.crop((0, int(y), sw, int(y + keep_h)))
    s = th / img.height
    core = img.resize((round(img.width * s), th), Image.LANCZOS)
    if core.width >= tw:
        return cover(core, tw, th)
    out = Image.new("RGB", (tw, th))
    x0 = (tw - core.width) // 2
    out.paste(core, (x0, 0))
    mir = core.transpose(Image.FLIP_LEFT_RIGHT)
    x = x0
    while x > 0:
        x -= core.width; out.paste(mir, (x, 0)); mir = mir.transpose(Image.FLIP_LEFT_RIGHT)
    mir = core.transpose(Image.FLIP_LEFT_RIGHT); x = x0 + core.width
    while x < tw:
        out.paste(mir, (x, 0)); x += core.width; mir = mir.transpose(Image.FLIP_LEFT_RIGHT)
    return out

# ---------- grain + vignette ----------
yy, xx = np.mgrid[0:OH, 0:OW]
rr = np.sqrt(((xx - OW / 2) / (OW / 2)) ** 2 + ((yy - OH / 2) / (OH / 2)) ** 2) / math.sqrt(2)
VIG = (np.cos(np.clip(rr * math.pi / 5 * 2.2, 0, math.pi / 2)) ** 2 * 0.35 + 0.65)[..., None].astype(np.float32)

def palette_at(p, x):          # x in 0..1 -> rgb (n,3)
    x = np.clip(x, 0, 1) * (len(p) - 1)
    i = np.minimum(x.astype(int), len(p) - 2)
    f = (x - i)[..., None]
    return p[i] * (1 - f) + p[i + 1] * f

def star(d, x, y, r, col, a):
    c = tuple(int(v) for v in col) + (int(255 * a),)
    w = max(1, r // 7)
    d.polygon([(x, y - r), (x + w, y), (x, y + r), (x - w, y)], fill=c)
    d.polygon([(x - r, y), (x, y - w), (x + r, y), (x, y + w)], fill=c)
    d.ellipse([x - w * 1.6, y - w * 1.6, x + w * 1.6, y + w * 1.6], fill=(255, 255, 255, int(255 * a)))

def bars_layer(f, pal, w, h, mirrored):
    """RGBA bars, height h, width w. mirrored: bars grow up and down from the middle line."""
    v = vals[f]
    n = len(v)
    lay = np.zeros((h, w, 4), np.float32)
    gap = w / n
    bw = max(2, int(gap * 0.62))
    cols = palette_at(pal[:3], np.linspace(0, 1, n))
    tipc = pal[3]
    mid = h // 2 if mirrored else h
    maxh = (h // 2 - 6) if mirrored else int(h * 0.95)
    for i in range(n):
        bh = max(3, int(v[i] ** 1.25 * maxh))
        x0 = int(i * gap + (gap - bw) / 2)
        ys = np.arange(bh)
        g = (ys / max(bh, 1))[:, None]
        col = cols[i] * (1 - g ** 2) + tipc * g ** 2   # bright tip
        alpha = 0.92
        if mirrored:
            lay[mid - bh: mid, x0: x0 + bw, :3] = col[::-1, None, :]
            lay[mid - bh: mid, x0: x0 + bw, 3] = alpha
            lay[mid: mid + int(bh * 0.6), x0: x0 + bw, :3] = col[: int(bh * 0.6), None, :] * 0.8
            lay[mid: mid + int(bh * 0.6), x0: x0 + bw, 3] = (alpha * 0.55 * (1 - ys[: int(bh * 0.6)] / max(1, bh * 0.6)))[:, None]
        else:
            lay[h - bh: h, x0: x0 + bw, :3] = col[::-1, None, :]
            lay[h - bh: h, x0: x0 + bw, 3] = alpha
    return lay, gap, bw, mid, maxh

def composite(base, lay, x, y, glow=True):
    """additive glow + alpha-over of an RGBA float layer onto float base at (x,y)."""
    h, w = lay.shape[:2]
    reg = base[y: y + h, x: x + w]
    if glow:
        pre = (lay[..., :3] * lay[..., 3:4]).clip(0, 255).astype(np.uint8)
        small = Image.fromarray(pre).resize((w // 4, h // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6))
        gl = np.asarray(small.resize((w, h), Image.BILINEAR), np.float32)
        reg += gl * 0.9
    a = lay[..., 3:4]
    reg[:] = reg * (1 - a) + lay[..., :3] * a

def shot_at(t):
    for s in shots:
        if s["t0"] <= t < s["t1"]:
            return s
    return shots[-1]

def render(f):
    t = f / FPS
    s = shot_at(t)
    c = s["clip"]; pal = PALA[c]
    src = clip_frame(c, s["off"] + (t - s["t0"]))
    since_kick = t - kick_t[kick_t <= t + 1e-6].max() if (kick_t <= t).any() else 9
    pulse = math.exp(-since_kick * 9)
    sid = shots.index(s)
    if FMT == "vertical":
        base = np.zeros((OH, OW, 3), np.float32)
        # 4:3 window in a black frame, drifting +-3 % every few cuts (handheld collage)
        dr = np.random.default_rng(sid // 3)
        sc = 1 + dr.uniform(-0.03, 0.03); dx = int(dr.uniform(-20, 20)); dy = int(dr.uniform(-20, 20))
        ww, wh = int(1080 * sc * (1 + 0.012 * pulse)), int(810 * sc * (1 + 0.012 * pulse))
        win = np.asarray(cover(src, ww, wh), np.float32)
        x0, y0 = (OW - ww) // 2 + dx, 300 + (810 - wh) // 2 + dy
        xs0, ys0 = max(0, -x0), max(0, -y0)
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(OW, x0 + ww), min(OH, y0 + wh)
        base[ya:yb, xa:xb] = win[ys0: ys0 + (yb - ya), xs0: xs0 + (xb - xa)]
        lay, gap, bw, mid, maxh = bars_layer(f, pal, 1000, 560, True)
        bx, by = 40, 1135
        composite(base, lay, bx, by)
        # tint the frame edges with the clip's colour (light, behind nothing)
    else:
        img = cover(src, OW, OH) if FMT == "native" else widescreen(src)
        if pulse > 0.05:   # small zoom-punch on kicks
            z = 1 + 0.018 * pulse
            w2, h2 = int(OW / z), int(OH / z)
            img = img.crop(((OW - w2) // 2, (OH - h2) // 2, (OW - w2) // 2 + w2, (OH - h2) // 2 + h2)).resize((OW, OH), Image.BILINEAR)
        base = np.asarray(img, np.float32).copy()
        # darken the bottom so bars read
        grad = np.clip((np.arange(OH) - OH * 0.55) / (OH * 0.45), 0, 1) ** 1.5
        base *= (1 - 0.55 * grad)[:, None, None]
        bh = int(OH * 0.36)
        margin = int(OW * 0.06)
        lay, gap, bw, mid, maxh = bars_layer(f, pal, OW - 2 * margin, bh, False)
        bx, by = margin, OH - bh - int(OH * 0.05)
        composite(base, lay, bx, by)
    # sparkles above the loudest bars, born on kicks
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    v = vals[f]
    for k in kick_t[(kick_t <= t) & (kick_t > t - 0.7)]:
        age = t - k
        r = np.random.default_rng(int(k * 1000))
        for _ in range(7):
            i = int(r.integers(0, len(v)))
            x = bx + i * gap + gap / 2 + r.uniform(-12, 12)
            top = (by + mid - v[i] ** 1.25 * maxh) if FMT == "vertical" else (by + lay.shape[0] - v[i] ** 1.25 * maxh)
            y = top - 20 - age * r.uniform(60, 180)
            a = max(0, 1 - age / 0.7)
            star(d, x, y, int(r.uniform(8, 22) * (1 - age * 0.5)), pal[int(r.integers(2, 4))], a)
    im = Image.alpha_composite(im, ov).convert("RGB")
    out = np.asarray(im, np.float32) * VIG
    out += np.random.default_rng(f).uniform(-8, 8, (OH, OW, 1)).astype(np.float32)  # grain
    Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(f"{OUTDIR}/f_{f:05d}.jpg", quality=93)
    return f

OUTDIR = f"{W}/frames_{FMT}"
if __name__ == "__main__":
    os.makedirs(OUTDIR, exist_ok=True)
    json.dump(dict(start=START, dur=DUR, frames=NFR, shots=shots), open(f"{W}/edit.json", "w"), indent=1)
    todo = ONLY if ONLY is not None else list(range(NFR))
    with Pool(4) as p:
        for i, _ in enumerate(p.imap(render, todo, chunksize=8)):
            if i % 300 == 0: print(FMT, i, "/", len(todo), flush=True)
    print("done", FMT, NFR, "frames", round(DUR, 3), "s", len(shots), "shots")
