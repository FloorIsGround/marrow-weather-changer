#!/usr/bin/env python3
"""Check Fleet's structured results, paired gameplay frames and JFR counters."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image, ImageStat


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    contents = path.read_bytes()
    return contents.decode("utf-16" if contents.startswith(b"\xff\xfe") else "utf-8-sig")


def data(path):
    return json.loads(read(path))


def sky(folder, label, size=None):
    """Mean green level in an area of sky kept clear of the HUD and trees."""
    with Image.open(folder / (label + ".png")) as image:
        w, h = image.size
        require(w * 9 == h * 16 and w >= 960, f"{label} unexpected aspect or size")
        require(size is None or image.size == size, f"{label} unexpected resolution")
        region = image.crop((int(.24*w), int(.04*h), int(.56*w), int(.18*h)))
        return ImageStat.Stat(region.convert("RGB")).mean[1]


def verify_sky(folder, labels, size=None):
    values = {name: sky(folder, name, size) for name in labels}
    for label, weather in labels.items():
        low, high = {"clear": (140, 235), "rain": (72, 132),
                     "thunder": (24, 65), "night": (0, 21)}[weather]
        require(low <= values[label] <= high, f"{label} expected {weather}, measured {values[label]:.1f}")
    return values


def key_colors(folder, label, scale, waiting=(), conflicts=()):
    """Check the visible markers within the key buttons, excluding labels and the footer."""
    with Image.open(folder / f"{label}.png") as image:
        require(image.size == ((320, 240) if scale == 1 else (1280, 720)), "Wrong control viewport")
        x = {1: 166, 2: 346, 3: 239}[scale] * scale
        for row in range(4):
            y = (64 + 24 * row) * scale
            region = image.crop((x, y - 8*scale, x + 89*scale, y + 9*scale)).convert("RGB")
            pixels = list(region.getdata())
            for rgb, expected in [((255, 255, 85), waiting), ((255, 85, 85), conflicts)]:
                marked = pixels.count(rgb) >= 8 * scale * scale
                require(marked == (row in expected), f"Unexpected key marker in {label} row {row}")


def verify_timer(folder, log):
    require(re.findall(r"\[CHAT\] Local weather set to (\w+)\.", log) == ["Rain", "Off"],
            "Unexpected manual or automatic chat feedback")
    require(re.findall(r"\[CHAT\] Weather timer (\w+)\.", log) == ["enabled", "disabled"],
            "Incorrect timer confirmations")

    def observe(name):
        with Image.open(folder / (name + ".png")) as image:
            require(image.size == (432, 243), "Unexpected timer viewport")
            level = ImageStat.Stat(image.convert("RGB").crop((105, 11, 246, 44))).mean[1]
            for mode, low, high in [("Clear", 140, 235), ("Rain", 72, 132), ("Thunder", 24, 65)]:
                if low <= level <= high:
                    return mode
            raise ValueError(f"Unrecognized sky in {name} ({level:.1f})")

    require(observe("initial") == "Rain", "Unexpected starting sky")
    changes = []
    previous = "Rain"
    for minute in range(1, 9):
        mode = observe(f"minute-{minute:02d}")
        if mode != previous:
            changes.append(f"sample {minute} {previous} → {mode}")
            previous = mode
    require(observe("back") == "Clear", "Off did not reveal the server sky")
    require(changes, "Inconclusive timer observation. No change in this random sample.")
    return ", ".join(changes)


def verify_client(d):
    report = data(d / "report.json")
    require(report["ok"] and report["version"] == "26.4.1", "Bad driver result")
    scenario, = report["scenarios"]
    require(scenario["total_steps"] == scenario["passed"] > 0 and not scenario["failed"]
            and not scenario["skipped"] and scenario["aborted_at"] is None, "Incomplete scenario")
    name = scenario["scenario"]
    log = read(d / "latest.log")
    require("[Marrow/weather-changer INFO] Local weather ready:" in log, "No active port")
    if name == "commands":
        labels = {"default": "clear", "still-rain": "rain", "forced-clear": "clear",
                  "current-rain": "rain", "current-clear": "clear",
                  "forced-rain": "rain", "current-thunder": "thunder"}
        for root in ("alias", "local"):
            for mode in ("clear", "rain", "thunder", "off"):
                labels[f"{root}-{mode}"] = mode if mode != "off" else "clear"
        labels.update({"clientweather-completed": "rain", "cweather-completed": "rain"})
        verify_sky(d, labels)
        modes = re.findall(r"\[CHAT\] Local weather set to (\w+)\.", log)
        expected = "Clear Rain Thunder Off Thunder Rain Clear Off Rain Clear Off Rain Off Rain Off Rain Off"
        require(modes == expected.split(),
                "Missing or duplicate command responses")
        for fragment in ["Weather timer enabled.", "Weather timer disabled.", "clientweather<--[HERE]",
                         "position 9: cweather <--[HERE]", "position 19: ...ther rain <--[HERE]"]:
            require(fragment in log, f"Missing local diagnostic {fragment}")
    elif name in ("keys", "small_keys"):
        scale = 3 if name == "small_keys" else 2
        key_colors(d, "listening", scale, waiting=(2,))
        key_colors(d, "bound", scale)
        key_colors(d, "reset-all", scale)
        require("Local weather ready: THUNDER" in log, "Weather was not loaded on restart")
        require(re.findall(r"\[CHAT\] Weather timer (enabled|disabled)\.", log)[-2:] == ["enabled", "disabled"],
                "Timer was not reset on restart")
        verify_sky(d, {"key-clear": "clear", "key-off": "clear", "key-rain": "rain",
                       "key-thunder": "thunder", "inventory": "clear", "typing": "clear",
                       "restarted": "thunder", "key-after-restart": "rain", "unchanged": "rain"})
        for a, b in [("bound", "listening"), ("reset-all", "reset-one")]:
            require((d / f"{a}.png").read_bytes() != (d / f"{b}.png").read_bytes(),
                    f"Identical key editor frames {a} and {b}")
    elif name == "menu":
        require("[Marrow/modmenu INFO]" in log, "Missing Mod Menu")
        key_colors(d, "configure", 2)
        key_colors(d, "assigned", 2)
        verify_sky(d, {"from-menu": "rain", "from-off": "clear"})
    elif name == "narrow_keys":
        key_colors(d, "initial", 1)
        key_colors(d, "listening", 1, waiting=(0,))
        key_colors(d, "bound", 1)
    elif name == "capture":
        key_colors(d, "keyboard-capture", 2, waiting=(0,))
        key_colors(d, "mouse-bound", 2, conflicts=(0, 1, 3))
        key_colors(d, "duplicate", 2, conflicts=(0, 1, 3))
        verify_sky(d, {"button-clear": "clear", "button-thunder": "thunder",
                       "true-rain": "rain", "duplicate-selected": "clear"})
        require(all((d / (frame + ".png")).is_file() for frame in
                    ["keyboard-capture", "keyboard-bound", "tab-bound", "enter-bound", "left-bound",
                     "mouse-bound", "duplicate"]), "Missing input test frames")
    elif name == "conditions":
        verify_sky(d, {"day": "rain", "night": "night", "morning": "rain", "back": "rain",
                       "restored": "clear", "dry-attempt": "thunder", "wet-attempt": "clear"})
        require(sky(d, "nether") < 25 and sky(d, "end") < 25, "Unexpected sky in another dimension")
    elif name == "preferences":
        verify_sky(d, {"initial": "rain", "duplicate": "clear", "invalid": "clear",
                       "last-key": "thunder", "reset": "rain"})
    elif name == "future":
        require("Unrecognized Weather Changer preference" in log, "Future config was not flagged")
        verify_sky(d, {"initial": "clear", "duplicate": "rain", "invalid": "rain",
                       "last-key": "rain", "reset": "rain"})
    elif name == "biomes":
        def precipitation(label):
            with Image.open(d / f"{label}.png") as frame:
                w, h = frame.size
                ground = frame.convert("RGB").crop((w//4, h//2, 3*w//4, 4*h//5))
                total = ground.width * ground.height
                # On the matte black floor, rain has blue streaks and snow
                # has bright white flakes. Neither appears under a solid roof.
                blue = sum(1 for r, g, b in ground.getdata() if b > 70 and b-r > 34)
                bright = sum(1 for r, g, b in ground.getdata() if r > 90)
                return blue / total, bright / total
        require(precipitation("temperate")[0] > .005, "No visible rain")
        require(precipitation("snow")[1] > .002, "No visible snow")
        for frame in ["desert", "sheltered"]:
            require(max(precipitation(frame)) < .0001, f"Unexpected precipitation in {frame}")
    elif name == "timer-wet":
        changes = verify_timer(d, log)
        return f"{name} {scenario['passed']} checks, {changes}"
    elif name == "subtitles":
        # Same game, locale, viewport and GUI scale. Only compare the glyphs
        # of the bottom subtitle. The direction arrows move between sounds.
        def subtitle(label):
            with Image.open(d / f"{label}.png") as image:
                require(image.size == (1280, 720), "Unexpected subtitle resolution")
                text = image.convert("RGB").crop((1166, 642, 1258, 656))
                return {i for i, rgb in enumerate(text.getdata())
                        if min(rgb) > 120 and max(rgb) - min(rgb) <= 2}
        verify_sky(d, dict(dry="clear", rain="rain", thunder="thunder",
                           quiet="clear", vanilla="rain", silenced="clear"))
        caption = subtitle("vanilla")
        require(len(caption) > 300, "Missing rain caption for server rain")
        for label in ("rain", "thunder"):
            require(subtitle(label) == caption, f"Different rain caption in {label}")
        for label in ("dry", "quiet", "silenced"):
            require(not subtitle(label), f"Unexpected caption in {label}")
    else:
        raise ValueError(f"Unknown scenario {name}")
    return f"{name} {scenario['passed']} checks"


def traces(log, direction, commands):
    text = read(log)
    require(text.count("[WeatherTrace] ready") == 1, "Missing or duplicate listener")
    events = re.findall(r"\[WeatherTrace\] (sent|received) (\w+)", text)
    require(events == [(direction, "command")] * commands, f"Unexpected network events {events}")


def verify_multiplayer(d, result, case=None):
    require(result["server"]["exit_code"] == 0 and result["server"]["ready"], "Server failed")
    server = read(d / "server/latest.log")
    require("SERVER_CLEAR_DURING_THUNDER" in server and "SERVER_RAIN_DURING_CLEAR" in server,
            "Missing server-side weather predicates")
    require("clientweather" not in server and "cweather" not in server, "Command reached server")
    traces(d / "server/console.log", "received", 2)
    gallery = "CABIN_LOADED" in server
    if case is not None:
        require(gallery == (case == "lake"), "Wrong scene")
        require(result["server_vanilla"] == (case in ("vanilla", "lake")), "Wrong server type")
        require(bool(result["server_clot"]) == (case == "neighbors"), "Wrong server pack")
    if gallery:
        require(result["server_vanilla"] and "That position is not loaded" not in server,
                "Unexpected server pack or incomplete capture site")
    expected = ([256.5, -57.28, 248.5], 0, -4, [1920, 1080]) if gallery else (
        [256.5, -54.38, 256.5], 0, -5, [960, 540])
    if result["server_clot"]:
        for marker in ("DRY_UNDER_LEAVES", "OUTDOOR_BONUS", "SNOW_UNDER_LEAVES",
                       "[Marrow/crops-love-rain INFO]", "[Marrow/snow-under-trees INFO]"):
            require(marker in server, f"Missing server evidence {marker}")
    frames = {}
    viewpoint = None
    for player, sessions in [("Viewer", 2), ("Observer", 1)]:
        stats = result["clients"][player]
        require(stats["ok"] and not stats["errors"] and stats["trap_count"] == 0
                and stats["steps_passed"] == stats["steps_total"] > 0, f"{player} incomplete")
        require(stats["joins"] == stats["disconnects"] == sessions and stats["exit_codes"] == [0]*sessions,
                f"{player} session count or exit codes")
        folder = d / "clients" / player
        for index in range(1, sessions + 1):
            traces(folder / f"console-session{index}.log", "sent", int(player == "Viewer"))
        labels = dict(clear="clear", rain="clear", thunder="clear", restart="clear",
                      reverse="rain", off="rain")
        if player == "Viewer":
            labels.update(rain="rain", thunder="thunder", restart="thunder", reverse="clear")
            log = read(folder / "latest-session2.log")
            require("Local weather ready: THUNDER" in log, "Override lost on rejoin")
        for frame in labels:
            state = data(folder / (frame + ".json"))
            c = state["client"]
            require(state["mc_version"] == "26.4.1" and state["world_time"] == 3500 and state["dim"] == 0,
                    "Game, dimension or clock changed")
            require(state["active_mods"] == 1 and not any(state[counter] for counter in
                    ["failed_mods", "dropped_commands", "trap_count", "quarantined_count"]),
                    "Inactive or unhealthy port")
            require(state["hud_hidden"] and not state["mc_screen_open"] and state["shader_pack_id"] == "off"
                    and c["fov_option"] == 70 and c["camera_type"] == "FIRST_PERSON", "Unexpected view")
            require(not state.get("host_diag"), f"Runtime diagnostic recorded in {frame}")
            pose = (c["camera_pos"], c["camera_yaw"], c["camera_pitch"], state["viewport"])
            if viewpoint is None:
                viewpoint = pose
                require(([round(x, 3) for x in pose[0]], *pose[1:]) == expected, "Unexpected camera or resolution")
            require(viewpoint == pose, "The paired views do not match")
        frames[player] = verify_sky(folder, labels, tuple(state["viewport"]))
    for label in ("clear", "off"):
        require(abs(frames["Viewer"][label] - frames["Observer"][label]) < 9,
                f"Views did not converge in {label}")
    return "paired weather, rejoin, server predicates and traffic"


def verify(path, case=None):
    result = data(path)
    require(result["ok"] and not result["errors"], "Fleet job failed")
    kind = result["kind"]
    folder = path.parent
    if case is not None:
        expected = (case if case in ("server", "fuzz") else "multiplayer"
                    if case in ("lake", "vanilla", "marrow", "neighbors", "staged") else "client")
        require(kind == expected, f"Wrong job type for {case}")
    if kind == "client":
        if case is not None:
            require(data(folder / "report.json")["scenarios"][0]["scenario"] == case, "Wrong scenario")
        return verify_client(folder)
    if kind == "multiplayer":
        return verify_multiplayer(folder, result, case)
    if kind == "server":
        require(result["ready"] and result["exit_code"] == 0, "Server startup or shutdown failed")
        # A dedicated server can rotate latest.log during shutdown. The
        # console stream also retains native boot and command results.
        log = "\n".join(read(folder / name) for name in ("console.log", "latest.log")
                        if (folder / name).is_file())
        for marker in ("native_status: active=true", "clots=1", "WEATHER_CLEAR", "WEATHER_WET",
                       "Clock minecraft:overworld"):
            require(marker in log, f"Missing server marker {marker}")
        require("Local weather ready:" not in log and "Marrow/weather-changer" not in log,
                "Client behavior activated on a server")
        return "dedicated server weather and clock"
    if kind == "fuzz":
        text = read(folder / "fuzz.log")
        require(result["exit_code"] == 0 and all(marker in text for marker in (
            "marrow fuzz: pass", "runs=256", "steps=16384", "traps=0", "violations=0"
        )), "Host fuzz smoke test failed")
        return "runtime fuzz smoke test"
    raise ValueError(f"Unsupported kind {kind}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Check an individual mc-driver client directory")
    parser.add_argument("directory", nargs="+", type=Path)
    args = parser.parse_args()
    for folder in args.directory:
        if args.local:
            print(verify_client(folder))
            continue
        jobs = sorted(folder.rglob("result.json"))
        require(jobs, "No results in the supplied directory")
        for result in jobs:
            print(result.parent.name, verify(result))


if __name__ == "__main__":
    main()
