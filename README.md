<img width="1672" height="941" alt="The Bourne Conspiracy_ Revived" src="https://github.com/user-attachments/assets/35c42ca2-aa91-4b66-8b88-c738385de260" />

# The Bourne Conspiracy - Xbox 360 Recompilation

A native Windows port of *Robert Ludlum's The Bourne Conspiracy* (Xbox 360, title ID `565507D4`), built by statically recompiling the original game code to C++ with the [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk). It is not an emulator: the game code is translated ahead of time and compiled into a normal Windows executable.

**This repository contains no game files.** You need your own legally obtained copy of the game.

## Status

**Fully playable.** The whole game has been played through from start to finish at 60 FPS, on the native Vulkan renderer.

## Requirements

- Windows 10/11, x64, with a graphics card and driver that support Vulkan. (Linux: an experimental build, `BourneConspiracy-linux-x86_64`, is on the releases page.)
- A CPU with **6 or more threads** recommended (a modern 6-core, or a 4-core with Hyper-Threading). **4 threads works:** a player on an Intel Core i5-2550K holds 30 FPS, but the first install takes about 20 minutes (the game is built on your PC) and there can be short sound dropouts just after a level loads. If you hear them, set **Audio buffer** to **Large** in the launcher's Audio tab. CPUs with 2 threads aren't supported.
- Your own Xbox 360 disc image of the game, as an `.iso` file: the installer reads the game straight from it, so there's nothing to extract by hand. If you've already extracted your disc (with extract-xiso, say), you can choose that folder instead.
- One of the **supported discs** below.
- An internet connection for the first install, if the C++ build tools aren't on your PC yet (the installer downloads them), and some free disk space for the game files and the build.

## Supported discs

The port is built for each disc's own game code, so the installer checks the disc's **media ID** (it shows it as soon as you choose your disc image) and installs only the discs listed here.

| Disc | Media ID | Game language | Launcher language |
| --- | --- | --- | --- |
| Retail disc (region-free) | `36BCBAA4` | English, French, German, Spanish or Italian: picked at install (Windows' language to start with; reinstall to change it) | The game's language |
| Russian edition (*Конспирация Борна*) | `4DE6B22E` | Russian (the disc's English files aren't used) | Russian |

The Russian edition is its own build of the game (a month newer than the retail disc), so the port is built for it separately ([editions/README.md](editions/README.md)). Saves work with both. If your disc shows another media ID, open an issue with it so it can be added.

## Install

1. Make an `.iso` image of your own game disc, if you don't have one yet.
2. Download **`BourneConspiracy.exe`** from the [latest release](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/releases/latest) and run it.
3. Choose your `.iso` file (**Choose ISO...**), or your already-extracted game folder (**Folder...**: the one with `default.xex` in it), and where to install, then click **Install**. The installer checks that it's The Bourne Conspiracy, extracts or copies the game files, installs the Visual Studio C++ build tools if they're missing (several GB, 10-30 minutes), and builds the game on your PC. The first install takes a while (the game's code is compiled on your PC); if it stops, run it again and it resumes.
4. When it's done, `BourneConspiracy.exe` becomes the launcher, with a desktop shortcut: pick your settings and click **Play**.

Keep your `.iso` (or game folder): reinstalls can use it to check and repair the game files.

## Update

**Every new release needs the game reinstalled.** Each release changes the game's code, and the game is built on your PC, so the new code only takes effect once it's rebuilt:

1. Get the new `BourneConspiracy.exe`: the launcher tells you when a release is out, and **Download and update** downloads it and starts it (or download it from the releases page and run it). It opens as the launcher and keeps your settings.
2. The new launcher shows a red notice that the game needs rebuilding. Click **Reinstall now** (or **Reinstall from a disc image...**) and pick your disc image again. Keep your ISO for this.
3. Wait for the build (several minutes; the game files aren't extracted again if they're already there).

## Building from source (developers)

Players don't need this: the installer above does all of it. To build the game yourself from this repository:

- Visual Studio 2026 (or 2022) with **Desktop development with C++** and **C++ Clang tools for Windows**
- Python 3 on PATH
- Your own Xbox 360 disc image of the game

1. Extract the game from your ISO with [extract-xiso](https://github.com/XboxDev/extract-xiso):
   ```
   extract-xiso -s -d "<path>\tbc-game" "<path>\game.iso"
   ```
2. Place the extracted folder so it matches the paths in `tbc_manifest.toml` (by default `../bourne-conspiracy-x360-port/tbc-game` relative to this repo), or edit `game_root` and `file_path` in the manifest to point at it.
3. From an **x64 Native Tools Command Prompt for VS**, in this folder, build the ReXGlue SDK v0.10.1 with this port's patches and the native renderer (into `C:\rexglue-src`), then the game:
   ```
   tools\build_native.bat
   cmake --preset win-amd64-relwithdebinfo -DCMAKE_PREFIX_PATH=C:/rexglue-src/rexglue-sdk/out/install/win-amd64
   cmake --build out\build\win-amd64-relwithdebinfo
   ```
   The first game build runs ReXGlue code generation (about 2 minutes) and then compiles the generated code, which takes a while. `installer\build_installer.bat` then packs the launcher and installer, `installer\dist\BourneConspiracy.exe`.

### Run

Double-click `run_tbc.bat`, or:

```
out\build\win-amd64-relwithdebinfo\tbc.exe --game_data_root "<path>\tbc-game" --gpu_plugin native --log_level debug --log_file tbc_log.txt
```

## How the port works

ReXGlue's analyzer misses some functions, mostly small virtual-function stubs that are only ever called through pointers. These are added by hand:

- `default_functions.toml` - function starts found from codegen errors and runtime crashes.
- `default_functions_scan.toml` - function starts found by scanning the decrypted executable: addresses stored in the game's data (virtual function tables) and code left uncovered between known functions. Every entry is checked to follow a return or jump instruction (or alignment padding), so it can't split an existing function.

If the game crashes with `Call to invalid or unregistered function at guest address 0x...`, that address is another missed function: add it to `default_functions.toml` and rebuild.

## Performance and 60 FPS

The original game runs at 30 FPS: it asks Direct3D to wait two screen refreshes per frame. `src/fps_unlock.cpp` can change that, set with the launcher's **Frame rate** option (30, 40, 50, 60, or 120, 144 and Unlimited, experimental) or `--frame_rate=60` (or `--frame_rate=0` for no limit; the launcher then also raises the engine's own cap, `MaxSmoothedFrameRate`). Above 60 is experimental: a scripted scene or a fight may misbehave.

The launcher also turns off the graphics plugin's imitation of the Xbox 360 vblank wait (`--vsync=false`), which slept on every GPU wait and cost a lot of frame rate, and lets `tbc.exe`'s own frame limiter (`src/frame_pacing.cpp`) hold the chosen rate instead. This approach comes from the Table Tennis PC port. Together with an FPS counter that no longer forces extra repaints, it took the busiest scene from about 48 to the mid-50s FPS at 1x.

**Native renderer (0.2.3; the only renderer since 0.3.7).** The game draws with Skullburglar's native Vulkan renderer. Until 0.3.6 the launcher's **Renderer** setting could also pick ReXGlue's Xenos (Direct3D 12); that choice is gone. Native draws the game's graphics as ordinary Vulkan rendering instead of imitating the Xbox 360's EDRAM, and in testing it ran smoothly at 720p, 1440p and 4K render resolution on an RTX 4080 Super, where Xenos drops to the 40s at 1440p and about 22 at 4K (figures below). It needs the game's 2x MSAA off, which is now the default (`src/msaa.cpp`). The FPS figures and the notes on the graphics path below were measured with Xenos, and are kept for the record.

**60 FPS has been played through.** The original game was only ever tuned for 30 FPS, but the whole game has now been played from start to finish at 60. If something still looks too fast, too slow or broken, switch back to 30 and report it. Other caveats:

- Above 30 FPS, a scripted moment can now and then stall, rarely at 60. Known spot: in the second level, Solomon's intro takedown in the warehouse sometimes never starts (he stands still and can't be hurt). If one sticks, load the last checkpoint and play that part at 30, then switch back. The boat fight's stall (an enemy of the second wave staying on the support ship) is fixed since 0.3.14: enemies' scripted moves run in 30 FPS-sized steps at any frame rate.
- Heavy scenes don't hold 60. The runtime's imitation of the Xbox 360 graphics hardware is expensive, so even a fast graphics card dips into the 40s in busy areas. Expect an uneven frame rate rather than a steady 60.
- Higher render resolutions still cost more than in PC games. With the **Graphics path** on Auto or ROV, 2560×1440 reaches the mid-40s in the busy street. 3840×2160 reaches about 22, so it's playable but below 30 there; 2x is the better choice for a steady 30 or more.

### Tested on

| | |
|---|---|
| CPU | Intel Core i7-12700KF |
| RAM | 32 GB DDR4 |
| GPU | NVIDIA GeForce RTX 4080 SUPER (driver 621.01) |
| OS | Windows 11 |
| Build | ReXGlue SDK v0.10.1, RelWithDebInfo |

Frame rate at 60 FPS in the busy street at the start of the first level:

| Render resolution | FPS now | FPS before the pacing change | GPU load (before) |
|---|---|---|---|
| 1280×720 (1x) | mid-50s | about 48 (dips to about 40 as the level opens) | about 85% |
| 2560×1440 (2x) | mid-40s with ROV (mid-teens with RTV) | about 15-25 | close to 100% |
| 3840×2160 (3x) | about 22 with ROV (about 7 with RTV)* | under 10 | close to 100% |

\* From the GPU time in a PIX capture (45.7 ms per frame with ROV, 139.1 ms with RTV), not the in-game counter.

"Before" was measured with the old pacing and the old FPS counter overlay; "now" with the new pacing, the native FPS counter and Original Xbox 360 frame pacing unticked. At 2x the graphics card is the limit, which pacing can't help.

**Why higher resolutions were slow.** The Xbox 360 draws into 10 MB of fast on-chip memory (EDRAM) and reuses pieces of it for different images within a frame. The runtime's default way of imitating it on NVIDIA and AMD (`rtv`) gives each image its own render target and copies pixels between them whenever the game reuses a piece. Bourne does that about 1,800 times a frame. A PIX capture of the first street put those copies at 12 ms of a 22.5 ms frame at 1x, and at 54 of 68 ms at 2x, where each copy has four times the pixels. The other path (`rov`) keeps EDRAM as one buffer and blends in the pixel shaders, so it needs no copies. At 2x that took the street from the mid-teens to the mid-40s FPS. At 3x the copies took 116 of 139 ms; with ROV the whole frame is 46 ms. The game's own drawing then becomes the main cost (about 33 ms at 3x), since ROV blends and depth-tests in the pixel shaders for every one of the extra pixels. The launcher's **Graphics path** setting picks it automatically above 720p (Auto). This replaces an earlier note here that found no difference between the two paths; the PIX capture and the 2x test above show otherwise.

For a smooth 60, 1280×720 with FXAA is still the safest choice.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md) for what's planned, including ideas from the [Skullburglar](https://github.com/nlwstein/skullburglar) and [Table Tennis PC](https://github.com/davidptrssvea/Table-Tennis-Rockstar-PC) ports.

## Contributing

Turn on the leak-scan hooks once per clone, so game files, generated code and personal paths can't be committed:

```
git config core.hooksPath .githooks
```

## Smoother than 60: driver frame generation

Until the scripted scenes are reliable above 60 FPS, the smooth option is to keep the launcher at **60** and let the graphics driver add a generated frame between each pair (about 120 on screen). It works outside the game, so nothing in the port changes; expect a little more input lag and occasional smearing on fast motion and HUD text. The FPS counter still shows 60: it counts the game's own frames.

- **NVIDIA (RTX 40 and 50 series): Smooth Motion.** Update the NVIDIA App and driver. In the NVIDIA App, open **Graphics > Program Settings**, click **Add** and pick `tbc.exe` (in your install folder, under `project\out\build\win-amd64-relwithdebinfo`), then under **Driver Settings** switch **Smooth Motion** on.
- **AMD (RX 6000 and newer): Fluid Motion Frames.** In AMD Software, under **Gaming > Graphics**, turn on **AMD Fluid Motion Frames**. Set there, it applies to every game; to keep it to this one, set it in a game profile for `tbc.exe` instead.
- **Any GPU: Lossless Scaling** (a paid app): start it, then switch it on over the game window.

## Known issues

- If something looks wrong, report it with a crash report (Game setup tab).
- **NVIDIA graphics driver resets:** fixed in 0.4.0 on RTX 50 cards and in 0.4.5 on every other NVIDIA card. Some players got a graphics driver reset (the game closed) at the same spot each time, such as the Paris car chase, or a minute or two into play on an RTX 4070 Ti. The game now ends hidden pixels with a different GPU instruction on NVIDIA cards; an RTX 5070 Ti player who crashed every time finished the game with it, and the RTX 4070 Ti player played on without a reset. If it still crashes for you, turn on **Graphics crash checks** (Game setup tab), play to that spot, and send the crash report (**Game setup > Save crash report**).
- Above 30 FPS, a scripted moment can now and then stall, rarely at 60 (see above). Play that part at 30 if one does; for smoother motion, see [Smoother than 60: driver frame generation](#smoother-than-60-driver-frame-generation).
- Keyboard and mouse is controller emulation underneath, with a fixed layout: see [Keyboard and mouse controls](docs/keyboard-and-mouse.md). With mouse look (on by default) the camera turns by as much as the mouse moves.

## Credits

- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) and the Xenia project, whose work this is built on.
- [Skullburglar](https://github.com/nlwstein/skullburglar) (BSD 3-Clause): the **native Vulkan renderer**, the game's renderer (`native-plugin/` builds it from Skullburglar's pre-1.0 sources); crash reports and the leak scanner are adapted from its code, and its notes on SDK performance pointed at the FPS counter cost. Its licence is in `licenses/skullburglar-LICENSE.txt` and is installed with the game.
- [Table Tennis PC](https://github.com/davidptrssvea/Table-Tennis-Rockstar-PC) (MIT): the frame pacing approach (guest vsync off, host frame limiter, tearing).
- [WetRecomp](https://github.com/nikolaygorb/WetRecomp) by nikolaygorb (MIT): the GPU-wait hook, display refresh matching, the stub-sweep debug tool and the XMA audio decoder fixes (SDK patch 0003).
- Function recovery, installer and tooling developed with help from Claude (Anthropic).

## Disclaimer

Not affiliated with or endorsed by Microsoft, Activision, High Moon Studios or the Ludlum estate. All trademarks belong to their respective owners.
