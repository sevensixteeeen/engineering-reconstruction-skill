"""Optional: presentation video of the CAD with PyVista (VTK off-screen), frames streamed straight to an H.264 encoder.
Always render the preview first (small, fast, draft quality), get it approved, then render the final 1080p clip.

Input: a folder of STL files (one per part; the file name is the part name) - export them from the CAD first - or a
Python function returning [(name, pyvista.PolyData, colour)] for animated scenes (--scene module:function; the function
gets the frame index and the frame count, so moving parts can be placed per frame).

    python tools/render_video.py --stl-dir 14_EXPORTS_MESH --out 09_ANIMATIONS/preview/turntable.mp4 --preview
    python tools/render_video.py --stl-dir 14_EXPORTS_MESH --out 09_ANIMATIONS/video_1080p/turntable.mp4 --seconds 12

Needs pyvista and imageio-ffmpeg (pip install pyvista imageio imageio-ffmpeg).  Notes from practice:
  - nothing is held in memory: each frame is written as it is rendered;
  - supersampling (ssaa) costs GPU memory; on an integrated GPU a single 2x-size render with SSAO + depth peeling needed
    ~1 GB of shared memory - if the render fails or comes out black, use --aa fxaa;
  - translucent parts need depth peeling; screen-space ambient occlusion and translucency do not mix in VTK 9.x (colour
    garbage in the translucent parts) - keep SSAO for opaque clips only;
  - check free RAM first (a 1080p clip of a large assembly needed ~3 GB) and run it from your own terminal.
"""
from __future__ import annotations

import argparse
import importlib
import math
import os
import sys
import time

SIZES = {"preview": (640, 360), "720p": (1280, 720), "1080p": (1920, 1080)}
PALETTE = ["#8f9aa6", "#c9a227", "#4f7cac", "#b5523b", "#6a9e5b", "#7d5ba6", "#c47f2c", "#3f8f8f"]


def load_stl_scene(folder):
    import pyvista as pv
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".stl"))
    if not files:
        sys.exit(f"no STL files in {folder}")
    return [(os.path.splitext(f)[0], pv.read(os.path.join(folder, f)), PALETTE[i % len(PALETTE)]) for i, f in enumerate(files)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--stl-dir")
    src.add_argument("--scene", help="module:function returning [(name, mesh, colour)] for (frame, n_frames)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", action="store_true", help="640x360, 15 fps, fxaa")
    ap.add_argument("--size", default="1080p", help="preview | 720p | 1080p | WxH")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--turns", type=float, default=1.0, help="camera turns about the vertical axis")
    ap.add_argument("--elevation", type=float, default=20.0, help="camera elevation, deg")
    ap.add_argument("--aa", choices=["ssaa", "fxaa", "msaa", "none"], default="ssaa")
    ap.add_argument("--background", nargs=2, default=["#f4f5f7", "#c9ced6"], help="top / bottom gradient")
    a = ap.parse_args()
    import pyvista as pv

    if a.preview:
        a.size, a.fps, a.aa = "preview", 15, "fxaa"
    w, h = SIZES.get(a.size) or tuple(int(x) for x in a.size.lower().split("x"))
    n = max(2, int(round(a.seconds * a.fps)))
    scene_fn = None
    if a.scene:
        mod, fn = a.scene.split(":")
        sys.path.insert(0, os.path.abspath("src"))
        scene_fn = getattr(importlib.import_module(mod), fn)
        parts = scene_fn(0, n)
    else:
        parts = load_stl_scene(a.stl_dir)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)

    pl = pv.Plotter(off_screen=True, window_size=(w, h))
    pl.set_background(a.background[1], top=a.background[0])
    actors = {name: pl.add_mesh(mesh, color=col, smooth_shading=True, specular=0.3) for name, mesh, col in parts}
    if a.aa != "none":
        pl.enable_anti_aliasing(a.aa)
    pl.camera_position = "iso"
    pl.reset_camera()
    pl.camera.elevation = a.elevation
    pl.camera.zoom(1.1)
    pl.open_movie(a.out, framerate=a.fps, quality=8, macro_block_size=8)
    t0 = time.time()
    step = 360.0 * a.turns / n
    for k in range(n):
        if scene_fn is not None and k:
            for name, mesh, col in scene_fn(k, n):
                if name in actors:
                    actors[name].mapper.dataset.copy_from(mesh)
        pl.camera.azimuth = k * step
        pl.write_frame()
        if k % max(1, n // 10) == 0:
            print(f"  frame {k + 1}/{n}  {time.time() - t0:.0f} s", flush=True)
    pl.close()
    print(f"wrote {a.out}: {w}x{h}, {a.fps} fps, {n} frames, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
