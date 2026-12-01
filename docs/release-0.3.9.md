**Debug-menu settings that stick, a new Audio tab, and fixes from a player's report.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now** when the launcher asks: the bundled renderer and SDK changed. Your settings and saves are kept.

### New
- **Audio tab.** **Game language** moved here, and there's a new **Audio buffer** setting: **Normal** (the default), **Large** or **Largest**. Raise it if the sound crackles or cuts out; each step adds a little delay to the sound.
- **Where you are in the campaign**, at the bottom of the launcher: for example "Last save: Shipyard Infiltration · Mission 2 of 11", read from your checkpoint save, with the mission name in the launcher's language.

### Fixes
- **Settings saved from the game's debug menu no longer break `tbc.toml`.** **Save to config** wrote folder paths in a way the game couldn't read back, so at the next start it ignored the whole file. That showed up as keyboard and mouse not working when chosen in the launcher, debug-menu changes not sticking, and the game starting full screen with windowed mode chosen. The launcher repairs a file already broken this way, so there's nothing to delete. ([#24](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/issues/24))
- **No more log flood on PCs with fewer than 6 CPU threads.** A "Too few processor cores" warning was written over and over (about 10 MB of log in 15 seconds); it's now written once.

### Changed
- **Two DLLs fewer in the game folder.** The FidelityFX DLL (5 MB) is no longer needed: the launcher's **FSR** and **CAS** filters never used it. It and the old Xenos renderer DLL are removed from existing installs on Reinstall.
- The "Translated by AI" note moved to the bottom right of the launcher.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
