"""Compose, validate and render the Bob scenes.

Usage (from docs/hardware):
  python bob/tools/bobkit.py check [ids...] [--workers 8]       geometry, warnings, duration and visibility
  python bob/tools/bobkit.py preview ph tds [--at 0.2,0.6,0.95] [--format mobile] [--width 960] [--spp 12] [--threads 4]
                                                               [--device gpu]
  python bob/tools/bobkit.py render ph [--format desktop] [--spp 16] [--shard 1/2] [--threads 8]    frames, resumable
  python bob/tools/bobkit.py encode ph [--format desktop]      frames to videos/SmartPot_macro_*.mp4
  python bob/tools/bobkit.py still ph [--at 0.6] [--spp 96]    high-definition still in renders
  python bob/tools/bobkit.py export                            parts to GLB in bob/models

A scene may include fragments with `# @use parts/sensors/ph_probe.pipe`. In a fragment, everything after a line
`# @preview` only applies when the file runs on its own, and a line ending in `# @param` is a default that the
scene overrides by defining the same name before the include. "@tex/name.png" points to bob/textures.

check: every protagonist of `# @hero name other:120` must be visible (> 0 px) at 10 %, 50 % and 92 % of the shot in
both formats and cover at least 300 px at the centre (or the number after the colon), at quarter size. The scene's
top-level DUR must equal its seconds in shots.py. Imported meshes (sys_*) may be open, but every other warning about
them (doubled faces, for instance) is reported.

render: frames go to build/bob/frames/<shot>_<format>/f_0001.png ...; a frame counts only when its PNG is complete
(IEND chunk), so a run can stop at any moment and the next one redoes only what is missing or truncated. One Bob
process uses every core; in render, preview and still, --threads N (or BOB_THREADS) appends render(threads=N) to
the compiled scene, which Bob merges into the scene's own render() call. --device gpu renders with bob-gpu (BOB_GPU,
default "bob-gpu"), the same Bob version on an NVIDIA card; it gives the same pictures (bob/GPU_EVALUATION.md).

Videos: h264_nvenc when ffmpeg and the GPU allow it (checked once per run with a tiny encode), libx264 otherwise;
SMARTPOT_ENCODER=nvenc|x264 forces one.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
BOB_DIR = os.path.dirname(HERE)
ROOT = os.path.dirname(BOB_DIR)
BUILD = os.path.join(ROOT, "build", "bob")
sys.path.insert(0, HERE)

from shots import FPS, HERO_SECONDS, SHOTS, SIZES  # noqa: E402
from shots import spp as shot_spp  # noqa: E402

BOB = os.environ.get("BOB", "bob")
# El mismo Bob en la tarjeta gráfica: misma versión, mismas escenas y mismas imágenes que en la CPU.
BOB_GPU = os.environ.get("BOB_GPU", "bob-gpu")
DEVICES = ("cpu", "gpu")
CHUNK = 12
MIN_PIXELS = 300  # píxeles del protagonista en el momento central, a un cuarto del tamaño final
MOMENTS = (0.1, 0.5, 0.92)
NAME = re.compile(r"^([A-Za-z_]\w*)\s*=")
USE = re.compile(r"^#\s*@use\s+(\S+)")
DUR = re.compile(r"^DUR\s*=\s*([\d.]+)", re.M)
# Avisos de mallas importadas que solo hablan de que no son estancas; cualquier otro aviso sí cuenta.
SYS_OPEN = re.compile(r'"sys_[^"]*"[^"]*\b(watertight|leak\w*|open|boundary|manifold)\b', re.I)
ARTIST = "Sebastián López Osorno"
_encoder = []


def compose(path, defined=None, top=True):
    """Texto de una escena con sus fragmentos incluidos y las texturas resueltas."""
    defined = set() if defined is None else defined
    out = []
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for line in lines:
        if not top and line.startswith("# @preview"):
            break
        use = USE.match(line)
        if use:
            out.append("# --- " + use[1])
            out.append(compose(os.path.join(BOB_DIR, use[1]), defined, top=False))
            continue
        name = NAME.match(line)
        if name:
            # Un valor por defecto de la pieza cede ante el que ya definió la escena.
            if line.rstrip().endswith("# @param") and name[1] in defined:
                continue
            defined.add(name[1])
        out.append(line)
    text = "\n".join(out)
    if top:
        text = text.replace("@tex/", os.path.join(BOB_DIR, "textures").replace(os.sep, "/") + "/")
        for ref in re.findall(r'"@build/([^"]+)"', text):
            if not os.path.exists(os.path.join(BUILD, ref)):
                raise SystemExit(
                    "missing build/bob/{}: run bob/tools/export_systems.py with Blender and then "
                    "bob/tools/make_hero_parts.py".format(ref)
                )
        text = text.replace("@build/", BUILD.replace(os.sep, "/") + "/")
    return text


def write_text(out, text):
    """Escritura atómica; solo si cambió, porque otro proceso puede estar leyendo el mismo archivo."""
    try:
        with open(out, encoding="utf-8") as fh:
            if fh.read() == text:
                return
    except OSError:
        pass
    tmp = "{}.{}.{}.tmp".format(out, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    for n in range(10):
        try:
            os.replace(tmp, out)
            return
        except PermissionError:
            # En Windows falla si Bob tiene el archivo abierto en ese instante.
            time.sleep(0.2 * (n + 1))
    os.replace(tmp, out)


def compiled(path, threads=None):
    """Escribe la escena compuesta en build/bob/compiled y devuelve su ruta."""
    folder = os.path.join(BUILD, "compiled")
    os.makedirs(folder, exist_ok=True)
    stem = os.path.splitext(os.path.relpath(path, BOB_DIR).replace(os.sep, "_"))[0]
    text = compose(path) + "\n"
    if threads:
        # Bob une este segundo render() con el de la escena: solo cambia el número de hilos.
        stem += ".t{}".format(threads)
        text += "render(threads={})\n".format(threads)
    out = os.path.join(folder, stem + ".pipe")
    write_text(out, text)
    return out


def scene_path(shot):
    for folder in ("micro", "hero"):
        path = os.path.join(BOB_DIR, "scenes", folder, shot + ".pipe")
        if os.path.exists(path):
            return path
    raise SystemExit("unknown scene: " + shot)


def run_bob(args, timeout=None, device="cpu"):
    # Prioridad baja: un render largo no debe frenar el resto del equipo.
    low = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    try:
        res = subprocess.run(
            # --gpu: si no hay tarjeta, bob-gpu falla en vez de renderizar en la CPU sin avisar.
            [BOB_GPU, "eval", "--gpu", *args] if device == "gpu" else [BOB, "eval", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=low,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit("bob timed out after {} s: {}".format(timeout, " ".join(args))) from None
    if res.returncode != 0:
        raise SystemExit("bob failed: {}\n{}".format(" ".join(args), (res.stdout + res.stderr)[-1500:]))
    return res.stdout


def scene_args(shot, fmt, seconds):
    # La duración sale siempre de shots.py: el DUR del .pipe es solo el valor por defecto al abrirlo suelto.
    args = ["--set", "T0={:.6f}".format(seconds), "--set", "MOBILE={}".format(int(fmt == "mobile"))]
    return args + ["--set", "DUR={:g}".format(duration(shot))]


def scene_dur(path):
    """DUR de nivel superior de la escena compuesta (el primero, el mismo que cambia --set)."""
    m = DUR.search(compose(path))
    return float(m[1]) if m else None


def duration(shot):
    if shot in SHOTS:
        return SHOTS[shot]["seconds"]
    kind = shot.split("_")[0]
    if kind in HERO_SECONDS:
        return HERO_SECONDS[kind]
    return scene_dur(scene_path(shot)) or 1.0


def total_frames(shot):
    return round(duration(shot) * FPS)


def pipes(folder, fragments=False):
    """Archivos .pipe de una carpeta; los fragmentos (`_stage.pipe`, `_systems/`) se revisan dentro de sus escenas."""
    found = []
    for base, dirs, names in os.walk(os.path.join(BOB_DIR, folder)):
        if not fragments:
            dirs[:] = [d for d in dirs if not d.startswith("_")]
        found += [os.path.join(base, n) for n in names if n.endswith(".pipe") and (fragments or not n.startswith("_"))]
    return sorted(found)


def protagonists(path):
    """Piezas que deben verse: `# @hero a b:120` (mínimo de píxeles opcional tras los dos puntos)."""
    with open(path, encoding="utf-8") as fh:
        m = re.search(r"^#\s*@hero\s+(.+)$", fh.read(), re.M)
    out = []
    for item in m[1].split() if m else []:
        name, _, need = item.partition(":")
        out.append((name, int(need) if need else MIN_PIXELS))
    return out


def default_workers():
    """Evaluaciones a la vez: cada `bob eval --visibility` usa varios hilos, así que basta la mitad de los núcleos."""
    return max(1, min(8, (os.cpu_count() or 2) // 2))


def grouped(warnings):
    """Agrupa los avisos repetidos de muchas piezas en una línea, para que el informe siga legible."""
    groups = {}
    for w in warnings:
        groups.setdefault(re.sub(r'"[^"]+"', '"*"', w), []).append(w)
    out = []
    for template, items in groups.items():
        if len(items) < 3:
            out += items
            continue
        names = sorted({n for w in items for n in re.findall(r'"([^"]+)"', w)})
        out.append("{} ({} parts: {})".format(template, len(names), ", ".join(names)))
    return out


def evaluate(job):
    """Una evaluación de `check`; devuelve el JSON de Bob o un error legible."""
    src, args = job["src"], job["args"]
    low = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    try:
        res = subprocess.run(
            [BOB, "eval", *args, src],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=low,
            timeout=600,
        )
        return json.loads(res.stdout.strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "bob eval timed out after 600 s"}
    except (IndexError, json.JSONDecodeError):
        return {"ok": False, "error": (res.stdout + res.stderr)[-300:]}


def check(ids, workers=None):
    """Piezas y escenas: estancas, sin avisos, con la duración de shots.py y con el protagonista a la vista."""
    jobs, failed, matched = [], 0, set()
    for path in pipes("parts") + pipes("scenes"):
        stem = os.path.splitext(os.path.basename(path))[0]
        if ids and stem not in ids:
            continue
        matched.add(stem)
        scene = os.sep + "scenes" + os.sep in path
        try:
            src = compiled(path)
        except SystemExit as exc:
            jobs.append({"stem": stem, "error": str(exc)})
            continue
        head = {"stem": stem, "path": path, "src": src, "scene": scene, "first": True}
        if scene:
            want, have = duration(stem), scene_dur(path)
            if have is None:
                head["dur"] = "the scene has no top-level DUR (shots.py says {:g} s)".format(want)
            elif abs(have - want) > 1e-6:
                head["dur"] = "DUR = {:g} in the scene, {:g} s in shots.py".format(have, want)
        moments = [duration(stem) * k for k in MOMENTS] if scene else [None]
        for fmt in ("desktop", "mobile") if scene else ("desktop",):
            for k, at in enumerate(moments):
                args = ["--json", "--visibility", "--frames", "1"]
                if scene:
                    args += [*scene_args(stem, fmt, at), "--size", "{}x{}".format(*(v // 4 for v in SIZES[fmt]))]
                jobs.append({**head, "fmt": fmt, "at": at, "centre": k == 1, "args": args})
                head["first"] = False
    for stem in sorted(set(ids or ()) - matched):
        print("FAIL {} is not a part or a scene".format(stem), flush=True)
        failed += 1
    todo = [j for j in jobs if "error" not in j]
    with ThreadPoolExecutor(workers or default_workers()) as pool:
        results = iter(pool.map(evaluate, todo))
        for job in jobs:
            if "error" in job:
                print("FAIL {}".format(job["stem"]), flush=True)
                print("       ", job["error"])
                failed += 1
                continue
            data = next(results)
            if job["first"] and job["scene"]:
                problem = job.get("dur")
                print("{} {} duration {:g}s".format("FAIL" if problem else "ok  ", job["stem"], duration(job["stem"])))
                if problem:
                    print("       ", problem)
                failed += bool(problem)
            failed += report(job, data)
    return failed


def report(job, data):
    """Imprime la línea de una evaluación y devuelve 1 si falló."""
    problems = [] if data.get("ok") else [data.get("error", "unknown error")]
    parts = data.get("parts", {})
    # Las mallas importadas de Blender (sys_*) no tienen por qué ser estancas.
    problems += [
        "{} is not watertight".format(n)
        for n, p in parts.items()
        if not p.get("watertight") and not n.startswith("sys_")
    ]
    problems += grouped([w for w in data.get("warnings", []) if not SYS_OPEN.search(w)])
    seen = data.get("visibility", {}).get("parts", {})
    if job["scene"] and data.get("ok"):
        for hero, need in protagonists(job["path"]):
            pixels = sum(v["visible_pixels"] for n, v in seen.items() if n == hero or n.startswith(hero + "_"))
            if pixels == 0:
                problems.append("{} is not visible".format(hero))
            elif job["centre"] and pixels < need:
                problems.append("{} shows only {} px at the centre (needs {})".format(hero, pixels, need))
    at = job["at"]
    label = "{} {} {}".format(job["stem"], job["fmt"], "" if at is None else "t={:.1f}".format(at)).strip()
    print("{} {} parts={}".format("FAIL" if problems else "ok  ", label, len(parts)), flush=True)
    for p in problems:
        print("       ", p)
    return int(bool(problems))


def preview(shot, fmt, moments, width, spp, threads=None, device="cpu"):
    """Hoja con varios momentos de una toma, para revisarla de un vistazo."""
    w, h = SIZES[fmt]
    size = (width, round(width * h / w)) if w > h else (round(width * w / h), width)
    folder = os.path.join(BUILD, "previews")
    os.makedirs(folder, exist_ok=True)
    src = compiled(scene_path(shot), threads)
    files = []
    for k, at in enumerate(moments):
        out = os.path.join(folder, "{}_{}_{}.png".format(shot, fmt, k))
        t0 = time.time()
        run_bob(
            [
                "-q",
                *scene_args(shot, fmt, at * duration(shot)),
                "--frames",
                "1",
                "--spp",
                str(spp),
                "--size",
                "{}x{}".format(*size),
                "--render",
                out,
                src,
            ],
            device=device,
        )
        print("PREVIEW", shot, fmt, "at", at, "{:.1f}s".format(time.time() - t0), flush=True)
        files.append(out)
    sheet = os.path.join(folder, "{}_{}.jpg".format(shot, fmt))
    tile = "1x" if fmt == "desktop" else "x1"
    subprocess.run(
        ["magick", "montage", *files, "-tile", tile, "-geometry", "+3+3", "-quality", "88", sheet], check=True
    )
    print("SHEET", sheet, flush=True)


def frames_dir(shot, fmt):
    return os.path.join(BUILD, "frames", "{}_{}".format(shot, fmt))


def frame_path(shot, fmt, n):
    """Cuadro n (desde 1) de una toma."""
    return os.path.join(frames_dir(shot, fmt), "f_{:04d}.png".format(n))


def good_png(path):
    """PNG completo: un corte de luz o de disco puede dejar un archivo a medias, sin el bloque IEND final."""
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                return False
            fh.seek(-12, os.SEEK_END)
            return fh.read()[4:8] == b"IEND"
    except OSError:
        return False


def missing_frames(shot, fmt, clean=False):
    """Cuadros que faltan o están truncados; con clean=True los truncados se borran."""
    out = []
    for n in range(1, total_frames(shot) + 1):
        path = frame_path(shot, fmt, n)
        if not good_png(path):
            out.append(n)
            if clean and os.path.exists(path):
                os.remove(path)
    return out


def pending_chunks(shot, fmt, shard=(1, 1)):
    """Bloques de la malla fija de CHUNK cuadros que aún tienen huecos: [(primer cuadro desde 0, cantidad)]."""
    missing = set(missing_frames(shot, fmt, clean=True))
    out = []
    for n, start in enumerate(range(0, total_frames(shot), CHUNK)):
        if n % shard[1] != shard[0] - 1:
            continue
        holes = [k for k in range(start + 1, min(start + CHUNK, total_frames(shot)) + 1) if k in missing]
        if holes:
            # Solo el tramo con huecos: un cuadro truncado no obliga a repetir todo el bloque.
            out.append((holes[0] - 1, holes[-1] - holes[0] + 1))
    return out


def clean_stale(folder, hours=12):
    """Borra carpetas temporales de bloques abandonados por un proceso que murió."""
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if name.startswith("tmp_") and os.path.isdir(path) and time.time() - os.path.getmtime(path) > hours * 3600:
            shutil.rmtree(path, ignore_errors=True)


def render_chunk(shot, fmt, start, count, spp=None, size=None, threads=None, device="cpu"):
    """Renderiza los cuadros start+1 … start+count con Bob y los deja en su sitio de forma atómica."""
    out = frames_dir(shot, fmt)
    os.makedirs(out, exist_ok=True)
    src = compiled(scene_path(shot), threads)
    w, h = size or SIZES[fmt]
    names = [frame_path(shot, fmt, start + k + 1) for k in range(count)]
    tmp = os.path.join(out, "tmp_{:04d}_{}_{}".format(start, os.getpid(), threading.get_ident() % 100000))
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        run_bob(
            [
                "-q",
                *scene_args(shot, fmt, start / FPS),
                "--frames",
                # Bob solo numera los cuadros cuando hay más de uno.
                str(max(2, count)),
                "--fps",
                str(FPS),
                "--spp",
                str(spp or shot_spp(shot)),
                "--size",
                "{}x{}".format(w, h),
                "--render",
                os.path.join(tmp, "c.png"),
                src,
            ],
            device=device,
        )
        for k, target in enumerate(names):
            made = os.path.join(tmp, "c_{:04d}.png".format(k))
            if not good_png(made):
                raise SystemExit("{} {}: bob left frame {} incomplete".format(shot, fmt, start + k + 1))
            os.replace(made, target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return names


def render(shot, fmt, spp=None, shard=(1, 1), size=None, threads=None, device="cpu"):
    """Cuadros de una toma por bloques; los completos no se repiten y los truncados se rehacen."""
    clean_stale(frames_dir(shot, fmt))
    total = total_frames(shot)
    t0, done = time.time(), 0
    for start, count in pending_chunks(shot, fmt, shard):
        render_chunk(shot, fmt, start, count, spp, size, threads, device)
        done += count
        rate = (time.time() - t0) / done
        print("RENDERED", shot, fmt, "{}/{}".format(start + count, total), "{:.1f}s/frame".format(rate), flush=True)


def nvenc_args(maxrate=None):
    args = ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0"]
    args += ["-spatial-aq", "1", "-temporal-aq", "1", "-rc-lookahead", "32", "-bf", "3", "-b_ref_mode", "middle"]
    return args + (["-maxrate", maxrate, "-bufsize", "2" + maxrate] if maxrate else [])


def x264_args(maxrate=None):
    args = ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    return args + (["-maxrate", maxrate, "-bufsize", "2" + maxrate] if maxrate else [])


def encoder():
    """nvenc o x264: NVENC si una codificación mínima funciona; se prueba una sola vez por ejecución."""
    forced = os.environ.get("SMARTPOT_ENCODER", "").strip().lower()
    if forced:
        if forced not in ("nvenc", "x264"):
            raise SystemExit("SMARTPOT_ENCODER must be nvenc or x264, not " + forced)
        return forced
    if not _encoder:
        cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x144:r=24", "-frames:v", "8"]
        cmd += [*nvenc_args(), "-profile:v", "high", "-pix_fmt", "yuv420p", "-f", "null", "-"]
        try:
            ok = subprocess.run(cmd, capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        _encoder.append("nvenc" if ok else "x264")
    return _encoder[0]


def encode_video(inputs, out, title, maxrate=None):
    """MP4 H.264 para la web: se escribe aparte y se renombra al final; si NVENC falla, se repite con libx264."""
    tmp = out + ".partial"
    error = ""
    for name in dict.fromkeys([encoder(), "x264"]):
        codec = nvenc_args(maxrate) if name == "nvenc" else x264_args(maxrate)
        cmd = ["ffmpeg", "-y", "-v", "error", *[str(a) for a in inputs], *codec, "-profile:v", "high"]
        cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", "-metadata", "title=" + title]
        cmd += ["-metadata", "artist=" + ARTIST, "-metadata", "copyright=SmartPotTech", "-f", "mp4", tmp]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode == 0:
            os.replace(tmp, out)
            return name
        error = res.stderr[-800:]
        print("ENCODER", name, "failed, trying the next one", flush=True)
    if os.path.exists(tmp):
        os.remove(tmp)
    raise SystemExit("ffmpeg could not write {}:\n{}".format(out, error))


def encode(shot, fmt):
    """MP4 sin rótulos para la web y el montaje; el póster lo saca make_catalog.py."""
    src = frames_dir(shot, fmt)
    missing = missing_frames(shot, fmt)
    if missing:
        raise SystemExit("{} {}: {} frames missing".format(shot, fmt, len(missing)))
    out = os.path.join(ROOT, "videos", "SmartPot_macro_{}_{}.mp4".format(shot, fmt))
    inputs = ["-framerate", FPS, "-i", os.path.join(src, "f_%04d.png"), "-frames:v", total_frames(shot)]
    name = encode_video(inputs, out, "SmartPot")
    print("ENCODED", out, name, flush=True)


def still(shot, fmt, at, spp, threads=None, device="cpu"):
    """Imagen fija a 2560 px en el lado largo."""
    w, h = SIZES[fmt]
    size = (w * 4 // 3, h * 4 // 3)
    folder = os.path.join(BUILD, "stills")
    os.makedirs(folder, exist_ok=True)
    png = os.path.join(folder, "{}_{}.png".format(shot, fmt))
    args = ["-q", *scene_args(shot, fmt, at * duration(shot)), "--frames", "1", "--spp", str(spp)]
    run_bob(
        [*args, "--size", "{}x{}".format(*size), "--render", png, compiled(scene_path(shot), threads)], device=device
    )
    to_jpg(png, os.path.join(ROOT, "renders", "SmartPot_macro_{}_{}.jpg".format(shot, fmt)))


def to_jpg(png, out):
    """JPG final escrito aparte y renombrado: nunca queda una foto a medias con el nombre bueno."""
    if not good_png(png):
        raise SystemExit("incomplete still: " + png)
    tmp = out + ".partial"
    subprocess.run(["magick", png, "-quality", "91", "jpg:" + tmp.replace(os.sep, "/")], check=True)
    os.replace(tmp, out)
    print("STILL", out, flush=True)


def export():
    """Cada pieza como GLB con todos sus materiales."""
    folder = os.path.join(BOB_DIR, "models")
    os.makedirs(folder, exist_ok=True)
    for path in pipes("parts"):
        out = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".glb")
        run_bob(["-q", "--scene", "--frames", "1", "--out", out, compiled(path)])
        print("GLB", out, "{:.0f} kB".format(os.path.getsize(out) / 1000), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("check", "preview", "render", "encode", "still", "export"))
    ap.add_argument("ids", nargs="*", help="Shot ids; none means all of them")
    ap.add_argument("--format", choices=("desktop", "mobile", "both"), default="desktop")
    ap.add_argument("--at", default=None, help="Moments from 0 to 1, comma separated")
    ap.add_argument("--width", type=int, default=960, help="Long side of a preview")
    ap.add_argument("--spp", type=int, default=None)
    ap.add_argument("--shard", default="1/1", help="Share of the blocks this process renders, e.g. 1/2")
    ap.add_argument("--workers", type=int, default=None, help="Parallel evaluations in check (default: half the cores)")
    ap.add_argument("--threads", type=int, default=None, help="Threads of each Bob render (default: all cores)")
    ap.add_argument("--device", choices=DEVICES, default="cpu", help="cpu (bob) or gpu (bob-gpu)")
    args = ap.parse_args()
    threads = args.threads or int(os.environ.get("BOB_THREADS", "0") or 0) or None
    if args.command == "check":
        raise SystemExit(1 if check(args.ids, args.workers) else 0)
    if args.command == "export":
        return export()
    formats = ("desktop", "mobile") if args.format == "both" else (args.format,)
    shard = tuple(int(v) for v in args.shard.split("/"))
    for fmt in formats:
        for shot in args.ids or list(SHOTS):
            if args.command == "preview":
                moments = [float(v) for v in (args.at or "0.1,0.5,0.92").split(",")]
                preview(shot, fmt, moments, args.width, args.spp or 12, threads, args.device)
            elif args.command == "render":
                render(shot, fmt, args.spp, shard, threads=threads, device=args.device)
            elif args.command == "encode":
                encode(shot, fmt)
            else:
                at = float(args.at) if args.at else SHOTS.get(shot, {}).get("poster", 0.6)
                still(shot, fmt, at, args.spp or 96, threads, args.device)


if __name__ == "__main__":
    main()
