"""General character map: solid-filled silhouette on layer 0, with dark linework + features
recessed onto background layers, and every EYE (bright sclera enclosing a dark pupil) carved
as a multi-depth socket (pupil deepest). Handles transparent PNGs and white-bg JPGs."""
import numpy as np
from collections import deque
from PIL import Image
import wul_codec as C
from mask_ops import erode, dilate, fill_holes, largest_component

W, H = C.NCOL, C.NROW

def place_set(masks, ref, target_h, cx=W//2, cy=H//2):
    fy,fx=np.where(ref); y0,y1,x0,x1=fy.min(),fy.max(),fx.min(),fx.max()
    ch,cw=y1-y0+1,x1-x0+1; s=target_h/ch; nw,nh=int(cw*s),int(ch*s); ox,oy=cx-nw//2,cy-nh//2
    out=[]
    for m in masks:
        crop=(m[y0:y1+1,x0:x1+1].astype('uint8')*255)
        r=np.array(Image.fromarray(crop).resize((nw,nh),Image.LANCZOS))>110
        g=np.zeros((H,W),bool); xs0,ys0=max(0,ox),max(0,oy); xs1,ys1=min(W,ox+nw),min(H,oy+nh)
        g[ys0:ys1,xs0:xs1]=r[ys0-oy:ys1-oy,xs0-ox:xs1-ox]; out.append(g)
    return out

def comps(mask):
    """Yield each 4-connected component as a bool mask. scipy = C-speed."""
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    for k in range(1, n + 1):
        yield lab == k

def _figure_from_outline(gray, blackthr=100):
    """Figure = everything enclosed by the black outline. Flood from the border through
    non-black; whatever isn't reached (blocked by the outline) is the figure. Works on ANY
    background (white, checkerboard, etc.) as long as the subject has a closed dark outline.
    scipy.ndimage label = C-speed (was a pure-Python flood that took minutes)."""
    from scipy import ndimage
    black = gray < blackthr
    lab, n = ndimage.label(~black)                       # connected non-black regions
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    border = border[border != 0]
    outside = np.isin(lab, border)                       # non-black reachable from the edge
    return ~outside

def build(src, target_h=700):
    im=Image.open(src).convert('RGBA'); a=np.array(im); alpha=a[...,3]
    bg=Image.new('RGBA',im.size,(255,255,255,255)); bg.alpha_composite(im)
    rgb=np.array(bg.convert('RGB')); r,g,b=[rgb[...,i].astype(int) for i in range(3)]
    gray=(r+g+b)//3
    if (alpha<255).any():
        sil = alpha>128
    else:
        sil = _figure_from_outline(gray)          # flood-fill blocked by black outline (any bg)
    solid = fill_holes(largest_component(sil))
    darks=(gray<70)&solid
    # THICK fills vs THIN lines by THICKNESS (erode hard enough to break the outline web).
    # Keep the single biggest THICK fill solid (clothes); recess all thin lines + other thick blobs (eye).
    fills = dilate(erode(darks, 8), 8)            # genuinely thick black areas only (no outlines)
    clothes = largest_component(fills) if fills.any() else np.zeros_like(darks)
    darks = darks & ~clothes                       # recess = every thin line/notch + eye
    # eyes: bright components that ENCLOSE a dark pupil (selects real eyes, not belly/gloves)
    bright=(r>195)&(g>195)&(b>195)&solid
    eye=np.zeros_like(sil); pupil=np.zeros_like(sil)
    for c in comps(bright):
        if c.sum()<40: continue
        filled=fill_holes(dilate(c,3)); hole=filled & ~dilate(c,3)
        if hole.sum()>=12:
            eye|=filled; pupil|=hole
    SOLID,DARK,EYE,PUP=place_set([solid,darks,eye,pupil],solid,target_h)
    SOLID=fill_holes(SOLID)
    L0=SOLID & ~DARK & ~EYE
    d1=DARK | (EYE & ~PUP)
    d2=erode(DARK,1) | (EYE & ~PUP)
    d3=dilate(PUP,2)
    return L0,d1,d2,d3

def main(src,name,deploy=False,target_h=700,invert=False):
    L0,d1,d2,d3=build(src,target_h)
    if invert:
        # swap land/air: the figure becomes a figure-shaped CAVE, surroundings become terrain.
        # keep the character's detail (d1-d3) as background relief showing inside the cave.
        border=8
        frame=np.zeros((H,W),bool); frame[border:H-border,border:W-border]=True
        L0 = frame & ~L0
    layers=[C.bands_from_grid(set(zip(*np.where(m)[::-1]))) for m in (L0,d1,d2,d3)]
    out=C.encode_layers(C.template_bytes(),layers)
    open(name+'.wul','wb').write(out)
    prev=np.zeros((H,W),'uint8')
    for m,v in ((d3,70),(d2,120),(d1,180),(L0,245)): prev[m]=v
    Image.fromarray(prev).resize((768,452)).save(name+'_preview.png')
    print('%s nodes/layer=%s'%(name,[sum(len(b) for b in L) for L in layers]))
    if deploy: print('deployed ->', C.deploy(name+'.wul'))

if __name__=='__main__':
    import sys
    if len(sys.argv) < 2:
        sys.exit('Usage: python make_character.py IMAGE [--deploy]')
    main(sys.argv[1], 'AAA_Character', deploy='--deploy' in sys.argv)
