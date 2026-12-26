#!/usr/bin/env python3
"""Reproducible TLC model checker runner for the SmartPotTech formal verification suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_MANIFEST = SCRIPT_DIR / "manifest.json"
DEFAULT_SUITE = SCRIPT_DIR / "suite.json"

def _windows_java_candidates() -> list[str]:
    if os.name != "nt":
        return []
    found: list[str] = []
    search_roots = [Path.home() / "Tools"]
    if program_files := os.environ.get("ProgramFiles"):
        search_roots.append(Path(program_files) / "Eclipse Adoptium")
    for root in search_roots:
        if root.is_dir():
            for java_exe in sorted(root.glob("*/bin/java.exe"), reverse=True):
                if java_exe.is_file():
                    found.append(str(java_exe))
    return found

# Patrones de salida de TLC para extraer métricas y acciones sin cobertura.
RE_STATES = re.compile(
    r"(?P<gen>\d+)\s+states generated,\s+(?P<dist>\d+)\s+distinct states found,\s+(?P<left>\d+)\s+states left"
)
RE_DEPTH = re.compile(r"The depth of the complete state graph search is (?P<depth>\d+)\.")
RE_COVERAGE_ACTION = re.compile(
    r"^<(?P<action>[A-Za-z0-9_]+)\s+line\s+(?P<line>\d+),\s+col\s+\d+\s+to\s+line\s+\d+,\s+col\s+\d+\s+of\s+module\s+(?P<mod>[A-Za-z0-9_]+)>:\s+(?P<init>\d+):(?P<distinct>\d+)\s*$"
)
RE_COVERAGE_SUB = re.compile(
    r"^\s+line\s+\d+,\s+col\s+\d+.*:\s+(?P<count>\d+)\s*$"
)
RE_VIOLATED_INV = re.compile(r"Error:\s+Invariant\s+(?P<name>[A-Za-z0-9_]+)\s+is violated\.")
RE_VIOLATED_PROP = re.compile(r"Error:\s+Temporal properties were violated\.")
RE_DEADLOCK = re.compile(r"Error:\s+Deadlock reached\.")
RE_ACTION_PROP = re.compile(r"Error:\s+Action property\s+(?P<name>[A-Za-z0-9_]+)\s+is violated\.")
RE_JAVA_VERSION = re.compile(r'version\s+"(?P<major>\d+)(?:\.\d+)?')


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_java(java_bin: str) -> int | None:
    try:
        proc = subprocess.run(
            [java_bin, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = f"{proc.stdout}\n{proc.stderr}"
    match = RE_JAVA_VERSION.search(output)
    if not match:
        return None
    return int(match.group("major"))


def find_java(min_version: int) -> tuple[str, int]:
    candidates: list[str] = []
    if env_java := os.environ.get("SMARTPOT_JAVA"):
        candidates.append(env_java)
    if java_home := os.environ.get("JAVA_HOME"):
        suffix = "java.exe" if os.name == "nt" else "java"
        candidates.append(str(Path(java_home) / "bin" / suffix))
    candidates.extend(_windows_java_candidates())
    if path_java := shutil.which("java"):
        candidates.append(path_java)

    for candidate in candidates:
        version = probe_java(candidate)
        if version is not None and version >= min_version:
            return candidate, version
    raise RuntimeError(f"No Java runtime >= {min_version} found (checked {candidates})")


def ensure_artifacts(manifest: dict[str, Any], cache_dir: Path) -> dict[str, Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    resolved: dict[str, Path] = {}
    for filename, meta in manifest["artifacts"].items():
        target = cache_dir / filename
        expected_sha = meta["sha256"].lower()
        if target.is_file():
            actual = sha256_file(target)
            if actual == expected_sha:
                resolved[filename] = target
                continue
            # El artefacto en caché no coincide con el hash fijado: se reemplaza.
            target.unlink()

        print(f"Downloading {filename} ({meta['release']})...", flush=True)
        tmp = target.with_suffix(".tmp")
        req = urllib.request.Request(meta["url"], headers={"User-Agent": "SmartPot-Formal/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
            shutil.copyfileobj(resp, out)
        actual = sha256_file(tmp)
        if actual != expected_sha:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(
                f"SHA-256 mismatch for {filename}: expected {expected_sha}, got {actual}"
            )
        tmp.replace(target)
        resolved[filename] = target
    return resolved


def parse_tlc_output(output: str, main_module: str) -> dict[str, Any]:
    states_gen = 0
    states_dist = 0
    diameter = 0
    dead_actions: list[str] = []
    violated: list[str] = []
    action_hits: dict[str, int] = {}

    for line in output.splitlines():
        if m := RE_STATES.search(line):
            states_gen = int(m.group("gen"))
            states_dist = int(m.group("dist"))
        if m := RE_DEPTH.search(line):
            diameter = int(m.group("depth"))
        if m := RE_VIOLATED_INV.search(line):
            violated.append(m.group("name"))
        if m := RE_ACTION_PROP.search(line):
            violated.append(m.group("name"))
        if RE_VIOLATED_PROP.search(line):
            violated.append("TemporalProperty")
        if RE_DEADLOCK.search(line):
            violated.append("Deadlock")
        if m := RE_COVERAGE_ACTION.match(line):
            action = m.group("action")
            mod = m.group("mod")
            distinct = int(m.group("distinct"))
            init = int(m.group("init"))
            key = f"{mod}.{action}"
            action_hits[key] = action_hits.get(key, 0) + distinct + init
            if mod == main_module and action != "Init" and distinct == 0 and init == 0:
                dead_actions.append(key)

    return {
        "states_generated": states_gen,
        "distinct_states": states_dist,
        "diameter": diameter,
        "dead_actions": sorted(set(dead_actions)),
        "action_hits": action_hits,
        "violated": violated,
    }


def run_single(
    java_bin: str,
    classpath: str,
    spec_path: Path,
    cfg_path: Path,
    *,
    check_deadlock: bool = True,
    coverage: int = 1,
    workers: str = "auto",
    expect_fail: str | None = None,
    allow_dead_actions: list[str] | None = None,
    extra_env: dict[str, str] | None = None,
    jvm_props: dict[str, str] | None = None,
    heap: str = "2g",
    timeout_s: int = 300,
) -> dict[str, Any]:
    spec_path = spec_path.resolve()
    cfg_path = cfg_path.resolve()
    if not spec_path.is_file():
        raise FileNotFoundError(f"TLA+ spec not found: {spec_path}")
    if not cfg_path.is_file():
        raise FileNotFoundError(f"TLC config not found: {cfg_path}")

    allow_dead = set(allow_dead_actions or [])
    started = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="smartpot-tlc-") as meta_dir:
        cmd = [
            java_bin,
            f"-Xmx{heap}",
            "-XX:+UseParallelGC",
        ]
        for k, v in (jvm_props or {}).items():
            cmd.append(f"-D{k}={v}")
        cmd.extend([
            "-cp",
            classpath,
            "tlc2.TLC",
            "-workers",
            str(workers),
            "-cleanup",
            "-noGenerateSpecTE",
            "-metadir",
            meta_dir,
            "-config",
            str(cfg_path),
        ])
        if not check_deadlock:
            cmd.append("-deadlock")
        if coverage > 0:
            cmd.extend(["-coverage", str(coverage)])
        cmd.append(str(spec_path))

        env = os.environ.copy()
        if extra_env:
            env.update(extra_env)
        # Permite resolver módulos compartidos sin contaminar el directorio de trabajo.
        tla_libs = [str(spec_path.parent)]
        if existing := env.get("TLA_LIBRARY"):
            tla_libs.append(existing)
        env["TLA_LIBRARY"] = os.pathsep.join(tla_libs)

        proc = subprocess.run(
            cmd,
            cwd=str(spec_path.parent),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    duration = round(time.perf_counter() - started, 3)
    combined = f"{proc.stdout}\n{proc.stderr}"
    parsed = parse_tlc_output(combined, spec_path.stem)
    effective_dead = [a for a in parsed["dead_actions"] if a not in allow_dead]

    if expect_fail:
        matched = expect_fail in parsed["violated"] or expect_fail in combined
        ok = proc.returncode != 0 and matched
        verdict = "CAUGHT" if ok else "UNCAUGHT"
        error_detail = (
            None
            if ok
            else f"Expected violation '{expect_fail}', got exit={proc.returncode}, violated={parsed['violated']}"
        )
    else:
        ok = proc.returncode == 0 and not parsed["violated"] and not effective_dead
        verdict = "PASS" if ok else "FAIL"
        reasons: list[str] = []
        if proc.returncode != 0:
            reasons.append(f"exit={proc.returncode}")
        if parsed["violated"]:
            reasons.append(f"violated={parsed['violated']}")
        if effective_dead:
            reasons.append(f"dead_actions={effective_dead}")
        error_detail = "; ".join(reasons) if reasons else None

    return {
        "spec": spec_path.name,
        "cfg": cfg_path.name,
        "expect_fail": expect_fail,
        "exit_code": proc.returncode,
        "states_generated": parsed["states_generated"],
        "distinct_states": parsed["distinct_states"],
        "diameter": parsed["diameter"],
        "duration_s": duration,
        "dead_actions": effective_dead,
        "violated": parsed["violated"],
        "verdict": verdict,
        "ok": ok,
        "error": error_detail,
        "output_tail": "\n".join(combined.strip().splitlines()[-40:]),
    }


def resolve_repo_path(workspace_root: Path, rel: str) -> Path:
    path = Path(rel)
    if path.is_absolute():
        return path
    return (workspace_root / path).resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SmartPotTech TLA+ specifications with TLC.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--suite", type=Path, default=None, help="JSON suite file listing specs/mutations")
    parser.add_argument("--spec", type=Path, default=None, help="Single .tla file to model check")
    parser.add_argument("--cfg", type=Path, default=None, help="Matching .cfg file for --spec")
    parser.add_argument("--expect-fail", default=None, help="Expected violation name for negative mutations")
    parser.add_argument("--no-deadlock-check", action="store_true", help="Pass -deadlock to TLC")
    parser.add_argument("--coverage", type=int, default=1)
    parser.add_argument("--workers", default="auto")
    parser.add_argument("--heap", default="2g")
    parser.add_argument("--filter", default=None, help="Substring filter for suite entry names")
    parser.add_argument("--kind", choices=("all", "positive", "mutation", "trace"), default="all")
    parser.add_argument("--report", type=Path, default=None, help="Write structured JSON report to this path")
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument("--workspace-root", type=Path, default=None)
    parser.add_argument("--trace-file", type=Path, default=None, help="Trace JSON path exposed via JSON env var")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    java_bin, java_ver = find_java(manifest.get("java_min_version", 17))
    cache_dir = args.cache_dir or Path(
        os.environ.get("SMARTPOT_FORMAL_CACHE", Path.home() / ".cache" / "smartpot-formal")
    )
    jars = ensure_artifacts(manifest, cache_dir)
    classpath = os.pathsep.join(str(jars[k]) for k in ("tla2tools.jar", "CommunityModules-deps.jar"))
    workspace_root = args.workspace_root or SCRIPT_DIR.parent.parent.parent

    results: list[dict[str, Any]] = []

    if args.spec:
        cfg = args.cfg or args.spec.with_suffix(".cfg")
        extra_env = {"JSON": str(args.trace_file.resolve())} if args.trace_file else None
        res = run_single(
            java_bin,
            classpath,
            args.spec,
            cfg,
            check_deadlock=not args.no_deadlock_check,
            coverage=args.coverage,
            workers=args.workers,
            expect_fail=args.expect_fail,
            extra_env=extra_env,
            heap=args.heap,
        )
        res["name"] = args.spec.stem
        res["kind"] = "mutation" if args.expect_fail else "positive"
        results.append(res)
    else:
        suite_path = args.suite or DEFAULT_SUITE
        suite = json.loads(suite_path.read_text(encoding="utf-8"))
        for entry in suite.get("models", []):
            kind = entry.get("kind", "positive")
            if args.kind != "all" and kind != args.kind:
                continue
            if args.filter and args.filter.lower() not in entry["name"].lower():
                continue
            spec_path = resolve_repo_path(workspace_root, entry["spec"])
            cfg_path = resolve_repo_path(workspace_root, entry["cfg"])
            extra_env = dict(entry.get("env", {}))
            if "trace_file" in entry:
                extra_env["JSON"] = str(resolve_repo_path(workspace_root, entry["trace_file"]))
            # Los modelos de traza recorren un archivo finito: deadlock y acciones no usadas son esperables.
            is_trace = kind == "trace"
            res = run_single(
                java_bin,
                classpath,
                spec_path,
                cfg_path,
                check_deadlock=entry.get("check_deadlock", not is_trace),
                coverage=entry.get("coverage", 0 if is_trace else args.coverage),
                workers=str(entry.get("workers", 1 if is_trace else args.workers)),
                expect_fail=entry.get("expect_fail"),
                allow_dead_actions=entry.get("allow_dead_actions", []),
                extra_env=extra_env,
                heap=entry.get("heap", args.heap),
                timeout_s=int(entry.get("timeout_s", 300)),
            )
            res["name"] = entry["name"]
            res["kind"] = kind
            results.append(res)
            status = res["verdict"]
            print(
                f"[{status:6s}] {entry['name']:44s} "
                f"gen={res['states_generated']:9d} dist={res['distinct_states']:8d} "
                f"diam={res['diameter']:3d} dead={len(res['dead_actions'])} ({res['duration_s']:.2f}s)",
                flush=True,
            )
            if not res["ok"]:
                print(f"  ERROR: {res['error']}", file=sys.stderr)
                print(res["output_tail"], file=sys.stderr)

    if args.spec and results:
        r = results[0]
        print(
            f"[{r['verdict']:6s}] {r['name']} gen={r['states_generated']} "
            f"dist={r['distinct_states']} diam={r['diameter']} "
            f"dead={len(r['dead_actions'])} ({r['duration_s']:.2f}s)"
        )
        if not r["ok"]:
            print(f"  ERROR: {r['error']}", file=sys.stderr)
            print(r["output_tail"], file=sys.stderr)

    summary = {
        "java": java_bin,
        "java_version": java_ver,
        "total": len(results),
        "passed": sum(1 for r in results if r["ok"]),
        "failed": sum(1 for r in results if not r["ok"]),
        "results": results,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
