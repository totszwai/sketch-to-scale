---
name: sketch-to-ground-truth
description: Give a 3D model made from sketches (for example the GLB from sketch-to-3d) a real-world size in metres and report its measurements. Use when the user wants a generated character at true scale, has a reference object of known size drawn in the sketch (banana, door, coin), or knows the character's height (e.g. 165 cm), or asks for height, shoulder, hip or head measurements of a sketch-derived model.
---

# sketch-to-ground-truth

Depth models give only *relative* depth, so a model built from sketches has arbitrary size. This skill fixes the size from something real. There are exactly two valid sources:

1. **A reference object of known size drawn in the sketch**, next to the character at the same scale (banana ~19 cm, door ~203 cm, coin, ...).
2. **A measurement the user gives**, such as "she is 165 cm tall".

**Never** "calibrate" by placing a banana (or any reference model) next to an unscaled model afterwards. That calibrates nothing: the model's size is still arbitrary. If the user has neither a drawn reference nor a known measurement, ask for one. Do not guess a height silently.

## Run

Needs Python 3 with `trimesh numpy pillow` (`pip install -r requirements.txt`). No Blender required.

```bash
# (b) known height
python scripts/ground_truth.py model.glb --height-cm 165 --out out

# (a) reference drawn in the sketch: banana, box around it in pixels of the same view
python scripts/ground_truth.py model.glb --view front.png --ref banana --ref-box 580,1180,716,1209 --out out

# optional: a mask instead of a box, a custom size, a real-size model for a visual check
python scripts/ground_truth.py model.glb --view front.png --ref-cm 12 --ref-axis height --ref-mask can.png --ref-model can --out out
```

Outputs in `--out`: `scaled.glb` (metres, Y-up, feet on y=0, centred), `measurements.json`, `measurements.txt`, and `ref_check.glb` when `--ref-model` is set. The script prints one summary line; read the files for detail.

## How scale (a) works

1. Measure the reference in pixels: the box's long side, or the mask's principal axis (`--ref-axis height|width` if the size you know is not the long side, e.g. a standing door).
2. px per cm = reference px / reference cm.
3. Character height in cm = character px height (same view) / px per cm. The character is found automatically (alpha, or difference from the border colour, with the reference area ignored); pass `--char-box x0,y0,x1,y1` when the view is busy or is one panel of a turnaround sheet.
4. scale = height in metres / model height. The whole GLB is scaled uniformly.

If both `--height-cm` and a reference are given, the known height wins and the sketch result is reported as a cross-check.

Rules for a trustworthy reference: same view as the character, drawn at the same scale and the same distance from the camera (a banana held in front of the face is bigger than a banana on the floor); fully visible, not foreshortened; measured along the dimension whose real size is known. Pass the box or mask yourself; that is the reliable path. Automatic detection is not built in.

## Vertical axis

`--up auto` keeps Y when the model is at least as tall as 90 % of its longest extent (glTF is Y-up); otherwise it uses the longest axis. Force it with `--up x|y|z`; use `--flip-up` if the figure ends up upside down. `--width-axis x` (default) assumes the character faces +Z; use `z` if she faces sideways.

## Measurements are estimates

Widths are the vertex extent inside height bands (fractions of total height): shoulders 78-84 %, waist 58-64 %, hips 47-55 %, head 88-100 %. Head height is top of head down to the narrowest slice (the neck) between 80 and 90 %. Arms hanging at the sides are included in the widths. Call these estimates, around +-5 cm, not body measurements.

## Common reference objects

| Object | Size | Use as |
|---|---|---|
| Banana | 19 cm long | `--ref banana` |
| Door (standard) | 203 cm tall | `--ref door` |
| Canadian loonie | 2.65 cm across | `--ref coin` |
| Credit card | 8.56 cm long | `--ref credit-card` |
| US Letter sheet | 27.94 cm long | `--ref letter` |
| A4 sheet | 29.7 cm long | `--ref a4` |
| Soda can | 12.2 cm tall | `--ref soda-can` |

Anything else: `--ref-cm SIZE --ref-axis long|height|width`.

## Companion

Works on the GLB from [sketch-to-3d](https://github.com/totszwai/sketch-to-3d): run that first, then this.
