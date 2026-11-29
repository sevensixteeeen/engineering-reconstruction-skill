# 11 Video renders from the CAD (optional)

## Pipeline

1. Export meshes from the CAD (STL per part, the exports stage already does it) or write a scene function that places
   the moving parts per frame from the SAME kinematics module the interference check uses.
2. Render off-screen with PyVista (VTK), one plotter per clip, every mesh added once; per frame only transforms or
   points change.
3. Stream frames straight to the encoder (H.264, yuv420p, frame size divisible by 8) - nothing held in memory.
4. **Preview first** (640x360, 15 fps, FXAA, `--preview`) into a git-ignored folder; get it approved.
5. Then the final clip (1080p, 30 fps, supersampling) - one at a time, from the user's terminal for long sets.

```
python tools/render_video.py --stl-dir 14_EXPORTS_STL_3MF --out 09_ANIMATIONS/preview/turntable.mp4 --preview --seconds 4
python tools/render_video.py --stl-dir 14_EXPORTS_STL_3MF --out 09_ANIMATIONS/video_1080p/turntable.mp4 --seconds 12
python tools/render_video.py --scene mypkg.video:scene --out 09_ANIMATIONS/preview/cycle.mp4 --preview
```

`render_video.py` is a starting point (turntable, or a scene function `scene(frame, n_frames) -> [(name, mesh, colour)]`);
keep presentation videos separate from the engineering renders so a video tweak never changes report figures.

## Practical notes

- One colour per sub-system, used consistently in every clip; highlights in one accent colour.
- Supersampling costs GPU memory: on an integrated GPU one 2x-size render with ambient occlusion and depth peeling needed
  about 1 GB of shared memory. If a render fails or comes out black, use FXAA or render k x k jittered frames at output
  size and average them.
- Translucent parts need depth peeling. In VTK 9.x screen-space ambient occlusion does not mix with translucency (colour
  garbage in the translucent parts): use SSAO only in clips without translucent parts.
- Check free RAM first (a 1080p set of a large assembly needed about 3 GB) and expect tens of minutes for a set.
- Render tessellation: coarse for previews, finer for round parts in the final (silhouettes); many small parts stay coarse.

## Case study (worked example: the W16 reconstruction)

Seven clips (turntable, push-in, exploded view, cutaway, valve-train close-up, cylinder rows, sequential turbocharging)
were rendered as previews, approved as they were, then rendered at 1080p / 30 fps with 2x2 supersampling - about 20 min
and 3 GB of free RAM for the set. The SSAO / translucency conflict was found on a 1080p test and the presets changed so the
translucent clips render without SSAO.
