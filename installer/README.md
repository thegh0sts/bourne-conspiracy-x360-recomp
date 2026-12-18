# Launcher and installer

`BourneConspiracy.exe` is a single program for players:

- **Not installed yet:** shows the installer. The player picks their own Xbox 360 disc image, or a folder they already extracted it into, and it builds the game on their PC (reads the ISO or copies the folder, checks it's The Bourne Conspiracy, finds or installs the C++ build tools, uses the ReXGlue SDK packed into it (or downloads the stock SDK 0.10.1 if none is packed), builds `tbc.exe`, creates a desktop shortcut to the launcher).
- **Installed:** shows the settings screen and a Play button.

Nothing from the game ships with it. Running the installer again resumes where it stopped.

## Settings

| Setting | How it's applied |
|---|---|
| Fullscreen, output resolution | ReXGlue command-line settings (`--fullscreen`, `--resolution`, or `--video_mode_width`/`--video_mode_height` and the window size) |
| VSync | Display vsync, picked through the Vulkan presenter's present modes. Ticked passes `--vulkan_allow_present_mode_immediate=false --vulkan_allow_present_mode_mailbox=false`, so presents wait for the display (FIFO); unticked allows both, so frames may tear but a present can't stall the graphics queue the emulation uses. (Until 0.3.6 this passed Xenos's `--d3d12_allow_variable_refresh_rate_and_tearing`, which the native renderer ignores.) |
| Frame pacing | The launcher always passes `--vsync=false`, which turns off the plugin's imitation of the Xbox 360 vblank wait (it slept on every GPU wait), and `tbc.exe`'s own frame limiter holds the frame rate. (Until 0.3.6, Original Xbox 360 frame pacing passed `--vsync=true` instead.) |
| Render resolution | 720p, 1080p, 1440p or 2160p (ultrawide: their own shape): the size the game draws at, `BOTS_GFX_RENDER_SCALE` 1, 1.5, 2 or 3 for the native renderer. Output resolution only sets the final picture size. |
| Anti-aliasing | SMAA 1x (the default; native-plugin patch 0037, `BOTS_GFX_SMAA=1`) or FXAA (`BOTS_GFX_FXAA=1`), in the native renderer's present pass |
| Upscaling filter | `--present_effect fsr` or `cas`: AMD FidelityFX filters on the finished picture. FSR upscales the 720p image to the screen with sharpening; CAS only sharpens. They cost almost nothing, but the game draws its menus and HUD into the same picture, so text gets softer; Bilinear (original) is the default. Needs the SDK built with FidelityFX (`tools/build_sdk.bat`); the stock SDK ignores the setting. |
| Frame rate | `--frame_rate` (30, 40, 50 or 60), handled by `src/fps_unlock.cpp`: it changes the game's Direct3D present interval (two vblanks, 30 FPS, originally) and sets the frame limiter in `src/frame_pacing.cpp`. Until 0.4.0 the launcher also offered 120, 144 and unlimited (raising `[Engine.GameEngine] MaxSmoothedFrameRate`, the engine's own limiter); above 60, fights went wrong, so they're gone and a saved one becomes 60. |
| FPS counter | Off; FPS: `--show_fps=true`, the game's frame rate in the top-left corner; Detailed: also `--show_fps_detail=true`, adding frame time, GPU time and load, CPU load, RAM and VRAM (native renderer only). The native renderer draws it into the picture in its present pass (`native-plugin/patches/0006-fps-counter.patch`), so it shows in fullscreen too. (With Xenos, offered until 0.3.6, it was a small separate window over the game, `src/fps_overlay.cpp`.) Neither is an ImGui overlay, because those make the SDK repaint every display refresh. F3 opens the SDK's full debug overlay. |
| Motion blur, depth of field, bloom, lens flares, heat haze / distortion | Game config `[SystemSettings]` (`MotionBlur`, `DepthOfField`, `Bloom`, `LensFlares`, `Distortion`) |
| Field of view | Scales every camera mode's `Fov=` value in the camera config |
| Keyboard and mouse | `--mnk_mode=true --mnk_mouse=true --mnk_sensitivity <n>` plus every `--keybind_*`: the SDK's keyboard-and-mouse driver acts as a virtual Xbox controller, with the mouse on the right stick, and merges with a real controller on player 1. The layout (W A S D move, mouse camera, left mouse fire, right mouse aim, Space action/block, F takedown, E/R light attack/reload, Q heavy attack/Instinct, Shift sprint, G weapon, Ctrl crouch, middle mouse recentre camera, Esc/Enter pause, Tab back, 1-4 d-pad) is in `KBM_BINDS` in `tbc_launcher.py`. **Edit keys...** rebinds them (two keys per action, keys or left/right/middle mouse; a key used elsewhere moves to the new action; F3, F4, F7 and \` are kept for the runtime's overlays). Changed binds are saved in `settings.json` as `kbm_binds`; an action left with no key is parked on F24. The game's stick dead zone applies to the mouse too. |
| Stick dead zone | Game config `[HM_Engine.HmPlayerInput] DeadZone` (original 0.25) |
| Mouse sensitivity | `--mnk_sensitivity` (10-1000%, 100 is 1.0): how far the right stick moves per mouse movement. |
| Camera turn speed | Scales every camera mode's turn rates (`LookRightScale`, `LookUpScale`, `RawJoyLookRightModifier` in the `[<Mode>LookScales BnLookScales]` sections of `Xe-BourneGame.ini`) and `[BourneNative.BnPlayerInput] MaxYawRate` (original 100). With Keyboard and mouse on, `BelowStepMultiplier` is also set to 1, removing the aiming slow zone. |


**Open logs** opens the folder with `game.log`. **Save crash report** zips `game.log`, the newest `logs\crash-<pid>.txt` and `.dmp` that `tbc.exe` writes on a crash, and the launcher settings onto the desktop, for attaching to an issue. No game files go in it.

On Play, the launcher rebuilds `Coalesced.ini` from the original (kept as `Coalesced.ini.bak`) with the chosen settings, updates `Xbox360TOC.txt` to match, and starts the game. With every setting at default the original files are put back. Settings are saved in `%LOCALAPPDATA%\BourneConspiracyPC\settings.json`; the install location in `launcher.json` next to it.

## Building

Needs Python 3 on PATH. From this folder:

```
build_installer.bat
```

It gathers the project files into `payload/`, copies in `..\tools\tbc_config.py`, installs PyInstaller and writes `dist\BourneConspiracy.exe`. Rebuild whenever the function lists change.

If an SDK built by `..\tools\build_sdk.bat` exists (default `C:\rexglue-src\rexglue-sdk\out\install\win-amd64`, or pass a folder: `build_installer.bat <SDK folder>`), it's zipped into the exe (about 40-50 MB) and the installer unpacks it instead of downloading the stock SDK. That gives players FSR/CAS and the performance patches. Change `SDK_BUNDLE` in the script when the SDK build changes, so existing installs replace their SDK. The launcher and installer are one exe, so it unpacks the bundle on every start; launching takes a moment longer.

### On GitHub

`.github/workflows/launcher.yml` builds the same exe on GitHub's Windows machines. Pushing a version tag (`git tag v0.2.9`, `git push origin v0.2.9`) builds it and makes a **draft** release for the tag, with the exe attached and `docs/release-<version>.md` as the notes; publish the draft on GitHub when it looks right. The tag must match `VERSION` in `tbc_launcher.py`, or the build stops. **Actions > Launcher > Run workflow** builds it from any branch without a release (the exe is a download on the run's page).

GitHub doesn't build the SDK: the bundle named by `SDK_BUNDLE` is downloaded from the **`sdk`** release (a pre-release, so the launcher's update check never offers it). Upload each new bundle there once, from a PC that has built it with `..\tools\build_native.bat`:

```
cd installer
build_installer.bat
gh release upload sdk payload\sdk\<SDK_BUNDLE name>.zip
```

The first time, make the release: `gh release create sdk payload\sdk\<name>.zip --prerelease --title "SDK bundles" --notes "ReXGlue SDK builds the launcher packs (for GitHub's build). Not a game release."`

To run without packaging: `python tbc_launcher.py` (after running `build_installer.bat` once, so `payload/` and `tbc_config.py` exist).

## Files

- `tbc_launcher.py` - entry point: settings screen, applies settings, starts the game.
- `tbc_installer.py` - install logic and install screen.
- `tbc_config.py` - copied from `../tools` at build time: reads and writes the game's packed config.
- `icon.ico` - app, window and shortcut icon.

Project repo: https://github.com/thegh0sts/bourne-conspiracy-x360-recomp
