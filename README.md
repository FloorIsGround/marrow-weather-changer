# Weather Changer for Marrow

Choose a clear sky, rain or thunder on your own screen. Other players see the server’s weather. This is an independent clean-room Blood mod for **Minecraft 26.4.1** and **Marrow 0.3.26**, inspired by client-side weather changers.

<!-- release-gallery -->
![Clear skies above a lakeside cottage.](docs/media/clear.png)

[Download 0.1.0](https://github.com/FloorIsGround/marrow-weather-changer/releases/tag/v0.1.0) · Client only · [Release checks](release/README.md)

<details>
<summary>More gameplay screenshots</summary>

![Local rain falls over the lake while the server stays clear.](docs/media/rain.png)

Local rain falls over the lake while the server stays clear.

![Thunder darkens the sky without changing the time of day.](docs/media/thunder.png)

Thunder darkens the sky without changing the time of day.

</details>

<!-- /release-gallery -->

## Change the weather

Install on the client. No server component or operator permission is required. Type `/cweather rain` to try it, then `/cweather off` to see the current server weather again. The longer command `/clientweather` accepts the same arguments.

| Argument | What happens |
| --- | --- |
| `off` | Follow the server. This is the default. |
| `clear` | Show clear skies, even during a storm. |
| `rain` | Show rain. Cold biomes get snow and dry biomes stay dry. |
| `thunder` | Show a darker storm sky with precipitation. |
| `toggleTimer` | Turn automatic weather changes on or off for this client session. |
| `controls` | Open the local key editor. |

Weather follows the game’s clock, biomes and roofs. The mod leaves lightning strikes, crop growth, snow accumulation and Riptide eligibility to the server. A thunder override does not create lightning bolts.

The timer runs independently of the world clock and can change any of the four selections, including Off. It may take several minutes to see a change. Use `/cweather toggleTimer` until you see **Weather timer disabled.** to keep the current selection. See [timer observations](docs/verification.md#timer-observations) for how the timer schedule works.

## Set keys

Run `/cweather controls`. If you use [Mod Menu](https://marrowmc.com/mods/modmenu/), select Weather Changer and click the sliders in the top right. Select a row and press a key or mouse button. Press Escape while listening to unbind it. **Reset** clears one binding and **Reset Keys** clears all four. The buttons start unbound.

Each press selects a mode directly and confirms it above the hotbar. Commands reply in chat. Red brackets mark keys shared with another action. A shared key still performs its ordinary game action. For a key shared by two weather actions, priority is Thunder, Rain, Clear, then Off.

On Marrow 0.3.26 the key editor lives outside **Options → Controls**. Registering native key rows on this version causes the client pack to be dropped when a server supplies its own pack. The local editor keeps the commands and keys available across a pack change.

## Preferences

The last mode and key choices carry over to other worlds and restarts. The timer starts disabled after a restart. Marrow saves the preferences in `config/weather-changer.bcfg`. You can use the controls in game or edit the file with the client closed.

```ini
version = "1.0.0"
mode = "OFF"
bind_clear = "key.keyboard.unknown"
bind_off = "key.keyboard.unknown"
bind_rain = "key.keyboard.unknown"
bind_thunder = "key.keyboard.unknown"
```

Modes are `OFF`, `CLEAR`, `RAIN` and `THUNDER`. For example, `key.keyboard.k` binds K. Unknown keys are inactive. An unrecognized mode follows the server. An unknown configuration version is left unchanged. The mod does not import or edit Minecraft’s `options.txt` or other loaders’ JSON files.

## Build or modify

Use Marrow 0.3.26 with its matching SDK and native library, Blood 0.0.26, a supported Clang driver, Bash and Python 3. Set `MARROW_SDK`, `MARROW_LIB` and `BLOOD_CC` for that toolchain and put `marrow` and `blood` on the path. From the checkout, give the verifier a new output directory outside it.

```sh
python3 tools/verify.py ../weather-build
```

The verifier runs the checks, creates editable code and language layers in `../weather-build/layers`, unpacks them and builds `../weather-build/weather-changer.clot`. Use the compiled pack with a separate Marrow client on the build platform. Include Weather Changer in a local client pack and keep local client mods enabled when joining a server.

Edit `mod/` to change the implementation. Rebuild into a new directory and replace the old client pack with your build. To work from a distribution, extract both the `.marrow` archive and its matching assets ZIP into the same folder and follow [NOTICE](NOTICE). See [verification](docs/verification.md) for the gameplay tests, technical limits and reproduction instructions.

## License

Weather Changer for Marrow is licensed under the **MIT License**. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

This project is an independent clean-room Blood mod inspired by client-side weather changers. The screenshots show a test world built with vanilla blocks. No third-party code, icons, textures or audio are bundled. This project is not affiliated with or endorsed by any upstream mod authors, MarrowMC, Mojang Studios or Microsoft.
