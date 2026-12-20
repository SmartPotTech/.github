"""Build one SmartPot system in Blender and render its stills, drawing views, videos and web assets.

Usage (from docs/hardware):
    blender -b --factory-startup -P blender/build.py -- --system nft --save --stills --details --plan
    blender -b --factory-startup -P blender/build.py -- --system nft --video        # 360° turntable
    blender -b --factory-startup -P blender/build.py -- --system nft --assembly     # assembly sequence
    blender -b --factory-startup -P blender/build.py -- --system nft --ad --format mobile   # commercial (9:16)
    blender -b --factory-startup -P blender/build.py -- --system nft --web          # GLB + spin + hotspots
    blender -b --factory-startup -P blender/build.py -- --system nft --web-modes    # web viewer modes
    blender -b --factory-startup -P blender/build.py -- --system all                # line-up of the four systems
    blender -b --factory-startup -P blender/build.py -- --system control --stills --plan

Each animated mode changes the scene, so run it in its own Blender process.
"""

import argparse
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from smartpot_hw import advert, equipment, geo, mat, scenes, spec, stage, systems, video  # noqa: E402

ROOT = os.path.dirname(HERE)
SCALES = (1, 2, 5, 10, 20, 50)  # escalas normalizadas (ISO 5455)
VIEWS_W, VIEWS_H = 255.0, 277.0  # zona de vistas de la lámina A3, en mm de papel
# Foto principal: la de catálogo (--res) y una por formato de pantalla, para la portada en escritorio y en móvil.
STILL_FORMATS = {"": None, "desktop": (2400, 1350), "mobile": (1350, 2400)}


def parse():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=sorted(systems.BUILDERS) + ["all", "control"])
    ap.add_argument("--crops", default="", help="Comma-separated subset of the system crops")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--video", action="store_true", help="360° turntable")
    ap.add_argument("--growth", action="store_true", help="Crop growth clip")
    ap.add_argument("--assembly", action="store_true", help="Technical assembly sequence")
    ap.add_argument("--ad", action="store_true", help="Commercial with x-ray, flow and data pulses")
    ap.add_argument("--web", action="store_true", help="Tagged GLB, 360° spin frames and hotspots")
    ap.add_argument("--samples", type=int, default=256)
    ap.add_argument("--web-samples", type=int, default=40)
    ap.add_argument("--web-modes", action="store_true", help="Solid, exploded and x-ray 360° frames for the web viewer")
    ap.add_argument("--res", default="1440x1800")
    ap.add_argument("--video-frames", type=int, default=192)
    ap.add_argument("--video-res", default="1280x720")
    ap.add_argument(
        "--format", default="desktop", choices=sorted(stage.FORMATS), help="Video format: desktop 16:9 or mobile 9:16"
    )
    ap.add_argument("--ad-samples", type=int, default=40)
    ap.add_argument("--quick", action="store_true", help="Small, fast renders for checking the scene")
    ap.add_argument("--frames", default="", help="Animated modes: render only these frames (comma-separated)")
    ap.add_argument(
        "--steps-only", action="store_true", help="Assembly: render only the plan keyframes into build/steps"
    )
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    return ap.parse_args(argv)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)


show = scenes.show


def choose_scale(lo, hi):
    """Mayor escala normalizada con la que alzado, planta y perfil (con cotas) caben en la zona de vistas."""
    wx, wy, wz = hi.x - lo.x, hi.y - lo.y, hi.z - lo.z
    for k in SCALES:
        if (wx + wy) / k + 64 <= VIEWS_W and (wz + wy) / k + 64 <= VIEWS_H:
            return k
    return SCALES[-1]


def plan(args, code, key, lo, hi, hide, internals):
    plan_dir = os.path.join(args.build, "plan", code)
    os.makedirs(plan_dir, exist_ok=True)
    scale = choose_scale(lo, hi)
    stage.plan_mode(hide, internals)
    views = [
        stage.ortho(v, lo, hi, scale, os.path.join(plan_dir, "{}.png".format(v)), margin=3.0 * scale)
        for v in ("front", "top", "left")
    ]
    stage.write_json(
        os.path.join(plan_dir, "views.json"),
        {
            "system": key,
            "code": code,
            "scale": scale,
            "bounds": [list(lo), list(hi)],
            "views": views,
        },
    )
    print("PLAN", plan_dir, "scale 1:{}".format(scale))


def lineup(args):
    """Los cuatro sistemas en fila, cada uno con su primer cultivo, en una sola foto."""
    lib, plib = mat.library(), mat.plant_library()
    # Separación justa para que no se toquen: con más aire los cuatro quedaban pequeños en la foto.
    cursor, gap = 0.0, 180.0
    groups = []
    for key in ("pot", "nft", "tower", "raft"):
        build = systems.BUILDERS[key](lib, plib)
        show(build, spec.SYSTEMS[key]["crops"][0])
        colls = [build.structure, build.hydraulics, build.electronics, build.internals] + list(build.plants.values())
        lo, hi = stage.bounds(colls)
        centre = (lo + hi) / 2
        pivot = stage.rig(colls, (centre.x, centre.y, 0), "Place_" + key)
        pivot.location.x += geo.m(cursor - lo.x)
        pivot.location.y -= geo.m(centre.y)
        cursor += hi.x - lo.x + gap
        groups += colls
    bpy.context.view_layer.update()
    lo, hi = stage.bounds(groups)
    centre = (lo + hi) / 2
    stage.studio(lib, tuple(centre), tuple(hi - lo))
    w, h = (int(v) for v in args.res.split("x"))
    samples = args.samples if not args.quick else 32
    if args.quick:
        w, h = w // 3, h // 3
    stage.realistic(samples, (w, h))
    cam = stage.camera("Cam_Lineup", 50)
    stage.fit_centered(cam, (centre.x, centre.y, centre.z * 0.9), 14, 7, lo, hi, 0.02, points=stage.hull(groups))
    bpy.context.scene.camera = cam
    stage.render(os.path.join(args.build, "stills", "SmartPot_lineup.png"))
    if args.save:
        path = os.path.join(ROOT, "models", "SmartPot_lineup.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, relative_remap=True)
        print("SAVED", path)


def control_unit(args):
    """Unidad de control sola: foto de detalle con el interior a la vista y vistas a escala para su lámina."""
    lib = mat.library()
    root = geo.collection("SP-CTL")
    body = geo.collection("SP-CTL_Body", root)
    inside = geo.collection("SP-CTL_Internals", root)
    screen = geo.collection("SP-CTL_Screen", root)
    geo.use(body)
    box = equipment.control_box(lib, (0, 0, spec.CONTROL_BOX["h"] / 2 + 20))
    geo.use(inside)
    parts = equipment.control_internals(lib, box)
    for p in parts:
        for c in list(p.users_collection):
            c.objects.unlink(p)
        inside.objects.link(p)
    equipment.lcd_overlay(lib, "LETTUCE", box, screen)
    lo, hi = stage.bounds([body, inside, screen])
    centre = (lo + hi) / 2
    w, h = (int(v) for v in args.res.split("x"))
    if args.stills:
        studio = stage.studio(lib, tuple(centre), (900, 900, 600))
        samples = args.samples if not args.quick else 32
        stage.realistic(samples, (h, w) if not args.quick else (h // 3, w // 3))
        cam = stage.camera("Cam_Control", 85)
        bpy.context.scene.camera = cam
        stage.fit(cam, tuple(centre), 28, 14, lo, hi, 0.12)
        stage.render(os.path.join(args.build, "stills", "SP-CTL_closed.png"))
        # Interior: estudio oscuro y toda la carcasa (también franja, marco y pantalla) como vidrio fantasma.
        from smartpot_hw import anim

        bpy.data.collections.remove(studio)
        studio = stage.studio(lib, tuple(centre), (900, 900, 600), mood="dark")
        ghost = ("cb_body", "cb_lid", "cb_band", "cb_bezel", "cb_screen")
        shell = [o for o in box.children if o.name.startswith(ghost)]
        anim.xray_setup(shell, "#5FE3FF", 1.4)
        for o in shell:
            o["xray"] = 1.0
        screen.hide_render = True
        stage.fit(cam, tuple(centre), 34, 22, lo, hi, 0.12)
        stage.render(os.path.join(args.build, "stills", "SP-CTL_inside.png"))
        for o in shell:
            o["xray"] = 0.0
        screen.hide_render = False
        bpy.data.collections.remove(studio)
    if args.plan:
        plan(args, "SP-CTL", "control", lo, hi, [screen], inside)


def main():
    args = parse()
    reset()
    if args.system == "all":
        lineup(args)
        return
    if args.system == "control":
        control_unit(args)
        return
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
    studio = stage.studio(lib, tuple(centre), tuple(hi_all - lo_all), "dark" if args.ad or args.web_modes else "light")
    target = (centre.x, centre.y, centre.z * 0.95)
    ctx = scenes.Context(
        args=args,
        key=args.system,
        build=build,
        lib=lib,
        crops=crops,
        lo=lo,
        hi=hi,
        lo_all=lo_all,
        hi_all=hi_all,
        centre=centre,
        target=target,
        studio=studio,
        root=ROOT,
    )
    if args.assembly:
        scenes.assembly(ctx)
        return
    if args.ad:
        advert.run(ctx)
        return
    if args.web:
        scenes.web(ctx)
        return
    if args.web_modes:
        scenes.web_modes(ctx)
        return

    w, h = (int(v) for v in args.res.split("x"))
    samples = args.samples
    if args.quick:
        w, h, samples = w // 3, h // 3, 32
    # La resolución va antes del encuadre: fit() mide el cuadro con la proporción real.
    stage.realistic(samples, (w, h))
    hero_cam = stage.camera("Cam_Hero", build.hero["lens"])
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
            # Encuadre con las piezas de este cultivo y no con la caja global, que deja aire en sus esquinas vacías.
            pts = stage.hull(hardware + [build.plants[crop]])
            for fmt, size in STILL_FORMATS.items():
                sw, sh = size if size else (w, h)
                if args.quick and size:
                    sw, sh = sw // 3, sh // 3
                stage.realistic(samples, (sw, sh))
                yaw, elev = build.hero["yaw"], build.hero["elev"]
                if fmt == "mobile":
                    # En vertical manda el ancho: girar hacia el costado angosta los sistemas anchos y los acerca.
                    yaw = min(
                        (yaw + k for k in (0, 8, 16, 24)),
                        key=lambda y: stage.fit(hero_cam, target, y, elev, lo_all, hi_all, 0.03, points=pts),
                    )
                stage.fit_centered(hero_cam, target, yaw, elev, lo_all, hi_all, 0.03, points=pts)
                bpy.context.scene.camera = hero_cam
                name = "{}_{}{}.png".format(code, crop, "_" + fmt if fmt else "")
                stage.render(os.path.join(args.build, "stills", name))

    if args.details:
        box = build.box
        face = (box.matrix_world.to_3x3() @ geo.v3((0, -1000, 0))).normalized()
        import math

        control = {
            "name": "control",
            "target": tuple(box.matrix_world.translation / geo.MM),
            "distance": 560,
            "yaw": math.degrees(math.atan2(face.x, -face.y)) - 18,
            "elev": 6,
            "lens": 85,
        }
        for d in build.details + [control]:
            cam = stage.camera("Cam_Detail_{}".format(d["name"]), d["lens"])
            stage.aim(cam, d["target"], d["yaw"], d["elev"], d["distance"])
            bpy.context.scene.camera = cam
            stage.realistic(samples, (w * 5 // 4, w * 5 // 6))
            show(build, crops[0])
            stage.render(os.path.join(args.build, "stills", "{}_{}_detail_{}.png".format(code, crops[0], d["name"])))

    if args.video:
        frames = args.video_frames if not args.quick else 24
        show(build, crops[0])
        stage.realtime(stage.FORMATS[args.format])
        if args.quick:
            bpy.context.scene.render.resolution_percentage = 40
        bpy.context.scene.render.fps = scenes.FPS
        cam = stage.camera("Cam_Turntable", 45)
        bpy.context.scene.camera = cam
        vtarget = (centre.x, centre.y, centre.z * 0.92)
        # Encuadre con las piezas reales (no con la caja global) para que el sistema llene el cuadro en todo el giro.
        pts = stage.hull(hardware + [build.plants[crops[0]]])
        dist = 0.0
        for yaw in range(0, 360, 20):
            dist = max(dist, stage.fit(cam, vtarget, yaw, 12, lo_all, hi_all, 0.04, points=pts))
        stage.aim(cam, vtarget, build.hero["yaw"], 12, dist)
        # Gira el estudio (cámara, ciclorama y luces) y no el sistema: mismo resultado, sin resincronizar la escena.
        pivot = stage.rig([studio], (centre.x, centre.y, 0))
        world = cam.matrix_world.copy()
        cam.parent = pivot
        cam.matrix_world = world
        stage.spin(pivot, frames, reverse=True)
        frames_dir = os.path.join(args.build, "frames", "{}_turntable_{}".format(code, args.format))
        stage.render_frames(frames_dir)
        name = "SmartPot_{}_{}_turntable_{}".format(code, crops[0], args.format)
        video.encode(
            frames_dir,
            os.path.join(ROOT, "videos", name + ".mp4"),
            os.path.join(ROOT, "videos", name + ".webp"),
            scenes.FPS,
        )
        pivot.animation_data_clear()
        pivot.rotation_euler = (0, 0, 0)
        bpy.context.scene.frame_set(1)

    if args.growth:
        vw, vh = (int(v) for v in args.video_res.split("x"))
        frames = args.video_frames if not args.quick else 24
        show(build, crops[0])
        stage.realtime((vw, vh))
        bpy.context.scene.render.fps = scenes.FPS
        cam = stage.camera("Cam_Growth", 50)
        bpy.context.scene.camera = cam
        dist = stage.fit(cam, target, build.hero["yaw"], build.hero["elev"] + 4, lo_all, hi_all, 0.07)
        stage.flythrough(
            cam,
            [
                (target, build.hero["yaw"] - 8, build.hero["elev"] + 6, dist * 1.04, 50),
                (target, build.hero["yaw"] + 8, build.hero["elev"] + 2, dist * 0.9, 50),
            ],
            frames,
        )
        stage.ease(cam)
        plant_objs = [o for o in build.plants[crops[0]].objects if o.type == "MESH"]
        stage.grow(plant_objs, 1, int(frames * 0.78))
        frames_dir = os.path.join(args.build, "frames", code + "_growth")
        stage.render_frames(frames_dir)
        name = "SmartPot_{}_{}_growth".format(code, crops[0])
        video.encode(
            frames_dir,
            os.path.join(ROOT, "videos", name + ".mp4"),
            os.path.join(ROOT, "videos", name + ".webp"),
            scenes.FPS,
        )

    if args.plan:
        plan(args, code, args.system, lo, hi, list(build.plants.values()) + [studio], build.internals)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
