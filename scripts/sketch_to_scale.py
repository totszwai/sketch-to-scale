#!/usr/bin/env python3
"""Give a sketch-derived GLB a real-world size and report body measurements.

Scale comes from ONE of:
  --height-cm 165                      a known character height, or
  --view IMG + a reference object      something of known size drawn in the sketch
                                       (--ref-box / --ref-mask, size via --ref or --ref-cm).

Outputs (in --out): scaled.glb (metres, Y-up, feet on y=0, centred), measurements.json,
measurements.txt and, with --ref-model, ref_check.glb. Prints one summary line.
"""
import argparse, json, sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

# name -> (size in cm, which dimension of the object that size is, how to build the check model)
REFS = {
    "banana":      (19.0,  "long",   "banana"),
    "door":        (203.0, "height", "door"),
    "coin":        (2.65,  "long",   "coin"),      # Canadian loonie diameter
    "credit-card": (8.56,  "long",   "card"),
    "a4":          (29.7,  "long",   "card"),
    "letter":      (27.94, "long",   "card"),
    "soda-can":    (12.2,  "height", "can"),
}

# Band fractions of total height, (low, high). Anatomical rules of thumb, not measurements.
BANDS = {"shoulder": (0.78, 0.84), "waist": (0.58, 0.64), "hip": (0.47, 0.55), "head": (0.88, 1.0)}
NECK_SEARCH = (0.80, 0.90)


def die(msg):
    sys.exit("error: " + msg)


# ---------- scale from a sketch reference ----------
def px_extent(mask, axis):
    """Length in px of a boolean mask: 'long' = principal axis, else bbox 'height'/'width'."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        die("reference mask is empty")
    if axis == "height":
        return ys.max() - ys.min() + 1
    if axis == "width":
        return xs.max() - xs.min() + 1
    p = np.stack([xs, ys], 1).astype(float)
    p -= p.mean(0)
    v = np.linalg.svd(p, full_matrices=False)[2][0]
    t = p @ v
    return t.max() - t.min() + 1


def foreground(img, ignore):
    """Character mask: alpha if the image has any, else 'differs from the border colour'."""
    a = np.asarray(img.convert("RGBA")).astype(int)
    if a[..., 3].min() < 250:
        fg = a[..., 3] > 10
    else:
        rgb = a[..., :3]
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        fg = np.abs(rgb - np.median(border, 0)).max(-1) > 40
    if ignore is not None:
        x0, y0, x1, y1 = ignore
        fg[y0:y1 + 1, x0:x1 + 1] = False
    return fg


def sketch_height_ratio(args, ref_cm, ref_dim):
    img = Image.open(args.view)
    if args.ref_mask:
        rm = np.asarray(Image.open(args.ref_mask).convert("L")) > 0
        ys, xs = np.nonzero(rm)
        ignore = (xs.min(), ys.min(), xs.max(), ys.max())
        ref_px = px_extent(rm, args.ref_axis or ref_dim)
    elif args.ref_box:
        x0, y0, x1, y1 = args.ref_box
        ignore = (x0, y0, x1, y1)
        w, h = x1 - x0 + 1, y1 - y0 + 1
        ref_px = {"height": h, "width": w}.get(args.ref_axis or ref_dim, max(w, h))
    else:
        die("with --view you must give --ref-box x0,y0,x1,y1 or --ref-mask mask.png")
    if args.char_box:
        x0, y0, x1, y1 = args.char_box
        char_px = y1 - y0 + 1
    else:
        fg = foreground(img, ignore)
        rows = np.nonzero(fg.sum(1) >= 3)[0]  # ignore stray specks
        if len(rows) == 0:
            die("could not find the character; pass --char-box x0,y0,x1,y1")
        char_px = rows.max() - rows.min() + 1
    return char_px * ref_cm / ref_px, ref_px, char_px  # character height in cm


# ---------- mesh ----------
UP_TO_Y = {  # proper rotations taking the given up axis to +Y
    "y": np.eye(3),
    "z": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),
    "x": np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float),
}


def verts(scene):
    return np.vstack([g.vertices for g in scene.dump()])


def detect_up(v):
    ext = v.max(0) - v.min(0)
    if ext[1] >= 0.9 * ext.max():  # glTF is Y-up; prefer it unless clearly wrong
        return "y"
    return "xyz"[int(np.argmax(ext))]


def band_width(v, lo, hi, h, axis):
    m = v[(v[:, 1] >= lo * h) & (v[:, 1] <= hi * h)]
    return float(m[:, axis].max() - m[:, axis].min()) if len(m) else float("nan")


def measure(v, wax):
    h = float(v[:, 1].max())
    out = {"height_m": h}
    for k, (lo, hi) in BANDS.items():
        out[k + "_width_m"] = band_width(v, lo, hi, h, wax)
    # neck = narrowest 1%-slice in the neck search range; head height = top of head to there
    ys = np.arange(NECK_SEARCH[0], NECK_SEARCH[1], 0.01)
    w = [band_width(v, y, y + 0.01, h, wax) for y in ys]
    neck = ys[int(np.nanargmin(w))]
    out["head_height_m"] = h * (1 - neck)
    out["heads_tall"] = h / out["head_height_m"]
    out["arm_span_m"] = float(v[:, wax].max() - v[:, wax].min())
    out["chest_depth_m"] = band_width(v, 0.68, 0.74, h, 2 if wax == 0 else 0)
    return out


# ---------- reference models for the visual check ----------
def ref_model(kind, size_m):
    col = {"banana": [240, 210, 60, 255], "door": [150, 100, 60, 255]}.get(kind, [200, 200, 200, 255])
    if kind == "banana":  # a curved chain of capsules
        r = size_m * 0.085
        n = 8
        parts = []
        for i in range(n):
            a = (i / (n - 1) - 0.5) * 0.9
            seg = trimesh.creation.capsule(height=(size_m - 2 * r) / n * 1.1, radius=r)
            seg.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
            seg.apply_translation([(size_m - 2 * r) * (i / (n - 1) - 0.5), -0.3 * size_m * (1 - np.cos(a * 2)) * 0.25, 0])
            parts.append(seg)
        m = trimesh.util.concatenate(parts)
    elif kind == "door":
        m = trimesh.creation.box([size_m * 0.44, size_m, 0.04])
    elif kind == "coin":
        m = trimesh.creation.cylinder(radius=size_m / 2, height=size_m * 0.08)
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    elif kind == "card":
        m = trimesh.creation.box([size_m, size_m * 0.63, 0.002])
    else:  # can
        m = trimesh.creation.cylinder(radius=size_m * 0.27, height=size_m)
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.visual.face_colors = col
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb")
    ap.add_argument("--out", default="out")
    ap.add_argument("--height-cm", type=float, help="known character height (mode b)")
    ap.add_argument("--view", help="sketch view (same view the reference was drawn in) (mode a)")
    ap.add_argument("--ref", choices=REFS, help="named reference object (sets size and dimension)")
    ap.add_argument("--ref-cm", type=float, help="reference size in cm (overrides the table)")
    ap.add_argument("--ref-axis", choices=["long", "height", "width"], help="which dimension --ref-cm is")
    ap.add_argument("--ref-box", type=lambda s: [int(float(x)) for x in s.split(",")], help="x0,y0,x1,y1 in px")
    ap.add_argument("--ref-mask", help="mask PNG, non-zero = reference object")
    ap.add_argument("--char-box", type=lambda s: [int(float(x)) for x in s.split(",")],
                    help="x0,y0,x1,y1 of the character in --view (default: auto)")
    ap.add_argument("--up", choices=["auto", "x", "y", "z"], default="auto", help="model's vertical axis")
    ap.add_argument("--flip-up", action="store_true", help="model is upside down after --up")
    ap.add_argument("--width-axis", choices=["x", "z"], default="x", help="left-right axis after Y-up (x if facing +Z)")
    ap.add_argument("--ref-model", choices=sorted({r[2] for r in REFS.values()}),
                    help="also write ref_check.glb with a real-size model next to the figure")
    ap.add_argument("--ref-model-cm", type=float, help="size of that model (default: from --ref)")
    a = ap.parse_args()

    scene = trimesh.load(a.glb, force="scene")
    v = verts(scene)
    up = detect_up(v) if a.up == "auto" else a.up
    R = UP_TO_Y[up]
    if a.flip_up:
        R = np.diag([-1, -1, 1.0]) @ R
    v = v @ R.T
    model_h = float(v[:, 1].max() - v[:, 1].min())

    ref_cm = a.ref_cm or (REFS[a.ref][0] if a.ref else None)
    ref_dim = a.ref_axis or (REFS[a.ref][1] if a.ref else "long")
    info = {}
    if a.view:
        if ref_cm is None:
            die("give --ref NAME or --ref-cm SIZE for the reference")
        h_cm, ref_px, char_px = sketch_height_ratio(a, ref_cm, ref_dim)
        info = {"reference_px": float(ref_px), "character_px": int(char_px), "sketch_height_cm": float(h_cm)}
    if a.height_cm:
        h_cm, mode = a.height_cm, "known-height"
        if info:
            info["cross_check_note"] = "sketch reference gave %.1f cm" % info["sketch_height_cm"]
    elif info:
        h_cm, mode = info["sketch_height_cm"], "sketch-reference"
    else:
        die("give --height-cm, or --view with a reference")

    s = (h_cm / 100.0) / model_h
    T = np.eye(4)
    T[:3, :3] = R * s
    scene.apply_transform(T)
    v = verts(scene)
    c = (v.max(0) + v.min(0)) / 2
    shift = np.array([-c[0], -v[:, 1].min(), -c[2]])
    scene.apply_translation(shift)
    v = v + shift

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scene.export(out / "scaled.glb")
    wax = 0 if a.width_axis == "x" else 2
    m = measure(v, wax)
    rep = {"mode": mode, "up_axis_detected": up, "scale_factor": s, "model_units_height_before": model_h,
           "estimates_note": "Widths are vertex extents inside height bands (anatomical rules of thumb); "
                             "treat as estimates, +-5 cm.", **info,
           "measurements_cm": {k.replace("_m", "_cm"): round(x * 100, 1) if k.endswith("_m") else round(x, 2)
                               for k, x in m.items()}}
    (out / "measurements.json").write_text(json.dumps(rep, indent=2))
    txt = ["Scale mode: %s (x%.4f, up axis %s)" % (mode, s, up)]
    txt += ["  %-18s %s" % (k, x) for k, x in rep["measurements_cm"].items()]
    txt.append("Estimates from height bands; not a body scan.")
    (out / "measurements.txt").write_text("\n".join(txt) + "\n")

    if a.ref_model:
        size = (a.ref_model_cm or ref_cm or REFS.get(a.ref_model, (20,))[0]) / 100
        rm = ref_model(a.ref_model, size)
        rm.apply_translation([v[:, 0].max() + size * 0.6 + 0.15, -rm.bounds[0][1], 0])
        chk = trimesh.Scene()
        chk.add_geometry(scene.dump(), )
        chk.add_geometry(rm)
        chk.export(out / "ref_check.glb")

    print("scaled to %.1f cm (%s, x%.4f) | shoulders %.0f hips %.0f head %.0f cm | -> %s" % (
        h_cm, mode, s, rep["measurements_cm"]["shoulder_width_cm"], rep["measurements_cm"]["hip_width_cm"],
        rep["measurements_cm"]["head_height_cm"], out))


if __name__ == "__main__":
    main()
