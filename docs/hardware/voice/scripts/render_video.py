"""Fases 2 y 3: sintetiza cada escena con la voz congelada, la encaja en su tramo y la une al comercial.

Uso:  python scripts/render_video.py [--systems SP-POT] [--langs es] [--only 05_respuesta] [--takes 3] [--redo]
      python scripts/render_video.py --mux   # además escribe la pista en los MP4 de ../videos
"""

import argparse
import difflib
import json
import pathlib
import re
import shutil
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor

import librosa
import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parent.parent
VIDEOS = ROOT.parent / "videos"
LANG = {"es": "Spanish", "en": "English"}
SR = 48000
DURATION = 54.0
LEAD, TAIL = 0.35, 0.2  # silencio al entrar y al salir de cada tramo
MAX_TEMPO = 1.12
LUFS, PEAK = -14.0, -1.5


def ff(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stderr  # fmt: skip


def loudness(path):
    err = ff("-i", path, "-af", f"loudnorm=I={LUFS}:TP={PEAK}:LRA=11:print_format=json", "-f", "null", "-")
    return json.loads(err[err.rindex("{") : err.rindex("}") + 1])


def spoken(text, say):
    for k, v in say.items():
        text = text.replace(k, v)
    return text


def plain(text):
    return re.sub(r"[^\w ]", "", text.lower().replace("-", " "))


def trim(y, sr, margin=0.07):
    _, (a, b) = librosa.effects.trim(y, top_db=38)
    m = int(margin * sr)
    y = y[max(0, a - m) : b + m].copy()
    n = int(0.02 * sr)
    y[:n] *= np.linspace(0, 1, n)
    y[-n:] *= np.linspace(1, 0, n)
    return y


def _init():
    global _asr
    from faster_whisper import WhisperModel

    _asr = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2)


def judge(path, lang, say, text, room):
    """Puntúa una toma: que se entienda todo y que quepa en su tramo."""
    y, sr = sf.read(path, dtype="float32")
    dur = len(y) / sr
    heard = " ".join(s.text.strip() for s in _asr.transcribe(librosa.resample(y, orig_sr=sr, target_sr=16000), language=lang)[0])
    match = max(difflib.SequenceMatcher(None, plain(heard), plain(t)).ratio() for t in (say, text))
    f0 = float(np.nanmedian(librosa.yin(y, fmin=60, fmax=350, sr=sr)))
    return {"score": match - 1.5 * max(0.0, dur / room - 1), "dur": round(dur, 2), "room": round(room, 2),
            "match": round(match, 3), "f0": round(f0), "heard": heard}  # fmt: skip


def good(info):
    return info["match"] >= 0.93 and info["dur"] <= info["room"] * 1.06


def takes(jobs, count, redo, batch, rounds=3):
    """Genera `count` tomas por escena en lotes; solo repite, con otra semilla, las escenas sin una toma buena."""
    todo = [j for j in jobs if redo or not j["pick"].exists()]
    if not todo:
        return
    import torch
    from qwen_tts import Qwen3TTSModel

    began = time.time()
    with ProcessPoolExecutor(3, initializer=_init) as pool:
        model = Qwen3TTSModel.from_pretrained(
            "Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa"
        )
        # Sin este tope, Windows desborda la VRAM a la RAM y todo va mucho más lento; así salta el error y baja el lote.
        torch.cuda.set_per_process_memory_fraction(0.88)
        codec = model.model.speech_tokenizer
        decode_all = codec.decode

        def decode(items):
            """Decodifica de a un audio: el lote entero es lo que dispara la VRAM."""
            torch.cuda.empty_cache()
            out = [decode_all([item]) for item in items]
            return [w[0] for w, _ in out], out[0][1]

        codec.decode = decode
        prompts = {}
        for lang in {j["lang"] for j in todo}:
            master = ROOT / "voice" / f"smartpot_master_{lang}.wav"
            prompts[lang] = model.create_voice_clone_prompt(
                ref_audio=str(master), ref_text=master.with_suffix(".txt").read_text(encoding="utf-8").strip(),
                x_vector_only_mode=False,
            )[0]  # fmt: skip
        best = {}
        for r in range(rounds):
            missing = [j for j in todo if j["pick"] not in best or not good(best[j["pick"]][0])]
            if not missing:
                break
            queue = sorted(((j, r * count + k) for j in missing for k in range(count)), key=lambda q: len(q[0]["say"]))
            checks = []
            while queue:
                part = queue[-batch:]
                torch.manual_seed(part[0][0]["seed"] + part[0][1])
                try:
                    wavs, sr = model.generate_voice_clone(
                        text=[j["say"] for j, _ in part], language=[LANG[j["lang"]] for j, _ in part],
                        voice_clone_prompt=[prompts[j["lang"]] for j, _ in part], max_new_tokens=260,
                    )  # fmt: skip
                except torch.cuda.OutOfMemoryError:
                    if batch == 1:
                        raise
                    batch = max(1, batch // 2)
                    torch.cuda.empty_cache()
                    print("VRAM justa: lote", batch, flush=True)
                    continue
                del queue[-len(part) :]
                torch.cuda.empty_cache()
                for (j, k), wav in zip(part, wavs):
                    j["pick"].parent.mkdir(parents=True, exist_ok=True)
                    tmp = j["pick"].with_suffix(f".take{k}.wav")
                    y = trim(np.asarray(wav, dtype=np.float32), sr)
                    sf.write(tmp, y, sr)
                    checks.append((j, k, tmp, pool.submit(judge, tmp, j["lang"], j["say"], j["text"], j["room"])))
                print(f"{time.time() - began:.0f}s ronda {r + 1}: quedan {len(queue)} tomas,",
                      f"VRAM {torch.cuda.max_memory_reserved() / 1e9:.1f} GB", flush=True)  # fmt: skip
            for j, k, tmp, check in checks:
                info = {"take": k, **check.result()}
                if j["pick"] not in best or info["score"] > best[j["pick"]][0]["score"]:
                    best[j["pick"]] = (info, tmp)
        del model
        torch.cuda.empty_cache()
    for j in todo:
        info, tmp = best[j["pick"]]
        shutil.copyfile(tmp, j["pick"])
        j["pick"].with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        print("ok " if good(info) else "REV", j["code"], j["lang"], j["id"], json.dumps(info, ensure_ascii=False))


def stamp(t):
    ms = round(t * 1000)
    return "{:02d}:{:02d}:{:02d},{:03d}".format(ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def assemble(jobs, out):
    clips = out / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    track = np.zeros(int(DURATION * SR), dtype=np.float32)
    timeline, srt = [], []
    for n, j in enumerate(jobs, 1):
        dur = sf.info(j["pick"]).duration
        tempo = max(1.0, dur / j["room"])
        if tempo > MAX_TEMPO:
            raise SystemExit(f"{j['code']} {j['lang']} {j['id']}: {dur:.2f} s no cabe en {j['room']:.2f} s")
        gain = LUFS - float(loudness(j["pick"])["input_i"])
        clip = clips / (j["id"] + ".wav")
        ff("-i", j["pick"], "-af", f"atempo={tempo:.4f},volume={gain:.2f}dB,alimiter=limit=0.84:level=0,"
           f"aresample={SR}", "-ac", 1, "-c:a", "pcm_s16le", clip)  # fmt: skip
        y, _ = sf.read(clip, dtype="float32")
        start = j["start"] + LEAD
        a = int(start * SR)
        track[a : a + len(y)] += y
        end = start + len(y) / SR
        assert end <= j["end"], (j["id"], end)
        timeline.append({"id": j["id"], "start_sec": round(start, 3), "end_sec": round(end, 3),
                         "duration_sec": round(end - start, 3), "tempo": round(tempo, 3), "text": j["text"]})  # fmt: skip
        srt.append(f"{n}\n{stamp(start)} --> {stamp(end)}\n{j['text']}\n")
    raw = out / "raw.wav"
    sf.write(raw, track, SR, subtype="FLOAT")
    m = loudness(raw)
    master = out / "master_narration.wav"
    ff("-i", raw, "-af", f"loudnorm=I={LUFS}:TP={PEAK}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
       f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
       "-ar", SR, "-ac", 1, "-c:a", "pcm_s16le", master)  # fmt: skip
    raw.unlink()
    (out / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "subtitles.srt").write_text("\n".join(srt), encoding="utf-8")
    final = loudness(master)
    print("MASTER", out.relative_to(ROOT), final["input_i"], "LUFS", final["input_tp"], "dBTP",
          "tempo max", max(t["tempo"] for t in timeline), flush=True)  # fmt: skip
    return master


def mux(video, audio, lang):
    """Copia el video sin recodificar y pone (o reemplaza) la pista de voz."""
    tmp = video.with_name(video.name + ".partial")
    ff("-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
       "-ac", 2, "-metadata:s:a:0", "language=" + {"es": "spa", "en": "eng"}[lang], "-movflags", "+faststart",
       "-f", "mp4", tmp)  # fmt: skip
    tmp.replace(video)
    print("MUX", video.name, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", nargs="+", default=["SP-POT", "SP-TWR", "SP-NFT", "SP-RFT"])
    ap.add_argument("--langs", nargs="+", default=["es", "en"])
    ap.add_argument("--only", nargs="+", help="ids de escena que se vuelven a sintetizar")
    ap.add_argument("--takes", type=int, default=2)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--redo", action="store_true", help="repite las tomas aunque existan")
    ap.add_argument("--mux", action="store_true")
    args = ap.parse_args()
    groups = []
    for code in args.systems:
        data = json.loads((ROOT / "videos" / code / "script.json").read_text(encoding="utf-8"))
        for lang in args.langs:
            out = ROOT / "videos" / code / "out" / lang
            groups.append((code, lang, out, [
                {**s, "code": code, "lang": lang, "say": spoken(s["text"], data["say"][lang]),
                 "room": s["end"] - s["start"] - LEAD - TAIL, "pick": out / "takes" / (s["id"] + ".wav")}
                for s in data["scenes"][lang]
            ]))  # fmt: skip
    every = [j for g in groups for j in g[3]]
    takes([j for j in every if not args.only or j["id"] in args.only], args.takes, args.redo or bool(args.only), args.batch)
    for code, lang, out, jobs in groups:
        master = assemble(jobs, out)
        if args.mux:
            for fmt in ("desktop", "mobile"):
                mux(VIDEOS / f"SmartPot_{code}_ad_{fmt}_{lang}.mp4", master, lang)


if __name__ == "__main__":
    main()
