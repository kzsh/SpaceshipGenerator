# Reference Ships

Seeds worth reproducing. A seed replays only against the exact generator
revision that rolled it: `ee_ship_generator.py` draws its shape entirely from
the seeded RNG, so any change to draw order or ranges rerolls every ship. The
`.blend` in each `output/<seed>/` directory is the ground truth for revisions
that no longer reproduce.

Reproduce:

```sh
uv run python test_generate.py --seed <seed>
```

## Current-revision favorites

| Seed | Notes |
|---|---|
| `255c4074` | Recipe below |

### 255c4074

Midship section 0.94 wide × 0.75 high (wide-and-low profile); base segment
length 0.76.

- Bow, 4 segments: standard ×1.07 (taper 0.71), long ×2.49 (taper 0.79),
  standard ×0.97 (taper 0.72), long ×1.74 (taper 0.77). Two long runs out of
  four segments.
- Stern, 2 segments: ribbed (3 ribs, scale 0.86) flare 0.99, then standard
  flare 0.88.
- Spine loft: none (roll 0.33, needs > 0.35).
- Side loft: one, 3 segments, tapers 0.75 / 0.76 / 0.66, length 0.12.
- Fin: no valid aft side face, none placed.
- Detail: 2 exhaust grids, 4 surface grids; bevel width 5.9%.

## Pre-revision favorites

Rolled before the window-texture removal, paired lofts, and segment-length
outliers were added. Their seeds now generate different ships; use the
on-disk `.blend` to inspect them.

`2e72cceb` `372a3076` `438b8e48` `83738ac5` `b1aa45b8` `ee_test1`
