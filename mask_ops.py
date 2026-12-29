import numpy as np


def _nbr_and(m):
    return m & np.roll(m,1,0) & np.roll(m,-1,0) & np.roll(m,1,1) & np.roll(m,-1,1)
def _nbr_or(m):
    return m | np.roll(m,1,0) | np.roll(m,-1,0) | np.roll(m,1,1) | np.roll(m,-1,1)
def erode(m, n):
    for _ in range(n): m = _nbr_and(m)
    return m
def dilate(m, n):
    for _ in range(n): m = _nbr_or(m)
    return m

def largest_component(mask):
    """Biggest 4-connected True blob. scipy.ndimage = C-speed (was a pure-Python BFS that
    took minutes on full-res images)."""
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    if n == 0:
        return np.zeros_like(mask, bool)
    counts = np.bincount(lab.ravel()); counts[0] = 0
    return lab == counts.argmax()

def fill_holes(land):
    """Fill air pockets fully enclosed by land. scipy = C-speed."""
    from scipy import ndimage
    return ndimage.binary_fill_holes(land)
