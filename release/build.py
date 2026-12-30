"""Reproduce the content of a tagged Marrow release on Linux."""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NOTICES = ("LICENSE", "LICENCE", "COPYING", "CREDITS", "NOTICE", "THIRD_PARTY", "AUTHORS")
SAFE_NAME = re.compile(r"[a-z][a-z0-9_-]*")
MC, MARROW, BLOOD = "26.4.1", "0.3.26", "0.0.26"


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(*args):
    return subprocess.check_output(args, text=True).strip()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def stage(meta, work):
    root = meta["module"]
    require(root == "." or SAFE_NAME.fullmatch(root), "Invalid module directory")
    source = ROOT / root
    dest = work / "source"
    dest.mkdir()
    # Keep artwork for the listing outside the playable package.
    for tree in [source / key for key in ("src", "data", "assets", "resourcepacks")]:
        if tree.exists():
            require(tree.is_dir() and not tree.is_symlink(), f"Invalid tree {tree.name}")
            for path in tree.rglob("*"):
                require(not path.is_symlink(), f"Symlink in {tree.name}")
                if path.is_file():
                    rel = path.relative_to(source)
                    target = dest / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
    for parent in dict.fromkeys([source, ROOT]):
        for path in parent.iterdir():
            notice = path.name.upper().startswith(NOTICES)
            if not (notice or (parent == source and path.suffix == ".blood")):
                continue
            if path.is_dir():
                continue
            require(path.is_file() and not path.is_symlink(), f"Invalid file {path.name}")
            target = dest / path.name
            if target.exists():
                require(digest(path) == digest(target), f"Conflicting notices for {path.name}")
            else:
                shutil.copyfile(path, target)
    require((dest / "LICENSE").is_file(), "Missing license")
    text = (dest / "marrow.blood").read_text()
    require(re.search(r'^\s*deps:\s*\[\s*\]', text, re.M), "Review dependencies before publishing")
    for field in ("license", "sdk", "version", "id"):
        match = re.search(r'^\s*' + field + r':\s*"([^"]+)"', text, re.M)
        require(match and match[1] == meta[field], f"Review {field} in release metadata")
    require(meta["sdk"] in ("^0.3.25", "^0.3.26"), "Review the SDK before publishing")
    return dest


def pack(meta, work, files):
    source = stage(meta, work)
    common = ["--sandbox", *meta.get("sandbox_flags", [])]
    require(set(common) <= {"--sandbox", "--allow-input-write"}, "Review sandbox flags")
    subprocess.run(["marrow", "check", source, *common, "--strict-wiring",
                    "--check-textures", "--check-animations", "--blood"], check=True)
    tests = ROOT / meta["module"] / "tests"
    if tests.exists():
        for path in tests.glob("*.blood"):
            require(not path.is_symlink(), "Symlink under tests")
            (source / "tests").mkdir(exist_ok=True)
            shutil.copyfile(path, source / "tests" / path.name)
    run = json.loads(capture("marrow", "test", source, "--json"))
    require(run["ok"] and run["passed"] == run["picked"] > 0 and
            not run["refused"] and not run["skipped"], "Incomplete tests")
    print("Passed", run["passed"], "tests")
    if (source / "tests").is_dir():
        shutil.rmtree(source / "tests")
    result = json.loads(capture("marrow", "pack", source, "--no-shrink", "-o", files, "--json"))
    layers = result["layers"]
    kinds = sorted(v["kind"] for v in layers)
    require(result["ok"] and kinds in (["code"], ["assets", "code"]), "Unexpected layer set")
    unpacked = work / "unpacked"
    unpacked.mkdir()
    seen = set()
    records = []
    for layer in layers:
        name, kind = layer["file"], layer["kind"]
        require(Path(name).name == name and re.fullmatch(r"[a-z0-9][a-z0-9_.-]+", name), name)
        archive = files / name
        require(archive.stat().st_size == layer["size"], "Archive size changed")
        require(re.fullmatch(r"[0-9a-f]{64}", layer["blake3"]), "Missing layer digest")
        layer["sha256"] = digest(archive)
        with ZipFile(archive) as z:
            require(z.testzip() is None and len(z.namelist()) == layer["entries"], "Invalid ZIP")
            for member in z.namelist():
                path = Path(member)
                require(not path.is_absolute() and path.as_posix() == member and
                        ".." not in path.parts and "\\" not in member and member not in seen,
                        f"Unsafe or repeated archive member {member}")
                seen.add(member)
                if kind == "code":
                    require(member == "content.mcnt" or member.endswith(".blood") or
                            member.upper().startswith(NOTICES), f"Unexpected code member {member}")
                else:
                    require(path.parts[0] in ("assets", "data", "resourcepacks") and
                            path.suffix.lower() in (".png", ".ogg", ".json", ".mcmeta", ".bcfg"),
                            f"Unexpected asset {member}")
                if member != "content.mcnt":
                    require((source / path).read_bytes() == z.read(member), f"Changed member {member}")
                z.extract(member, unpacked)
        if kind == "code":
            info = json.loads(capture("marrow", "inspect", archive, "--content", "--json"))
            manifest = info["manifest"]
            require(info["ok"] and info["blake3"] == layer["blake3"], "Code digest mismatch")
            require(manifest["id"] == meta["id"] and manifest["version"] == meta["version"]
                    and manifest["mc"] == [MC] and manifest["side"].lower() == meta["side"],
                    "Unexpected manifest")
            for table in info.get("content_mcnt", []):
                require(table["valid_data_only"], "Invalid exported content")
                records += [(t["name"], t["ids"]) for t in table["tables"] if t["count"]]
    for file in source.rglob("*"):
        if file.is_file() and (file.name.upper().startswith(NOTICES) or
                               file.relative_to(source).parts[0] in ("assets", "data", "resourcepacks")):
            require(file.relative_to(source).as_posix() in seen, f"Archive omitted {file.name}")
    # Recompile only the downloaded layers, following the community registry build.
    native = work / (meta["id"] + ".clot")
    subprocess.run(["marrow", "fuse", "--compile", unpacked, "--mc", MC, "--release",
                    "--no-export-content", "--check-sides", *common, "-o", native], check=True)
    replay = json.loads(capture("marrow", "inspect", native, "--content", "--json"))
    require(replay["ok"] and replay["digest_ok"] and replay["mod_count"] == 1 and
            replay["mods"][0]["id"] == meta["id"], "Clot identity mismatch")
    observed = [(t["name"], t["ids"]) for t in (replay.get("content") or {}).get("tables", [])
                if t["count"]]
    require(records == observed, "Registry compilation changed content definitions")
    counts = {name: len(ids) for name, ids in records}
    require(counts == meta["definitions"], f"Review exported definitions {counts}")
    require(sorted(meta["caps"]) == sorted(re.findall(r"\.(\w+)", manifest["caps"])),
            "Review changes to capabilities")
    return layers, native, run["passed"]


def gallery(meta, files):
    hashes = {}
    require(1 <= len(meta["shots"]) <= 12, "Expected 1 to 12 gameplay captures")
    for shot in meta["shots"]:
        key, caption = shot["id"], shot["title"]
        require(SAFE_NAME.fullmatch(key) and key not in hashes and 1 <= len(caption) <= 160,
                "Invalid screenshot metadata")
        path = ROOT / "docs" / "media" / (key + ".png")
        require(path.is_file() and not path.is_symlink(), f"Missing {key}")
        with path.open("rb") as f:
            require(f.read(8) == b"\x89PNG\r\n\x1a\n", f"Expected PNG at {key}")
            f.seek(16)
            w, h = struct.unpack(">II", f.read(8))
            require(w >= 960 and h >= 540, f"Small capture {key}")
        hashes[key] = digest(path)
        shutil.copyfile(path, files / path.name)
    return hashes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, help="A fresh output directory outside the checkout")
    p.add_argument("--refresh", action="store_true", help="Record new checksums for review")
    p.add_argument("--tag", help="Validate the intended publication tag")
    args = p.parse_args()
    os.umask(0o077)
    meta = json.loads((HERE / "metadata.json").read_text())
    version, repo = meta["version"], meta["repository"]
    tag = "v" + version
    require(re.fullmatch(r"\d+\.\d+\.\d+", version) and
            re.fullmatch(r"FloorIsGround/marrow-[a-z0-9-]+", repo), "Invalid version or repository")
    if args.tag:
        require(not args.refresh and args.tag == tag, "Tag mismatch")
        require(os.environ.get("GITHUB_REPOSITORY", repo) == repo, "Repository mismatch")
    require(capture("marrow", "--version").split()[:2] == ["marrow", MARROW] and
            capture("blood", "--version").split()[:2] == ["blood", BLOOD], "Wrong toolchain")
    out = args.directory.resolve()
    require(not out.is_relative_to(ROOT) and not out.exists(), "Choose a fresh external directory")
    files = out / "files"
    files.mkdir(parents=True)
    hashes = gallery(meta, files)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        layers, native, passed = pack(meta, Path(tmp), files)
        # Keep the local smoke-test binary separate from the published files.
        shutil.copyfile(native, out / native.name)
    lock = {"layers": layers, "gameplay_sha256": hashes}
    approved = HERE / "checksums.json"
    if args.refresh:
        write_json(approved, lock)
    require(lock == json.loads(approved.read_text()), "Unreviewed release bytes")
    media = f"https://raw.githubusercontent.com/{repo}/{tag}/docs/media"
    downloads = f"https://github.com/{repo}/releases/download/{tag}"
    report = {**meta, "tests_passed": passed, "tag": tag, "mc": MC, "marrow": MARROW, "blood": BLOOD,
              "layers": [{**v, "url": downloads + "/" + v["file"]} for v in layers],
              "shots": [{**s, "art": f"{media}/{s['id']}.png", "sha256": hashes[s["id"]]}
                        for s in meta["shots"]]}
    write_json(files / "release.json", report)
    lines = [meta["summary"], "", meta["use"], "", meta["limit"], "",
             f"Minecraft {MC} · Marrow {MARROW} · {meta['install']}", "",
             "The source package is the .marrow download. Use the matching assets ZIP if listed. "
             "Native builds for the launcher are produced separately by the Marrow registry.", "",
             f"Unofficial port of [{meta['reference']}]({meta['upstream']}) by {meta['authors']}. "
             f"[Original license]({meta['proof']})", "", meta["credit"]]
    for shot in report["shots"]:
        lines += ["", f"![{shot['title']}]({shot['art']})", "", shot["title"]]
    (out / "notes.md").write_text("\n".join(lines) + "\n")
    (out / "title.txt").write_text(f"{meta['name']} {version} for Marrow\n")
    (files / "SHA256SUMS").write_text("".join(f"{digest(file)}  {file.name}\n"
                                               for file in sorted(files.iterdir())))
    print(f"Verified {repo} {tag}. Publish only the files under {files}")


if __name__ == "__main__":
    main()
