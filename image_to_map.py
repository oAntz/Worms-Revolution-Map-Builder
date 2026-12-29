"""Convert ANY image into a Worms Revolution .wul terrain map.
The image's shape becomes the terrain (solid = land, background/holes = air/tunnels).
This replaces hand-drawing: you give an image, it becomes the map.

Usage:
  python image_to_map.py INPUT.png OUTPUT.wul [options]
Options (key=value):
  mode=auto|alpha|dark|light   how to decide land vs air (default: auto)
    alpha : opaque pixels = land (best for sprites/PNGs with transparency)
    dark  : dark pixels  = land (best for black-on-white line art / silhouettes)
    light : light pixels = land
  thresh=128         threshold 0..255
  invert=0|1         flip land/air
  fill=0|1           fill enclosed holes (solid silhouette, default 1)
  margin=40          empty px border kept inside the 1536x768 frame
  deploy=0|1         copy result into the game's UserLandscapes
  name=...           in-game name (defaults to OUTPUT stem)
Preview PNG written next to the OUTPUT (.preview.png) — ALWAYS check it before deploying.
"""
import sys, os
import numpy as np
from PIL import Image
import wul_codec as C

W, H = C.NCOL, C.NROW          # 1536 x 768

def load_mask(path, mode='auto', thresh=128, invert=False):
    im = Image.open(path)
    has_alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
    if mode == 'auto':
        mode = 'alpha' if has_alpha else 'dark'
    if mode == 'alpha':
        a = np.array(im.convert('RGBA'))[..., 3]
        land = a > thresh
    else:
        g = np.array(im.convert('L'))
        land = (g < thresh) if mode == 'dark' else (g > thresh)
    if invert:
        land = ~land
    return land

def fit_into_frame(land, margin=40):
    """crop to content, scale to fit (1536-2m)x(768-2m) preserving aspect, center."""
    ys, xs = np.where(land)
    if len(xs) == 0:
        raise ValueError("image produced an empty mask — adjust mode/thresh/invert")
    x0, x1, y0, y1 = xs.min(), xs.max()+1, ys.min(), ys.max()+1
    crop = land[y0:y1, x0:x1]
    ch, cw = crop.shape
    aw, ah = W - 2*margin, H - 2*margin
    s = min(aw/cw, ah/ch)
    nw, nh = max(1, int(cw*s)), max(1, int(ch*s))
    im = Image.fromarray((crop*255).astype('uint8')).resize((nw, nh), Image.LANCZOS)
    r = np.array(im) > 110
    out = np.zeros((H, W), bool)
    ox, oy = (W-nw)//2, (H-nh)//2
    out[oy:oy+nh, ox:ox+nw] = r
    return out

def fill_holes(land):
    """flood from the border through air; anything air NOT reached = enclosed hole -> land."""
    from collections import deque
    h, w = land.shape
    outside = np.zeros_like(land)
    dq = deque()
    for x in range(w):
        for y in (0, h-1):
            if not land[y, x] and not outside[y, x]:
                outside[y, x] = True; dq.append((y, x))
    for y in range(h):
        for x in (0, w-1):
            if not land[y, x] and not outside[y, x]:
                outside[y, x] = True; dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
            ny, nx = y+dy, x+dx
            if 0 <= ny < h and 0 <= nx < w and not land[ny, nx] and not outside[ny, nx]:
                outside[ny, nx] = True; dq.append((ny, nx))
    return land | (~outside)   # enclosed air becomes land

def convert(inp, outp, mode='auto', thresh=128, invert=False, fill=True,
            margin=40, deploy=False, name=None, template='blank.wul'):
    land = load_mask(inp, mode, thresh, invert)
    land = fit_into_frame(land, margin)
    if fill:
        land = fill_holes(land)
    pts = set(zip(*np.where(land)[::-1]))   # (x,y)
    bands = C.bands_from_grid(pts)
    out = C.encode_layer0(C.template_bytes(template), bands)
    if name:
        outp = os.path.join(os.path.dirname(outp) or '.', name + '.wul')
    open(outp, 'wb').write(out)
    C.render_preview(out, outp.replace('.wul', '.preview.png'), scale_h=768)
    nn = sum(len(b) for b in bands)
    print('wrote %s  nodes=%d  land=%d px  preview=%s' %
          (outp, nn, int(land.sum()), outp.replace('.wul', '.preview.png')))
    if deploy:
        print('deployed ->', C.deploy(outp))
    return outp

def _fit_gray(path, margin=40, zoom=1.0):
    """Fit image into frame, returning (gray 0..255 array, content mask) both H x W.
    zoom>1 scales the content beyond the fit (centered, cropped to the frame)."""
    im = Image.open(path)
    rgba = np.array(im.convert('RGBA'))
    alpha = rgba[..., 3]
    gray = np.array(im.convert('L'))
    content = alpha > 40 if (alpha < 255).any() else (gray < 245)   # alpha or non-white
    ys, xs = np.where(content)
    if len(xs) == 0:
        raise ValueError("empty content — check the image background")
    x0, x1, y0, y1 = xs.min(), xs.max()+1, ys.min(), ys.max()+1
    g = gray[y0:y1, x0:x1]; c = content[y0:y1, x0:x1]
    ch, cw = g.shape
    aw, ah = W - 2*margin, H - 2*margin
    s = min(aw/cw, ah/ch) * zoom
    nw, nh = max(1, int(cw*s)), max(1, int(ch*s))
    gi = np.array(Image.fromarray(g).resize((nw, nh), Image.LANCZOS))
    ci = np.array(Image.fromarray((c*255).astype('uint8')).resize((nw, nh), Image.LANCZOS)) > 110
    G = np.zeros((H, W), 'uint8'); M = np.zeros((H, W), bool)
    ox, oy = (W-nw)//2, (H-nh)//2          # may be negative when zoomed (overflow -> crop)
    sx0, sy0 = max(0, -ox), max(0, -oy)
    dx0, dy0 = max(0, ox), max(0, oy)
    cw2, ch2 = min(nw-sx0, W-dx0), min(nh-sy0, H-dy0)
    G[dy0:dy0+ch2, dx0:dx0+cw2] = gi[sy0:sy0+ch2, sx0:sx0+cw2]
    M[dy0:dy0+ch2, dx0:dx0+cw2] = ci[sy0:sy0+ch2, sx0:sx0+cw2]
    return G, M

def _erode(m, k):
    for _ in range(k): m = m & np.roll(m,1,0)&np.roll(m,-1,0)&np.roll(m,1,1)&np.roll(m,-1,1)
    return m
def _dilate(m, k):
    for _ in range(k): m = m | np.roll(m,1,0)|np.roll(m,-1,0)|np.roll(m,1,1)|np.roll(m,-1,1)
    return m

def convert_relief(inp, outp, margin=24, deploy=False, name=None, invert=False,
                   template='blank.wul', zoom=1.0, blur=7, clean_k=3):
    """GENERAL faithful renderer (AQ-style COHERENT layers): blur to merge tones into smooth
    regions, posterize into 4 brightness bands, clean each band into coherent shapes, map each
    to a depth layer (brightest->L0 front, darkest->L3 deepest). Blur+clean avoids the muddy
    per-pixel fragmentation that made photos look bad in-game. zoom>1 enlarges (cropped)."""
    from PIL import ImageFilter
    G0, M0 = _fit_gray(inp, margin, zoom)         # grayscale + content mask, fit to frame
    if blur > 0:
        G0 = np.array(Image.fromarray(G0).filter(ImageFilter.GaussianBlur(blur)))
    MAX_NODES = 30000
    f = 1
    while True:
        if f > 1:
            sg = Image.fromarray(G0).resize((max(1,W//f), max(1,H//f)), Image.LANCZOS)
            G = np.array(sg.resize((W, H), Image.NEAREST))
            sm = Image.fromarray((M0*255).astype('uint8')).resize((max(1,W//f), max(1,H//f)), Image.LANCZOS)
            M = np.array(sm.resize((W, H), Image.NEAREST)) > 110
        else:
            G, M = G0, M0
        lum = G.astype(float); vals = lum[M]
        if len(vals) == 0:
            raise ValueError("empty content")
        q = np.percentile(vals, [25, 50, 75])
        band = np.full((H, W), -1, int)
        band[M & (lum <= q[0])] = 3
        band[M & (lum > q[0]) & (lum <= q[1])] = 2
        band[M & (lum > q[1]) & (lum <= q[2])] = 1
        band[M & (lum > q[2])] = 0
        if invert: band[M] = 3 - band[M]
        # CLEAN each band into coherent shapes (open removes specks, close fills pinholes)
        if clean_k > 0:
            newband = np.full((H, W), -1, int)
            for L in (3,2,1,0):                         # paint deepest first so front wins overlaps
                msk = _erode(_dilate(_dilate(_erode(band==L, clean_k), clean_k), clean_k+1), clean_k+1)
                newband[msk & M] = L
            band = newband
        layers = []; total = 0
        for L in range(4):
            bnd = C.bands_from_grid(set(zip(*np.where(M & (band == L))[::-1])))
            layers.append(bnd); total += sum(len(b) for b in bnd)
        if total <= MAX_NODES or f >= 10:
            print('simplify factor=%d total_nodes=%d' % (f, total))
            break
        f += 1
    out = C.encode_layers(C.template_bytes(template), layers)
    if name:
        outp = os.path.join(os.path.dirname(outp) or '.', name + '.wul')
    open(outp, 'wb').write(out)
    # faithful composite preview: each band at its tone, front (L0) on top
    prev = np.zeros((H, W), 'uint8')
    for L, shade in ((3, 60), (2, 120), (1, 185), (0, 245)):
        prev[M & (band == L)] = shade
    Image.fromarray(prev).resize((768, 384)).save(outp.replace('.wul', '.preview.png'))
    print('wrote %s  band px L0..L3=%s' % (outp, [int((band==L).sum()) for L in range(4)]))
    if deploy:
        print('deployed ->', C.deploy(outp))
    return outp

def convert_background(inp, outp, margin=8, deploy=False, name=None, invert=False,
                       template='blank.wul', zoom=1.0):
    """BACKGROUND-ART mode: the image becomes a depth-shaded BACKDROP on the background
    layers (1 nearest .. 3 deepest), and the FOREGROUND (layer 0) is left EMPTY so the
    player sculpts their own terrain over it like playdough. Great for dragons, cartoon
    art, scenery — anything you want as a cool 3D backdrop. zoom = how big it fills the board."""
    from scipy import ndimage
    G0, M0 = _fit_gray(inp, margin, zoom)
    # keep WHITE areas sealed INSIDE the subject (shirt, eyes) — _fit_gray drops gray>=245 as
    # "background", which also nukes white clothing/eyes. Filling enclosed holes brings them back;
    # border-connected white (the real background) stays dropped.
    M0 = ndimage.binary_fill_holes(M0)
    MAX_NODES = 30000
    f = 1
    while True:
        if f > 1:
            sg = Image.fromarray(G0).resize((max(1, W // f), max(1, H // f)), Image.LANCZOS)
            G = np.array(sg.resize((W, H), Image.NEAREST))
            sm = Image.fromarray((M0 * 255).astype('uint8')).resize((max(1, W // f), max(1, H // f)), Image.LANCZOS)
            M = np.array(sm.resize((W, H), Image.NEAREST)) > 110
        else:
            G, M = G0, M0
        lum = G.astype(float); vals = lum[M]
        if len(vals) == 0:
            raise ValueError("empty content")
        q = np.percentile(vals, [33, 67])
        band = np.full((H, W), -1, int)         # 1 nearest bg .. 3 deepest bg ; L0 stays empty
        band[M & (lum > q[1])] = 1               # brightest -> nearest background
        band[M & (lum > q[0]) & (lum <= q[1])] = 2
        band[M & (lum <= q[0])] = 3              # darkest -> deepest background
        if invert:
            sel = M & (band > 0); band[sel] = 4 - band[sel]   # 1<->3 swap
        L0 = np.zeros((H, W), bool)              # EMPTY foreground = sculpt-your-own canvas
        layers = [C.bands_from_grid(set())]
        total = 0
        for L in (1, 2, 3):
            bnd = C.bands_from_grid(set(zip(*np.where(M & (band == L))[::-1])))
            layers.append(bnd); total += sum(len(b) for b in bnd)
        if total <= MAX_NODES or f >= 10:
            print('background simplify factor=%d total_nodes=%d' % (f, total))
            break
        f += 1
    out = C.encode_layers(C.template_bytes(template), layers)
    if name:
        outp = os.path.join(os.path.dirname(outp) or '.', name + '.wul')
    open(outp, 'wb').write(out)
    prev = np.zeros((H, W), 'uint8')            # foreground empty (black); bg tones 1..3
    for L, shade in ((3, 70), (2, 130), (1, 195)):
        prev[M & (band == L)] = shade
    Image.fromarray(prev).resize((768, 384)).save(outp.replace('.wul', '.preview.png'))
    print('wrote %s  bg px L1..L3=%s' % (outp, [int((band == L).sum()) for L in (1, 2, 3)]))
    if deploy:
        print('deployed ->', C.deploy(outp))
    return outp


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    inp, outp = sys.argv[1], sys.argv[2]
    kw = {}
    for a in sys.argv[3:]:
        k, _, v = a.partition('=')
        if k in ('thresh', 'margin'): kw[k] = int(v)
        elif k in ('invert', 'fill', 'deploy'): kw[k] = v not in ('0', 'false', 'False')
        else: kw[k] = v
    convert(inp, outp, **kw)
