"""Build one SmartPot system in Blender and render its stills, drawing views and video.

Usage (from docs/hardware):
    blender -b --factory-startup -P blender/build.py -- --system nft --save --stills --plan --video
"""

import argparse
import math
import os
import shutil
import subprocess
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from smartpot_hw import geo, mat, spec, stage, systems  # noqa: E402

ROOT = os.path.dirname(HERE)
SCALES = (10, 20, 25, 50)


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=sorted(systems.BUILDERS))
    ap.add_argument("--crops", default="", help="Comma-separated subset of the system crops")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--video", action="store_true")
    ap.add_argument("--samples", type=int, default=256)
    ap.add_argument("--res", default="1440x1800")
    ap.add_argument("--video-frames", type=int, default=240)
    ap.add_argument("--video-res", default="1280x720")
    ap.add_argument("--quick", action="store_true", help="Small, fast renders for checking the scene")
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    return ap.parse_args(argv)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)


def show(build, crop):
    """Deja visible solo la colección de plantas (y el LCD) de una especie."""
    for name, coll in build.plants.items():
        hidden = name != crop
        coll.hide_render = hidden
        coll.hide_viewport = hidden


def choose_scale(lo, hi):
    """Mayor escala normalizada con la que alzado, planta y perfil caben en la zona de vistas del A3."""
    width_x, depth_y, height_z = hi.x - lo.x + 120, hi.y - lo.y + 120, hi.z - lo.z + 120
    for k in SCALES:
        if (width_x + depth_y) / k + 34 <= 250 and (height_z + depth_y) / k + 34 <= 262:
            return k
    return SCALES[-1]


def encode(frames_dir, mp4, webp, fps=24):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("WARNING ffmpeg not found; frames kept in", frames_dir)
        return
    os.makedirs(os.path.dirname(mp4), exist_ok=True)
    pattern = os.path.join(frames_dir, "f_%04d.png")
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", pattern, "-c:v", "libx264",
                    "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    "-metadata", "title=SmartPot", "-metadata", "artist=" + spec.DRAWN_BY, mp4], check=True)
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", pattern, "-vf",
                    "fps=12,scale=560:-2:flags=lanczos", "-c:v", "libwebp", "-loop", "0", "-q:v", "62",
                    "-compression_level", "6", webp], check=True)
    print("ENCODED", mp4, webp)


def main():
    args = parse()
    reset()
    system = spec.SYSTEMS[args.system]
    code = system["code"]
    crops = [c for c in system["crops"] if not args.crops or c in args.crops.split(",")]
    lib, plib = mat.library(), mat.plant_library()
    build = systems.BUILDERS[args.system](lib, plib)
    hardware = [build.structure, build.hydraulics, build.electronics, build.internals]
    lo, hi = stage.bounds(hardware)
    everything = hardware + list(build.plants.values())
    lo_all, hi_all = stage.bounds(everything)
    centre = (lo_all + hi_all) / 2
    studio = stage.studio(lib, tuple(centre), tuple(hi_all - lo_all))

    w, h = (int(v) for v in args.res.split("x"))
    samples = args.samples
    if args.quick:
        w, h, samples = w // 3, h // 3, 32
    # La resolución va antes del encuadre: fit() mide el cuadro con la proporción real.
    stage.realistic(samples, (w, h))
    hero_cam = stage.camera("Cam_Hero", build.hero["lens"])
    target = (centre.x, centre.y, centre.z * 0.95)
    stage.fit(hero_cam, target, build.hero["yaw"], build.hero["elev"], lo_all, hi_all, 0.04)
    bpy.context.scene.camera = hero_cam
    show(build, crops[0])

    if args.save:
        path = os.path.join(ROOT, "models", "SmartPot_{}.blend".format(code))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, relative_remap=True)
        print("SAVED", path)

    if args.stills:
        for crop in crops:
            show(build, crop)
            bpy.context.scene.camera = hero_cam
            stage.realistic(samples, (w, h))
            out = os.path.join(args.build, "stills", "{}_{}.png".format(code, crop))
            stage.render(out)

    if args.details:
        for k, d in enumerate(build.details):
            cam = stage.camera("Cam_Detail_{}".format(d["name"]), d["lens"])
            stage.aim(cam, d["target"], d["yaw"], d["elev"], d["distance"])
            bpy.context.scene.camera = cam
            stage.realistic(samples, (w * 5 // 4, w * 5 // 6))
            for crop in crops:
                show(build, crop)
                out = os.path.join(args.build, "stills", "{}_{}_detail_{}.png".format(code, crop, d["name"]))
                stage.render(out)

    if args.video:
        vw, vh = (int(v) for v in args.video_res.split("x"))
        frames = args.video_frames if not args.quick else 24
        show(build, crops[0])
        cam = stage.camera("Cam_Turntable", 45)
        stage.realtime((vw, vh))
        bpy.context.scene.camera = cam
        dist = 0.0
        for yaw in range(0, 360, 30):
            dist = max(dist, stage.fit(cam, target, yaw, 12, lo_all, hi_all, 0.07))
        bpy.context.scene.render.fps = 24
        stage.turntable(cam, target, 12, dist, frames, start_yaw=build.hero["yaw"])
        frames_dir = os.path.join(args.build, "frames", code)
        if os.path.isdir(frames_dir):
            shutil.rmtree(frames_dir)
        stage.render_frames(frames_dir)
        name = "SmartPot_{}_{}_turntable".format(code, crops[0])
        encode(frames_dir, os.path.join(ROOT, "videos", name + ".mp4"), os.path.join(ROOT, "videos", name + ".webp"))

    if args.plan:
        plan_dir = os.path.join(args.build, "plan", code)
        os.makedirs(plan_dir, exist_ok=True)
        scale = choose_scale(lo, hi)
        stage.plan_mode(list(build.plants.values()) + [studio], build.internals)
        views = [stage.ortho(v, lo, hi, scale, os.path.join(plan_dir, "{}.png".format(v))) for v in ("front", "top", "left")]
        stage.write_json(os.path.join(plan_dir, "views.json"), {
            "system": args.system, "code": code, "scale": scale, "bounds": [list(lo), list(hi)], "views": views,
        })
        print("PLAN", plan_dir, "scale 1:{}".format(scale))


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    _ = math
