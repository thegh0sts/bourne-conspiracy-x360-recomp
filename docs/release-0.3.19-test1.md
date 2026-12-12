**Test build for RTX 50-series cards: please only install this if you were asked to.** Everyone else: stay on 0.3.19; this build won't be offered as an update. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Installing:** download `BourneConspiracy.exe` below and run it, then click **Reinstall now**: the game's runtime changed. Your settings and saves are kept. To go back, run the 0.3.19 launcher and reinstall.

### What to test
- **RTX 50 graphics crash (Paris car chase):** RTX 50 cards now end discarded pixels with a different GPU instruction. On an RTX 4080 set up to crash the same way, the old instruction crashed a few seconds into the police chase every time; the new one played through it. Please play the car chase (and anywhere else it crashed for you) with **Graphics crash checks** on, and send the crash report if it still happens (**Game setup > Save crash report**).

### Also in this build (coming in 0.3.20)
- Launcher: the **Game files** tab is now **Game setup**; Achievement pop-ups moved there.
- Launcher: on/off settings are Disabled / Enabled selectors; Credits and Saves laid out like the other launchers; **Restore saves...** puts a saves backup back.
- Launcher: **Screen** choice for PCs with more than one screen; **16:10** screen ratio (1280x800 for the Steam Deck, 1920x1200, 2560x1600; experimental); **Shadow resolution**; **Black bars in in-game cutscenes**.
- Keyboard and mouse: with Aim assist off, the lock-on no longer pulls the aim and the aiming camera no longer turns towards targets.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
