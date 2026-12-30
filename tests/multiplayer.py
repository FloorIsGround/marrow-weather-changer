"""Two non-operator clients, a single disposable server, and a read-only packet counter."""
import json
import subprocess
from pathlib import Path

import scene


def make_probe(out):
    """Compile a test listener outside the mod and the checkout."""
    directory = out / "trace-classes"
    directory.mkdir()
    source = Path(__file__).with_name("WeatherTrace.java")
    manifest = out / "trace.mf"
    manifest.write_text("Premain-Class: WeatherTrace\n")
    subprocess.run(["javac", "--release", "21", "-d", directory, source], check=True)
    subprocess.run(["jar", "--create", "--file", out / "trace.jar", "--manifest", manifest,
                    "-C", directory, "."], check=True)


class Session:
    def __init__(self, name):
        self.name = name
        self.viewer = name == "Viewer"
        self.steps = []

    def add(self, kind, **kwargs):
        self.steps.append(dict(type=kind, **kwargs))

    def wait_ms(self, ms):
        self.add("wait", ms=ms)

    def wait(self, ticks):
        self.wait_ms(50 * ticks)

    def sync(self, name):
        self.add("barrier", name=name)

    def command(self, text, delay=10, **options):
        # This step goes through Fleet's test server console. Both players
        # stay unprivileged throughout the scenario.
        if self.viewer:
            self.add("server_cmd", text=text.replace("@p", "@a"), wait_ms=delay, **options)

    def local(self, text, delay=900):
        if self.viewer:
            self.add("player_cmd", text="/" + text)
            self.wait_ms(delay)

    def complete(self, prefix):
        """Submit one unambiguous suggestion while the packet counter is active."""
        if not self.viewer:
            return
        self.add("key", key="t")
        self.check("client.text_input_active", True)
        self.add("type_text", text="/" + prefix)
        self.add("wait", frames=15)
        self.add("key", key="tab")
        self.add("wait", frames=12)
        self.add("key", key="enter")
        self.check("client.text_input_active", False)
        self.wait_ms(3500)

    def check(self, field, value):
        self.add("assert_state", path=field, equals=value, timeout_ms=20000)

    def clean(self):
        for key, value in [("in_world", True), ("active_mods", 1), ("trap_count", 0),
                           ("quarantined_count", 0), ("dropped_commands", 0),
                           ("failed_mods", 0), ("client.dropped_text_input_chars", 0),
                           ("client.dropped_world_clicks", 0)]:
            self.check(key, value)

    def pair(self, name):
        self.sync(name)
        self.check("hud_hidden", True)
        self.check("mc_screen_open", False)
        self.wait_ms(850)
        self.add("state", save_as=name + ".json")
        self.add("screenshot", file=name + ".png")
        self.sync(name + "-captured")

    def verify_weather(self, raining, marker):
        test = json.dumps(dict(type="minecraft:weather_check", raining=raining, thundering=False),
                          separators=(",", ":"))
        self.command(f"execute if predicate {test} run say {marker}", expect_log=marker)

    def assign_clear_key(self):
        if not self.viewer:
            return
        self.local("cweather controls")
        self.check("client.marrow_screen_open", True)
        for key in ("tab", "enter", "u", "escape"):
            self.add("key", key=key)
            self.add("wait", frames=12)
        self.check("client.marrow_screen_open", False)

    def use_clear_key(self):
        if self.viewer:
            self.add("key", key="u")
            self.wait_ms(900)

    def test_neighbors(self):
        """Verify server-side weather in two adjacent plots and a snowy grove."""
        self.command("gamerule minecraft:random_tick_speed 0")
        self.command("gamemode creative Viewer")
        self.command("tp Viewer 256.5 -60 256.5 0 0")
        self.command("fillbiome 240 -64 256 255 -40 271 minecraft:snowy_taiga")
        self.command("fill 243 -56 259 252 -56 268 minecraft:spruce_leaves[persistent=true]")
        self.command("fill 243 -55 259 252 -55 268 minecraft:snow")
        self.command("scoreboard objectives add weather_lab dummy")
        self.command("gamerule minecraft:random_tick_speed 128", delay=4500)
        self.command("gamerule minecraft:random_tick_speed 0")
        self.command("execute if block 247 -60 264 minecraft:air run say DRY_UNDER_LEAVES")
        self.use_clear_key()
        self.command("weather rain 9999s", delay=7200)
        self.verify_weather(True, "SERVER_RAIN_DURING_CLEAR")

        # A short burst gives each plant about one random tick on average.
        # Compare the two halves with the same light, soil, seed and age.
        self.command("fill 260 -61 256 291 -61 271 minecraft:farmland[moisture=7]")
        self.command("fill 276 -55 256 291 -55 271 minecraft:glass")
        self.command("fill 260 -60 256 291 -60 271 minecraft:wheat[age=6]")
        self.command("gamerule minecraft:random_tick_speed 96", delay=2400)
        self.command("gamerule minecraft:random_tick_speed 0")
        for name, start in [("Outside", 260), ("Sheltered", 276)]:
            self.command(f"execute store result score {name} weather_lab run fill "
                         f"{start} -60 256 {start+15} -60 271 minecraft:air replace minecraft:wheat[age=7]")
        self.command("execute if score Outside weather_lab > Sheltered weather_lab run say OUTDOOR_BONUS")
        self.command("gamerule minecraft:random_tick_speed 256", delay=15000)
        self.command("gamerule minecraft:random_tick_speed 0")
        self.command("execute store result score Understory weather_lab run fill "
                     "244 -60 260 251 -60 267 minecraft:air replace minecraft:snow")
        self.command("execute if score Understory weather_lab matches 1.. run say SNOW_UNDER_LEAVES")
        self.command("gamemode spectator Viewer")
        self.command("tp @a 256.5 -56 256.5 0 -5")
        self.wait_ms(500)

    def play(self, variant):
        self.clean()
        self.sync("ready")
        self.command("gamerule minecraft:advance_time false")
        self.command("gamerule minecraft:advance_weather false")
        self.command("gamerule minecraft:spawn_mobs false")
        self.command("gamemode spectator @a")
        self.command("weather clear 9999s")
        if variant == "lake":
            scene.build(self, 256, 256)
            self.command("execute if block 248 -51 263 minecraft:dark_oak_log run say CABIN_LOADED",
                         expect_log="CABIN_LOADED")
            self.command("tp @a 256.5 -58.9 248.5 0 -4", delay=2000)
            # Residents from structures can load after the first player
            # arrives. Keep the same quiet shore in all three frames.
            self.command("execute positioned 256 -60 256 unless entity "
                         "@e[type=minecraft:villager,distance=..64] run say SHORE_READY",
                         expect_log="SHORE_READY")
            self.command("forceload remove 200 224 312 311")
        else:
            self.command("time set 3500")
            self.command("tp @a 256.5 -56 256.5 0 -5")
        self.sync("placed")
        self.wait_ms(2500)
        self.local("list", 2200)
        if variant == "staged":
            self.add("logs_contains", pattern="Local weather ready: RAIN")
            if not self.viewer:
                self.add("player_cmd", text="/clientweather off")
                self.wait_ms(750)
        else:
            self.assign_clear_key()
        self.sync("bindings-set")
        self.add("key", key="f1")
        self.sync("hidden")
        self.local("clientweather clear")
        self.pair("clear")
        if variant == "plain":
            self.complete("cweather rai")
        else:
            self.local("cweather rain", 3500)
        self.pair("rain")
        if variant == "plain":
            self.complete("clientweather thun")
        else:
            self.local("clientweather thunder", 3500)
        self.verify_weather(False, "SERVER_CLEAR_DURING_THUNDER")
        self.pair("thunder")
        # Only Viewer quits. Observer stays online on the same server.
        if self.viewer:
            self.add("disconnect")
            self.add("reconnect")
            self.wait_ms(1600)
            self.clean()
            self.add("key", key="f1")
        self.pair("restart")
        if variant == "neighbors":
            self.test_neighbors()
        else:
            self.use_clear_key()
            if self.viewer and variant == "staged":
                # The config deliberately contains a malformed K key name.
                self.add("key", key="k")
                self.wait_ms(700)
            self.command("weather rain 9999s", delay=6800)
            self.verify_weather(True, "SERVER_RAIN_DURING_CLEAR")
        self.pair("reverse")
        self.local("clientweather off")
        self.pair("off")
        self.local("cweather toggleTimer")
        self.local("clientweather toggleTimer")
        self.local("cweather Clear")
        self.local("clientweather rain extra")
        self.local("list", 3200)
        self.sync("trace-settled")
        self.clean()
        for pattern in ["Local weather set to Thunder.", "Local weather set to Clear.",
                        "Local weather set to Rain.", "Local weather set to Off.",
                        "Weather timer enabled.", "Weather timer disabled."]:
            expected = self.viewer or (variant == "staged" and pattern.endswith(" Off."))
            self.add("logs_contains" if expected else "logs_absent", pattern=pattern)
        self.sync("done")

    def write(self, folder):
        frames = [item["file"] for item in self.steps if item["type"] == "screenshot"]
        with (folder / (self.name + ".json.txt")).open("x") as f:
            json.dump(dict(name=self.name, expect_shots=frames, steps=self.steps), f, indent=2)
            f.write("\n")


def generate(root):
    make_probe(root)
    for name in ["Viewer", "Observer"]:
        for variant in ["plain", "lake", "neighbors", "staged"]:
            session = Session(name)
            session.play(variant)
            target = root / variant
            target.mkdir(exist_ok=True)
            session.write(target)
