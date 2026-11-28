# Color-matched visualizer — "C minor – LUV SOMBOYELSE" (139 BPM)

A 60.4 s spectrum visualizer cut over 15 of the 16 reference GIFs. The bars take their colours
from the clip on screen and switch with every cut.

Outputs (repo root, next to the other `khanustay_*.mp4` edits; `ai-editor/done/` is gitignored):

| File | Shape |
|---|---|
| `khanustay_visualizer_native.mp4` | 4:3, 1440x1080 (the GIFs' own shape) |
| `khanustay_visualizer_wide.mp4` | 16:9, 1920x1080 |
| `khanustay_visualizer_vertical.mp4` | 9:16, 1080x1920 |

## How it's built

- **Track window:** 13.88 s → 74.31 s of the song: 35 bars at 139 BPM. It starts on the first downbeat
  after the drums drop and ends hard on a downbeat. Audio is mastered to −14 LUFS, true peak −1 dBTP.
- **Tempo:** 139 BPM, measured from the kick/snare onsets (`scripts/analyze.py`). The generic beat
  detector reported 92.5 BPM (a 2:3 misread), so it was not used.
- **Cuts:** one per bar. Every 8th bar has a fast double cut (1 beat each) and the next bar holds.
  Each cut is snapped to the nearest detected kick or snare (±80 ms). All cuts are hard cuts.
- **Colours:** `palettes.json` holds a k-means palette per GIF (`scripts/palette.py`). `render.py` turns it into
  4 bar colours per clip (low → high bins), lifting the colours that came out dull (rose clips, dandelion peach).
- **Bars:** 64 log-spaced bands, 35 Hz–14 kHz (48 on vertical), with fast attack and slow release, a glow pass,
  and star sparkles on strong kicks. A light zoom punch on kicks, grain and a vignette go over everything.
- **16:9:** each clip is zoomed (at most 12 % of its height cropped), then the remaining width is filled with
  mirrored copies. No black bars and no blur.
- **9:16:** a 4:3 window (1080x810) in a black frame that drifts ±3 % every few cuts. Mirrored bars sit
  under it, clear of the Reels/TikTok UI at the bottom.

## Clip treatment (frame-by-frame check)

None of the clips contain Marty Khan logos. Clips with words in the picture were cleaned:

| Clip | Fix |
|---|---|
| 02 surf | bottom 20 % cropped (Japanese credit) |
| 03 "Pleasures" beach | **left out**: the title sits mid-frame |
| 07 mosaic room | bottom 14 % cropped (caption) |
| 08 CRT | last frame (green glitch) dropped |
| 11 clouds | bottom 13 % cropped (watermark) |
| 14 PLAY | only frames 11–23 used (no "PLAY") |
| 15 scanline body | word-card frames (THINK / FOR / YOUR / SELF) dropped |
| 04 wave | black borders inside the GIF trimmed |

## Re-render

```bash
python3 -I scripts/analyze.py WORK      # needs WORK/track.wav; writes onsets.json + spec.npy
python3 -I scripts/render.py WORK clips wide|native|vertical   # JPEG frames -> WORK/frames_<fmt>
```

Then the ffmpeg-skill scripts handle the rest: `sequence.py` (frames → video), `cut.py` and `loudness.py` (audio),
`audio.py --replace` (mux), and `check.py` / `look.py` (verify).
