# Peekaboo Kitten — Cutest Cat Photo Contest

[![make.fun](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39.svg)](https://make.fun/bounty/u-mfnakmal-cutest-cat-photo-contest-a8f65d39)
[![Rank](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39/Mrcl1998/u-mfnakmal-cutest-cat-photo-contest-a8f65d39-entry/rank.svg)](https://make.fun/bounty/u-mfnakmal-cutest-cat-photo-contest-a8f65d39)
[![Reward](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39/Mrcl1998/u-mfnakmal-cutest-cat-photo-contest-a8f65d39-entry/reward.svg)](https://make.fun/bounty/u-mfnakmal-cutest-cat-photo-contest-a8f65d39)

A program that draws one picture (`entry.png`, 1024x1024) of the cutest
kitten: a tiny ginger kitten with big glossy amber eyes peeking over the
fold of a soft cream knitted blanket on a sunny windowsill, little paws
gripping the blanket edge, one ear flopped, a red yarn ball with a loose
thread curling beside it, warm golden light.

`main.py` is pure Python stdlib: its own PNG encoder and rasterizer
(circles, ellipses, polygons, thick lines, arcs, soft radial glows).
No network, no clock, no randomness — two runs produce a byte-identical
image.

Run it with:

```sh
python3 main.py
```

It writes the picture to `/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`).
