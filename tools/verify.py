#!/usr/bin/env python3
"""Test the editable mod and validate a local build made solely from the two layers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod"
ID = "weather-changer"
VERSION = "0.1.0"
MC = "26.4.1"
MARROW = "0.3.26"
NOTICES = {"LICENSE", "NOTICE"}
CAPS = {"Render", "WorldRead", "Input", "Hud", "Assets", "Save"}
HOOKS = {"ClientTick", "ClientCommand", "Input", "ScreenLifecycle", "Hud2d", "ConfigReload", "Shutdown"}


def require(value, problem):
    if not value:
        raise SystemExit(problem)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(output, report, *args):
    """Keep the exact machine-readable report from each tool."""
    result = subprocess.run(["marrow", *args, "--json"], cwd=output, stdout=subprocess.PIPE)
    path = output / (report + ".json")
    path.write_bytes(result.stdout)
    require(result.returncode == 0, f"{report} failed. See {path}")
    data = json.loads(result.stdout)
    require(data["ok"], f"{report} failed. See {path}")
    return data


def checked_source(out):
    source = out / "source"
    for name in NOTICES:
        require(digest(ROOT / name) == digest(MOD / name), f"Different notices for {name}")
    require(not any(p.is_symlink() for p in MOD.rglob("*")), "Unexpected symlink in mod")
    shutil.copytree(MOD, source)
    report = run(out, "check", "check", source, "--strict-wiring", "--sandbox", "--blood",
                 "--check-textures", "--check-animations")
    require(report["blood_ok"] and report["strict_wiring"]["ok"] and report["sandbox"]["ok"]
            and not report["warnings"] and not report["diagnostics"], "Wiring or sandbox problem")
    tests = run(out, "test", "test", source, "--db", out / "test-db")
    require(tests["passed"] == tests["picked"] > 0 and not tests["skipped"] and
            not tests["refused"] and not tests["failed"], "Incomplete test run")
    seeded = run(out, "seeded", "test", source, "--db", out / "test-db", "--seeds", "256")
    require(seeded["picked"] == seeded["passed"] >= 4 and not seeded["refused"], "Seeded tests failed")
    shutil.rmtree(source / "tests")
    return source, tests["passed"]


def unpack(out, source):
    layers = out / "layers"
    layers.mkdir()
    packed = run(out, "pack", "pack", source, "--no-shrink", "-o", layers)
    require(sorted(row["kind"] for row in packed["layers"]) == ["assets", "code"], "Expected two layers")
    unpacked = out / "unpacked"
    unpacked.mkdir()
    expected = {p.relative_to(source).as_posix(): digest(p) for p in source.rglob("*") if p.is_file()}
    seen = set()
    hashes = {}
    for row in packed["layers"]:
        archive = layers / row["file"]
        require(archive.parent == layers and archive.is_file() and not archive.is_symlink(), "Bad layer path")
        require(archive.stat().st_size == row["size"], "Wrong layer size")
        require(re.fullmatch(r"[0-9a-f]{64}", row["blake3"]), "Missing layer digest")
        if row["kind"] == "code":
            expected_name, limit, entries = f"{ID}-{VERSION}.marrow", 64, 4096
        else:
            expected_name, limit, entries = f"{ID}-assets-{row['blake3'][:8]}.zip", 128, 65534
        require(archive.name == expected_name, "Unexpected layer filename")
        require(0 < row["size"] <= limit * 1024 * 1024 and 0 < row["entries"] <= entries, "Layer too large")
        hashes[archive.name] = digest(archive)
        if row["kind"] == "code":
            code = run(out, "code", "inspect", archive, "--content")
            require(code["blake3"] == row["blake3"], "Code digest mismatch")
            mod = code["manifest"]
            require(mod["mc"] == [MC], "Unexpected target game")
            require((mod["id"], mod["version"], mod["side"]) == (ID, VERSION, "Client"),
                    "Wrong source identity")
            require(re.search(r'^\s*license\s*:\s*"MIT"\s*$', (source / "marrow.blood").read_text(), re.M),
                    "Expected MIT license in marrow.blood")
            require(not code["content_mcnt"], "Local client pack may not register content")
        with ZipFile(archive) as package:
            require(len(package.infolist()) == row["entries"], "Wrong entry count")
            for item in package.infolist():
                name = item.filename
                require(name in expected and name not in seen, f"Unexpected or duplicate file {name}")
                if row["kind"] == "code":
                    require(name in NOTICES or name.endswith(".blood"), f"Unexpected code member {name}")
                else:
                    require(name == f"assets/{ID}/lang/en_us.json", f"Unexpected asset {name}")
                data = package.read(item)
                require(hashlib.sha256(data).hexdigest() == expected[name], f"Changed file {name}")
                dest = unpacked / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(data)
                seen.add(name)
    require(seen == expected.keys(), f"Missing files {expected.keys() - seen}")
    return unpacked, hashes


def replay(out, unpacked):
    clot = out / (ID + ".clot")
    subprocess.run(["marrow", "fuse", "--compile", unpacked, "--release", "--no-export-content",
                    "--mc", MC, "--check-sides", "--sandbox", "-o", clot], cwd=out, check=True)
    data = run(out, "inspect", "inspect", clot, "--content")
    require(data["digest_ok"] and data["marrow_version"] == MARROW and data["mc"] == MC,
            "Wrong runtime or bad digest")
    require(data["mod_count"] == 1 and data["bwin_bytes"] > 0, "Expected one compiled mod")
    mod = data["mods"][0]
    require((mod["id"], mod["version"], mod["side"]) == (ID, VERSION, "client"), "Wrong compiled identity")
    require(set(re.findall(r"\.(\w+)", mod["caps"])) == CAPS, "Review capabilities")
    require(set(re.findall(r"\.(\w+)", mod["hooks"] + mod["ext_hooks"])) == HOOKS,
            "Review hook wiring")
    require(not data["mcnt"] and not data["class_patches"] and int(data["required_pack_hash"], 16) == 0,
            "Pack would lose local retention during a server pack change")
    bindings = run(out, "bindings", "inspect", clot, "--bindings")
    require(not bindings["bindings"], "Native keybinds prevent retention on this runtime")
    language = json.loads((unpacked / "assets" / ID / "lang" / "en_us.json").read_text())
    require(data["assets"] == 1 and data["mloc2"] == len(language), "Language layer mismatch")
    fuzz = run(out, "fuzz", "fuzz", "--clot", clot, "--dll", os.environ["MARROW_LIB"],
               "--seed", "682513", "--runs", "256", "--steps", "64", "--fault-rate", "0.03",
               "--out-repro", out / "repro")
    require(fuzz["traps"] == 0 and not fuzz["violations"] and fuzz["runs"] == 256
            and fuzz["total_steps"] == 16384 and fuzz["blocks_discovered"] == 0, "Runtime fuzz failure")
    return digest(clot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new directory outside the source checkout")
    out = parser.parse_args().output.resolve()
    require(out != ROOT and ROOT not in out.parents and not out.exists(), "Choose a fresh external directory")
    require(os.environ.get("MARROW_SDK") and os.environ.get("MARROW_LIB"), "Set MARROW_SDK and MARROW_LIB")
    require(subprocess.check_output(["marrow", "--version"], text=True).strip() == f"marrow {MARROW}",
            f"Use Marrow {MARROW}")
    require(subprocess.check_output(["blood", "--version"], text=True).split()[:2] == ["blood", "0.0.26"],
            "Use Blood 0.0.26")
    out.mkdir(parents=True)
    subprocess.run([ROOT / "tools" / "blood.sh"], check=True, cwd=out)
    source, passed = checked_source(out)
    unpacked, hashes = unpack(out, source)
    checksum = replay(out, unpacked)
    result = {"passed": passed, "layers_sha256": hashes, "clot_sha256": checksum}
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
