"""Procedurally generate a BIG connected maze that fills the whole 1536x768 playfield with
worm-scale corridors. Recursive-backtracker = a 'perfect' maze (exactly one path between any
two cells, fully connected). Walls = layer-0 terrain, corridors = open air."""
import numpy as np, random
import wul_codec as C

W, H = C.NCOL, C.NROW

def gen(corridor=54, wall=16, seed=1, deploy=False, name='AAA_BigMaze'):
    pitch = corridor + wall
    nx = (W - wall) // pitch
    ny = (H - wall) // pitch
    rng = random.Random(seed)
    # walls[i][j] : open passages from cell (i,j). recursive backtracker.
    visited = [[False]*ny for _ in range(nx)]
    # passage masks between neighbours
    openR = [[False]*ny for _ in range(nx)]   # open to cell on the right
    openD = [[False]*ny for _ in range(nx)]   # open to cell below
    stack = [(0,0)]; visited[0][0] = True
    while stack:
        i,j = stack[-1]
        nbrs = []
        if i+1<nx and not visited[i+1][j]: nbrs.append(('R',i+1,j))
        if i-1>=0 and not visited[i-1][j]: nbrs.append(('L',i-1,j))
        if j+1<ny and not visited[i][j+1]: nbrs.append(('D',i,j+1))
        if j-1>=0 and not visited[i][j-1]: nbrs.append(('U',i,j-1))
        if not nbrs:
            stack.pop(); continue
        d,ni,nj = rng.choice(nbrs)
        if d=='R': openR[i][j]=True
        elif d=='L': openR[ni][nj]=True
        elif d=='D': openD[i][j]=True
        elif d=='U': openD[ni][nj]=True
        visited[ni][nj]=True; stack.append((ni,nj))

    # rasterize: start solid, carve cell rooms + open passages
    land = np.ones((H, W), bool)
    ox = (W - (nx*pitch + wall))//2 + wall
    oy = (H - (ny*pitch + wall))//2 + wall
    def cellrect(i,j):
        x0 = ox + i*pitch; y0 = oy + j*pitch
        return x0, y0, x0+corridor, y0+corridor
    for i in range(nx):
        for j in range(ny):
            x0,y0,x1,y1 = cellrect(i,j)
            land[y0:y1, x0:x1] = False                       # carve the cell
            if openR[i][j]: land[y0:y1, x0:x1+wall] = False   # passage right
            if openD[i][j]: land[y0:y1+wall, x0:x1] = False   # passage down
    # add an entrance and exit gap in the outer wall (top-left in, bottom-right out)
    x0,y0,_,_ = cellrect(0,0);            land[0:y0+corridor, x0:x0+corridor] = False
    x0,y0,_,_ = cellrect(nx-1,ny-1);      land[y0:H, x0:x0+corridor] = False

    bands = C.bands_from_grid(set(zip(*np.where(land)[::-1])))
    nn = sum(len(b) for b in bands)
    out = C.encode_layer0(C.template_bytes(), bands)
    open(name+'.wul','wb').write(out)
    C.render_preview(out, name+'_preview.png', scale_h=384)
    print('%s: %dx%d cells, wall%%=%.0f nodes=%d'%(name, nx, ny, 100*land.mean(), nn))
    if deploy: print('deployed ->', C.deploy(name+'.wul'))

if __name__ == '__main__':
    import sys
    gen(deploy='--deploy' in sys.argv)
