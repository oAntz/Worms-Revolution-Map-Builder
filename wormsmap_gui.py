"""
Worms Revolution Map Builder — Studio: drag an image in, pick a style, get a playable Worms Revolution map.

Run it:  pythonw wormsmap_gui.py        (no console window)
   or:   python  wormsmap_gui.py

Drop an image onto the big box (or click it to browse), choose a style on the left,
hit GENERATE. With "Deploy to game" checked it copies straight into the game's
UserLandscapes so it shows up in the custom-map list as AAA_<name>.
"""
import os, sys, io, threading, traceback, contextlib, glob, subprocess, shutil

# run from a writable folder; read bundled assets from the PyInstaller bundle when frozen
if getattr(sys, 'frozen', False):
    HERE = os.path.dirname(sys.executable)
    BUNDLE = sys._MEIPASS
else:
    HERE = BUNDLE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, BUNDLE)
if not os.path.exists(os.path.join(HERE, 'blank.wul')) and os.path.exists(os.path.join(BUNDLE, 'blank.wul')):
    shutil.copy(os.path.join(BUNDLE, 'blank.wul'), os.path.join(HERE, 'blank.wul'))

import tkinter as tk
from tkinter import ttk, filedialog
from PIL import Image, ImageTk

# optional drag-and-drop
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND = True
except Exception:
    DND = False

# our generators
import wul_codec as C
import propslib as P
import image_to_map as I
import make_character as CH
import ink_relief as IK
import maze_gen as MZ
import make_trickshot as TS

BG   = "#1b1f24"
PANE = "#23282f"
ACC  = "#3ba35a"
ACC2 = "#2c7d44"
TXT  = "#e6e6e6"
SUB  = "#9aa3ad"
DROP = "#2a3038"

# ---- styles: (label, blurb, needs_image, generator(image_path, name, opts)) ----
def gen_relief(path, name, o):
    # PROVEN painting/portrait mode — full detail (blur=0, clean_k=0). zoom = map size.
    I.convert_relief(path, name + ".wul", name=name, deploy=o["deploy"],
                     invert=o["invert"], blur=0, clean_k=0, margin=8, zoom=o["scale"])

def gen_character(path, name, o):
    CH.main(path, name, deploy=o["deploy"], target_h=int(min(766, 768 * o["scale"])),
            invert=o["invert"])

def gen_detail(path, name, o):
    # DRAGON-EYE / ink-relief: solid raised subject, detail carved into depth by thickness,
    # organic background depth showing through the holes. Best for highly detailed images.
    IK.main(path, name, deploy=o["deploy"], invert=o["invert"], scale=o["scale"])

def gen_fill(path, name, o):
    I.convert(path, name + ".wul", name=name, fill=True, margin=max(2, int(40 - 30 * o["scale"])),
              invert=o["invert"], deploy=o["deploy"])

def gen_background(path, name, o):
    # image becomes a depth-shaded BACKDROP (layers 1-3); foreground empty to sculpt on
    I.convert_background(path, name + ".wul", name=name, deploy=o["deploy"],
                         invert=o["invert"], zoom=o["scale"])

def gen_maze(path, name, o):
    import random
    MZ.gen(corridor=20, wall=20, seed=random.randint(1, 10**9), deploy=o["deploy"], name=name)

def gen_trickshot(path, name, o):
    TS.main(deploy=o["deploy"], name=name)

STYLES = [
    ("Painting / Portrait", "Photos & paintings (Mona Lisa). Full tonal detail.", True,  gen_relief,    "AAA_Portrait"),
    ("Cartoon / Character", "Bold-outline art (Mario, Cuphead). Solid + relief.", True,  gen_character, "AAA_Character"),
    ("Dragon-Eye / Detailed", "Intricate art (scales, fur, eyes). Carved relief + depth.", True, gen_detail, "AAA_Detailed"),
    ("Fill Silhouette",     "Solid filled shape — you add detail in-editor.",     True,  gen_fill,      "AAA_Shape"),
    ("Background Art",      "Image as a 3D backdrop; empty floor to sculpt on.",  True,  gen_background,"AAA_Backdrop"),
    ("Maze (random)",       "Procedural worm-perfect maze. No image needed.",     False, gen_maze,      "AAA_Maze"),
    ("Trick-Shot Arena",    "Open arena for airstrikes & trick shots.",           False, gen_trickshot, "AAA_TrickShot"),
]


class App:
    def __init__(self, root):
        self.root = root
        self.image_path = None
        self.style_idx = tk.IntVar(value=0)
        self.invert = tk.BooleanVar(value=False)
        self.deploy = tk.BooleanVar(value=True)
        self.scale = tk.DoubleVar(value=1.0)
        self.name_var = tk.StringVar(value=STYLES[0][4])
        self._in_thumb = None
        self._out_thumb = None
        self.last_wul = None
        self._build()
        self._refresh_style()

    # ---------- UI ----------
    def _build(self):
        r = self.root
        r.title("Worms Revolution Map Builder — Studio")
        r.configure(bg=BG)
        r.geometry("980x620")
        r.minsize(900, 560)

        head = tk.Label(r, text="Worms Revolution Map Builder — Studio", bg=BG, fg=TXT,
                        font=("Segoe UI Semibold", 20))
        head.pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(r, text="Drop an image, pick a style, make a playable map.",
                 bg=BG, fg=SUB, font=("Segoe UI", 10)).pack(anchor="w", padx=18)

        body = tk.Frame(r, bg=BG); body.pack(fill="both", expand=True, padx=14, pady=12)

        # left: styles + options
        left = tk.Frame(body, bg=PANE); left.pack(side="left", fill="y", padx=(0, 12))
        tk.Label(left, text="STYLE", bg=PANE, fg=SUB,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=14, pady=(14, 4))
        for i, (lbl, blurb, _ni, _fn, _dn) in enumerate(STYLES):
            f = tk.Frame(left, bg=PANE)
            f.pack(fill="x", padx=10, pady=2)
            rb = tk.Radiobutton(f, text=lbl, value=i, variable=self.style_idx,
                                command=self._refresh_style, bg=PANE, fg=TXT,
                                selectcolor=PANE, activebackground=PANE,
                                activeforeground=ACC, font=("Segoe UI", 11),
                                anchor="w")
            rb.pack(fill="x")
            tk.Label(f, text=blurb, bg=PANE, fg=SUB, font=("Segoe UI", 8),
                     wraplength=240, justify="left").pack(anchor="w", padx=22)

        opt = tk.Frame(left, bg=PANE); opt.pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(opt, text="MAP NAME", bg=PANE, fg=SUB,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Entry(opt, textvariable=self.name_var, bg=DROP, fg=TXT,
                 insertbackground=TXT, relief="flat",
                 font=("Segoe UI", 11)).pack(fill="x", pady=(2, 8), ipady=4)
        self.cb_invert = tk.Checkbutton(opt, text="Invert (swap land / air)",
                 variable=self.invert, bg=PANE, fg=TXT, selectcolor=DROP,
                 activebackground=PANE, activeforeground=TXT, font=("Segoe UI", 10))
        self.cb_invert.pack(anchor="w")
        tk.Label(opt, text="MAP SIZE  (fit ◂ ▸ fill / crop)", bg=PANE, fg=SUB,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", pady=(8, 0))
        tk.Scale(opt, from_=0.6, to=1.7, resolution=0.05, orient="horizontal",
                 variable=self.scale, bg=PANE, fg=TXT, troughcolor=DROP,
                 highlightthickness=0, relief="flat", font=("Segoe UI", 8),
                 activebackground=ACC).pack(fill="x")
        tk.Checkbutton(opt, text="Deploy to game", variable=self.deploy,
                 bg=PANE, fg=TXT, selectcolor=DROP, activebackground=PANE,
                 activeforeground=TXT, font=("Segoe UI", 10)).pack(anchor="w")

        self.gen_btn = tk.Button(left, text="GENERATE  ▸", command=self._on_generate,
                 bg=ACC, fg="white", activebackground=ACC2, activeforeground="white",
                 relief="flat", font=("Segoe UI Semibold", 13), cursor="hand2")
        self.gen_btn.pack(fill="x", padx=14, pady=(6, 4), ipady=8)

        self.dep_btn = tk.Button(left, text="Deploy last map to game",
                 command=self._on_deploy, bg=DROP, fg=TXT, activebackground=PANE,
                 activeforeground=ACC, relief="flat", font=("Segoe UI", 10),
                 cursor="hand2", state="disabled")
        self.dep_btn.pack(fill="x", padx=14, pady=(0, 4), ipady=4)

        self.lib_btn = tk.Button(left, text="★  Save to Library",
                 command=self._on_save_lib, bg=DROP, fg=TXT, activebackground=PANE,
                 activeforeground=ACC, relief="flat", font=("Segoe UI", 10),
                 cursor="hand2", state="disabled")
        self.lib_btn.pack(fill="x", padx=14, pady=(0, 4), ipady=4)

        tk.Button(left, text="🧱  Open Map Builder", command=self._on_open_builder,
                 bg=DROP, fg=TXT, activebackground=PANE, activeforeground=ACC,
                 relief="flat", font=("Segoe UI", 10), cursor="hand2").pack(
                 fill="x", padx=14, pady=(0, 14), ipady=4)

        # right: drop zone + preview
        right = tk.Frame(body, bg=BG); right.pack(side="left", fill="both", expand=True)

        self.drop = tk.Label(right, text="\n\n  Drop an image here\n  (or click to browse)\n\n",
                 bg=DROP, fg=SUB, font=("Segoe UI", 12), bd=2, relief="ridge")
        self.drop.pack(fill="both", expand=True)
        self.drop.bind("<Button-1>", lambda e: self._browse())
        if DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self._on_drop)

        self.status = tk.Label(right, text="Ready.", bg=BG, fg=SUB,
                 anchor="w", font=("Segoe UI", 10))
        self.status.pack(fill="x", pady=(8, 0))

    # ---------- behaviour ----------
    def _refresh_style(self):
        idx = self.style_idx.get()
        needs_img = STYLES[idx][2]
        # default name follows the style unless the user typed something custom
        cur = self.name_var.get()
        if cur in [s[4] for s in STYLES] or not cur.strip():
            self.name_var.set(STYLES[idx][4])
        if needs_img:
            self.drop.config(state="normal")
            self.cb_invert.config(state="normal")
            if self.image_path:
                self.status.config(text=os.path.basename(self.image_path))
            else:
                self.status.config(text="Drop an image to use this style.")
        else:
            self.cb_invert.config(state="disabled")
            self.status.config(text="No image needed — just hit GENERATE.")

    def _browse(self):
        if not STYLES[self.style_idx.get()][2]:
            return
        p = filedialog.askopenfilename(
            title="Choose an image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("All", "*.*")])
        if p:
            self._set_image(p)

    def _on_drop(self, event):
        data = event.data.strip()
        if data.startswith("{") and data.endswith("}"):
            data = data[1:-1]
        # first path only
        path = data.split("} {")[0].strip("{}")
        self._set_image(path)

    def _set_image(self, path):
        if not os.path.isfile(path):
            self.status.config(text="Not a file: " + path); return
        self.image_path = path
        # auto-name from the file if the name is still a default
        if self.name_var.get() in [s[4] for s in STYLES]:
            stem = os.path.splitext(os.path.basename(path))[0]
            stem = "".join(c for c in stem if c.isalnum() or c in " _-").strip().replace(" ", "_")
            self.name_var.set("AAA_" + (stem or "Map"))
        try:
            im = Image.open(path).convert("RGB")
            im.thumbnail((430, 360))
            self._in_thumb = ImageTk.PhotoImage(im)
            self.drop.config(image=self._in_thumb, text="")
        except Exception as e:
            self.drop.config(image="", text="\n\nCan't preview this image\n\n")
        self.status.config(text=os.path.basename(path))

    def _on_generate(self):
        idx = self.style_idx.get()
        lbl, _bl, needs_img, fn, _dn = STYLES[idx]
        name = self.name_var.get().strip() or "AAA_Map"
        if needs_img and not self.image_path:
            self.status.config(text="Drop an image first."); return
        opts = {"invert": self.invert.get(), "deploy": self.deploy.get(),
                "scale": self.scale.get(), "seed": 7}
        self.gen_btn.config(state="disabled", text="WORKING…")
        self.status.config(text="Generating " + name + " …")
        threading.Thread(target=self._work, args=(fn, name, opts), daemon=True).start()

    def _on_deploy(self):
        if not self.last_wul or not os.path.isfile(self.last_wul):
            self.status.config(text="Generate a map first."); return
        try:
            dest = C.deploy(self.last_wul)
            self.status.config(text="✓ deployed " + os.path.basename(self.last_wul) + "  ->  game")
        except Exception as e:
            self.status.config(text="Deploy failed: " + str(e))

    def _on_save_lib(self):
        if not self.last_wul or not os.path.isfile(self.last_wul):
            self.status.config(text="Generate a map first."); return
        try:
            name = os.path.splitext(os.path.basename(self.last_wul))[0]
            idx = self.style_idx.get()
            meta = {"style": STYLES[idx][0], "src": self.image_path or "",
                    "invert": self.invert.get(), "scale": self.scale.get()}
            P.save_prop_from_wul(self.last_wul, name, meta=meta)
            self.status.config(text="★ saved '" + name + "' to Library (use it in the Map Builder)")
        except Exception as e:
            self.status.config(text="Save failed: " + str(e))

    def _on_open_builder(self):
        try:
            if getattr(sys, "frozen", False):
                exe = os.path.join(HERE, "WormsMapBuilder.exe")
                if os.path.exists(exe):
                    subprocess.Popen([exe])
                else:
                    self.status.config(text="Put WormsMapBuilder.exe next to this app to use the builder.")
                    return
            else:
                subprocess.Popen([sys.executable, os.path.join(HERE, "wormsmap_builder.py")])
            self.status.config(text="Opened the Map Builder window.")
        except Exception as e:
            self.status.config(text="Couldn't open builder: " + str(e))

    def _work(self, fn, name, opts):
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                fn(self.image_path, name, opts)
            last = [l for l in buf.getvalue().splitlines() if l.strip()]
            msg = last[-1] if last else "done"
            self.root.after(0, self._done, name, msg, None)
        except Exception:
            self.root.after(0, self._done, name, None, traceback.format_exc())

    def _done(self, name, msg, err):
        self.gen_btn.config(state="normal", text="GENERATE  ▸")
        if err:
            self.status.config(text="ERROR (see below)")
            print(err)
            return
        # remember the generated .wul so the Deploy button can push it without regenerating
        if os.path.isfile(name + ".wul"):
            self.last_wul = name + ".wul"
            self.dep_btn.config(state="normal", text="Deploy “" + name + "” to game")
            self.lib_btn.config(state="normal")
        # show the generated preview (modules use either '.preview.png' or '_preview.png')
        cands = [name + ".preview.png", name + "_preview.png"]
        cands = [c for c in cands if os.path.isfile(c)]
        if cands:
            cands.sort(key=os.path.getmtime, reverse=True)
            try:
                im = Image.open(cands[0]).convert("RGB")
                im.thumbnail((430, 380))
                self._out_thumb = ImageTk.PhotoImage(im)
                self.drop.config(image=self._out_thumb, text="")
            except Exception:
                pass
        dep = "  ·  deployed to game" if self.deploy.get() else "  ·  saved (not deployed)"
        self.status.config(text="✓ " + name + dep + "   [" + (msg or "") + "]")


def main():
    root = TkinterDnD.Tk() if DND else tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
