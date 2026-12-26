**Fixes an install failure with Visual Studio 2022, and the graphics driver resets on NVIDIA cards older than the RTX 50 series.** Run the launcher: it offers the update, then click **Reinstall now** (the renderer changed). Your settings and saves are kept. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

### Fixes
- **The install failed on some PCs with Visual Studio 2022** (0.4.3 and 0.4.4), at the very end of the build, with "undefined symbol: `__std_find_first_of_trivial_pos_2`". The SDK packed into the installer had been built with a newer Visual Studio than many players have. It's now built so any Visual Studio 2022 or 2026 can finish the build. If 0.4.3 or 0.4.4 failed for you, run this installer again.
- **Auto-complete QTEs now also presses the triggers and the right stick,** for the quick-time events that ask for RT (it skipped them before).
- **NVIDIA graphics driver resets** (the game closed a minute or two into play) **on RTX 40 cards and older.** The fix RTX 50 cards have had since 0.4.0 is now on for every NVIDIA card. An RTX 4070 Ti player who got these resets played on without one.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). The overlay's font is [Inter](https://github.com/rsms/inter) (SIL Open Font License). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
