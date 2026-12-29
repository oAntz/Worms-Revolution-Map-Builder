"""Prop library for the Worms Revolution Map Builder. A 'prop' is a saved creation: its 4 layer masks
(L0 playable .. L3 deepest background), cropped to its bounding box, stored in /library as .npz.
Props are placed, scaled and stacked on the builder canvas, then baked into a single .wul."""
import os, sys, json
import numpy as np
import wul_codec as C

H, W = C.NROW, C.NCOL
# when frozen (PyInstaller exe) write the library next to the .exe, not into the temp bundle
if getattr(sys, 'frozen', False):
    APPDIR = os.path.dirname(sys.executable)
else:
    APPDIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(APPDIR, 'library')


def masks_from_wul(path):
    """Decode a .wul back into 4 full-frame boolean layer masks (L0..L3)."""
    b = open(path, 'rb').read()
    layers = C.decode_all_layers(b)
    out = []
    for bands in layers[:4]:
        m = np.zeros((H, W), bool)
        for col, runs in enumerate(bands):
            for (t, bo) in runs:
                m[t:bo + 1, col] = True
        out.append(m)
    while len(out) < 4:
        out.append(np.zeros((H, W), bool))
    return out


def _safe(name):
    return "".join(c for c in name if c.isalnum() or c in " _-").strip().replace(" ", "_") or "prop"


def _unique(safe):
    """Never overwrite an existing prop — append _2, _3, ... so you get duplicates."""
    os.makedirs(LIB_DIR, exist_ok=True)
    if not os.path.exists(os.path.join(LIB_DIR, safe + '.npz')):
        return safe
    i = 2
    while os.path.exists(os.path.join(LIB_DIR, "%s_%d.npz" % (safe, i))):
        i += 1
    return "%s_%d" % (safe, i)


def save_prop(name, layer_masks, meta=None):
    """Save 4 boolean masks as a library prop (cropped to union bbox). meta = the recipe
    {style, src, invert, scale}. Returns the final (unique) prop name."""
    masks = [np.asarray(m, bool) for m in layer_masks]
    union = masks[0] | masks[1] | masks[2] | masks[3]
    if not union.any():
        raise ValueError("empty creation — nothing to save")
    ys, xs = np.where(union)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop = [m[y0:y1, x0:x1] for m in masks]
    safe = _unique(_safe(name))
    np.savez_compressed(os.path.join(LIB_DIR, safe + '.npz'),
                        l0=crop[0], l1=crop[1], l2=crop[2], l3=crop[3])
    if meta is not None:
        with open(os.path.join(LIB_DIR, safe + '.json'), 'w') as f:
            json.dump(meta, f)
    return safe


def save_prop_from_wul(wul_path, name, meta=None):
    return save_prop(name, masks_from_wul(wul_path), meta=meta)


def load_props():
    """Return list of {name, layers:[l0..l3] bbox bool, h, w, meta(dict|None)}."""
    props = []
    if not os.path.isdir(LIB_DIR):
        return props
    for fn in sorted(os.listdir(LIB_DIR)):
        if not fn.endswith('.npz'):
            continue
        try:
            d = np.load(os.path.join(LIB_DIR, fn))
            layers = [d['l0'].astype(bool), d['l1'].astype(bool), d['l2'].astype(bool), d['l3'].astype(bool)]
            h, w = layers[0].shape
            meta = None
            jp = os.path.join(LIB_DIR, fn[:-4] + '.json')
            if os.path.isfile(jp):
                try:
                    meta = json.load(open(jp))
                except Exception:
                    meta = None
            props.append({'name': fn[:-4], 'layers': layers, 'h': h, 'w': w, 'meta': meta})
        except Exception:
            pass
    return props


def delete_prop(name):
    safe = _safe(name)
    hit = False
    for ext in ('.npz', '.json'):
        p = os.path.join(LIB_DIR, safe + ext)
        if os.path.isfile(p):
            os.remove(p); hit = True
    return hit


# layer -> grayscale shade for previews (front bright .. deep dim)
SHADE = {0: 245, 1: 185, 2: 120, 3: 70}
