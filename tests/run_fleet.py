#!/usr/bin/env python3
"""Run a selected suite in disposable Fleet directories and check the evidence."""
import argparse
from pathlib import Path
import subprocess
import sys

import assertions

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ["commands", "keys", "small_keys", "narrow_keys", "capture", "conditions", "biomes", "subtitles",
          "preferences", "future", "menu"]
MULTIPLAYER = ["vanilla", "marrow", "lake", "neighbors", "staged"]
CASES = CLIENT + MULTIPLAYER + ["server", "fuzz"]
GUARDS = ["TRAP_", "MOD_QUARANTINED", "SVC_ERR_", "CMD_LOCAL_MSG_JSON_", "Local weather override unavailable"]


def flags(name, values):
    return [arg for value in values for arg in (name, value)]


def multiplayer(case, scenarios, mod, mixed):
    variant = "plain" if case in ("vanilla", "marrow") else case
    root = scenarios / variant
    w, h = (1920, 1080) if variant == "lake" else (960, 540)
    options = ["--kind", "multiplayer", "--timeout", "470", "--client-mod", mod,
               "--client", f"Viewer={root}/Viewer.json.txt", "--client", f"Observer={root}/Observer.json.txt",
               "--probe-jar", scenarios / "trace.jar", "--mp-width", str(w), "--mp-height", str(h),
               "--level-seed", "682513" if variant == "lake" else "6673581"]
    markers = ["SERVER_CLEAR_DURING_THUNDER", "SERVER_RAIN_DURING_CLEAR"]
    if case in ("vanilla", "lake"):
        options += ["--vanilla-server"]
    if case == "staged":
        options += ["--mod-config", f"{scenarios}/preferences.bcfg=weather-changer.bcfg"]
    if case == "lake":
        markers.extend(["CABIN_LOADED", "SHORE_READY"])
    if case == "neighbors":
        options += ["--mod", mixed]
        markers += ["DRY_UNDER_LEAVES", "SNOW_UNDER_LEAVES", "OUTDOOR_BONUS",
                    "Marrow/crops-love-rain INFO", "Marrow/snow-under-trees INFO"]
    options += flags("--server-expect-log", markers)
    options += flags("--server-forbid-log", ["cweather", "clientweather", "That position is not loaded"])
    return options


def dedicated(mod):
    commands = ["time set 3500", "weather clear 9999s",
                'execute if predicate {"type":"minecraft:weather_check","raining":false} run say WEATHER_CLEAR',
                "weather rain 9999s",
                'execute if predicate {"type":"minecraft:weather_check","raining":true} run say WEATHER_WET',
                "time query time"]
    return (["--kind", "server", "--mod", mod, "--timeout", "240", "--cmd-delay", "2",
             "--forbid-log", "Local weather ready"] + flags("--server-cmd", commands)
            + flags("--expect-log", ["WEATHER_CLEAR", "WEATHER_WET", "Clock minecraft:overworld"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosts", required=True, help="Comma-separated Fleet host aliases")
    parser.add_argument("--mod", type=Path, required=True, help="Replayed source directory or compatible .clot")
    parser.add_argument("--mixed", type=Path, help="Server-only Crops Love Rain + Snow Under Trees pack")
    parser.add_argument("--out", type=Path, required=True, help="Fresh external directory")
    parser.add_argument("cases", nargs="+", choices=CASES)
    args = parser.parse_args()
    if "neighbors" in args.cases and not args.mixed:
        parser.error("The neighbors test needs --mixed")
    if "menu" in args.cases and len(args.cases) != 1:
        parser.error("Run menu separately with a two-mod client pack")
    if len(set(args.cases)) != len(args.cases):
        parser.error("Use a separate output directory for repeated runs")
    out = args.out.resolve()
    if out.exists() or ROOT in out.parents:
        parser.error("Choose a fresh directory outside the source checkout")
    mod = args.mod.resolve(strict=True)
    mixed = args.mixed.resolve(strict=True) if args.mixed else None
    out.mkdir(parents=True)
    scenarios = out / "scenarios"
    subprocess.run([sys.executable, ROOT / "tests/scenarios.py", scenarios], cwd=out, check=True)
    for case in args.cases:
        folder = out / case
        command = ["marrow-fleet", "run", "--marrow-runtime", "0.3.26", "--out-dir", folder,
                   "--hosts", args.hosts]
        if case in CLIENT:
            command += ["--kind", "client", "--mod", mod, "--scenario", scenarios / f"{case}.json.txt",
                        "--timeout", "440"]
            if case in ("preferences", "future"):
                command += ["--mod-config", f"{scenarios}/{case}.bcfg=weather-changer.bcfg"]
        elif case in MULTIPLAYER:
            command += multiplayer(case, scenarios, mod, mixed)
        elif case == "server":
            command += dedicated(mod)
        else:
            command += ["--kind", "fuzz", "--mod", mod, "--timeout", "180", "--fuzz-runs", "256",
                        "--fuzz-steps", "64", "--seed", "682513", "--fuzz-fault-rate", "0.03"]
        if case != "fuzz":
            command += flags("--forbid-log", GUARDS)
        subprocess.run(command, cwd=out, check=True)
        jobs = sorted(folder.glob("*/*/*/result.json"))
        assertions.require(len(jobs) == len(args.hosts.split(",")), f"{case} missing result")
        for job in jobs:
            print(job.parent.name, assertions.verify(job, case), flush=True)


if __name__ == "__main__":
    main()
