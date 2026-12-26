"""Render the whole Bob suite in order on the render machine: resumable, with retries and a final verification.

Usage (from docs/hardware):
  python bob/tools/render_suite.py doctor                      tools, fonts, textures, scenes, meshes, disk and RAM
  python bob/tools/render_suite.py bench [--quick]             seconds per frame: light, medium, heavy macros and heroes
  python bob/tools/render_suite.py all --backend bob-gpu       the same on the graphics card and the CPU at once
  python bob/tools/render_suite.py all --dry-run               missing frames, hours per stage, films and disk needed
  python bob/tools/render_suite.py all                         everything, in the recommended order (resumes by itself)
  python bob/tools/render_suite.py macros,heroes --only ph,tds,open_pot --formats desktop
  python bob/tools/render_suite.py films,scroll,catalog,verify --systems pot,nft --langs es
  python bob/tools/render_suite.py verify                      deliveries, durations, black frames and subtitles

Stages, in order: macros, heroes, stills, films, scroll, models, catalog, verify. Work already done is always kept
(--resume states it explicitly); a frame counts only when its PNG is complete, so a run can be stopped at any moment
and the same command picks up where it left. --fresh deletes the frames and stills of the selected shots first. A
block that fails is tried again --retries times and then skipped, so one bad shot never stops the night; the summary
lists what is pending and the exit code is 1. Several machines can share the frames with --shard 1/2 and --shard 2/2
over a common build folder.

Lanes (--workers N, default 1): a lane is one Bob process working on a block of 12 frames; with N lanes each process
gets cores/N threads, the blocks of every selected shot are shared out and a macro is encoded as soon as its last
block lands. Each frame spends part of its time on one core (scene evaluation and BVH: 0.3-6 s in most shots, 18 s in
film) while the rest scales with pixels x samples; at 1920x1080 that one-core share is 13 % of the CPU time of the
whole suite (37 % in film), so 2 CPU lanes would save at most about 10 % for twice the RAM. Keep 1 CPU lane for the
final renders. Before each block a lane waits while free RAM is below --min-free-gb (one Bob process needs 0.2-3.6 GB;
the system scenes of the raft and the NFT are the largest).

Backends (--backend):
  bob          Bob on the CPU (default): --workers lanes of cores/N threads each.
  bob-gpu      bob-gpu, the same Bob version on an NVIDIA card, which gives the same pictures as the CPU with the same
               seed (bob/GPU_EVALUATION.md). --gpu-lanes card lanes (default 2) and --workers CPU lanes (default 1;
               0 = card only) share the blocks. A card lane evaluates the scene of the next frame on one core while
               the card traces the current one, so with a fast card a single lane leaves the card idle about half of
               the time; a second lane fills it and a third adds nothing. The queue is sorted by how much the card
               saves (measured rates): the card takes blocks from the start, the CPU first renders the shots in
               shots.CPU_ONLY and then takes blocks from the end, so both finish together. A CPU lane leaves one core
               per card lane free. bench measures both devices (and how long the card is busy per frame) and dry-run
               prints the hours for CPU only, card only and both.
  blender-optix  a hook for a bridge to Blender + OptiX, measured and rejected: it changes glass and water and saves at
               most about 15 % on the tower. It imports optix_bridge.py from this folder and calls, for every block of
               frames and for every still:

    optix_bridge.render_chunk(shot, fmt, first_frame, count, out_dir, spp, size) -> list of written PNG paths

  shot         id from shots.py ("ph") or a system scene ("open_pot"); its length is bobkit.duration(shot) seconds
  fmt          "desktop" or "mobile"
  first_frame  number of the first frame, from 1; frame n shows the shot at (n - 1) / FPS seconds (FPS in shots.py)
  count        frames to write: first_frame ... first_frame + count - 1
  out_dir      existing folder; frame n must end up as out_dir/f_{n:04d}.png, an 8-bit sRGB PNG written under a
               temporary name and renamed, so that a crash never leaves a truncated frame with its final name
  spp          samples per pixel (the shot's value in shots.py, --spp, or 96 for stills)
  size         (width, height) in pixels: SIZES[fmt] for frames, 4/3 of it for stills (2560 px on the long side)
  returns      the paths it wrote; the suite checks every expected frame (complete PNG) before counting the block
  Any exception marks the block as failed; it is retried like a Bob block.

Status: build/bob/logs/suite_status.json is rewritten after every stage (machine readable) and suite.log keeps the
history. Encoder of the videos: see bobkit.py (NVENC when available, libx264 otherwise; SMARTPOT_ENCODER forces one).
"""

import argparse
import collections
import datetime
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bobkit  # noqa: E402
from bobkit import (  # noqa: E402
    BOB,
    BOB_DIR,
    BUILD,
    ROOT,
    duration,
    frame_path,
    frames_dir,
    good_png,
    missing_frames,
    total_frames,
)
from shots import ALL, FORMATS, FPS, HEROES, LANGS, SHOTS, SIZES, film_seconds, gpu_ok, sequence  # noqa: E402
from shots import spp as shot_spp  # noqa: E402

CODES = {"pot": "SP-POT", "nft": "SP-NFT", "tower": "SP-TWR", "raft": "SP-RFT"}
STAGES = ("macros", "heroes", "stills", "films", "scroll", "models", "catalog", "verify")
FILM_DEPS = ("pillow", "fonttools", "brotli")
RATE_FILE = os.path.join(BUILD, "bench.json")
QUICK_FILE = os.path.join(BUILD, "bench_quick.json")
STATUS_FILE = os.path.join(BUILD, "logs", "suite_status.json")
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
WEB = os.path.normpath(os.path.join(ROOT, "..", "..", "..", "SmartPot-Web"))
# Ligera, media, pesadas de agua, la de escena más lenta (film) y dos de sistema (la más liviana y la más pesada).
BENCH = ("lcd", "ph", "bubbles", "cascade", "film", "open_pot", "grow_raft")
BOB_BACKENDS = ("bob", "bob-gpu")
STILL_SPP = 96
# Supuestos sin bench a tamaño final: segundos por cuadro a 1080p en la CPU de la torre con un carril, proyectados desde
# las 31 escenas medidas en el portátil (bob/GPU_EVALUATION.md).
ASSUMED = {"macro": 38.0, "hero": 30.0}
# Sin bench de la tarjeta: cuántas veces más rápida que la CPU y qué parte del cuadro la tarjeta trabaja (el resto es la
# escena en un núcleo). Proyección para la RTX 5060 frente al i7-9700KF; en el portátil con una T1200 se midió 0,3-1,7.
ASSUMED_GPU_SPEEDUP = 4.8
ASSUMED_CARD_BUSY = 0.55
PNG_MB = 1.4  # tamaño típico de un cuadro final si aún no hay cuadros ni previews para medirlo
SEGMENT_MB_S = 6.0  # MB por segundo de los tramos con rótulo casi sin pérdida (x264 crf 8, 4:4:4)
# Texturas que genera make_electronics.py; el resto sale de make_textures.py
TEXTURE_TOOL = {"controller": "make_electronics.py", "lcd_a": "make_electronics.py"}
STOP = threading.Event()
_lock = threading.Lock()


def log(*parts):
    line = " ".join(str(p) for p in parts)
    with _lock:
        print(line, flush=True)
        os.makedirs(os.path.join(BUILD, "logs"), exist_ok=True)
        with open(os.path.join(BUILD, "logs", "suite.log"), "a", encoding="utf-8") as fh:
            fh.write("{} {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), line))


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def write_json(path, data):
    """JSON escrito aparte y renombrado: quien lo lea nunca ve un archivo a medias."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "{}.{}.tmp".format(path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def update_status(args, stage, state, pending=None, started=None):
    """Estado legible por máquina: una entrada por etapa con su último resultado."""
    data = read_json(STATUS_FILE, {}) or {}
    data.update(
        {
            "updated": now(),
            "host": platform.node(),
            "command": " ".join(sys.argv[1:]),
            "backend": args.backend,
            "workers": args.workers,
            "gpu_lanes": args.gpu_lanes if args.backend == "bob-gpu" else 0,
        }
    )
    # doctor y bench van aparte: "complete" y "pending" hablan solo de las etapas de render.
    stages = data.setdefault("stages" if stage in STAGES else "checks", {})
    entry = {"state": state, "updated": now()}
    if started:
        entry["started"] = datetime.datetime.fromtimestamp(started).isoformat(timespec="seconds")
        entry["minutes"] = round((time.time() - started) / 60, 1)
    if pending is not None:
        entry["pending"] = pending
    stages[stage] = entry
    runs = data.get("stages", {})
    data["pending"] = sorted({p for s in runs.values() for p in s.get("pending", [])})
    data["complete"] = all(runs.get(s, {}).get("state") == "done" for s in STAGES)
    write_json(STATUS_FILE, data)


def memory():
    """(libre, total) en GB sin dependencias: GlobalMemoryStatusEx en Windows y /proc/meminfo en Linux."""
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong)
                for name in ("total", "avail", "page_total", "page_avail", "virt_total", "virt_avail", "ext")
            ]

        status = Status()
        status.length = ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.avail / 1e9, status.total / 1e9
        return None, None
    try:
        with open("/proc/meminfo", encoding="ascii") as fh:
            info = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in fh)}
        return info["MemAvailable"] / 1e6, info["MemTotal"] / 1e6
    except (OSError, KeyError, ValueError):
        return None, None


def wait_for_ram(min_gb, name):
    """Espera antes de abrir otro proceso si queda poca memoria; tras 30 min sigue igual y lo deja escrito."""
    start, told = time.time(), 0.0
    while not STOP.is_set():
        free, _total = memory()
        if free is None or free >= min_gb:
            return
        if time.time() - start > 1800:
            log("RAM", "{:.1f} GB free after 30 min of waiting; {} starts anyway".format(free, name))
            return
        if time.time() - told > 300:
            log("RAM", "{:.1f} GB free, below {:g} GB: {} waits".format(free, min_gb, name))
            told = time.time()
        time.sleep(15)


def lane_threads(workers):
    """Hilos de cada proceso de Bob: todos con un carril, un reparto parejo con varios."""
    return None if workers <= 1 else max(1, (os.cpu_count() or 2) // workers)


def lanes_of(args):
    """Carriles como (dispositivo, hilos). Con bob-gpu, cada carril de la tarjeta deja un núcleo para su escena."""
    if args.backend != "bob-gpu":
        return [("cpu", lane_threads(args.workers))] * max(1, args.workers)
    gpu = [("gpu", None)] * max(1, args.gpu_lanes)
    if args.workers <= 0:
        return gpu
    threads = max(1, ((os.cpu_count() or 2) - len(gpu)) // args.workers)
    return gpu + [("cpu", threads)] * args.workers


def device_of(args, shot, lane_device):
    """Dispositivo de un bloque: la tarjeta solo para las tomas que reproduce igual que la CPU."""
    return "gpu" if lane_device == "gpu" and args.backend == "bob-gpu" and gpu_ok(shot) else "cpu"


class Blocks:
    """Cola de bloques: la tarjeta toma del principio; la CPU primero lo que solo ella puede hacer y luego del final."""

    def __init__(self, jobs, card, cpu_lanes, gain=None):
        # Primero lo que más ahorra la tarjeta; el orden del plan se mantiene entre tomas iguales.
        ordered = sorted(jobs, key=lambda j: -gain(j[0])) if card and gain else jobs
        self.card = collections.deque(j for j in ordered if card and gpu_ok(j[0]))
        self.cpu = collections.deque(j for j in ordered if not (card and gpu_ok(j[0])))
        self.cpu_lanes = cpu_lanes
        self.lock = threading.Lock()

    def take(self, device):
        with self.lock:
            if device == "gpu":
                if self.card:
                    return self.card.popleft()
                # Sin carriles de CPU, el carril de la tarjeta hace también las tomas que solo van en la CPU.
                return self.cpu.popleft() if self.cpu and not self.cpu_lanes else None
            if self.cpu:
                return self.cpu.popleft()
            return self.card.pop() if self.card else None


def optix():
    """Puente opcional de Blender con OptiX (optix_bridge.py junto a este archivo)."""
    try:
        import optix_bridge
    except ImportError as exc:
        raise SystemExit(
            "--backend blender-optix is not supported: the bridge was measured and rejected (bob/GPU_EVALUATION.md); "
            "use --backend bob. A future bridge must provide bob/tools/optix_bridge.py with "
            "render_chunk(shot, fmt, first_frame, count, out_dir, spp, size) ({})".format(exc)
        ) from None
    if not callable(getattr(optix_bridge, "render_chunk", None)):
        raise SystemExit("optix_bridge.py has no render_chunk(shot, fmt, first_frame, count, out_dir, spp, size)")
    return optix_bridge


def shots_of(stage, args):
    macro = [s for s in SHOTS if set(SHOTS[s]["systems"]) & set(args.systems)]
    heroes = ["{}_{}".format(kind, key) for key in args.systems for kind in HEROES]
    if os.path.exists(os.path.join(BOB_DIR, "scenes", "hero", "open_ctl.pipe")):
        heroes.append("open_ctl")
    picked = {"macros": macro, "heroes": heroes, "stills": macro + [h for h in heroes if h.startswith("open_")]}[stage]
    return [s for s in picked if not args.only or s in args.only]


def attempt(name, action, retries):
    """Ejecuta una tarea con reintentos; devuelve si terminó bien."""
    for n in range(retries + 1):
        if STOP.is_set():
            return False
        try:
            action()
            return True
        except (SystemExit, Exception) as exc:
            log("ERROR", name, "try {}/{}:".format(n + 1, retries + 1), str(exc)[:600])
            if n < retries:
                STOP.wait(min(30, 5 * (n + 1)))
    return False


def python(script, *args, deps=()):
    cmd = [sys.executable, os.path.join(ROOT, script), *args]
    if deps and shutil.which("uv"):
        withs = [a for d in deps for a in ("--with", d)]
        cmd = ["uv", "run", "-q", "--no-project", *withs, "python", os.path.join(ROOT, script), *args]
    subprocess.run(cmd, check=True, cwd=ROOT)


def macro_mp4(shot, fmt):
    return os.path.join(ROOT, "videos", "SmartPot_macro_{}_{}.mp4".format(shot, fmt))


def film_mp4(key, fmt, lang):
    return os.path.join(ROOT, "videos", "SmartPot_{}_film_{}_{}.mp4".format(CODES[key], fmt, lang))


def still_jpg(shot, fmt):
    return os.path.join(ROOT, "renders", "SmartPot_macro_{}_{}.jpg".format(shot, fmt))


def render_block(args, shot, fmt, start, count, threads, device="cpu"):
    """Un bloque de cuadros con el motor elegido; solo cuenta si todos los PNG quedaron completos."""
    if args.backend in BOB_BACKENDS:
        bobkit.render_chunk(shot, fmt, start, count, args.spp, None, threads, device)
    else:
        os.makedirs(frames_dir(shot, fmt), exist_ok=True)
        spp = args.spp or shot_spp(shot)
        optix().render_chunk(shot, fmt, start + 1, count, frames_dir(shot, fmt), spp, SIZES[fmt])
    bad = [n for n in range(start + 1, start + count + 1) if not good_png(frame_path(shot, fmt, n))]
    if bad:
        raise SystemExit("{} {}: {} frames missing or incomplete after the render".format(shot, fmt, len(bad)))


def finish(stage, shot, fmt, args):
    """Codifica el clip de una macro cuando sus cuadros están completos y el video falta o es más viejo."""
    if stage != "macros" or missing_frames(shot, fmt):
        return True
    newest = max(os.path.getmtime(p) for p in glob.glob(os.path.join(frames_dir(shot, fmt), "f_*.png")))
    mp4 = macro_mp4(shot, fmt)
    if os.path.exists(mp4) and os.path.getmtime(mp4) >= newest:
        return True
    return attempt("{} {} encode".format(shot, fmt), lambda: bobkit.encode(shot, fmt), args.retries)


def frames_stage(stage, args):
    """Cuadros de las tomas repartidos en carriles; cada macro se codifica en cuanto llega su último bloque."""
    pairs = [(shot, fmt) for fmt in args.formats for shot in shots_of(stage, args)]
    lanes = lanes_of(args)
    failed, jobs, left, bad = [], [], {}, set()
    for shot, fmt in pairs:
        if args.fresh:
            shutil.rmtree(frames_dir(shot, fmt), ignore_errors=True)
        try:
            if args.backend in BOB_BACKENDS:
                # Escenas compiladas antes de abrir los carriles: ningún hilo escribe el mismo archivo a la vez.
                for threads in {t for _, t in lanes} | {None}:
                    bobkit.compiled(bobkit.scene_path(shot), threads)
            chunks = bobkit.pending_chunks(shot, fmt, args.shard)
        except SystemExit as exc:
            log("ERROR", shot, fmt, str(exc)[:600])
            failed.append("{} {}: {}".format(shot, fmt, str(exc).splitlines()[0]))
            bad.add((shot, fmt))
            continue
        left[(shot, fmt)] = len(chunks)
        jobs += [(shot, fmt, start, count) for start, count in chunks]
        if chunks:
            log("START", shot, fmt, "{} blocks, {} frames".format(len(chunks), sum(c for _, c in chunks)))

    def block(job, lane_device, lane_threads_):
        shot, fmt, start, count = job
        device = device_of(args, shot, lane_device)
        # Un carril de la tarjeta que hace una toma solo de CPU usa todos los núcleos.
        threads = lane_threads_ if lane_device == "cpu" else None
        name = "{} {} frames {}-{}".format(shot, fmt, start + 1, start + count)
        wait_for_ram(args.min_free_gb, name)
        t0 = time.time()
        ok = attempt(name, lambda: render_block(args, shot, fmt, start, count, threads, device), args.retries)
        with _lock:
            left[(shot, fmt)] -= 1
            if not ok:
                bad.add((shot, fmt))
                failed.append(name)
            last = left[(shot, fmt)] == 0 and (shot, fmt) not in bad
        if ok:
            rate = (time.time() - t0) / count
            log(
                "RENDERED",
                shot,
                fmt,
                "{}/{}".format(start + count, total_frames(shot)),
                "{:.1f}s/frame".format(rate),
                device,
            )
        if last and not finish(stage, shot, fmt, args):
            with _lock:
                failed.append("{} {} encode".format(shot, fmt))

    rates, _ = load_rates()
    cpu_lanes = sum(1 for d, _ in lanes if d == "cpu")
    queue = Blocks(jobs, args.backend == "bob-gpu", cpu_lanes, lambda shot: card_gain(rates, shot, args))

    def lane(device, threads):
        try:
            while not STOP.is_set():
                job = queue.take(device)
                if job is None:
                    return
                block(job, device, threads)
        except Exception as exc:
            log("ERROR", "lane", device, "stopped:", str(exc)[:600])
            with _lock:
                failed.append("{} lane: {}".format(device, str(exc).splitlines()[0] if str(exc) else exc))

    workers = [threading.Thread(target=lane, args=spec, daemon=True) for spec in lanes]
    for worker in workers:
        worker.start()
    try:
        while any(w.is_alive() for w in workers):
            for worker in workers:
                worker.join(0.5)
    except KeyboardInterrupt:
        # Ctrl+C también llega a los procesos de Bob; ningún carril toma otro bloque y nada queda a medias.
        STOP.set()
        raise
    # Tomas que ya tenían todos sus cuadros (o que terminó otra máquina con --shard): falta solo el video.
    for shot, fmt in pairs:
        if (shot, fmt) not in bad and not finish(stage, shot, fmt, args):
            failed.append("{} {} encode".format(shot, fmt))
        if (shot, fmt) not in bad and args.shard != (1, 1) and missing_frames(shot, fmt):
            failed.append("{} {}: blocks of the other shards".format(shot, fmt))
    return failed


def still_job(args, shot, fmt):
    at = SHOTS.get(shot, {}).get("poster", 0.6)
    if args.backend in BOB_BACKENDS:
        return bobkit.still(shot, fmt, at, STILL_SPP, device=device_of(args, shot, "gpu"))
    w, h = SIZES[fmt]
    frame = min(total_frames(shot), round(at * duration(shot) * FPS) + 1)
    folder = os.path.join(BUILD, "stills", "optix_{}_{}".format(shot, fmt))
    os.makedirs(folder, exist_ok=True)
    optix().render_chunk(shot, fmt, frame, 1, folder, STILL_SPP, (w * 4 // 3, h * 4 // 3))
    bobkit.to_jpg(os.path.join(folder, "f_{:04d}.png".format(frame)), still_jpg(shot, fmt))


def stills_stage(args):
    failed = []
    for fmt in args.formats:
        for shot in shots_of("stills", args):
            if os.path.exists(still_jpg(shot, fmt)) and not args.fresh:
                continue
            name = "still {} {}".format(shot, fmt)
            wait_for_ram(args.min_free_gb, name)
            if not attempt(name, lambda s=shot, f=fmt: still_job(args, s, f), args.retries):
                failed.append(name)
    return failed


def films_stage(args):
    failed = []
    for fmt in args.formats:
        for key in args.systems:
            gaps = [s for s in sequence(key) if missing_frames(s, fmt)]
            if gaps:
                log("SKIP film", key, fmt, "- frames missing in:", " ".join(gaps))
                failed.append("film {} {}: frames missing in {}".format(key, fmt, " ".join(gaps)))
                continue
            for lang in args.langs:
                name = "film {} {} {}".format(key, fmt, lang)
                call = (key, "--format", fmt, "--lang", lang)
                if not attempt(name, lambda c=call: python("bob/tools/make_film.py", *c, deps=FILM_DEPS), args.retries):
                    failed.append(name)
    return failed


def scroll_stage(args):
    failed = []
    for fmt in args.formats:
        for key in args.systems:
            job = "{}:{}".format(key, fmt)
            if any(missing_frames(s, fmt) for s in sequence(key)):
                log("SKIP scroll", job, "- frames missing")
                failed.append("scroll " + job)
            elif not attempt(
                "scroll " + job, lambda j=job: python("blender/make_scroll.py", j, "--source", "film"), args.retries
            ):
                failed.append("scroll " + job)
    return failed


def probe(path):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries"]
    cmd += ["stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_packets:format=duration", "-of", "json", path]
    data = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    return data["streams"][0], float(data["format"]["duration"])


def dark(path):
    """Segundos en negro del video, para detectar tomas vacías."""
    cmd = ["ffmpeg", "-v", "info", "-i", path, "-vf", "scale=320:-2,blackdetect=d=0.7:pix_th=0.03", "-an"]
    out = subprocess.run([*cmd, "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    return sum(float(v) for v in re.findall(r"black_duration:([\d.]+)", out))


def review(path, seconds):
    """Hoja con nueve cuadros repartidos, para revisar el video de un vistazo."""
    folder = os.path.join(BUILD, "review")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.basename(path)[:-4] + ".jpg")
    graph = "fps={:.5f},scale=480:-2,tile=3x3:padding=6".format(9 / seconds)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-vf", graph, "-frames:v", "1", out], check=True)


def vtt_problems(path, key, seconds):
    """Subtítulos WebVTT del comercial: cabecera, una entrada por toma, tiempos crecientes y dentro del video."""
    stamp = r"(\d\d):(\d\d):(\d\d)\.(\d\d\d)"
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return ["missing subtitles " + os.path.basename(path)]
    if not text.startswith("WEBVTT"):
        return ["subtitles without the WEBVTT header"]
    cues = []
    for m in re.finditer(stamp + r" --> " + stamp, text):
        v = [int(x) for x in m.groups()]
        cues.append((v[0] * 3600 + v[1] * 60 + v[2] + v[3] / 1000, v[4] * 3600 + v[5] * 60 + v[6] + v[7] / 1000))
    problems = []
    if len(cues) != len(sequence(key)):
        problems.append("{} subtitle cues, expected {}".format(len(cues), len(sequence(key))))
    if any(a >= b for a, b in cues) or any(b1 > a2 for (_, b1), (a2, _) in zip(cues, cues[1:])):
        problems.append("subtitle cues overlap or go backwards")
    if cues and cues[-1][1] > seconds + 0.05:
        problems.append("subtitles end at {:.2f}s, after the video".format(cues[-1][1]))
    return problems


def verify_stage(args):
    """Códec, tamaño, cuadros, duración, negros y subtítulos de cada entrega; lo que falta también cuenta."""
    expected = []
    for fmt in args.formats:
        expected += [(macro_mp4(s, fmt), fmt, duration(s), None) for s in shots_of("macros", args)]
        if not args.only:
            for key in args.systems:
                expected += [(film_mp4(key, fmt, lang), fmt, film_seconds(key), key) for lang in args.langs]
    failed = []
    for fmt in args.formats:
        for shot in shots_of("stills", args):
            if not os.path.exists(still_jpg(shot, fmt)):
                failed.append("missing " + os.path.basename(still_jpg(shot, fmt)))
    for path, fmt, seconds, key in expected:
        name = os.path.basename(path)
        if not os.path.exists(path):
            failed.append("missing " + name)
            continue
        stream, length = probe(path)
        size = (stream["width"], stream["height"])
        problems = []
        if stream["codec_name"] != "h264" or stream["pix_fmt"] != "yuv420p":
            problems.append("codec {} {}".format(stream["codec_name"], stream["pix_fmt"]))
        if size != SIZES[fmt]:
            problems.append("size {}x{}".format(*size))
        if stream["r_frame_rate"] != "{}/1".format(FPS):
            problems.append("rate " + stream["r_frame_rate"])
        if abs(length - seconds) > 0.1 or abs(int(stream["nb_read_packets"]) - round(seconds * FPS)) > 2:
            problems.append(
                "{:.2f}s and {} frames, expected {:.2f}s".format(length, stream["nb_read_packets"], seconds)
            )
        if dark(path) > 1.2:
            problems.append("black section")
        if key:
            problems += vtt_problems(path[:-4] + ".vtt", key, seconds)
        review(path, length)
        log("FAIL" if problems else "OK", name, "{:.2f}s".format(length), "; ".join(problems))
        failed += [name + ": " + p for p in problems]
    log("Contact sheets in", os.path.join(BUILD, "review"))
    return failed


def version(cmd):
    """Primera línea de la versión de una herramienta, o None si no arranca."""
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (out.stdout + out.stderr).strip().splitlines()
    return lines[0].strip() if out.returncode == 0 and lines else None


def blender_path():
    return os.environ.get("BLENDER") or shutil.which("blender") or BLENDER


def font_source():
    """De dónde saldrán Outfit y Geist para los rótulos, o None."""
    for folder in (os.environ.get("SMARTPOT_FONTS"), os.path.join(BUILD, "fonts")):
        if folder and all(os.path.exists(os.path.join(folder, f + ".ttf")) for f in ("outfit", "geist")):
            return folder
    web = os.path.join(WEB, "node_modules", "@fontsource-variable")
    pattern = os.path.join(web, "{0}", "files", "{0}-latin-wght-normal.woff2")
    if all(glob.glob(pattern.format(f)) for f in ("outfit", "geist")):
        return web
    return None


def png_mb():
    """MB de un cuadro final: medido en cuadros ya hechos, estimado con las previews o el valor típico."""
    done = sorted(glob.glob(os.path.join(BUILD, "frames", "*", "f_*.png")))[:400:8]
    if done:
        return sum(os.path.getsize(p) for p in done) / len(done) / 1e6
    previews = glob.glob(os.path.join(BUILD, "previews", "*_[0-9].png"))[:60]
    if previews:
        # Las previews tienen 960 px en el lado largo: un cuadro final tiene 4 veces sus píxeles.
        return 4 * sum(os.path.getsize(p) for p in previews) / len(previews) / 1e6
    return PNG_MB


def plan(args, stages):
    """Lo que falta por etapa: [(etapa, horas, GB, líneas, pendientes)]."""
    rates, source = load_rates()
    frame_mb = png_mb()
    mode = "both" if args.backend == "bob-gpu" else "cpu"
    out = []
    for stage in stages:
        hours, gb, lines, pending, items = 0.0, 0.0, [], [], None
        if stage in ("macros", "heroes"):
            items = []
            for fmt in args.formats:
                for shot in shots_of(stage, args):
                    try:
                        n = len(missing_frames(shot, fmt))
                    except SystemExit as exc:
                        lines.append("{:12} {:8} {}".format(shot, fmt, exc))
                        pending.append("{} {}".format(shot, fmt))
                        continue
                    h = n * rates(shot) / 3600
                    items.append((shot, n, 1.0))
                    gb += n * frame_mb / 1000
                    if n:
                        pending.append("{} {}".format(shot, fmt))
                    scene = glob.glob(os.path.join(BOB_DIR, "scenes", "*", shot + ".pipe"))
                    lines.append(
                        "{:12} {:8} {:4}/{} frames missing  {:5.2f} h{}".format(
                            shot, fmt, n, total_frames(shot), h, "" if scene else "  (no scene yet)"
                        )
                    )
            hours = device_hours(items, rates, mode, args)
            if stage == "macros":
                # Clips de la web: unos 4 MB por segundo de video a 1080p.
                gb += sum(SHOTS[s]["seconds"] for s in shots_of(stage, args)) * len(args.formats) * 0.004
        elif stage == "stills":
            todo = [(s, f) for f in args.formats for s in shots_of(stage, args) if not os.path.exists(still_jpg(s, f))]
            # 2560 px y 96 spp: 16/9 de los píxeles y 6 veces las muestras de un cuadro (el arranque no cambia).
            items = [(s, 1, 16 / 9 * STILL_SPP / shot_spp(s)) for s, _ in todo]
            hours = device_hours(items, rates, mode, args)
            gb = len(todo) * 0.03
            pending = ["still {} {}".format(s, f) for s, f in todo]
            every = len(shots_of(stage, args)) * len(args.formats)
            lines.append("{} of {} stills at {} spp missing".format(len(todo), every, STILL_SPP))
        elif stage == "films":
            segments = set()
            for key in args.systems:
                order = sequence(key)
                lines.append(
                    "{} {:6.1f}s  {} shots, {} dissolves: {}".format(
                        CODES[key], film_seconds(key), len(order), len(order) - 1, " ".join(order)
                    )
                )
                for fmt in args.formats:
                    for lang in args.langs:
                        segments |= {(s, fmt, lang) for s in order}
                        if not os.path.exists(film_mp4(key, fmt, lang)):
                            pending.append("film {} {} {}".format(key, fmt, lang))
            seconds = sum(duration(s) for s, _, _ in segments)
            gb = seconds * SEGMENT_MB_S / 1000
            # Rótulos y tramos casi sin pérdida a unas 2 veces tiempo real; el montaje final, a 1 vez.
            hours = (seconds / 2 + len(pending) * 130) / 3600
        elif stage == "scroll":
            pending = ["scroll {}:{}".format(k, f) for k in args.systems for f in args.formats]
            hours, gb = len(pending) * 2 / 60, len(pending) * 0.01
            lines.append("{} sequences of about 180 frames (make_scroll.py --plan prints them)".format(len(pending)))
        elif stage == "models":
            hours = 2 / 60
            lines.append("{} parts to GLB".format(len(bobkit.pipes("parts"))))
        elif stage == "verify":
            hours = (len(SHOTS) + len(args.systems) * len(args.langs)) * len(args.formats) * 10 / 3600
            lines.append("ffprobe, black detection, subtitles and contact sheets")
        else:
            hours = 1 / 60
            lines.append("probes what exists and writes web/catalog.json")
        out.append((stage, hours, gb, lines, pending, items))
    return out, source, frame_mb


def card_frame(rates, shot, args):
    """Segundos de la tarjeta por cuadro con --gpu-lanes carriles: la escena de uno se solapa con el trazado de otro
    hasta que la tarjeta no para."""
    return max(rates(shot, "gpu") / max(1, args.gpu_lanes), rates(shot, "busy"))


def card_gain(rates, shot, args):
    """Cuánto ahorra la tarjeta en una toma: segundos de CPU por segundo de tarjeta."""
    return rates(shot, "cpu") / max(card_frame(rates, shot, args), 1e-6)


def device_hours(items, rates, mode, args):
    """Horas de [(toma, cuadros, factor)] en la CPU, en la tarjeta o en las dos a la vez, como reparte Blocks."""
    if mode == "cpu":
        return sum(n * k * rates(s, "cpu") for s, n, k in items) / 3600
    cores = os.cpu_count() or 2
    # El carril de CPU pierde un núcleo por cada carril de la tarjeta.
    slow = cores / max(1, cores - max(1, args.gpu_lanes))
    only = sum(n * k * rates(s, "cpu") for s, n, k in items if not gpu_ok(s))
    shared = sorted((it for it in items if gpu_ok(it[0])), key=lambda it: -card_gain(rates, it[0], args))
    card = [it[1] * it[2] * card_frame(rates, it[0], args) for it in shared]
    if mode == "gpu" or args.workers <= 0:
        # Sin carril de CPU, las tomas que solo van en la CPU pasan por un carril de la tarjeta con todos los núcleos.
        return (only + sum(card)) / 3600
    cpu = [it[1] * it[2] * rates(it[0], "cpu") * slow for it in shared]
    # La tarjeta toma del principio y la CPU, tras lo suyo, del final, hasta que las dos acaban a la vez.
    card_t, cpu_t = 0.0, only * slow + sum(cpu)
    for g, c in zip(card, cpu):
        if card_t + g <= cpu_t - c:
            card_t, cpu_t = card_t + g, cpu_t - c
            continue
        share = min(1.0, max(0.0, (cpu_t - card_t) / (g + c)))
        return max(card_t + share * g, cpu_t - share * c) / 3600
    return max(card_t, cpu_t) / 3600


def load_rates():
    """Segundos por cuadro de cada toma y dispositivo: bench a tamaño final o los supuestos documentados."""
    bench = read_json(RATE_FILE)
    good = bench if bench and not bench.get("quick") else {}
    measured = {"cpu": good.get("rates", {}), "gpu": good.get("gpu_rates", {}), "busy": good.get("gpu_busy", {})}

    def mean(device, hero):
        values = [v for k, v in measured[device].items() if (k not in SHOTS) == hero]
        return sum(values) / len(values) if values else None

    pairs = [(g, measured["cpu"][k]) for k, g in measured["gpu"].items() if k in measured["cpu"]]
    ratio = sum(g for g, _ in pairs) / sum(c for _, c in pairs) if pairs else 1 / ASSUMED_GPU_SPEEDUP
    busy_pairs = [(b, measured["gpu"][k]) for k, b in measured["busy"].items() if k in measured["gpu"]]
    busy = sum(b for b, _ in busy_pairs) / sum(g for _, g in busy_pairs) if busy_pairs else ASSUMED_CARD_BUSY

    def rate(shot, device="cpu"):
        """device: "cpu", "gpu" (segundos por cuadro con un carril) o "busy" (de ellos, los que trabaja la tarjeta)."""
        hero = shot not in SHOTS
        cpu = measured["cpu"].get(shot) or mean("cpu", hero) or ASSUMED["hero" if hero else "macro"]
        if device == "cpu":
            return cpu
        # Toma sin medida en la tarjeta: la proporción media medida entre tarjeta y CPU.
        gpu = measured["gpu"].get(shot) or cpu * ratio
        return gpu if device == "gpu" else measured["busy"].get(shot) or gpu * busy

    if measured["cpu"]:
        source = "measured on {} ({})".format(good.get("host", "?"), good.get("date", "?"))
    else:
        source = "assumed {:g} s/frame per macro and {:g} per hero (tower projection); run bench on it".format(
            ASSUMED["macro"], ASSUMED["hero"]
        )
    if pairs:
        source += "; card {:.1f}x the CPU and busy {:.0f} % of its frame, measured".format(1 / ratio, busy * 100)
    else:
        source += "; card assumed {:g}x the CPU and busy {:.0f} % of its frame, run bench --backend bob-gpu".format(
            ASSUMED_GPU_SPEEDUP, ASSUMED_CARD_BUSY * 100
        )
    return rate, source


def dry_run(stages, args):
    rows, source, frame_mb = plan(args, stages)
    total_h = total_gb = 0.0
    for stage, hours, gb, lines, pending, _items in rows:
        print("== {} - {:.1f} h, {:.1f} GB, {} pending".format(stage, hours, gb, len(pending)))
        for line in lines:
            print("   " + line)
        total_h, total_gb = total_h + hours, total_gb + gb
    free = shutil.disk_usage(ROOT).free / 1e9
    print("RATES", source)
    print("FRAME {:.2f} MB per PNG".format(frame_mb))
    lanes = (
        "1 lane"
        if args.backend != "bob-gpu"
        else "{} card lane(s) and {} CPU lane(s)".format(args.gpu_lanes, args.workers)
    )
    print(
        "TOTAL {:.1f} h with {}, {:.1f} GB needed, {:.0f} GB free{}".format(
            total_h, lanes, total_gb, free, "" if free > total_gb * 1.2 else " - NOT ENOUGH DISK"
        )
    )
    if args.backend == "bob-gpu":
        rates, _ = load_rates()
        rest = sum(h for _, h, _, _, _, items in rows if items is None)
        for label, mode in (("CPU only", "cpu"), ("card only", "gpu"), ("card + CPU", "both")):
            frames = sum(device_hours(items, rates, mode, args) for _, _, _, _, _, items in rows if items is not None)
            print("COMPARE {:10} {:.1f} h".format(label, frames + rest))
    return []


def doctor(args):
    """Requisitos de la máquina de render; cada fallo dice cómo arreglarlo."""
    failed = []

    def need(ok, problem, fix):
        if not ok:
            failed.append("{} - fix: {}".format(problem, fix))
        return ok

    tools = (
        ("bob", [BOB, "--version"], "1.2.1", "install Bob 1.2.1 and put bob in PATH, or set BOB to bob.exe"),
        ("ffmpeg", ["ffmpeg", "-version"], None, "install a full ffmpeg build (winget install Gyan.FFmpeg)"),
        ("ffprobe", ["ffprobe", "-version"], None, "install a full ffmpeg build (winget install Gyan.FFmpeg)"),
        ("magick", ["magick", "-version"], None, "install ImageMagick 7 (winget install ImageMagick.ImageMagick)"),
        ("uv", ["uv", "--version"], None, "install uv (winget install astral-sh.uv) and open a new terminal"),
        ("git lfs", ["git", "lfs", "version"], None, "install Git LFS (winget install GitHub.GitLFS), git lfs install"),
    )
    for name, cmd, wanted, fix in tools:
        first = version(cmd)
        if need(first, name + " does not run", fix) and need(
            not wanted or wanted in first, "{} is {}, expected {}".format(name, first, wanted), fix
        ):
            log("TOOL", name, "-", first[:100])
    if args.backend == "bob-gpu":
        fix = (
            "copy bob-gpu-windows-x86_64.exe of Bob 1.2.1 next to bob.exe as bob-gpu.exe (SHA-256 f94214af...f468, "
            "see the runbook), or set BOB_GPU to its full path"
        )
        first = version([bobkit.BOB_GPU, "version"])
        if need(first, "bob-gpu does not run", fix) and need(
            "1.2.1" in first, "bob-gpu is {}, expected 1.2.1 (the same version as bob)".format(first), fix
        ):
            log("TOOL", "bob-gpu", "-", first[:100])
            listed = subprocess.run(
                [bobkit.BOB_GPU, "devices"], capture_output=True, text=True, encoding="utf-8", errors="replace"
            ).stdout
            card = next((line.strip() for line in listed.splitlines() if "used by --gpu" in line), None)
            if need(card, "bob-gpu finds no graphics card", "install the current NVIDIA driver; bob-gpu devices"):
                log("CARD", card)
    if shutil.which("ffmpeg"):
        name = bobkit.encoder()
        log("ENCODER", "h264_nvenc" if name == "nvenc" else "libx264 (NVENC unavailable: videos encode on the CPU)")
    gpu = version(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"])
    log("GPU", gpu or "no NVIDIA GPU found (only needed for NVENC and blender-optix)")
    if args.backend == "blender-optix":
        need(gpu, "blender-optix needs an NVIDIA GPU", "install the NVIDIA driver; check with nvidia-smi")
        try:
            optix()
        except SystemExit as exc:
            need(False, str(exc), "add optix_bridge.py next to render_suite.py or use --backend bob")
    blender = blender_path()
    first = version([blender, "--version"]) if os.path.exists(blender) or shutil.which(blender) else None
    log("BLENDER", first or "not found at " + blender)
    if first:
        need("Blender 5.3" in first, "Blender is {}, expected 5.3".format(first), "install Blender 5.3 or set BLENDER")
    fonts = font_source()
    log("FONTS", fonts or "missing")
    need(
        fonts,
        "Outfit and Geist fonts for the captions are missing",
        "copy outfit.ttf and geist.ttf to build/bob/fonts, set SMARTPOT_FONTS to a folder with them, "
        "or run bun install in SmartPot-Web",
    )
    if shutil.which("uv"):
        withs = [a for d in FILM_DEPS for a in ("--with", d)]
        code = "import PIL, fontTools, brotli; print('ok')"
        deps = version(["uv", "run", "-q", "--no-project", *withs, "python", "-c", code])
        need(
            deps == "ok",
            "uv cannot load pillow, fonttools and brotli for the films",
            "run the films once with internet access: uv run --no-project --with pillow --with fonttools "
            "--with brotli python bob/tools/make_film.py --list",
        )
    refs = set()
    for path in glob.glob(os.path.join(BOB_DIR, "**", "*.pipe"), recursive=True):
        with open(path, encoding="utf-8") as fh:
            refs |= set(re.findall(r'"@tex/([\w-]+)\.png"', fh.read()))
    for name in sorted(refs):
        tool = TEXTURE_TOOL.get(name, "make_textures.py")
        need(
            os.path.exists(os.path.join(BOB_DIR, "textures", name + ".png")),
            "missing texture bob/textures/{}.png".format(name),
            "uv run --no-project --with numpy --with pillow python bob/tools/" + tool,
        )
    export = '"{}" -b --factory-startup -P bob/tools/export_systems.py -- pot nft tower raft'.format(BLENDER)
    parts = "uv run --no-project --with pillow python bob/tools/make_hero_parts.py"
    for key in ALL:
        folder = os.path.join(BUILD, "systems", key)
        meshes = glob.glob(os.path.join(folder, "*.obj"))
        ok = need(
            meshes and os.path.exists(os.path.join(folder, "system.json")),
            "missing system meshes build/bob/systems/{}".format(key),
            "{} and then {}".format(export, parts),
        )
        ok = ok and need(
            os.path.exists(os.path.join(BOB_DIR, "scenes", "hero", "_systems", key + ".pipe")),
            "missing bob/scenes/hero/_systems/{}.pipe".format(key),
            parts,
        )
        if ok:
            log("SYSTEM", key, "{} meshes".format(len(meshes)))
    if not first and failed and any("system meshes" in f for f in failed):
        need(False, "Blender 5.3 not found", "install Blender 5.3 or set BLENDER to blender.exe")
    scenes = [*SHOTS, *("{}_{}".format(kind, key) for key in ALL for kind in HEROES)]
    for shot in scenes:
        try:
            path = bobkit.scene_path(shot)
        except SystemExit:
            folder = "micro" if shot in SHOTS else "hero"
            need(
                False, "missing scene " + shot, "add bob/scenes/{}/{}.pipe (see bob/SHOT_BIBLE.md)".format(folder, shot)
            )
            continue
        try:
            bobkit.compose(path)
            have = bobkit.scene_dur(path)
        except SystemExit as exc:
            need(False, "scene {} does not compose: {}".format(shot, exc), "see the message, then bobkit.py check")
            continue
        need(
            have is not None and abs(have - duration(shot)) < 1e-6,
            "scene {} has DUR = {}, shots.py says {:g} s".format(shot, have, duration(shot)),
            "set DUR = {:g} in {}".format(duration(shot), os.path.relpath(path, ROOT).replace(os.sep, "/")),
        )
    stages = [s for s in STAGES if s in ("macros", "heroes", "stills", "films", "scroll", "models")]
    rows, _source, frame_mb = plan(args, stages)
    needed = sum(row[2] for row in rows)
    free = shutil.disk_usage(ROOT).free / 1e9
    log("DISK {:.0f} GB free, {:.1f} GB needed ({:.2f} MB per frame)".format(free, needed, frame_mb))
    need(
        free > needed * 1.2 + 5,
        "{:.0f} GB free on the disk of the repo, {:.0f} GB needed with margin".format(free, needed * 1.2 + 5),
        "free space on that drive or move the repo to a larger disk",
    )
    ram, total = memory()
    if ram is not None:
        log("RAM {:.1f} GB free of {:.1f} GB, CPU threads {}".format(ram, total, os.cpu_count()))
        need(total >= 12, "only {:.0f} GB of RAM".format(total), "render with one lane and close other programs")
        need(
            ram >= args.min_free_gb,
            "{:.1f} GB of RAM free, lanes wait below {:g} GB".format(ram, args.min_free_gb),
            "close other programs or lower --min-free-gb",
        )
    return failed


RENDER_LINE = re.compile(r"^render backend=gpu .*?\bspp=(\d+)", re.M)
TIMING = re.compile(r"\b(as|trace|finish)=([\d.]+)(ms|s)\b")


def card_busy(report, spp):
    """Segundos que la tarjeta trabaja en un cuadro, de la línea render de bob-gpu. Con shutter traza en pasadas de
    pocas muestras (la línea muestra una), cada una con su estructura de aceleración."""
    match = RENDER_LINE.search(report)
    if not match:
        return None
    line = report[match.start() :].split("\n", 1)[0]
    parts = {k: float(v) / (1000 if unit == "ms" else 1) for k, v, unit in TIMING.findall(line)}
    passes = max(1, spp // max(1, int(match.group(1))))
    one = parts.get("trace", 0.0) + parts.get("finish", 0.0) + (parts.get("as", 0.0) if passes > 1 else 0.0)
    return round(passes * one, 2)


def bench_bob(shot, size, spp, device, folder):
    """Segundos por cuadro de un bloque de producción: uno y dos cuadros separan el arranque del proceso. En la tarjeta,
    también los segundos que ella trabaja por cuadro (el resto es la escena en un núcleo)."""
    middle = total_frames(shot) // 2
    walls, busy = [], None
    for frames in (1, 2):
        start = time.time()
        # Sin -q en la tarjeta: la línea render trae los tiempos de la tarjeta.
        quiet = [] if device == "gpu" and frames == 1 else ["-q"]
        report = bobkit.run_bob(
            [*quiet, *bobkit.scene_args(shot, "desktop", (middle - 1) / FPS), "--frames", str(frames)]
            + ["--fps", str(FPS), "--spp", str(spp), "--size", "{}x{}".format(*size)]
            + ["--render", os.path.join(folder, "{}_{}.png".format(shot, device))]
            + [bobkit.compiled(bobkit.scene_path(shot))],
            device=device,
        )
        walls.append(time.time() - start)
        if quiet == []:
            busy = card_busy(report, spp)
    per = max(walls[1] - walls[0], 0.01)
    startup = max(walls[0] - per, 0.0)
    # Un bloque reparte el arranque (proceso, mallas y, en la tarjeta, sus programas) entre sus 12 cuadros.
    return round(per + startup / bobkit.CHUNK, 2), startup, busy


def bench(args):
    """Un cuadro a mitad de toma de macros ligeras, medias y pesadas y de dos escenas de sistema; con bob-gpu, en los
    dos dispositivos."""
    folder = os.path.join(BUILD, "bench")
    os.makedirs(folder, exist_ok=True)
    devices = ("cpu", "gpu") if args.backend == "bob-gpu" else ("cpu",)
    rates = {device: {} for device in devices}
    busy = {}
    size = (480, 270) if args.quick else SIZES["desktop"]
    for shot in args.only or BENCH:
        spp = 4 if args.quick else args.spp or shot_spp(shot)
        for device in devices:
            if device == "gpu" and not gpu_ok(shot):
                continue
            if args.backend in BOB_BACKENDS:
                rates[device][shot], startup, card = bench_bob(shot, size, spp, device, folder)
                note = "(process start {:.1f} s, shared by a block of {})".format(startup, bobkit.CHUNK)
                if card is not None:
                    busy[shot] = min(card, rates[device][shot])
                    note += ", card busy {:.1f} s of it".format(busy[shot])
            else:
                start = time.time()
                optix().render_chunk(shot, "desktop", total_frames(shot) // 2, 1, folder, spp, size)
                rates[device][shot], note = round(time.time() - start, 2), ""
            log("BENCH", shot, device, "{}x{} {} spp".format(*size, spp), rates[device][shot], "s/frame", note)
    data = {
        "quick": args.quick,
        "backend": args.backend,
        "size": list(size),
        "host": platform.node(),
        "threads": os.cpu_count(),
        "date": now(),
        "rates": rates["cpu"],
        "gpu_rates": rates.get("gpu", {}),
        "gpu_busy": busy,
    }
    write_json(QUICK_FILE if args.quick else RATE_FILE, data)
    log("BENCH saved to", QUICK_FILE if args.quick else RATE_FILE)
    return []


def run(stage, args):
    if stage in ("macros", "heroes"):
        return frames_stage(stage, args)
    if stage == "models":
        return [] if attempt("models", bobkit.export, args.retries) else ["models"]
    if stage == "catalog":
        return [] if attempt("catalog", lambda: python("blender/make_catalog.py"), args.retries) else ["catalog"]
    return {"stills": stills_stage, "films": films_stage, "scroll": scroll_stage, "verify": verify_stage}[stage](args)


def choices(text, allowed, what):
    picked = [v for v in text.split(",") if v] if text else list(allowed)
    wrong = [v for v in picked if v not in allowed]
    if wrong:
        raise SystemExit("unknown {}: {} (use {})".format(what, ", ".join(wrong), ", ".join(allowed)))
    return picked


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stages", help="all, doctor, bench or a comma list of: " + ", ".join(STAGES))
    ap.add_argument("--only", default="", help="Shot ids, comma separated")
    ap.add_argument("--systems", default="", help="pot,nft,tower,raft")
    ap.add_argument("--formats", default="", help="desktop,mobile")
    ap.add_argument("--langs", default="", help="es,en")
    ap.add_argument("--spp", type=int, default=None, help="Samples per pixel; each shot has its own default")
    ap.add_argument("--shard", default="1/1", help="Share of the frame blocks for this machine, e.g. 1/2")
    ap.add_argument(
        "--workers",
        type=int,
        default=1,
        help="CPU render lanes (Bob processes at once; 1 is best at 1080p, 0 = card only)",
    )
    ap.add_argument("--backend", choices=("bob", "bob-gpu", "blender-optix"), default="bob")
    ap.add_argument(
        "--gpu-lanes", type=int, default=2, help="With bob-gpu: lanes on the graphics card (2 keep a fast card busy)"
    )
    ap.add_argument("--min-free-gb", type=float, default=3.0, help="A lane waits while free RAM is below this")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--quick", action="store_true", help="bench at 480x270 and 4 spp (tests the code path)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true", help="Keep finished work (default)")
    ap.add_argument("--fresh", action="store_true", help="Redo the selected frames and stills")
    args = ap.parse_args()
    if args.resume and args.fresh:
        ap.error("--resume and --fresh are opposites")
    args.systems = choices(args.systems, ALL, "system")
    args.formats = choices(args.formats, FORMATS, "format")
    args.langs = choices(args.langs, LANGS, "language")
    known = [*SHOTS, *("{}_{}".format(k, s) for s in ALL for k in HEROES), "open_ctl"]
    args.only = choices(args.only, known, "shot") if args.only else []
    args.shard = tuple(int(v) for v in args.shard.split("/"))
    if args.stages in ("doctor", "bench"):
        start = time.time()
        failed = {"doctor": doctor, "bench": bench}[args.stages](args)
        update_status(args, args.stages, "pending" if failed else "done", failed, start)
    else:
        stages = [s for s in STAGES if s in choices("" if args.stages == "all" else args.stages, STAGES, "stage")]
        if args.dry_run:
            return dry_run(stages, args)
        if args.backend == "blender-optix" and set(stages) & {"macros", "heroes", "stills"}:
            optix()
        lanes = " ".join(device + ("" if t is None else ":{}t".format(t)) for device, t in lanes_of(args))
        log("SUITE", " ".join(stages), "backend", args.backend, "lanes", lanes, "encoder", bobkit.encoder())
        failed = []
        for stage in stages:
            start = time.time()
            log("STAGE", stage)
            update_status(args, stage, "running", started=start)
            try:
                pending = run(stage, args)
            except KeyboardInterrupt:
                update_status(args, stage, "interrupted", started=start)
                log("STOPPED", stage, "- run the same command to resume")
                raise SystemExit(130) from None
            update_status(args, stage, "pending" if pending else "done", pending, start)
            failed += pending
            log("STAGE", stage, "done in {:.1f} min".format((time.time() - start) / 60))
    for item in failed:
        log("PENDING", item)
    again = "fix them and run doctor again" if args.stages == "doctor" else "run the same command again"
    log("DONE" if not failed else "{} items pending: {}".format(len(failed), again))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
