"""
Worms Revolution .wul codec (layer-0 collision terrain) — FULLY REVERSE-ENGINEERED.

Verified against the game's EdgeSpanArray::Deserialize (WormsRevolution.exe @0x7120f0) and
by byte-perfect round-trip of official maps (Moo Moo, Fire Dragon, Clock Tower). Decoded
Moo Moo renders as a recognizable cow with its tunnel maze.

FORMAT (layer-0 chunk):
  Find marker: scan file for bytes b"\\x00\\x00\\x00\\x06"; marker m = (index - 2).
  Framing: [u32 dataLen @m][u8 0x00][u8 0x06][chunk data @ m+6, length dataLen-2]
  Chunk data:
    u16 NumNodes
    SpanLines[NCOL=1536] : { u16 FirstNode, u16 NodeCount }   # width is implicit (1536)
    Nodes[NumNodes]      : { u16 f0, u16 f1 }                  # one solid band each
  Node = a SOLID vertical band in its column:
    pTop    = f0 & 0x7FF      f0 = 0xF800 | pTop   (top-edge tag = high 5 bits 31)
    pBottom = f1 & 0x7FF      f1 = 0x0800 | pBottom (bottom-edge tag = high 5 bits 1)
  Position = low 11 bits. Bands in a column are disjoint & increasing (top->bottom);
  gaps between bands are AIR = tunnels. Multiple bands per column = hollow terrain.
  dataLen = 6148 + NumNodes*4.

COORDINATE SPACE:
  X = column index 0..1535 (1536 columns, fixed).
  Y = position 0..767  (0 = top of screen, 767 = bottom). Grid is 1536 x 768.
"""
import struct, os, shutil, sys

GAME_DIR = r"C:\Program Files (x86)\Steam\steamapps\common\WormsRevolution\UserLandscapes"


def template_path(name='blank.wul'):
    """Resolve the .wul template across: cwd, PyInstaller bundle (_MEIPASS), this module's dir.
    Lets generators find blank.wul no matter the working directory (incl. frozen .exe)."""
    if os.path.isabs(name) and os.path.isfile(name):
        return name
    for base in (os.getcwd(), getattr(sys, '_MEIPASS', None), os.path.dirname(os.path.abspath(__file__))):
        if base:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
    return name

def template_bytes(name='blank.wul'):
    return open(template_path(name), 'rb').read()

NCOL   = 1536        # columns (width), fixed/implicit
NROW   = 768         # vertical resolution (positions 0..767)
POS_MAX = 767
F0_TAG = 0xF800      # top-edge high bits
F1_TAG = 0x0800      # bottom-edge high bits
POS_MASK = 0x7FF

def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]

def find_marker0(b):
    """Locate the layer-0 chunk marker (start of [u32 dataLen][00][06])."""
    chunks = find_chunks(b)
    if not chunks:
        raise ValueError("no layer chunk found")
    return chunks[0][0]

def find_chunks(b):
    """Find all 4 layer chunks robustly: a chunk is [u32 dataLen][00][06][u16 NumNodes]...
    validated by the self-consistent size formula dataLen == 6148 + NumNodes*4.
    Returns list of (offset, dataLen, NumNodes)."""
    chunks = []; o = 0; n = len(b)
    while o < n - 10 and len(chunks) < 4:
        if b[o+4:o+6] == b'\x00\x06':
            dl = u32(b, o); nn = u16(b, o+6)
            if dl == 6148 + nn*4 and o + 4 + dl <= n:
                chunks.append((o, dl, nn)); o = o + 4 + dl; continue
        o += 1
    return chunks

# ---------------- DECODE ----------------
def decode_layer0(b):
    """Return per-column list of (pTop, pBottom) solid bands (positions 0..767)."""
    m = find_marker0(b)
    num_nodes = u16(b, m + 6)
    sl = m + 8
    counts = [u16(b, sl + 4 * x + 2) for x in range(NCOL)]
    nb = sl + 4 * NCOL                       # nodes base
    cols = [[] for _ in range(NCOL)]
    o = nb
    for x in range(NCOL):
        for _ in range(counts[x]):
            p_top = u16(b, o) & POS_MASK
            p_bot = u16(b, o + 2) & POS_MASK
            cols[x].append((p_top, p_bot))
            o += 4
    return cols

# ---------------- ENCODE ----------------
def encode_layer0(template_bytes, column_bands):
    """template_bytes: a valid .wul (e.g. blank.wul) used for header + layers 1-3 + thumbnail.
       column_bands: list length NCOL; each = list of (pTop, pBottom) bands, 0<=pTop<pBottom<=767,
                     disjoint & increasing. Returns new .wul bytes."""
    b = bytearray(template_bytes)
    m = find_marker0(b)
    old_dataLen = u32(b, m)

    spanlines = bytearray()
    nodes = bytearray()
    cum = 0
    for x in range(NCOL):
        bands = column_bands[x] if x < len(column_bands) else []
        spanlines += struct.pack('<HH', cum, len(bands))
        for (p_top, p_bot) in bands:
            p_top = max(0, min(POS_MAX, int(p_top)))
            p_bot = max(0, min(POS_MAX, int(p_bot)))
            if p_bot <= p_top:
                p_bot = min(POS_MAX, p_top + 1)
            nodes += struct.pack('<HH', F0_TAG | p_top, F1_TAG | p_bot)
        cum += len(bands)
    num_nodes = cum

    chunk = bytearray()
    chunk += struct.pack('<H', num_nodes)
    chunk += spanlines
    chunk += nodes
    new_dataLen = len(chunk) + 2            # +2 for the [00][06] prefix counted in dataLen

    rest = b[m + 4 + old_dataLen:]          # layers 1-3 + thumbnail, untouched
    out = bytearray()
    out += b[:m]
    out += struct.pack('<I', new_dataLen)
    out += b[m + 4:m + 6]                   # the [00][06] type bytes
    out += chunk
    out += rest
    # sanity: dataLen formula
    assert new_dataLen == 6148 + num_nodes * 4, (new_dataLen, num_nodes)
    return bytes(out)

# ---------------- multi-layer ----------------
def _build_chunk(b_tagbytes, column_bands):
    """build one layer chunk's [u32 dataLen][tag2][u16 NumNodes][SpanLines][Nodes]."""
    import struct as _s
    spanlines = bytearray(); nodes = bytearray(); cum = 0
    for x in range(NCOL):
        bands = column_bands[x] if x < len(column_bands) else []
        spanlines += _s.pack('<HH', cum, len(bands))
        for (p_top, p_bot) in bands:
            p_top = max(0, min(POS_MAX, int(p_top))); p_bot = max(0, min(POS_MAX, int(p_bot)))
            if p_bot <= p_top: p_bot = min(POS_MAX, p_top + 1)
            nodes += _s.pack('<HH', F0_TAG | p_top, F1_TAG | p_bot)
        cum += len(bands)
    chunk = bytearray()
    chunk += _s.pack('<H', cum) + spanlines + nodes   # [u16 NumNodes][SpanLines][Nodes]
    dataLen = len(chunk) + 2                            # +2 for the [00][06] tag
    return _s.pack('<I', dataLen) + b_tagbytes + bytes(chunk)

def decode_all_layers(b):
    """Return list of 4 layers, each = per-column list of (pTop,pBottom) bands."""
    out = []
    for (o, dl, nn) in find_chunks(b):
        sl = o + 8
        counts = [u16(b, sl + 4*x + 2) for x in range(NCOL)]
        nb = sl + 4*NCOL
        cols = [[] for _ in range(NCOL)]; off = nb
        for x in range(NCOL):
            for _ in range(counts[x]):
                cols[x].append((u16(b, off) & POS_MASK, u16(b, off+2) & POS_MASK)); off += 4
        out.append(cols)
    return out

def encode_layers(template_bytes, layers):
    """layers: list of up to 4 per-column band lists (index 0..3 = layer 0..3; None/[] = empty).
    Rebuilds all 4 layer chunks, preserving file header (+spawns) and tail (thumbnail)."""
    b = bytes(template_bytes)
    chunks = find_chunks(b)
    if len(chunks) < 4:
        raise ValueError("template must have 4 layer chunks")
    head = b[:chunks[0][0]]
    tail_start = chunks[3][0] + 4 + chunks[3][1]
    tail = b[tail_start:]
    out = bytearray(head)
    for i in range(4):
        bands = layers[i] if i < len(layers) and layers[i] else [[] for _ in range(NCOL)]
        out += _build_chunk(b'\x00\x06', bands)
    out += tail
    return bytes(out)

# ---------------- mask -> bands ----------------
def bands_from_grid(land, W=NCOL, H=NROW):
    """land: set of (x,y) filled cells (y=0 top). -> per-column disjoint increasing bands."""
    colys = [[] for _ in range(W)]
    for (x, y) in land:
        if 0 <= x < W and 0 <= y < H:
            colys[x].append(y)
    cols = [[] for _ in range(W)]
    for x in range(W):
        ys = sorted(set(colys[x]))
        i = 0
        while i < len(ys):
            j = i
            while j + 1 < len(ys) and ys[j + 1] == ys[j] + 1:
                j += 1
            cols[x].append((ys[i], ys[j]))
            i = j + 1
    return cols

# ---------------- preview ----------------
def render_preview(wul_bytes, png_path, scale_h=256):
    """Decode and render layer-0 terrain to PNG (land=white). y maps 0..767 -> 0..scale_h."""
    from PIL import Image
    cols = decode_layer0(wul_bytes)
    img = Image.new('L', (NCOL, scale_h), 0); pp = img.load()
    for x in range(NCOL):
        for (p_top, p_bot) in cols[x]:
            y0 = p_top * scale_h // NROW
            y1 = p_bot * scale_h // NROW
            for y in range(max(0, y0), min(scale_h, y1 + 1)):
                pp[x, y] = 255
    img.save(png_path)

_GAME_DIR_CACHE = None

def _steam_roots():
    """All Steam install roots: registry first, then common locations on every drive."""
    import string
    roots = []
    try:
        import winreg
        for hive, key, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(winreg.QueryValueEx(k, name)[0])
            except OSError:
                pass
    except Exception:
        pass
    for d in string.ascii_uppercase:
        for sub in (r":\Program Files (x86)\Steam", r":\Program Files\Steam", r":\Steam", r":\SteamLibrary"):
            roots.append(d + sub)
    return roots

def _steam_libraries(roots):
    """Every Steam library folder (each root + any listed in libraryfolders.vdf)."""
    import re
    libs, seen = [], set()
    def add(p):
        if p and p.lower() not in seen:
            seen.add(p.lower()); libs.append(p)
    for r in roots:
        if not r or not os.path.isdir(r):
            continue
        add(r)
        for vdf in (os.path.join(r, "steamapps", "libraryfolders.vdf"),
                    os.path.join(r, "config", "libraryfolders.vdf")):
            if os.path.isfile(vdf):
                try:
                    txt = open(vdf, encoding="utf-8", errors="ignore").read()
                    for p in re.findall(r'"path"\s*"([^"]+)"', txt):
                        add(p.replace("\\\\", "\\"))
                except Exception:
                    pass
    return libs

def find_game_dir():
    """Locate (and ensure) the Worms Revolution UserLandscapes folder on ANY drive/library."""
    global _GAME_DIR_CACHE
    if _GAME_DIR_CACHE and os.path.isdir(_GAME_DIR_CACHE):
        return _GAME_DIR_CACHE
    bases = [GAME_DIR[:-len("\\UserLandscapes")]]
    bases += [os.path.join(lib, "steamapps", "common", "WormsRevolution")
              for lib in _steam_libraries(_steam_roots())]
    for base in bases:
        if os.path.isdir(base):
            ul = os.path.join(base, "UserLandscapes")
            try:
                os.makedirs(ul, exist_ok=True)
            except Exception:
                pass
            if os.path.isdir(ul):
                _GAME_DIR_CACHE = ul
                return ul
    return None

def deploy(local_path, game_dir=None):
    game_dir = game_dir or find_game_dir()
    if not game_dir or not os.path.isdir(game_dir):
        raise FileNotFoundError("Worms Revolution not found — is it installed via Steam? "
                                "(searched the registry and every drive)")
    dst = os.path.join(game_dir, os.path.basename(local_path))
    shutil.copyfile(local_path, dst)
    return dst
