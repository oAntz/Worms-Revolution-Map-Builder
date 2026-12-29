"""Generate an open 'trick-shot' Worms map: rolling ground + floating islands at varied heights
+ pillars/overhangs, with lots of open air for airstrikes, rope swings and bounce shots.
Solid terrain on layer 0 (playable). Organic shapes (unions of disks) so it reads like real
Worms terrain, not geometric."""
import numpy as np
import wul_codec as C

W, H = C.NCOL, C.NROW
ys, xs = np.mgrid[0:H, 0:W]

def disk(cx, cy, r):
    return (xs-cx)**2 + (ys-cy)**2 <= r*r
def ellipse(cx, cy, rx, ry):
    return ((xs-cx)/rx)**2 + ((ys-cy)/ry)**2 <= 1.0
def capsule(x0,y0,x1,y1,r):
    dx,dy=x1-x0,y1-y0; L2=dx*dx+dy*dy
    if L2==0: return disk(x0,y0,r)
    t=np.clip(((xs-x0)*dx+(ys-y0)*dy)/L2,0,1)
    return (xs-(x0+t*dx))**2+(ys-(y0+t*dy))**2<=r*r

def island(cx, cy, rx, ry):
    """organic floating island: flat-ish top, rounded, lumpy edge via overlapping disks."""
    m = ellipse(cx, cy, rx, ry)
    rng = np.random.default_rng(int(cx*7+cy))
    for _ in range(int(rx/22)):
        ax = cx + rng.integers(-rx, rx); ay = cy + rng.integers(-ry//2, ry)
        m |= disk(ax, ay, rng.integers(int(ry*0.5), int(ry*0.95)))
    return m

def build():
    land = np.zeros((H, W), bool)
    xv = np.arange(W)
    # rolling ground across the bottom (smooth multi-sine surface), with a water gap
    surf = (520 + 60*np.sin(xv/210.0) + 35*np.sin(xv/95.0+1) + 18*np.sin(xv/47.0)).astype(int)
    for x in range(W):
        land[surf[x]:H, x] = True
    # a chasm/water gap (knock worms in) — carve a notch in the ground
    gap = (xv>700)&(xv<840)
    for x in np.where(gap)[0]:
        land[surf[x]:H, x] = False
        land[H-40:H, x] = True           # thin floor under the gap
    # floating islands at varied heights (landing spots / trick-shot targets)
    for cx,cy,rx,ry in [(260,300,150,70),(620,210,120,58),(980,290,165,80),
                        (1300,200,110,55),(1130,430,90,46)]:
        land |= island(cx,cy,rx,ry)
    # a couple of pillars rising from the ground (cover to shoot around)
    land |= capsule(470, surf[470], 470, 250, 26)
    land |= capsule(1180, surf[1180], 1180, 300, 24)
    # a high overhang platform (rope perch)
    land |= ellipse(760, 110, 150, 28)
    return land

def main(deploy=False, name='AAA_TrickShot'):
    land = build()
    bands = C.bands_from_grid(set(zip(*np.where(land)[::-1])))
    nn = sum(len(b) for b in bands)
    out = C.encode_layer0(C.template_bytes(), bands)
    open(name+'.wul','wb').write(out)
    C.render_preview(out, name+'_preview.png', scale_h=384)
    print('%s: land%%=%.0f nodes=%d'%(name, 100*land.mean(), nn))
    if deploy: print('deployed ->', C.deploy(name+'.wul'))

if __name__=='__main__':
    import sys; main(deploy='--deploy' in sys.argv)
