"""
Worms Revolution Map Builder — a custom map canvas. Pull your saved creations from the Library, drop them
on the board, DRAG to move, SCALE to resize, and set DEPTH (0 = playable foreground .. 3 = deep
background art). Bake it all into one playable .wul.

Make props first in Studio (the generator) with the "Save to Library" button, then
open this builder.  Run:  pythonw wormsmap_builder.py
"""
import os, sys, subprocess, shutil
if getattr(sys, 'frozen', False):                 # PyInstaller exe
    APPDIR = os.path.dirname(sys.executable)       # writable, next to the .exe
    BUNDLE = sys._MEIPASS                           # read-only bundled assets
else:
    APPDIR = BUNDLE = os.path.dirname(os.path.abspath(__file__))
os.chdir(APPDIR)
sys.path.insert(0, BUNDLE)
# the codec needs blank.wul in the working dir — copy it out of the bundle on first run
if not os.path.exists(os.path.join(APPDIR, 'blank.wul')) and os.path.exists(os.path.join(BUNDLE, 'blank.wul')):
    shutil.copy(os.path.join(BUNDLE, 'blank.wul'), os.path.join(APPDIR, 'blank.wul'))

import numpy as np
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk

import wul_codec as C
import propslib as P

W, H = C.NCOL, C.NROW          # 1536 x 768 full res (the model works in these coords)
VW, VH = 768, 384              # on-screen viewport size; zoom/pan map full-res -> viewport

BG, PANE, ACC, ACC2, TXT, SUB, DROP = "#1b1f24", "#23282f", "#3ba35a", "#2c7d44", "#e6e6e6", "#9aa3ad", "#2a3038"
DEPTH_NAME = {0: "0 · play (front)", 1: "1 · near bg", 2: "2 · mid bg", 3: "3 · deep bg"}
SHORT_STYLE = {"Cartoon / Character": "Cartoon", "Dragon-Eye / Detailed": "Detailed",
               "Painting / Portrait": "Painting", "Background Art": "Background",
               "Fill Silhouette": "Fill", "Maze (random)": "Maze", "Trick-Shot Arena": "TrickShot"}


def _short_style(s):
    return SHORT_STYLE.get(s, s or "?")


def _resize_bool(m, nw, nh):
    if nw < 1 or nh < 1:
        return np.zeros((max(1, nh), max(1, nw)), bool)
    im = Image.fromarray((m * 255).astype('uint8')).resize((nw, nh), Image.LANCZOS)
    return np.array(im) > 110


def _rot_bool(m, deg):
    im = Image.fromarray((m * 255).astype('uint8')).rotate(deg, expand=True, resample=Image.NEAREST)
    return np.array(im) > 110


def build_srcmaps(prop, scale, flip, rot, disp):
    """For each placed-loc pixel, which NATIVE (x,y) prop pixel it came from (-1 = outside).
    Lets the eraser map a canvas brush back to prop space exactly through flip/rotate/scale."""
    h, w = prop['h'], prop['w']
    nw, nh = max(1, int(w * scale * disp)), max(1, int(h * scale * disp))
    xs = np.clip((np.arange(nw) * w / nw).astype(np.int32), 0, w - 1)
    ys = np.clip((np.arange(nh) * h / nh).astype(np.int32), 0, h - 1)
    sx = np.tile(xs, (nh, 1)).astype('float32')
    sy = np.tile(ys.reshape(-1, 1), (1, nw)).astype('float32')
    if flip:
        sx = sx[:, ::-1].copy()
    if rot % 360 != 0:
        sx = np.array(Image.fromarray(sx, 'F').rotate(rot, expand=True, resample=Image.NEAREST, fillcolor=-1.0))
        sy = np.array(Image.fromarray(sy, 'F').rotate(rot, expand=True, resample=Image.NEAREST, fillcolor=-1.0))
    return sy, sx


def build_loc(prop, scale, depth, disp, invert=False, flip=False, rot=0, crop=(0.0, 0.0, 1.0, 1.0), erase=None):
    """Local int map (values 0..3 frontmost per pixel, else 99) for one placed prop.
    flip = mirror horizontally; rot = rotate degrees; crop = (l,t,r,b) fractions of the
    final placed box; erase = native-space bool mask of pixels to remove."""
    h, w = prop['h'], prop['w']
    layers = prop['layers']
    if erase is not None and erase.any():
        layers = [m & ~erase for m in layers]
    nw, nh = max(1, int(w * scale * disp)), max(1, int(h * scale * disp))
    res = [_resize_bool(layers[si], nw, nh) for si in range(4)]
    if flip:
        res = [m[:, ::-1] for m in res]
    if rot % 360 != 0:
        res = [_rot_bool(m, rot) for m in res]
    nh2, nw2 = res[0].shape
    loc = np.full((nh2, nw2), 99, np.int16)
    if invert:
        # tonal/relief invert: KEEP the prop's shape, flip front<->back (L0<->L3, L1<->L2)
        items = [(min(3, (3 - si) + depth), res[si]) for si in range(4)]
        items.sort(key=lambda t: -t[0])              # paint deepest first; front overrides
        for tgt, m in items:
            if m.any():
                loc[m] = tgt
    else:
        for si in (3, 2, 1, 0):                       # paint deep first; front layers override
            if res[si].any():
                loc[res[si]] = min(3, si + depth)
    if crop != (0.0, 0.0, 1.0, 1.0):
        l, t, r, b = crop
        x0, x1 = int(l * nw2), max(int(l * nw2) + 1, int(r * nw2))
        y0, y1 = int(t * nh2), max(int(t * nh2) + 1, int(b * nh2))
        nl = np.full_like(loc, 99)
        nl[y0:y1, x0:x1] = loc[y0:y1, x0:x1]
        loc = nl
    return loc


def composite(instances, disp, locs):
    Hd, Wd = max(1, int(H * disp)), max(1, int(W * disp))
    target = np.full((Hd, Wd), 99, np.int16)
    for inst, loc in zip(instances, locs):
        nh, nw = loc.shape
        X0, Y0 = int(inst['cx'] * disp - nw / 2), int(inst['cy'] * disp - nh / 2)
        x0, y0 = max(0, X0), max(0, Y0)
        x1, y1 = min(Wd, X0 + nw), min(Hd, Y0 + nh)
        if x1 <= x0 or y1 <= y0:
            continue
        sub = loc[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        target[y0:y1, x0:x1] = np.minimum(target[y0:y1, x0:x1], sub)
    return target


def shade(target):
    out = np.zeros(target.shape, 'uint8')
    for L, v in P.SHADE.items():
        out[target == L] = v
    return out


class Builder:
    def __init__(self, root):
        self.root = root
        self.props = []
        self.instances = []         # each: {prop, cx, cy, scale, depth, loc, key}
        self.sel = None
        self.drag_off = None
        self.crop_mode = False
        self.crop_start = None
        self.crop_cur = None
        self.erase_mode = False
        self.brush_pos = None
        self._thumbs = []
        self._canvas_img = None
        # view transform (full-res -> screen): vz = fit*zoom display px per full-res px
        self.fit = min(VW / W, VH / H)
        self.zoom = 1.0
        self.view_ox = 0.0
        self.view_oy = 0.0
        self.pan_start = None
        self.name_var = tk.StringVar(value="AAA_MyMap")
        self.deploy = tk.BooleanVar(value=True)
        self._build_ui()
        self.center_view()
        self.reload_library()
        self.render()

    # ---------- view transform ----------
    def _vz(self):
        return self.fit * self.zoom

    def c2f(self, cx, cy):
        vz = self._vz()
        return (self.view_ox + cx / vz, self.view_oy + cy / vz)

    def f2c(self, fx, fy):
        vz = self._vz()
        return ((fx - self.view_ox) * vz, (fy - self.view_oy) * vz)

    def center_view(self):
        vz = self._vz()
        self.view_ox = (W - VW / vz) / 2.0
        self.view_oy = (H - VH / vz) / 2.0

    def clamp_view(self):
        vz = self._vz()
        fw, fh = VW / vz, VH / vz
        self.view_ox = max(-fw * 0.9, min(W - fw * 0.1, self.view_ox))
        self.view_oy = max(-fh * 0.9, min(H - fh * 0.1, self.view_oy))

    def on_wheel(self, e):
        f = self.c2f(e.x, e.y)
        factor = 1.25 if getattr(e, "delta", 0) > 0 else 1 / 1.25
        self.zoom = max(1.0, min(120.0, self.zoom * factor))
        vz = self._vz()
        self.view_ox = f[0] - e.x / vz
        self.view_oy = f[1] - e.y / vz
        self.clamp_view(); self.render()

    def on_pan_press(self, e):
        self.pan_start = (e.x, e.y, self.view_ox, self.view_oy)

    def on_pan_drag(self, e):
        if self.pan_start:
            vz = self._vz()
            self.view_ox = self.pan_start[2] - (e.x - self.pan_start[0]) / vz
            self.view_oy = self.pan_start[3] - (e.y - self.pan_start[1]) / vz
            self.clamp_view(); self.render()

    def reset_view(self):
        self.zoom = 1.0; self.center_view(); self.render()

    # ---------- UI ----------
    def _build_ui(self):
        r = self.root
        r.title("Worms Revolution Map Builder"); r.configure(bg=BG); r.geometry("1180x640"); r.minsize(1040, 600)
        tk.Label(r, text="Worms Revolution Map Builder", bg=BG, fg=TXT, font=("Segoe UI Semibold", 18)).pack(anchor="w", padx=16, pady=(12, 0))
        tk.Label(r, text="Click a prop to drop it · drag to move · use Scale / Depth on the right · Bake when done.",
                 bg=BG, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=16)
        body = tk.Frame(r, bg=BG); body.pack(fill="both", expand=True, padx=12, pady=10)

        # --- library (left) ---
        left = tk.Frame(body, bg=PANE, width=210); left.pack(side="left", fill="y"); left.pack_propagate(False)
        top = tk.Frame(left, bg=PANE); top.pack(fill="x", padx=8, pady=8)
        tk.Label(top, text="LIBRARY", bg=PANE, fg=SUB, font=("Segoe UI Semibold", 9)).pack(side="left")
        tk.Button(top, text="⟳", command=self.reload_library, bg=DROP, fg=TXT, relief="flat",
                  font=("Segoe UI", 9), cursor="hand2", width=3).pack(side="right")
        tk.Button(top, text="＋ New prop", command=self.new_prop_dialog, bg=ACC, fg="white",
                  activebackground=ACC2, relief="flat", font=("Segoe UI", 9), cursor="hand2").pack(side="right", padx=(0, 4))
        lc = tk.Canvas(left, bg=PANE, highlightthickness=0, width=190)
        sb = tk.Scrollbar(left, orient="vertical", command=lc.yview)
        self.lib_frame = tk.Frame(lc, bg=PANE)
        self.lib_frame.bind("<Configure>", lambda e: lc.configure(scrollregion=lc.bbox("all")))
        lc.create_window((0, 0), window=self.lib_frame, anchor="nw")
        lc.configure(yscrollcommand=sb.set)
        lc.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8)); sb.pack(side="right", fill="y")
        self.lib_canvas = lc
        self._wheelbind(lc); self._wheelbind(self.lib_frame)

        # --- canvas (center) ---
        mid = tk.Frame(body, bg=BG); mid.pack(side="left", fill="both", expand=True, padx=12)
        zrow = tk.Frame(mid, bg=BG); zrow.pack(fill="x", pady=(0, 4))
        tk.Label(zrow, text="Wheel = zoom · right-drag = pan", bg=BG, fg=SUB, font=("Segoe UI", 8)).pack(side="left")
        tk.Button(zrow, text="Reset view", command=self.reset_view, bg=DROP, fg=TXT, relief="flat",
                  font=("Segoe UI", 8), cursor="hand2").pack(side="right")
        self.zoom_lbl = tk.Label(zrow, text="100%", bg=BG, fg=SUB, font=("Segoe UI", 8)); self.zoom_lbl.pack(side="right", padx=8)
        self.canvas = tk.Canvas(mid, width=VW, height=VH, bg="black", highlightthickness=1,
                                highlightbackground="#3a424c")
        self.canvas.pack(anchor="n")
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-3>", self.on_pan_press)
        self.canvas.bind("<B3-Motion>", self.on_pan_drag)
        bottom = tk.Frame(mid, bg=BG); bottom.pack(fill="x", pady=(10, 0))
        tk.Label(bottom, text="Map name", bg=BG, fg=SUB, font=("Segoe UI", 9)).pack(side="left")
        tk.Entry(bottom, textvariable=self.name_var, bg=DROP, fg=TXT, insertbackground=TXT,
                 relief="flat", font=("Segoe UI", 11), width=22).pack(side="left", padx=6, ipady=3)
        tk.Checkbutton(bottom, text="Deploy", variable=self.deploy, bg=BG, fg=TXT, selectcolor=DROP,
                       activebackground=BG, activeforeground=TXT).pack(side="left", padx=6)
        tk.Button(bottom, text="BAKE  ▸", command=self.bake, bg=ACC, fg="white", activebackground=ACC2,
                  relief="flat", font=("Segoe UI Semibold", 12), cursor="hand2").pack(side="right", ipady=4, ipadx=10)
        self.status = tk.Label(mid, text="Empty canvas. Add props from the library.", bg=BG, fg=SUB,
                               anchor="w", font=("Segoe UI", 9)); self.status.pack(fill="x", pady=(6, 0))

        # --- selected-prop controls (right) ---
        right = tk.Frame(body, bg=PANE, width=210); right.pack(side="left", fill="y"); right.pack_propagate(False)
        tk.Label(right, text="SELECTED PROP", bg=PANE, fg=SUB, font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=12, pady=(12, 6))
        self.sel_lbl = tk.Label(right, text="(none)", bg=PANE, fg=TXT, font=("Segoe UI", 11), wraplength=185, justify="left")
        self.sel_lbl.pack(anchor="w", padx=12)
        tk.Label(right, text="Scale", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(12, 0))
        self.scale_var = tk.DoubleVar(value=1.0)
        self.scale_w = tk.Scale(right, from_=0.1, to=2.5, resolution=0.05, orient="horizontal",
                                variable=self.scale_var, command=self.on_scale, bg=PANE, fg=TXT,
                                troughcolor=DROP, highlightthickness=0, activebackground=ACC)
        self.scale_w.pack(fill="x", padx=12)
        tk.Label(right, text="Depth  (0 play ◂ ▸ deep bg)", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(8, 0))
        self.depth_var = tk.IntVar(value=0)
        self.depth_w = tk.Scale(right, from_=0, to=3, resolution=1, orient="horizontal",
                                variable=self.depth_var, command=self.on_depth, bg=PANE, fg=TXT,
                                troughcolor=DROP, highlightthickness=0, activebackground=ACC)
        self.depth_w.pack(fill="x", padx=12)
        tk.Label(right, text="Rotate°", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(8, 0))
        self.rot_var = tk.IntVar(value=0)
        self.rot_w = tk.Scale(right, from_=0, to=345, resolution=5, orient="horizontal",
                              variable=self.rot_var, command=self.on_rotate, bg=PANE, fg=TXT,
                              troughcolor=DROP, highlightthickness=0, activebackground=ACC)
        self.rot_w.pack(fill="x", padx=12)
        self.flip_var = tk.BooleanVar(value=False)
        tk.Checkbutton(right, text="Flip ⇋ (mirror)", variable=self.flip_var,
                       command=self.on_flip, bg=PANE, fg=TXT, selectcolor=DROP,
                       activebackground=PANE, activeforeground=TXT, font=("Segoe UI", 10)).pack(anchor="w", padx=10, pady=(6, 0))
        crow = tk.Frame(right, bg=PANE); crow.pack(fill="x", padx=12, pady=(6, 0))
        self.crop_btn = tk.Button(crow, text="✂ Crop", command=self.toggle_crop, bg=DROP, fg=TXT,
                                  relief="flat", font=("Segoe UI", 9), cursor="hand2")
        self.crop_btn.pack(side="left", expand=True, fill="x", padx=(0, 2))
        tk.Button(crow, text="Reset crop", command=self.reset_crop, bg=DROP, fg=TXT, relief="flat",
                  font=("Segoe UI", 9), cursor="hand2").pack(side="left", expand=True, fill="x", padx=(2, 0))
        self.erase_btn = tk.Button(right, text="🧽 Eraser", command=self.toggle_erase, bg=DROP, fg=TXT,
                                   relief="flat", font=("Segoe UI", 10), cursor="hand2")
        self.erase_btn.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(right, text="Eraser size", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=12)
        self.brush_var = tk.IntVar(value=18)
        tk.Scale(right, from_=3, to=80, resolution=1, orient="horizontal", variable=self.brush_var,
                 bg=PANE, fg=TXT, troughcolor=DROP, highlightthickness=0, activebackground=ACC).pack(fill="x", padx=12)
        tk.Label(right, text="(Invert: tick 'Invert' in\n＋ New prop when generating)", bg=PANE, fg=SUB,
                 font=("Segoe UI", 8), justify="left").pack(anchor="w", padx=12, pady=(4, 0))
        brow = tk.Frame(right, bg=PANE); brow.pack(fill="x", padx=12, pady=10)
        tk.Button(brow, text="Bring front", command=lambda: self.reorder(1), bg=DROP, fg=TXT, relief="flat",
                  font=("Segoe UI", 9), cursor="hand2").pack(side="left", expand=True, fill="x", padx=(0, 2))
        tk.Button(brow, text="Send back", command=lambda: self.reorder(-1), bg=DROP, fg=TXT, relief="flat",
                  font=("Segoe UI", 9), cursor="hand2").pack(side="left", expand=True, fill="x", padx=(2, 0))
        tk.Button(right, text="🗑  Delete prop", command=self.delete_sel, bg=DROP, fg="#d98", relief="flat",
                  font=("Segoe UI", 10), cursor="hand2").pack(fill="x", padx=12, pady=(0, 6))

    # ---------- generate a prop in-place ----------
    def new_prop_dialog(self):
        import wormsmap_gui as G                      # reuse the generator's styles
        styles = G.STYLES
        top = tk.Toplevel(self.root); top.title("New prop"); top.configure(bg=PANE)
        top.geometry("420x300"); top.transient(self.root); top.grab_set()
        path_var = tk.StringVar(); name_var = tk.StringVar(value="prop")
        inv_var = tk.BooleanVar(value=False)
        lbls = [s[0] for s in styles]; style_var = tk.StringVar(value=lbls[0])

        tk.Label(top, text="Make a new prop", bg=PANE, fg=TXT, font=("Segoe UI Semibold", 13)).pack(anchor="w", padx=14, pady=(12, 6))
        prow = tk.Frame(top, bg=PANE); prow.pack(fill="x", padx=14)
        pent = tk.Entry(prow, textvariable=path_var, bg=DROP, fg=TXT, insertbackground=TXT, relief="flat")
        pent.pack(side="left", fill="x", expand=True, ipady=3)

        def browse():
            p = filedialog.askopenfilename(parent=top, title="Choose an image",
                    filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("All", "*.*")])
            if p:
                path_var.set(p)
                if name_var.get() in ("prop", ""):
                    name_var.set("".join(c for c in os.path.splitext(os.path.basename(p))[0]
                                         if c.isalnum() or c in " _-").strip().replace(" ", "_")[:24] or "prop")
        tk.Button(prow, text="Browse", command=browse, bg=DROP, fg=TXT, relief="flat", cursor="hand2").pack(side="left", padx=(6, 0))

        tk.Label(top, text="Style", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=(10, 0))
        om = tk.OptionMenu(top, style_var, *lbls); om.configure(bg=DROP, fg=TXT, relief="flat", highlightthickness=0, anchor="w")
        om["menu"].configure(bg=DROP, fg=TXT); om.pack(fill="x", padx=14)

        nrow = tk.Frame(top, bg=PANE); nrow.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(nrow, text="Name", bg=PANE, fg=SUB, font=("Segoe UI", 9)).pack(side="left")
        tk.Entry(nrow, textvariable=name_var, bg=DROP, fg=TXT, insertbackground=TXT, relief="flat").pack(side="left", fill="x", expand=True, padx=6, ipady=3)
        tk.Checkbutton(top, text="Invert", variable=inv_var, bg=PANE, fg=TXT, selectcolor=DROP,
                       activebackground=PANE, activeforeground=TXT).pack(anchor="w", padx=12, pady=(6, 0))
        st = tk.Label(top, text="", bg=PANE, fg=SUB, font=("Segoe UI", 9)); st.pack(anchor="w", padx=14, pady=(6, 0))

        def go():
            lbl = style_var.get(); idx = lbls.index(lbl)
            _l, _b, needs_img, fn, _dn = styles[idx]
            if needs_img and not path_var.get():
                st.config(text="Pick an image for this style."); return
            nm = (name_var.get().strip() or "prop")
            st.config(text="Generating…"); top.update_idletasks()
            try:
                meta = {"style": lbl, "src": path_var.get() or "", "invert": inv_var.get(), "scale": 1.0}
                fn(path_var.get() or None, nm, {"invert": inv_var.get(), "deploy": False, "scale": 1.0, "seed": 7})
                final = P.save_prop_from_wul(nm + ".wul", nm, meta=meta)
            except Exception as e:
                st.config(text="Failed: " + str(e)); return
            self.reload_library(); top.destroy()
            self.status.config(text="Added prop '%s' to the library." % final)

        brow = tk.Frame(top, bg=PANE); brow.pack(fill="x", padx=14, pady=14, side="bottom")
        tk.Button(brow, text="Generate", command=go, bg=ACC, fg="white", activebackground=ACC2,
                  relief="flat", font=("Segoe UI Semibold", 11), cursor="hand2").pack(side="right", ipadx=10, ipady=3)
        tk.Button(brow, text="Cancel", command=top.destroy, bg=DROP, fg=TXT, relief="flat",
                  cursor="hand2").pack(side="right", padx=6, ipady=3)

    # ---------- library ----------
    def reload_library(self):
        for w in self.lib_frame.winfo_children():
            w.destroy()
        self._thumbs = []
        self.props = P.load_props()
        if not self.props:
            lbl = tk.Label(self.lib_frame, text="No props yet.\nClick ＋ New prop\nto make one.",
                           bg=PANE, fg=SUB, font=("Segoe UI", 9), justify="left")
            lbl.pack(padx=8, pady=8); self._wheelbind(lbl)
            return
        for p in self.props:
            th = self._thumb(p)
            self._thumbs.append(th)
            row = tk.Frame(self.lib_frame, bg=PANE); row.pack(fill="x", padx=6, pady=(4, 8))
            btn = tk.Button(row, image=th, text=p['name'], compound="top", bg=DROP, fg=TXT,
                            relief="flat", font=("Segoe UI", 8), cursor="hand2", wraplength=150,
                            command=lambda pr=p: self.add_instance(pr))
            btn.pack(fill="x")
            meta = p.get('meta') or {}
            inv = bool(meta.get('invert'))
            tag = _short_style(meta.get('style', '')) + ("  · INVERTED" if inv else "")
            info = tk.Label(row, text=tag, bg=PANE, fg=(ACC if inv else SUB), font=("Segoe UI", 8))
            info.pack(fill="x")
            delb = tk.Button(row, text="🗑 delete", command=lambda nm=p['name']: self.delete_prop(nm),
                             bg=PANE, fg="#d98", relief="flat", font=("Segoe UI", 8), cursor="hand2")
            delb.pack(fill="x")
            for wdg in (row, btn, info, delb):
                self._wheelbind(wdg)

    def delete_prop(self, name):
        P.delete_prop(name)
        self.reload_library()
        self.status.config(text="Deleted prop '%s'." % name)

    def _wheelbind(self, w):
        w.bind("<MouseWheel>", self._on_lib_wheel)

    def _on_lib_wheel(self, e):
        self.lib_canvas.yview_scroll(int(-e.delta / 120), "units")

    def _thumb(self, prop, box=120):
        h, w = prop['h'], prop['w']
        s = min(box / w, box / h)
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        loc = np.full((nh, nw), 99, np.int16)
        for si in (3, 2, 1, 0):
            li = _resize_bool(prop['layers'][si], nw, nh)
            loc[li] = si
        img = shade(loc)
        return ImageTk.PhotoImage(Image.fromarray(img).convert("RGB"))

    # ---------- instances ----------
    def add_instance(self, prop):
        inst = {'prop': prop, 'cx': W / 2, 'cy': H / 2, 'scale': 1.0, 'depth': 0,
                'invert': False, 'flip': False, 'rot': 0, 'crop': (0.0, 0.0, 1.0, 1.0),
                'erase': None, 'erase_ver': 0, 'src': None, 'srckey': None,
                'loc': None, 'key': None}
        self._ensure_loc(inst, 1.0)
        self.instances.append(inst)
        self.select(inst)
        self.render()
        self.status.config(text="Added '%s'. Drag to move; set Scale/Depth on the right." % prop['name'])

    def _ensure_loc(self, inst, disp):
        key = (round(inst['scale'], 3), inst['depth'], inst['invert'], inst['flip'],
               inst['rot'], tuple(round(c, 4) for c in inst['crop']), inst['erase_ver'], disp)
        if inst['key'] != key or inst['loc'] is None:
            inst['loc'] = build_loc(inst['prop'], inst['scale'], inst['depth'], disp,
                                    invert=inst['invert'], flip=inst['flip'],
                                    rot=inst['rot'], crop=inst['crop'], erase=inst['erase'])
            inst['key'] = key
        return inst['loc']

    def _ensure_src(self, inst):
        key = (round(inst['scale'], 3), inst['flip'], inst['rot'])
        if inst['srckey'] != key or inst['src'] is None:
            inst['src'] = build_srcmaps(inst['prop'], inst['scale'], inst['flip'], inst['rot'], 1.0)
            inst['srckey'] = key
        return inst['src']

    def erase_at(self, px, py):
        inst = self.sel
        if not inst:
            return
        fx, fy = self.c2f(px, py)                         # canvas -> full-res
        sy, sx = self._ensure_src(inst); nh2, nw2 = sy.shape
        X0f, Y0f = inst['cx'] - nw2 / 2, inst['cy'] - nh2 / 2
        lx, ly = int(fx - X0f), int(fy - Y0f)
        if not (0 <= lx < nw2 and 0 <= ly < nh2):
            return
        cxn, cyn = sx[ly, lx], sy[ly, lx]
        if cxn < 0 or cyn < 0:
            return
        ph, pw = inst['prop']['h'], inst['prop']['w']
        nr = max(1.0, self.brush_var.get() / (inst['scale'] * self._vz()))   # finer as you zoom in
        if inst['erase'] is None:
            inst['erase'] = np.zeros((ph, pw), bool)
        yy, xx = np.ogrid[0:ph, 0:pw]
        inst['erase'] |= (xx - cxn) ** 2 + (yy - cyn) ** 2 <= nr * nr
        inst['erase_ver'] += 1; inst['loc'] = None

    def select(self, inst):
        self.sel = inst
        if inst is None:
            self.sel_lbl.config(text="(none)")
            return
        self.sel_lbl.config(text=inst['prop']['name'])
        self.scale_var.set(inst['scale'])
        self.depth_var.set(inst['depth'])
        self.flip_var.set(inst['flip'])
        self.rot_var.set(inst['rot'])

    def on_scale(self, _=None):
        if self.sel:
            self.sel['scale'] = self.scale_var.get(); self.render()

    def on_depth(self, _=None):
        if self.sel:
            self.sel['depth'] = int(self.depth_var.get()); self.render()

    def on_flip(self, _=None):
        if self.sel:
            self.sel['flip'] = self.flip_var.get(); self.render()

    def on_rotate(self, _=None):
        if self.sel:
            self.sel['rot'] = int(self.rot_var.get()); self.render()

    def toggle_crop(self):
        if not self.sel:
            self.status.config(text="Select a prop on the canvas first."); return
        self.crop_mode = not self.crop_mode
        self.crop_start = None; self.crop_cur = None
        if self.crop_mode:
            self.erase_mode = False; self.erase_btn.config(bg=DROP, fg=TXT)
        self.crop_btn.config(bg=(ACC if self.crop_mode else DROP), fg=("white" if self.crop_mode else TXT))
        self.status.config(text="CROP: drag a box over the prop to keep only that part."
                           if self.crop_mode else "Crop off.")

    def toggle_erase(self):
        if not self.sel:
            self.status.config(text="Select a prop on the canvas first."); return
        self.erase_mode = not self.erase_mode
        if self.erase_mode:
            self.crop_mode = False; self.crop_btn.config(bg=DROP, fg=TXT)
        self.erase_btn.config(bg=(ACC if self.erase_mode else DROP), fg=("white" if self.erase_mode else TXT))
        self.status.config(text="ERASER: click/drag on the prop to rub parts away (size on the slider)."
                           if self.erase_mode else "Eraser off.")

    def reset_crop(self):
        if self.sel:
            self.sel['crop'] = (0.0, 0.0, 1.0, 1.0); self.render()
            self.status.config(text="Crop reset.")

    def _apply_crop(self):
        if not (self.sel and self.crop_start and self.crop_cur):
            return
        loc = self._ensure_loc(self.sel, 1.0); nh, nw = loc.shape
        X0f, Y0f = self.sel['cx'] - nw / 2, self.sel['cy'] - nh / 2
        (ax, ay), (bx, by) = self.crop_start, self.crop_cur
        fax, fay = self.c2f(ax, ay); fbx, fby = self.c2f(bx, by)
        lo_x, hi_x = sorted((fax, fbx)); lo_y, hi_y = sorted((fay, fby))
        if (hi_x - lo_x) * self._vz() < 4 or (hi_y - lo_y) * self._vz() < 4:
            return
        nl = max(0.0, min(1.0, (lo_x - X0f) / nw)); nr = max(0.0, min(1.0, (hi_x - X0f) / nw))
        nt = max(0.0, min(1.0, (lo_y - Y0f) / nh)); nb = max(0.0, min(1.0, (hi_y - Y0f) / nh))
        ol, ot, orr, ob = self.sel['crop']                       # intersect with existing crop
        self.sel['crop'] = (max(ol, nl), max(ot, nt), min(orr, nr), min(ob, nb))

    def reorder(self, d):
        if not self.sel:
            return
        i = self.instances.index(self.sel)
        j = max(0, min(len(self.instances) - 1, i + d))
        self.instances.insert(j, self.instances.pop(i)); self.render()

    def delete_sel(self):
        if self.sel and self.sel in self.instances:
            self.instances.remove(self.sel); self.select(None); self.render()

    # ---------- canvas drag ----------
    def _hit(self, px, py):
        fx, fy = self.c2f(px, py)
        for inst in reversed(self.instances):
            loc = self._ensure_loc(inst, 1.0); nh, nw = loc.shape
            X0f, Y0f = inst['cx'] - nw / 2, inst['cy'] - nh / 2
            lx, ly = int(fx - X0f), int(fy - Y0f)
            if 0 <= lx < nw and 0 <= ly < nh and loc[ly, lx] != 99:
                return inst
        return None

    def on_press(self, e):
        if self.erase_mode and self.sel:
            self.erase_at(e.x, e.y); self.render(); return
        if self.crop_mode and self.sel:
            self.crop_start = (e.x, e.y); self.crop_cur = (e.x, e.y); return
        inst = self._hit(e.x, e.y)
        if inst:
            self.select(inst)
            fx, fy = self.c2f(e.x, e.y)
            self.drag_off = (inst['cx'] - fx, inst['cy'] - fy)
        else:
            self.select(None); self.drag_off = None
        self.render()

    def on_drag(self, e):
        if self.erase_mode and self.sel:
            self.brush_pos = (e.x, e.y); self.erase_at(e.x, e.y); self.render(); return
        if self.crop_mode and self.crop_start:
            self.crop_cur = (e.x, e.y); self.render(); return
        if self.sel and self.drag_off:
            fx, fy = self.c2f(e.x, e.y)
            self.sel['cx'] = fx + self.drag_off[0]
            self.sel['cy'] = fy + self.drag_off[1]
            self.render()

    def on_motion(self, e):
        if self.erase_mode:
            r = self.brush_var.get()
            self.canvas.delete("brush")
            self.canvas.create_oval(e.x - r, e.y - r, e.x + r, e.y + r, outline="#e66", tags="brush")

    def on_release(self, e):
        if self.crop_mode and self.crop_start:
            self._apply_crop()
            self.crop_start = None; self.crop_cur = None
            self.crop_mode = False
            self.crop_btn.config(bg=DROP, fg=TXT)
            self.status.config(text="Cropped. (Reset crop to undo)"); self.render(); return
        self.drag_off = None

    # ---------- render ----------
    def render(self):
        locs = [self._ensure_loc(i, 1.0) for i in self.instances]
        target = composite(self.instances, 1.0, locs)        # full-res int map
        vz = self._vz()
        # visible full-res window (integer-aligned, with a 1px margin)
        ix0, iy0 = int(np.floor(self.view_ox)), int(np.floor(self.view_oy))
        iw, ih = int(np.ceil(VW / vz)) + 2, int(np.ceil(VH / vz)) + 2
        view = np.full((ih, iw), 99, np.int16)
        sx0, sy0 = max(0, ix0), max(0, iy0)
        sx1, sy1 = min(W, ix0 + iw), min(H, iy0 + ih)
        if sx1 > sx0 and sy1 > sy0:
            view[sy0 - iy0:sy1 - iy0, sx0 - ix0:sx1 - ix0] = target[sy0:sy1, sx0:sx1]
        big = Image.fromarray(shade(view)).resize((int(iw * vz), int(ih * vz)), Image.NEAREST)
        ox = int(round((self.view_ox - ix0) * vz)); oy = int(round((self.view_oy - iy0) * vz))
        crop = big.crop((ox, oy, ox + VW, oy + VH)).convert("RGB")
        self._canvas_img = ImageTk.PhotoImage(crop)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._canvas_img)
        if self.sel and self.sel in self.instances:
            loc = self._ensure_loc(self.sel, 1.0); nh, nw = loc.shape
            ax, ay = self.f2c(self.sel['cx'] - nw / 2, self.sel['cy'] - nh / 2)
            bx, by = self.f2c(self.sel['cx'] + nw / 2, self.sel['cy'] + nh / 2)
            self.canvas.create_rectangle(ax, ay, bx, by, outline=ACC, dash=(4, 2))
        if self.crop_mode and self.crop_start and self.crop_cur:
            (ax, ay), (bx, by) = self.crop_start, self.crop_cur
            self.canvas.create_rectangle(ax, ay, bx, by, outline="#e6c84a", width=2)
        self.zoom_lbl.config(text="%d%%" % int(self.zoom * 100))
        n = len(self.instances)
        if n and not self.drag_off:
            self.status.config(text="%d prop%s on canvas." % (n, "s" if n != 1 else ""))

    # ---------- bake ----------
    def bake(self):
        if not self.instances:
            self.status.config(text="Add at least one prop first."); return
        locs = [build_loc(i['prop'], i['scale'], i['depth'], 1.0, invert=i['invert'],
                          flip=i['flip'], rot=i['rot'], crop=i['crop'], erase=i['erase'])
                for i in self.instances]
        target = composite(self.instances, 1.0, locs)
        layers = []
        for L in range(4):
            pts = set(zip(*np.where(target == L)[::-1]))
            layers.append(C.bands_from_grid(pts))
        total = sum(sum(len(b) for b in L) for L in layers)
        if total == 0:
            self.status.config(text="Nothing solid to bake."); return
        name = self.name_var.get().strip() or "AAA_MyMap"
        out = C.encode_layers(C.template_bytes(), layers)
        open(name + '.wul', 'wb').write(out)
        msg = "✓ baked %s (%d nodes)" % (name, total)
        if total > 31000:
            msg += "  ⚠ heavy — may need fewer/smaller props"
        if self.deploy.get():
            try:
                C.deploy(name + '.wul'); msg += "  · deployed"
            except Exception as e:
                msg += "  · deploy failed: " + str(e)
        self.status.config(text=msg)


def selftest():
    """Run every style + library + bake in THIS (possibly frozen) runtime; write a report.
    Run with: WormsMapBuilder.exe --selftest  -> writes selftest_result.txt next to the exe."""
    import traceback, glob
    from PIL import Image, ImageDraw
    import wul_codec as C, propslib as P
    import image_to_map as I, make_character as CH, ink_relief as IK
    import maze_gen as MZ, make_trickshot as TS
    out = []
    def step(name, fn):
        try:
            r = fn(); out.append("PASS  %-18s %s" % (name, "" if r is None else "(%s)" % str(r)[:55]))
        except Exception:
            out.append("FAIL  %-18s\n%s" % (name, traceback.format_exc()))
    timg = os.path.join(APPDIR, "_selftest.png")
    im = Image.new("RGBA", (220, 200), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse((20, 20, 200, 180), fill=(200, 120, 40, 255), outline=(0, 0, 0, 255), width=8)
    d.ellipse((90, 80, 130, 120), fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=4)
    im.save(timg)
    step("template_bytes", lambda: len(C.template_bytes()))
    step("Painting", lambda: I.convert_relief(timg, "_st_r.wul", name="_st_r", deploy=False, blur=0, clean_k=0))
    step("Painting+inv", lambda: I.convert_relief(timg, "_st_ri.wul", name="_st_ri", deploy=False, blur=0, clean_k=0, invert=True))
    step("Cartoon", lambda: CH.main(timg, "_st_c", deploy=False))
    step("Cartoon+inv", lambda: CH.main(timg, "_st_ci", deploy=False, invert=True))
    step("Detailed", lambda: IK.main(timg, "_st_d", deploy=False))
    step("Detailed+inv", lambda: IK.main(timg, "_st_di", deploy=False, invert=True))
    step("Fill", lambda: I.convert(timg, "_st_f.wul", name="_st_f", fill=True, deploy=False))
    step("Fill+inv", lambda: I.convert(timg, "_st_fi.wul", name="_st_fi", fill=True, invert=True, deploy=False))
    step("Background", lambda: I.convert_background(timg, "_st_b.wul", name="_st_b", deploy=False))
    step("Background+inv", lambda: I.convert_background(timg, "_st_bi.wul", name="_st_bi", deploy=False, invert=True))
    step("Maze", lambda: MZ.gen(corridor=20, wall=20, seed=1, deploy=False, name="_st_m"))
    step("TrickShot", lambda: TS.main(deploy=False, name="_st_t"))
    step("save_prop", lambda: P.save_prop_from_wul("_st_c.wul", "_st_prop",
         meta={"style": "Cartoon / Character", "src": timg, "invert": False, "scale": 1.0}))
    step("load_props", lambda: len(P.load_props()))
    def bake():
        pr = [p for p in P.load_props() if p["name"].startswith("_st_prop")][0]
        loc = build_loc(pr, 1.0, 0, 1.0)
        tgt = composite([{"prop": pr, "cx": W / 2, "cy": H / 2}], 1.0, [loc])
        layers = [C.bands_from_grid(set(zip(*np.where(tgt == L)[::-1]))) for L in range(4)]
        b = C.encode_layers(C.template_bytes(), layers); open("_st_bake.wul", "wb").write(b); return len(b)
    step("bake", bake)
    step("find_game_dir", lambda: C.find_game_dir() or "NOT FOUND (ok if game not installed)")
    try: P.delete_prop("_st_prop")
    except Exception: pass
    for pat in ("_st_*", "_selftest.png"):
        for f in glob.glob(os.path.join(APPDIR, pat)):
            try: os.remove(f)
            except Exception: pass
    report = "FROZEN=%s\nAPPDIR=%s\n\n%s\n" % (getattr(sys, "frozen", False), APPDIR, "\n".join(out))
    open(os.path.join(APPDIR, "selftest_result.txt"), "w", encoding="utf-8").write(report)


def main():
    if "--selftest" in sys.argv:
        selftest(); return
    root = tk.Tk()
    Builder(root)
    root.mainloop()


if __name__ == "__main__":
    main()
