# Verifying Weather Changer

Weather Changer for Marrow is an independent clean-room Blood mod targeting Minecraft 26.4.1 and Marrow 0.3.26, licensed under MIT. No external mod binaries or recordings are needed to run the checks below.

## What the client does

The mod owns `clientweather` and `cweather`. It consumes the whole command locally, including bad arguments. A different root such as `weather` remains untouched. The four choices call Marrow’s per-mod sky override. Both weather values inherit the current game state in Off, and the time argument always inherits. The chosen levels are applied on a change or a new connection. A rejected override reports an error and does not replace the preference.

| Capability | Use |
| --- | --- |
| Render | Set or release the client’s own weather override. |
| WorldRead | Check whether the client has a world and whether the connection changed. |
| Input | Read button edges and key names. Cancel assignment input only in the key editor. |
| Hud | Present local feedback and draw the controls when opened. |
| Assets | Resolve translated text. |
| Save | Read and store the client’s preferences. |

No network service, server hook, world write, synthetic input, class patch or content registration is part of the mod. Weather only affects the client presentation. No worker, separate scheduler, server installation or external mod is required.

### Player-visible design notes

- The key editor is available from a compatible mod list or `/cweather controls`. The four actions start unbound (`Local Weather: Clear`, `Off`, `Rain`, `Thunder`). Minecraft’s native key list cannot represent these bindings while retaining this local pack on all tested server types.
- An early prototype with native key declarations worked on a vanilla server. On a Marrow pack change the same client lost the local mod because the declarations emitted content records. The build check now rejects such records, class patches and a required pack hash. Keep the client pack separate from packs that add blocks, items or server components. A server can still disallow local mods or provide a colliding mod ID.
- Local messages use the game’s text rendering. English feedback is included (`Local weather set to Clear.` / `Off.` / `Rain.` / `Thunder.`, `Weather timer enabled.` / `disabled.`). Command diagnostics and built-in controls use the current Minecraft translations. The explanatory message for invalid input only contains recognized words.
- Preferences use Marrow’s per-client configuration (`config/weather-changer.bcfg`), with host autosave and immediate key writes when possible. Unsupported config versions remain untouched.
- The optional timer is session-only. See the observations below for how the timer schedule works.

### Timer observations

The optional timer runs independently of the world clock and can transition any of the four selections, including Off. Enabling or disabling it posts a local chat confirmation, while automatic weather transitions occur silently. Disabling the timer leaves the last selection in place, manual selections do not disable it, and after a client restart the last mode is restored with the timer disabled.

The timer picks a whole dry interval from 20 through 28 minutes once per session for Off and Clear, and checks Rain and Thunder on odd minutes. All deadlines use time since host startup, even when enabled later. A manual change or a second toggle preserves the clock phase.

For each transition roll (100 equally likely buckets), dry states assign 50 buckets to rain, 25 to thunder, and 25 to no change. Rain intensifies to thunder on 5 rolls or clears on 15. Thunder eases to rain on 15 rolls. Unit tests exhaust all 100 buckets. Each client rolls independently.

In real-time Marrow runs, a dry-session run transitioned from Clear to Rain near minute 25, updating the saved mode to `RAIN` while the test server clock remained paused at 4000 with clear weather. After quitting and relaunching, the client restored Rain with the timer disabled, and Off revealed the server’s clear sky. Wet-session eight-minute runs likewise confirmed automatic transitions back to Clear with no server impact.

## Repeat the checks

Run the [build instructions](../README.md#build-or-modify) first. The verifier uses the SDK’s simulated host for command parsing, action-bar and chat routing, save failures, refused rendering, editing, focus loss, duplicate keys, rejoin and isolated render slots. It runs the regular tests plus 256 seeds per parameterized test. The host’s block fuzzer is a smoke test only. This mod registers no blocks.

The verifier checks wiring and the sandbox, packs without shrinking, compares every unpacked member with its source and builds a release clot from those two layers with `--no-export-content`. It inspects the compiled identity, side, capabilities, hooks, content, language table and digest. Only the editable code and language layers are intended for distribution.

### Play tests

Use a provisioned Marrow Fleet installation with the 0.3.26 runtime and 26.4.1 game files on each host. Put a JDK 25 toolchain including `javac` and `jar` on your path and install Pillow for the image assertions. Use your Fleet aliases in `FLEET_HOSTS`. All game actions in this suite target fresh disposable test worlds. They are separate from the port.

```sh
python3 tests/run_fleet.py --hosts "$FLEET_HOSTS" \
  --mod ../weather-build/unpacked --out ../weather-live \
  server fuzz commands keys small_keys narrow_keys capture conditions biomes subtitles vanilla marrow staged
```

For a host matching the native build platform, supply `../weather-build/weather-changer.clot` to test the exact replayed binary. The unpacked directory lets Fleet compile the same sources for other target platforms. Use a new output directory for each invocation. You can specify just one case to repeat a failed or interrupted run.

| Case | Required evidence |
| --- | --- |
| `commands` | Both roots and tab completion, local diagnostics, all four sky states, server weather changes under a clear override and both timer confirmations. |
| `keys` and `small_keys` | The actual GUI scale, editor tree and bounds, input suppression in chat and inventory, action-bar frames, a second game process using the same world, reset and unbind. |
| `narrow_keys` | A 320 × 240 game window with a scale of one, keyboard capture, mouse interaction, reset and Done. The game clamps a 320 × 180 request to 320 × 240. An SDK test checks 320 × 180 separately. |
| `capture` | Keyboard-only capture, Enter, Tab, both main mouse buttons, duplicate bindings and reset. |
| `conditions` | A dry player cannot launch with Riptide under local thunder. Under real rain the same player can launch despite local clear. The server clock advances. Day, night, Nether, End and Overworld return use the appropriate sky. |
| `biomes` | Rain streaks over a dark floor, white flakes in a snowy biome, no precipitation under a solid roof or in a desert, no server snow from the override. |
| `subtitles` | Local rain and thunder show the same rain subtitle as real server rain. Off on a dry server and Clear on a wet server suppress it. |
| `vanilla` and `marrow` | Two unprivileged players on one server, first without a server pack and then with an empty Marrow pack. The viewer sets a key, changes weather and restarts while the observer stays connected. |
| `staged` | A preloaded client file, duplicate and invalid keys, multiplayer restart and independent local choices. |
| `server` | A dedicated server accepts ordinary weather and clock commands without activating the client behavior. |
| `fuzz` | No host traps or violations in the runtime smoke test. |

For direct singleplayer config staging use `preferences` and `future` on Linux Fleet clients. The Windows singleplayer driver clears staged files before launch. The `staged` case uses the multiplayer runner’s per-client directories.

```sh
python3 tests/run_fleet.py --hosts "$LINUX_HOST" \
  --mod ../weather-build/unpacked --out ../weather-config preferences future
```

The multiplayer probe in [WeatherTrace.java](../tests/WeatherTrace.java) listens to standard Java Flight Recorder packet events. It counts command, suggestion and chat traffic by category. It does not transform game classes or read payloads. Each viewer process issues one deliberate `/list` command as a positive control. The checks require exactly those two commands at the server and none from the observer. Ordinary gameplay traffic is outside this counter. The probe is built into the test output directory and never goes in either distribution layer.

[assertions.py](../tests/assertions.py) checks the actual images as well as the driver results. It compares fixed sky regions from the paired views, camera pose, HUD state, world time, weather predicates, rejoin count, diagnostics and traffic. The subtitle test compares the glyphs against a real server rain caption in the same run. Use the default English font and language. Keep logs and unreviewed captures local.

### Optional local audio and timer checks

Generate these longer scenarios outside the checkout with `python3 tests/scenarios.py --local ../weather-local`. Use a fresh game directory for each run. On Linux with OpenGL, the driver command below uses the same 26.4.1 game cache, runtime agent, native library and Java 25 as your regular isolated test setup. Choose a new `run` and a matching `scenario` each time. Omit `--audio-wav` for the timer case.

```sh
run="$PWD/../sound-on"
scenario="$PWD/../weather-local/audio-1/subtitles.json.txt"
mkdir "$run" && mkdir "$run/tmp"
TMPDIR="$run/tmp" marrow mc-driver --mc 26.4.1 --java "$JAVA_HOME/bin/java" \
  --marrow-games "$GAME_CACHE" --dll "$MARROW_LIB" --agent-jar "$AGENT_JAR" \
  --clot ../weather-build/weather-changer.clot --scenario "$scenario" \
  --out-dir "$run/frames" --strict-input --strict-logs --require-runtime \
  --headless --keep-gamedir --timeout-sec 720 --audio-wav "$run/weather.wav"
cp "$run"/tmp/opencode/*/logs/latest.log "$run/frames/"
python3 tests/weather_audio.py "$run/frames" "$run/weather.wav"
```

Repeat with `audio-0/subtitles.json.txt` and add `--muted` to the Python check. The scenarios disable music and set Weather to full or zero volume. The checker reads 1.75 seconds of the original OpenAL Soft recording immediately before each screenshot. Preserve the original timestamps. It compares local rain and thunder with real rain, checks silence in the dry states, then checks silence throughout the muted run. Delete the recordings after measuring. This checks the mix and captions. It does not test speaker playback or accessibility narration.

For `timer-wet.json.txt`, replace the last command with `python3 tests/assertions.py --local "$run/frames"`. The camera stays fixed for eight minutes while the world clock stays at 4000. The checker requires a visible automatic transition and checks that only manual choices were announced. It also checks the server stayed clear and Off restored its sky. A run without a change is inconclusive because a roll may keep the current selection. Repeat with a fresh client. The seeded tests cover timing and all transition outcomes deterministically.

The dry interval exceeds the driver’s ten-minute scenario limit. To check it manually, start a fresh client, keep a disposable test server clear and freeze the world clock in daylight. Set `/cweather clear` and `/cweather toggleTimer`. Watch for rain or thunder over the next half hour, then disable the timer, use `/cweather off` and compare with the server. Measure from startup, including time spent at the title screen.

### Optional Mod Menu integration

For this test only, use the code and assets layers from [Mod Menu 0.0.2](https://github.com/MarrowMC/modmenu/releases/tag/v0.0.2). Extract both to `../menu/modmenu` and copy `../weather-build/unpacked` to `../menu/weather-changer`. Build and test in singleplayer with the two client mods.

```sh
marrow fuse --compile ../menu --mc 26.4.1 --release \
  --sandbox --check-sides --no-export-content -o ../menu.clot
python3 tests/run_fleet.py --hosts "$MATCHING_HOST" \
  --mod ../menu.clot --out ../weather-menu menu
```

The scenario opens the mod list, selects Weather Changer, opens its settings, binds Rain, returns via Done and tests the key and Off in the world. Mod Menu is optional. The ordinary `/cweather controls` route needs only Weather Changer.

### Weather-dependent neighbors

Build a separate server-only pack from [Crops Love Rain](https://github.com/FloorIsGround/marrow-crops-love-rain/tree/cb1ec0ac3eec1e5fa77cc8f750bd631b33e03f01) and [Snow Under Trees](https://github.com/FloorIsGround/marrow-snow-under-trees/tree/89c216e2cafd84f0a0cb7f7b35b47e18c867a862). Put the editable releases in separate subdirectories under `../neighbors`. Use a compatible server platform for the following local build.

```sh
marrow fuse --compile ../neighbors --mc 26.4.1 --release \
  --sandbox --check-sides --no-export-content -o ../neighbors.clot
python3 tests/run_fleet.py --hosts "$MATCHING_HOST" \
  --mod ../weather-build/weather-changer.clot --mixed ../neighbors.clot \
  --out ../weather-neighbors neighbors
```

The scenario first checks for dry ground below a snowy canopy during local thunder on a clear server. With the viewer set to clear and real rain falling, it compares ripe wheat counts in exposed and glass-covered plots and checks for snow beneath leaves. The test accelerates random ticks only on the disposable server. Crop and snow counts vary.

### Gallery

```sh
python3 tests/run_fleet.py --hosts "$MATCHING_HOST" \
  --mod ../weather-build/weather-changer.clot --out ../weather-gallery lake
```

[scene.py](../tests/scene.py) builds the lakeside cabin. Both clients face it at the same position, at world time 3500, FOV setting 70 and 1920 × 1080. The viewer’s `clear.png`, `rain.png` and `thunder.png` are ordinary game captures with the HUD hidden. The server stays clear for all three. Inspect the original frames before copying them into `docs/media`.
