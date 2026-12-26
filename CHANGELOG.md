# Changelog

## 0.4.5 (2026-12-27)

**Install fix for Visual Studio 2022, and the NVIDIA reset fix on every NVIDIA card.** Needs the new SDK bundle (tbc33: native renderer patch `0044-kill-mode-switches` changed, and built with `_USE_STD_VECTOR_ALGORITHMS=0`) and a reinstall.

### Install
- **Fixed: the install failed for some players with Visual Studio 2022** ("undefined symbol: `__std_find_first_of_trivial_pos_2`" when linking `tbc.exe`, from spdlog in the SDK). The 0.4.3 and 0.4.4 SDK bundle (tbc32) was built with Visual Studio 2026's MSVC 14.51, whose STL calls vectorized helpers an older MSVC (here 14.42) doesn't have; the SDK's static libraries are linked with the player's own MSVC. `tools\build_sdk.bat` now builds the SDK with `_USE_STD_VECTOR_ALGORITHMS=0`, so its libraries call none of them.

### Graphics
- **NVIDIA graphics driver resets on RTX 40 cards (and older):** the fix RTX 50 cards have had since 0.4.0 is now on for every NVIDIA GPU. Pixel kills end with OpTerminateInvocation instead of OpKill (`BOTS_GFX_TERMINATE` now defaults to on for vendor 0x10DE; demote stays as it was: off on RTX 50 only). An RTX 4070 Ti player (driver 621.47, demote on) got resets with the driver's "instruction pointer (invalid)" fault about 1.5 minutes in, the signature of NVIDIA bug 7238212; with `BOTS_GFX_TERMINATE=1` they played on without one (27 Dec). `BOTS_GFX_TERMINATE=0` turns it off.

### Cheats
- **Auto-complete QTEs also presses the triggers and the right stick:** a QTE asking for RT got no press (its `ButtonIndex` 5 was skipped as "not a face button"). kInputKey 5 RT, 6 LT and 7 RS now press the right trigger, the left trigger or the right stick's click (`kPressRT` / `kPressLT`: unused XInput button bits turned into a full trigger in `AutoPress`).

## 0.4.4 (2026-12-26)

**Cheats.** Game code only (SDK bundle unchanged, tbc32); needs a reinstall.

### Cheats
- **New Cheats tab** (launcher): **Infinite health** (the engine's god mode, and Bourne's health held at its highest; scripted deaths still happen), **Infinite ammo** (the clip and spare ammo of the weapon in hand never go down) and **Bottomless clips** (no reloads, spare ammo still goes down), **Infinite adrenaline** (`BnPlayerPawn.CurrentOverdrive` held at `MaximumOverdrive`, so a takedown is always ready), **Unlimited Bourne Instinct** (the controller's `bBourneInstinctEnabled` kept on), and **Auto-complete QTEs**: quick-time events, takedown prompts, multi-takedowns and shooting takedowns press their own button. A random button is read from the material its prompt draws with, `ButtonPresses1_M`'s `ButtonIndex` (kInputKey: 1 A, 2 B, 3 X, 4 Y): the QTE screen's copy (`QuickActionUI` > `QuickActionButton`), or the HUD's (`BourneHUD.ButtonPresses1_M`) for takedowns, watched while a takedown plays so prompts without a new branch count too; a fixed one from the takedown branch's `QuickActionButton`. `src/cheats.cpp` finds everything by name through Unreal's reflection, so no offsets are hard-coded. While any cheat is on, achievements can't be earned (the runtime's list is emptied for the session; earned ones stay). `--cheat_probe` logs the player's controller, pawn and weapon properties and their changes, and the QTE diagnostics, for development.
- One-hit kills was tried and dropped: holding every other pawn's health at 1 broke mission 1's boss fight, and Infinite adrenaline already gives a takedown whenever you want one.

## 0.4.3 (2026-12-24)

**Auto input: a controller and the keyboard and mouse together; the launcher's new look; a new FPS overlay and achievement pop-up.** Needs the new SDK bundle (tbc32: SDK patch `0027-last-input-kind`, native renderer patch `0045-overlay-panels`) and a reinstall.

### Input
- **Input device: Auto | Xbox | PS | KBM** (launcher, Controls; Auto is the default, and the old Controller choice becomes Auto, which plays a controller the same way). Xbox and PS are controllers only, with that controller's buttons in the prompts (`--pad_prompts xbox / playstation`); KBM is keyboard and mouse alone, as before. In Auto both work at once (`--input_backend sdl --mnk_mode=true --input_auto=true`), and the prompts, the key pictures in the HUD, the QTEs on W / A / S / D and the scroll-wheel move speed follow the device used last (`src/input_mode.cpp`; SDK patch 0027 reports whether keyboard and mouse or a controller gave input last, mouse look's movement and the wheel report themselves). The HUD textures get the game's own buttons back when a controller is picked up (`RestoreHud` in `src/key_glyphs.cpp`), and the PlayStation buttons come off while the keyboard is in use.
- **Auto uses the game's own config** (no keyboard-and-mouse copy: `src/kbm_config.cpp` doesn't mount it), so a controller plays as with Controller. Mouse look is always direct there, the camera rates are the game's and aim assist stays on (the launcher hides those keyboard-only rows). Camera smoothing follows the device: the config has the controller's (Stick camera smoothing), and while keyboard and mouse is in use `src/mouse_look.cpp` sets the active camera smoother's SmoothTime to Mouse camera smoothing (`--auto_mouse_smoothing`, the ratio of the two; the field is found once by its config value, `--auto_camera_smooth_time`, logged `mouse_look: Auto smoothing: SmoothTime at +X`).
- **Fight attacks in Auto:** with "Fight attacks on the triggers" ticked, the controller attacks on RT / LT and the mouse buttons are the same triggers. Unticked, the controller attacks on X / Y as on the Xbox 360, and while keyboard and mouse is in use and Bourne is in a fight, the mouse buttons are handed to the game as X (light) and Y (heavy) and the keys on X / Y don't attack, as with keyboard and mouse alone. "In a fight" is the player controller's PlayerFighting script state, read from its state frame (found once, logged as `input_mode: fight state ...`); not during QTEs or takedown prompts. `--input_auto_log=true` logs each change of device and of fighting.

- **Fixed: with KBM picked, a controller still played.** Keyboard and mouse alone is meant to turn the controllers off, but the launcher's `input_backend = "none"` isn't a value the SDK's setting allows (only `sdl` and `xinput`), so it was dropped and the SDL controller driver started anyway. The game now turns the controller driver off itself whenever it runs as keyboard and mouse alone (`--mnk_mode` without `--input_auto`), and game.log says which input mode it started in (`Input: ...`).
### FPS overlay and achievement pop-ups
- **Drawn with a real font** (Inter, SIL Open Font License; from the 007 port's 0.5.0, native renderer patch `0045-overlay-panels`, `native-plugin/overlay_panels.h`). The renderer draws them as pictures at the output's size and the present pass lays them over the frame, in place of the shader's pixel fonts. The font has the letters of all six of the game's languages, Russian included.
- **The FPS counter:** the number alone, green, yellow or red. **Detailed** is a box (its opacity: **Box opacity**, 50-100%, `--overlay_opacity`) with the frame time, a line of the last 128 frames, GPU, CPU (the PC's and the game's), RAM of the PC's, VRAM of what the game could have, the render and display sizes, the scaling (FSR 1, CAS, Bilinear, None) and the anti-aliasing (SMAA, FXAA, Off), and the time.
- **The achievement pop-up** shows the achievement's icon, its name and its gamerscore. Where it shows: **Pop-up position** (Game setup; top left, top, top right, bottom left, bottom, bottom right; `--popup_position`, bottom right by default). If an icon can't be found, game.log says which achievement and file.
- The game's short messages (the scroll wheel's move speed) use the pop-up's look, low in the middle.

### Launcher
- **New look** (the 007 port's 0.5.0 design, in Bourne's colours: navy, amber, and the key art's blue for the keyboard). The pages across the top (Settings, Saves, Achievements, Credits), Settings' tabs under them with **Find a setting**, one list of rows with the control at the right, and a column of cards beside it: an update, **This PC** (graphics card, display, game build), **Last save**, and what the row under the mouse does. **Show changed** lists the settings changed from their defaults (a dot marks each), **Reset** puts a tab back. At the bottom: the version (click to check for updates), the status with the picture size, frame rate and last save, and **Play**. Every choice and on/off is a selector (arrows, and a mark per choice). The window can be resized (1280 by 836 at the least, or the screen), and follows Windows' display scaling, so text is sharp at 125% and 150%. The install screen has the same layout: the disc, its language, the folder, and cards with their checks.
- **Copy report** (Game setup > Help > Report a problem, beside Save crash report; from the 007 port): puts a report on the clipboard to paste into a GitHub issue or a message: the launcher and game versions, Windows, the CPU, RAM and graphics card, the screen, the settings changed from their defaults (and those taken from tbc.toml), the newest crash and the end of the last log, each message once. Folders, the PC's and the player's names and network addresses are taken out.
- The Play page and the sidebar are gone: the last save and the update are cards, **Close launcher when the game starts** is on Game setup, the quick settings are on their tabs.
- **Key binds tab** (Settings): every action's control on the Xbox and PlayStation controllers and the keyboard and mouse side by side, on foot, in fights, in QTEs and in menus. The fight attacks follow Fight attacks on the triggers, and the columns of the devices the chosen input device uses are highlighted. The Key binds button under Keyboard and mouse opens it. Display only: the layout is fixed.

## 0.4.2 (2026-12-19)

**Fixed: restarting a checkpoint could crash the game (0.4.1).** Needs a reinstall (**Reinstall now** in the launcher): the game's code changed (`src/scripted_moves.cpp`); the SDK bundle is unchanged (tbc30).

### Scripted moves above 30 FPS
- **Fixed: a crash when restarting a checkpoint** (found 19 Dec: English at 60, embassy start, pause > restart checkpoint; "Call to invalid or unregistered function" about 0.6 s into the loading screen, at address 0 and then at a garbage address; none with `--scripted_move_steps=false`). The boat-fight fix keeps lists of the characters it steps (and of enemies that squared up to fight), and an entry left only through that character's own physics, so a character killed or destroyed during its scripted move stayed listed. 0.4.1's fight change moves a listed character through the engine when a fight event comes, and a fight event during the restart reached one whose memory had been freed. Now a character is only moved from an event if its physics ran in the last 250 ms, and all the lists are cleared when the world changes (a checkpoint restart or a new level; logged as `scripted_moves: new world ...`). Tested: repeated restarts at the same spot, no crash; the boat fight's second wave still crosses.

### Linux (fixed build uploaded 20 Dec)
- **Fixed: the Linux installer stopped at `setup_project`** with `TypeError: write_text() got an unexpected keyword argument 'newline'` (GitHub report, 20 Dec). The manifest was written with `Path.write_text(..., newline="\n")` (since 0.3.10, for issue 24), which needs Python 3.10; the Linux launcher is built in the Steam Runtime sniper image with Python 3.9. Now `open(..., newline="\n")` (also in `tools/tbc_config.py`'s dump). The v0.4.2 release's `BourneConspiracy-linux-x86_64` was rebuilt from the `linux-0.4.2` branch (v0.4.2 plus this fix) and replaced; the version is unchanged.

## 0.4.1 (2026-12-19)

**Bourne no longer slides back from his opponent in fights above 30 FPS, new frame rates 40 and 50, and the boat fight's enemies move smoothly above 30 FPS.** Needs a reinstall (**Reinstall now** in the launcher): the game's code changed (`src/scripted_moves.cpp`); the SDK bundle is unchanged (tbc30).

### Launcher
- **Frame rate: 40 and 50 added** (30, 40, 50, 60, and the experimental 120, 144 and Unlimited). The descriptions now say more clearly that above 60 is experimental: besides scripted scenes stalling, a fight may misbehave there. Briefly removed during 0.4.1's work; kept at a player's request.

### Scripted moves above 30 FPS
- **The boat-fight fix (0.3.14) reworked:** enemies in scripted Play Animation moves (the boat fight's jumps in mission 2) run their physics in exact 1/30 s steps with the rest carried over. Before, each frame's time was saved up until it reached 33 ms, so at 62 FPS a step came only every third frame.
- **Drawn smoothly between steps** (setting `fight_move_smoothing`, on): one step (33 ms) behind, moved through the engine (UWorld::FarMoveActor as an attached move, AActor::SetRotation) so the mesh, collision and weapon follow and the enemy stays on what it stands on. A small move by something else between steps (a moving boat) is carried over instead of costing the step's progress. Not through AActor::SetLocation: that takes the character off its base, and at ~300 FPS the boat fight's first wave then never came across (Russian test, 15 Dec).
- **Fixed: Bourne sliding back from his opponent at the start of a fight above 30 FPS** (a little at 60, a lot at 144 and up; reported by a player at 60 to Unlimited). The boat-fight fix caught every scripted Play Animation move in the game, and enemies that arrive by one (the lone marine in the embassy) were still in its 1/30 s steps when the fight started, while Bourne moved every frame: the fight's line-up then pushed Bourne back to keep their distance. Now a fight event takes a fighter out of the steps (back where its last step ended, then normal physics), and a scripted move doesn't put it back while it fights (until 4 s after its last fight event). Tested 19 Dec: Russian at 144 (lone marine, embassy multi-takedown, both boat-fight waves cross), English at 60; no sliding. Found with the trace below; with `--scripted_move_steps=false` there was no slide either.
- **Fight steps** (setting `fight_move_steps`, both fighters in 1/30 s steps while they fight): in, but off; not needed for the slide.
- **`fight_lineup_rate`** (0 = off): how often a second the fight's line-up may run per fighter; tried at 30 while looking for the slide, no effect, kept for testing.
- **Setting `fight_move_trace`** (debug, 0 = off): logs the fighters' movement for that work: half-second summaries of what moved each fighter (its physics, and AActor::Move / UWorld::MoveActor / FarMoveActor by caller), single moves over 25 units, frame-by-frame lines after a fight starts or a big move, and the fighters' script events. Russian edition: MoveActor 82DE9350 -> 82D1FA68 and AActor::Move 82C903B0 -> 82C19B78 mapped by hand.
- Russian edition: UWorld::FarMoveActor 82DF75C8 -> 82D2DCE0, GWorld 8365F5E0 -> 83639170, AActor::SetLocation 82C7B680 -> 82C04E38 and SetRotation 82C908A8 -> 82C1A070, by hand (editions/ru/manual.map).

## 0.4.0 (2026-12-14)

**The RTX 50 series graphics crash is fixed, the launcher has a new layout, and Discord shows what you're playing.** Needs a reinstall (**Reinstall now** in the launcher): the SDK and renderer changed (bundle tbc30). Was to be 0.3.20; numbered 0.4.0 for the new launcher.

### Graphics crashes
- **RTX 50 crash fixed.** Pixel shaders that hide pixels now end them with `OpTerminateInvocation` instead of `OpKill` on RTX 50 cards (NVIDIA device IDs 0x2B00-0x2FFF), with demote still off there (0.3.18). An RTX 5070 Ti player who crashed in the Paris car chase every time finished the chase and the final mission with it (test build 0.3.19-test1). Other GPUs are unchanged.
- How it was found: with demote off (0.3.18's RTX 50 path), an RTX 4080 SUPER reset the same way about 5 seconds into the car chase's police chase, 5 runs out of 5 (Aftermath: page fault at address 0 at the pixel shader's final return; validation clean). Ending killed pixels with `OpTerminateInvocation` instead played straight through. Not the cause, ruled out on the way: gl_SampleMask, an unbound colour target, frame rate, overlays. Reported to NVIDIA as bug 7238212.
- **SDK patch `0025-terminate-invocation`**: turns on Vulkan 1.3's `shaderTerminateInvocation`; the translator emits `OpTerminateInvocation` (`Features::terminate_invocation`), or a demote for the alpha test and alpha to coverage too (`Features::all_kills_demote`), wherever it emitted `OpKill`. **Renderer patch `0044-kill-mode-switches`**: `BOTS_GFX_TERMINATE` (on by default on RTX 50) and `BOTS_GFX_DEMOTE_ALL=1`; the log says which (`gfx native: alpha test / alpha to coverage ...; kills end with ...`).
- **Renderer patch `0043-crash-report-draw-targets`**: the crash report shows each unfinished draw's colour formats, write masks and depth format.

### Launcher
- **New layout, as the 007 launcher's**: a sidebar with the title and Play, Settings, Saves, Achievements and Credits, the version and Check for updates at its foot; the page on a card beside it; a footer with the status (green **Ready to play**, amber **Reinstall needed** while the game isn't this launcher's build), "Close launcher when the game starts" (still a switch) and **Play**. Window 1000x790, fixed; the key-art header is gone.
- **Play** page: the last save (mission and when), an update when there is one, **Quick settings** (Display mode, Output resolution, Frame rate, Input device, Achievement pop-ups: the same settings as on the Settings tabs) and, at the bottom, the graphics card the game will use and its memory, and the game's build.
- **Settings**: tabs Game setup, Display, Graphics, Audio, Camera, Controls; each setting a row with its description always shown and its control on the right: a few short choices side by side, longer lists as a drop-down, on/off settings as **Disabled / Enabled**. Output and render resolution are shown by height (720p, 1080p...) and follow the screen ratio; Frame rate is 30 / 60 / 120 / 144 / Unlimited. A **search** box (with each tab's matches) and **Reset tab**. Settings are **saved as they change** (no Save settings, Quit or Defaults buttons). Launcher language moved to Game setup > Launcher.
- **Saves** has a **Mission** column and **Restore saves...**: pick a backup and it replaces your saves (your current saves are backed up first; refused while the game runs). **Credits** as the 007 launcher's.
- New settings: **Screen** (which screen the game opens on, with two or more), **16:10** screen ratio (1280x800 for the Steam Deck, 1920x1200, 2560x1600; experimental: the game draws a 1152x720 picture), **Shadow resolution** (Original, 2x, 4x), **Black bars in in-game cutscenes**.
- Keyboard and mouse: Aim assist off works as in 0.3.19 (the reticle doesn't stick to targets). The test build's extra changes (no lock-on pan, no aiming camera turn) froze the crosshair behind cover and after Bourne Instinct, and were taken out.
- 23 new launcher strings, in German, French, Spanish, Italian and Russian (AI-translated).

### Discord
- **Discord activity** (from the 007 port): while Discord is running, the player's profile shows the mission and its difficulty, in the game's language (the game's own rich presence strings; Russian from the Russian disc). Outside a mission it shows Menus. On by default; **Game setup > Discord activity** turns it off (`discord_presence`). Shown as the Discord application "The Bourne Conspiracy" (`discord_app_id`). Without Discord nothing changes; the game tries again every 15 seconds.
- `src/discord_presence.cpp`: Discord's local RPC (named pipe on Windows, Unix socket on Linux), the activity sent when it changes and every minute. `src/discord_strings.h` is made by `tools/make_discord_strings.py` from the game's XLAST and string tables.
- **SDK patch `0026-presence-contexts`**: the SDK keeps the contexts the game sets with XUserSetContext (`presence::Contexts`), as the 007 port's 0049 without its Xbox LIVE sessions.

### Building
- Repository and SDK work folder moved: the build scripts default to `I:\rgsdk\rexglue-src` (pass another folder as the first argument).
- Patch tag tbc28; SDK bundle tbc30.

## 0.3.19 (2026-12-12)

**Alt+Tab in Fullscreen no longer leaves a black or frozen picture.** Needs a reinstall (**Reinstall now** in the launcher): the SDK changed (bundle tbc27).

### Display
- With **Display mode: Fullscreen** (exclusive fullscreen), switching away with Alt+Tab and back left the picture black or frozen while the game and its sound ran on (reported by the RTX 5070 Ti player; reproduced on an RTX 4080 SUPER). Alt+Tab minimizes an exclusive-fullscreen window: the surface becomes zero-area, the presenter disconnects and waits for a resize to reconnect, but the window comes back at the same size, so no resize is reported and it never reconnected (log: "Presenter paint mode -> none" and nothing after). **SDK patch `0024-presenter-reconnect-after-alt-tab`** (`src/ui/window.cpp`, `include/rex/ui/window.h`): restoring the window or regaining focus now reconnects the presenter (`Window::RetryPresenterSurface`, the same call a resize makes; harmless when already connected). Logs "Window: focus/restored: reconnecting the presenter to the surface". Tested: two Alt+Tabs in Fullscreen at 3840x2160, the picture back within ~15 ms each time. Borderless and Windowed were not affected.

### Graphics crashes
- A player with an RTX 50 card reports that 0.3.18's change (no demote to helper on RTX 50, renderer patch 0042) fixed their crash.

### Building
- Patch tag tbc23; SDK bundle tbc27.

## 0.3.18 (2026-12-12)

**A likely fix for the RTX 50 series crash.** Needs a reinstall (**Reinstall now** in the launcher): the renderer changed (SDK bundle tbc26).

### Graphics crashes
- The first report with NVIDIA Aftermath (RTX 5070 Ti, Paris car chase, 0.3.17) found the fault: "SM Error accessing address 0" in pixel shader ps 45848E25D8EA8A57 (the 3,669-vertex draw), at the end of the shader, where the alpha test and alpha-to-coverage run. All four pixel shaders running at the fault use the guest's kill instruction, which the translator turns into `OpDemoteToHelperInvocation` (the pixel stops writing but keeps running, so derivatives stay valid). The SPIR-V on an RTX 4080 at the same render scale hashes the same as the player's, so the shader code is identical; only the card differs. `tools/aftermath_decode.py` (new) decodes a dump to JSON with NVIDIA's library and maps the faulting instruction onto the SPIR-V (`BOTS_DUMP_SPIRV`).
- **No demote on RTX 50** (renderer patch `0042-no-demote-on-rtx50`): on NVIDIA Blackwell (device IDs 0x2B00-0x2FFF) the translator records a kill in a variable and kills the pixel at the end of the shader instead (its path for GPUs without demote: the same picture, derivatives stay valid). Other GPUs keep demote. `BOTS_GFX_DEMOTE=0` uses the new path on any GPU, `=1` keeps demote everywhere; the log says which (`gfx native: pixel kills ...`). Tested on an RTX 4080 SUPER with `BOTS_GFX_DEMOTE=0`: the car chase looked as usual (cut-out edges included), no errors.
- README: the RTX 50 known issue says 0.3.18 should fix it, and how to report if it doesn't.

### Building
- SDK bundle tbc26 (patch 0042; Nsight Aftermath's DLL still in its bin).

## 0.3.17 (2026-12-12)

**NVIDIA's crash recorder for the RTX 50 series crash.** Needs a reinstall (**Reinstall now** in the launcher): the game's code and the SDK bundle changed (tbc25).

### Graphics crashes
- Status: three players with RTX 50 cards (5060 Ti, 5070, 5070 Ti) get a GPU reset at fixed spots (the Paris car chase, the yacht's submarine button). Every report shows the same fault, a shader reading GPU address 0 ("read of an invalid address"); the RTX 5070 player's reports (1080p, FOV 100, 60 FPS, FXAA) rule out field of view, render scale, anti-aliasing, upscaler and frame rate. An RTX 4080 SUPER on the same driver plays the same scenes without a reset, and Vulkan's validation layer (core, synchronization and GPU-assisted checks) finds nothing wrong there. 0.3.16's draw markers narrowed it to ~24 draws in flight, not one.
- **NVIDIA Nsight Aftermath** (`src/aftermath.cpp`): with **Graphics crash checks** on, the game turns on NVIDIA's GPU crash dumps before the Vulkan device is made. On a GPU crash the driver's dump is saved as `logs\crash-<pid>.nv-gpudmp` (in the launcher's crash report zip) and decoded into the crash file under "What NVIDIA Aftermath found": the faulting address and the resource there (size, format, already destroyed) or none, and the shaders that were running, by name. The crash watcher waits up to 8 s for the dump before closing. Windows only; nothing runs with the checks off.
- **Shader names for the dump** (renderer patch `0041-aftermath-shader-names`): the renderer hands each shader's SPIR-V and name to the game as it makes it: game shaders by microcode hash (as in the draw markers), its own as "transfer SRC a DST b", "present", "SMAA edges", "scene fill MODE m" and so on.
- NVIDIA's types are declared in our code (the SDK's headers aren't redistributable). `GFSDK_Aftermath_Lib.x64.dll` ships in the SDK bundle's bin and is copied beside tbc.exe by the game's build; it isn't in this repository. Notice in `licenses/NVIDIA-Nsight-Aftermath-NOTICE.txt`.
- README: the RTX 50 known issue now says what's known and how to send a report.

### Building
- `installer/build_installer.bat` puts `GFSDK_Aftermath_Lib.x64.dll` into the SDK's bin before packing (`TBC_AFTERMATH_DLL`, else an `NVIDIA_Nsight_Aftermath_SDK_*` folder beside the repository), and warns if it can't find it. SDK bundle tbc25.

## 0.3.16 (2026-12-11)

**Graphics crash checks now name the draw the graphics card stopped on.** Needs a reinstall (**Reinstall now** in the launcher): the SDK bundle changed (tbc24).

### Graphics crashes
- The first 0.3.15 reports from an RTX 5070 Ti (Paris car chase, driver 621.47) show a GPU page fault: a shader read address 0, "read of an invalid address", with several shaders faulting at once. NVIDIA's driver gave no draw checkpoints after it, even with **Graphics crash checks** on, so the reports couldn't say which draw it was.
- **Draw markers** (SDK patch `0023-gpu-crash-markers`, renderer patch `0040-gpu-crash-draw-markers`): with **Graphics crash checks** on, the GPU writes each draw's number into PC memory as the draw starts and again once it has finished (`VK_AMD_buffer_marker`, which NVIDIA drivers have too). That memory survives a driver reset, so the crash report now lists the last draw that started, the last one that finished, and up to 8 draws in between with their shaders. If every draw that started also finished, it says the fault was in other work (a copy, resolve or fill).
- The startup line now ends with `draw markers on`. Tested on an RTX 4080 SUPER: the markers switch on and frame times stay as before.
- When the driver gives no checkpoints, the line now reads "no checkpoints from the driver".

### Building
- Patch tag tbc22.

## 0.3.15 (2026-12-10)

**Graphics crash checks, for the GPU resets some RTX 50-series players get.** Needs a reinstall (**Reinstall now** in the launcher): the game's code and its SDK bundle changed (tbc23).

### Graphics crashes
- Two players with NVIDIA RTX 50-series cards (5070 Ti, 5060 Ti) get a graphics driver reset (TDR) at the same spot each time: about a minute into the Paris car chase, and at the yacht's submarine button. An RTX 4080 SUPER on the same driver (621.47) gets through the car chase at 60 FPS and uncapped (about 380 FPS), so it looks specific to that series. The crash reports so far couldn't say what the card was drawing.
- **Driver fault reports** (SDK patch `0022-gpu-crash-diagnostics`, renderer patch `0039-gpu-crash-diagnostics`): when the GPU stops responding, the renderer asks the driver what faulted (`VK_EXT_device_fault`: its description, the faulting address and kind, vendor codes) and logs it as `gfx native: GPU fault: ...`. On by default where the driver supports it; it costs nothing until a reset.
- **Graphics crash checks** (launcher, Game files tab; off by default): a checkpoint before every draw (`VK_NV_device_diagnostic_checkpoints`) plus the driver's own shader and resource tracking (`VK_NV_device_diagnostics_config`), so after a reset the report names the last draw the card started and finished, with its shaders. NVIDIA cards. Sets `BOTS_GFX_CRASH_DIAG`. Measured on an RTX 4080 SUPER: no noticeable slowdown.
- **Crash files** (`crash-<pid>.txt`) now have a "What the graphics driver reported" section with those lines.
- README Known issues: the RTX 50 resets, and how to send a report with the checks on.

### Building
- `tools/build_sdk.bat` finds a real Python 3 and passes it to CMake. Windows' `python3.exe` alias in WindowsApps (a Microsoft Store stub) was found first and stopped glslang's configure.
- Patch tag tbc21; this build also includes `0021-audio-thread-priority` (written 3 Dec; its two options are off by default).

## 0.3.14 (2026-12-09)

**The mission 2 boat fight no longer gets stuck above 30 FPS.** Needs a reinstall (**Reinstall now** in the launcher): the game's code changed.

### Game
- **Boat fight softlock fixed** (`src/scripted_moves.cpp`). In the support ship's second wave, one enemy runs along the support deck before its jump and brushes the deck's edge. Above 30 FPS (a player's report at 60; nearly every run uncapped) the game's collision step threw it about 200 units into the gap between the ships in one frame; it was put back on the deck after its script had moved on and stayed there, so the fight couldn't end. While an enemy is in a scripted move (Kismet *Play Animation*, until 4 s after the last one), its physics (`APawn::performPhysics`) now runs in steps of at least 33 ms, as at the original 30 FPS: shorter frames are saved up for that enemy. Everyone else, the player included, keeps the frame's own steps. Setting `scripted_move_steps` (on). Tested at Unlimited: 5 of 5 runs crossed on the retail disc (every earlier run stuck), and a full run on the Russian disc.
- **GPU reset crash files list what the renderer did last**: the last pipelines it built during play (up to 20, with how long before the reset) and its last running totals. A pipeline built shortly before the reset was in every such report so far; the renderer names only its first 100 builds, the totals show how many came after.
- Developer options for scripted scenes, all off by default (`src/script_trace.cpp`): `kismet_watch_rate` (samples a second for `kismet_watch`, now with rotation, speed, physics mode, velocity and acceleration), `native_map` (names native functions and their addresses through the object system).

### Editions
- **Russian edition**: the boat fight fix's function (`APawn::performPhysics`, retail 82CBD298) is 82C46AB0 there, mapped by hand (`editions/ru/manual.map`).

### Launcher and documentation
- **Frame rate note** and **README** Known issues: the boat fight's stall is fixed; a scripted scene above 30 can still stall now and then, rarely at 60 (Solomon's warehouse takedown is the known one).

## 0.3.13 (2026-12-07)

**The launcher has a new layout and new settings, and the installer handles switching discs.** Needs a reinstall (**Reinstall now** in the launcher): the game's code changed (the new audio settings).

### Launcher and installer
- **New layout, as Quantum of Solace's launcher**: the Revived key art across the top, with **Play**, the launcher's version and your last save (mission and date) at its right; the tabs in one row above the page; each page in two columns of grouped settings, with the description of the setting you point at in a line at the bottom; one row at the bottom for Save settings, Quit, the status line, "Close launcher when the game starts" and Defaults. On the Russian disc the title is drawn in Russian over the art.
- **An update shows as a small notice above Play**; clicking it opens the Game files tab, where **Download and update** and **What's new** are now, under Check for updates.
- **Option selectors** (the current choice between ‹ and › arrows) in place of the rows of buttons, in the launcher and the installer. On/off settings such as VSync, Motion blur and Detailed logs are slide switches.
- **New settings, from Quantum of Solace's launcher:**
  - **Display mode**: Fullscreen (switches your screen to the output resolution), Borderless (covers the screen at the desktop's resolution, quick to Alt+Tab) or Windowed. Replaces the Fullscreen switch; on becomes Borderless, which is what it did.
  - **Graphics card**: Auto (a dedicated card before a built-in one) or a card by name, for laptops that start the game on the wrong one.
  - **Speaker setup** (Auto, Stereo, Headphones), **Dialogue boost** (speech clearer over gunfire and music) and **Mute in the background** (silent while you're in another window), on the Audio tab.
  - **Invert mouse up/down**, with keyboard and mouse.
- **Languages:** the installer is in Windows' language. Once the disc is read, step 1 shows its languages (Windows' language picked to start with); the game and the launcher are in the one you pick, and a reinstall changes it. The launcher's language buttons and the Audio tab's Game language setting are gone. The installer knows the retail disc's languages (English, French, German, Spanish, Italian) and the Russian disc's (Russian; its English files aren't used), and for any other disc reads them from its files.
- **Installing another disc over an install works**: the Russian disc over the retail one (or back) stopped the build with "tbc_pch.h has been modified since the precompiled header was built". The installer now notes which disc the build is for and sets the build up again from scratch when it changes.
- **A copied or moved install builds again**: an install folder copied from another (its build set up for the other folder) stopped with "The current CMakeCache.txt directory ... is different"; its build is now set up again.
- **The Frame rate note is corrected**: above 30, a scripted scene can now and then stall: rarely at 60 (a player's boat fight), more often above it. Play that part at 30 if one does.

### Game
- **Speaker setup, dialogue boost and mute in the background** (`src/audio_options.cpp`, from the Quantum of Solace port), in the SDK's output stage after the game's own mix. Stereo and Headphones can't yet force stereo on a sound device set up for 5.1 or 7.1 (that needs an SDK patch Bourne's SDK doesn't have): there the game stays 5.1 and logs it.

### Documentation
- **README**: Known issues say scripted moments can stall above 30 FPS, rarely at 60 (the boat fight's enemy who doesn't jump over, reported at 60); the supported discs table says how each disc's languages are picked.

## 0.3.12 (2026-12-05)

**The Russian edition is supported** (*Конспирация Борна*, media ID 4DE6B22E), and the launcher and installer have a new look and a Russian translation. For the retail disc this is a launcher-only release: no reinstall needed (the game code is unchanged for it).

### Russian edition
- **The Russian disc installs and plays.** It isn't the retail disc with Russian files added: it's its own build of the game (`BourneRUSGame`, 9 May 2008, a month after the retail disc's, linked again), so every address the port's fixes use moved. The port now has editions (`editions/README.md`, ported from Quantum of Solace's Italian disc): the build picks the edition from `default.xex`'s SHA-256 and compiles copies of the sources and function lists with that edition's addresses (`editions/ru/sp.map`, made by `tools/edition_map.py`: all 2,391 found). Hand decisions are in `editions/ru/manual.map`: this build no longer resolves the scene depth a second time after the shadow mask, so `--msaa_off_skip_mask_depth_resolve` has nothing to do there. Function starts only this build needs (`editions/ru/sp_functions.toml`) came from its own code generation and `tools/scan_uncovered.py`.
- **It plays in Russian** (`user_language` 12: the game's `Coalesced.RUS` and `_RUS` movies), as Quantum of Solace's Italian disc plays in Italian: no Game language setting, and the installer doesn't ask. The launcher starts in Russian; its header offers **Русский | English**, English for the launcher's own text only.
- **Quit Game** on the main menu reads **Выход из игры**, and the achievements show their Russian names (the Russian disc's `default.xex` has them).
- Saves work with both discs.

### Launcher and installer
- **The launcher in Russian**: every string, translated by AI like the other languages (not yet checked by native speakers). Its title and the window's title follow the launcher's language.
- **New look**: a colour theme from the Revived key art, and a new app icon from it.
- **The install screen follows Quantum of Solace's**: three numbered steps (game disc, install location, install), one open at a time.
- **Windows' language picks the languages**: the install screen is in Windows' language, and so is the game when the disc has it; otherwise the installer asks for the game's language (changeable later in the launcher).
- **Only supported discs install**: the installer reads the disc's media ID as soon as it's chosen and turns down discs the port isn't built for, asking for their media ID.
- The Audio tab's Audio buffer setting and its note, and the launcher's "Last save" line, were in English in every language: translated.
- **Save settings** and **Defaults** are wide enough for their text in every language.
- A first install runs the code generation through the build (configure, then the `tbc_codegen` target), so the edition's function lists are used.

### Development
- **The native renderer is copied beside `tbc.exe` with every SDK.** Builds with the current SDK (patch 0020) left it out, and a build run from the build folder stopped with "Failed to load GPU plugin 'native'"; the installer copied it afterwards, so installs weren't affected.
- The game's log names the edition it was built for: "... game edition int" (or `ru`).

### Documentation
- **README: Supported discs**, with each disc's media ID and languages.

## 0.3.11 (2026-12-03)

A launcher-only release: no reinstall needed (the game code is unchanged).

### Launcher and installer
- **Fresh installs no longer generate the game code twice** (GitHub issue 24: 5.5 of the 26 minutes of an install on a 4-thread CPU). The installer rewrote `tbc_manifest.toml` with Python's `write_text`, which writes CRLF on Windows; after code generation rexglue stamps `sdk_version` into the manifest and writes it back with LF, so the manifest's bytes changed between the installer's code generation and the build's, and the build's run saw a different input fingerprint and generated everything again. The manifest is now written with LF, so the build's run finds the code up to date. Updates that copy the project files again benefit too.

### Documentation
- **README: CPU requirement.** 6 or more threads recommended; 4 threads works (30 FPS on an Intel Core i5-2550K) with a longer first install and possible short sound dropouts after level loads (launcher Audio tab: Audio buffer Large); 2 threads aren't supported.

## 0.3.10 (2026-12-02)

More fixes from the same player's report (GitHub issue 24): the launcher's settings and `tbc.toml` agree, warnings for the setups that caused trouble, faster updates, and the CPU in the logs. Needs a reinstall (**Reinstall now** in the launcher): the game code changed.

### Launcher and installer
- **A setting set back to its default in the debug menu stays that way.** The debug menu's Save leaves out every setting at its default, and the launcher wrote back any of its settings missing from `tbc.toml` at the next Play, undoing the change. A setting that was in the file at the last Play and is now missing stays out (the game uses its default) until it's changed in the launcher. Settings one launcher option sets together (the FPS counter's `show_fps` and `show_fps_detail`, VSync's two present modes, resolution and window size, the keyboard-and-mouse set) are written together. The status line counts the settings left at the game's defaults instead of naming them.
- **Clicking a launcher setting makes the game use it again**, even when it's clicked back to the value it had: a setting touched since the last Play is written at the next Play. (Before, only a value different from the last Play's was, so after a debug-menu change the launcher could show 30 FPS while the game ran `tbc.toml`'s 60.)
- **The launcher shows where `tbc.toml` overrides it**: a red note under the setting with the value the game will use, e.g. "Set in tbc.toml, which the game uses: frame_rate = 60". **Use the launcher's settings** (Game files) puts all of the launcher's settings back into `tbc.toml` at the next Play.
- **Warning when the intro logo videos are missing.** Without `THXLogo51Mix.bik` and `SierraHighMoonLogos.bik` in `BourneGame\Movies`, Continue straight after starting the game hangs on the loading screen (deleted to skip the logos, in the report). A banner, and a question at Play, say so.
- **Warning when `tbc.exe` isn't the build this install made** (in the report, a 0.3.5 `tbc.exe` copied from an old install ran with the 0.3.9 launcher). From this version `tbc.exe` carries its release (`TBC_EXE_VERSION=` in `src/version_log.cpp`), and the launcher compares it with the install's.
- **Faster updates.** The installer ran the code generation itself and the build then ran it again, and every update configured the build from scratch (`cmake --fresh`), so all of the recompiled code was compiled again: 27 minutes on a 4-thread CPU, 12 of them the two code generations. Now the installer runs it only for a first install (the build runs it when its inputs changed), and configures from scratch only when the compiler changed. If an update changes the list of generated files, the build is configured and run once more.
- **The installer asks before installing inside another install or build folder** (in the report, an install into an old install's `project\out\build\...` put the new `tbc.exe` deep inside it, next to the old one), **or into a path long enough to break the build.**
- **`install.log` records the PC**: CPU, cores, threads and RAM.

### Game
- **The log's first lines name the CPU, its cores and threads, and the RAM**, so a report from a slow PC answers that without asking.

## 0.3.9 (2026-12-01)

Fixes from a player's report (GitHub issue 24). Needs a reinstall: the bundled SDK (`tbc22`) changed.

### Launcher and installer
- **Where the campaign carries on, at the bottom of the launcher:** "Last save: Shipyard Infiltration · Mission 2 of 11 · 1 Dec 2026 17:05", read from the checkpoint save (its map) when the launcher opens, comes back to the front, or the Saves tab is shown. Mission names in the launcher's language, from the game's own achievement names. The "Translated by AI" note moved from under the header to the right of that line, as in the 007 port.
- **New Audio tab: Game language (moved from Game files) and Audio buffer: Normal (default), Large, Largest.** How much sound the game prepares ahead (`audio_maxqframes` 8, 16 or 32; about 40, 85 or 170 ms). Raise it if the sound crackles or cuts out, which happens when the CPU can't keep up for a moment (more likely on PCs with few cores); each step adds a little delay to the sound. Translated. Game language is the first setting on the tab, as it picks the voices too.
- **Settings saved from the debug menu no longer break `tbc.toml`.** The debug menu's **Save to config** wrote text settings without escaping them, so Windows paths (`log_file`, `game_data_root`, which the launcher passes at every start) came out as `"D:\The_Bourne..."`: invalid in TOML, so at the next start the game failed to read the whole file and ignored every setting in it. That looked like several bugs: keyboard and mouse ticked in the launcher doing nothing, the debug menu's changes not sticking (`audio_maxqframes` back at 8), and the game starting full screen with windowed mode chosen. Deleting `tbc.toml` worked around it. SDK patch 0019 escapes text settings when saving and no longer saves values given on the command line or in the environment (they apply to one run). The launcher repairs a `tbc.toml` already broken this way before each start, so nothing needs deleting.
- **No more log flood on PCs with fewer than 6 logical processors.** The runtime logged "Too few processor cores - scheduling will be wonky" each time the game moved a thread to another of its emulated cores: about 10 MB of `game.log` in 15 seconds. It's now logged once (Skullburglar's SDK patch 0031). Bundled SDK `tbc22`.
- **No more FidelityFX DLL in the game folder** (5 MB). The runtime loaded `amd_fidelityfx_dx12drel.dll` at start-up, though only the experimental `present_effect = "fsr2"` / `"fsr3"` (not in the launcher) ever calls it, and its D3D12 build is no use with the Vulkan renderer; the launcher's FSR and CAS are the runtime's own shaders. It's now loaded only if needed (SDK patch 0020: fsr2/fsr3 fall back to FSR when it's missing), so the build leaves it out, and removes it and the old Xenos plugin DLL left in the game folder by earlier versions.

## 0.3.8 (2026-11-30)

Fixes from a player's report: `tbc.toml` and the debug menu's settings now stick, installing from an extracted game folder as well as from the ISO, a fresh log for each session, and a smaller renderer bundle without the Xenos plugin. Needs a reinstall (**Reinstall now** in the launcher): the bundled SDK (`tbc21`) changed.

### Launcher and installer
- **Smaller renderer bundle; Xenos gone from the SDK too** (a player's report). The SDK is now built without its Xenos GPU plugin (SDK patch 0018, `REXGLUE_BUILD_XENOS`), which the game hasn't loaded since 0.3.7, and its settings (`texture_cache_memory_limit_*`, `primitive_processor_cache_min_indices`, `render_target_path_d3d12`...) did nothing with the native renderer. Only the RelWithDebInfo build the game uses is built and packed (the Release copies were unused), and the Vulkan registry (reference data) is left out. Bundled SDK `tbc21`.
- **Smaller logs** (a player's report of 50-150 MB logs). The runtime appended every session to the same `game.log`, so it only ever grew (one tester's had 49 sessions in it). Each start now begins a new `game.log`; the session before is kept as `game.previous.log` (and goes into crash reports, with `tbc.toml`). The native renderer's status lines (draws, frame times, memory, GPU time), most of a long session's log, now come once a minute instead of every 10 seconds (renderer patch 0038, `BOTS_GFX_STATS_FRAMES`); **Detailed logs** on the Game files tab brings back every 10 seconds for bug reports.
- **Install from an extracted game folder** as well as from the `.iso` (a player's report): **Folder...** next to **Choose ISO...** takes the folder you extracted your disc into (the one with `default.xex`; choosing `default.xex` itself, or the folder above, works too). The installer checks it's The Bourne Conspiracy before copying anything, copies the game files into the install (the launcher edits a few of them, so your folder is never changed), and checks them against the folder on later reinstalls, as it does against the disc image. Installing from the `.iso` works as before.
- **tbc.toml works alongside the launcher** (a player's report). The runtime reads `tbc.toml` next to `tbc.exe` at start, and the debug menu saves its changes there, but the launcher passed its settings on the command line, which outranks the file: so hand edits and debug-menu changes to anything the launcher sets (resolution, frame rate, VSync, key binds...) were overridden at every start. The launcher now writes its settings into `tbc.toml` instead (only the renderer choice stays on the command line), and the most recent change wins: a setting changed in `tbc.toml` since the launcher last wrote it is kept until it's changed again in the launcher (the status line says which). Settings the launcher doesn't have (such as `audio_maxqframes`) and everything else in the file are left as they are. SDK patch 0017 also makes the folder settings in `tbc.toml` work (`user_data_root`, `cache_root` and the others were read before the file was loaded); bundled SDK `tbc19`.

## 0.3.7 (2026-11-29)

SMAA anti-aliasing, a faster native renderer (from the 007 port), shaders built at the first start instead of during play, the depth-of-field dot grid fixed, VSync on the native renderer, and a Linux launcher build. Xenos is removed. Needs a reinstall (**Reinstall now** in the launcher): the game code and the bundled SDK (`tbc18`) changed.

### Launcher and installer
- **Linux launcher built on GitHub** (`.github/workflows/linux.yml`, like `launcher.yml` for Windows): a version tag, or Actions > Linux launcher > Run workflow, builds `BourneConspiracy-linux-x86_64` in the Linux build image and, for a tag, attaches it to the tag's draft release. The build image and the Linux SDK bundle are reused from ghcr.io and the "sdk" release, and built and uploaded there when missing (docs/linux.md).
- **Slim scroll bars, as in 007's launcher**: a thin grey thumb with no arrows, lighter under the mouse and red while dragged; a click on the track pages. On the settings tabs, Saves and Achievements.
- **The desktop shortcut and crash reports go to the desktop Windows shows.** With OneDrive's folder backup on (the default on many Windows 11 PCs) the desktop is `OneDrive\Desktop`, but the installer wrote the shortcut, and the launcher its crash reports, to `%USERPROFILE%\Desktop`, where players couldn't see them; the installer also reported the shortcut as created without checking. Now the real desktop folder is asked from Windows, the shortcut is checked after it's written, and the log names its path.
- **The launcher repairs its shortcut and its copy beside the game on start.** A missing desktop shortcut, or one starting a program that's gone, is created again. And a launcher-only update (Download and update) now sticks: the new launcher copies itself over the copy beside the game that the shortcut starts (before, the shortcut kept starting the old launcher until a reinstall). An older launcher never replaces a newer one.

### Game
- **Shaders built at the first start instead of during play** (shipped shader refs, `assets/pipelines/565507D4.refs`). The native renderer builds each shader and pipeline the first time a draw needs it, so the first visit to a level stuttered or skipped draws. The game now ships a list of the shaders and pipelines seen in a full playthrough, as references into the game's own files (which cooked package, and where), with no shader code of the game in it beyond the few dwords the Xbox 360 patches into vertex shaders. At the first start the renderer rebuilds those shaders from the player's disc files and keeps them in its cache (`565507D4.master.bin`); later starts read no game file. Clear shader cache makes the next start rebuild them. Made with `tools/shader_refs/make_refs.bat` (Skullburglar's `shader_refs.py`, BSD 3-Clause, for Bourne's `BourneGame/CookedXenon`).
- **Quit Game no longer shows under Extras' Credits** (`src/menu_quit.cpp`). With five entries unlocked, Extras fills exactly the main menu's five rows with nothing under them, which looked like the main menu. Quit Game now shows only while the main menu's scene is the top open menu (GameUISceneClient.ActiveScenes, as the menu mouse finds the menu on screen), so no submenu opened over it can get it. The log says which menu is on top (`menu_quit: top menu scene`).
- **SMAA 1x in the native renderer** (native-plugin patch 0037, `BOTS_GFX_SMAA=1`): edge detection, blending weights and neighbourhood blending on the finished picture before the present pass, where FXAA runs (FXAA is skipped with it). SMAA by Jorge Jimenez et al. (https://github.com/iryoku/smaa, MIT), preset High, compiled at start-up like the renderer's other shaders: nothing to do with the game's shaders or the shader cache.
- **No more grid of dots in depth of field above 720p render resolution** (native-plugin patch 0036). The depth of field blurs a quarter-size copy of the scene with taps that rely on the GPU averaging two of the game's pixels at a time; with that copy drawn at the render scale too, each tap averaged only a fraction of the pixels it should (2 of 6 at 4K), and bright lights got a grid of dots around them (the museum's screens and lamps). Small post-processing images (up to 400 pixels wide: the depth-of-field and bloom buffers) are now drawn at the game's own size at any render resolution, as on the console; being blurred, they lose nothing. `BOTS_GFX_UNSCALED_PITCH=0` scales them again (A/B).
- **Native renderer speed-ups from the 007 port** (native-plugin patches 0025-0033, rebased from 007's 0099-0110, and SDK patches 0013-0015 from 007's 0029-0031):
  - **CPU-write checks by block** (from 007's 0110, the biggest win there): textures are listed by the 64 KB blocks they cover, so a CPU write only checks the textures on its blocks instead of walking every texture kept, many times a frame in explosions. `BOTS_GFX_TEXTURE_INDEX=0` turns it off.
  - **Upload hoisting** (0102): a guest-memory upload no earlier GPU work in the submission reads goes into a command buffer submitted ahead, instead of splitting the render pass. `BOTS_GFX_HOIST_UPLOADS=0` turns it off.
  - **Cheaper memory tracking per draw** (0104): read marks are a bitmap, and ranges found current are remembered until the next invalidation. `BOTS_GFX_TRACKER_MEMO=0` turns the memo off.
  - **PM4 fast path** (0106): the GPU command packets are read straight from the buffer, and register writes with no side effects are stored directly. `BOTS_GFX_FAST_PM4=0` uses the SDK's loop.
  - **Texture worker** (0099) and **upload worker** (0103): the third and fourth render threads (the launcher's Render threads 3 and 4).
  - Diagnostics, off unless asked for: per-packet profile (0105, `BOTS_CP_PACKETS=1` with `BOTS_DRAW_PROFILE=1`), in-place upload check (0107, `BOTS_GFX_HOIST_DIAG=1`), memory sync profile (0109), and the CPU-write invalidation width (SDK 0015, `BOTS_GFX_INVALIDATION_PAGES`).
  - **Hand-filtered textures above render scale 1** (from 007's 0024 and 0026, SDK 0016 from 007's 0014): shaders that filter textures by hand (texture weights and fetch offsets) do it on the renderer's texel grid for images drawn at the render scale. Shadow maps keep the Xbox 360's grid (`BOTS_GFX_SCALED_DEPTH_WEIGHTS=1` scales them too).
  - Needs the SDK rebuilt (`tools\build_native.bat`; the SDK patch tag is now tbc14, the installer's SDK bundle tbc18).
- **A graphics driver reset now closes the game with a message** instead of leaving it running behind a frozen or black window. When the GPU stops responding and Windows resets the driver (TDR), the game can't draw any more: the presenter failed to submit hundreds of frames a second (a report of 27 Nov had 17,887 such log lines, from the same scene in three runs). `src/gpu_lost.cpp` watches the log for those failures (30 in 3 seconds), logs "GPU stopped responding", writes `logs\crash-<pid>.txt` (taken by the launcher's Save crash report), tells the player what happened and what to try (Render threads 1, OBS game capture and overlays off, driver update), and closes.

### Launcher
- **Original Xbox 360 frame pacing removed** (Display tab). It turned the renderer's imitation of the console's vblank wait back on, which only made the game slower; the game's own frame limiter always holds the frame rate now (`--vsync=false`).
- **SMAA anti-aliasing** (Display tab, Anti-aliasing: Off | FXAA | **SMAA**), the new default, with a note on which to pick. FXAA strong is gone (a saved FXAA strong becomes FXAA); FXAA blurs the subtitles into specks, SMAA leaves them as they are. SMAA keeps textures and text sharper than FXAA and handles thin lines (railings, wires) better; it matters most at 720p and 1080p render resolution. SMAA is in the Credits tab, and its licence is installed with the game.
- **Depth of field / Bloom** (Graphics tab): one switch instead of two. The game draws both in the same pass, and switching Bloom off alone changed nothing visible. Off sets both `DepthOfField` and `Bloom` off in the game's config. Saved settings carry over: on if both were on.
- **Xenos removed: the native renderer is the only renderer.** The Display tab's **Renderer** and **Graphics path** (Xenos's EDRAM path) settings are gone, along with the notes about Xenos, and the game always starts with `--gpu_plugin native`. ReXGlue's Direct3D 12 renderer had no development left on it and lacked the native renderer's ultrawide outputs, render threads and fractional render resolutions. A saved Xenos choice starts the native renderer. If the native renderer is missing next to the game, Play says so and asks for a repair, instead of falling back to Xenos. The installer no longer copies the Xenos plugin beside the game or offers it as a fallback (the SDK still contains it). Render resolution **1920×1080** loses its "(Xenos: 1440p)" note.
- **VSync works with the native renderer.** It used to set only Xenos's Direct3D 12 tearing switch, which the native renderer ignores, so presents never waited for the display. On now passes `--vulkan_allow_present_mode_immediate=false --vulkan_allow_present_mode_mailbox=false`, so the Vulkan presenter waits for the display (FIFO); off allows both, as before.
- **Clear shader cache** (Game files tab): deletes the renderer's pipeline cache (`<user data>\cache\native`, and `\shaders` left by Xenos in earlier versions), for glitches after an update. The game builds them again as it meets the shaders.
- **Render threads** (Graphics tab), as in the 007 launcher: **Auto** | **1** | **2** | **3** | **4** instead of the Second render thread switch. 1 is the original; 2 records the native renderer's drawing on a second thread; 3 also copies big textures on a third, for fewer hitches when areas load; 4 also copies the game's changing data on a fourth. Auto (the new default) picks by the PC's CPU threads, as 007 does: 4 with 12 or more, 3 with 8, 2 with 4, else 1, and the note says which it picked. A saved switch carries over (on as Auto, off as 1).
- **The launcher opens on the Game files tab** instead of the tab it was last closed on.
- **Screen ratio** (Display tab): **16:9** | **21:9**, above Output resolution. Output resolution and Render resolution list only the chosen ratio's sizes (16:9: 720p, 1080p, 1440p, 4K; 21:9: 2560×1080, 3440×1440, 3840×1600, with render resolutions UW 720p, UW 1080p, UW 1440p and, for 3840×1600, UW 1600p; the 2160-line ultrawide render resolution is gone, too demanding), instead of the ultrawide outputs (UW) mixed in with the 16:9 ones. 21:9 is still experimental. Switching ratio picks the matching output (1440p ↔ 3440×1440). A saved ultrawide output opens as 21:9.
- **Input device** (Controls tab): one choice, **Controller** or **KBM** (keyboard and mouse), instead of a Keyboard and mouse switch with the mouse switches beside it. Only the chosen device's settings are shown (Direct (1:1) only with mouse look on). Picking KBM enables mouse look and Direct (1:1). A saved Keyboard and mouse setting carries over.
- **New settings layout, as in the 007 launcher** (in this launcher's colours): each setting's name with a short note under it on the left, its control in the right-hand third, every control as wide as that column so they line up. On/off settings are Enabled | Disabled button groups; short lists are button groups (shorter button names: 720p ... 4K, 30 ... 144 and ∞); the game language is a button group (EN · DE · FR · ES · IT), and so is the launcher language, top right (Game · EN · DE · FR · ES · IT; Game follows the game's language). Pages scroll when they don't fit. Game files lays out the install, help and language rows the same way, with button stacks. New **Credits** tab (what the port is built on, with website buttons). Footer: **Save settings**, and a switch for closing the launcher when the game starts.
- **Toggle button groups instead of drop-down lists** for the Display tab's Output resolution, Render resolution, Upscaling filter, Anti-aliasing, Frame rate and FPS counter, and Texture filtering on the Graphics tab (Game's own · 4x · 8x · 16x): every choice is a button, the chosen one highlighted (the bracketed explanations are left off the buttons where the notes under them say it).
- **On / Off button groups** instead of checkboxes, on the right like the lists and sliders, for Fullscreen, VSync and Achievement pop-ups (Display tab), and Motion blur, Depth of field / Bloom, Lens flares, and Heat haze / distortion (Graphics tab). **Hide achievement pop-ups** is now **Achievement pop-ups**, on by default; a saved "hide" setting carries over as off.

## 0.3.6 (2026-11-26)

Controller camera fixes and an aiming reticle size option. Launcher only: no reinstall needed.

### Input
- **Controller camera: the stick turn speed now works at full stick.** At full stick the camera turns at each camera mode's own top rate (`YawSpeed` / `PitchSpeed` in `Xe-BourneCamera.ini` and `BourneCamera.ini`: 65 degrees a second on foot, 35 aiming over the shoulder, 120 sprinting), which **Stick turn speed** didn't touch: it only scaled the look scales, which shape the stick's travel below full. The launcher now scales those top rates too (controller config only; mouse look keeps its own).
- **Stick camera smoothing** (launcher, Controls tab, 100% = the game's): the share of the camera's orbit smoothing (`HmOrbitSmootherCameraBehavior` `SmoothTime`, 0.2 s on foot) kept with a controller. Lower is more responsive.
- **Linear stick turning fixed** (Camera tab). The game speeds the camera up once the stick has been held for `YawRampTime` (0.5 s; 0.8 s aiming). The option set that time to 1000 s, so the camera stayed at its slow starting rate for good; it now sets 0.01 s, so the stick turns at its top rate straight away.
- **Aiming reticle size** (launcher, Camera tab: tick **Custom aiming reticle size** to show the size slider, 50-250%; unticked keeps the game's own size). The reticle is a 40 x 40 image in the HUD's UI scene (`BourneHUD.HudUI.HUDContainer.Reticule`, cooked into `BourneNative.xxx`), centred by docking with a padding of -20; no config sets it. The launcher writes the size and padding into a copy of the package (`installer/tbc_reticle.py`: the one LZO block holding them is decompressed, patched and stored uncompressed, the chunk offsets moved) and updates its `Xbox360TOC.txt` entry. The original is kept as `BourneNative.xxx.bak` and put back at 100%.

### Other
- Groundwork for a Linux build (launcher, installer and a few `#ifdef`s in `src/`); not released yet, and no change on Windows.

## 0.3.5 (2026-11-23)

Fight attacks on a controller's triggers, a faster native renderer (from the 007 port), and Quit Game back on the main menu after playing. Needs a reinstall (**Reinstall now** in the launcher): the bundled SDK is now `tbc14`.

### Input
- **Fight attacks on the triggers, for controllers** (launcher, Controls tab: **Fight attacks on the triggers (RT light, LT heavy; controller)**, off by default). The game's own layout attacks with X (light) and Y (heavy); ticked, light attack moves to RT and heavy to LT, as keyboard and mouse already have them on the mouse buttons. X keeps reload and Y Bourne Instinct outside fights, and the triggers still shoot and aim with a gun out. The launcher writes the same trigger bindings it uses for keyboard and mouse into the game's own config (`Xe-BourneInput.ini`), and starts the game with `--pad_trigger_attacks=true`, so fight prompts ("X for Light Attack", "Chain X and Y together to perform Combos") show RT / LT instead of X / Y, or R2 / L2 with PlayStation prompts (`src/keyboard_prompts.cpp`).

### Renderer
- **Native renderer: speed-ups and fixes from the 007 port** (patches `0015`-`0024`): the per-draw CPU work cut down as in 007 (shader and texture lookups remembered, a flat index-upload table, textures the game rewrites with the same bytes kept instead of reloaded; `0018`, `0019`, `0021`, `0023`, `0024`), decal flicker above render scale 1 fixed (`0015`), resolves into part of a taller texture (`0016`), shader microcode copied when loaded (`0017`), a profile of the renderer thread with `BOTS_DRAW_PROFILE=1` (`0020`) and a second recording thread (`0022`, `BOTS_GFX_RECORD_THREAD=1`). New SDK bundle **`tbc14`**.
- **Second render thread** (launcher, Graphics tab, on by default): the native renderer records its Vulkan commands on a worker thread (`BOTS_GFX_RECORD_THREAD`, which the launcher always sets to 1 or 0). In 007 it saved about 2 ms a frame in busy scenes. Untick it if the picture shows glitches.

### Fixes
- **Quit Game missing after returning to the main menu from a game** (`src/menu_quit.cpp`). Its check of which guest memory pages can be read kept every answer for good, so a page that couldn't be read when first asked (the object table before a level grew it, heap not in use yet) stayed "unreadable" after the game put the main menu's buttons there. The answers now last one scan of the object table, as `qte.cpp`'s do. The log says when the main menu is found and gone (`menu_quit: main menu found`).

## 0.3.4 (2026-11-21)

### Input
- **Keyboard and mouse no longer changes the controller config.** The keyboard-and-mouse changes to the game's config (fight attacks moved off X / Y onto the mouse buttons, mouse camera rates, aim assist off) went into the game's own `Coalesced.ini` and stayed there. A later run without the launcher's keyboard-and-mouse flags (`Play.bat`, a build started by hand) then had a controller whose X and Y did nothing in fights. The launcher now writes the keyboard-and-mouse config to its own copy in `game\BourneGame\KeyboardMouse`, and the game reads that copy only when started with `--mnk_mode=true` (`src/kbm_config.cpp`). Everything else stays in the game's own file.
- **New key glyphs.** Every keyboard and mouse prompt is now a flat, light grey key (`assets/keys`, made by `assets/kbm-test/make_key_glyphs.py`), so only QTEs are in colour. Each is a 128x128 image with the key at 82%, so it sits in the line of text, and all of them (now 27, with C, V, X, 1-4, Tab and Alt) fit on the button font's page.
- **3D takedown diamond.** With keyboard and mouse, the QTE diamond (ButtonPresses, ButtonPressesDiamond, ButtonPressesDiamondNoOutline) is drawn as 3D W / A / S / D keys, following the original diamond's layout and colours (`assets/keys/qte`, made by `assets/kbm-test/make_kbm_diamond.py`). In the diamond itself the lit key's place is a flat, darker shape with no letter, so the lettered key the game animates over it looks pressed into it. If any QTE key is rebound away from W / A / S / D, the keys are drawn one by one as before. The installer now packs these pictures (`build_installer.bat`).
- **Move speed on the scroll wheel.** With keyboard and mouse, W / A / S / D set the direction and the scroll wheel the speed: 10% a notch, 20% to 100% (`--kbm_move_speed`, `--kbm_move_step`, `--kbm_move_min`; `src/kbm_move.cpp`). Keys always pushed the stick all the way (diagonals about 1.4x past it), so Bourne always moved at top speed and took the longest to stop. Sprinting is always full speed; menus, QTEs and a real controller are left alone. In the first mission, right after the game's movement tutorial ("Use ... to move and ... to look around"), "Use scroll wheel to control speed" shows for about five seconds (once a session, and not if the wheel has been used).
- **On-screen messages.** The native renderer can show a short message from the game, low in the middle, in the achievement pop-up's style (patch `0013-osd-message.patch`; `src/osd.cpp`). Each scroll wheel notch shows the move speed. New SDK bundle **`tbc13`**.

### Renderer
- **Native renderer: tiled frames** (patch `0012-tiled-resolve-offset.patch`, from the Eat Lead port). A game that draws its frame in tiles (predicated tiling) copies each tile into its place in the full texture; the renderer now puts it there instead of into a separate texture, so a tiled frame shows whole. Bourne doesn't tile by default (`--msaa=false`), so nothing changes in its picture; with `--msaa=true` the scene's two strips might now show whole on the native renderer (untested). The `--msaa=false` workarounds stay, and host MSAA (`docs/native-msaa.md`) is still the plan for anti-aliasing.

- **Native renderer: texture brightness fix** (SDK patch `tools/sdk-patches/0012-texture-exp-adjust-word.patch`, found porting 007 Quantum of Solace). The shader translator the native renderer uses read a texture's exponent bias (a power-of-two brightness factor) from the wrong field of its fetch constant, inside the mip LOD bias. Textures with a zero LOD bias were unaffected; any with one setting those bits came out too dark or too bright (in 007, menu text and images 1/256 as bright: invisible). New SDK bundle **`tbc12`** (`SDK_BUNDLE` in `installer/build_installer.bat`), which also carries renderer patch 0012: a reinstall replaces the bundle. Not yet compared in Bourne.

### Fixes
- **Quit Game showed under Replay Chapter's list again** once five chapters were unlocked: the list then fills exactly the main menu's five rows with nothing under them, which is what the 0.3.2 check took for the main menu. Text to the left of the labels in those rows (the chapters' cities) now also means it isn't the main menu.

## 0.3.3 (2026-11-18)

The launcher in four more languages, sharper textures and FXAA with the native renderer, a clock on the FPS overlay, outlined key glyphs, and fixes for the installer and for flicker at 1920×1080. Needs a reinstall (**Reinstall now** in the launcher): the bundled SDK is now `tbc11`.

### New
- **The launcher in German, French, Spanish and Italian.** A **Launcher language** list at the top right of the launcher and of the install screen: **Same as game** (the default: the launcher follows the game's language, set on the Game files tab, and before anything is installed, Windows' display language), or English, Deutsch, Français, Español or Italiano, each named in its own language. It switches at once, keeping unsaved changes and the open tab, and is saved straight away. Everything is translated: tabs, settings and their choices, notes, buttons, status lines, message boxes, the key binds window, the Saves and Achievements tabs, and the install screen with its progress and error messages. The translations were made by AI (Claude) and haven't been checked by native speakers yet; the launcher says so under the list when it isn't in English. Settings still store their English values, so switching changes nothing else. The game's own setting is now called **Game language**. Text is in `installer/launcher_text.py` (from the Launcher Text sheet, plus the strings added since); a string missing there shows in English, and `tools/check_launcher_text.py` lists any.
- **Clock under the FPS counter** (native renderer): the PC's time to a tenth of a second, as the game log writes it, so a video recording can be matched to the log. Renderer patch `0007-overlay-clock.patch`, in the new SDK bundle **`tbc11`** (`SDK_BUNDLE` in `installer/build_installer.bat`); a reinstall replaces the bundle.
- **Texture filtering** (launcher, Graphics tab, native renderer): **Anisotropic 16x** by default, or 8x, 4x or **Game's own**. The game asks for little or no anisotropic filtering, so floors, roads and walls blur at an angle; the renderer now raises it on the game's surface textures (mipmapped and linearly filtered), never lowering what the game asks for. The HUD, fonts and lookup textures keep the game's own filtering. Renderer patch `0009-force-anisotropy.patch` (`BOTS_GFX_FORCE_ANISO`).
- **FXAA with the native renderer** (launcher, Display tab, **Anti-aliasing**: Off / FXAA / FXAA (strong), now shown for both renderers). Before, only Xenos had it, and on the native renderer the render resolution was the only way to smooth edges. It runs in the renderer's last pass at render resolution, before the gamma ramp; the FPS overlay and achievement pop-ups are drawn after it and stay sharp, but the game's own HUD is part of the picture and gets the same light smoothing. Renderer patch `0010-native-fxaa.patch` (`BOTS_GFX_FXAA`).
- **Key glyphs redrawn with a black outline** (keys and mouse buttons), so they stay readable on light backgrounds; Space is the ␣ symbol instead of the word (`assets/keys/`).
- **Groundwork for real MSAA in the native renderer** (`docs/native-msaa.md`): the plan, from a trace of how a frame uses the GPU's memory. The renderer now logs what MSAA the graphics card supports at start-up (`gfx native: MSAA support: ...`, renderer patch `0011-msaa-support-log.patch`). No change to rendering yet.

### Fixes
- **Installer: build tools not found when Visual Studio was already installed without every part.** If Visual Studio 2022 or newer (Build Tools, Community, ...) was there without Clang or CMake, the installer ran the Build Tools installer, which leaves an existing install unchanged, and then stopped with "Build Tools finished installing but couldn't be found". It now adds the missing parts to that Visual Studio (Windows asks for administrator permission), and only installs Build Tools when that doesn't work. It also looks past the newest Visual Studio for one that has everything, and ignores Visual Studio 2019, whose Clang is too old.
- **Black flicker at the 1920×1080 render resolution** (native renderer, render scale 1.5). The renderer scaled the game's viewports without rounding, so at a fractional scale a buffer with an odd size (80×45 becomes 120×67.5) left the last row or column of its image undrawn, while its image, scissor and copies are rounded to whole pixels (68 rows); copies and sampling then read stale pixels. Viewport edges are now rounded the same way (renderer patch `0008-fractional-scale-viewport.patch`, in the `tbc11` bundle). Whole-number scales (720p, 1440p, 4K) are unchanged.

### Known issues
- **Above 60 FPS, scripted moments can still stall** (Solomon's intro in the warehouse, the boat's second wave), as in 0.3.2.

### Changed
- **Frame rate note in the launcher** (Display tab): above 60 FPS is experimental and scripted scenes can stall; for smoother motion, keep 60 and use the graphics driver's frame generation. The README has the steps for NVIDIA Smooth Motion, AMD Fluid Motion Frames and Lossless Scaling ("Smoother than 60: driver frame generation").

## 0.3.2 (2026-11-17)

Keyboard and mouse for every takedown and QTE in the second level, a middle-mouse glyph, and a fix for Quit Game showing in submenus. Needs a reinstall (**Reinstall now** on the launcher's red notice): the game code changed.

### New
- **Shooting takedowns with keyboard and mouse.** The three prompts of a shooting takedown (adrenaline filled, gun drawn) now take W / A / S / D like the other prompts. They aren't QTEs to the game but run by its takedown sequence player (`BnTakedownSequencePlayer`, found with `--qte_probe`), whose `+0x5C` is set from the takedown's start to its end; while it is, the keys answer the prompts (Bourne can't be moved then anyway), for at most 15 s.
- **Middle mouse button glyph** in prompts bound to it (recentre the camera, switch shoulder): `assets/keys/mouse_scroll.png`. `mouse_scroll` is now also accepted as the file name for MMB, beside `mouse_middle`.
- **Aim assist with keyboard and mouse off by default** (launcher, Controls tab, Mouse: **Aim assist**, unticked). The game's sticky aim (the reticle following a target while either of you strafes, `MaxStrafeSticky` in `[Hm_Engine.HmTargetCirclePositionAdjuster]`) is made for a stick and drags the camera against the mouse. Tick it to keep it. It's one setting for the session, so a controller used alongside keyboard and mouse goes without it too; with keyboard and mouse off, the game is unchanged.

### Fixes
- **Multi-takedown and boss takedown prompts ignored the keys** in a new session (the first takedown of each kind) and for the rest of a session after the boat sequence. The takedown's branches (`BnTakedownBranch`) were looked up once, as it started, and can be made only after that; and the check for which memory can be read remembered pages from earlier lookups, so once the game's object list grew into memory that had been unmapped, it read as empty. The branches are now looked up every quarter second for 8 s after a takedown starts, readability is checked afresh each time, and freed branches are skipped.
- **Quit Game showed under Replay Chapter's list** (and could in other menus that reuse the main menu's places). The main menu is now recognised by its shape: a label in each of its rows and nothing in the row under Cheats, instead of by the words learnt when it opened, which could be learnt from a submenu.
- The log's first line said 0.2.7; it shows the release again (`TBC_RELEASE` in `CMakeLists.txt`).
- `--qte_probe` (a development tool) crashed the game during a weapon takedown: it named an object whose owner had been freed. Objects are only named now when their whole owner chain is live.

### Known issues
- **Above 60 FPS, scripted moments can stall.** In the second level: Solomon's intro takedown in the warehouse sometimes never starts (the level asks for it, but no takedown branch begins, so there's no prompt; he stands still and can't be hurt), and on the boat one enemy of the second support-ship wave can stay on the ship (his last jump animation's follow-up, a teleport onto the boat, never fires). Both happen only some of the time and only above 60 FPS. Being investigated; load the last checkpoint or play at 60.

### Development
- `--script_trace_kismet`: logs every Kismet handler call (`On...` script events a level's Kismet calls on its target) with the target and the Kismet action by name. The names are the same every run, so a run at 60 FPS and one above it can be compared line by line. Menus, matinee property tracks and animation callbacks are left out.
- `--qte_wasd_log` names the Kismet node and class behind each QTE (on a controller too).
- `--qte_probe` uses GObjObjects at `0x83655774` (its search could settle on the wrong array), and on a shooting takedown or a scripted fight takedown (`OnPlayFightTakedown`) also watches the player controller, the enemy's controller and pawn (`Controller.Pawn` at `+0x1B0`), 4 KB each for 14 s.
- `--frame_rate_test_key`: Ctrl+F8 switches the frame limit between 60 and the set rate while the game runs (when that's above 60 or unlimited), so one checkpoint can be played at both without restarting.
- Native renderer patch `0007-overlay-clock.patch`: the PC's time, to a tenth of a second, under the FPS counter, to match video recordings to the log. It's in the renderer, so it ships with the next SDK bundle; 0.3.2 keeps `tbc10`.

## 0.3.1 (2026-11-17)

Installer fixes. No reinstall needed: a game built with 0.3.0 stays as it is.

### Changed
- **No "Allow required components to be downloaded and installed" checkbox** on the install screen. A PC without Microsoft's C++ build tools gets them downloaded and installed as part of the install (Windows still asks for administrator permission); the install screen says so before Install is clicked. Before, an unticked box stopped the install with an error.

### Fixes
- **Install stopped with "'cmake' is not recognized"** on PCs without a CMake on the system PATH, though Visual Studio's own CMake is installed. The build command put Clang first on PATH with `set "PATH=...;%PATH%"`, which cmd expands before `vcvars64.bat` runs, so the PATH Visual Studio's script had set up (with its CMake) was thrown away; it only worked where a separate CMake was on PATH. The installer now finds Visual Studio's CMake and Ninja (or a CMake on PATH or in Program Files) itself and sets PATH before the command starts. If there's no CMake at all, it says which Visual Studio component to add.

## 0.3.0 (2026-11-16)

A Quit Game entry on the main menu, a detailed performance overlay, achievement pop-ups and the FPS counter drawn by the native renderer (so they show in fullscreen), brightness and vibration strength, and the launcher's new Saves and Achievements tabs and game language.

### Updating from 0.2.8
Run the new exe (or **Download and update** in the launcher), then click **Reinstall now** on the red notice. The game is rebuilt (new hooks for Quit Game and vibration) and the bundled SDK is replaced with `tbc10`, which has the native renderer's overlay, pop-ups and brightness. Your settings and saves are kept; a ticked Show FPS counter carries over as **FPS**.

### New in the game
- **Quit Game** on the main menu, under Cheats (in the game's language): select it and press A / Enter to close the game. The game's menu has no such entry, so it's drawn and selected by the PC version (`src/menu_quit.cpp`; `--menu_quit=false` turns it off).
- **Detailed performance overlay.** The launcher's Show FPS counter checkbox is now an **FPS counter** setting on the Display tab: **Off**, **FPS**, or **Detailed (GPU, CPU, memory)** (`--show_fps_detail`), which adds:
  - the frame time and the slowest frame in the last half second;
  - the GPU time per frame and how busy that keeps the GPU (the renderer's GPU timestamps, turned on for it);
  - the CPU load of the whole PC and of the game (as a share of all CPU cores);
  - the game's RAM (working set) and video memory;
  - a graph of the last 128 frame times (0-50 ms, with lines at 16.7 and 33.3 ms), green / yellow / red per frame.
  Detailed needs the native renderer; with Xenos the counter shows the frame rate only.
- **Achievement pop-ups drawn by the native renderer**, in the same look as before (the box, icon, yellow title, name and gamerscore, the ImGui font, the fade), so showing one no longer makes the runtime repaint every display refresh, and it shows in screenshots and recordings. Xenos keeps the runtime's pop-up.
- **Brightness** slider (launcher, Graphics tab; native renderer): brightens or darkens the picture with a gamma curve on the renderer's last pass, so black and white stay as they are (`--brightness`).
- **Controller vibration** slider (launcher, Controls tab; 0-100%, 100 by default): scales the game's rumble (`--vibration_strength`, a hook before the game's only `XamInputSetState` call, `src/vibration.cpp`); 0 also turns it off with the runtime's own switch (`--vibration=false`). Needs a reinstall (new hook).
- Keyboard prompts work in every language: the menu, title-screen and fight-tutorial text they look for is now matched in German, French, Spanish and Italian too, not only English (from the game's own Localization files).

### New in the launcher
- **Achievements tab** in the launcher: the game's achievements with their icons, which are unlocked and when, and the gamerscore so far. The launcher reads the list from the game's `default.xex` when it opens (`installer/xex_achievements.py`), so it's there straight after installing, and the game rewrites the same list when it starts (`src/achievement_list.cpp`). Its text is in the language picked in the launcher (English, German, French, Spanish or Italian) and changes as soon as you pick another one, including the tab's own words (Locked, Unlocked and the date, the totals).
- **Saves tab** in the launcher: every saved game in the saves folder, with its name, when it was last saved and its size (double-click one to open its folder), plus **Open saves folder** and **Back up saves**, which zips the game's saves, achievements and settings (not the shader caches) into `backups\saves-<date>-<time>.zip` in the same folder.
- **Game language** (launcher, Game files tab): English, German, French, Spanish or Italian, the languages on the disc (`--user_language`).
- **Hide achievement pop-ups** (launcher, Display tab; `--achievement_popups=false`): no pop-up when an achievement unlocks. It still unlocks and shows in the achievements overlay (F7).
- **Save** button in the launcher, between Play and Quit: saves the settings without starting the game. Quitting (or closing the window) with unsaved changes asks whether to save them; before, settings were only saved by Play.
- The launcher's Graphics path and Anti-aliasing settings only appear when the renderer is Xenos (they were greyed out otherwise).
- The launcher's links (Key binds, Reinstall, Open logs, Check for updates and the rest) are small red buttons now.

### Fixes
- **The FPS counter shows in fullscreen with the native renderer.** It's now drawn into the picture by the renderer's last pass (text on a dark box at the top-left, the frame rate green / yellow / red as before) instead of a separate window, which the graphics driver hides when a Vulkan game fills the screen. It costs nothing measurable and also shows in screenshots and recordings. Xenos keeps the separate window.

### Removed
- Removed the shelved ReGPU renderer experiment (`regpu-plugin/`, `tools/build_regpu.bat`); added in 0.2.1, it never shipped in the installer.

## 0.2.8 (2026-11-16)

A launcher-only update: the settings are in tabs.

### Updating from 0.2.7
Use **Download and update** in the launcher (or run the new exe). No reinstall is needed: the game itself hasn't changed since 0.2.7. Coming from 0.2.6 or earlier, reinstall as the launcher asks, for 0.2.7's changes.

### Changes
- **The launcher's settings are in tabs** down the left (Game files, Display, Graphics, Camera, Controls), with the chosen tab's settings on the right, in a wider, shorter window (980 x 740, was 780 x 980) instead of one long page. The title, the reinstall notice and Play / Quit / Defaults stay on every tab. It reopens on the last tab used.
  - **Game files**: where the game is installed, Reinstall from a disc image, Use a different install; under Help, Open logs, Save crash report and Check for updates.
  - **Display**: renderer, resolutions, upscaling, frame rate and the display checkboxes, as before.
  - **Graphics**: motion blur, depth of field, bloom, lens flares, heat haze.
  - **Camera**: field of view, Look further up and down, No camera auto-recentre, Linear stick turning.
  - **Controls**: Keyboard and mouse and Key binds, the stick dead zone and turn speed; under Mouse, mouse look, Direct, mouse sensitivity, aiming sensitivity and camera smoothing.

## 0.2.7 (2026-11-15)

### Changes
- **More responsive mouse look.**
  - New launcher setting **Mouse camera smoothing** (default 10%): how much of the game's camera easing stays with mouse look. 0.2.5-0.2.6 kept 25%; lower is snappier. It never goes below 1% of the game's.
  - **Direct mouse look, now the default** (launcher checkbox **Direct (1:1)** beside mouse look; `--mouse_look_direct=false` turns it off): the mouse's movement is added straight to the camera's angles instead of being turned into a right-stick push, so it's exactly 1:1, with no stick dead zone, turn-speed cap or the game's look acceleration. It works in every camera mode (standing, crouching, aiming, sprinting, cover). The camera smoothing setting still applies. Where the player's camera isn't found (menus, loading) the mouse uses the stick method.
  - New launcher setting **Aiming sensitivity** (% of the mouse sensitivity, default 100%): the mouse turns slower (or faster) while aiming over the shoulder and shooting from cover (`--mouse_look_aim_sensitivity`).
  - With the stick method (Direct unticked), fast flicks no longer lose movement: the camera's full-stick turn rate is now 6x the game's (was 4x), and any movement still past it is carried into the next frames instead of dropped (`--mouse_look_max_carry`, 180 degrees; 0 drops it as before).
- **Camera options** (launcher, Graphics and camera):
  - **Look further up and down** (on by default): on foot, on stairs and in cover the camera can look about 45 degrees down and 35 up, as far as when aiming, instead of stopping at about 20 (and not at all upwards while jogging). Fights, boss fights and the sprint camera keep the game's limits.
  - **No camera auto-recentre** (off by default): the camera stays where you point it instead of swinging back behind Bourne after 15 seconds idle or while walking, jogging and sprinting. Middle mouse / right stick press still recentres it.
  - **Linear stick turning** (off by default): a controller's camera turns at a steady speed for the stick's push, without speeding up while the stick is held, and without the slow zone while aiming.
- **Arrow keys move through menus instead of turning the camera.** They now press the d-pad (like 1-4), which the menus use and gameplay doesn't; the camera is the mouse's alone.

## 0.2.6 (2026-11-15)

PlayStation button prompts, controller swapping mid-game, and a fix for the game closing at startup when the Documents folder has non-English letters.

### Updating from 0.2.5
Run the new exe (or **Download and update** in the 0.2.5 launcher), then click **Reinstall now** on the red notice, or **Reinstall from a disc image...**. The game is rebuilt and the bundled SDK replaced (now `tbc8`, with the controller-type and Unicode path patches). Your settings are kept.

### New
- **PlayStation button prompts with a PlayStation pad.** With a DualShock or DualSense connected (and keyboard and mouse off), the prompts show cross / circle / square / triangle and L1 / R1 / L2 / R2, and Share / Options for Back / Start (PRESS START on the title screen), instead of the Xbox buttons: in text prompts (the button font), on the door / takedown badges and on the QTE prompts. It follows the first connected pad and switches back if an Xbox pad is plugged in instead. The PlayStation images are our own (`assets/ps`, installed beside the game as `ps/`), painted over the Xbox buttons in the game's textures, whose original pixels are kept for switching back. SDK patch 0010 tells the game which kind of pad is connected. `--pad_prompts=xbox` / `playstation` overrides it.

### Changes
- **Launcher: Graphics path and Anti-aliasing are greyed out unless the renderer is Xenos** (they only apply to Xenos).
- **With keyboard and mouse on, a controller is ignored** (the launcher passes `--input_backend=none`, so the SDK loads no controller driver). That mode's config moves the fight attacks off X / Y onto the triggers and makes the camera turn 4x faster at full stick for mouse look, so a controller alongside played wrongly, and the prompts show keys. Untick Keyboard and mouse to play with a controller.

### Fixes
- **A controller swapped in mid-game works.** Plugging in a new pad before unplugging the old one made it player two, which the game never reads, so it did nothing. Every connected controller now plays as player one (`--shared_controllers=false` goes back to one player per pad). The button prompts also switch as soon as the new pad is detected.
- **The game no longer closes a few seconds after starting when the Windows Documents folder has non-English letters** (for example an Arabic or Cyrillic Documents folder that OneDrive has moved, `C:\Users\<name>\OneDrive\المستندات`). The game keeps its save data, achievements and shader cache under Documents\tbc, and the ReXGlue runtime turned those paths into the old Windows text format, which can't hold such letters, so it threw an error at startup. SDK patch 0011 (from Skullburglar's UTF-8 path fixes) keeps the paths in Unicode. As a safety net, when the Documents path has such letters the launcher also puts the save data in the install folder (`userdata`), unless `user_data_root` is already set in `tbc.toml`.

**Updating to any release:** run the new `BourneConspiracy.exe` (from 0.2.5, the launcher can download it for you), then click **Reinstall from a disc image...** (or **Reinstall now** on the red notice) and pick your disc image. The game is built on your PC, so a release's changes only take effect once it's rebuilt. Your settings are kept.

## 0.2.5 (2026-11-14)

Keyboard and mouse, finished: mouse look, your keys in every prompt, W / A / S / D for every quick-time event, a fixed key layout, and an update check in the launcher.

### Updating from 0.2.4 or 0.2.4-1
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen. The game is rebuilt and the bundled SDK replaced (now `tbc6`, with the mouse look patch). Your settings are kept; custom key binds are not, since the layout is now fixed.

### New
- **Mouse look.** The camera turns by as much as the mouse moves, at any frame rate. Before, the mouse pushed the right stick, so it went through the stick's dead zone, a turn rate that sped up after half a second, and smoothing, and turned further at low frame rates. Now the driver hands the game the mouse's raw movement (SDK patch 0009) and each poll it becomes exactly the stick push that turns the camera that far in that poll's time. With keyboard and mouse on, the launcher also raises the camera's full-stick turn rates 4x, turns the speed-up off and cuts the camera smoothing to a quarter (BourneCamera.ini), so fast flicks aren't capped. Set the speed with the mouse sensitivity slider (100% = 0.044 degrees per mouse count).
- **Your keys in the prompts.** Text prompts show the key's own image where they showed an Xbox button: W, A, S, D, E, F, G, Q, R, Space, Shift, Ctrl, Enter, Esc, Backspace, and the left and right mouse buttons (`assets/keys`, installed beside the game as `keys/`). The images go into free space on the button font's texture when the game starts, so they're sized and placed exactly like the buttons. Every button in that font now shows its key: face buttons, triggers, bumpers, stick presses, d-pad, Start and Back.
- **Keys on the HUD badges and QTE prompts.** The A beside doors and other things to interact with, the B on the takedown meter, and the quick-time-event prompts aren't text but parts of HUD textures, drawn in the 3D scene. The game now paints the key images straight into those textures once they're loaded: Space by doors, F on the takedown meter, and W / A / S / D on QTE prompts, in the button's place on the diamond. The animated prompt shows the key to press large, with the other three small and faded.
- **W / A / S / D for every QTE.** Multi-takedowns and boss takedowns now take them too (read from the takedown's own state, `BnTakedownBranch`, since they don't use the normal QTE event).
- **Launcher updates.** When it opens (and with **Check for updates**, next to Open logs), the launcher asks GitHub for the newest release. If there's a newer one, **Download and update** downloads its exe and offers to start it.
- **Rebuild notice.** The launcher now records which version built the game. When the launcher is newer than the game's build (after an update), a red notice says the game needs rebuilding, with a **Reinstall now** button, and Play asks first. Installs from before 0.2.5 count as built with 0.2.4-1.

### Changes
- **The keyboard layout is fixed.** The prompts, the key images in the HUD, the fight attacks on the mouse buttons and QTEs on W / A / S / D are all built around it, so rebinding could break them. The key editor is gone; **Key binds** in the launcher opens a window listing the layout (also in [docs/keyboard-and-mouse.md](docs/keyboard-and-mouse.md)).
- **Fights are always on the mouse buttons** with keyboard and mouse (left = light attack, right = heavy attack); the checkbox is gone.
- **Launcher controls:** a "Mouse turns the camera directly" option (on by default), the mouse sensitivity slider now sets mouse look's speed (10 to 400%), and "Camera turn speed" is now "Stick turn speed", for a controller and the arrow keys.

### Fixes
- **The title screen showed Enter but only took Esc** with keyboard and mouse. Enter and Space now start the game there.
- **"Hold LT to pop out" kept the Xbox LT**, as did other trigger, bumper, stick-press and d-pad prompts.

### Known issues
- Looking up and down stops at the game's own camera limits (about 20 degrees either way on foot), as on the Xbox 360.

## 0.2.4-1 (2026-11-14)

An installer fix for PCs with another Clang installed, Shift and Ctrl working as keyboard binds, and quick-time events on W / A / S / D.

### Updating from 0.2.4
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen. The game is rebuilt and the bundled SDK replaced (now `tbc5`, with the keyboard fix). Your settings and key binds are kept.

### Fixes
- **Install failed on PCs with another Clang on PATH** (seen with a recompilation toolkit's clang 22): every file stopped with "explicit specialization of undeclared template struct 'clock_time_conversion'". That Clang builds for the MinGW target with LLVM's own C++ library, which can't build or link against the SDK. The installer now always builds with Visual Studio's own Clang, named by its full path, and logs which one it used.
- **Shift (sprint) and Ctrl did nothing as keyboard binds.** The SDK's keyboard driver required the exact set of modifier keys a bind names, so a bind that is just Shift could never fire, and while Shift was held W / A / S / D stopped too (SDK patch 0008).

### New
- **Quick-time events on W / A / S / D** (keyboard and mouse). While a QTE prompt is up, W, A, S and D press the button in the same place on its diamond (Y, X, A, B), and Bourne doesn't walk. Only a fresh press counts, so running into a QTE with W held doesn't answer it. Space / E / F / Q still work. Multi-takedowns use a different prompt and don't take W / A / S / D yet. `--qte_wasd=false` turns it off.

## 0.2.4 (2026-11-14)

Experimental ultrawide support with the native renderer, a fix for a crash right after starting, and an installer that checks the game files.

### Updating from 0.2.3
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen. The game is rebuilt and the bundled SDK replaced (now `tbc4`, with a native renderer fix for ultrawide). Your settings and key binds are kept.

### New
- **Ultrawide (experimental, native renderer).** New output resolutions 2560×1080, 3440×1440 and 3840×1600. They set the picture's shape too: the game draws a wider picture (1720×720 for 3440×1440) with a wider field of view rather than a stretched one, and the HUD and menus spread to the edges without stretching. The render resolutions offered follow the output's shape, including one that matches the screen exactly (3440×1440 renders at 3440×1440), so a 16:9 render resolution can't end up on an ultrawide screen or the reverse. The game's video memory layout is adjusted so the shadow map and effect buffers still fit; without that, large areas fell into a false shadow. Pre-rendered videos stay 16:9. Xenos can't fit the wider picture in the console's video memory, so the ultrawide outputs are only offered with the native renderer. `--aspect_ratio` sets the shape directly.

### Fixes
- **Crash about a second after starting** on some installs (0.2.2 and 0.2.3): the game lists its folders at startup, and if a disc extractor had dropped an empty one (the disc's `Engine` folder is empty), the runtime threw "Failed to enumerate directory" instead of reporting the folder missing. The game now creates any missing standard folder before starting.

### Changes
- **The installer checks the game files against the disc** after extracting them, and when it finds them already extracted: every folder must exist (empty ones too) and every file must be there at the disc's size. Missing folders are created and missing or damaged files extracted again; if that fails the install stops and says which files. The two files the launcher edits (Coalesced.ini and Xbox360TOC.txt) are only checked for presence.

## 0.2.3 (2026-11-13)

A new default renderer that keeps high render resolutions at full speed, the console's 2x anti-aliasing turned off to make that possible, and keyboard prompts.

### Updating from 0.2.2
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen. The game has to be rebuilt, and the installer replaces its bundled SDK (now `tbc3`, which includes the native renderer) on that run. Your settings and key binds are kept.

### New
- **Native renderer (default).** Skullburglar's Vulkan renderer draws the game's graphics as ordinary Vulkan rendering instead of imitating the Xbox 360's on-chip framebuffer (EDRAM), the main cost at higher render resolutions. In testing (streets, an alley, interiors, a fight) it ran smoothly at 1x, 2x and 3x render resolution on an RTX 4080 Super. Choose it under **Display > Renderer**. ReXGlue's renderer stays available as **Xenos (Direct3D 12)**; if the native renderer isn't installed, the launcher says so and starts with Xenos.
- **The console's 2x anti-aliasing is off by default.** The Xbox 360 draws the 3D scene with 2x MSAA in two strips (predicated tiling). The native renderer can't draw that, and it also cost Xenos frame rate (frame drops at 2x with it on). The game now draws the scene in one pass. That path was never finished in the engine, so three of its bugs are fixed here: a dark box in the top-left quarter of the screen, black stripes and a split down the middle of the picture, and an over-dark image on Xenos. `--msaa=true` brings the anti-aliasing back (Xenos only).
- **Keyboard prompts (experimental).** With keyboard and mouse on, button prompts show your keys (for example `[F]`) instead of Xbox buttons, and menus show Enter / Backspace. The default layout now puts Enter on A (accept) and Backspace on B (back), with Esc for pause.
- **1920×1080 render resolution.** The native renderer can draw at 1.5x, between the original 720p and 1440p. Xenos only scales by whole numbers, so with Xenos this setting draws at 1440p.
- **Mouse buttons attack in fights** (keyboard and mouse, on by default): left and right mouse are light and heavy attacks in hand-to-hand fights and fire / aim outside them.
- **The log starts with the version**, build time and launch options, so a log someone sends shows which build it came from.

### Changes
- Graphics path and anti-aliasing (FXAA) are Xenos settings and are now labelled that way. The upscaling filter (FSR / CAS) works with both renderers: it scales the finished picture to your screen, so it matters when the render resolution is below the output resolution. **FSR is now the default** for new settings (bilinear looked very pixelated next to it at 720p on a 4K screen); existing settings keep their choice.
- The installer installs third-party licences in a `licenses` folder next to the game.

### Fixes
- SDK patch 0005: the input system is locked against two threads reading controllers at once, which could corrupt memory and crash (seen in 007: Quantum of Solace).
- Running `tbc.exe` without `--gpu_plugin` no longer gives a black window: it uses the native renderer.

### Known issues
- Keyboard prompts are still being tested: some keys may show wrong, and quick-time events show Xbox buttons (press the key bound to that button).
- With the native renderer the launcher's FXAA setting has no effect.
- With the native renderer in fullscreen the FPS counter isn't shown (it is in a window).
- The first time an area is shown, some objects can appear black for a moment while their shaders compile.

### For developers
- `native-plugin/` builds the native renderer from Skullburglar's pre-1.0 sources as `rexgpu-native`; `tools\build_native.bat` builds the SDK with it. Build the installer's SDK with that script, or players only get Xenos.
- New diagnostics: `--msaa_edram_log` (EDRAM placement and resolves), `--resolve_trace` (SDK patch 0006), `--script_trace` (UnrealScript events), `BOTS_DRAW_TRACE` / `BOTS_DUMP_RESOLVES` (native renderer).

### Credits
[Skullburglar](https://github.com/nlwstein/skullburglar) (BSD 3-Clause): the native renderer. Its licence is installed with the game (`licenses\skullburglar-LICENSE.txt`).

## 0.2.2 (2026-11-12)

Much faster at higher render resolutions, easier mouse aiming, ideas from WetRecomp, and fixes to our SDK build.

### Updating from 0.2.1
Run the new exe. The **Graphics path** setting works straight away. Everything else here is in the game code or the SDK, so click **Reinstall from a disc image...** on the launcher's settings screen to rebuild the game with them. The installer replaces its bundled SDK (now `tbc2`) on that run.

### New
- **Much faster above 720p.** New **Graphics path** setting under Display. The runtime's default way of imitating the Xbox 360's on-chip framebuffer (EDRAM) copied pixels between render targets about 1,800 times a frame. At 2x render resolution those copies took 54 of 68 ms per frame on an RTX 4080 Super. The shader-based path (ROV) needs no copies: 2x went from the mid-teens to the mid-40s FPS, and 3x (4K) from about 7 to about 22 (GPU time per frame 139 ms down to 46 ms). **Auto** (default) uses ROV whenever the render resolution is above 720p and the runtime's default at 1x; RTV and ROV can also be forced (`--render_target_path_d3d12=rtv|rov`).
- **Easier mouse aiming.** Any mouse movement now starts just past the game's stick dead zone, so slow, small movements turn the camera instead of being ignored. The launcher passes the **Stick dead zone** setting to the mouse conversion automatically (`--mnk_mouse_deadzone`); `--mnk_mouse_curve` shapes the response. Needs the SDK with patch 0004.
- **Less CPU while waiting on the GPU.** The game's GPU-wait loop (`sub_822F0108`, the XDK poll) now yields the CPU core between polls instead of spinning it flat out (`--gpu_wait_mode`: 0 original, 1 yield (default), 2 sleep).
- **Match the monitor's refresh rate** (`--match_display_refresh=true`, off by default): with original pacing, the game's vblank follows your monitor (for example 120 Hz instead of 60). The SDK caps it at 240 Hz.
- **Developer tool:** `--dev_debug_runtime=true` lists every code address without a recompiled function (`logs\missed_functions.txt`) and stubs them, logging the first call to each (`logs\stub_sweep.txt`) instead of aborting. Development only.

### SDK fixes (tools\sdk-patches, applied by tools\build_sdk.bat)
- **0001, 0002: jump tables.** The code generator now finds a jump table's index in either operand order and reads past unused (zero) entries. Found while porting 007: Quantum of Solace, where both crashed the game; Bourne picks the fixes up on its next code generation.
- **0003: XMA audio decoder.** Input checks from WetRecomp's SDK: a garbled frame size could make the decoder copy far past its buffer.
- **0004: mouse dead-zone compensation and response curve** (above).

### Credits
WetRecomp by nikolaygorb (MIT): the GPU-wait hook, display refresh matching, the stub sweep and the XMA decoder fixes.

## 0.2.1 (2026-11-11)

Keyboard and mouse, and camera turn speed.

### Updating from 0.2.0
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen so the game is rebuilt with the new code. Your settings are kept.

### New
- **Keyboard and mouse** (experimental). Tick **Keyboard and mouse** under Controls in the launcher: W A S D to move, the mouse for the camera, left mouse to fire, right mouse to aim, and keys for every other action. A controller keeps working alongside. The mouse acts as a controller stick, so the game's stick dead zone still applies: a lower **Stick dead zone** makes small mouse movements count.
- **Editable key binds.** **Edit keys...** next to the switch lets you change any action: two keys per action, mouse buttons included, with **Defaults** to go back. A key already in use moves to the new action; F3, F4, F7 and \` stay reserved for the runtime's overlays.
- **Camera turn speed** (Controls, 50-300%). Scales the camera's turn rate in every mode (walking, jogging, sprinting, crouching, aiming) and its top yaw rate, for mouse and controller alike.
- **Full-speed aiming with the mouse.** With **Keyboard and mouse** ticked, aiming over the shoulder no longer has its slow zone (the game turns at 30% speed until the stick is pushed past 95%, which a mouse rarely reaches).
- **Mouse sensitivity** goes up to 1000% (was 300%).

### Known issues
- Mouse camera can still feel sluggish. The turn-speed and aiming changes reach the game's config, but whether Bourne uses those values at runtime is still being confirmed; if a controller turns no faster at 300% turn speed, they're baked into the game data and a code-level fix is needed.
- Skipping the intro logos still isn't possible.

### Under the hood
- **Experimental ReGPU renderer, shelved.** A second, optional renderer: [ReGPU](https://github.com/zer0ducksgiven/ReGPU), a Direct3D 12 Xbox 360 GPU, through an adapted [Glue2GPU](https://github.com/zer0ducksgiven/Glue2GPU) plugin (`regpu-plugin/`, `tools\build_regpu.bat`, `--gpu_plugin=regpu`). Not built or shipped by the installer. It boots and plays but renders world surfaces incorrectly; what was ruled out is in docs/ROADMAP.md. The default renderer is unchanged.
- The graphics plugin preload now follows `--gpu_plugin` (default xenos), so two plugins' settings never clash.
- `.gitattributes` keeps patch files byte-exact.

### Credits
ReGPU and Glue2GPU by zer0ducksgiven (MIT). Licence texts in `licenses/`.

## 0.2.0 (2026-11-10)

Performance, frame rate and image options, built on a patched ReXGlue SDK.

### Updating from 0.1.0
Run the new exe, then click **Reinstall from a disc image...** on the launcher's settings screen so the game is rebuilt with the new code and SDK. Your settings are kept.

### New
- **60 FPS and higher.** The game was locked to 30 FPS by its own Direct3D setup; a new **Frame rate** option offers 30 (original), 60, and experimental 120, 144 and unlimited. 60 FPS is experimental too: the game was only tuned for 30, so switch back if anything plays too fast or breaks.
- **Faster frame pacing.** The graphics plugin's imitation of the Xbox 360's 60 Hz screen timer slept on every GPU wait. It's now off, and the game's own frame limiter holds the chosen rate. In the busiest scene we know (the street at the start of the first level), 1x went from about 48 to the mid-50s FPS, and the rest of the level holds a solid 60. **Original Xbox 360 frame pacing** remains as an option for troubleshooting.
- **Upscaling filter (FSR / CAS).** AMD FidelityFX filters for a sharper picture at almost no cost. They also soften menu and HUD text (the game draws them into the same image), so **Bilinear (original)** stays the default.
- **VSync option** now controls display vsync. Turning it off allows tearing and can be faster.
- **FPS counter** shows the game's real frame rate in a small window at the top-left. It no longer costs frame rate (the old overlay forced extra repaints).
- **Render resolution** option (1280×720, 2560×1440, 3840×2160) that actually works: the setting was being dropped before. Higher resolutions are demanding: 2x runs in the mid-teens in the busiest scene.
- **Turn off post-processing effects:** motion blur, depth of field, bloom, lens flares and heat haze / distortion can each be switched off in the launcher's Graphics section, for a cleaner picture or a little more performance. They're stored in the game's own config; setting them back to on restores the original files.
- **Open logs** and **Save crash report** in the launcher. The game now writes a crash report and dump to `logs\` if it crashes; the report zip goes to your desktop and contains no game files.
- **Installer includes the SDK.** The installer unpacks a bundled ReXGlue SDK instead of downloading the stock one. Existing installs switch to it on reinstall.

### Fixed
- Windowed mode no longer fills the screen at 1440p or 4K output.
- "Failed to remove temporary directory" message when the launcher closed while the game started.
- Fullscreen setting now applies when unticked.

### Under the hood
- **Patched ReXGlue SDK 0.10.1** (`tools/build_sdk.bat`): AMD FidelityFX enabled, plus nine of Skullburglar's SDK patches (CPU timer that spun a quarter of a core, overlay repaint cost, register-write overhead, background shader compilation, a texture conversion memory bug, and their prerequisites).
- Graphics plugin loaded before command-line settings are read, so its settings (render resolution, vsync, anti-aliasing) apply.
- Leak-scan git hooks block game files, generated code and personal paths from commits (`git config core.hooksPath .githooks`).
- Roadmap in `docs/ROADMAP.md`.

### Credits
Frame pacing approach from the [Table Tennis PC port](https://github.com/davidptrssvea/Table-Tennis-Rockstar-PC) (MIT). SDK patches, crash reporting and the leak scanner from [Skullburglar](https://github.com/nlwstein/skullburglar) (BSD 3-Clause). Licence texts in `licenses/`.

### Known issues
- Skipping the intro logos isn't possible yet: removing the logo movies left the first level stuck loading.
- The opening street of the first level stays in the mid-50s at 1x; higher render resolutions are limited by the emulated graphics.

## 0.1.0 (2026-11-09)

First release: the game recompiled with ReXGlue SDK 0.10.1, playable through the first levels. Installer that builds the game from your own disc image, and a launcher with display, graphics, camera and controller settings.
