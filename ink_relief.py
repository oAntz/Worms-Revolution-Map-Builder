"""INK-RELIEF — the "dragon eye" mode. Best for DETAILED images (scales, fur, intricate
line/texture art). It builds a solid raised SUBJECT, carves the fine detail into recessed
depth layers by thickness, and fills organic background depth ONLY through the subject's
holes (the surrounding empty space stays clean). Handles both polarities:
  dark structure on light bg (a black-line drawing)  -> polarity 'dark'
  light structure on dark bg (glowing scales)        -> polarity 'light'
auto-detected from the image border; the GUI 'Invert' toggle flips it.
"""
import numpy as np
from PIL import Image
import wul_codec as C
from mask_ops import dilate, erode, fill_holes, largest_component

W, H = C.NCOL, C.NROW


def _otsu(g):
    hist, _ = np.histogram(g, 256, (0, 256))
    total = g.size
    sum_all = float((np.arange(256) * hist).sum())
    wB = 0.0; sumB = 0.0; best = 0.0; thr = 127
    for t in range(256):
        wB += hist[t]
        if wB == 0:
            continue
        wF = total - wB
        if wF == 0:
            break
        sumB += t * hist[t]
        mB = sumB / wB
        mF = (sum_all - sumB) / wF
        v = wB * wF * (mB - mF) ** 2
        if v > best:
            best = v; thr = t
    return thr


def _place(m, frac, cx=W // 2, cy=H // 2):
    """Fit the subject to `frac` of the frame on its LIMITING axis (so wide images fill the
    width, tall images fill the height). frac>1 enlarges past the frame (centered crop)."""
    fy, fx = np.where(m)
    crop = (m[fy.min():fy.max() + 1, fx.min():fx.max() + 1].astype('uint8') * 255)
    ch, cw = crop.shape[0], crop.shape[1]
    s = min((W * frac) / cw, (H * frac) / ch)
    nw, nh = max(1, int(cw * s)), max(1, int(ch * s))
    r = np.array(Image.fromarray(crop).resize((nw, nh), Image.LANCZOS)) > 110
    out = np.zeros((H, W), bool); ox, oy = cx - nw // 2, cy - nh // 2
    xs0, ys0 = max(0, ox), max(0, oy); xs1, ys1 = min(W, ox + nw), min(H, oy + nh)
    out[ys0:ys1, xs0:xs1] = r[ys0 - oy:ys1 - oy, xs0 - ox:xs1 - ox]
    return out


def _place_pair(mask, gray, frac):
    """Fit a bool mask to `frac` of the frame and apply the SAME transform to a gray array."""
    fy, fx = np.where(mask)
    y0, y1, x0, x1 = fy.min(), fy.max() + 1, fx.min(), fx.max() + 1
    cm = (mask[y0:y1, x0:x1].astype('uint8') * 255)
    cg = gray[y0:y1, x0:x1]
    ch, cw = cm.shape
    s = min((W * frac) / cw, (H * frac) / ch)
    nw, nh = max(1, int(cw * s)), max(1, int(ch * s))
    rm = np.array(Image.fromarray(cm).resize((nw, nh), Image.LANCZOS)) > 110
    rg = np.array(Image.fromarray(cg).resize((nw, nh), Image.LANCZOS))
    OM = np.zeros((H, W), bool); OG = np.zeros((H, W), 'uint8')
    ox, oy = (W - nw) // 2, (H - nh) // 2
    xs0, ys0 = max(0, ox), max(0, oy); xs1, ys1 = min(W, ox + nw), min(H, oy + nh)
    OM[ys0:ys1, xs0:xs1] = rm[ys0 - oy:ys1 - oy, xs0 - ox:xs1 - ox]
    OG[ys0:ys1, xs0:xs1] = rg[ys0 - oy:ys1 - oy, xs0 - ox:xs1 - ox]
    return OM, OG


def _build_alpha(rgba, frac, invert, seed):
    """Transparent PNG: the alpha channel IS the subject (exact, all parts). Composite colors
    on white for tones, then render the whole subject as a tonal relief (bright surface -> L0,
    dark linework -> deepest). No polarity guessing, no background blob, keeps every shape."""
    h, w = rgba.shape[:2]
    alpha = rgba[..., 3]
    base = Image.new('RGBA', (w, h), (255, 255, 255, 255))
    base.alpha_composite(Image.fromarray(rgba))
    gray = np.array(base.convert('L'))
    subject = fill_holes(alpha > 40)            # exact subject incl. every character/part
    if not subject.any():
        raise ValueError("empty image")
    SH, G = _place_pair(subject, gray, frac)
    SH = fill_holes(SH)
    vals = G[SH]
    q = np.percentile(vals, [25, 50, 75])
    band = np.full((H, W), -1, int)
    band[SH & (G > q[2])] = 0                    # brightest surface -> front (playable)
    band[SH & (G > q[1]) & (G <= q[2])] = 1
    band[SH & (G > q[0]) & (G <= q[1])] = 2
    band[SH & (G <= q[0])] = 3                   # darkest linework -> deepest
    if invert:
        band[SH] = 3 - band[SH]
    return band == 0, band == 1, band == 2, band == 3


def _build(g, polarity, invert, frac, seed):
    """polarity = which tone is the drawn ink (from the background, NEVER flipped by invert),
    so the SUBJECT is always the drawing and never the background. invert only flips the
    relief depth of that subject."""
    thr = _otsu(g)
    if polarity == 'dark':
        structure = g < thr                 # ink = dark (dark-on-light art)
    else:
        structure = g > thr                 # ink = light (light-on-dark art)
    if not structure.any():
        raise ValueError("no structure detected")
    shape = fill_holes(largest_component(erode(dilate(structure, 16), 16)))  # subject from ink
    SH = fill_holes(_place(shape, frac))
    STR = _place(structure, frac) & SH
    fills = dilate(erode(STR, 6), 6)        # thick/dense ink
    deep = dilate(erode(fills, 4), 4)       # densest ink
    band = np.zeros((H, W), int)            # 0 = surface .. 3 = deepest, within the subject only
    band[SH & STR] = 1
    band[SH & fills] = 2
    band[SH & deep] = 3
    if invert:
        band[SH] = 3 - band[SH]             # flip the relief, but the SUBJECT shape is unchanged
    # organic depth ONLY within the subject footprint (never the outer rectangle / background)
    rng = np.random.default_rng(seed)
    small = rng.random((H // 22, W // 22))
    bgimg = np.array(Image.fromarray((small * 255).astype('uint8')).resize((W, H), Image.BILINEAR))
    bg_near = (bgimg > 150) & SH
    bg_far = (bgimg <= 150) & SH
    L0 = SH & (band == 0)
    d1 = SH & (band == 1)
    d2 = (SH & (band == 2)) | bg_near
    d3 = (SH & (band == 3)) | bg_far
    return L0, d1, d2, d3


def main(src, name, deploy=False, invert=False, scale=1.0, seed=7):
    """scale = fraction of the frame to fill on the limiting axis (1.0 = fill the board edge
    to edge; >1 enlarges past the edges with a centered crop)."""
    im = Image.open(src).convert('RGBA')
    rgba = np.array(im)
    has_alpha = (rgba[..., 3] < 250).mean() > 0.02      # real transparency present
    g = np.array(im.convert('L'))
    # auto polarity (no-alpha path): bright border => light bg => dark structure; else light
    b = np.concatenate([g[:8].ravel(), g[-8:].ravel(), g[:, :8].ravel(), g[:, -8:].ravel()])
    polarity = 'dark' if b.mean() > 128 else 'light'   # which tone is the ink (NOT flipped by invert)
    mode = 'alpha' if has_alpha else polarity
    frac = scale
    for _ in range(6):                      # shrink if over the node cap
        if has_alpha:
            L0, d1, d2, d3 = _build_alpha(rgba, frac, invert, seed)
        else:
            L0, d1, d2, d3 = _build(g, polarity, invert, frac, seed)
        layers = [C.bands_from_grid(set(zip(*np.where(m)[::-1]))) for m in (L0, d1, d2, d3)]
        total = sum(sum(len(b) for b in L) for L in layers)
        if total <= 30000:
            break
        frac *= 0.9
    out = C.encode_layers(C.template_bytes(), layers)
    open(name + '.wul', 'wb').write(out)
    prev = np.zeros((H, W), 'uint8')
    for m, v in ((d3, 70), (d2, 120), (d1, 180), (L0, 245)):
        prev[m] = v
    Image.fromarray(prev).resize((768, 384)).save(name + '_preview.png')
    print('%s mode=%s nodes/layer=%s total=%d' %
          (name, mode, [sum(len(b) for b in L) for L in layers], total))
    if deploy:
        print('deployed ->', C.deploy(name + '.wul'))
    return name + '.wul'


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        sys.exit('Usage: python ink_relief.py IMAGE [--deploy] [--invert]')
    main(sys.argv[1], 'AAA_Detailed', deploy='--deploy' in sys.argv, invert='--invert' in sys.argv)
