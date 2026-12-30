#!/usr/bin/env python3
"""Write Fleet tests for fresh disposable game directories."""
import argparse
import json
from pathlib import Path

import multiplayer

# Fleet's offline test personas do not own Realms sessions.
OFFLINE = [
    "Failed to fetch user properties",
    "Failed to fetch Realms feature flags",
    "MinecraftClientHttpException[type=HTTP_ERROR, status=401, response=ErrorResponse[path=/player/attributes",
    "MinecraftClientHttpException[type=HTTP_ERROR, status=401, response=null]",
]
FORBIDDEN = [
    "TRAP_", "CMD_EXEC_FAIL", "SVC_ERR_", "MOD_QUARANTINED", "CMD_LOCAL_MSG_JSON_",
    "Can't find element", "Incorrect argument for command", "SYNTH_TEXT_INPUT_INACTIVE", "Local weather override unavailable", "Could not display a local",
]
MODES = ["clear", "off", "rain", "thunder"]
KEYS = ["u", "y", "k", "j"]


class Client:
    def __init__(self, name, width=1280, height=720, scale=2, timeout=300):
        self.data = dict(id=name, version=1, mc_versions=["26.4.1"], timeout_ms=1000 * timeout,
                         strict_input=True, strict_logs=True, allow_log_patterns=OFFLINE,
                         viewport=[width, height], gui_scale=scale,
                         options=dict(tutorialStep="none", renderDistance=7, renderClouds=True, fov=70,
                                      guiScale=scale, overrideWidth=width, overrideHeight=height),
                         world=dict(name=name, seed=682513, preset="superflat", mode="creative",
                                    cheats=True, time=4000, weather="clear", difficulty="peaceful"),
                         steps=[], assertions=[dict(type="ring_counters", dropped_commands=0),
                                               dict(type="logs_absent", patterns=FORBIDDEN)])
        self.steps = self.data["steps"]

    def add(self, kind, **kwargs):
        self.steps.append(dict(type=kind, **kwargs))

    def command(self, text):
        """Operator setup for this throwaway integrated world only."""
        self.add("cmd", text="/" + text)

    def assert_state(self, field, value):
        self.add("state_eq", field=field, value=value)

    def until(self, field, value, timeout=20000):
        self.add("wait_state", field=field, value=value, timeout_ms=timeout, poll_ms=40)

    def wait(self, ticks):
        while ticks > 0:
            # First loads of a new dimension may pause the game longer
            # than the driver's default five-second HTTP deadline.
            self.add("wait", ticks=min(40, ticks), timeout_ms=20000)
            ticks -= 40

    def frames(self, frames):
        # GUI frames still advance when the singleplayer server is paused.
        self.add("wait", frames=frames, timeout_ms=20000)

    def act(self, kind, **kwargs):
        self.steps.append(dict(method="POST", path="/act", body=dict(type=kind, **kwargs)))
        self.until("client.synth_queue_len", 0)
        self.frames(8)

    def key(self, name):
        self.act("key", key=name, action="tap")

    def click(self, x, y, button="left"):
        scale = self.data["gui_scale"]
        self.act("click", x=x * scale, y=y * scale, action="tap", button=button, hold_ticks=2)
        self.frames(8)

    def chat(self, text):
        """Enter through real chat so ClientCommand must consume this input."""
        self.key("t")
        self.until("client.text_input_active", True)
        self.act("type_text", text="/" + text)
        self.key("enter")
        self.until("client.text_input_active", False)
        if text.endswith(" controls"):
            self.until("client.marrow_screen_open", True)
            self.frames(20)
        else:
            self.wait(12)

    def photo(self, name):
        self.add("screenshot", save=name + ".png", non_blank=True)

    def quiet_photo(self, name):
        self.key("f1")
        self.until("hud_hidden", True)
        self.assert_state("mc_screen_open", False)
        self.wait(10)
        self.photo(name)
        self.key("f1")
        self.until("hud_hidden", False)

    def key_label(self, n, key):
        self.add("tree_has", label=f"Local Weather: {MODES[n].title()}, {key}", role="Button",
                 nonzero_bounds=True)

    def healthy(self, mods=1):
        for field, value in [("active_mods", mods), ("failed_mods", 0), ("trap_count", 0),
                             ("quarantined_count", 0), ("dropped_commands", 0),
                             ("client.dropped_text_input_chars", 0), ("client.dropped_world_clicks", 0),
                             ("in_world", True)]:
            self.assert_state(field, value)

    def reload(self):
        self.data["relaunch"] = dict(reuse_game_dir=True, world=self.data["world"]["name"])
        self.steps = self.data["reload_steps"] = []

    def write(self, root, mods=1):
        self.healthy(mods)
        for name in ("preamble", "steps", "reload_steps"):
            if len(self.data.get(name, [])) > 1024:
                raise ValueError(f"Too many driver steps in {name}")
        write_json(root, self.data["id"], self.data)


def write_json(root, name, document):
    with (root / (name + ".json.txt")).open("x") as f:
        json.dump(document, f, indent=2)
        f.write("\n")


def commands(root):
    c = Client("commands")
    c.command("tp @p 0.5 -60 0.5 0 -7")
    c.wait(36)
    c.healthy()
    c.quiet_photo("default")
    for name in ["clear", "rain", "thunder", "off"]:
        c.chat("clientweather " + name)
        c.photo("message-" + name)
        c.quiet_photo("local-" + name)
        c.assert_state("world_time", 4000)
    for name in ["thunder", "rain", "clear", "off"]:
        c.chat("cweather " + name)
        c.quiet_photo("alias-" + name)
    c.chat("clientweather toggleTimer")
    c.chat("cweather rain")
    c.chat("cweather toggleTimer")
    c.photo("timer")
    for invalid in ["clientweather", "cweather Clear", "clientweather rain twice", "cweather toggletimer"]:
        c.chat(invalid)
    c.photo("errors")
    c.quiet_photo("still-rain")
    c.chat("cweather clear")
    c.command("weather rain 9999s")
    c.wait(120)
    c.quiet_photo("forced-clear")
    c.chat("cweather off")
    c.quiet_photo("current-rain")
    c.chat("clientweather rain")
    c.command("weather thunder 9999s")
    c.wait(120)
    c.quiet_photo("forced-rain")
    c.chat("clientweather off")
    c.quiet_photo("current-thunder")
    c.command("weather clear 9999s")
    c.wait(120)
    c.quiet_photo("current-clear")
    # Complete a partial literal under both roots, then submit through chat.
    for root_name in ("clientweather", "cweather"):
        c.key("t")
        c.until("client.text_input_active", True)
        c.act("type_text", text=f"/{root_name} ")
        c.wait(10)
        c.photo(root_name + "-literals")
        c.act("type_text", text="rai")
        c.wait(7)
        c.key("tab")
        c.wait(6)
        c.key("enter")
        c.until("client.text_input_active", False)
        c.wait(15)
        c.quiet_photo(root_name + "-completed")
        c.chat(root_name + " off")
    c.write(root)


def conditions(root):
    c = Client("conditions", timeout=390)
    c.command("tp @p 0.5 -60 0.5 0 -25")
    c.wait(32)
    c.command("item replace entity @p weapon.mainhand with minecraft:trident")
    c.command("enchant @p minecraft:riptide 3")
    c.chat("clientweather thunder")
    c.command('execute if predicate {type:"minecraft:weather_check",raining:false} '
              'run setblock 3 -60 0 minecraft:lime_wool')
    c.wait(5)
    c.add("block_state", pos=[3, -60, 0], block="minecraft:lime_wool")
    c.act("click", x=640, y=360, action="down", button="right")
    c.until("client.key_use_down", True)
    c.wait(22)
    c.photo("dry-attempt")
    c.act("click", x=640, y=360, action="up", button="right")
    c.until("client.key_use_down", False)
    c.wait(14)
    c.photo("dry-release")
    c.command("execute positioned 0.5 -60 0.5 if entity @p[distance=..0.75] "
              "run setblock 4 -60 0 minecraft:emerald_block")
    c.wait(5)
    c.add("block_state", pos=[4, -60, 0], block="minecraft:emerald_block")
    c.command("weather rain 9999s")
    c.wait(120)
    c.chat("cweather clear")
    c.command('execute if predicate {type:"minecraft:weather_check",raining:true} '
              'run setblock 5 -60 0 minecraft:blue_wool')
    c.wait(5)
    c.add("block_state", pos=[5, -60, 0], block="minecraft:blue_wool")
    c.act("click", x=640, y=360, action="down", button="right")
    c.until("client.key_use_down", True)
    c.wait(22)
    c.photo("wet-attempt")
    c.act("click", x=640, y=360, action="up", button="right")
    c.until("client.key_use_down", False)
    c.wait(14)
    c.photo("wet-release")
    c.command("execute positioned 0.5 -60 0.5 unless entity @p[distance=..2] "
              "run setblock 6 -60 0 minecraft:diamond_block")
    c.wait(5)
    c.add("block_state", pos=[6, -60, 0], block="minecraft:diamond_block")
    c.command("gamemode spectator @p")
    c.command("tp @p 0.5 -57 0.5 0 -5")
    c.command("weather clear 9999s")
    c.wait(110)
    c.chat("clientweather rain")
    for time, label in [(4000, "day"), (15000, "night"), (4000, "morning")]:
        if time != 4000 or label != "day":
            c.command(f"time set {time}")
        c.wait(22)
        c.assert_state("world_time", time)
        c.quiet_photo(label)
    c.command("time set 12000")
    c.command("scoreboard objectives add elapsed dummy")
    c.command("execute store result score Before elapsed run time query time")
    c.command("gamerule minecraft:advance_time true")
    c.command("time resume")
    c.wait(80)
    c.command("time pause")
    c.command("gamerule minecraft:advance_time false")
    c.command("execute store result score After elapsed run time query time")
    c.command("execute if score After elapsed > Before elapsed run setblock 7 -60 0 minecraft:gold_block")
    c.wait(5)
    c.add("block_state", pos=[7, -60, 0], block="minecraft:gold_block")
    c.command("time set 4000")
    for dimension, dimension_id, y, name in [("the_nether", -1, 132, "nether"), ("the_end", 1, 80, "end"),
                                             ("overworld", 0, -57, "back")]:
        c.command(f"execute as @p in minecraft:{dimension} run tp @s 0.5 {y} 0.5 0 -5")
        c.until("dim", dimension_id, timeout=30000)
        c.wait(45)
        c.quiet_photo(name)
    c.assert_state("dim", 0)
    c.chat("clientweather off")
    c.quiet_photo("restored")
    c.write(root)


def preferences(root, future):
    """Use the game's config reader, including malformed values and unknown versions."""
    name = "future" if future else "preferences"
    records = dict(mode="THUNDER" if future else "RAIN", version="99.1.0" if future else "1.0.0",
                   bind_clear="key.keyboard.u", bind_off="key.keyboard.u",
                   bind_rain="key.keyboard.k " if not future else "key.keyboard.k",
                   bind_thunder="key.keyboard.j")
    with (root / f"{name}.bcfg").open("x") as f:
        for key, value in records.items():
            print(key, "=", json.dumps(value), file=f)
    c = Client(name)
    c.command("tp @p 0.5 -60 0.5 0 -7")
    c.wait(20)
    c.quiet_photo("initial")
    c.command("weather rain 9999s")
    c.wait(120)
    c.key("u")
    c.wait(10)
    c.quiet_photo("duplicate")
    c.key("k")
    c.wait(10)
    c.quiet_photo("invalid")
    c.key("j")
    c.wait(10)
    c.quiet_photo("last-key")
    c.chat("cweather controls")
    for row, key in enumerate(("U", "U", "Not Bound", "J")):
        c.key_label(row, "Not Bound" if future else key)
    c.photo("preloaded")
    c.key("escape")
    c.until("client.marrow_screen_open", False)
    c.chat("cweather off")
    c.quiet_photo("reset")
    c.write(root)


def biomes(root):
    """Native precipitation should respect the biome and cover above the camera."""
    c = Client("biomes")
    c.command("gamemode spectator @p")
    c.command("tp @p 0.5 -58 0.5 0 32")
    c.wait(20)
    c.command("fill -16 -61 -16 15 -61 15 minecraft:black_concrete")
    c.chat("cweather rain")
    c.wait(40)
    c.quiet_photo("temperate")
    c.command("fillbiome -16 -64 -16 15 -40 15 minecraft:desert")
    c.wait(45)
    c.quiet_photo("desert")
    c.command("fillbiome -16 -64 -16 15 -40 15 minecraft:snowy_taiga")
    c.wait(45)
    c.quiet_photo("snow")
    c.command("fill -16 -54 -16 15 -54 15 minecraft:stone")
    c.wait(45)
    c.quiet_photo("sheltered")
    c.command('execute if predicate {type:"minecraft:weather_check",raining:false} '
              'run setblock 0 -55 0 minecraft:lime_wool')
    c.wait(6)
    c.add("block_state", pos=[0, -55, 0], block="minecraft:lime_wool")
    c.add("block_state", pos=[0, -60, 0], block="minecraft:air")
    c.chat("cweather off")
    c.write(root)


def subtitles(root, volume=None):
    """Compare the game's own rain caption with and without a local override."""
    c = Client("subtitles")
    c.data["options"].update(showSubtitles=True, soundCategory_music=0.0,
                             soundCategory_weather=1.0, soundCategory_master=1.0)
    if volume is not None:
        c.data["options"].update(version=5141, preferredGraphicsBackend="opengl",
                                 maxFps=40, soundCategory_weather=float(volume))
    c.command("tp @p 0.5 -60 0.5 0 0")
    c.wait(75)
    c.photo("dry")
    for mode, label in [("rain", "rain"), ("thunder", "thunder"), ("off", "quiet")]:
        c.chat("cweather " + mode)
        c.wait(90)
        c.photo(label)
    c.command("weather rain 9999s")
    c.wait(160)
    c.photo("vanilla")
    c.chat("cweather clear")
    c.wait(90)
    c.photo("silenced")
    c.write(root)


def timer(root):
    """Observe eight real minutes within mc-driver's ten-minute scenario limit."""
    c = Client("timer-wet", width=432, height=243, scale=1, timeout=600)
    c.data["world"]["name"] = "soak"
    c.data["options"].update(renderDistance=4, maxFps=20, enableVsync=False,
                             soundCategory_music=0.0, preferredGraphicsBackend="opengl", version=5141)
    c.command("gamemode spectator @p")
    c.command("tp @p 0.5 -55 0.5 0 -7")
    c.command("weather clear 9999s")
    c.wait(25)
    c.chat("cweather rain")
    c.chat("clientweather toggleTimer")
    c.key("f1")
    c.until("hud_hidden", True)
    c.wait(15)
    c.photo("initial")
    for minute in range(1, 9):
        c.wait(1200)
        c.assert_state("world_time", 4000)
        c.photo(f"minute-{minute:02d}")
    c.key("f1")
    c.until("hud_hidden", False)
    c.chat("cweather toggleTimer")
    c.command('execute if predicate {type:"minecraft:weather_check",raining:false} '
              'run setblock 0 -60 0 minecraft:lime_wool')
    c.wait(7)
    c.add("block_state", pos=[0, -60, 0], block="minecraft:lime_wool")
    c.chat("clientweather off")
    c.quiet_photo("back")
    c.write(root)


def controls(root, compact=False):
    c = Client("small_keys" if compact else "keys", scale=3 if compact else 2, timeout=420)
    center = 213 if compact else 320
    right = center + 170
    footer = 223 if compact else 343

    def row(n):
        return 64 + n * 24

    def close():
        c.click(center + 70, footer)
        c.until("client.marrow_screen_open", False)
        c.wait(7)

    c.command("tp @p 0.5 -60 0.5 0 -7")
    c.wait(30)
    c.assert_state("client.gui_scale", c.data["gui_scale"])
    c.chat("cweather controls")
    for i in range(4):
        c.key_label(i, "Not Bound")
    c.photo("unbound")
    for i, key in enumerate(KEYS):
        c.click(right - 99, row(i))
        if i == 2:
            c.photo("listening")
        c.key(key)
        c.frames(18)
        c.key_label(i, key.upper())
    c.photo("bound")
    close()
    for i in [2, 3, 0, 1]:
        c.key(KEYS[i])
        c.wait(15)
        c.photo("key-" + MODES[i])
    c.key("t")
    c.until("client.text_input_active", True)
    c.key("j")
    c.key("escape")
    c.wait(10)
    c.quiet_photo("typing")
    c.key("e")
    c.until("mc_screen_open", True)
    c.key("k")
    c.key("escape")
    c.wait(10)
    c.quiet_photo("inventory")
    c.key("j")
    c.wait(10)
    c.chat("clientweather toggleTimer")
    c.healthy()
    c.reload()
    c.command("tp @p 0.5 -60 0.5 0 -7")
    c.wait(40)
    c.quiet_photo("restarted")
    c.chat("cweather toggleTimer")
    c.chat("clientweather toggleTimer")
    c.key("k")
    c.wait(10)
    c.photo("key-after-restart")
    c.chat("clientweather controls")
    for i, key in enumerate(KEYS):
        c.key_label(i, key.upper())
    c.click(right - 25, row(2))
    c.frames(15)
    c.key_label(2, "Not Bound")
    c.key_label(3, "J")
    c.photo("reset-one")
    c.click(right - 99, row(0))
    c.key("escape")
    c.frames(15)
    c.assert_state("client.marrow_screen_open", True)
    c.key_label(0, "Not Bound")
    c.click(center - 70, footer)
    c.frames(20)
    for i in range(4):
        c.key_label(i, "Not Bound")
    c.photo("reset-all")
    close()
    c.key("j")
    c.wait(12)
    c.quiet_photo("unchanged")
    c.chat("cweather off")
    c.write(root)


def menu(root):
    """Use the public Mod Menu configuration button with exactly two local mods."""
    c = Client("menu")
    c.healthy(mods=2)
    c.wait(32)
    c.key("t")
    c.until("client.text_input_active", True)
    c.act("type_text", text="/modmenu open")
    c.key("enter")
    c.until("client.marrow_screen_open", True)
    c.frames(15)
    c.frames(12)
    c.photo("opened")
    c.click(150, 160)
    c.photo("selected")
    c.click(622, 58)
    c.frames(12)
    c.photo("configure")
    for row in range(4):
        c.key_label(row, "Not Bound")
    c.click(391, 112)
    c.key("k")
    c.frames(15)
    c.key_label(2, "K")
    c.photo("assigned")
    c.click(400, 343)
    c.frames(12)
    c.photo("returned")
    c.assert_state("client.marrow_screen_open", True)
    c.key("escape")
    c.until("client.marrow_screen_open", False)
    c.key("k")
    c.wait(20)
    c.quiet_photo("from-menu")
    c.chat("cweather off")
    c.quiet_photo("from-off")
    c.write(root, mods=2)


def narrow_keys(root):
    """The game clamps a smaller requested window to 320 by 240."""
    c = Client("narrow_keys", width=320, height=240, scale=1)
    c.data["options"]["maxFps"] = 60
    c.wait(30)
    c.assert_state("client.gui_scale", 1)
    c.chat("cweather controls")
    for row in range(4):
        c.key_label(row, "Not Bound")
    c.photo("initial")
    c.key("tab")
    c.key("enter")
    c.frames(24)
    c.photo("listening")
    c.key("u")
    c.frames(24)
    c.key_label(0, "U")
    for row, key in enumerate(KEYS[1:], start=1):
        c.click(211, 64 + row * 24)
        c.frames(16)
        c.key(key)
        c.frames(24)
        c.key_label(row, key.upper())
    c.photo("bound")
    c.click(82, 224)
    c.frames(24)
    for row in range(4):
        c.key_label(row, "Not Bound")
    c.click(236, 224)
    c.until("client.marrow_screen_open", False)
    c.write(root)


def capture(root):
    c = Client("capture")
    c.command("tp @p 0.5 -60 0.5 0 -7")
    c.wait(25)
    c.chat("clientweather controls")
    c.key("tab")
    c.key("enter")
    c.frames(10)
    c.photo("keyboard-capture")
    c.key("u")
    c.frames(15)
    c.key_label(0, "U")
    c.photo("keyboard-bound")
    c.click(391, 88)
    c.key("tab")
    c.frames(15)
    c.key_label(1, "Tab")
    c.photo("tab-bound")
    c.click(391, 112)
    c.key("enter")
    c.frames(15)
    c.key_label(2, "Enter")
    c.photo("enter-bound")
    c.click(391, 136)
    c.click(240, 270)
    c.frames(15)
    c.key_label(3, "Left Button")
    c.photo("left-bound")
    c.click(391, 64)
    c.click(240, 260, "right")
    c.frames(15)
    c.key_label(0, "Right Button")
    c.photo("mouse-bound")
    c.click(399, 343)
    c.until("client.marrow_screen_open", False)
    for button, expected in [("left", "thunder"), ("right", "clear")]:
        c.act("click", x=640, y=360, action="tap", button=button, hold_ticks=2)
        c.wait(10)
        c.quiet_photo("button-" + expected)
    c.chat("cweather controls")
    c.click(391, 64)
    c.key("j")
    c.click(391, 88)
    c.key("j")
    c.frames(15)
    c.key_label(0, "J")
    c.key_label(1, "J")
    c.photo("duplicate")
    c.click(399, 343)
    c.until("client.marrow_screen_open", False)
    c.command("weather rain 9999s")
    c.wait(120)
    c.chat("cweather off")
    c.quiet_photo("true-rain")
    c.key("j")
    c.wait(10)
    c.quiet_photo("duplicate-selected")
    c.chat("clientweather controls")
    c.click(240, 343)
    for row in range(4):
        c.key_label(row, "Not Bound")
    c.click(399, 343)
    c.until("client.marrow_screen_open", False)
    c.write(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--local", action="store_true", help="Only generate the optional audio and timer tests")
    args = parser.parse_args()
    root = args.out
    root.mkdir(parents=True)
    if args.local:
        for volume in (0, 1):
            folder = root / f"audio-{volume}"
            folder.mkdir()
            subtitles(folder, volume)
        timer(root)
        return
    commands(root)
    controls(root)
    controls(root, compact=True)
    narrow_keys(root)
    menu(root)
    capture(root)
    conditions(root)
    biomes(root)
    subtitles(root)
    preferences(root, False)
    preferences(root, True)
    multiplayer.generate(root)


if __name__ == "__main__":
    main()
