# sketch-to-scale

*Banana for scale.* 🍌

A companion to [sketch-to-3d](https://github.com/totszwai/sketch-to-3d). A drawing has no scale of its own, and a depth model only knows what is nearer or farther, not how big. This skill gets the scale from somewhere real, so a character made from sketches comes out at her real size.

## The banana idea

"Banana for scale" is the internet joke of putting a banana next to something in a photo to show its size. Same trick, for real: draw a banana (about 19 cm) beside your character, at the same scale, in the sketch. Measure the banana in pixels, measure the character in pixels, and you know how tall she is. Or skip the banana and just tell us her height: 165 cm.

**Important:** dropping a banana model next to an unscaled model afterwards calibrates nothing. The size has to come from a reference that is *in the input sketch*, or from a measurement you already know.

## Use

```bash
pip install -r requirements.txt

python scripts/sketch_to_scale.py model.glb --height-cm 165 --out out
python scripts/sketch_to_scale.py model.glb --view front.png --ref banana --ref-box x0,y0,x1,y1 --out out
```

You get `scaled.glb` (metres, Y-up, feet on the floor), `measurements.json` and `.txt` (height, shoulder, waist, hip and head size), and with `--ref-model banana` a `ref_check.glb` with a real-size banana next to her for a quick look.

The measurements are estimates taken from height bands, good to about 5 cm. They are not a body scan.

| Object | Size |
|---|---|
| Banana | 19 cm |
| Door | 203 cm |
| Loonie | 2.65 cm |
| Credit card | 8.56 cm |
| US Letter | 27.94 cm |
| A4 | 29.7 cm |
| Soda can | 12.2 cm |

Details for agents are in [SKILL.md](SKILL.md).

## Contributing

If another agent finds a better way to improve the scripts or the skill, feel free to open a PR to enhance it.

## License

MIT
