# Worms Revolution Map Builder

**Turn a sketch, photo, or transparent PNG into terrain for Worms Revolution.** Generate a single map in Studio, or combine islands, tunnels, and scenery in Builder. Both apps write native `.wul` files for the game's custom map list.

[![Download for Windows x64](https://img.shields.io/badge/Download_for_Windows_x64-v1.0.0-238636?style=for-the-badge)](https://github.com/oAntz/Worms-Revolution-Map-Builder/releases/download/v1.0.0/Worms-Revolution-Map-Builder-Windows-x64.zip)

**121 MB ZIP · No Python required** · [Release notes and checksum](https://github.com/oAntz/Worms-Revolution-Map-Builder/releases/tag/v1.0.0) · **7 generators** · **4 terrain layers** · [MIT license](LICENSE)

[Install](#install) · [Make your first map](#make-your-first-map) · [Map gallery](#map-gallery) · [Choose a style](#choose-a-style) · [Build a scene](#build-a-scene) · [Troubleshooting](#troubleshooting) · [Development](#development)

![Worms Revolution Map Builder showing the prop library, a selected dog silhouette on the canvas, scale and depth controls, and the Bake button](docs/images/builder.png)

**Inside Builder:** Pick a prop on the left, position it on the canvas, then set its scale and depth on the right. **Bake** writes the finished map.

| Start with | Best for | What you get |
| --- | --- | --- |
| **[Studio](wormsmap_gui.py)** | Trying different treatments of one image | Drag-and-drop input, size and invert controls, a generated preview, and the option to save a reusable prop |
| **[Builder](wormsmap_builder.py)** | Designing a complete level | A prop library, a zoomable 1536 × 768 canvas, and a **Bake** button that combines everything into one map |

A **prop** is a piece of map geometry you can place more than once. A single drawing can become a playable island in front and a smaller, mirrored silhouette in the distance. The game supplies the terrain textures; the original picture is not pasted onto the level.

## Install

### Windows x64

1. [Download the Windows ZIP](https://github.com/oAntz/Worms-Revolution-Map-Builder/releases/download/v1.0.0/Worms-Revolution-Map-Builder-Windows-x64.zip). The **Code → Download ZIP** option contains source files, not the apps.
2. Right-click the ZIP and choose **Extract All**. Pick a writable folder and keep both apps together.
3. Double-click **WormsMapStudio.exe** to [make your first map](#make-your-first-map) or **WormsMapBuilder.exe** to [build a scene](#build-a-scene).

You can generate and preview maps without the game. To play them, use the Steam version of **Worms Revolution**.

### Run from source (optional)

Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk and the Python launcher.

Download **Code → Download ZIP** and extract it to a writable folder, or clone this repo. Open PowerShell in the folder containing `requirements.txt`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe wormsmap_builder.py
```

For Studio, run this instead of the last line:

```powershell
.\.venv\Scripts\python.exe wormsmap_gui.py
```

Keep `blank.wul` beside the scripts. It's an empty four-layer template, not a sample level. See [Development](#development) to build the executables yourself.

## Make your first map

Try this without any artwork:

1. Open **Studio** and select **Maze (random)**. Each run creates a new layout.
2. Enter a name such as `AAA_FirstMaze` without the `.wul` extension. Uncheck **Deploy to game** to try a local export first.
3. Click **Generate**. Inspect the preview, then click **Deploy last map to game** when you like the layout.
4. Open the custom map list in Worms Revolution. The `AAA_` prefix helps the map sort near the top.

> **Before exporting:** Use a new name for each version. Generating, baking, or deploying with a name you've already used can replace the earlier `.wul`. Keep backups of maps you've edited in the game. Don't name a map `blank`.

## Map gallery

These screenshots show custom maps in Worms Revolution, from the game's map editor to a live match. The examples aren't bundled as editable props or levels.

![Worms with team health markers on character-shaped terrain above lava](docs/images/lava-match.webp)

**In play:** The character outlines form ledges above the lava. The lettering sits behind the action.

### Mazes and optical patterns

| Right-angle corridors | Nested rectangles |
| :---: | :---: |
| ![Rectangular maze with tight turns and branching corridors](docs/images/corridor-maze.webp) | ![Concentric walls forming a tunnel-like illusion](docs/images/nested-maze.webp) |
| **Spiral** | **Silhouette** |
| ![Curved bands of small platforms spiraling toward the center](docs/images/spiral.webp) | ![Round silhouette with a jagged opening and a long zigzag tail](docs/images/zigzag-tail.webp) |

### Fine detail and relief

| Patterned eye | Dragon scales |
| :---: | :---: |
| ![An eye surrounded by rings of diamonds and scales](docs/images/patterned-eye.webp) | ![Close-up of a dragon eye with raised ridges and recessed scales](docs/images/dragon-eye.webp) |
| **Portrait** | **Anatomical detail** |
| ![Mona Lisa rendered in stepped green terrain](docs/images/mona-lisa.webp) | ![Cross section of a brain with winding internal contours](docs/images/brain.webp) |

![Coiled cobra with a raised head and individual scales visible along the body](docs/images/cobra.webp)

**Coiled cobra:** The outline defines the body while smaller changes in depth bring out the scales.

### Composing a scene

| Three eyes | Repeated portraits |
| :---: | :---: |
| ![A square eye motif flanked by two dragon eyes](docs/images/three-eyes.webp) | ![Four copies of a portrait arranged side by side with different shading](docs/images/portraits.webp) |
| **Two figures** | **Expanded scene** |
| ![Two cartoon figures facing one another](docs/images/cartoon-pair.webp) | ![The same pair alongside a larger seated figure](docs/images/cartoon-scene.webp) |

![Gold castle towers and flags in front of a much larger dark stone structure](docs/images/castle.webp)

**Foreground and scenery:** The bright castle towers stand out against the darker structure behind them. [Build a scene](#build-a-scene) walks through separating playable terrain from scenery.

## Choose a style

For image styles, drop a file into Studio or click the input panel to browse. The picker accepts PNG, JPEG, BMP, GIF, and WebP. Use **Map size** to adjust framing. **Invert** changes the land mask or reverses the relief, depending on the style.

| Style | Try it with | How it shapes the map |
| --- | --- | --- |
| **Painting / Portrait** | A photo with distinct light and shadow | Translates brightness into stepped depth across the terrain layers. |
| **Cartoon / Character** | A drawing with bold, closed outlines | Builds a solid subject with recessed interior details. |
| **Dragon-Eye / Detailed** | Fine line work, scales, fur, or transparent PNGs | Uses transparency or image contrast to separate the subject and carve detail. |
| **Fill Silhouette** | A skyline or island outline | Fills enclosed holes to make a solid shape you can carve later. |
| **Background Art** | Distant mountains or a cityscape | Uses only layers 1–3, leaving the playable foreground empty. |
| **Maze (random)** | No image | Generates a network of corridors with 20-pixel passages and walls in the apps. |
| **Trick-Shot Arena** | No image | Places separated platforms with open space for long shots. |

## Build a scene

**Example: a skyline behind two floating islands.**

1. In Builder, choose **＋ New prop**. Pick a skyline image, select **Background Art**, give it a name, and click **Generate**. Click its library thumbnail to place it.
2. Create another prop using **Fill Silhouette** and an island outline. Click its thumbnail twice. Drag the islands apart, flip one, and resize it. Leave both at **Depth 0** so worms can stand on them.
3. Zoom in and use **Eraser** to cut a tunnel. Zoom back out to check the gap between the islands.
4. Give the finished map a new name and click **Bake**. Leave **Deploy** unchecked for a local file, or check it to copy the map into the game as well.

You can also use **Save to Library → Open Map Builder** in Studio. Duplicate prop names get numbered suffixes such as `_2`. The library saves individual props, not an editable copy of the canvas layout.

| Control | Action |
| --- | --- |
| Drag / mouse wheel / right-drag | Move a prop / zoom / pan. **Reset view** returns to the whole board. |
| Scale, Rotate, Flip | Resize, turn, or mirror a selected prop. |
| Crop / Reset crop | Drag a box around the part to keep, or restore the crop. |
| Eraser / Eraser size | Remove terrain from a placed copy without changing the saved prop. |
| Depth | Shift a prop toward the background. Layer **0** is playable; **1**, **2**, and **3** are progressively deeper scenery. |

At each overlapping pixel, the nearest occupied layer wins. Moving a background-only prop to depth 0 doesn't turn it into a platform. Add a foreground prop for that.

## Troubleshooting

- **Map not in the game?** The app checks Steam's registry entries, common install locations, and library folders. If detection or copying fails, copy your exported `.wul` manually to `steamapps\common\WormsRevolution\UserLandscapes\` in the correct Steam library.
- **Image looks solid or empty?** Try a transparent PNG, stronger contrast, or **Invert**. For a silhouette with holes, use the CLI example below with `fill=0`.
- **Heavy map warning?** Builder warns above 31,000 total terrain spans. Simplify busy artwork, shrink props, or remove fine detail. Check the result in-game before sharing.
- **Where are my files?** Maps and generated previews live beside the scripts or executables. `library/` contains compressed masks and recipe files that may include local image paths. Share the baked `.wul`, not your entire working folder.

## Development

### Generate from the command line

From the same folder, convert a transparent PNG while preserving interior holes:

```powershell
.\.venv\Scripts\python.exe image_to_map.py island.png AAA_Island.wul mode=alpha fill=0 margin=40
```

This writes `AAA_Island.wul` and `AAA_Island.preview.png` locally. Use `mode=dark` for dark ink on white, or `mode=light` for the reverse. Add `deploy=1` to copy the result to the game.

### How it works

- [Studio's style table](wormsmap_gui.py) connects both interfaces to the [image converters](image_to_map.py), [outline](make_character.py) and [detail](ink_relief.py) generators, [maze](maze_gen.py), and [arena](make_trickshot.py).
- [The prop library](propslib.py) crops four boolean masks to their shared bounds. [Builder](wormsmap_builder.py) transforms those masks and resolves overlaps at full resolution when baking.
- [The codec](wul_codec.py) stores solid vertical intervals for each of 1,536 columns. Gaps become tunnels. Four layer chunks describe the playable surface and the three background planes.

### Test and build Windows executables

Run the built-in smoke test in a temporary folder. It checks all seven generators, library storage, and baking without touching your own maps or props. Game detection is optional. This does not test gameplay.

```powershell
.\.venv\Scripts\python.exe -m unittest test_release
```

To package both apps, run these commands on Windows after installing the requirements:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.19.0
.\.venv\Scripts\python.exe -m PyInstaller WormsMapBuilder.spec
.\.venv\Scripts\python.exe -m PyInstaller WormsMapStudio.spec
```

Keep `dist\WormsMapBuilder.exe` and `dist\WormsMapStudio.exe` together in a writable folder so Studio can launch Builder.

### Contributing

[Open an issue](https://github.com/oAntz/Worms-Revolution-Map-Builder/issues) with your Windows and Python versions, style, settings, and steps to reproduce. Remove local paths from logs. For generator changes, include a small input you can share and describe how the preview changes.

## License

Worms Revolution Map Builder is available under the [MIT License](LICENSE). This is an unofficial community tool, not affiliated with or endorsed by Team17. The license does not grant rights to the game or third-party artwork.
