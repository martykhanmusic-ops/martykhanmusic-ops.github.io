import sys, json, colorsys, glob, os
import numpy as np
from PIL import Image, ImageSequence

def kmeans(px, k=6, iters=20, seed=1):
    rng = np.random.default_rng(seed)
    c = px[rng.choice(len(px), k, replace=False)].astype(float)
    for _ in range(iters):
        d = ((px[:, None, :] - c[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = px[lab == j]
            if len(m): c[j] = m.mean(0)
    counts = np.bincount(lab, minlength=k)
    return c, counts

out = {}
for path in sorted(glob.glob(sys.argv[1] + "/*.gif")):
    im = Image.open(path)
    frames = []
    n = getattr(im, "n_frames", 1)
    step = max(1, n // 8)
    for idx in range(0, n, step):
        im.seek(idx)
        f = im.convert("RGB").resize((64, 48))
        frames.append(np.asarray(f).reshape(-1, 3))
    px = np.concatenate(frames).astype(float)
    c, counts = kmeans(px)
    cols = []
    for (r, g, b), cnt in zip(c, counts):
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        cols.append(dict(rgb=[int(r), int(g), int(b)], share=float(cnt / counts.sum()), h=h, l=l, s=s))
    # background = most common darkish-mid; accents = most saturated/bright
    bg = sorted(cols, key=lambda x: -x["share"])[0]
    acc = sorted(cols, key=lambda x: -(x["s"] * 0.7 + x["l"] * 0.3) * (0.4 + x["share"]))
    hexs = lambda x: "#%02x%02x%02x" % tuple(x["rgb"])
    out[os.path.basename(path)] = dict(
        dominant=hexs(bg),
        palette=[hexs(x) for x in sorted(cols, key=lambda x: x["l"])],
        accents=[hexs(x) for x in acc[:4]],
    )
    print(os.path.basename(path), out[os.path.basename(path)])
json.dump(out, open(sys.argv[2], "w"), indent=1)
