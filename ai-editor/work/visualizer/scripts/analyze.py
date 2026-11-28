"""Kick/snare onset detection + energy profile for picking the 60 s window."""
import json, sys, wave
import numpy as np

W = sys.argv[1]
wf = wave.open(W + "/track.wav")
sr = wf.getframerate()
x = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).reshape(-1, 2).mean(1) / 32768.0

hop = 441  # 10 ms
n = 2048
win = np.hanning(n)
frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (n // 2, n // 2)), n)[::hop]
S = np.abs(np.fft.rfft(frames * win, axis=1))
freqs = np.fft.rfftfreq(n, 1 / sr)
t = np.arange(len(S)) * hop / sr
np.save(W + "/spec.npy", S.astype(np.float32))

def band(lo, hi):
    return S[:, (freqs >= lo) & (freqs < hi)].sum(1)

def onsets(env, thresh_k, min_gap):
    e = np.log1p(env * 10)
    flux = np.maximum(0, np.diff(e, prepend=e[0]))
    # adaptive threshold
    k = 50
    med = np.convolve(flux, np.ones(k) / k, mode="same")
    peaks = []
    last = -1e9
    for i in range(1, len(flux) - 1):
        if flux[i] > flux[i - 1] and flux[i] >= flux[i + 1] and flux[i] > med[i] * thresh_k + 0.02:
            if t[i] - last >= min_gap:
                peaks.append((t[i], float(flux[i])))
                last = t[i]
    return peaks

kick = onsets(band(30, 120), 2.2, 0.18)
snare = onsets(band(1500, 6000), 2.2, 0.18)

# tempo check from kick+snare inter-onset intervals
allon = np.array(sorted([p[0] for p in kick + snare]))
ioi = np.diff(allon)
hist = {}
for bpm in np.arange(120, 160, 0.25):
    beat = 60 / bpm
    ph = (allon / (beat / 2)) % 1
    hist[bpm] = float(np.abs(np.exp(2j * np.pi * ph).mean()))
best = max(hist, key=hist.get)

energy = np.sqrt((S ** 2).sum(1))
sec = int(t[-1])
per_sec = [float(energy[(t >= s) & (t < s + 1)].mean()) for s in range(sec)]
json.dump(dict(kick=kick, snare=snare, bpm=best, bpm_score=hist[best], per_sec=per_sec,
               hop=hop / sr), open(W + "/onsets.json", "w"))
print("bpm", best, round(hist[best], 3), "kicks", len(kick), "snares", len(snare))
print("energy/sec:", " ".join(f"{v:.0f}" for v in per_sec))
